#!/bin/sh
# Export every version branch of the harness repo ($1) into trees/ next to this script
here=$(cd "$(dirname "$0")" && pwd)
for b in main $(git -C "$1" branch --format='%(refname:short)' | grep '^v'); do
  n=${b#v-}; [ "$b" = main ] && n=base; [ "$b" = v0-fixes ] && n=fixes
  mkdir -p "$here/${2:-trees}/$n"; git -C "$1" archive "$b" hh | tar x -C "$here/${2:-trees}/$n"
done
