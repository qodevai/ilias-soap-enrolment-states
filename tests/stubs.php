<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

/**
 * The part of the ILIAS database interface that the repository uses, so that the unit tests run without ILIAS.
 */
interface ilDBStatement
{
}

interface ilDBInterface
{
    public function insert(string $table_name, array $values): int;

    public function nextId(string $table_name): int;

    public function queryF(string $query, array $types, array $values): ilDBStatement;

    public function fetchAssoc(ilDBStatement $statement): ?array;

    public function setLimit(int $limit, int $offset = 0): void;

    public function manipulateF(string $query, array $types, array $values): int;
}
