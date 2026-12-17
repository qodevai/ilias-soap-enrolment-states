<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

/**
 * Shared session, permission and error handling. Every method checks the rights of the authenticated SOAP user.
 * No method loads the member list of the course, and no method writes an ILIAS table.
 */
abstract class ilEnrolmentStatesMethod extends ilAbstractSoapMethod
{
    // ilSoapPluginException passes the code to Exception, which needs an int.
    protected const ERR_CLIENT = 400;
    protected const ERR_SERVER = 500;

    protected const TYPE_STRING = 'xsd:string';
    protected const TYPE_INT = 'xsd:int';

    public function getServiceNamespace(): string
    {
        return 'urn:' . ilEnrolmentStatesPlugin::PLUGIN_NAME;
    }

    /**
     * @param array<int, mixed> $params positional SOAP parameters, sid first
     */
    public function execute(array $params)
    {
        try {
            $this->checkParameters($params);
            $this->initIliasAndCheckSession((string) $params[0]);
            return $this->run($params);
        } catch (ilSoapPluginException $e) {
            throw $e;
        } catch (Throwable $e) {
            // ILIAS hands only ilSoapPluginException messages to the caller. Anything else would reach the
            // caller as a raw fault. A database exception can hold the SQL text with the remark.
            $this->logError($e);
            $this->raiseError('Internal error. See the ILIAS log for details.', self::ERR_SERVER);
        }
    }

    /**
     * The log gets the exception class, the codes and the place, never the message or the trace: the message
     * can hold SQL with the remark, the trace holds the arguments of the calls. When the ILIAS logger fails,
     * the same line goes to the PHP error log.
     */
    protected function logError(Throwable $e): void
    {
        ilEnrolmentStatesLog::writeOrFallBack(
            function (string $line): void {
                global $DIC;
                $DIC->logger()->root()->error($line);
            },
            static function (string $line): void {
                error_log($line);
            },
            ilEnrolmentStatesLog::errorLine($e, static::class, dirname(__DIR__))
        );
    }

    /**
     * @param array<int, mixed> $params
     */
    abstract protected function run(array $params): string;

    /**
     * @template T
     * @param callable(): T $check one of the checks of ilEnrolmentStatesValidator
     * @return T
     * @throws ilSoapPluginException the message names the parameter
     */
    protected function valid(callable $check): mixed
    {
        try {
            return $check();
        } catch (InvalidArgumentException $e) {
            $this->raiseError($e->getMessage(), self::ERR_CLIENT);
        }
    }

    /**
     * @throws ilSoapPluginException the message names the parameter
     */
    protected function whole(mixed $value, string $name): int
    {
        return $this->valid(fn () => ilEnrolmentStatesValidator::wholeNumber($value, $name));
    }

    protected function repository(): ilEnrolmentStatesRepository
    {
        global $DIC;
        return new ilEnrolmentStatesRepository($DIC->database());
    }

    protected function callerId(): int
    {
        global $DIC;
        return $DIC->user()->getId();
    }

    /**
     * @return int obj_id of the course behind $ref_id; the caller has manage_members on it
     * @throws ilSoapPluginException
     */
    protected function courseForManager(int $ref_id): int
    {
        global $DIC;
        if (ilObject::_lookupType($ref_id, true) !== 'crs') {
            $this->raiseError("Invalid ref_id $ref_id: not a course", self::ERR_CLIENT);
        }
        if (!$DIC->access()->checkAccessOfUser($this->callerId(), 'manage_members', '', $ref_id)) {
            $this->raiseError('Permission denied: manage_members is required on the course', self::ERR_CLIENT);
        }
        return (int) ilObject::_lookupObjId($ref_id);
    }
}
