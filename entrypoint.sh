#!/bin/bash
set -euo pipefail
umask 077
: "${VIDEERA_PUBLIC_KEY:?Missing authorized public key}"
case "$VIDEERA_PUBLIC_KEY" in ssh-ed25519\ *) ;; *) echo 'Expected ed25519 public key' >&2; exit 1;; esac
install -d -m 700 -o encoder -g encoder /home/encoder/.ssh
printf '%s\n' "$VIDEERA_PUBLIC_KEY" > /home/encoder/.ssh/authorized_keys
chown encoder:encoder /home/encoder/.ssh/authorized_keys
chmod 600 /home/encoder/.ssh/authorized_keys
# Generate a fresh host identity; the controller must authenticate it before use.
ssh-keygen -A
mkdir -p /run/sshd
exec /usr/sbin/sshd -D -e -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no -o PermitRootLogin=no
