<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

final class ValidatorTest extends TestCase
{
    private const NOW = 1_800_000_000;

    private function assertInvalid(callable $call, string $parameter): void
    {
        try {
            $call();
        } catch (InvalidArgumentException $e) {
            $this->assertStringContainsString($parameter, $e->getMessage(), 'the message must name the parameter');
            return;
        }
        $this->fail("expected a fault that names $parameter");
    }

    #[DataProvider('validStates')]
    public function testStateAccepts(string $state): void
    {
        $this->assertSame($state, ilEnrolmentStatesValidator::state($state));
    }

    public static function validStates(): array
    {
        return [
            'code with a dot' => ['HR.CANCELLED'],
            'one character' => ['A'],
            'all character classes' => ['A_B-C.9'],
            'digits only' => ['0123'],
            '32 characters' => [str_repeat('A', 32)],
        ];
    }

    #[DataProvider('invalidStates')]
    public function testStateRejects(string $state): void
    {
        $this->assertInvalid(fn () => ilEnrolmentStatesValidator::state($state), 'state');
    }

    public static function invalidStates(): array
    {
        return [
            'empty' => [''],
            'lower case' => ['hr.cancelled'],
            'mixed case' => ['Hr.CANCELLED'],
            '33 characters' => [str_repeat('A', 33)],
            'space' => ['JE AL'],
            'slash' => ['JE/AL'],
            'umlaut' => ['JÄ'],
            'trailing line break' => ["HR.CANCELLED\n"],
            'leading space' => [' HR.CANCELLED'],
            'NUL byte' => ["JE\0AL"],
        ];
    }

    #[DataProvider('validSources')]
    public function testSourceAccepts(string $source): void
    {
        $this->assertSame($source, ilEnrolmentStatesValidator::source($source));
    }

    public static function validSources(): array
    {
        return [
            'hr' => ['hr'],
            'one character' => ['a'],
            'all character classes' => ['a_b-c9'],
            '32 characters' => [str_repeat('a', 32)],
        ];
    }

    #[DataProvider('invalidSources')]
    public function testSourceRejects(string $source): void
    {
        $this->assertInvalid(fn () => ilEnrolmentStatesValidator::source($source), 'source');
    }

    public static function invalidSources(): array
    {
        return [
            'empty' => [''],
            'upper case' => ['HR'],
            'mixed case' => ['Hr'],
            'dot' => ['crm.spike'],
            '33 characters' => [str_repeat('a', 33)],
            'space' => ['en gage'],
            'trailing line break' => ["hr\n"],
        ];
    }

    #[DataProvider('validTimes')]
    public function testChangedAtAccepts(string $text, int $expected): void
    {
        $this->assertSame($expected, ilEnrolmentStatesValidator::changedAt($text, self::NOW));
    }

    public static function validTimes(): array
    {
        return [
            'offset +01:00 is converted to UTC' => ['2026-12-10T16:45:00+01:00', gmmktime(15, 45, 0, 12, 10, 2026)],
            'Z' => ['2026-12-10T15:45:00Z', gmmktime(15, 45, 0, 12, 10, 2026)],
            'offset -05:00' => ['2026-12-10T10:45:00-05:00', gmmktime(15, 45, 0, 12, 10, 2026)],
            'offset +00:00' => ['2026-12-10T15:45:00+00:00', gmmktime(15, 45, 0, 12, 10, 2026)],
            'offset with minutes' => ['2026-12-10T21:15:00+05:30', gmmktime(15, 45, 0, 12, 10, 2026)],
            'last second of a day' => ['2026-12-10T23:59:59Z', gmmktime(23, 59, 59, 12, 10, 2026)],
            'leap day' => ['2024-02-29T00:00:00Z', gmmktime(0, 0, 0, 2, 29, 2024)],
            'old date' => ['1999-12-31T23:59:59Z', gmmktime(23, 59, 59, 12, 31, 1999)],
            'now plus 300 seconds' => [gmdate('Y-m-d\TH:i:s\Z', self::NOW + 300), self::NOW + 300],
        ];
    }

    #[DataProvider('invalidTimes')]
    public function testChangedAtRejects(string $text): void
    {
        $this->assertInvalid(fn () => ilEnrolmentStatesValidator::changedAt($text, self::NOW), 'changed_at');
    }

    public static function invalidTimes(): array
    {
        return [
            'empty' => [''],
            'no offset' => ['2026-12-10T16:45:00'],
            'fractions of a second' => ['2026-12-10T16:45:00.500+01:00'],
            'impossible date' => ['2026-02-30T10:00:00+01:00'],
            'no leap day in 2026' => ['2026-02-29T10:00:00Z'],
            'month 13' => ['2026-13-01T10:00:00Z'],
            'day 0' => ['2026-12-00T10:00:00Z'],
            'hour 24' => ['2026-12-10T24:00:00Z'],
            'minute 60' => ['2026-12-10T10:60:00Z'],
            'second 60' => ['2026-12-10T10:00:60Z'],
            'space instead of T' => ['2026-12-10 16:45:00Z'],
            'lower case t' => ['2026-12-10t16:45:00Z'],
            'lower case z' => ['2026-12-10T16:45:00z'],
            'offset without colon' => ['2026-12-10T16:45:00+0100'],
            'offset hours only' => ['2026-12-10T16:45:00+01'],
            'offset hour 24' => ['2026-12-10T16:45:00+24:00'],
            'offset minute 60' => ['2026-12-10T16:45:00+01:60'],
            'short digits' => ['2026-1-1T1:2:3Z'],
            'German format' => ['10.12.2026 16:45'],
            'date only' => ['2026-12-10'],
            'leading space' => [' 2026-12-10T16:45:00Z'],
            'trailing space' => ['2026-12-10T16:45:00Z '],
            'trailing line break' => ["2026-12-10T16:45:00Z\n"],
            'year 0000' => ['0000-12-10T16:45:00Z'],
            'in the future' => [gmdate('Y-m-d\TH:i:s\Z', self::NOW + 301)],
            'far in the future' => ['2031-01-01T00:00:00+01:00'],
        ];
    }

