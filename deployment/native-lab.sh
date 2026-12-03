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
. ./deployment/compose.sh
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
    # A failed inspect can also mean daemon failure. Enumerate the actual
    # Compose service first, including stopped containers, before choosing.
    existing=$(docker_engine ps --all --quiet --filter "label=com.docker.compose.project=$project" --filter "label=com.docker.compose.service=server")
    case "$existing" in
        '') # Compose down may have left the enrollment volume behind.
            volumes=$(docker_engine volume ls --quiet --filter "name=$project-config")
            previous=
            for name in $volumes; do
                case "$name" in
                    "$project-config"|"$project-config-lan")
                        [ -z "$previous" ] || { echo "Ambiguous persistence lab configuration volumes" >&2; exit 2; }
                        previous=$name ;;
                esac
            done
            export SR_CONFIG_VOLUME="${previous:-$SR_CONFIG_VOLUME}" ;;
        *[!a-fA-F0-9]*) echo "Ambiguous persistence lab server containers" >&2; exit 2 ;;
        *)
            format='{{range .Mounts}}{{if eq .Destination "/srv/data"}}{{.Type}}:{{.Name}}{{end}}{{end}}|{{range .Mounts}}{{if eq .Destination "/srv/config"}}{{.Type}}:{{.Name}}{{end}}{{end}}'
            mounts=$(docker_engine inspect --format "$format" "$existing")
            case "$mounts" in
                "volume:$SR_DATA_VOLUME|volume:$project-config"|"volume:$SR_DATA_VOLUME|volume:$project-config-lan")
                    export SR_CONFIG_VOLUME="${mounts#*|volume:}" ;;
                *) echo "Unrecognized persistence lab mounts" >&2; exit 2 ;;
            esac ;;
    esac
fi
# An operator may persist the VM's LAN address in the private deployment directory.
# A separate config volume provisions a matching certificate on first LAN startup.
if [ "$project" != snowrunner-persistence-lab ] && [ -f deployment/private/lab-ipv4 ]; then
    IFS= read -r address < deployment/private/lab-ipv4
    python3 -c 'import ipaddress,sys; a=ipaddress.IPv4Address(sys.argv[1]); sys.exit(not (a.is_private and not (a.is_loopback or a.is_unspecified or a.is_link_local)))' "$address"
    export SR_GAME_BIND="$address" SR_PUBLIC_HOST="$address"
    export SR_CONFIG_VOLUME="${project}-config-lan"
fi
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
