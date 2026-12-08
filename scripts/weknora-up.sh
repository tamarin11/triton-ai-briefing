#!/bin/sh
set -eu
cd "$(dirname "$0")/../weknora"
docker info >/dev/null
if [ ! -f .env ]; then
    umask 077
    tmp=$(mktemp .env.tmp.XXXXXX)
    trap 'rm -f "$tmp"' EXIT
    jwt=$(openssl rand -hex 32)
    aes=$(openssl rand -hex 16)
    {
        sed '/^JWT_SECRET=$/d; /^SYSTEM_AES_KEY=$/d' .env.example
        printf 'JWT_SECRET=%s\nSYSTEM_AES_KEY=%s\n' "$jwt" "$aes"
    } > "$tmp"
    ln "$tmp" .env || [ -f .env ]
    rm -f "$tmp"
    trap - EXIT
fi
docker compose up -d --wait --wait-timeout 180
exec ../scripts/weknora-health.sh
