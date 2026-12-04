"""Bounded, local now-playing metadata shared by the receiver and tray UI."""
from io import BytesIO
import json
import math
import os
from pathlib import Path
import threading
import time

from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parents[1]
NOW_PLAYING_PATH = ROOT / 'runtime/now-playing.json'
ARTWORK_PATH = ROOT / 'runtime/now-playing-artwork.jpg'
FIELD_LIMITS = {'title': 256, 'artist': 256, 'album': 256}
INFO_KEYS = {
    'title': 'kMRMediaRemoteNowPlayingInfoTitle',
    'artist': 'kMRMediaRemoteNowPlayingInfoArtist',
    'album': 'kMRMediaRemoteNowPlayingInfoAlbum',
    'duration': 'kMRMediaRemoteNowPlayingInfoDuration',
    'elapsed': 'kMRMediaRemoteNowPlayingInfoElapsedTime',
    'playback_rate': 'kMRMediaRemoteNowPlayingInfoPlaybackRate',
    'artwork_data': 'kMRMediaRemoteNowPlayingInfoArtworkData',
}
LEGACY_INFO_KEYS = {
    'title': ('kMRMediaRemoteNowPlayingInfoTitle', 'title'),
    'artist': ('kMRMediaRemoteNowPlayingInfoArtist', 'artist'),
    'album': ('kMRMediaRemoteNowPlayingInfoAlbum', 'album'),
}
_WRITE_LOCK = threading.RLock()
_MAX_ARTWORK_BYTES = 8 * 1024 * 1024
_MAX_ARTWORK_PIXELS = 40_000_000


def _find_info(value, depth=0):
    if depth > 8:
        return None
    if isinstance(value, dict):
        if any(key in value for key in INFO_KEYS.values()) or any(
                key in value for key in ('title', 'artist', 'album')):
            return value
        for nested in value.values():
            found = _find_info(nested, depth + 1)
            if found is not None:
                return found
    elif isinstance(value, (list, tuple)):
        for nested in value:
            found = _find_info(nested, depth + 1)
            if found is not None:
                return found
    return None


def _text(value, limit):
    if isinstance(value, bytes):
        value = value.decode('utf-8', errors='replace')
    if not isinstance(value, str):
        return None
    value = ''.join(ch for ch in value if ch.isprintable()).strip()
    return value[:limit] if value else ''


def _number(value, *, maximum):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= maximum:
        return None
    return value


def _artwork_path(path):
    return Path(path).with_name('now-playing-artwork.jpg')


def _remove_artwork(path):
    try:
        Path(path).unlink()
    except FileNotFoundError:
        pass


def _write_artwork(data, path):
    if not isinstance(data, bytes) or not data or len(data) > _MAX_ARTWORK_BYTES:
        return False
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    try:
        with Image.open(BytesIO(data)) as source:
            width, height = source.size
            if width <= 0 or height <= 0 or width * height > _MAX_ARTWORK_PIXELS:
                return False
            source.thumbnail((256, 256), Image.Resampling.LANCZOS)
            artwork = ImageOps.fit(source.convert('RGB'), (256, 256))
            artwork.save(temporary, format='JPEG', quality=86, optimize=True)
        os.replace(temporary, path)
        return True
    except (OSError, ValueError, Image.DecompressionBombError):
        return False
    finally:
        if temporary.exists():
            temporary.unlink()


def _iter_dmap_frames(data, depth=0, frame_count=None):
    if frame_count is None:
        frame_count = [0]
    if depth > 8:
        return
    offset = 0
    while offset + 8 <= len(data):
        frame_count[0] += 1
        if frame_count[0] > 1024:
            return
        tag = data[offset:offset + 4]
        length = int.from_bytes(data[offset + 4:offset + 8], 'big')
        offset += 8
        end = offset + length
        if end > len(data):
            return
        value = data[offset:end]
        if tag in (b'mlit', b'mdcl', b'msrv', b'mlcl'):
            yield from _iter_dmap_frames(value, depth + 1, frame_count)
        else:
            yield tag, value
        offset = end


def publish_dmap_metadata(data, path=NOW_PLAYING_PATH):
    if not isinstance(data, bytes) or len(data) > 1024 * 1024:
        return False
    fields = {}
    for tag, value in _iter_dmap_frames(data):
        if tag in (b'minm', b'asar', b'asal'):
            try:
                text = value.decode('utf-8')
            except UnicodeDecodeError:
                continue
            key = {
                b'minm': INFO_KEYS['title'],
                b'asar': INFO_KEYS['artist'],
                b'asal': INFO_KEYS['album'],
            }[tag]
            fields[key] = text
        elif tag == b'astm' and len(value) in (1, 2, 4, 8):
            milliseconds = int.from_bytes(value, 'big')
            fields[INFO_KEYS['duration']] = milliseconds / 1000
    return publish_now_playing(fields, path) if fields else False