    public function testChangedAtFutureMessageSaysWhy(): void
    {
        $this->expectExceptionMessage('in the future');
        ilEnrolmentStatesValidator::changedAt(gmdate('Y-m-d\TH:i:s\Z', self::NOW + 301), self::NOW);
    }

    public function testChangedAtFormatMessageShowsExample(): void
    {
        $this->expectExceptionMessage('for example 2026-12-14T09:30:00+01:00');
        ilEnrolmentStatesValidator::changedAt('2026-12-10T16:45:00', self::NOW);
    }

    #[DataProvider('validRemarks')]
    public function testRemarkAccepts(string $remark): void
    {
        $this->assertSame($remark, ilEnrolmentStatesValidator::remark($remark));
    }

    public static function validRemarks(): array
    {
        return [
            'empty' => [''],
            'special characters' => ['<a href="x">Schicht & \'Nacht\'</a> äöüß ]]>'],
            '512 characters' => [str_repeat('x', 512)],
            '512 umlauts (more than 512 bytes)' => [str_repeat('ä', 512)],
            'U+FFFF' => ["\u{FFFF}"],
            'line break' => ["a\nb"],
        ];
    }

    #[DataProvider('invalidRemarks')]
    public function testRemarkRejects(string $remark): void
    {
        $this->assertInvalid(fn () => ilEnrolmentStatesValidator::remark($remark), 'remark');
    }

    public static function invalidRemarks(): array
    {
        return [
            '513 characters' => [str_repeat('x', 513)],
            '513 umlauts' => [str_repeat('ä', 513)],
            'emoji' => ["storniert \u{1F600}"],
            'U+10000' => ["\u{10000}"],
            'invalid UTF-8' => ["a\xC3\x28b"],
            'Latin-1 byte' => ["Schl\xFCssel"],
        ];
    }

    #[DataProvider('validLimits')]
    public function testLimitAccepts(int $limit): void
    {
        $this->assertSame($limit, ilEnrolmentStatesValidator::limit($limit));
    }

    public static function validLimits(): array
    {
        return ['lowest' => [1], 'middle' => [500], 'highest' => [1000]];
    }

    #[DataProvider('invalidLimits')]
    public function testLimitRejects(int $limit): void
    {
        $this->assertInvalid(fn () => ilEnrolmentStatesValidator::limit($limit), 'limit');
    }

    public static function invalidLimits(): array
    {
        return ['zero' => [0], 'negative' => [-1], 'one too many' => [1001]];
    }

    public function testLimitMessageShowsRange(): void
    {
        $this->expectExceptionMessage('1 to 1000');
        ilEnrolmentStatesValidator::limit(0);
    }

    public function testAfterUserId(): void
    {
        $this->assertSame(0, ilEnrolmentStatesValidator::afterUserId(0));
        $this->assertSame(334, ilEnrolmentStatesValidator::afterUserId(334));
        $this->assertInvalid(fn () => ilEnrolmentStatesValidator::afterUserId(-1), 'after_user_id');
    }

    public function testUserId(): void
    {
        $this->assertSame(1, ilEnrolmentStatesValidator::userId(1));
        $this->assertInvalid(fn () => ilEnrolmentStatesValidator::userId(0), 'user_id');
        $this->assertInvalid(fn () => ilEnrolmentStatesValidator::userId(-5), 'user_id');
    }

    public function testWholeNumber(): void
    {
        $this->assertSame(334, ilEnrolmentStatesValidator::wholeNumber(334, 'user_id'));
        $this->assertSame(0, ilEnrolmentStatesValidator::wholeNumber(0, 'after_user_id'));
        $this->assertSame(-5, ilEnrolmentStatesValidator::wholeNumber(-5, 'user_id'));
    }

    /**
     * @param mixed $value what PHP's SoapServer can hand over for an xsd:int
     */
    #[DataProvider('notWholeNumbers')]
    public function testWholeNumberRefusesAnythingButAnInt(mixed $value): void
    {
        $this->assertInvalid(fn () => ilEnrolmentStatesValidator::wholeNumber($value, 'ref_id'), 'ref_id');
    }

    /**
     * @return array<string, array{mixed}>
     */
    public static function notWholeNumbers(): array
    {
        return [
            'fraction' => [334.9],
            'exponent' => [1e3],
            'whole float' => [1000.0],
            'text' => ['12'],
            'empty text' => [''],
            'null' => [null],
            'bool' => [true],
        ];
    }
}
