"""Now-playing metadata persistence tests."""
import json
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biplist import readPlistFromString, writePlistToString
from PIL import Image
from tray_app.now_playing import (
    clear_now_playing, publish_airplay_progress, publish_dmap_metadata,
    publish_now_playing, publish_now_playing_artwork,
)


class NowPlayingTests(unittest.TestCase):
    def test_extracts_nested_track_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            self.assertTrue(publish_now_playing({
                'params': [{
                    'kMRMediaRemoteNowPlayingInfoTitle': 'A track',
                    'kMRMediaRemoteNowPlayingInfoArtist': 'An artist',
                    'kMRMediaRemoteNowPlayingInfoAlbum': 'An album',
                    'kMRMediaRemoteNowPlayingInfoDuration': 192.5,
                    'kMRMediaRemoteNowPlayingInfoElapsedTime': 48,
                    'kMRMediaRemoteNowPlayingInfoPlaybackRate': 1,
                }]
            }, path))
            stored = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(stored['title'], 'A track')
            self.assertEqual(stored['artist'], 'An artist')
            self.assertEqual(stored['album'], 'An album')
            self.assertEqual(stored['duration'], 192.5)
            self.assertEqual(stored['elapsed'], 48)
            self.assertEqual(stored['playback_rate'], 1)
            self.assertEqual(
                set(stored),
                {'title', 'artist', 'album', 'duration', 'elapsed',
                 'playback_rate', 'updated'})
            self.assertIn('updated', stored)

    def test_extracts_metadata_from_airplay_binary_plist(self):
        body = writePlistToString({
            'params': {
                'params': {
                    'kMRMediaRemoteNowPlayingInfoTitle': 'Binary plist title',
                }
            }
        })
        decoded = readPlistFromString(body)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            self.assertTrue(publish_now_playing(decoded, path))
            stored = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(stored['title'], 'Binary plist title')

    def test_extracts_direct_legacy_metadata_keys(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            self.assertTrue(publish_now_playing({
                'title': 'Direct title',
                'artist': 'Direct artist',
                'album': 'Direct album',
            }, path))
            stored = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(stored['title'], 'Direct title')
            self.assertEqual(stored['artist'], 'Direct artist')
            self.assertEqual(stored['album'], 'Direct album')

    def test_ignores_unrelated_commands_and_invalid_artwork(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            clear_now_playing(path)
            before = path.read_text(encoding='utf-8')
            self.assertFalse(publish_now_playing({'params': {'other': 'value'}}, path))
            self.assertFalse(publish_now_playing(
                {'kMRMediaRemoteNowPlayingInfoArtworkData': b'art'}, path))
            self.assertEqual(path.read_text(encoding='utf-8'), before)

    def test_stores_bounded_artwork_and_resets_it_on_track_change(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            artwork_path = path.with_name('now-playing-artwork.jpg')
            image_data = BytesIO()
            Image.new('RGB', (32, 24), color='teal').save(image_data, format='PNG')
            self.assertTrue(publish_now_playing({
                'kMRMediaRemoteNowPlayingInfoTitle': 'First',
                'kMRMediaRemoteNowPlayingInfoArtworkData': image_data.getvalue(),
            }, path))
            stored = json.loads(path.read_text(encoding='utf-8'))
            self.assertTrue(stored['artwork'])
            with Image.open(artwork_path) as artwork:
                self.assertEqual(artwork.size, (256, 256))

            publish_now_playing({
                'kMRMediaRemoteNowPlayingInfoTitle': 'Second',
            }, path)
            stored = json.loads(path.read_text(encoding='utf-8'))
            self.assertNotIn('artwork', stored)
            self.assertFalse(artwork_path.exists())

    def test_clears_previous_track_at_receiver_start(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            publish_now_playing({'kMRMediaRemoteNowPlayingInfoTitle': 'Old track'}, path)
            clear_now_playing(path)
            cleared = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(set(cleared), {'updated'})
            self.assertFalse(path.with_name('now-playing-artwork.jpg').exists())

    def test_new_track_does_not_inherit_previous_track_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            publish_now_playing({
                'kMRMediaRemoteNowPlayingInfoTitle': 'First',
                'kMRMediaRemoteNowPlayingInfoArtist': 'Old artist',
                'kMRMediaRemoteNowPlayingInfoDuration': 120,
            }, path)
            publish_now_playing({
                'kMRMediaRemoteNowPlayingInfoTitle': 'Second',
            }, path)
            stored = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(stored['title'], 'Second')
            self.assertNotIn('artist', stored)
            self.assertNotIn('duration', stored)

    def test_same_title_with_new_artist_clears_previous_cover_and_position(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            artwork_data = BytesIO()
            Image.new('RGB', (12, 12), color='orange').save(
                artwork_data, format='PNG')
            publish_now_playing({
                'kMRMediaRemoteNowPlayingInfoTitle': 'A track',
                'kMRMediaRemoteNowPlayingInfoArtist': 'First artist',
                'kMRMediaRemoteNowPlayingInfoAlbum': 'First album',
                'kMRMediaRemoteNowPlayingInfoDuration': 120,
            }, path)
            self.assertTrue(publish_now_playing_artwork(
                artwork_data.getvalue(), path))

            publish_now_playing({
                'kMRMediaRemoteNowPlayingInfoArtist': 'Second artist',
                'kMRMediaRemoteNowPlayingInfoAlbum': 'Second album',
            }, path)

            stored = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(stored['title'], 'A track')
            self.assertEqual(stored['artist'], 'Second artist')
            self.assertEqual(stored['album'], 'Second album')
            self.assertNotIn('duration', stored)
            self.assertNotIn('artwork', stored)
            self.assertFalse(path.with_name('now-playing-artwork.jpg').exists())

    def test_extracts_legacy_dmap_title_artist_album_and_duration(self):
        def frame(tag, value):
            return tag + len(value).to_bytes(4, 'big') + value

        payload = b''.join((
            frame(b'minm', b'Legacy title'),
            frame(b'asar', b'Legacy artist'),
            frame(b'asal', b'Legacy album'),
            frame(b'astm', (98500).to_bytes(4, 'big')),
        ))
        data = frame(b'mlit', payload)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            self.assertTrue(publish_dmap_metadata(data, path))
            stored = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(stored['title'], 'Legacy title')
            self.assertEqual(stored['artist'], 'Legacy artist')
            self.assertEqual(stored['album'], 'Legacy album')
            self.assertEqual(stored['duration'], 98.5)

    def test_publishes_sender_progress_including_rtp_timestamp_rollover(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            publish_now_playing({
                'kMRMediaRemoteNowPlayingInfoTitle': 'A track',
                'kMRMediaRemoteNowPlayingInfoDuration': 60,
            }, path)

            self.assertTrue(publish_airplay_progress(
                b' 1000/45100/181000', path))
            stored = json.loads(path.read_text(encoding='utf-8'))
            self.assertAlmostEqual(stored['elapsed'], 14.7)
            self.assertEqual(stored['progress_sequence'], 1)

            start = 0xFFFFFF00
            current = (start + 440) & 0xFFFFFFFF
            stop = (start + 880) & 0xFFFFFFFF
            self.assertTrue(publish_airplay_progress(
                f'{start}/{current}/{stop}', path))
            stored = json.loads(path.read_text(encoding='utf-8'))
            self.assertAlmostEqual(stored['elapsed'], 30)
            self.assertEqual(stored['progress_sequence'], 2)

    def test_ignores_invalid_airplay_progress_timestamps(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            publish_now_playing({
                'kMRMediaRemoteNowPlayingInfoTitle': 'A track',
                'kMRMediaRemoteNowPlayingInfoDuration': 60,
            }, path)
            before = path.read_text(encoding='utf-8')
            self.assertFalse(publish_airplay_progress('1/not-a-time/3', path))
            self.assertFalse(publish_airplay_progress('1/1/1', path))
            self.assertFalse(publish_airplay_progress(
                '1/4294967296/3', path))
            self.assertEqual(path.read_text(encoding='utf-8'), before)

    def test_ignores_airplay_progress_without_track_duration(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            publish_now_playing({
                'kMRMediaRemoteNowPlayingInfoTitle': 'A track',
            }, path)
            before = path.read_text(encoding='utf-8')
            self.assertFalse(publish_airplay_progress('1/2/3', path))
            self.assertEqual(path.read_text(encoding='utf-8'), before)

    def test_ignores_truncated_dmap_and_invalid_external_artwork(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            self.assertFalse(publish_dmap_metadata(b'mlit\x00\x00\x00\x08minm', path))
            self.assertFalse(publish_now_playing_artwork(b'not an image', path))
            self.assertFalse(path.exists())

    def test_discards_late_artwork_for_a_different_track(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            publish_now_playing({
                'kMRMediaRemoteNowPlayingInfoTitle': 'Current song',
                'kMRMediaRemoteNowPlayingInfoArtist': 'Current artist',
            }, path)
            image_data = BytesIO()
            Image.new('RGB', (12, 12), color='purple').save(
                image_data, format='PNG')
            self.assertFalse(publish_now_playing_artwork(
                image_data.getvalue(), path, expected_title='Previous song',
                expected_artist='Previous artist'))
            self.assertFalse(path.with_name('now-playing-artwork.jpg').exists())

    def test_sender_artwork_wins_over_a_late_online_result(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            publish_now_playing({
                'kMRMediaRemoteNowPlayingInfoTitle': 'Current song',
                'kMRMediaRemoteNowPlayingInfoArtist': 'Current artist',
            }, path)
            sender_art = BytesIO()
            Image.new('RGB', (12, 12), color='red').save(
                sender_art, format='PNG')
            lookup_art = BytesIO()
            Image.new('RGB', (12, 12), color='blue').save(
                lookup_art, format='PNG')
            self.assertTrue(publish_now_playing_artwork(
                sender_art.getvalue(), path))
            self.assertFalse(publish_now_playing_artwork(
                lookup_art.getvalue(), path, expected_title='Current song',
                expected_artist='Current artist', expected_album='',
                only_if_missing=True))
            with Image.open(path.with_name('now-playing-artwork.jpg')) as image:
                self.assertGreater(image.getpixel((128, 128))[0], 200)

    def test_missing_cached_image_can_be_fetched_again(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'now-playing.json'
            publish_now_playing({
                'kMRMediaRemoteNowPlayingInfoTitle': 'Current song',
                'kMRMediaRemoteNowPlayingInfoArtist': 'Current artist',
            }, path)
            image_data = BytesIO()
            Image.new('RGB', (12, 12), color='blue').save(
                image_data, format='PNG')
            self.assertTrue(publish_now_playing_artwork(
                image_data.getvalue(), path))
            artwork_path = path.with_name('now-playing-artwork.jpg')
            artwork_path.unlink()

            self.assertTrue(publish_now_playing_artwork(
                image_data.getvalue(), path, expected_title='Current song',
                expected_artist='Current artist', expected_album='',
                only_if_missing=True))
            self.assertTrue(artwork_path.exists())


if __name__ == '__main__':
    unittest.main()
