import threading
import unittest

from upload_pool import normalize_concurrency, upload_files


class UploadPoolTest(unittest.TestCase):
    def test_36_uploads_really_overlap_without_exceeding_limit(self):
        barrier = threading.Barrier(36)
        seen = []
        lock = threading.Lock()

        def upload(file):
            barrier.wait(timeout=10)
            with lock:
                seen.append(file)

        report = upload_files(list(range(72)), upload, 36, lambda *args: None)
        self.assertEqual(report["upload_concurrency"], 36)
        self.assertEqual(report["peak_active_uploads"], 36)
        self.assertEqual(report["uploaded_files"], 72)
        self.assertEqual(sorted(seen), list(range(72)))

    def test_legacy_default_and_safety_bounds(self):
        self.assertEqual(normalize_concurrency(), 6)
        self.assertEqual(normalize_concurrency("36"), 36)
        self.assertEqual(normalize_concurrency(0), 1)
        self.assertEqual(normalize_concurrency(999), 64)
        for value in [None, True, "oops", 1.5]:
            with self.assertRaises(ValueError):
                normalize_concurrency(value)

    def test_upload_error_prevents_success(self):
        def upload(file):
            raise RuntimeError("Storage unavailable")
        with self.assertRaises(RuntimeError):
            upload_files([1], upload, 36, lambda *args: None)


if __name__ == "__main__":
    unittest.main()
