const { app, BrowserWindow, ipcMain, shell } = require('electron');
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');
const { pathToFileURL } = require('url');

const root = path.resolve(__dirname, '..');
const runtime = path.join(root, 'runtime');
const metadataPath = path.join(runtime, 'now-playing.json');
const artworkPath = path.join(runtime, 'now-playing-artwork.jpg');
const settingsPath = path.join(runtime, 'tray-settings.json');
const python = path.join(root, '.venv', 'Scripts', 'python.exe');
const pythonw = path.join(root, '.venv', 'Scripts', 'pythonw.exe');
const playerSizes = {
  mini: { width: 300, height: 112, minWidth: 276, minHeight: 106 },
  expanded: { width: 498, height: 283, minWidth: 378, minHeight: 218 }
};
let window;
let settingsWindow;
let miniMode = false;
let resizeStartHeight = 0;
let settingsError = null;

function getStartupSettings() {
  const argument = process.argv.find(value => value.startsWith('--settings-data='));
  if (argument) {
    try {
      const value = JSON.parse(Buffer.from(argument.slice('--settings-data='.length), 'base64').toString('utf8'));
      if (!value || typeof value !== 'object' || Array.isArray(value)) {
        throw new TypeError('Expected a settings object');
      }
      return value;
    } catch (error) {
      settingsError = `Cannot read startup settings: ${error.message}`;
      console.error(settingsError);
    }
  }
  return readJson(settingsPath);
}

let settingsSnapshot = getStartupSettings();

function readJson(file) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (error) {
    if (error.code !== 'ENOENT') console.error(`Cannot read ${file}:`, error.message);
    return {};
  }
}

function readState() {
  let artwork = null;
  try {
    const stat = fs.statSync(artworkPath);
    if (stat.isFile()) {
      const artworkUrl = pathToFileURL(artworkPath);
      artworkUrl.searchParams.set('v', String(stat.mtimeMs));
      artwork = artworkUrl.href;
    }
  } catch (error) {
    if (error.code !== 'ENOENT') {
      console.error(`Cannot read ${artworkPath}:`, error.message);
    }
  }
  return {
    metadata: readJson(metadataPath),
    status: readJson(path.join(runtime, 'tray-status.json')),
    artwork,
    miniMode,
    settings: settingsSnapshot,
    settingsError
  };
}

function settingsBridge(action, payload) {
  return new Promise((resolve, reject) => {
    const child = spawn(
      python,
      [path.join(root, 'tray_app', 'electron_bridge.py'), action],
      {
        cwd: root,
        windowsHide: true,
        env: { ...process.env, AIRPLAY_ROOT: root },
        stdio: ['pipe', 'pipe', 'pipe']
      }
    );
    let output = '';
    let error = '';
    child.stdout.on('data', data => { output += data; });
    child.stderr.on('data', data => { error += data; });
    child.on('error', reject);
    child.on('close', code => {
      if (code !== 0) {
        reject(new Error(error.trim() || `Settings bridge exited with ${code}`));
        return;
      }
      try {
        resolve(JSON.parse(output));
      } catch {
        reject(new Error('Settings bridge returned invalid data'));
      }
    });
    if (payload === undefined) child.stdin.end();
    else child.stdin.end(JSON.stringify(payload));
  });
}

function receiverAction(action) {
  if (!['start', 'stop', 'restart', 'apply-settings'].includes(action)) {
    return Promise.reject(new Error('Unsupported receiver action'));
  }
  return new Promise((resolve, reject) => {
    const child = spawn(
      pythonw,
      [path.join(root, 'tray_app', 'app.py'), '--action', action],
      { cwd: root, windowsHide: true, stdio: 'ignore' }
    );
    child.on('error', reject);
    child.on('close', code => {
      if (code === 0) resolve(true);
      else reject(new Error(`Receiver action exited with ${code}`));
    });
  });
}

function audioCommand(command, value) {
  return new Promise((resolve, reject) => {
    const args = [path.join(root, 'tray_app', 'audio_control.py'), command];
    if (value !== undefined) args.push(String(value));
    const child = spawn(python, args, {
      cwd: root,
      windowsHide: true,
      env: { ...process.env, AIRPLAY_ROOT: root }
    });
    let output = '';
    let error = '';
    child.stdout.on('data', data => { output += data; });
    child.stderr.on('data', data => { error += data; });
    child.on('error', reject);
    child.on('close', code => {
      if (code !== 0) {
        reject(new Error(error.trim() || `Audio control exited with ${code}`));
        return;
      }
      try {
        resolve(JSON.parse(output));
      } catch {
        reject(new Error('Audio control returned invalid data'));
      }
    });
  });
}

function artworkCommand(metadata) {
  const fields = ['title', 'artist', 'album'].map(field => {
    const value = metadata && metadata[field] || '';
    if (typeof value !== 'string' || value.length > 256) {
      throw new TypeError(`Invalid artwork lookup ${field}`);
    }
    return value;
  });
  if (!fields[0].trim()) return Promise.resolve(false);

  return new Promise((resolve, reject) => {
    const child = spawn(
      python,
      ['-m', 'tray_app.artwork_lookup', ...fields],
      {
        cwd: root,
        windowsHide: true,
        env: { ...process.env, AIRPLAY_ROOT: root }
      }
    );
    let output = '';
    let error = '';
    child.stdout.on('data', data => { output += data; });
    child.stderr.on('data', data => { error += data; });
    child.on('error', reject);
    child.on('close', code => {
      if (code !== 0) {
        reject(new Error(error.trim() || `Artwork lookup exited with ${code}`));
        return;
      }
      try {
        resolve(JSON.parse(output).found === true);
      } catch {
        reject(new Error('Artwork lookup returned invalid data'));
      }
    });
  });
}

