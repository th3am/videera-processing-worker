import io
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import handler


class Response:
    def __init__(self, data=b""):
        self.data = data
        self.status_code = 200
        self.text = ""
        self.headers = {}

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def raise_for_status(self):
        pass

    def iter_content(self, size):
        yield self.data


class WorkerTest(unittest.TestCase):
    def test_full_pipeline_encryption_and_direct_upload(self):
        import json
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        with tempfile.TemporaryDirectory() as directory:
            source = directory + "/source.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "testsrc2=size=320x180:rate=30", "-t", "2",
                            "-c:v", "libx264", "-g", "120", source], check=True)
            with open(source, "rb") as f:
                content = f.read()
            store = {}
            def upload(url, data, **kwargs):
                store[url] = data.read() if hasattr(data, "read") else data
                return Response()
            steps = []
            def add(command):
                steps.append({"command": command, "stage": "normalizing",
                              "from": 2, "to": 80, "seconds": 2})
            add(["-y", "-i", "input", "-c:v", "libx264", "-g", "120", "normalized.mp4"])
            for variant in ["A", "B"]:
                add(["-y", "-i", "normalized.mp4", "-vf",
                     "drawbox=x=10:y=10:w=8:h=8:color=white@0.1:t=fill",
                     "-c:v", "libx264", "-g", "120", variant + ".mp4"])
                add(["-y", "-i", variant + ".mp4", "-map", "0:v:0", "-an",
                     "-c", "copy", "-f", "dash", "-seg_duration", "4",
                     "-use_template", "1", "-use_timeline", "0", "-start_number", "1",
                     "-init_seg_name", variant + "/init.mp4",
                     "-media_seg_name", variant + "/seg-$Number$.m4s", variant + "-manifest.mpd"])
            prefix = "videera-transfer/11111111-1111-4111-8111-111111111111"
            remote = "videos/11111111-1111-4111-8111-111111111111/attempt-11111111-1111-4111-8111-111111111111/dash"
            with patch.dict(os.environ, {"BUNNY_STORAGE_BASE": "https://storage.example",
                                         "BUNNY_STORAGE_ZONE": "test", "BUNNY_API_KEY": "fake"}), \
                    patch("requests.get", return_value=Response(content)), \
                    patch("requests.put", side_effect=upload):
                report = handler.handler({"input": {"mode": "full", "prefix": prefix, "remote": remote,
                    "upload_concurrency": 36,
                    "video_key": "11" * 32, "plan": {"steps": steps, "audio": False,
                    "normalized": "normalized.mp4", "duration": 2, "segment_duration": 4,
                    "stream": {"width": 320, "height": 180}}}})
            base = "https://storage.example/test/"
            self.assertEqual(report["upload_concurrency"], 36)
            self.assertGreaterEqual(report["peak_active_uploads"], 1)
            self.assertLessEqual(report["peak_active_uploads"], report["uploaded_files"])
            result = json.loads(store[base + prefix + "/result.json"])
            self.assertEqual(result["segment_count"], 1)
            self.assertEqual(len(result["keys"]), 3)
            keys = {x["segment_name"]: x["iv"] for x in result["keys"]}
            plain = b""
            for name in ["init.mp4.enc", "A/seg-1.m4s.enc"]:
                decryptor = Cipher(algorithms.AES(bytes.fromhex("11" * 32)),
                                   modes.CTR(bytes.fromhex(keys[name]))).decryptor()
                plain += decryptor.update(store[base + remote + "/" + name]) + decryptor.finalize()
            target = directory + "/decrypted.mp4"
            with open(target, "wb") as f:
                f.write(plain)
            duration = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                                "format=duration", "-of", "csv=p=0", target], text=True)
            self.assertAlmostEqual(float(duration), 2, places=1)

    def test_real_ffmpeg_with_mock_storage(self):
        with tempfile.TemporaryDirectory() as directory:
            path = directory + "/source.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "testsrc2=size=320x180:rate=30", "-t", "1", path], check=True)
            with open(path, "rb") as f:
                source = f.read()
            result = {}

            def upload(url, data, **kwargs):
                result["output"] = data.read()
                return Response()

            with patch.dict(os.environ, {"BUNNY_STORAGE_BASE": "https://storage.example",
                                         "BUNNY_STORAGE_ZONE": "test", "BUNNY_API_KEY": "fake"}), \
                    patch("handler.requests.get", return_value=Response(source)), \
                    patch("handler.requests.put", side_effect=upload):
                value = handler.handler({"input": {
                    "prefix": "videera-transfer/11111111-1111-4111-8111-111111111111",
                    "args": ["-y", "-i", "INPUT", "-vf",
                             "drawbox=x=10:y=10:w=8:h=8:color=white@0.1:t=fill",
                             "-c:v", "libx264", "-preset", "ultrafast", "OUTPUT"],
                }})
            self.assertTrue(value["complete"])
            output = directory + "/output.mp4"
            with open(output, "wb") as f:
                f.write(result["output"])
            duration = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                                "format=duration", "-of", "csv=p=0", output], text=True)
            self.assertAlmostEqual(float(duration), 1, places=1)

    def test_rejects_bad_prefix(self):
        with self.assertRaises(ValueError):
            handler.handler({"input": {"prefix": "../../etc", "args": []}})

    def test_rejects_extra_input(self):
        with self.assertRaises(ValueError):
            handler.handler({"input": {
                "prefix": "videera-transfer/11111111-1111-4111-8111-111111111111",
                "args": ["-i", "https://example.com", "OUTPUT"],
            }})


if __name__ == "__main__":
    unittest.main()
