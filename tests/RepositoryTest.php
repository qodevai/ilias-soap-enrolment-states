<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

use PHPUnit\Framework\TestCase;

require_once __DIR__ . '/FakeDatabase.php';

final class RepositoryTest extends TestCase
{
    private function duplicate(int $driver_code): PDOException
    {
        $e = new PDOException('SQLSTATE[23000]: Integrity constraint violation');
        $e->errorInfo = ['23000', $driver_code, 'Duplicate entry'];
        return $e;
    }

    private function append(FakeDatabase $db): bool
    {
        return (new ilEnrolmentStatesRepository($db))->append(1, 2, 'hr', 'HR.CANCELLED', 1000, 6, '');
    }

    public function testWritesWhenAbsent(): void
    {
        $db = new FakeDatabase();
        $db->existsAnswers = [false];
        $this->assertTrue($this->append($db));
        $this->assertSame(1, $db->inserts);
    }

    public function testReturnsFalseWithoutInsertWhenTheChangeIsStored(): void
    {
        $db = new FakeDatabase();
        $db->existsAnswers = [true];
        $this->assertFalse($this->append($db));
        $this->assertSame(0, $db->inserts);
    }

    public function testDuplicateKeyWithTheRowPresentReturnsFalse(): void
    {
        $db = new FakeDatabase();
        $db->existsAnswers = [false, true];
        $db->insertError = $this->duplicate(1062);
        $this->assertFalse($this->append($db));
    }

    public function testDuplicateKeyWithoutTheRowIsRethrown(): void
    {
        $db = new FakeDatabase();
        $db->existsAnswers = [false, false];
        $db->insertError = $this->duplicate(1062);
        $this->expectException(PDOException::class);
        $this->append($db);
    }

    public function testAnotherDatabaseErrorIsRethrownEvenWhenTheRowIsPresent(): void
    {
        $db = new FakeDatabase();
        // the row is "present" on the second read: the error code alone must decide
        $db->existsAnswers = [false, true];
        $db->insertError = $this->duplicate(1644);
        $this->expectException(PDOException::class);
        $this->append($db);
    }

    public function testAnErrorWithoutErrorInfoIsRethrown(): void
    {
        $db = new FakeDatabase();
        $db->existsAnswers = [false, true];
        $db->insertError = new PDOException('no info');
        $this->expectException(PDOException::class);
        $this->append($db);
    }
}
