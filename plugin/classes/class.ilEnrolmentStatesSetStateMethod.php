<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

class ilEnrolmentStatesSetStateMethod extends ilEnrolmentStatesMethod
{
    public function getName(): string
    {
        return 'setEnrolmentState';
    }

    public function getInputParams(): array
    {
        return [
            'sid' => self::TYPE_STRING,
            'ref_id' => self::TYPE_INT,
            'user_id' => self::TYPE_INT,
            'source' => self::TYPE_STRING,
            'state' => self::TYPE_STRING,
            'changed_at' => self::TYPE_STRING,
            'remark' => self::TYPE_STRING,
        ];
    }

    public function getOutputParams(): array
    {
        return ['written' => self::TYPE_INT];
    }

    public function getDocumentation(): string
    {
        return 'Records one enrolment state change of a user for a course. The user does not need to be a course member. '
            . 'source: code of the writing system, 1 to 32 characters of a-z, 0-9, "_" and "-", for example hr. '
            . 'state: code of 1 to 32 characters of A-Z, 0-9, "_", "." and "-", for example HR.CANCELLED. '
            . 'changed_at: when the state changed, YYYY-MM-DDThh:mm:ss with an offset (Z or +hh:mm), '
            . 'for example 2026-12-14T09:30:00+01:00; at most 300 seconds in the future. '
            . 'remark: at most 512 characters up to U+FFFF; may be empty. '
            . 'Returns 1 when a row was written, 0 when the same change (source, state and changed_at) was already stored. '
            . 'Sends no mail and changes no membership. Needs manage_members on the course.';
    }

    protected function run(array $params): string
    {
        $ref_id = $this->whole($params[1], 'ref_id');

        $obj_id = $this->courseForManager($ref_id);
        $user_id = $this->valid(fn () => ilEnrolmentStatesValidator::userId($this->whole($params[2], 'user_id')));
        $source = $this->valid(fn () => ilEnrolmentStatesValidator::source((string) $params[3]));
        $state = $this->valid(fn () => ilEnrolmentStatesValidator::state((string) $params[4]));
        $changed_at = $this->valid(fn () => ilEnrolmentStatesValidator::changedAt((string) $params[5], time()));
        $remark = $this->valid(fn () => ilEnrolmentStatesValidator::remark((string) $params[6]));
        if (ilObject::_lookupType($user_id) !== 'usr') {
            $this->raiseError("Unknown user $user_id", self::ERR_CLIENT);
        }

        $written = $this->repository()->append(
            $obj_id,
            $user_id,
            $source,
            $state,
            $changed_at,
            $this->callerId(),
            $remark
        );
        return $written ? '1' : '0';
    }
}
