<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

/**
 * Deletes the rows of one user in one course, with a log entry before and one after. ILIAS refuses transactions
 * on MySQL and MariaDB, so the order does the work: the first entry is the proof of the final deletion.
 */
final class ilEnrolmentStatesDeletion
{
    /**
     * @param Closure(string): void $log writes one line to the ILIAS log; may throw
     * @param Closure(string): void $fallback writes one line to the PHP error log
     */
    public function __construct(
        private ilEnrolmentStatesRepository $repository,
        private Closure $log,
        private Closure $fallback
    ) {
    }

    /**
     * When the first entry cannot be written, its exception goes on and nothing is deleted. When the second one
     * cannot be written, the rows are gone, the first entry is the proof and the number is still returned.
     *
     * @return int number of deleted rows
     */
    public function run(int $ref_id, int $obj_id, int $user_id, int $caller): int
    {
        $where = sprintf(
            'user %d in course ref_id %d (obj_id %d), called by user %d',
            $user_id,
            $ref_id,
            $obj_id,
            $caller
        );
        ($this->log)(self::class . ": deleteEnrolmentStates deletes the rows of $where");
        $deleted = $this->repository->deleteUser($obj_id, $user_id);
        ilEnrolmentStatesLog::writeOrFallBack(
            $this->log,
            $this->fallback,
            self::class . ": deleteEnrolmentStates removed $deleted row(s) of $where"
        );
        return $deleted;
    }
}
