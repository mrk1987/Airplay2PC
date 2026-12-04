const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('airplay', {
  getState: () => ipcRenderer.invoke('state'),
  getSettings: () => ipcRenderer.invoke('settings'),
  saveSettings: settings => ipcRenderer.invoke('save-settings', settings),
  receiverAction: action => ipcRenderer.invoke('receiver-action', action),
  openLogs: () => ipcRenderer.invoke('open-logs'),
  closeSettings: () => ipcRenderer.send('close-settings'),
  audio: (command, value) => ipcRenderer.invoke('audio', command, value),
  lookupArtwork: metadata => ipcRenderer.invoke('artwork', metadata),
  windowAction: action => ipcRenderer.send('window-action', action),
  onModeChanged: callback => ipcRenderer.on('mode-changed', (_event, mini) => callback(mini)),
  resizeStart: () => ipcRenderer.send('resize-start'),
  resizeHeight: delta => ipcRenderer.send('resize-height', delta)
});
