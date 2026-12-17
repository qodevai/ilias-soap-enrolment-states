<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

/**
 * A scripted database: each read of "SELECT id" takes the next answer of $existsAnswers, insert() throws $insertError.
 */
final class FakeDatabase implements ilDBInterface
{
    /** @var list<bool> */
    public array $existsAnswers = [];
    public ?Throwable $insertError = null;
    public int $inserts = 0;
    public int $deletes = 0;
    public int $deleteResult = 0;
    /** @var list<string> */
    public array $events = [];
    private bool $nextRowPresent = false;

    public function insert(string $table_name, array $values): int
    {
        $this->events[] = 'insert';
        if ($this->insertError !== null) {
            throw $this->insertError;
        }
        $this->inserts++;
        return 1;
    }

    public function nextId(string $table_name): int
    {
        return 1;
    }

    public function queryF(string $query, array $types, array $values): ilDBStatement
    {
        $this->nextRowPresent = array_shift($this->existsAnswers) ?? false;
        return new class () implements ilDBStatement {
        };
    }

    public function fetchAssoc(ilDBStatement $statement): ?array
    {
        $present = $this->nextRowPresent;
        $this->nextRowPresent = false;
        return $present ? ['id' => 7] : null;
    }

    public function setLimit(int $limit, int $offset = 0): void
    {
    }

    public function manipulateF(string $query, array $types, array $values): int
    {
        $this->events[] = 'delete';
        $this->deletes++;
        return $this->deleteResult;
    }
}