function resizeForMode(mini) {
  if (!window) return;

  const previousBounds = window.getBounds();
  const size = mini ? playerSizes.mini : playerSizes.expanded;
  window.setMinimumSize(size.minWidth, size.minHeight);
  window.setContentSize(size.width, size.height);

  const resizedBounds = window.getBounds();
  window.setPosition(
    Math.round(previousBounds.x + (previousBounds.width - resizedBounds.width) / 2),
    Math.round(previousBounds.y + (previousBounds.height - resizedBounds.height) / 2),
    false
  );
  miniMode = mini;
  window.webContents.send('mode-changed', miniMode);
}

function createWindow() {
  window = new BrowserWindow({
    width: 498,
    height: 283,
    minWidth: playerSizes.expanded.minWidth,
    minHeight: playerSizes.expanded.minHeight,
    useContentSize: true,
    frame: false,
    transparent: true,
    hasShadow: false,
    resizable: true,
    backgroundColor: '#00000000',
    show: false,
    icon: path.join(root, 'assets', 'icons', 'Airplay2PC-icon.png'),
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true
    }
  });
  window.loadFile(path.join(__dirname, 'index.html'));
  window.once('ready-to-show', () => window.show());
  window.on('closed', () => { window = null; });
}

function createSettingsWindow() {
  if (settingsWindow) {
    if (settingsWindow.isMinimized()) settingsWindow.restore();
    settingsWindow.show();
    settingsWindow.focus();
    return;
  }
  settingsWindow = new BrowserWindow({
    width: 540,
    height: 720,
    minWidth: 480,
    minHeight: 620,
    resizable: true,
    show: false,
    title: 'Airplay2PC settings',
    icon: path.join(root, 'assets', 'icons', 'Airplay2PC-icon.png'),
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true
    }
  });
  settingsWindow.loadFile(path.join(__dirname, 'settings.html'));
  settingsWindow.once('ready-to-show', () => settingsWindow.show());
  settingsWindow.on('closed', () => { settingsWindow = null; });
}

const hasInstanceLock = app.requestSingleInstanceLock();
if (!hasInstanceLock) {
  app.quit();
} else {
  app.on('second-instance', (_event, argv) => {
    if (window) {
      if (window.isMinimized()) window.restore();
      window.show();
      window.focus();
    }
    if (argv.includes('--settings')) createSettingsWindow();
  });
}

if (hasInstanceLock) {
  app.whenReady().then(() => {
    createWindow();
    if (process.argv.includes('--settings') || !settingsSnapshot.interface) {
      createSettingsWindow();
    }
  });
}
app.on('window-all-closed', () => app.quit());
app.on('activate', () => {
  if (!window) createWindow();
});

ipcMain.handle('state', () => readState());
ipcMain.handle('settings', async () => {
  try {
    const result = await settingsBridge('get');
    settingsSnapshot = result.settings;
    settingsError = result.settings_error || result.interface_error || null;
    return result;
  } catch (error) {
    settingsError = error.message;
    throw error;
  }
});
ipcMain.handle('save-settings', async (_event, payload) => {
  try {
    const result = await settingsBridge('save', payload);
    settingsSnapshot = result.settings;
    settingsError = result.settings_error || result.interface_error || null;
    await receiverAction('apply-settings');
    return result;
  } catch (error) {
    settingsError = error.message;
    throw error;
  }
});
ipcMain.handle('receiver-action', async (_event, action) => receiverAction(action));
ipcMain.handle('open-logs', async () => {
  const error = await shell.openPath(runtime);
  if (error) throw new Error(error);
  return true;
});
ipcMain.on('close-settings', () => {
  if (settingsWindow) settingsWindow.close();
});
ipcMain.handle('audio', async (_event, command, value) => audioCommand(command, value));
ipcMain.handle('artwork', async (_event, metadata) => artworkCommand(metadata));
ipcMain.on('window-action', (_event, action) => {
  if (action === 'settings') {
    createSettingsWindow();
    return;
  }
  if (!window) return;
  if (action === 'minimize') window.minimize();
  if (action === 'close') window.close();
  if (action === 'toggle-mode') {
    const nextMiniMode = !miniMode;
    if (window.isMaximized()) {
      window.once('unmaximize', () => resizeForMode(nextMiniMode));
      window.unmaximize();
    } else {
      resizeForMode(nextMiniMode);
    }
  }
  if (action === 'maximize') {
    if (window.isMaximized()) window.unmaximize();
    else window.maximize();
  }
});
ipcMain.on('resize-start', () => {
  if (window && !miniMode) resizeStartHeight = window.getContentSize()[1];
});
ipcMain.on('resize-height', (_event, delta) => {
  if (!window || miniMode || !Number.isFinite(delta)) return;
  const [width] = window.getContentSize();
  const height = Math.max(218, Math.min(600, resizeStartHeight + Math.trunc(delta)));
  window.setContentSize(width, height);
});
