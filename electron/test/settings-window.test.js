const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

test('settings window loads saved values and sends validated settings to the bridge', async () => {
  const elements = new Map();
  const actions = [];
  let savedPayload;
  const interfaces = [{ id: '{lan}', ip: '192.168.1.5', private: true }];
  const data = {
    settings: {
      name: 'Living Room',
      interface: '{lan}',
      diagnostics: true,
      output_delay_ms: 80
    },
    interfaces,
    startup_enabled: true
  };
  const makeElement = () => ({
    value: '',
    checked: false,
    disabled: false,
    hidden: false,
    textContent: '',
    dataset: {},
    options: [],
    listeners: new Map(),
    classList: { toggle() {} },
    addEventListener(name, callback) { this.listeners.set(name, callback); },
    replaceChildren(...options) { this.options = options; },
    add(option) { this.options.push(option); }
  });
  const getElement = id => {
    if (!elements.has(id)) elements.set(id, makeElement());
    return elements.get(id);
  };
  const buttons = ['start', 'stop', 'restart'].map(action => {
    const button = makeElement();
    button.dataset.action = action;
    return button;
  });
  const document = {
    getElementById: getElement,
    querySelectorAll: selector => selector === '[data-action]' ? buttons : []
  };
  const window = {
    airplay: {
      getSettings: async () => data,
      getState: async () => ({ status: { state: 'Ready', busy: false, error: '' } }),
      saveSettings: async payload => {
        savedPayload = payload;
        return data;
      },
      receiverAction: async action => { actions.push(action); },
      openLogs: async () => true,
      closeSettings() {}
    }
  };
  const source = fs.readFileSync(path.join(__dirname, '..', 'settings.js'), 'utf8');

  vm.runInNewContext(source, {
    document,
    window,
    Option: function Option(text, value) { this.text = text; this.value = value; },
    setInterval() {},
    setTimeout(callback) { callback(); },
    Number,
    String,
  });
  await new Promise(resolve => setImmediate(resolve));

  assert.equal(getElement('receiver-name').value, 'Living Room');
  assert.equal(getElement('network-interface').value, '{lan}');
  assert.equal(getElement('startup-enabled').checked, true);
  assert.equal(getElement('receiver-status').textContent, 'Ready');

  getElement('receiver-name').value = 'Kitchen';
  await getElement('settings-form').listeners.get('submit')({ preventDefault() {} });
  assert.equal(savedPayload.settings.name, 'Kitchen');
  assert.equal(savedPayload.settings.output_delay_ms, 80);
  assert.equal(savedPayload.startup_enabled, true);

  await buttons[0].listeners.get('click')();
  assert.deepEqual(actions, ['start']);
});
