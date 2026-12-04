"""Best-effort album artwork lookup for tracks without sender-provided art."""
import argparse
from difflib import SequenceMatcher
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import unicodedata
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


SEARCH_URL = 'https://itunes.apple.com/search'
DEEZER_SEARCH_URL = 'https://api.deezer.com/search/track'
ARTWORK_LOG = Path(__file__).resolve().parents[1] / 'runtime' / 'artwork-lookup.log'
TIMEOUT_SECONDS = 4
MAX_SEARCH_BYTES = 1024 * 1024
MAX_ARTWORK_BYTES = 4 * 1024 * 1024
LOGGER = logging.getLogger(__name__)


def _read_https(url, allowed_host, limit):
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname:
        raise ValueError('Artwork lookup returned a non-HTTPS URL')
    if not allowed_host(parsed.hostname.lower()):
        raise ValueError('Artwork lookup returned an unexpected host')

    request = Request(url, headers={'User-Agent': 'Airplay2PC artwork lookup'})
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        final_url = urlsplit(response.geturl())
        if (final_url.scheme != 'https' or not final_url.hostname
                or not allowed_host(final_url.hostname.lower())):
            raise ValueError('Artwork lookup redirected to an unexpected host')
        data = response.read(limit + 1)
    return data if len(data) <= limit else None


def _normalize(value):
    value = value.casefold().translate(str.maketrans({
        'ä': 'ae',
        'ö': 'oe',
        'ü': 'ue',
        'ß': 'ss',
    }))
    normalized = unicodedata.normalize('NFKD', value)
    return ''.join(
        character for character in normalized
        if not unicodedata.combining(character) and character.isalnum())


def _allowed_apple_host(host):
    return host == 'itunes.apple.com'


def _allowed_deezer_api_host(host):
    return host == 'api.deezer.com'


def _allowed_art_host(host):
    return (
        host == 'mzstatic.com' or host.endswith('.mzstatic.com')
        or host == 'dzcdn.net' or host.endswith('.dzcdn.net')
    )


def _artwork_urls(results, title, artist, album):
    wanted_title = _normalize(title)
    wanted_artist = _normalize(artist)
    wanted_album = _normalize(album)
    matches = []
    for result in results:
        if not isinstance(result, dict):
            continue
        if _normalize(str(result.get('trackName') or '')) != wanted_title:
            continue
        candidate_artist = _normalize(str(result.get('artistName') or ''))
        artist_score = SequenceMatcher(None, wanted_artist, candidate_artist).ratio()
        if wanted_artist and artist_score < 0.7:
            continue
        candidate_album = _normalize(str(result.get('collectionName') or ''))
        album_score = SequenceMatcher(None, wanted_album, candidate_album).ratio()
        score = artist_score * 2 + album_score
        artwork_urls = result.get('artworkUrls')
        if not isinstance(artwork_urls, list):
            artwork_urls = [result.get('artworkUrl100')]
        for artwork in artwork_urls:
            if isinstance(artwork, str):
                matches.append((score, artwork))
    matches.sort(key=lambda match: match[0], reverse=True)
    return list(dict.fromkeys(url for _, url in matches))


def _search_apple(title, artist, album):
    queries = []
    if artist:
        queries.append(f'{title} {artist}')
    queries.append(title)
    for query in dict.fromkeys(queries):
        search_url = SEARCH_URL + '?' + urlencode({
            'term': query,
            'entity': 'song',
            'limit': 25,
        })
        try:
            payload = _read_https(
                search_url, _allowed_apple_host, MAX_SEARCH_BYTES)
        except (OSError, ValueError) as exc:
            LOGGER.warning(
                'Apple search failed for %r: %s: %s',
                query, type(exc).__name__, exc)
            continue
        if payload is None:
            continue
        response = json.loads(payload.decode('utf-8'))
        results = response.get('results', []) if isinstance(response, dict) else []
        artwork_urls = _artwork_urls(results, title, artist, album)
        if artwork_urls:
            return artwork_urls
    return []


