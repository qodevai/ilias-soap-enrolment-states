<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

class ilEnrolmentStatesGetStatesMethod extends ilEnrolmentStatesMethod
{
    public function getName(): string
    {
        return 'getEnrolmentStates';
    }

    public function getInputParams(): array
    {
        return [
            'sid' => self::TYPE_STRING,
            'ref_id' => self::TYPE_INT,
            'source' => self::TYPE_STRING,
            'after_user_id' => self::TYPE_INT,
            'limit' => self::TYPE_INT,
        ];
    }

    public function getOutputParams(): array
    {
        return ['xml' => self::TYPE_STRING];
    }

    public function getDocumentation(): string
    {
        return 'Returns the current enrolment state per user of one source in a course as XML, ordered by user id. '
            . 'The current state is the change with the latest changed_at. '
            . 'after_user_id: 0 for the first page, then the last user id of the page before. '
            . 'limit: 1 to ' . ilEnrolmentStatesValidator::MAX_LIMIT . ' rows per call. '
            . 'A page with fewer rows than limit is the last one. Needs manage_members on the course.';
    }

    protected function run(array $params): string
    {
        $ref_id = $this->whole($params[1], 'ref_id');

        $obj_id = $this->courseForManager($ref_id);
        $source = $this->valid(fn () => ilEnrolmentStatesValidator::source((string) $params[2]));
        $after_user_id = $this->valid(fn () => ilEnrolmentStatesValidator::afterUserId($this->whole($params[3], 'after_user_id')));
        $limit = $this->valid(fn () => ilEnrolmentStatesValidator::limit($this->whole($params[4], 'limit')));

        $rows = $this->repository()->currentStates($obj_id, $source, $after_user_id, $limit);
        return ilEnrolmentStatesXml::states('EnrolmentStates', $ref_id, $obj_id, $rows);
    }
}
