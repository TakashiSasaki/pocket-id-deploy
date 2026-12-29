#!/bin/sh
# Rebuild the three fixed /img paths in Pocket ID v3.5's manifest.
set -eu
cd "$(dirname "$0")"
mkdir -p img
bg=$(sed -n 's@.*<rect .*fill="\([^"]*\)".*@\1@p' auth.svg)
test -n "$bg"
rsvg-convert -w 512 -h 512 auth.svg -o img/static-logo-rounded-512.png
# Keep the entire symbol inside the central 80% diameter safe circle.
rsvg-convert -w 384 -h 384 --page-width 512 --page-height 512 --left 64 --top 64 \
    --background-color "$bg" auth.svg -o img/static-logo-512.png

# The five paths are nested or disjoint. Even-odd leaves the face and
# padlock transparent so that launchers can tint the mark with a single ink.
paths=$(sed -n 's@.*<path .* d="\(M[^"]*\)".*@\1@p' auth.svg)
test "$(printf '%s\n' "$paths" | wc -l)" -eq 5
cat > img/static-logo.svg <<EOF
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
  <path transform="translate(16 16) scale(.75)" fill-rule="evenodd" d="
$paths"/>
</svg>
EOF
