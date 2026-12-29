#!/bin/bash
# First installation only. Run the reviewed, root-owned copy on the operator TTY.
set +x
set -euo pipefail
set -o noclobber
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
if [[ $EUID != 0 || ! -t 0 ]]; then
    echo "Run the installed copy as root on an interactive terminal." >&2
    exit 1
fi
key=/etc/credstore.encrypted/pocket-id-key
owner=/etc/pocket-id/owner
email=/etc/pocket-id/bootstrap-email
for path in "$key" "$owner" "$email" /var/lib/pocket-id/data /run/pocket-id.sock; do
    if [[ -e $path || -L $path ]]; then
        echo "Existing state at $path. No changes made." >&2
        exit 1
    fi
done
read -r -p 'Initial Pocket ID username: ' username
read -r -p 'Initial Pocket ID email: ' address
if [[ ! $username =~ ^[^[:space:]-][^[:space:]]*$ || ! $address =~ ^[^@[:space:]]+@[^@[:space:]]+$ ]]; then
    echo "Enter one username and one email address." >&2
    exit 1
fi
# The private umask applies to new directories. Preserve any existing store's mode.
mkdir -p /etc/credstore.encrypted /etc/pocket-id
ciphertext=$(mktemp /etc/credstore.encrypted/.pocket-id-key.XXXXXXXX)
trap 'rm -f -- "$ciphertext"' EXIT
# The application reads the file verbatim. Do not append a newline to the key.
openssl rand -hex 32 | tr -d '\n' |
    systemd-creds encrypt --name=pocket-id-key --with-key=host - - >| "$ciphertext"
test -s "$ciphertext"
ln -T "$ciphertext" "$key"
printf '%s\n' "$username" > "$owner"
printf '%s\n' "$address" > "$email"
echo "First-boot files ready. The application key is encrypted for this host."
