FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir runpod==1.10.1 && pip check
COPY handler.py /handler.py
COPY full_pipeline.py /full_pipeline.py
COPY upload_pool.py /upload_pool.py
COPY bunny_upload.py /bunny_upload.py
CMD ["python", "-u", "/handler.py"]
