#!/bin/bash
# Fetch as a regular user. Verify the release manifest and the selected asset
# before making the binary executable. Never replace an existing file.
set -euo pipefail
umask 077
if [[ $# != 1 || ! -d $1 || $(uname -s) != Linux ]]; then
    echo "Usage on Linux: bash fetch-binary.sh OUTPUT_DIRECTORY" >&2
    exit 2
fi
case "$(uname -m)" in
    aarch64|arm64) arch=arm64 ;;
    x86_64|amd64) arch=amd64 ;;
    *) echo "See the Pocket ID release for other architectures." >&2; exit 2 ;;
esac
out=$(realpath -e -- "$1")
[[ ! -e $out/pocket-id && ! -L $out/pocket-id ]] || { echo "Destination exists." >&2; exit 1; }
manifest="$(dirname -- "$0")/upstream.json"
read -r tag digest < <(python3 -IB -c '
import json, sys
with open(sys.argv[1]) as f:
    meta = json.load(f)
print(meta["tag"], meta["checksums_sha256"])
' "$manifest")
[[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ && $digest =~ ^[0-9a-f]{64}$ ]]
url="https://github.com/pocket-id/pocket-id/releases/download/$tag"
asset="pocket-id_linux_$arch"
work=$(mktemp -d -- "$out/.pocket-id-fetch.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
cd "$work"
curl -q --proto '=https' -fsSL --retry 2 "$url/checksums.txt" -o checksums.txt
printf '%s  checksums.txt\n' "$digest" | sha256sum --check --strict
curl -q --proto '=https' -fsSL --retry 2 "$url/$asset" -o "$asset"
grep -E "^[a-f0-9]{64}  $asset\$" checksums.txt | sha256sum --check --strict
chmod 0700 "$asset"
ln -T "$asset" "$out/pocket-id"
printf 'Verified %s %s\n' "$tag" "$out/pocket-id"
