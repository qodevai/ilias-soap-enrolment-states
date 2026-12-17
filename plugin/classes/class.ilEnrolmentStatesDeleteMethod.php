<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

class ilEnrolmentStatesDeleteMethod extends ilEnrolmentStatesMethod
{
    public function getName(): string
    {
        return 'deleteEnrolmentStates';
    }

    public function getInputParams(): array
    {
        return ['sid' => self::TYPE_STRING, 'ref_id' => self::TYPE_INT, 'user_id' => self::TYPE_INT];
    }

    public function getOutputParams(): array
    {
        return ['deleted' => self::TYPE_INT];
    }

    public function getDocumentation(): string
    {
        return 'Deletes all recorded enrolment state changes of one user in a course, from all sources, '
            . 'and returns the number of deleted rows. The deletion is final. '
            . 'The user account does not need to exist. The ILIAS log gets one line before the deletion with the course, '
            . 'the user id and the caller, and one line after it with the number of rows. Needs manage_members on the course.';
    }

    protected function run(array $params): string
    {
        $ref_id = $this->whole($params[1], 'ref_id');

        $obj_id = $this->courseForManager($ref_id);
        $user_id = $this->valid(fn () => ilEnrolmentStatesValidator::userId($this->whole($params[2], 'user_id')));

        // Level warning, so that the default log settings write the entries. No state and no remark in them.
        $deletion = new ilEnrolmentStatesDeletion(
            $this->repository(),
            function (string $line): void {
                global $DIC;
                $DIC->logger()->root()->warning($line);
            },
            static function (string $line): void {
                error_log($line);
            }
        );
        return (string) $deletion->run($ref_id, $obj_id, $user_id, $this->callerId());
    }
}
