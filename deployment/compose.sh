# Source from the root of the deployment checkout. Only Docker needs sudo.
if docker info >/dev/null 2>&1; then
    docker_engine() { docker "$@"; }
else
    sudo -n docker info >/dev/null
    docker_engine() { sudo -n docker "$@"; }
fi
compose() { docker_engine compose "$@"; }
