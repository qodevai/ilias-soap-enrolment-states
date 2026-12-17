#!/usr/bin/env bash
# Uninstall the plugin from a local ILIAS container with the method of the Administration page.
#   scripts/uninstall.sh <ilias container> <client id> <ILIAS user>
# The plugin files stay on disk. Remove them by hand if you want them gone. It also deletes /tmp/wsdl-* in the container.
set -euo pipefail
cd "$(dirname "$0")"
./require_local_docker.sh
# the helper file leaves the container also when the uninstall fails; the cached WSDL goes too, because PHP keeps
# the methods of a removed plugin in it for 24 hours
trap 'docker exec "$1" sh -c "rm -f /tmp/uninstall.php /tmp/wsdl-*"' EXIT
docker cp uninstall.php "$1:/tmp/uninstall.php"
docker exec -u www-data "$1" php /tmp/uninstall.php "$2" "$3" EnrolmentStates
