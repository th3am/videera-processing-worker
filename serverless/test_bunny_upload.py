import io
import json
import types
import unittest
from contextlib import redirect_stdout

from bunny_upload import BunnyUploadError, put_with_retry, safe_reason


class Response:
    def __init__(self, status, text="", headers=None):
        self.status_code = status
        self.text = text
        self.headers = headers or {}
        self.closed = False

    def close(self):
        self.closed = True


class Timeout(Exception):
    pass


class ConnectionError(Exception):
    pass


def transport(put):
    return types.SimpleNamespace(put=put, exceptions=types.SimpleNamespace(
        Timeout=Timeout, ConnectionError=ConnectionError))


class UploadRetryTest(unittest.TestCase):
    def test_400_then_success_rewinds_file_and_closes_responses(self):
        responses = [Response(400, "Temporary storage rejection"), Response(201)]
        received = []
        def put(url, data, **kwargs):
            received.append(data.read())
            return responses[len(received) - 1]
        sleeps = []
        with redirect_stdout(io.StringIO()):
            put_with_retry("https://storage.example/zone/segment", io.BytesIO(b"whole file"),
                           {"AccessKey": "private"}, transport=transport(put),
                           sleep=sleeps.append, jitter=lambda: 0)
        self.assertEqual(received, [b"whole file", b"whole file"])
        self.assertEqual(sleeps, [1])
        self.assertTrue(all(r.closed for r in responses))

    def test_network_error_rewinds_and_retries(self):
        received = []
        def put(url, data, **kwargs):
            received.append(data.read())
            if len(received) == 1:
                raise Timeout("sensitive transport error")
            return Response(201)
        with redirect_stdout(io.StringIO()):
            put_with_retry("https://storage.example/a", io.BytesIO(b"abc"), {},
                           transport=transport(put), sleep=lambda _: None)
        self.assertEqual(received, [b"abc", b"abc"])

    def test_persistent_400_stops_after_five_attempts_and_redacts_secret(self):
        calls = []
        secret = "do-not-disclose"
        def put(*args, **kwargs):
            calls.append(1)
            return Response(400, "storage rejected " + secret)
        log = io.StringIO()
        with redirect_stdout(log), self.assertRaises(BunnyUploadError) as result:
            put_with_retry("https://storage.example/a", b"data", {"AccessKey": secret},
                           transport=transport(put), sleep=lambda _: None)
        self.assertEqual(len(calls), 5)
        self.assertNotIn(secret, log.getvalue() + str(result.exception))
        self.assertIn("storage rejected", str(result.exception))

    def test_auth_errors_do_not_retry(self):
        calls = []
        def put(*args, **kwargs):
            calls.append(1)
            return Response(403, "Forbidden")
        with redirect_stdout(io.StringIO()), self.assertRaises(BunnyUploadError):
            put_with_retry("https://storage.example/a", b"a", {}, transport=transport(put))
        self.assertEqual(len(calls), 1)

    def test_retry_after_is_respected_and_bounded(self):
        responses = iter([Response(429, headers={"Retry-After": "999"}), Response(201)])
        delays = []
        with redirect_stdout(io.StringIO()):
            put_with_retry("https://storage.example/a", b"a", {},
                           transport=transport(lambda *a, **kw: next(responses)),
                           sleep=delays.append, jitter=lambda: 0)
        self.assertEqual(delays, [60])

    def test_scrubs_urls_and_tokens(self):
        reason = safe_reason('https://example.com/?token=private AccessKey: abc123')
        self.assertNotIn("private", reason)
        self.assertNotIn("abc123", reason)


if __name__ == "__main__":
    unittest.main()
