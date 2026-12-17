<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

require_once __DIR__ . '/class.ilEnrolmentStatesRepository.php';
require_once __DIR__ . '/class.ilEnrolmentStatesLog.php';
require_once __DIR__ . '/class.ilEnrolmentStatesDeletion.php';
require_once __DIR__ . '/class.ilEnrolmentStatesXml.php';
require_once __DIR__ . '/class.ilEnrolmentStatesValidator.php';
require_once __DIR__ . '/class.ilEnrolmentStatesMethod.php';
require_once __DIR__ . '/class.ilEnrolmentStatesSetStateMethod.php';
require_once __DIR__ . '/class.ilEnrolmentStatesGetStatesMethod.php';
require_once __DIR__ . '/class.ilEnrolmentStatesGetHistoryMethod.php';
require_once __DIR__ . '/class.ilEnrolmentStatesDeleteMethod.php';

/**
 * SOAP hook plugin: mirrors enrolment states per course, user and source, with their history, in the plugin's
 * own table. The person does not need to be a course member. No ILIAS table is written.
 */
class ilEnrolmentStatesPlugin extends ilSoapHookPlugin
{
    public const PLUGIN_NAME = 'EnrolmentStates';

    public function getPluginName(): string
    {
        return self::PLUGIN_NAME;
    }

    public function getSoapMethods(): array
    {
        return [
            new ilEnrolmentStatesSetStateMethod(),
            new ilEnrolmentStatesGetStatesMethod(),
            new ilEnrolmentStatesGetHistoryMethod(),
            new ilEnrolmentStatesDeleteMethod(),
        ];
    }

    public function getWsdlTypes(): array
    {
        return [];
    }

    protected function afterUninstall(): void
    {
        global $DIC;
        $db = $DIC->database();
        if ($db->tableExists(ilEnrolmentStatesRepository::TABLE)) {
            $db->dropTable(ilEnrolmentStatesRepository::TABLE);
        }
        if ($db->sequenceExists(ilEnrolmentStatesRepository::TABLE)) {
            $db->dropSequence(ilEnrolmentStatesRepository::TABLE);
        }
    }
}
