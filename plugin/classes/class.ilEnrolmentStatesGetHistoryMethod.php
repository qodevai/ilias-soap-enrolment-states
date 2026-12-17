<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

class ilEnrolmentStatesGetHistoryMethod extends ilEnrolmentStatesMethod
{
    public function getName(): string
    {
        return 'getEnrolmentStateHistory';
    }

    public function getInputParams(): array
    {
        return ['sid' => self::TYPE_STRING, 'ref_id' => self::TYPE_INT, 'user_id' => self::TYPE_INT];
    }

    public function getOutputParams(): array
    {
        return ['xml' => self::TYPE_STRING];
    }

    public function getDocumentation(): string
    {
        return 'Returns all recorded enrolment state changes of one user in a course from all sources as XML, '
            . 'oldest change first, each with its source. Works for a user whose ILIAS account is deleted. '
            . 'Needs manage_members on the course.';
    }

    protected function run(array $params): string
    {
        $ref_id = $this->whole($params[1], 'ref_id');

        $obj_id = $this->courseForManager($ref_id);
        $user_id = $this->valid(fn () => ilEnrolmentStatesValidator::userId($this->whole($params[2], 'user_id')));

        return ilEnrolmentStatesXml::states(
            'EnrolmentStateHistory',
            $ref_id,
            $obj_id,
            $this->repository()->history($obj_id, $user_id)
        );
    }
}