def publish_airplay_progress(value, path=NOW_PLAYING_PATH):
    if isinstance(value, bytes):
        try:
            value = value.decode('ascii')
        except UnicodeDecodeError:
            return False
    if not isinstance(value, str):
        return False
    try:
        start, current, stop = (
            int(part.strip()) for part in value.split('/'))
    except (ValueError, TypeError):
        return False
    if any(not 0 <= timestamp <= 0xFFFFFFFF
           for timestamp in (start, current, stop)):
        return False

    span = (stop - start) & 0xFFFFFFFF
    offset = (current - start) & 0xFFFFFFFF
    if not span:
        return False

    path = Path(path)
    with _WRITE_LOCK:
        metadata = _load(path)
        duration = _number(metadata.get('duration'), maximum=24 * 60 * 60)
        if duration is None or duration <= 0:
            return False
        metadata['elapsed'] = duration * min(offset, span) / span
        sequence = metadata.get('progress_sequence', 0)
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
            sequence = 0
        metadata['progress_sequence'] = sequence + 1
        metadata['updated'] = time.time()
        _write(path, metadata)
    return True


def publish_now_playing_artwork(
        data, path=NOW_PLAYING_PATH, expected_title=None,
        expected_artist=None, expected_album=None, only_if_missing=False):
    path = Path(path)
    with _WRITE_LOCK:
        current = _load(path)
        if expected_title is not None and current.get('title') != expected_title:
            return False
        if (expected_artist is not None
                and (current.get('artist') or '') != expected_artist):
            return False
        if (expected_album is not None
                and (current.get('album') or '') != expected_album):
            return False
        if (only_if_missing and current.get('artwork')
                and _artwork_path(path).is_file()):
            return False
        if not _write_artwork(data, _artwork_path(path)):
            return False
        current['artwork'] = True
        current['updated'] = time.time()
        _write(path, current)
        return True


def _load(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}


def _write(path, value):
    with _WRITE_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + '.tmp')
        try:
            temporary.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
            os.replace(temporary, path)
        finally:
            if temporary.exists():
                temporary.unlink()


def clear_now_playing(path=NOW_PLAYING_PATH):
    path = Path(path)
    with _WRITE_LOCK:
        _remove_artwork(_artwork_path(path))
        _write(path, {'updated': time.time()})


def publish_now_playing(params, path=NOW_PLAYING_PATH):
    info = _find_info(params)
    if info is None:
        return False

    path = Path(path)
    artwork_path = _artwork_path(path)
    with _WRITE_LOCK:
        current = _load(path)
        title_key = INFO_KEYS['title']
        title_value = info.get(title_key, info.get('title'))
        title = _text(title_value, FIELD_LIMITS['title'])
        incoming = {'title': title} if title is not None else {}
        for field in ('artist', 'album'):
            value = _text(
                info.get(INFO_KEYS[field], info.get(LEGACY_INFO_KEYS[field][1])),
                FIELD_LIMITS[field])
            if value is not None:
                incoming[field] = value

        title_changed = (
            'title' in incoming and 'title' in current
            and incoming['title'] != current['title'])
        identity_changed = any(
            field in incoming and field in current
            and incoming[field] != current[field]
            for field in ('title', 'artist', 'album'))
        if title_changed:
            current = {}
            _remove_artwork(artwork_path)
        elif identity_changed:
            for field in ('duration', 'elapsed', 'playback_rate',
                          'progress_sequence', 'artwork'):
                current.pop(field, None)
            _remove_artwork(artwork_path)

        current.update(incoming)
        updated = bool(incoming)
        if incoming.get('title') == '':
            current.pop('artwork', None)
            _remove_artwork(artwork_path)

        for field, maximum in (('duration', 24 * 60 * 60),
                               ('elapsed', 24 * 60 * 60),
                               ('playback_rate', 4)):
            value = _number(info.get(INFO_KEYS[field]), maximum=maximum)
            if value is not None:
                current[field] = value
                updated = True

        artwork_key = INFO_KEYS['artwork_data']
        if artwork_key in info and _write_artwork(info[artwork_key], artwork_path):
            current['artwork'] = True
            updated = True

        if updated:
            current['updated'] = time.time()
            _write(path, current)
        return updated
