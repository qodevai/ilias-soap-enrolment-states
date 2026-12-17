<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

/**
 * Uninstalls a plugin with the method that the ILIAS Administration page calls (ilPlugin::uninstall(), as in
 * ilObjComponentSettingsGUI::uninstallPlugin()). ILIAS 10 has no setup command for this.
 *
 *   php scripts/uninstall.php <client id> <ILIAS user> <plugin name>
 *
 * Run it in the ILIAS root as the web server user. scripts/uninstall.sh does that for a local container.
 */

if (PHP_SAPI !== 'cli' || $argc !== 4) {
    fwrite(STDERR, "usage: php uninstall.php <client id> <ILIAS user> <plugin name>\n");
    exit(2);
}
[, $client, $user, $name] = $argv;

chdir('/var/www/html');
require_once './vendor/composer/vendor/autoload.php';

// the same start as the ILIAS cron command: cron context, a signed-in CLI user
$start = new ilCronStartUp($client, $user);
try {
    $start->authenticate();
    global $DIC;
    $plugin = $DIC['component.factory']->getPlugin(
        $DIC['component.repository']->getPluginByName($name)->getId()
    );
    $done = $plugin->uninstall();
    $message = $done ? "uninstalled $name" : "uninstall of $name refused by the plugin";
    $status = $done ? 0 : 1;
} catch (Throwable $e) {
    $message = get_class($e) . ': ' . $e->getMessage();
    $status = 1;
} finally {
    // ILIAS regenerates the session id on logout; that fails once output has been sent
    $start->logout();
}
fwrite($status === 0 ? STDOUT : STDERR, $message . "\n");
exit($status);
