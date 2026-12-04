const $ = id => document.getElementById(id);
let receiverBusy = false;

function showMessage(text, isError = false) {
  const message = $('message');
  message.textContent = text;
  message.classList.toggle('error', isError);
}

function renderSettings(data) {
  const values = data.settings || {};
  $('receiver-name').value = values.name || '';
  $('output-delay').value = Number.isInteger(values.output_delay_ms)
    ? values.output_delay_ms
    : 0;
  $('diagnostics').checked = values.diagnostics === true;
  $('startup-enabled').checked = data.startup_enabled === true;

  const select = $('network-interface');
  select.replaceChildren(new Option('Choose your home LAN…', ''));
  for (const adapter of data.interfaces || []) {
    const option = new Option(
      `${adapter.ip} — ${adapter.id}${adapter.private ? ' (private)' : ''}`,
      adapter.id
    );
    select.add(option);
  }
  if ([...select.options].some(option => option.value === values.interface)) {
    select.value = values.interface;
  } else {
    select.value = '';
  }
  const warnings = [];
  if (data.settings_error) {
    warnings.push(`Saved settings could not be read: ${data.settings_error}. Review the fields and save to replace them.`);
  }
  if (data.interface_error) {
    warnings.push(`Could not enumerate LAN adapters: ${data.interface_error}`);
  }
  if (!data.interfaces || data.interfaces.length === 0) {
    warnings.push('No LAN adapters were found. Connect to Wi-Fi or Ethernet, then reopen settings.');
  }
  if (warnings.length) showMessage(warnings.join(' '), true);
}

async function loadSettings() {
  try {
    const data = await window.airplay.getSettings();
    renderSettings(data);
  } catch (error) {
    showMessage(`Could not load settings: ${error.message}`, true);
  }
}

async function refreshStatus() {
  try {
    const state = await window.airplay.getState();
    const status = state.status || {};
    const label = status.state || 'Unknown';
    $('receiver-status').textContent = label;
    $('state-indicator').classList.toggle('ready', label === 'Ready');
    $('state-indicator').classList.toggle('failed', label === 'Failed');
    $('receiver-error').textContent = status.error || state.settingsError || '';
    $('receiver-error').hidden = !$('receiver-error').textContent;
    const allowed = {
      start: !receiverBusy && ['Stopped', 'Failed'].includes(label),
      stop: !receiverBusy && ['Ready', 'Failed'].includes(label),
      restart: !receiverBusy && label === 'Ready'
    };
    for (const button of document.querySelectorAll('[data-action]')) {
      button.disabled = !allowed[button.dataset.action];
    }
  } catch (error) {
    $('receiver-status').textContent = 'Status unavailable';
    $('receiver-error').textContent = error.message;
    $('receiver-error').hidden = false;
  }
}

$('settings-form').addEventListener('submit', async event => {
  event.preventDefault();
  const delay = Number($('output-delay').value);
  if (!Number.isInteger(delay)) {
    showMessage('Output delay must be a whole number of milliseconds.', true);
    return;
  }
  const payload = {
    settings: {
      name: $('receiver-name').value,
      interface: $('network-interface').value,
      diagnostics: $('diagnostics').checked,
      output_delay_ms: delay
    },
    startup_enabled: $('startup-enabled').checked
  };
  try {
    const data = await window.airplay.saveSettings(payload);
    renderSettings(data);
    showMessage('Settings saved. Receiver start or restart requested.');
    await refreshStatus();
  } catch (error) {
    showMessage(`Could not save settings: ${error.message}`, true);
  }
});

for (const button of document.querySelectorAll('[data-action]')) {
  button.addEventListener('click', async () => {
    receiverBusy = true;
    await refreshStatus();
    showMessage(`${button.dataset.action[0].toUpperCase()}${button.dataset.action.slice(1)} requested…`);
    try {
      await window.airplay.receiverAction(button.dataset.action);
      await new Promise(resolve => setTimeout(resolve, 400));
    } catch (error) {
      showMessage(`Receiver action failed: ${error.message}`, true);
    } finally {
      receiverBusy = false;
      await refreshStatus();
    }
  });
}

$('open-logs').addEventListener('click', async () => {
  try {
    await window.airplay.openLogs();
  } catch (error) {
    showMessage(`Could not open logs: ${error.message}`, true);
  }
});
$('close-settings').addEventListener('click', () => window.airplay.closeSettings());

loadSettings();
refreshStatus();
setInterval(refreshStatus, 1000);
