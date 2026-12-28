import os
import re
import subprocess
import tempfile
import requests
import runpod


def handler(job):
    data = job["input"]
    if data.get("mode") == "full":
        from full_pipeline import process
        return process(data)
    prefix = data["prefix"]
    if not re.fullmatch(r"videera-transfer/[a-f0-9-]{36}", prefix):
        raise ValueError("Invalid transfer prefix")
    args = data["args"]
    if not isinstance(args, list) or not all(isinstance(x, str) for x in args):
        raise ValueError("Invalid encode specification")
    # Only trusted Videera-generated FFmpeg arguments; never execute a shell.
    allowed = {"-y", "-i", "-map", "-vf", "-c:v", "-preset", "-crf",
               "-x264-params", "-c:a", "-b:a", "-ar", "-movflags",
               "-af", "-an", "-progress", "-nostats", "-pix_fmt"}
    flags = {"-y", "-an", "-nostats"}
    rebuilt = []
    n = 0
    while n < len(args) - 1:
        key = args[n]
        if key not in allowed:
            raise ValueError("Unsupported encode option")
        rebuilt.append(key)
        n += 1
        if key not in flags:
            value = args[n]
            if key == "-i" and value != "INPUT":
                raise ValueError("Invalid source")
            if key == "-vf":
                if not re.fullmatch(r"[a-zA-Z0-9_ ,.:='*/+()@\\-]+", value):
                    raise ValueError("Invalid filter characters")
                filters = re.findall(r"(?:^|,)\s*([a-zA-Z_]+)(?:=|$)", value)
                if not filters or any(x not in {"scale", "fps", "drawbox", "null"} for x in filters):
                    raise ValueError("Unsupported filter")
            rebuilt.append(value)
            n += 1
    if args[-1] != "OUTPUT":
        raise ValueError("Invalid destination")
    base = os.environ["BUNNY_STORAGE_BASE"].rstrip("/")
    zone = os.environ["BUNNY_STORAGE_ZONE"]
    headers = {"AccessKey": os.environ["BUNNY_API_KEY"]}
    url = base + "/" + zone + "/" + prefix
    with tempfile.TemporaryDirectory() as work:
        source, output = work + "/input", work + "/output.mp4"
        with requests.get(url + "/input", headers=headers, stream=True, timeout=(30, 3600)) as r:
            r.raise_for_status()
            with open(source, "wb") as f:
                for chunk in r.iter_content(1024 * 1024):
                    f.write(chunk)
        rebuilt = [source if x == "INPUT" else x for x in rebuilt]
        subprocess.run(["ffmpeg", *rebuilt, output], check=True, timeout=39000,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(output, "rb") as f:
            r = requests.put(url + "/output.mp4", data=f, headers=headers, timeout=(30, 3600))
            r.raise_for_status()
    return {"complete": True}


if __name__ == "__main__":
    runpod.serverless.start({"handler": handler})
