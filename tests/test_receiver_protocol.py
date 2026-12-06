import importlib.util
from io import BytesIO
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
RECEIVER_DIR = ROOT / 'vendor' / 'airplay2-receiver'
sys.path.insert(0, str(RECEIVER_DIR))
spec = importlib.util.spec_from_file_location(
    'airplay2pc_receiver_test', RECEIVER_DIR / 'ap2-receiver.py')
receiver = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = receiver
spec.loader.exec_module(receiver)


class ReceiverProtocolTests(unittest.TestCase):
    def test_loudness_body_does_not_corrupt_the_next_rtsp_request(self):
        body = b'bplist00\x00loudnessNormalizationEnabled'
        next_request = b'OPTIONS * RTSP/1.0\r\nCSeq: 2\r\n\r\n'
        responses = []
        handler = SimpleNamespace(
            headers={'Content-Length': str(len(body)), 'CSeq': '1'},
            rfile=BytesIO(body + next_request),
            logger=SimpleNamespace(info=lambda message: None),
            command='LOUDNESSNORMALIZATION',
            path='/session',
            version_string=lambda: 'AirTunes/366.0',
            send_response=lambda code: responses.append(('response', code)),
            send_header=lambda key, value: responses.append((key, value)),
            end_headers=lambda: responses.append(('end_headers', None)),
        )

        receiver.AP2Handler.do_LOUDNESSNORMALIZATION(handler)

        self.assertEqual(handler.rfile.read(), next_request)
        self.assertIn(('response', 200), responses)
        self.assertIn(('CSeq', '1'), responses)


if __name__ == '__main__':
    unittest.main()
