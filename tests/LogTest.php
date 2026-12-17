<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

use PHPUnit\Framework\TestCase;

final class LogTest extends TestCase
{
    private const SECRET = 'geheim-remark';

    private function ilDatabaseException(string $pdoMessage): Exception
    {
        // ilDBPdo::query() builds the message of ilDatabaseException like this
        return new Exception('An undefined Database Exception occured. ' . $pdoMessage . ' QUERY: INSERT INTO t VALUES (\'' . self::SECRET . '\')', 10000);
    }

    public function testCodesOfAnIliasDatabaseException(): void
    {
        $e = $this->ilDatabaseException('SQLSTATE[45000]: <<Unknown error>>: 1644 forced ' . self::SECRET);
        $this->assertSame(['45000', 1644], ilEnrolmentStatesLog::databaseCodes($e));
    }

    public function testCodesOfAPdoException(): void
    {
        $e = new PDOException('SQLSTATE[23000]: ...' . self::SECRET);
        $e->errorInfo = ['23000', 1062, self::SECRET];
        $this->assertSame(['23000', 1062], ilEnrolmentStatesLog::databaseCodes($e));
    }

    public function testNoCodesWithoutAMatch(): void
    {
        $this->assertNull(ilEnrolmentStatesLog::databaseCodes(new RuntimeException('SQLSTATE[45000]: x: 1644 ')));
        // the fixed start is anchored: the same text inside the message is not read
        $this->assertNull(ilEnrolmentStatesLog::databaseCodes(
            new Exception('see An undefined Database Exception occured. SQLSTATE[45000]: x: 1644 y')
        ));
        $this->assertNull(ilEnrolmentStatesLog::databaseCodes(
            new Exception('An undefined Database Exception occured. SQLSTATE[4500]: x: 1644 y')
        ));
        $this->assertNull(ilEnrolmentStatesLog::databaseCodes(new PDOException('no error info')));
    }

    public function testTheLineHasCodesAndPlaceButNothingElseOfTheMessage(): void
    {
        $e = $this->ilDatabaseException('SQLSTATE[45000]: <<Unknown error>>: 1644 forced ' . self::SECRET);
        $line = ilEnrolmentStatesLog::errorLine($e, 'SomeMethod', __DIR__);
        $this->assertStringContainsString('SomeMethod: Exception, code 10000, SQLSTATE 45000, driver code 1644, thrown at LogTest.php:', $line);
        $this->assertStringContainsString('called from LogTest.php:', $line);
        $this->assertStringNotContainsString(self::SECRET, $line);
        $this->assertStringNotContainsString('QUERY', $line);
        $this->assertStringNotContainsString('forced', $line);
    }

    public function testTheLineOfAnExceptionWithoutCodes(): void
    {
        $line = ilEnrolmentStatesLog::errorLine(new RuntimeException(self::SECRET), 'M', '/nowhere');
        $this->assertStringStartsWith('M: RuntimeException, code 0, thrown at LogTest.php:', $line);
        $this->assertStringNotContainsString('SQLSTATE', $line);
        $this->assertStringNotContainsString(self::SECRET, $line);
    }

    public function testTheFallbackGetsTheLineWhenTheLoggerThrows(): void
    {
        $got = [];
        ilEnrolmentStatesLog::writeOrFallBack(
            function (string $line): void {
                throw new RuntimeException('down');
            },
            function (string $line) use (&$got): void {
                $got[] = $line;
            },
            'the line'
        );
        $this->assertSame(['the line'], $got);
    }

    public function testTheFallbackIsNotUsedWhenTheLoggerWorks(): void
    {
        $got = [];
        ilEnrolmentStatesLog::writeOrFallBack(
            function (string $line) use (&$got): void {
                $got[] = 'log ' . $line;
            },
            function (string $line) use (&$got): void {
                $got[] = 'fallback ' . $line;
            },
            'x'
        );
        $this->assertSame(['log x'], $got);
    }
}
