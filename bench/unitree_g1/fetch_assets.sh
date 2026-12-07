#!/bin/sh
set -eu
dir=$(cd "$(dirname "$0")" && pwd)
[ -f "$dir/assets/g1_mjx.xml" ] && exit 0
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git clone -q --depth 1 --filter=blob:none --sparse https://github.com/google-deepmind/mujoco_menagerie.git "$tmp"
git -C "$tmp" sparse-checkout set unitree_g1
mkdir -p "$dir/assets"
cp -R "$tmp/unitree_g1/." "$dir/assets/"
