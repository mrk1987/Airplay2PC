const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

function loadMainProcess() {
  const actions = new Map();
  const handlers = new Map();
  const appEvents = new Map();
  const windows = [];
  let browserWindow;
  let artworkMtime = 100;
  const fileSystem = Object.create(fs);
  fileSystem.statSync = () => ({
    isFile: () => true,
    mtimeMs: artworkMtime,
  });

  class MockBrowserWindow {
    constructor(options) {
      this.bounds = { x: 1000, y: 500, width: options.width, height: options.height };
      this.listeners = new Map();
      this.sent = [];
      this.maximized = false;
      this.file = '';
      this.webContents = {
        send: (channel, mode) => this.sent.push([channel, mode])
      };
      browserWindow = this;
      windows.push(this);
    }

    loadFile(file) { this.file = file; }
    show() {}
    focus() {}
    minimize() {}
    isMinimized() { return false; }
    restore() {}
    close() { this.emit('closed'); }
    isMaximized() { return this.maximized; }
    setMinimumSize(width, height) { this.minimumSize = [width, height]; }
    setContentSize(width, height) {
      this.bounds.width = width;
      this.bounds.height = height;
    }
    getBounds() { return { ...this.bounds }; }
    getContentSize() { return [this.bounds.width, this.bounds.height]; }
    setPosition(x, y) { this.bounds.x = x; this.bounds.y = y; }
    once(event, callback) {
      const callbacks = this.listeners.get(event) || [];
      callbacks.push({ callback, once: true });
      this.listeners.set(event, callbacks);
    }
    on(event, callback) {
      const callbacks = this.listeners.get(event) || [];
      callbacks.push({ callback, once: false });
      this.listeners.set(event, callbacks);
    }
    unmaximize() {
      this.maximized = false;
      this.bounds = { x: 400, y: 200, width: 600, height: 400 };
      this.emit('unmaximize');
    }
    emit(event) {
      const callbacks = this.listeners.get(event) || [];
      this.listeners.set(event, callbacks.filter(listener => !listener.once));
      callbacks.forEach(listener => listener.callback());
    }
  }

  const electron = {
    app: {
      requestSingleInstanceLock: () => true,
      whenReady: () => ({ then: callback => callback() }),
      on: (event, callback) => appEvents.set(event, callback),
    },
    BrowserWindow: MockBrowserWindow,
    ipcMain: {
      handle: (channel, handler) => handlers.set(channel, handler),
      on: (channel, handler) => actions.set(channel, handler)
    },
  };
  const source = fs.readFileSync(path.join(__dirname, '..', 'main.js'), 'utf8');
  const startupSettings = {
    name: 'Living Room',
    interface: '{lan}',
    diagnostics: true,
    output_delay_ms: 80
  };
  vm.runInNewContext(source, {
    require: name => name === 'electron' ? electron :
      (name === 'fs' ? fileSystem : require(name)),
    __dirname: path.join(__dirname, '..'),
    console,
    Buffer,
    process: {
      argv: ['electron', '.', `--settings-data=${Buffer.from(JSON.stringify(startupSettings)).toString('base64')}`],
      env: {}
    }
  });

  return {
    actions,
    browserWindow,
    windows,
    appEvents,
    handlers,
    startupSettings,
    setArtworkMtime: value => { artworkMtime = value; },
  };
}

test('artwork URL changes when the cached image file changes', () => {
  const { handlers, setArtworkMtime } = loadMainProcess();
  const getState = handlers.get('state');
  const firstUrl = getState().artwork;
  assert.match(firstUrl, /\?v=100$/);

  setArtworkMtime(200);
  const nextUrl = getState().artwork;
  assert.match(nextUrl, /\?v=200$/);
  assert.notEqual(nextUrl, firstUrl);
});

test('startup settings are available to the Electron renderer', () => {
  const { handlers, startupSettings } = loadMainProcess();
  assert.deepEqual(
    JSON.parse(JSON.stringify(handlers.get('state')().settings)),
    startupSettings
  );
});

test('player settings action opens the Electron settings window', () => {
  const { actions, windows } = loadMainProcess();
  actions.get('window-action')({}, 'settings');
  assert.equal(windows.length, 2);
  assert.match(windows[1].file, /settings\.html$/);
});

test('unsupported receiver actions are rejected', async () => {
  const { handlers } = loadMainProcess();
  await assert.rejects(
    handlers.get('receiver-action')({}, 'arbitrary'),
    /Unsupported receiver action/
  );
});

test('mode changes resize both ways while keeping the window centered', () => {
  const { actions, browserWindow } = loadMainProcess();
  const toggleMode = actions.get('window-action');

  toggleMode({}, 'toggle-mode');
  assert.deepEqual(browserWindow.minimumSize, [276, 106]);
  assert.deepEqual(browserWindow.getBounds(), {
    x: 1099, y: 586, width: 300, height: 112
  });
  assert.deepEqual(browserWindow.sent.at(-1), ['mode-changed', true]);

  toggleMode({}, 'toggle-mode');
  assert.deepEqual(browserWindow.minimumSize, [378, 218]);
  assert.deepEqual(browserWindow.getBounds(), {
    x: 1000, y: 501, width: 498, height: 283
  });
  assert.deepEqual(browserWindow.sent.at(-1), ['mode-changed', false]);
});

test('mode change waits for a maximized window to restore before resizing', () => {
  const { actions, browserWindow } = loadMainProcess();
  browserWindow.maximized = true;
  browserWindow.bounds = { x: 0, y: 0, width: 1920, height: 1080 };

  actions.get('window-action')({}, 'toggle-mode');

  assert.deepEqual(browserWindow.getBounds(), {
    x: 550, y: 344, width: 300, height: 112
  });
  assert.deepEqual(browserWindow.sent.at(-1), ['mode-changed', true]);
});

test('player card has no hard outline and uses a soft shadow', () => {
  const css = fs.readFileSync(path.join(__dirname, '..', 'style.css'), 'utf8');
  assert.match(css, /\.card\s*\{[^}]*border:\s*0;/s);
  assert.match(css, /\.card\s*\{[^}]*box-shadow:\s*0 8px 16px/s);
  assert.match(css, /\.controls\s*\{[^}]*minmax\(0,\s*1fr\)/s);
  assert.match(css, /input\[type=range\]\s*\{[^}]*min-width:\s*0;/s);
  assert.match(css, /\.titlebar nav\s*\{[^}]*display:\s*flex;[^}]*white-space:\s*nowrap;/s);
});
