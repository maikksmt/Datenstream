#!/bin/sh
# Einziger Befehl, den der SSH-Schlüssel von GitHub Actions auslösen kann. Eintrag in
# ~/.ssh/authorized_keys des Deployment-Kontos, alles in einer Zeile:
#   restrict,command="/PFAD/Datenstream/scripts/deploy_ssh.sh" ssh-ed25519 AAAA… github-actions
set -eu
request=${SSH_ORIGINAL_COMMAND:-}
commit=${request#deploy }
case $commit in
    "$request" | *[!0-9a-f]*) echo "Nicht erlaubt." >&2; exit 2 ;;
esac
[ "${#commit}" -eq 40 ] || { echo "Nicht erlaubt." >&2; exit 2; }
exec "$(dirname "$0")/deploy.sh" "$commit"
