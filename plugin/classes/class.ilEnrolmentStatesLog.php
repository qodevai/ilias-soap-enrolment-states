<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

/**
 * What the plugin writes to the ILIAS log. No ILIAS globals: the caller passes the logger as a closure.
 */
final class ilEnrolmentStatesLog
{
    /**
     * ilDatabaseException has no error info. Its message is a fixed ILIAS text, then the PDO message
     * "SQLSTATE[xxxxx]: <text>: <number> <text of the server> QUERY: <SQL with the values>". Only SQLSTATE and number
     * are read, anchored at the start, because everything after them can hold the remark.
     */
    private const DATABASE_EXCEPTION_START = '/\AAn undefined Database Exception occured\. '
        . 'SQLSTATE\[([0-9A-Z]{5})\]: [^:]{1,100}: (\d{1,6}) /';

    /**
     * The log line of an unexpected error: class, codes and place, never the message and never the trace
     * arguments. The message can hold SQL with the remark.
     *
     * @param string $plugin_dir calls from files below it are named in the line
     */
    public static function errorLine(Throwable $e, string $method_class, string $plugin_dir): string
    {
        $line = $method_class . ': ' . get_class($e) . ', code ' . $e->getCode();
        $codes = self::databaseCodes($e);
        if ($codes !== null) {
            $line .= ', SQLSTATE ' . $codes[0] . ', driver code ' . $codes[1];
        }
        $line .= ', thrown at ' . basename($e->getFile()) . ':' . $e->getLine();
        foreach ($e->getTrace() as $frame) {
            if (isset($frame['file'], $frame['line']) && str_starts_with($frame['file'], $plugin_dir)) {
                $line .= ', called from ' . basename($frame['file']) . ':' . $frame['line'];
                break;
            }
        }
        return $line;
    }

    /**
     * @return array{0: string, 1: int}|null SQLSTATE and driver error number, null when the exception has none
     */
    public static function databaseCodes(Throwable $e): ?array
    {
        if ($e instanceof PDOException && isset($e->errorInfo[0], $e->errorInfo[1])
            && preg_match('/\A[0-9A-Z]{5}\z/', (string) $e->errorInfo[0]) === 1) {
            return [(string) $e->errorInfo[0], (int) $e->errorInfo[1]];
        }
        if (preg_match(self::DATABASE_EXCEPTION_START, $e->getMessage(), $m) === 1) {
            return [$m[1], (int) $m[2]];
        }
        return null;
    }

    /**
     * Writes the line with the ILIAS logger. When the logger throws, the same line goes to the fallback (the PHP
     * error log), so the line is not lost and the caller of the SOAP method sees no new error.
     *
     * @param Closure(string): void $log
     * @param Closure(string): void $fallback
     */
    public static function writeOrFallBack(Closure $log, Closure $fallback, string $line): void
    {
        try {
            $log($line);
        } catch (Throwable) {
            $fallback($line);
        }
    }
}
