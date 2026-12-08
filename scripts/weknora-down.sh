#!/bin/sh
set -eu
cd "$(dirname "$0")/../weknora"
docker compose down --volumes
