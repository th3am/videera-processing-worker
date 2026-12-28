FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir runpod==1.10.1 requests==2.32.5
COPY handler.py /handler.py
CMD ["python", "-u", "/handler.py"]
