#!/usr/bin/env bash
# Install a dedicated Ubuntu 24.04 build host. Analysis uses the biopack user.
set -euo pipefail
test "$(id -u)" = 0 || { echo 'Run host installation as root; analyses run unprivileged.' >&2; exit 1; }
export DEBIAN_FRONTEND=noninteractive
sed -i 's|http://archive.ubuntu.com|https://archive.ubuntu.com|g; s|http://security.ubuntu.com|https://security.ubuntu.com|g' /etc/apt/sources.list.d/ubuntu.sources
apt-get update
apt-get install -y --no-install-recommends docker.io docker-buildx ca-certificates curl uidmap squashfs-tools fuse3 libfuse3-3 python3-venv
id biopack >/dev/null 2>&1 || useradd --create-home --shell /bin/bash biopack
usermod -aG docker biopack
test -e /etc/subuid && grep -q '^biopack:' /etc/subuid || usermod --add-subuids 100000-165535 biopack
test -e /etc/subgid && grep -q '^biopack:' /etc/subgid || usermod --add-subgids 100000-165535 biopack
mkdir -p /var/lib/biopack
if [[ "$(ps -p 1 -o comm=)" == systemd ]]; then
    systemctl enable --now docker.service
    loginctl enable-linger biopack
fi
if ! docker info >/dev/null 2>&1; then
    nohup dockerd --host=unix:///var/run/docker.sock >/var/lib/biopack/dockerd.log 2>&1 </dev/null &
    for _ in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 1; done
fi
docker info --format '{{.ServerVersion}}'
echo 'Runtime installed. No TCP daemon endpoint was opened.'
