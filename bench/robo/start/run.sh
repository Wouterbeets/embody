#!/bin/sh
cd "$(dirname "$0")"
while true; do
  python3 stand.py >> stand.log 2>&1
  echo "$(date -u +%FT%TZ) stand.py exited $?, restarting" >> stand.log
  sleep 1
done
