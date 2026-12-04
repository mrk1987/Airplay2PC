"""Online cover lookup matching and URL validation tests."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tray_app.artwork_lookup import (
    _allowed_apple_host, _read_https, lookup_artwork,
)


class FakeResponse:
    def __init__(self, data, url):
        self.data = data
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def geturl(self):
        return self.url

    def read(self, limit):
        return self.data[:limit]


class ArtworkLookupTests(unittest.TestCase):
    def test_fetches_art_for_matching_title_and_artist_over_https(self):
        artwork_url = (
            'https://is1-ssl.mzstatic.com/image/thumb/id/100x100bb.jpg')
        search = json.dumps({
            'results': [
                {
                    'trackName': 'Song (Live)',
                    'artistName': 'Example Artist',
                    'collectionName': 'Album',
                    'artworkUrl100': artwork_url,
                },
                {
                    'trackName': 'Example Song',
                    'artistName': 'Example Artist',
                    'collectionName': 'Album',
                    'artworkUrl100': artwork_url,
                },
            ]
        }).encode()
        high_res = artwork_url.replace('/100x100bb.', '/600x600bb.')
        with patch(
                'tray_app.artwork_lookup.urlopen',
                side_effect=[
                    FakeResponse(search, 'https://itunes.apple.com/search'),
                    FakeResponse(b'cover bytes', high_res),
                ]) as open_url:
            self.assertEqual(
                lookup_artwork('Example Song', 'Example Artist', 'Album'),
                b'cover bytes')
        search_request = open_url.call_args_list[0].args[0]
        self.assertIn('Example+Artist', search_request.full_url)
        self.assertEqual(
            open_url.call_args_list[1].args[0].full_url, high_res)

    def test_title_only_search_matches_unicode_transliteration(self):
        image_url = (
            'https://is1-ssl.mzstatic.com/image/thumb/id/100x100bb.jpg')
        matching = json.dumps({
            'results': [{
                'trackName': 'Blick Zurueck',
                'artistName': 'Example Artist',
                'collectionName': 'Album',
                'artworkUrl100': image_url,
            }]
        }).encode()
        high_res = image_url.replace('/100x100bb.', '/600x600bb.')
        with patch(
                'tray_app.artwork_lookup.urlopen',
                side_effect=[
                    FakeResponse(
                        b'{"results":[]}', 'https://itunes.apple.com/search'),
                    FakeResponse(matching, 'https://itunes.apple.com/search'),
                    FakeResponse(b'cover bytes', high_res),
                ]) as open_url:
            self.assertEqual(
                lookup_artwork(
                    'Blick Zurück', 'Example Artist', 'Album'),
                b'cover bytes')
        self.assertIn(
            'term=Blick+Zur%C3%BCck+Example+Artist',
            open_url.call_args_list[0].args[0].full_url)
        self.assertIn(
            'term=Blick+Zur%C3%BCck',
            open_url.call_args_list[1].args[0].full_url)

    def test_falls_back_to_deezer_when_apple_has_no_matching_art(self):
        deezer_url = (
            'https://cdn-images.dzcdn.net/images/cover/id/'
            '1000x1000-000000-80-0-0.jpg')
        deezer = json.dumps({
            'data': [{
                'title': 'Example Song',
                'artist': {'name': 'Example Artist'},
                'album': {
                    'title': 'Example Album',
                    'cover_xl': deezer_url,
                },
            }]
        }).encode()
        with patch(
                'tray_app.artwork_lookup.urlopen',
                side_effect=[
                    FakeResponse(
                        b'{"results":[]}', 'https://itunes.apple.com/search'),
                    FakeResponse(
                        b'{"results":[]}', 'https://itunes.apple.com/search'),
                    FakeResponse(deezer, 'https://api.deezer.com/search/track'),
                    FakeResponse(b'cover bytes', deezer_url),
                ]) as open_url:
            self.assertEqual(
                lookup_artwork(
                    'Example Song', 'Example Artist', 'Example Album'),
                b'cover bytes')
        self.assertIn(
            'q=Example+Song+Example+Artist',
            open_url.call_args_list[2].args[0].full_url)
        self.assertEqual(
            open_url.call_args_list[3].args[0].full_url, deezer_url)

    def test_retries_deezer_with_title_only_when_artist_query_has_no_match(self):
        deezer_url = (
            'https://cdn-images.dzcdn.net/images/cover/id/'
            '500x500-000000-80-0-0.jpg')
        deezer = json.dumps({
            'data': [{
                'title': 'Example Song',
                'artist': {'name': 'Example Artist'},
                'album': {
                    'title': 'Example Album',
                    'cover_medium': deezer_url,
                },
            }]
        }).encode()
        with patch(
                'tray_app.artwork_lookup.urlopen',
                side_effect=[
                    FakeResponse(
                        b'{"results":[]}', 'https://itunes.apple.com/search'),
                    FakeResponse(
                        b'{"results":[]}', 'https://itunes.apple.com/search'),
                    FakeResponse(
                        b'{"data":[]}', 'https://api.deezer.com/search/track'),
                    FakeResponse(deezer, 'https://api.deezer.com/search/track'),
                    FakeResponse(b'cover bytes', deezer_url),
                ]) as open_url:
            self.assertEqual(
                lookup_artwork(
                    'Example Song', 'Example Artist', 'Example Album'),
                b'cover bytes')
        self.assertIn(
            'q=Example+Song+Example+Artist',
            open_url.call_args_list[2].args[0].full_url)
        self.assertIn(
            'q=Example+Song',
            open_url.call_args_list[3].args[0].full_url)

    def test_falls_back_to_deezer_when_apple_search_is_unavailable(self):
        deezer_url = (
            'https://cdn-images.dzcdn.net/images/cover/id/'
            '500x500-000000-80-0-0.jpg')
        deezer = json.dumps({
            'data': [{
                'title': 'Example Song',
                'artist': {'name': 'Example Artist'},
                'album': {
                    'title': 'Example Album',
                    'cover_medium': deezer_url,
                },
            }]
        }).encode()
        with patch(
                'tray_app.artwork_lookup.urlopen',
                side_effect=[
                    OSError('Apple search is offline'),
                    FakeResponse(
                        b'{"results":[]}', 'https://itunes.apple.com/search'),
                    FakeResponse(deezer, 'https://api.deezer.com/search/track'),
                    FakeResponse(b'cover bytes', deezer_url),
                ]) as open_url:
            self.assertEqual(
                lookup_artwork(
                    'Example Song', 'Example Artist', 'Example Album'),
                b'cover bytes')
        self.assertEqual(open_url.call_count, 4)

    def test_retries_medium_deezer_image_after_large_image_fails(self):
        large_url = (
            'https://cdn-images.dzcdn.net/images/cover/id/'
            '1000x1000-000000-80-0-0.jpg')
        medium_url = large_url.replace('1000x1000', '500x500')
        deezer = json.dumps({
            'data': [{
                'title': 'Example Song',
                'artist': {'name': 'Example Artist'},
                'album': {
                    'title': 'Example Album',
                    'cover_xl': large_url,
                    'cover_medium': medium_url,
                },
            }]
        }).encode()
        with patch(
                'tray_app.artwork_lookup.urlopen',
                side_effect=[
                    FakeResponse(
                        b'{"results":[]}', 'https://itunes.apple.com/search'),
                    FakeResponse(
                        b'{"results":[]}', 'https://itunes.apple.com/search'),
                    FakeResponse(deezer, 'https://api.deezer.com/search/track'),
                    OSError('Large cover unavailable'),
                    FakeResponse(b'medium cover', medium_url),
                ]):
            self.assertEqual(
                lookup_artwork(
                    'Example Song', 'Example Artist', 'Example Album'),
                b'medium cover')

    def test_rejects_similar_title_for_different_artist(self):
        search = json.dumps({
            'results': [{
                'trackName': 'Example Song',
                'artistName': 'Different Artist',
                'artworkUrl100':
                    'https://is1-ssl.mzstatic.com/image/thumb/id/100x100bb.jpg',
            }]
        }).encode()
        with patch(
                'tray_app.artwork_lookup.urlopen',
                side_effect=[
                    FakeResponse(search, 'https://itunes.apple.com/search'),
                    FakeResponse(search, 'https://itunes.apple.com/search'),
                    FakeResponse(
                        b'{"data":[]}', 'https://api.deezer.com/search/track'),
                    FakeResponse(
                        b'{"data":[]}', 'https://api.deezer.com/search/track'),
                ]) as open_url:
            self.assertIsNone(lookup_artwork('Example Song', 'Example Artist'))
        self.assertEqual(open_url.call_count, 4)

    def test_rejects_search_redirect_to_untrusted_host(self):
        with patch(
                'tray_app.artwork_lookup.urlopen',
                return_value=FakeResponse(b'{}', 'https://example.com/')):
            with self.assertRaisesRegex(ValueError, 'unexpected host'):
                _read_https(
                    'https://itunes.apple.com/search',
                    _allowed_apple_host, 1024)


if __name__ == '__main__':
    unittest.main()
