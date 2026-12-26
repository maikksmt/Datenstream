#!/bin/sh
# Richtet Datenstream auf einem Ubuntu-Server ein, auf dem schon andere Anwendungen laufen.
# Mit sudo aufrufen; jeder Teil lässt sich wiederholen. Hintergrund: docs/DEPLOYMENT_SHARED.md
#
#   setup_shared_host.sh pruefen                    nur ansehen, nichts ändern
#   setup_shared_host.sh konto 'ssh-ed25519 AAAA…'  Benutzer, Obergrenzen, Docker ohne Root-Rechte
#   setup_shared_host.sh webseite HOST E-MAIL       eigene nginx-Seite mit Zertifikat und Passwort
#
# Vorhandene Benutzer, Dienste, nginx-Dateien und Firewall-Regeln werden nicht verändert.
set -eu

account=datenstream
port=${SHARED_PORT:-8090}
# Nur nötig, wenn die vorhandenen Seiten an eine bestimmte Adresse gebunden sind (IP:443).
https_listen=${HTTPS_LISTEN:-443}
packages="docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
    docker-ce-rootless-extras uidmap slirp4netns dbus-user-session git python3"
site=/etc/nginx/sites-available/zz-datenstream.conf
link=/etc/nginx/sites-enabled/zz-datenstream.conf
passwords=/etc/nginx/datenstream.htpasswd

export DEBIAN_FRONTEND=noninteractive
# Ubuntu startet nach einer Installation sonst von sich aus fremde Dienste neu.
export NEEDRESTART_SUSPEND=1

say() { printf '== %s\n' "$1"; }
fail() { printf 'Abbruch: %s\n' "$1" >&2; exit 1; }
# Mit leerer Umgebung: Pfade des aufrufenden Kontos gelten hier nicht.
as_account() {
    runuser -u "$account" -- env -i -C "/home/$account" HOME="/home/$account" USER="$account" \
        PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
        XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" "$@"
}

# Installiert nur, wenn dafür kein vorhandenes Paket aktualisiert oder entfernt wird.
install_only_new() {
    plan=$(apt-get install --simulate --no-upgrade --no-install-recommends "$@") ||
        fail "Die Pakete lassen sich nicht installieren."
    # „Inst name [alte Version] (neue …)“ ist eine Aktualisierung.
    if printf '%s\n' "$plan" | grep -qE '^Remv |^Inst [^ ]+ \['; then
        printf '%s\n' "$plan" | grep -E '^Remv |^Inst [^ ]+ \[' >&2
        fail "Dafür müssten vorhandene Pakete geändert werden. Es wurde nichts installiert."
    fi
    apt-get install -y -q --no-upgrade --no-install-recommends "$@"
}

preflight() {
    [ "$(id -u)" -eq 0 ] || fail "Bitte mit sudo aufrufen."
    . /etc/os-release
    [ "$ID" = ubuntu ] || fail "Geprüft ist nur Ubuntu."
    [ -f /sys/fs/cgroup/cgroup.controllers ] || fail "Ohne cgroup v2 wirken die Obergrenzen nicht."
    # Ein bereits genutztes Docker des Systems wird nicht angefasst.
    if systemctl is-active --quiet docker.service || [ -S /var/run/docker.sock ]; then
        fail "Auf dem Server läuft bereits Docker mit Root-Rechten."
    fi
    say "$PRETTY_NAME, $(uname -m), $(nproc) Kerne, $(free -g | awk '/^Mem/ { print $2 }') GB RAM"
}

setup_account() {
    key=${1:-}
    case $key in
        "ssh-ed25519 "* | "ssh-rsa "* | "ecdsa-"* | "sk-"*) ;;
        *) fail "Bitte den öffentlichen SSH-Schlüssel in Anführungszeichen angeben." ;;
    esac
    # Mehrere Zeilen brächten unbemerkt weitere Schlüssel mit.
    [ "$(printf '%s\n' "$key" | wc -l)" -eq 1 ] || fail "Bitte genau einen Schlüssel angeben."
    preflight

    say "Docker-Pakete installieren, der Systemdienst bleibt abgeschaltet"
    # Vor der Installation gesperrt: So entstehen auch keine Firewall-Regeln.
    systemctl mask --quiet docker.service docker.socket containerd.service
    install -m 0755 -d /etc/apt/keyrings
    [ -s /etc/apt/keyrings/docker.asc ] ||
        curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
    cat > /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $VERSION_CODENAME
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
    apt-get update -q
    # shellcheck disable=SC2086 # Paketliste
    install_only_new $packages

    say "Benutzer $account ohne sudo anlegen"
    id "$account" > /dev/null 2>&1 || useradd --create-home --shell /bin/bash "$account"
    uid=$(id -u "$account")
    # Von /home geerbte Zugriffsregeln für andere Konten kann Docker hier nicht abbilden.
    if command -v setfacl > /dev/null; then setfacl --remove-all "/home/$account"; fi
    chmod 750 "/home/$account"
    install -d -m 700 -o "$account" -g "$account" "/home/$account/.ssh"
    keys=/home/$account/.ssh/authorized_keys
    touch "$keys"
    grep -qxF "$key" "$keys" || printf '%s\n' "$key" >> "$keys"
    chown "$account:$account" "$keys"
    chmod 600 "$keys"

    say "Obergrenzen für alles unter diesem Benutzer setzen, auch für Builds"
    install -d "/etc/systemd/system/user-$uid.slice.d" "/etc/systemd/system/user@$uid.service.d"
    cat > "/etc/systemd/system/user-$uid.slice.d/50-datenstream.conf" <<EOF
