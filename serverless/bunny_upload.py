"""Retry a single immutable Bunny PUT without resubmitting the RunPod job."""
import json
import random
import re
import time
from urllib.parse import urlsplit


class BunnyUploadError(RuntimeError):
    pass


def safe_reason(text, secrets=()):
    value = str(text)
    for secret in secrets:
        if secret:
            value = value.replace(str(secret), "[REDACTED]")
    value = re.sub(r"https?://[^\s\"<>]+", "[URL]", value)
    value = re.sub(
        r'(?i)((?:accesskey|authorization|password|token|secret|video_key)["\s:=]+)[^\s,;}]+',
        r"\1[REDACTED]", value)
    value = re.sub(r"[A-Za-z0-9_+/=-]{32,}", "[REDACTED_VALUE]", value)
    return re.sub(r"\s+", " ", value).strip()[:600]


def put_with_retry(url, body, headers, *, attempts=5, timeout=(30, 3600),
                   secrets=(), transport=None, sleep=time.sleep, jitter=random.random):
    if transport is None:
        import requests
        transport = requests
    offset = body.tell() if hasattr(body, "tell") else None
    path = urlsplit(url).path
    protected = tuple(headers.values()) + tuple(secrets)
    for attempt in range(1, attempts + 1):
        response = None
        status = None
        retry_after = 0
        try:
            if offset is not None:
                body.seek(offset)
            response = transport.put(url, data=body, headers={
                **headers, "Content-Type": "application/octet-stream",
            }, timeout=timeout, allow_redirects=False)
            status = response.status_code
            if 200 <= status < 300:
                return
            reason = safe_reason(response.text, protected)
            retryable = status in (400, 408, 425, 429) or 500 <= status < 600
            try:
                retry_after = min(60, max(0, int(response.headers.get("Retry-After", "0"))))
            except (ValueError, TypeError):
                pass
        except (transport.exceptions.Timeout, transport.exceptions.ConnectionError) as error:
            reason = safe_reason(type(error).__name__, protected)
            retryable = True
        finally:
            if response is not None:
                response.close()
        retry = retryable and attempt < attempts
        delay = max(retry_after, min(30, 2 ** (attempt - 1)) + jitter()) if retry else 0
        print(json.dumps({
            "event": "bunny_upload_retry" if retry else "bunny_upload_failed",
            "path": path, "http_status": status, "attempt": attempt,
            "max_attempts": attempts, "retry_in_seconds": round(delay, 2),
            "reason": reason,
        }), flush=True)
        if not retry:
            raise BunnyUploadError(
                f"Bunny upload failed: HTTP {status}, attempt {attempt}/{attempts}, "
                f"path {path}, reason {reason}"
            ) from None
        sleep(delay)
