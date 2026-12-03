#!/bin/sh
# Run from a checkout of the desired revision on the VM. Game and admin ports
# stay on loopback unless an operator explicitly binds the lab game service.
set -eu
cd "$(dirname "$0")/.."
test -z "$(git status --porcelain --untracked-files=normal)" || { echo "Dirty checkout" >&2; exit 1; }
export SR_GIT_REVISION="$(git rev-parse HEAD)"
export SR_PUBLIC_HOST="${LAB_PUBLIC_HOST:-127.0.0.1}"
export SR_GAME_BIND="${LAB_GAME_BIND:-127.0.0.1}" SR_ADMIN_BIND=127.0.0.1
export SR_WORLD=native_lab SR_UDP_PORT=38622 SR_HTTPS_PORT=38623 SR_ADMIN_PORT=8180
export SR_DATA_VOLUME=snowrunner-native-lab-world SR_CONFIG_VOLUME=snowrunner-native-lab-config
project=snowrunner-native-lab
if [ "${1:-}" = --candidate ]; then
    shift
    project=snowrunner-entry-lab
    export SR_UDP_PORT=39622 SR_HTTPS_PORT=39623 SR_ADMIN_PORT=8280
    export SR_DATA_VOLUME=snowrunner-entry-lab-world SR_CONFIG_VOLUME=snowrunner-entry-lab-config
elif [ "${1:-}" = --codes ]; then
    shift
    project=snowrunner-code-lab
    export SR_UDP_PORT=40622 SR_HTTPS_PORT=40623 SR_ADMIN_PORT=8380
    export SR_DATA_VOLUME=snowrunner-code-lab-world SR_CONFIG_VOLUME=snowrunner-code-lab-config
elif [ "${1:-}" = --persistence ]; then
    shift
    project=snowrunner-persistence-lab
    export SR_WORLD=persistence_lab SR_UDP_PORT=41622 SR_HTTPS_PORT=41623 SR_ADMIN_PORT=8480
    export SR_DATA_VOLUME=snowrunner-persistence-lab-world SR_CONFIG_VOLUME=snowrunner-persistence-lab-config
    # Older LAN labs were provisioned with a distinct enrollment volume.
    # Keep the mounted authority when upgrading an existing Compose project.
    volume_template='{{range .Mounts}}{{if eq .Destination "/srv/config"}}{{.Name}}{{end}}{{end}}'
    if mounted=$(docker inspect --format "$volume_template" "$project-server-1" 2>/dev/null) ||
       mounted=$(sudo -n docker inspect --format "$volume_template" "$project-server-1" 2>/dev/null); then
        case "$mounted" in
            snowrunner-persistence-lab-config|snowrunner-persistence-lab-config-lan) export SR_CONFIG_VOLUME="$mounted" ;;
            *) echo "Unrecognized persistence lab configuration mount" >&2; exit 2 ;;
        esac
    fi
fi
# An operator may persist the VM's LAN address in the private deployment directory.
# A separate config volume provisions a matching certificate on first LAN startup.
if [ "$project" != snowrunner-persistence-lab ] && [ -f deployment/private/lab-ipv4 ]; then
    IFS= read -r address < deployment/private/lab-ipv4
    python3 -c 'import ipaddress,sys; a=ipaddress.IPv4Address(sys.argv[1]); sys.exit(not (a.is_private and not (a.is_loopback or a.is_unspecified or a.is_link_local)))' "$address"
    export SR_GAME_BIND="$address" SR_PUBLIC_HOST="$address"
    export SR_CONFIG_VOLUME="${project}-config-lan"
fi
. ./deployment/compose.sh
# sudo may clear exported variables. Pass only the lab configuration to Compose.
lab_env=$(mktemp)
trap 'rm -f "$lab_env"' EXIT
for key in SR_GIT_REVISION SR_PUBLIC_HOST SR_GAME_BIND SR_ADMIN_BIND SR_WORLD SR_UDP_PORT SR_HTTPS_PORT SR_ADMIN_PORT SR_DATA_VOLUME SR_CONFIG_VOLUME; do
    value=$(printenv "$key")
    case "$value" in ''|*[!A-Za-z0-9_.:-]*) echo "Invalid lab value for $key" >&2; exit 2 ;; esac
    printf '%s=%s\n' "$key" "$value" >> "$lab_env"
done
lab() { compose --env-file "$lab_env" -p "$project" "$@"; }
case "${1:-}" in
    up) lab config --quiet && lab up --build --detach --wait --wait-timeout 120 server ;;
    check) lab exec -T server python deployment/healthcheck.py ;;
    install-client) lab exec -T server python -c "$(cat deployment/receive_client.py)" "${3:?supply trusted SHA256}" < "${2:?supply generic archive}" ;;
    restart) lab restart server && lab up --detach --wait --wait-timeout 120 --no-recreate server ;;
    stop) lab stop server ;;
    *) echo "Usage: sh deployment/native-lab.sh [--candidate|--codes|--persistence] up|check|restart|stop|install-client ARCHIVE SHA256" >&2; exit 2 ;;
esac
