<?php

// SPDX-License-Identifier: GPL-3.0-only

declare(strict_types=1);

class ilEnrolmentStatesXml
{
    /**
     * @param list<array<string, mixed>> $rows rows of the state log
     */
    public static function states(string $root, int $ref_id, int $obj_id, array $rows): string
    {
        $w = new XMLWriter();
        $w->openMemory();
        $w->startElement($root);
        $w->writeAttribute('ref_id', (string) $ref_id);
        $w->writeAttribute('obj_id', (string) $obj_id);
        foreach ($rows as $row) {
            $w->startElement('State');
            $w->writeAttribute('usr_id', (string) $row['usr_id']);
            $w->writeAttribute('source', (string) $row['source']);
            $w->writeAttribute('state', (string) $row['state']);
            $w->writeAttribute('changed_at', self::iso((int) $row['changed_at']));
            $w->writeAttribute('recorded_at', self::iso((int) $row['recorded_at']));
            $w->writeAttribute('recorded_by', (string) $row['recorded_by']);
            if ($row['remark'] !== null) {
                $w->text((string) $row['remark']);
            }
            $w->endElement();
        }
        $w->endElement();
        return $w->outputMemory();
    }

    private static function iso(int $unix): string
    {
        return gmdate('Y-m-d\TH:i:s\Z', $unix);
    }
}
