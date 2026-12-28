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

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def raise_for_status(self):
        pass

    def iter_content(self, size):
        yield self.data


class WorkerTest(unittest.TestCase):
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
