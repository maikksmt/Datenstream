#!/bin/sh
# Bereitet den Betrieb ohne Domain vor: .env und ein Zertifikat, das nur für localhost gilt.
# Aufruf im Projektordner des Servers: scripts/init-tunnel.sh. Vorhandenes bleibt erhalten.
set -eu
cd "$(dirname "$0")/.."
umask 077

if [ ! -e .env ]; then
    port=${SHARED_PORT:-8090}
    scripts/init-env.sh .env infrastructure/production.env.example
    # HSTS aus: Es gälte im Browser für jeden anderen Dienst auf localhost mit.
    sed -e 's/^PUBLIC_HOST=$/PUBLIC_HOST=localhost/' \
        -e 's/^TLS_EMAIL=$/TLS_EMAIL=unbenutzt@example.invalid/' \
        -e 's/^RELEASE=$/RELEASE=erster-start/' \
        -e 's/^SECURE_HSTS_SECONDS=.*/SECURE_HSTS_SECONDS=0/' .env > .env.neu
    cat >> .env.neu <<EOF
# Betrieb hinter einem SSH-Tunnel, siehe docs/DEPLOYMENT_SHARED.md
COMPOSE_FILE=compose.yaml:compose.production.yaml:compose.tunnel.yaml
SHARED_PORT=$port
PUBLIC_URL=https://localhost:$port
RECORDINGS_MAX_GB=3
EOF
    mv .env.neu .env
else
    echo ".env existiert bereits und bleibt unverändert."
fi

if [ ! -s secrets/tls/localhost.crt ]; then
    mkdir -p secrets/tls
    # Kein Zertifikat einer Zertifizierungsstelle: Ihm zu vertrauen gilt nur für localhost.
    openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 397 \
        -subj "/CN=localhost/O=Datenstream" -addext "subjectAltName=DNS:localhost" \
        -addext "basicConstraints=critical,CA:FALSE" -addext "extendedKeyUsage=serverAuth" \
        -keyout secrets/tls/localhost.key -out secrets/tls/localhost.crt 2> /dev/null
    echo "Zertifikat für localhost erzeugt, gültig für 397 Tage."
fi
