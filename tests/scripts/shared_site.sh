#!/bin/sh
# Spielt „setup_shared_host.sh webseite“ gegen einen lokalen Zertifikatsserver (Pebble) durch:
# Fehlschläge, Rücknahme, Erfolg, Wiederholung und Erneuerung. Nur auf Wegwerfsystemen und als
# root: Das Skript ersetzt /etc/letsencrypt/cli.ini. Aufruf: shared_site.sh PEBBLE_ORDNER HOST STATUS
# STATUS ist die erwartete Antwort mit richtigem Passwort.
set -eu
pebble=$1 host=$2 expected=$3
setup="$(dirname "$0")/../../scripts/setup_shared_host.sh"
link=/etc/nginx/sites-enabled/zz-datenstream.conf
passwords=/etc/nginx/datenstream.htpasswd
work=$(mktemp -d)
jobs_running=
trap 'for job in $jobs_running; do kill "$job" 2> /dev/null || :; done' EXIT

check() { echo "-- $1"; shift; "$@" || { echo "NICHT ERFÜLLT: $*" >&2; exit 1; }; }
status() { curl -sk --noproxy '*' --resolve "$host:443:127.0.0.1" -o /dev/null -w '%{http_code}' "$@"; }
neighbour() { [ "$(curl -s --noproxy '*' -H 'Host: nachbar.example.org' http://127.0.0.1/)" = nachbar ]; }
absent() { [ ! -e "$1" ]; }
failed() { ! HTTPS_LISTEN="$1" "$setup" webseite "$host" ci@example.org > "$work/log" 2>&1; }
says() { grep -q "$1" "$work/log"; }
fingerprint() { openssl x509 -noout -fingerprint -sha256; }
served() { openssl s_client -connect 127.0.0.1:443 -servername "$host" < /dev/null 2> /dev/null | fingerprint; }
is() { [ "$1" = "$2" ]; }
rolled_back() {
    check "Seite abgeschaltet" absent "$link"
    check "kein verwaistes Passwort" absent "$passwords"
    check "nginx weiter gültig" nginx -tq
    check "andere Seite antwortet" neighbour
}

grep -q "$host" /etc/hosts || echo "127.0.0.1 $host" >> /etc/hosts
mkdir -p /etc/letsencrypt/renewal-hooks/deploy
printf 'server = https://127.0.0.1:14000/dir\nno-verify-ssl = true\n' > /etc/letsencrypt/cli.ini
printf '#!/bin/sh\ntouch %s/fremd\n' "$work" > /etc/letsencrypt/renewal-hooks/deploy/fremd
chmod +x /etc/letsencrypt/renewal-hooks/deploy/fremd

echo "== Zertifikatsserver nicht erreichbar"
check "bricht ab" failed 127.0.0.1:443
check "nennt die Ursache" says "Kein Zertifikat erhalten"
rolled_back

python3 -c 'import json, sys
config = json.load(open(sys.argv[1] + "/test/config/pebble-config.json"))
config["pebble"].update(httpPort=80, certificate=sys.argv[1] + "/test/certs/localhost/cert.pem", privateKey=sys.argv[1] + "/test/certs/localhost/key.pem")
json.dump(config, open(sys.argv[2], "w"))' "$pebble" "$work/pebble.json"
PEBBLE_VA_NOSLEEP=1 PEBBLE_WFE_NONCEREJECT=0 "$pebble/app" -config "$work/pebble.json" > "$work/pebble.log" 2>&1 &
jobs_running=$!
# Belegt Port 443 auf einer anderen Adresse: „nginx -t“ bemerkt das nicht.
python3 -c 'import socket, time
s = socket.socket(); s.bind(("127.0.0.3", 443)); s.listen(); time.sleep(600)' &
jobs_running="$jobs_running $!"
sleep 3

echo "== Port 443 lässt sich nicht belegen"
check "bricht ab" failed 443
check "nennt die Ursache" says "antwortet nicht mit ihrem Zertifikat"
check "Zertifikat ist trotzdem da" test -s "/etc/letsencrypt/live/$host/fullchain.pem"
check "fremde Zertifikatsskripte liefen nicht" absent "$work/fremd"
rolled_back

echo "== Erfolg"
HTTPS_LISTEN=127.0.0.1:443 "$setup" webseite "$host" ci@example.org > "$work/log" 2>&1 || { cat "$work/log"; exit 1; }
password=$(sed -n 's/.*Passwort \([A-Za-z0-9]\{24\}\)$/\1/p' "$work/log")
check "Passwort wird angezeigt" test -n "$password"
check "ohne Passwort gesperrt" is "$(status "https://$host/")" 401
check "falsches Passwort gesperrt" is "$(status -u datenstream:falsch "https://$host/")" 401
check "richtiges Passwort" is "$(status -u "datenstream:$password" "https://$host/")" "$expected"
check "andere Seite antwortet" neighbour

echo "== Wiederholung"
HTTPS_LISTEN=127.0.0.1:443 "$setup" webseite "$host" ci@example.org > "$work/log" 2>&1
if says "$password"; then echo "Passwort erneut angezeigt" >&2; exit 1; fi
check "Passwort gilt weiter" is "$(status -u "datenstream:$password" "https://$host/")" "$expected"
# Ein fremder Dienst auf dem Zielport: Die laufende Seite muss unverändert bleiben.
python3 -m http.server --bind 127.0.0.1 8099 > /dev/null 2>&1 &
jobs_running="$jobs_running $!"
sleep 1
export SHARED_PORT=8099
check "fremder Zielport wird abgelehnt" failed 127.0.0.1:443
unset SHARED_PORT
check "danach läuft die Seite wie zuvor" is "$(status -u "datenstream:$password" "https://$host/")" "$expected"

echo "== Erneuerung"
before=$(served)
certbot renew --cert-name "$host" --force-renewal --no-random-sleep-on-renew > "$work/log" 2>&1 || { cat "$work/log"; exit 1; }
sleep 2
check "neues Zertifikat" test "$before" != "$(fingerprint < "/etc/letsencrypt/live/$host/fullchain.pem")"
check "nginx liefert es aus" is "$(served)" "$(fingerprint < "/etc/letsencrypt/live/$host/fullchain.pem")"
printf '%s' "$password" > /run/datenstream-test-password
echo "Bestanden"