def _search_deezer(title, artist, album):
    queries = []
    if artist:
        queries.append(f'{title} {artist}')
    queries.append(title)
    for query in dict.fromkeys(queries):
        deezer_url = DEEZER_SEARCH_URL + '?' + urlencode({
            'q': query,
            'limit': 50,
        })
        try:
            payload = _read_https(
                deezer_url, _allowed_deezer_api_host, MAX_SEARCH_BYTES)
        except (OSError, ValueError) as exc:
            LOGGER.warning(
                'Deezer search failed for %r: %s: %s',
                query, type(exc).__name__, exc)
            continue
        if payload is None:
            continue
        response = json.loads(payload.decode('utf-8'))
        results = response.get('data', []) if isinstance(response, dict) else []
        normalized_results = []
        for result in results:
            if not isinstance(result, dict):
                continue
            result_artist = result.get('artist')
            result_album = result.get('album')
            if not isinstance(result_artist, dict) or not isinstance(result_album, dict):
                continue
            normalized_results.append({
                'trackName': result.get('title'),
                'artistName': result_artist.get('name'),
                'collectionName': result_album.get('title'),
                'artworkUrls': [
                    url for url in (
                        result_album.get('cover_xl'),
                        result_album.get('cover_big'),
                        result_album.get('cover_medium'),
                        result_album.get('cover'),
                    )
                    if isinstance(url, str)
                ],
            })
        artwork_urls = _artwork_urls(normalized_results, title, artist, album)
        if artwork_urls:
            return artwork_urls
    return []


def _download_artwork(urls):
    for url in urls:
        high_resolution_url = url.replace('/100x100bb.', '/600x600bb.')
        candidates = [high_resolution_url]
        if high_resolution_url != url:
            candidates.append(url)
        for candidate in candidates:
            try:
                image = _read_https(
                    candidate, _allowed_art_host, MAX_ARTWORK_BYTES)
            except (OSError, ValueError) as exc:
                LOGGER.info(
                    'Artwork image request failed (%s): %s',
                    type(exc).__name__, exc)
                continue
            if image is not None:
                return image
    return None


def lookup_artwork(title, artist='', album=''):
    """Return bounded artwork bytes for a matching track, or None."""
    title = title.strip()
    artist = artist.strip()
    album = album.strip()
    if not title:
        return None

    providers = (
        ('Apple', lambda: _search_apple(title, artist, album)),
        ('Deezer', lambda: _search_deezer(title, artist, album)),
    )
    for provider, search in providers:
        try:
            urls = search()
        except (OSError, ValueError) as exc:
            LOGGER.warning(
                '%s search failed for %r: %s: %s',
                provider, title, type(exc).__name__, exc)
            continue
        if not urls:
            continue
        image = _download_artwork(urls)
        if image is not None:
            LOGGER.info('Fetched %s artwork for %r', provider, title)
            return image
    LOGGER.warning(
        'No matching artwork found for title=%r artist=%r album=%r',
        title, artist, album)
    return None


def main():
    ARTWORK_LOG.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        handlers=[RotatingFileHandler(
            ARTWORK_LOG, maxBytes=500_000, backupCount=2, encoding='utf-8')],
        format='%(asctime)s %(levelname)s %(message)s')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('title')
    parser.add_argument('artist', nargs='?', default='')
    parser.add_argument('album', nargs='?', default='')
    args = parser.parse_args()

    artwork = lookup_artwork(args.title, args.artist, args.album)
    if artwork is None:
        print(json.dumps({'found': False}))
        return
    from tray_app.now_playing import publish_now_playing_artwork
    published = publish_now_playing_artwork(
        artwork, expected_title=args.title, expected_artist=args.artist,
        expected_album=args.album, only_if_missing=True)
    if not published:
        LOGGER.info(
            'Artwork for %r was not published because the track changed '
            'or another cover is already present', args.title)
    print(json.dumps({'found': published}))


if __name__ == '__main__':
    main()
