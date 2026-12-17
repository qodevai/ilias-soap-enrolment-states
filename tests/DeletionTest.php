<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

use PHPUnit\Framework\TestCase;

require_once __DIR__ . '/FakeDatabase.php';

final class DeletionTest extends TestCase
{
    /** @var list<string> */
    private array $events = [];

    private function deletion(FakeDatabase $db, int $failOnLogCall = 0, bool $failAlways = false): ilEnrolmentStatesDeletion
    {
        $calls = 0;
        $db->events = &$this->events;
        return new ilEnrolmentStatesDeletion(
            new ilEnrolmentStatesRepository($db),
            function (string $line) use (&$calls, $failOnLogCall, $failAlways): void {
                $calls++;
                if ($failAlways || $calls === $failOnLogCall) {
                    throw new RuntimeException('log failed');
                }
                $this->events[] = 'log: ' . $line;
            },
            function (string $line): void {
                $this->events[] = 'fallback: ' . $line;
            }
        );
    }

    public function testLogsBeforeAndAfterTheDelete(): void
    {
        $db = new FakeDatabase();
        $db->deleteResult = 3;
        $this->assertSame(3, $this->deletion($db)->run(171, 512, 334, 6));
        $this->assertCount(3, $this->events);
        $this->assertStringStartsWith('log: ilEnrolmentStatesDeletion: deleteEnrolmentStates deletes the rows of user 334 '
            . 'in course ref_id 171 (obj_id 512), called by user 6', $this->events[0]);
        $this->assertSame('delete', $this->events[1]);
        $this->assertSame('log: ilEnrolmentStatesDeletion: deleteEnrolmentStates removed 3 row(s) of user 334 '
            . 'in course ref_id 171 (obj_id 512), called by user 6', $this->events[2]);
    }

    public function testNothingIsDeletedWhenTheFirstEntryFails(): void
    {
        $db = new FakeDatabase();
        $db->deleteResult = 3;
        try {
            $this->deletion($db, failOnLogCall: 1)->run(171, 512, 334, 6);
            $this->fail('the exception of the logger must go on');
        } catch (RuntimeException) {
            $this->assertSame(0, $db->deletes);
            $this->assertSame([], $this->events);
        }
    }

    public function testTheNumberIsReturnedAndTheFallbackGetsTheLineWhenTheSecondEntryFails(): void
    {
        $db = new FakeDatabase();
        $db->deleteResult = 3;
        $this->assertSame(3, $this->deletion($db, failOnLogCall: 2)->run(171, 512, 334, 6));
        $this->assertSame(1, $db->deletes);
        $this->assertStringStartsWith('fallback: ilEnrolmentStatesDeletion: deleteEnrolmentStates removed 3 row(s) of user 334', end($this->events));
    }
}
