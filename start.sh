#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
python_ok() {
    command -v python3 >/dev/null 2>&1 && python3 -c 'import sys, ssl, urllib.request, zipfile, fcntl; assert sys.version_info >= (3,9); assert ssl.create_default_context().cert_store_stats()["x509_ca"] > 0' >/dev/null 2>&1
}
# Official Ubuntu 24.04 / Debian 13 runtime dependencies, only if missing.
if command -v dpkg-query >/dev/null && command -v apt-get >/dev/null; then
    . /etc/os-release
    if [[ ${ID:-} == ubuntu && ${VERSION_ID%%.*} -ge 24 || ${ID:-} == debian && ${VERSION_ID%%.*} -ge 13 ]]; then
        packages=(python3 ca-certificates libcurl4t64 libssl3t64 libstdc++6 zlib1g)
        if apt-cache show libssh2-1t64 >/dev/null 2>&1; then
            packages+=(libssh2-1t64)
        else
            packages+=(libssh2-1)
        fi
        missing=()
        for pkg in "${packages[@]}"; do
            [[ $(dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null || true) == 'install ok installed' ]] || missing+=("$pkg")
        done
        if (( ${#missing[@]} )); then
            elevate=()
            if [[ $EUID -ne 0 ]]; then
                command -v sudo >/dev/null || { echo '[TDT] sudo necessario para instalar dependencias.' >&2; exit 1; }
                elevate=(sudo)
            fi
            echo '[TDT] Instalando dependencias do runtime ArcaneMP...'
            "${elevate[@]}" apt-get update
            "${elevate[@]}" apt-get install -y "${missing[@]}"
        fi
    fi
fi
if ! python_ok; then
    echo '[TDT] Instalando Python e certificados pelo gerenciador de pacotes...'
    elevate=()
    if [[ $EUID -ne 0 ]]; then
        command -v sudo >/dev/null || { echo '[TDT] sudo ou permissao administrativa necessaria.' >&2; exit 1; }
        elevate=(sudo)
    fi
    if command -v apt-get >/dev/null; then
        "${elevate[@]}" apt-get update
        "${elevate[@]}" apt-get install -y python3 ca-certificates
    elif command -v dnf >/dev/null; then
        "${elevate[@]}" dnf install -y python3 ca-certificates
    elif command -v yum >/dev/null; then
        "${elevate[@]}" yum install -y python3 ca-certificates
    elif command -v pacman >/dev/null; then
        "${elevate[@]}" pacman -S --needed --noconfirm python ca-certificates
    elif command -v zypper >/dev/null; then
        "${elevate[@]}" zypper --non-interactive install python3 ca-certificates
    else
        echo '[TDT] Gerenciador nao suportado; use uma distribuicao Linux compativel com Python 3.9+.' >&2; exit 1
    fi
    python_ok || { echo '[TDT] Python 3.9+ com TLS e certificados nao disponivel.' >&2; exit 1; }
fi
case "${1:-}" in
    --check|--rollback) exec python3 updater/update.py "$1" ;;
    --update-only) exec python3 updater/update.py ;;
    *) exec python3 updater/update.py --launch -- "$@" ;;
esac
