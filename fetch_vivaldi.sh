#!/bin/sh
# Brings the newest stable Vivaldi for Linux into a folder of its own, checked against the list of its repository.
set -eu
repo=https://repo.vivaldi.com/archive/deb
home="${XDG_DATA_HOME:-$HOME/.local/share}/fish-vivaldi"
newest=$(curl -fsS "$repo/dists/stable/main/binary-amd64/Packages" | awk -v RS= '
  /^Package: vivaldi-stable\n/ { v = f = h = ""; n = split($0, line, "\n")
    for (i = 1; i <= n; i++) { split(line[i], a, ": "); if (a[1] == "Version") v = a[2]; if (a[1] == "Filename") f = a[2]; if (a[1] == "SHA256") h = a[2] }
    print v, f, h }' | sort -V | tail -n 1)
version=${newest%% *}; rest=${newest#* }; file=${rest%% *}; sum=${rest#* }
[ -n "$version" ] && [ -n "$file" ] && [ -n "$sum" ]
[ "$(cat "$home/version" 2>/dev/null || true)" = "$version" ] && [ -x "$home/app/opt/vivaldi/vivaldi-bin" ] && exit 0
mkdir -p "$home"
work=$(mktemp -d "$home/new.XXXXXX")
trap 'rm -rf "$work"' EXIT
curl -fsSL -o "$work/vivaldi.deb" "$repo/$file"
echo "$sum  $work/vivaldi.deb" | sha256sum -c - >/dev/null
dpkg-deb -x "$work/vivaldi.deb" "$work/app"
chmod -s "$work/app/opt/vivaldi/vivaldi-sandbox"
rm -rf "$home/app"
mv "$work/app" "$home/app"
echo "$version" > "$home/version"
echo "Vivaldi $version"
