#!/usr/bin/env bash
# Copy the plugin into a local ILIAS container, rebuild the classmap and artifacts, then install,
# update (runs sql/dbupdate.php) and activate it with the ILIAS setup CLI.
#   scripts/install.sh <ilias container> <path to composer.phar>
set -euo pipefail
cd "$(dirname "$0")/.."
scripts/require_local_docker.sh
C=$1
COMPOSER=$2
ROOT=/var/www/html
DEST=$ROOT/public/Customizing/global/plugins/Services/WebServices/SoapHook/EnrolmentStates

docker exec "$C" rm -rf "$DEST"
docker exec "$C" mkdir -p "$(dirname "$DEST")"
docker cp plugin "$C:$DEST"
docker exec "$C" chown -R www-data:www-data "$ROOT/public/Customizing/global/plugins"
docker exec "$C" sh -c "for f in $DEST/classes/*.php $DEST/plugin.php; do php -l \$f >/dev/null || exit 1; done"
# Order matters: classmap and build artifacts first. An active plugin whose class is not in the
# classmap breaks every ILIAS page.
docker cp "$COMPOSER" "$C:/tmp/composer.phar"
docker exec -u www-data "$C" sh -c "cd $ROOT && php /tmp/composer.phar dump-autoload --no-dev --quiet"
docker exec -u www-data "$C" php $ROOT/cli/setup.php build --yes --no-interaction
docker exec -u www-data "$C" php $ROOT/cli/setup.php install --legacy-plugin=EnrolmentStates --yes --no-interaction
# PHP caches the WSDL for 24 h; new SOAP methods fail with "Procedure not present" until it is gone.
docker exec "$C" sh -c 'rm -f /tmp/wsdl-*'
