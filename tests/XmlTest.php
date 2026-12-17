<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

use PHPUnit\Framework\TestCase;

final class XmlTest extends TestCase
{
    /**
     * @param array<string, mixed> $override
     * @return array<string, mixed>
     */
    private function row(array $override = []): array
    {
        return $override + [
            'usr_id' => 334,
            'source' => 'hr',
            'state' => 'HR.CANCELLED',
            'changed_at' => gmmktime(15, 45, 0, 12, 10, 2026),
            'recorded_at' => gmmktime(19, 10, 2, 12, 14, 2026),
            'recorded_by' => 6,
            'remark' => null,
        ];
    }

    private function parse(string $xml): SimpleXMLElement
    {
        $parsed = simplexml_load_string($xml);
        $this->assertNotFalse($parsed, 'the output is well-formed XML');
        return $parsed;
    }

    public function testRootAttributes(): void
    {
        $xml = $this->parse(ilEnrolmentStatesXml::states('EnrolmentStates', 171, 512, []));
        $this->assertSame('EnrolmentStates', $xml->getName());
        $this->assertSame('171', (string) $xml['ref_id']);
        $this->assertSame('512', (string) $xml['obj_id']);
        $this->assertCount(0, $xml->State);
    }

    public function testHistoryRootName(): void
    {
        $xml = $this->parse(ilEnrolmentStatesXml::states('EnrolmentStateHistory', 1, 2, [$this->row()]));
        $this->assertSame('EnrolmentStateHistory', $xml->getName());
    }

    public function testStateAttributes(): void
    {
        $xml = $this->parse(ilEnrolmentStatesXml::states('EnrolmentStates', 171, 512, [$this->row()]));
        $state = $xml->State[0];
        $this->assertSame('334', (string) $state['usr_id']);
        $this->assertSame('hr', (string) $state['source']);
        $this->assertSame('HR.CANCELLED', (string) $state['state']);
        $this->assertSame('6', (string) $state['recorded_by']);
        $this->assertSame('', (string) $state);
    }

    public function testTimesAreInUtc(): void
    {
        // 16:45 in Berlin (+01:00) is 15:45 UTC
        $unix = (new DateTimeImmutable('2026-12-10T16:45:00+01:00'))->getTimestamp();
        $xml = $this->parse(ilEnrolmentStatesXml::states('EnrolmentStates', 1, 2, [$this->row(['changed_at' => $unix])]));
        $this->assertSame('2026-12-10T15:45:00Z', (string) $xml->State[0]['changed_at']);
        $this->assertSame('2026-12-14T19:10:02Z', (string) $xml->State[0]['recorded_at']);
    }

    public function testUtcDoesNotDependOnTheServerTimeZone(): void
    {
        $before = date_default_timezone_get();
        date_default_timezone_set('Asia/Tokyo');
        try {
            $xml = $this->parse(ilEnrolmentStatesXml::states('EnrolmentStates', 1, 2, [$this->row()]));
        } finally {
            date_default_timezone_set($before);
        }
        $this->assertSame('2026-12-10T15:45:00Z', (string) $xml->State[0]['changed_at']);
    }

    public function testRemarkWithSpecialCharactersRoundTrips(): void
    {
        $remark = 'Schicht <Nacht> & "krank" \'ok\' äöüß ]]> a&amp;b';
        $xml = $this->parse(ilEnrolmentStatesXml::states('EnrolmentStates', 1, 2, [$this->row(['remark' => $remark])]));
        $this->assertSame($remark, (string) $xml->State[0]);
    }

    public function testRemarkIsTheTextOfTheElementNotAnAttribute(): void
    {
        $out = ilEnrolmentStatesXml::states('EnrolmentStates', 1, 2, [$this->row(['remark' => 'x'])]);
        $this->assertStringContainsString('>x</State>', $out);
        $this->assertStringNotContainsString('remark=', $out);
    }

    public function testSpecialCharactersInAttributesAreEscaped(): void
    {
        // the format rules keep these out of the table, but the writer must not depend on that
        $xml = $this->parse(ilEnrolmentStatesXml::states('EnrolmentStates', 1, 2, [
            $this->row(['source' => 'a"b<c&d', 'state' => '"><x/>']),
        ]));
        $this->assertSame('a"b<c&d', (string) $xml->State[0]['source']);
        $this->assertSame('"><x/>', (string) $xml->State[0]['state']);
        $this->assertCount(1, $xml->State);
    }

    public function testRowsKeepTheirOrder(): void
    {
        $xml = $this->parse(ilEnrolmentStatesXml::states('EnrolmentStates', 1, 2, [
            $this->row(['usr_id' => 7]),
            $this->row(['usr_id' => 3]),
            $this->row(['usr_id' => 9]),
        ]));
        $ids = [];
        foreach ($xml->State as $state) {
            $ids[] = (string) $state['usr_id'];
        }
        $this->assertSame(['7', '3', '9'], $ids);
    }

    public function testEmptyRemarkIsEmptyText(): void
    {
        $xml = $this->parse(ilEnrolmentStatesXml::states('EnrolmentStates', 1, 2, [$this->row(['remark' => ''])]));
        $this->assertSame('', (string) $xml->State[0]);
    }
}