# Datenstream: höchstens drei Viertel der Kerne und zwei Drittel des Speichers.
# Bei Engpässen gehen die anderen Anwendungen vor (Standardgewicht 100).
[Slice]
CPUQuota=$(($(nproc) * 75))%
CPUWeight=20
IOWeight=20
MemoryHigh=60%
MemoryMax=66%
MemorySwapMax=1G
TasksMax=8192
EOF
    cat > "/etc/systemd/system/user@$uid.service.d/50-datenstream.conf" <<EOF
# Damit auch die Grenzen einzelner Container wirken.
[Service]
Delegate=cpu cpuset io memory pids
EOF
    systemctl daemon-reload

    say "Docker für $account einrichten, Start mit dem Server"
    loginctl enable-linger "$account"
    # Nach einem früheren Lauf übernimmt erst ein Neustart die Delegation.
    systemctl start "user@$uid.service"
    tries=0
    until [ -S "/run/user/$uid/bus" ]; do
        tries=$((tries + 1))
        [ "$tries" -le 30 ] || fail "Die Benutzersitzung startet nicht."
        sleep 1
    done
    if ! as_account dockerd-rootless-setuptool.sh install; then
        journalctl --no-pager -n 40 "_UID=$uid" >&2
        fail "Docker startet nicht. Die Ursache steht in den Zeilen darüber; die anderen Anwendungen sind nicht betroffen."
    fi
    as_account systemctl --user enable --now docker.service
    as_account docker info --format '{{.SecurityOptions}}' | grep -q rootless ||
        fail "Docker läuft nicht ohne Root-Rechte."
    say "Fertig. Weiter als $account: docs/DEPLOYMENT_SHARED.md, Abschnitt 2"
}

write_site() {
    {
        cat <<EOF
# Von Datenstream angelegt. „zz“ hält die Datei hinter allen anderen, damit sie nie zur
# Standardseite für unbekannte Hostnamen wird.
server {
    listen 80;
    server_name $host;
    location /.well-known/acme-challenge/ { root $webroot; }
    location / { return 308 https://$host\$request_uri; }
}
EOF
        [ "$1" = http ] || cat <<EOF
server {
    listen $https_listen ssl;
    server_name $host;
    ssl_certificate /etc/letsencrypt/live/$host/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$host/privkey.pem;
    access_log off;
    # Vor der Anmeldung von Datenstream: Fremde sehen nicht einmal die Anmeldeseite.
    auth_basic "Datenstream";
    auth_basic_user_file $passwords;
    # Nur „bereit“ oder „nicht bereit“, für die Überwachung von außen.
    location = /health/ready/ {
        auth_basic off;
        proxy_pass http://127.0.0.1:$port;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto https;
    }
    location / {
        proxy_pass http://127.0.0.1:$port;
        # Das vorgeschaltete Passwort geht Datenstream nichts an.
        proxy_set_header Authorization "";
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        # Ersetzt Angaben des Aufrufers, statt sie zu ergänzen.
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-Host \$host;
        proxy_read_timeout 90s;
    }
}
EOF
    } > "$site"
}

# Schaltet die eigene Seite nur frei, wenn die gesamte Konfiguration gültig ist.
enable_site() {
    ln -sfn "$site" "$link"
    if ! nginx -t; then
        rm -f "$link"
        fail "Die Konfiguration ist ungültig. Die eigene Seite ist wieder abgeschaltet, nginx lief unverändert weiter."
    fi
    systemctl reload nginx
}

# Erzeugt das vorgeschaltete Passwort einmal; angezeigt wird es nur hier.
create_password() {
    [ ! -s "$passwords" ] || return 0
    password=$(LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom | head -c 24) || :
    [ "${#password}" -eq 24 ] || fail "Das Passwort konnte nicht erzeugt werden."
    group=$(awk '$1 == "user" { gsub(";", ""); print $2; exit }' /etc/nginx/nginx.conf)
    (umask 077 && printf '%s:%s\n' "$account" "$(printf '%s' "$password" | openssl passwd -6 -stdin)" > "$passwords")
    chown "root:${group:-www-data}" "$passwords"
    chmod 640 "$passwords"
}

certificate() { openssl x509 -noout -fingerprint -sha256 2> /dev/null; }

# „nginx -t“ und das Neuladen melden nicht, wenn sich ein Port nicht belegen lässt.
site_answers() {
    case $https_listen in *:*) address=$https_listen ;; *) address=127.0.0.1:$https_listen ;; esac
    expected=$(certificate < "/etc/letsencrypt/live/$host/fullchain.pem")
    tries=0
    while [ "$tries" -lt 10 ]; do
        served=$(openssl s_client -connect "$address" -servername "$host" < /dev/null 2> /dev/null | certificate) || served=
        [ -n "$served" ] && [ "$served" = "$expected" ] && return 0
        tries=$((tries + 1))
        sleep 1
    done
    return 1
}

