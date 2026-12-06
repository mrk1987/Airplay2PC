const $ = id => document.getElementById(id);
const select = selector => document.querySelector(selector);
let current = {
  volume: 50,
  muted: false,
  duration: 0,
  baseElapsed: 0,
  lastReportedElapsed: null,
  reportedRate: null,
  rate: 0,
  anchoredAt: 0,
  trackKey: null,
  progressSequence: null,
  artworkLookupKey: null,
  artworkRetryAt: 0
};

function time(value) {
  const seconds = Math.max(0, Math.floor(Number(value) || 0));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}

function render(state) {
  const metadata = state.metadata || {};
  $('title').textContent = metadata.title || '';
  $('artist').textContent = [metadata.artist, metadata.album].filter(Boolean).join('  ·  ');
  $('artwork').style.backgroundImage = state.artwork ? `url("${state.artwork}")` : '';
  requestArtwork(metadata, Boolean(state.artwork));
  updateTrackPosition(metadata);
  renderProgress();
  setMiniMode(Boolean(state.miniMode));
}

function requestArtwork(metadata, hasArtwork) {
  const title = metadata.title || '';
  if (hasArtwork || !title) return;

  const key = JSON.stringify([title, metadata.artist || '', metadata.album || '']);
  const now = performance.now();
  if (key === current.artworkLookupKey && now < current.artworkRetryAt) return;
  current.artworkLookupKey = key;
  current.artworkRetryAt = now + 30000;
  window.airplay.lookupArtwork(metadata)
    .then(found => found ? refresh() : undefined)
    .catch(error => console.error('Artwork lookup failed:', error));
}

function elapsedNow(now = performance.now()) {
  const elapsed = current.baseElapsed +
    Math.max(0, now - current.anchoredAt) / 1000 * current.rate;
  return Math.min(current.duration || Infinity, Math.max(0, elapsed));
}

function updateTrackPosition(metadata) {
  const duration = Number(metadata.duration);
  current.duration = Number.isFinite(duration) && duration > 0 ? duration : 0;
  const trackKey = JSON.stringify([
    metadata.title || '',
    metadata.artist || '',
    metadata.album || '',
    current.duration
  ]);
  const rawElapsed = metadata.elapsed;
  const reportedElapsed = rawElapsed === undefined || rawElapsed === null
    ? null
    : Number(rawElapsed);
  const validElapsed = Number.isFinite(reportedElapsed) && reportedElapsed >= 0
    ? reportedElapsed
    : null;
  const rawRate = metadata.playback_rate;
  const reportedRate = rawRate === undefined || rawRate === null
    ? null
    : Number(rawRate);
  const progressSequence = metadata.progress_sequence === undefined ||
      metadata.progress_sequence === null
    ? null
    : String(metadata.progress_sequence);
  const now = performance.now();

  if (trackKey !== current.trackKey) {
    current.trackKey = trackKey;
    current.baseElapsed = validElapsed || 0;
    current.lastReportedElapsed = validElapsed;
    current.progressSequence = progressSequence;
    current.rate = 0;
    current.anchoredAt = now;
  } else if (validElapsed !== null &&
      (validElapsed !== current.lastReportedElapsed ||
       progressSequence !== null && progressSequence !== current.progressSequence)) {
    current.baseElapsed = validElapsed;
    current.lastReportedElapsed = validElapsed;
    current.progressSequence = progressSequence;
    current.anchoredAt = now;
  }

  current.reportedRate = Number.isFinite(reportedRate) && reportedRate >= 0
    ? Math.min(4, reportedRate)
    : null;
  if (current.duration > 0) {
    current.baseElapsed = Math.min(current.duration, current.baseElapsed);
  }
}

function updatePlayback(audio) {
  const nextRate = current.reportedRate === null
    ? (audio?.available && audio.playing ? 1 : 0)
    : current.reportedRate;
  if (nextRate === current.rate) return;
  current.baseElapsed = elapsedNow();
  current.anchoredAt = performance.now();
  current.rate = nextRate;
}

function renderProgress() {
  const elapsed = elapsedNow();
  $('elapsed').textContent = time(elapsed);
  $('duration').textContent = time(current.duration);
  $('progress').style.width = current.duration
    ? `${Math.min(100, elapsed / current.duration * 100)}%`
    : '0%';
}

