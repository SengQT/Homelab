#!/usr/bin/env bash
# Rebuild the downloader with fresh yt-dlp / gallery-dl (sites change often).
# Skips if a song/manhwa download is running. Meant to run weekly from cron.
cd "$(dirname "$0")" || exit 1
if pgrep -f "^python3 -I $HOME/.local/bin/(song|manhwa)( |\$)" >/dev/null; then
  echo "download running, skipped"
  exit 0
fi
docker compose build --no-cache --pull -q && docker compose up -d
