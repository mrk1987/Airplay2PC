const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

test('renderer controls dispatch actions and advance playback progress', async () => {
  const actions = [];
  const elements = new Map();
  const buttons = new Map();
  const gripHandlers = new Map();
  const resizeHandlers = new Map();
  const rootStyles = new Map();
  const bodyClasses = new Set();
  const intervals = [];
  const artworkLookups = [];
  let audioState = { available: false };
  let metadata = {};
  let now = 0;
  const makeElement = () => {
    const classes = new Set();
    return {
      textContent: '',
      value: '',
      style: { setProperty() {} },
      classList: {
        toggle(name, enabled) {
          if (enabled) classes.add(name);
          else classes.delete(name);
        },
        remove: name => classes.delete(name),
        contains: name => classes.has(name),
      },
      onclick: null,
      oninput: null,
      addEventListener(name, callback) { gripHandlers.set(name, callback); },
      setPointerCapture() {},
      setAttribute() {},
    };
  };
  const selectors = {
    mode: '[data-window="mode"]',
    minimize: '[data-window="minimize"]',
    maximize: '[data-window="maximize"]',
    close: '[data-window="close"]',
    settings: '[data-window="settings"]',
  };
  const card = makeElement();
  card.classList = { toggle() {} };
  for (const selector of Object.values(selectors)) {
    buttons.set(selector, makeElement());
  }
  const grip = makeElement();
  const document = {
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, makeElement());
      return elements.get(id);
    },
    querySelector(selector) {
      return buttons.get(selector) || (selector === '.card' ? card :
        (selector === '.resize-grip' ? grip : null));
    },
    body: {
      classList: {
        toggle(name, enabled) {
          if (enabled) bodyClasses.add(name);
          else bodyClasses.delete(name);
        },
        contains: name => bodyClasses.has(name),
      },
    },
    documentElement: { style: { setProperty: (key, value) => rootStyles.set(key, value) } },
    activeElement: { matches: () => true },
  };
  const window = {
    innerWidth: 300,
    innerHeight: 112,
    addEventListener: (name, callback) => resizeHandlers.set(name, callback),
    airplay: {
      getState: async () => ({ metadata, status: { state: 'Ready' }, miniMode: true }),
      audio: async () => audioState,
      lookupArtwork: async track => {
        artworkLookups.push([track.title, track.artist || '', track.album || '']);
        return false;
      },
      windowAction: action => actions.push(action),
      onModeChanged() {},
      resizeStart: () => actions.push('resize-start'),
      resizeHeight: delta => actions.push(`resize-height:${delta}`),
    },
  };
  const source = fs.readFileSync(path.join(__dirname, '..', 'renderer.js'), 'utf8');

  vm.runInNewContext(source, {
    document,
    window,
    setInterval(callback, delay) { intervals.push({ callback, delay }); },
    performance: { now: () => now },
    console,
    Math,
    Number,
    String,
  });
  await new Promise(resolve => setImmediate(resolve));

  for (const action of Object.keys(selectors)) {
    const button = buttons.get(selectors[action]);
    assert.equal(typeof button.onclick, 'function', `${action} click handler`);
    button.onclick();
  }
  gripHandlers.get('pointerdown')({ preventDefault() {}, screenY: 100, pointerId: 1 });
  gripHandlers.get('pointermove')({ screenY: 145, buttons: 1 });
  assert.equal(rootStyles.get('--control-scale'), '1.00');
  window.innerWidth = 276;
  window.innerHeight = 106;
  resizeHandlers.get('resize')();
  assert.equal(rootStyles.get('--control-scale'), '0.91');
  window.innerWidth = 600;
  window.innerHeight = 224;
  resizeHandlers.get('resize')();
  assert.equal(rootStyles.get('--control-scale'), '1.80');
  assert.deepEqual(actions, [
    'toggle-mode', 'minimize', 'maximize', 'close', 'settings', 'resize-start', 'resize-height:45',
  ]);
  assert.equal(elements.get('volume-value').textContent, '—');
  assert.equal(elements.get('mute').disabled, true);
  assert.equal(elements.get('status').title, 'AirPlay not connected');
  assert.equal(elements.get('status').classList.contains('connected'), false);

  audioState = { available: true, connected: false, volume: 0.5, muted: false };
  const refresh = intervals.find(interval => interval.delay === 500).callback;
  await refresh();
  assert.equal(elements.get('status').title, 'AirPlay not connected');
  assert.equal(elements.get('status').classList.contains('connected'), false);

  audioState.connected = true;
  await refresh();
  assert.equal(elements.get('status').title, 'AirPlay connected');
  assert.equal(elements.get('status').classList.contains('connected'), true);

  audioState.connection_error = 'Access denied';
  await refresh();
  assert.equal(elements.get('status').title, 'AirPlay status unavailable: Access denied');
  assert.equal(elements.get('status').classList.contains('connected'), false);
  delete audioState.connection_error;

  const updateProgress = intervals.find(interval => interval.delay === 250).callback;
  metadata = { title: 'First track', duration: 20, elapsed: 0 };
  audioState = { available: true, connected: true, volume: 0.5, muted: false, playing: true };
  await refresh();
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(artworkLookups, [['First track', '', '']]);
  now = 2500;
  updateProgress();
  assert.equal(elements.get('elapsed').textContent, '0:02');
  assert.equal(elements.get('progress').style.width, '12.5%');

  metadata.elapsed = 10;
  metadata.progress_sequence = 1;
  await refresh();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(artworkLookups.length, 1);
  now = 4500;
  updateProgress();
  assert.equal(elements.get('elapsed').textContent, '0:12');

  metadata.progress_sequence = 2;
  await refresh();
  updateProgress();
  assert.equal(elements.get('elapsed').textContent, '0:10');

  audioState.playing = false;
  await refresh();
  now = 7000;
  updateProgress();
  assert.equal(elements.get('elapsed').textContent, '0:10');

  metadata = { title: 'Second track', duration: 3, elapsed: 2 };
  await refresh();
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(artworkLookups, [
    ['First track', '', ''],
    ['Second track', '', '']
  ]);
  audioState.playing = true;
  await refresh();
  now = 9000;
  updateProgress();
  assert.equal(elements.get('elapsed').textContent, '0:03');
  assert.equal(elements.get('progress').style.width, '100%');
});