function setMiniMode(mini) {
  document.querySelector('.card').classList.toggle('mini', mini);
  document.body.classList.toggle('mini', mini);
  updateResponsiveScale();
  const button = select('[data-window="mode"]');
  button.textContent = mini ? '⤢' : '⤡';
  button.title = mini ? 'Expand player' : 'Switch to mini player';
  button.setAttribute('aria-label', button.title);
}

function updateResponsiveScale() {
  const mini = document.body.classList.contains('mini');
  const horizontalInset = mini ? 36 : 76;
  const baseContentWidth = mini ? 264 : 422;
  const baseHeight = mini ? 112 : 283;
  const availableWidth = Math.max(0, window.innerWidth - horizontalInset);
  const scale = Math.max(
    0.5,
    Math.min(1.8, availableWidth / baseContentWidth, window.innerHeight / baseHeight)
  );
  document.documentElement.style.setProperty('--control-scale', scale.toFixed(2));
}

async function refresh() {
  try {
    const state = await window.airplay.getState();
    render(state);
    const audio = await window.airplay.audio('get');
    updatePlayback(audio);
    renderProgress();
    const connected = state.status?.state === 'Ready' &&
      audio?.connected === true && !audio?.connection_error;
    $('status').classList.toggle('connected', connected);
    $('status').title = audio?.connection_error
      ? `AirPlay status unavailable: ${audio.connection_error}`
      : (connected ? 'AirPlay connected' : 'AirPlay not connected');
    $('status').setAttribute('aria-label', $('status').title);
    if (audio && audio.available === true && Number.isFinite(Number(audio.volume)) &&
        !document.activeElement.matches('#volume')) {
      current.volume = Math.round(audio.volume * 100);
      current.muted = Boolean(audio.muted);
      $('volume').value = current.volume;
      $('volume').style.setProperty('--volume', `${current.volume}%`);
      $('volume-value').textContent = `${current.volume}%`;
      $('mute').textContent = current.muted ? '🔇' : '🔊';
      $('mute').disabled = false;
    } else {
      $('volume-value').textContent = '—';
      $('mute').disabled = true;
    }
  } catch (error) {
    console.error(error);
    $('status').classList.remove('connected');
    $('status').title = 'AirPlay status unavailable';
    $('status').setAttribute('aria-label', $('status').title);
  }
}

select('[data-window="minimize"]').onclick = () => window.airplay.windowAction('minimize');
select('[data-window="maximize"]').onclick = () => window.airplay.windowAction('maximize');
select('[data-window="close"]').onclick = () => window.airplay.windowAction('close');
select('[data-window="settings"]').onclick = () => window.airplay.windowAction('settings');
select('[data-window="mode"]').onclick = () => window.airplay.windowAction('toggle-mode');
window.airplay.onModeChanged(setMiniMode);
window.addEventListener('resize', updateResponsiveScale);
$('volume').oninput = event => {
  current.volume = Number(event.target.value);
  event.target.style.setProperty('--volume', `${current.volume}%`);
  $('volume-value').textContent = `${current.volume}%`;
  window.airplay.audio('set-volume', current.volume / 100).catch(console.error);
};
$('mute').onclick = () => window.airplay.audio('toggle-mute').then(refresh).catch(console.error);
const resizeGrip = select('.resize-grip');
let resizeStartY = null;
resizeGrip.addEventListener('pointerdown', event => {
  event.preventDefault();
  resizeStartY = event.screenY;
  resizeGrip.setPointerCapture(event.pointerId);
  window.airplay.resizeStart();
});
resizeGrip.addEventListener('pointermove', event => {
  if (resizeStartY !== null && event.buttons === 1) {
    window.airplay.resizeHeight(event.screenY - resizeStartY);
  }
});
const finishResize = () => { resizeStartY = null; };
resizeGrip.addEventListener('pointerup', finishResize);
resizeGrip.addEventListener('pointercancel', finishResize);
updateResponsiveScale();
setInterval(refresh, 500);
setInterval(renderProgress, 250);
refresh();
