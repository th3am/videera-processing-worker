"""Bounded file uploads with non-sensitive timing and actual concurrency metrics."""
import concurrent.futures
import threading
import time


def normalize_concurrency(value=6):
    if isinstance(value, bool):
        raise ValueError("Upload concurrency must be an integer")
    try:
        count = int(value)
    except (ValueError, TypeError, OverflowError) as error:
        raise ValueError("Upload concurrency must be an integer") from error
    if isinstance(value, float) and not value.is_integer():
        raise ValueError("Upload concurrency must be an integer")
    return max(1, min(64, count))


def upload_files(files, upload, concurrency, progress):
    concurrency = normalize_concurrency(concurrency)
    lock = threading.Lock()
    active = 0
    peak = 0
    started = time.monotonic()

    def tracked_upload(file):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            upload(file)
        finally:
            with lock:
                active -= 1

    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(tracked_upload, file) for file in files]
        for n, future in enumerate(concurrent.futures.as_completed(futures)):
            future.result()
            progress(n + 1, len(files))
    return {
        "upload_concurrency": concurrency,
        "peak_active_uploads": peak,
        "uploaded_files": len(files),
        "upload_seconds": round(time.monotonic() - started, 3),
    }
