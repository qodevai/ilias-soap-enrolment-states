<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

/**
 * The state log. One row per state change. The current state of a user in a course for one source is the
 * row with the latest changed_at (ties: the highest id). A unique key stores one change once.
 */
class ilEnrolmentStatesRepository
{
    public const TABLE = 'enrsoap_log';

    private const MYSQL_DUPLICATE_KEY = 1062;

    public function __construct(private ilDBInterface $db)
    {
    }

    /**
     * Read first, then insert. Two equal calls at the same time both read "absent"; the unique key lets
     * only one insert through. ilDBInterface::insert() calls PDO directly, so the loser gets a plain
     * PDOException (driver code 1062), not an ilDatabaseException.
     *
     * @return bool false when the same change (course, user, source, state, changed_at) is already stored
     * @throws PDOException any database error except a duplicate key of an existing change
     */
    public function append(
        int $obj_id,
        int $usr_id,
        string $source,
        string $state,
        int $changed_at,
        int $recorded_by,
        string $remark
    ): bool {
        if ($this->exists($obj_id, $usr_id, $source, $state, $changed_at)) {
            return false;
        }
        try {
            $this->db->insert(self::TABLE, [
                'id' => ['integer', $this->db->nextId(self::TABLE)],
                'obj_id' => ['integer', $obj_id],
                'usr_id' => ['integer', $usr_id],
                'source' => ['text', $source],
                'state' => ['text', $state],
                'changed_at' => ['integer', $changed_at],
                'recorded_at' => ['integer', time()],
                'recorded_by' => ['integer', $recorded_by],
                'remark' => ['text', $remark === '' ? null : $remark],
            ]);
        } catch (PDOException $e) {
            $driver_code = (int) ($e->errorInfo[1] ?? 0);
            if ($driver_code === self::MYSQL_DUPLICATE_KEY && $this->exists($obj_id, $usr_id, $source, $state, $changed_at)) {
                return false;
            }
            throw $e;
        }
        return true;
    }

    /**
     * Current state per user of one source, ordered by user id, after $after_user_id. The database picks the
     * latest row per user from the index; no member list is loaded.
     *
     * @return list<array<string, mixed>>
     */
    public function currentStates(int $obj_id, string $source, int $after_user_id, int $limit): array
    {
        $sql = 'SELECT l.* FROM ' . self::TABLE . ' l'
            . ' WHERE l.obj_id = %s AND l.source = %s AND l.usr_id > %s'
            . ' AND l.id = (SELECT l2.id FROM ' . self::TABLE . ' l2'
            . ' WHERE l2.obj_id = l.obj_id AND l2.source = l.source AND l2.usr_id = l.usr_id'
            . ' ORDER BY l2.changed_at DESC, l2.id DESC LIMIT 1)'
            . ' ORDER BY l.usr_id';
        $this->db->setLimit($limit);
        return $this->rows($this->db->queryF(
            $sql,
            ['integer', 'text', 'integer'],
            [$obj_id, $source, $after_user_id]
        ));
    }

    /**
     * @return list<array<string, mixed>> all sources, oldest change first
     */
    public function history(int $obj_id, int $usr_id): array
    {
        return $this->rows($this->db->queryF(
            'SELECT * FROM ' . self::TABLE . ' WHERE obj_id = %s AND usr_id = %s ORDER BY changed_at, id',
            ['integer', 'integer'],
            [$obj_id, $usr_id]
        ));
    }

    /**
     * @return int number of deleted rows
     */
    public function deleteUser(int $obj_id, int $usr_id): int
    {
        return $this->db->manipulateF(
            'DELETE FROM ' . self::TABLE . ' WHERE obj_id = %s AND usr_id = %s',
            ['integer', 'integer'],
            [$obj_id, $usr_id]
        );
    }

    private function exists(int $obj_id, int $usr_id, string $source, string $state, int $changed_at): bool
    {
        $res = $this->db->queryF(
            'SELECT id FROM ' . self::TABLE
            . ' WHERE obj_id = %s AND usr_id = %s AND source = %s AND state = %s AND changed_at = %s',
            ['integer', 'integer', 'text', 'text', 'integer'],
            [$obj_id, $usr_id, $source, $state, $changed_at]
        );
        return $this->db->fetchAssoc($res) !== null;
    }

    /**
     * @return list<array<string, mixed>>
     */
    private function rows(ilDBStatement $res): array
    {
        $rows = [];
        while ($row = $this->db->fetchAssoc($res)) {
            $rows[] = $row;
        }
        return $rows;
    }
}
