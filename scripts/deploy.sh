#!/bin/sh
# Rollt einen Stand von origin/main auf diesem Server aus.
# Aufruf im Projektordner des Servers: scripts/deploy.sh [COMMIT]
#
# Reihenfolge: prüfen, sichern, bauen, umschalten, Zustand prüfen. Scheitert der neue Stand
# und brachte er keine Migration mit, läuft danach wieder der vorige.
# Einzelheiten stehen nur in der Protokolldatei auf dem Server: Die Ausgabe dieses Skripts
# erscheint bei Deployments über GitHub Actions in einem öffentlichen Protokoll.
set -eu

# Erst ins Protokoll: Nach einem Verbindungsabbruch geht die Ausgabe ins Leere.
say() { echo "== $1" >> "$log" || :; printf '%s %s\n' "$(date -u +%H:%M:%S)" "$1" 2> /dev/null || :; }
fail() { say "Abbruch: $1" >&2; exit 1; }
setting() { sed -n "s/^$1=//p" .env | tail -n 1; }
# Ersetzt RELEASE, ohne andere Werte anzufassen oder .env je halb zu schreiben.
set_release() {
    # Bei voller Platte bleibt die bisherige Datei mit allen Zugangsdaten unberührt.
    (umask 077 && sed "s/^RELEASE=.*/RELEASE=$1/" .env > .env.neu) &&
        [ "$(wc -l < .env.neu)" -eq "$(wc -l < .env)" ] && mv .env.neu .env
}
start() {
    git checkout --quiet --detach "$1" >> "$log" 2>&1 || return 1
    set_release "$1" || return 1
    docker compose up -d --remove-orphans --wait --wait-timeout 300 >> "$log" 2>&1
}

migrations_differ() {
    [ -n "$(git diff --name-only "$1" "$2" -- 'backend/apps/*/migrations/*.py')" ]
}

# Als Funktion, weil git checkout diese Datei während der Ausführung austauscht.
main() {
    # Ein abgebrochener Actions-Lauf darf kein halbes Deployment hinterlassen.
    trap '' HUP PIPE
    cd "$(dirname "$0")/.."
    # Ausgecheckte Dateien müssen für die Benutzer in den Images lesbar bleiben.
    umask 022
    # Ein geteilter Server nennt in .env zusätzlich compose.shared.yaml.
    [ -n "${COMPOSE_FILE:-}" ] || COMPOSE_FILE=$(setting COMPOSE_FILE 2> /dev/null) || COMPOSE_FILE=
    export COMPOSE_FILE="${COMPOSE_FILE:-compose.yaml:compose.production.yaml}"
    mkdir -p backups/deploy
    chmod 700 backups
    log="$PWD/backups/deploy/$(date -u +%Y%m%dT%H%M%SZ).log"
    : > "$log"

    exec 9> backups/deploy/lock
    flock -n 9 || fail "Es läuft bereits ein Deployment."
    [ -f .env ] || fail ".env fehlt."
    grep -q '^RELEASE=' .env || fail "RELEASE fehlt in .env."
    [ -z "$(git status --porcelain --untracked-files=no)" ] || fail "Der Projektordner enthält lokale Änderungen."

    git fetch --quiet origin main >> "$log" 2>&1 || fail "GitHub ist nicht erreichbar."
    target=$(git rev-parse --verify --quiet "${1:-origin/main}^{commit}") || fail "Unbekannter Commit."
    git merge-base --is-ancestor "$target" origin/main || fail "Der Commit gehört nicht zu main."
    # Maßgeblich ist der zuletzt gestartete Stand, nicht der ausgecheckte.
    previous=$(git rev-parse --verify --quiet "$(setting RELEASE)^{commit}") || previous=$(git rev-parse HEAD)
    if git merge-base --is-ancestor "$target" "$previous" && migrations_differ "$target" "$previous"; then
        fail "Der Commit ist älter als der laufende Stand und kennt dessen Migrationen nicht; siehe docs/DEPLOYMENT_UBUNTU.md."
    fi
    free=$(df -Pk . | awk 'NR == 2 { print int($4 / 1048576) }')
    [ "$free" -ge 6 ] || fail "Nur $free GB frei, benötigt werden 6 GB."

    project=$(docker compose config 2>> "$log" | sed -n 's/^name: //p')
    [ -n "$project" ] || fail "Die Compose-Konfiguration ist ungültig."
    volume=$(docker volume ls -q --filter "label=com.docker.compose.project=$project" \
        --filter "label=com.docker.compose.volume=db-data") || fail "Docker antwortet nicht."
    if [ -z "$volume" ]; then
        say "Erste Installation, noch keine Datenbank zu sichern"
    else
        say "Datenbank sichern"
        docker compose up -d --wait --no-recreate db >> "$log" 2>&1 || fail "Die Datenbank startet nicht."
        scripts/backup.sh backups/deploy >> "$log" 2>&1 || fail "Sicherung fehlgeschlagen."
        # Nur eigene Archive und Protokolle dieses Ordners, die fünf neuesten bleiben.
        ls -1t backups/deploy/datenstream-*.dump | tail -n +6 | xargs -r rm -f --
        ls -1t backups/deploy/*.log | tail -n +21 | xargs -r rm -f --
    fi

    say "Images bauen für $(git rev-parse --short "$target")"
    git checkout --quiet --detach "$target" >> "$log" 2>&1 || fail "Der Stand ließ sich nicht auschecken."
    if ! RELEASE=$target docker compose build >> "$log" 2>&1; then
        git checkout --quiet --detach "$previous"
        fail "Der Build ist fehlgeschlagen. Der bisherige Stand läuft unverändert."
    fi

    say "Dienste umschalten"
    if start "$target"; then
        say "Fertig: $(git rev-parse --short "$target") läuft, alle Dienste sind bereit."
        clean "$target" "$previous"
        return 0
    fi
    docker compose ps >> "$log" 2>&1 || true
    docker compose logs --tail=80 >> "$log" 2>&1 || true
    if [ "$previous" = "$target" ]; then
        fail "Die Dienste wurden nicht bereit."
    fi
    if migrations_differ "$previous" "$target"; then
        fail "Die Dienste wurden nicht bereit. Der Stand enthält Migrationen, deshalb kein automatischer Rückfall; siehe docs/DEPLOYMENT_UBUNTU.md."
    fi
    say "Die Dienste wurden nicht bereit, voriger Stand wird gestartet"
    # Erst auschecken, dann bauen: Sonst erhielte der vorige Stand die neuen Dateien.
    git checkout --quiet --detach "$previous" >> "$log" 2>&1 || fail "Der vorige Stand fehlt."
    RELEASE=$previous docker compose build >> "$log" 2>&1 || true
    start "$previous" || fail "Auch der vorige Stand startet nicht. Bitte auf dem Server prüfen."
    fail "Der neue Stand wurde zurückgenommen, der vorige läuft."
}

# Entfernt nur eigene Images älterer Stände, nie laufende und keine Volumes.
clean() {
    docker image ls --format '{{.Repository}}:{{.Tag}}' | grep -E '^datenstream-[a-z-]+:[0-9a-f]{40}$' |
        grep -v -e ":$1\$" -e ":$2\$" | xargs -r docker image rm >> "$log" 2>&1 || true
}

main "$@"; exit
