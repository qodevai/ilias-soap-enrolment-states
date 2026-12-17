<#1>
<?php
// SPDX-License-Identifier: GPL-3.0-only

/** @var ilDBInterface $ilDB */
// Step 1 is final from the first release on: a later change of the table is a new step.
// No tableExists guard: a left-over table can lack the unique key or hold old personal data, so createTable must
// fail and the administrator cleans up by hand (README).
$ilDB->createTable('enrsoap_log', [
    'id' => ['type' => 'integer', 'length' => 8, 'notnull' => true],
    'obj_id' => ['type' => 'integer', 'length' => 4, 'notnull' => true],
    'usr_id' => ['type' => 'integer', 'length' => 4, 'notnull' => true],
    // the writing system, lower case
    'source' => ['type' => 'text', 'length' => 32, 'notnull' => true],
    // the state code, upper case
    'state' => ['type' => 'text', 'length' => 32, 'notnull' => true],
    // when the state changed in the source system, unix time (UTC)
    'changed_at' => ['type' => 'integer', 'length' => 8, 'notnull' => true],
    // when and by which SOAP user the row was written
    'recorded_at' => ['type' => 'integer', 'length' => 8, 'notnull' => true],
    'recorded_by' => ['type' => 'integer', 'length' => 4, 'notnull' => true],
    'remark' => ['type' => 'text', 'length' => 512, 'notnull' => false],
]);
$ilDB->addPrimaryKey('enrsoap_log', ['id']);
$ilDB->createSequence('enrsoap_log');
// repeated writes, history and delete (one change is stored once)
$ilDB->addUniqueConstraint('enrsoap_log', ['obj_id', 'usr_id', 'source', 'changed_at', 'state'], 'u1');
// current states of one source, one page after a user id
$ilDB->addIndex('enrsoap_log', ['obj_id', 'source', 'usr_id', 'changed_at', 'id'], 'i1');
?>
