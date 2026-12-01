# Source from the root of the deployment checkout. Only Docker needs sudo.
if docker info >/dev/null 2>&1; then
    compose() { docker compose "$@"; }
else
    sudo -n docker info >/dev/null
    compose() { sudo -n docker compose "$@"; }
fi
