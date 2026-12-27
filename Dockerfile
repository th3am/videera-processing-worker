FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg openssh-server ca-certificates fonts-dejavu-core \
    && useradd -m -s /bin/bash encoder \
    && mkdir -p /run/sshd \
    && rm -f /etc/ssh/ssh_host_* \
    && rm -rf /var/lib/apt/lists/*
COPY entrypoint.sh /usr/local/bin/videera-entrypoint
RUN sed -i 's/\r$//' /usr/local/bin/videera-entrypoint && chmod 755 /usr/local/bin/videera-entrypoint
EXPOSE 22
ENTRYPOINT ["/usr/local/bin/videera-entrypoint"]