setup_site() {
    host=${1:-} mail=${2:-}
    # Zeichen zuerst prüfen: grep vergleicht zeilenweise und übersähe einen Umbruch.
    case $host in *[!a-z0-9.-]*) host= ;; esac
    case $mail in *[!A-Za-z0-9.@_+-]*) mail= ;; esac
    printf '%s' "$host" | grep -qxE '[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+' ||
        fail "Bitte einen Hostnamen angeben, zum Beispiel datenstream.example.org."
    [ "$(id -u)" -eq 0 ] || fail "Bitte mit sudo aufrufen."
    systemctl is-active --quiet nginx || fail "nginx läuft nicht."
    nginx -t || fail "Die vorhandene nginx-Konfiguration ist schon vorher ungültig. Es wurde nichts geändert."
    others=$(find -L /etc/nginx/sites-enabled /etc/nginx/conf.d -type f ! -name 'zz-datenstream.conf')
    for file in $others; do
        if grep -E '^[[:space:]]*server_name' "$file" | tr ' ;\t' '\n\n\n' | grep -qxF "$host"; then
            fail "$host gehört bereits zu einer anderen Seite ($file)."
        fi
    done

    webroot=/var/www/datenstream-acme
    install -d "$webroot"
    if [ ! -s "/etc/letsencrypt/live/$host/fullchain.pem" ]; then
        printf '%s' "$mail" | grep -qxE '[^ @]+@[^ @]+\.[^ @]+' || fail "Bitte eine E-Mail-Adresse für das Zertifikat angeben."
        command -v certbot > /dev/null || { apt-get update -q; install_only_new certbot; }
        say "Zertifikat für $host holen"
        write_site http
        enable_site
        # Bearbeitet keine nginx-Dateien und berührt keine anderen Zertifikate.
        certbot certonly --non-interactive --agree-tos --email "$mail" --cert-name "$host" \
            --webroot --webroot-path "$webroot" -d "$host" \
            --deploy-hook 'nginx -t && systemctl reload nginx' ||
            fail "Kein Zertifikat erhalten. Zeigt $host schon auf diesen Server?"
    fi
    say "HTTPS-Seite für $host einschalten"
    password=
    create_password
    write_site https
    enable_site
    if ! site_answers; then
        rm -f "$link"
        nginx -t && systemctl reload nginx
        fail "Die Seite antwortet nicht mit ihrem Zertifikat und ist wieder abgeschaltet. Hinweise: journalctl -u nginx, /var/log/nginx/error.log"
    fi
    say "Fertig: https://$host leitet an 127.0.0.1:$port weiter."
    if [ -n "$password" ]; then
        say "Vorgeschaltete Abfrage: Benutzer $account, Passwort $password"
        say "Jetzt im Passwortmanager sichern, es wird nicht noch einmal angezeigt."
    else
        say "Das vorgeschaltete Passwort bleibt unverändert. Neu erzeugen: $passwords löschen und wiederholen."
    fi
}

main() {
    command=${1:-}
    [ $# -eq 0 ] || shift
    case $command in
        pruefen) preflight; say "Voraussetzungen erfüllt, nichts geändert." ;;
        konto) setup_account "$@" ;;
        webseite) setup_site "$@" ;;
        *) sed -n '2,9p' "$0" >&2; exit 2 ;;
    esac
}

main "$@"
