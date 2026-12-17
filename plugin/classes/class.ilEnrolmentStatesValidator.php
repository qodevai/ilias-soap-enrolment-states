<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

/**
 * Format rules of the input parameters. Pure logic, no ILIAS globals.
 * Every message names the parameter. Texts are not trimmed: a value with a trailing line break is invalid.
 */
final class ilEnrolmentStatesValidator
{
    public const MAX_REMARK = 512;
    public const MAX_LIMIT = 1000;
    /** seconds that changed_at may lie ahead of the clock of this server */
    public const MAX_FUTURE = 300;

    // \z, not $: "$" would also match before a trailing line break
    private const STATE_PATTERN = '/\A[A-Z0-9_.\-]{1,32}\z/';
    private const SOURCE_PATTERN = '/\A[a-z0-9_\-]{1,32}\z/';
    private const CHANGED_AT_PATTERN = '/\A(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(Z|[+-]\d{2}:\d{2})\z/';

    /**
     * @throws InvalidArgumentException
     */
    public static function state(string $state): string
    {
        if (preg_match(self::STATE_PATTERN, $state) !== 1) {
            throw new InvalidArgumentException(
                'Invalid state: 1 to 32 characters of A-Z, 0-9, "_", "." and "-", for example HR.CANCELLED'
            );
        }
        return $state;
    }

    /**
     * @throws InvalidArgumentException
     */
    public static function source(string $source): string
    {
        if (preg_match(self::SOURCE_PATTERN, $source) !== 1) {
            throw new InvalidArgumentException(
                'Invalid source: 1 to 32 characters of a-z, 0-9, "_" and "-", for example hr'
            );
        }
        return $source;
    }

    /**
     * @param int $now unix time of this server
     * @return int unix time of $changed_at
     * @throws InvalidArgumentException
     */
    public static function changedAt(string $changed_at, int $now): int
    {
        $format = 'Invalid changed_at: use YYYY-MM-DDThh:mm:ss with an offset (Z, +hh:mm or -hh:mm), '
            . 'for example 2026-12-14T09:30:00+01:00';
        if (preg_match(self::CHANGED_AT_PATTERN, $changed_at, $m) !== 1) {
            throw new InvalidArgumentException($format);
        }
        [$year, $month, $day, $hour, $minute, $second] = array_map('intval', array_slice($m, 1, 6));
        $offset_ok = $m[7] === 'Z' || ((int) substr($m[7], 1, 2) <= 23 && (int) substr($m[7], 4, 2) <= 59);
        if (!checkdate($month, $day, $year) || $hour > 23 || $minute > 59 || $second > 59 || !$offset_ok) {
            throw new InvalidArgumentException($format);
        }
        $time = DateTimeImmutable::createFromFormat('Y-m-d\TH:i:sp', $changed_at);
        $errors = DateTimeImmutable::getLastErrors();
        if ($time === false || ($errors !== false && ($errors['warning_count'] > 0 || $errors['error_count'] > 0))) {
            throw new InvalidArgumentException($format);
        }
        if ($time->getTimestamp() > $now + self::MAX_FUTURE) {
            throw new InvalidArgumentException(
                'Invalid changed_at: more than ' . self::MAX_FUTURE . ' seconds in the future'
            );
        }
        return $time->getTimestamp();
    }

    /**
     * @throws InvalidArgumentException
     */
    public static function remark(string $remark): string
    {
        if (!mb_check_encoding($remark, 'UTF-8')) {
            throw new InvalidArgumentException('Invalid remark: not valid UTF-8');
        }
        if (mb_strlen($remark) > self::MAX_REMARK) {
            throw new InvalidArgumentException('Invalid remark: longer than ' . self::MAX_REMARK . ' characters');
        }
        // ILIAS replaces these characters without a message because it does not support utf8mb4
        if (preg_match('/[\x{10000}-\x{10FFFF}]/u', $remark) === 1) {
            throw new InvalidArgumentException('Invalid remark: characters above U+FFFF are not supported');
        }
        return $remark;
    }

    /**
     * PHP's SoapServer hands an xsd:int that is not a whole number over as a float (334.9 and 1e3 arrive as floats),
     * and a cast to int would cut it silently.
     *
     * @throws InvalidArgumentException
     */
    public static function wholeNumber(mixed $value, string $name): int
    {
        if (!is_int($value)) {
            throw new InvalidArgumentException("Invalid $name: must be a whole number");
        }
        return $value;
    }

    /**
     * @throws InvalidArgumentException
     */
    public static function limit(int $limit): int
    {
        if ($limit < 1 || $limit > self::MAX_LIMIT) {
            throw new InvalidArgumentException('Invalid limit: allowed range is 1 to ' . self::MAX_LIMIT);
        }
        return $limit;
    }

    /**
     * @throws InvalidArgumentException
     */
    public static function afterUserId(int $after_user_id): int
    {
        if ($after_user_id < 0) {
            throw new InvalidArgumentException('Invalid after_user_id: must not be negative');
        }
        return $after_user_id;
    }

    /**
     * @throws InvalidArgumentException
     */
    public static function userId(int $user_id): int
    {
        if ($user_id < 1) {
            throw new InvalidArgumentException('Invalid user_id: must be a positive number');
        }
        return $user_id;
    }
}
