# Design

## Context

See proposal.md for the motivation. The spike (branch `spike/own-state-table`, 302170e) is the starting point: one base class with the
session and permission checks, one class per method, a repository and an XML writer. Its 25 end-to-end checks passed on
ILIAS 10.11. The sibling plugin `CourseUserFields` sets the house style.

Constraints: the table lives in the ILIAS database, with MySQL or MariaDB and a collation that ignores case. ILIAS gives
a plugin a numbered update script (`sql/dbupdate.php`) and an uninstall hook.

## Goals / Non-Goals

**Goals:** small code, no read of the member list, constant cost per page, no ILIAS table written.

**Non-Goals:** support for ILIAS 9 or 11, for PostgreSQL, or for data of the spike.

## Decisions

### 1. `source` is required and part of the key
The current state is asked per source, so a row without a source would belong to nobody. An optional source would need a
special "empty" source in each query. Rejected: one current state over all sources (Jan decided for per source).

### 2. `getEnrolmentStates` takes one source
One row per user keeps paging simple. Rejected: all sources in one list. A page could then end in the middle of a user,
and the caller would need a cursor of two values. A caller with two sources makes two calls. The state of a single user
is in the history, which has all sources. So the spike's `user_id` filter is removed.

### 3. Paging after a user id
In the spike the last page of 20,000 users took 109 ms and the first 28 ms. An offset also skips a user when rows are
deleted between two pages. `usr_id > after_user_id ORDER BY usr_id LIMIT n` has neither problem.

### 4. `changed_at` is required
With "empty means now" a repeated call gets a new time and is stored twice. A mirror always knows the time of the change.

### 5. A unique key makes repeated writes safe
The spike reads first and then inserts, so two equal calls at the same time both insert. A unique constraint on
(`obj_id`, `usr_id`, `source`, `changed_at`, `state`) closes this. The plugin reads first and then inserts. ILIAS'
`insert()` calls PDO directly, so a duplicate key arrives as `PDOException` with driver code 1062, not as
`ilDatabaseException` (read in the 10.11 code). On 1062 the plugin reads again: row present means `0`, else the exception goes on. Every other
exception goes on. Rejected: a table lock, because it blocks all other writers.

### 6. Upper-case states, lower-case sources
The collation ignores case, so the key treats `HR.CANCELLED` and `hr.cancelled` as equal while PHP does not. One allowed case for each
field removes the difference. The known codes of the HR system are all upper case. Rejected: a binary collation, because
the ILIAS database layer does not offer it for one column.

### 7. Table and indexes
Table `enrsoap_log`: `id`, `obj_id`, `usr_id`, `source` (not null), `state`, `changed_at`, `recorded_at`, `recorded_by`,
`remark` (null).
- Unique key (`obj_id`, `usr_id`, `source`, `changed_at`, `state`): repeated writes, history, delete.
- Index (`obj_id`, `source`, `usr_id`, `changed_at`, `id`): current states per source and page.

Names of indexes and keys have at most 3 characters in ILIAS. Rejected: only the unique key. Its second column is the user,
so a page of one source would read the rows of all sources. A third index for the history is not needed, because one
user in one course has few rows.

Rows are stored by `obj_id`. An ILIAS course has exactly one reference (courses cannot be linked), so `ref_id` and
`obj_id` always mean the same course, and the check on `ref_id` covers all its rows.

### 8. Step 1 of the update script is rewritten
The spike was never on a server. A second step that repairs the spike's table would stay in the code forever for local test
data. Local systems uninstall the spike first. From the first release on, a step is never changed again.

### 9. Delete has no user check and leaves a log line
The main use is after the ILIAS account is deleted, so the method must not ask for an existing user. Because the deletion is final,
the ILIAS log keeps who deleted how many rows for which user id and course. The log line has no state and no remark.
Rejected: no user id in the log. Then nobody could answer whether a requested deletion was done. The id alone names no
person after the account is gone.

There is one entry before the delete and one with the number of rows after it. If the first one fails, nothing is deleted. If
the second one fails, the first one is the proof and the caller still gets the number. Rejected: one entry after the delete, because
a failed log would lose the proof of a final deletion. Rejected: a transaction, because ILIAS refuses it on MySQL and
MariaDB (`ilDBPdoMySQLInnoDB::supportsTransactions()` is false in 10.11). ILIAS drops entries without an error when its log is off or its
level is above warning; the plugin cannot see this, so the README states the needed settings.

### 10. Errors
Same as `CourseUserFields`: only `ilSoapPluginException` texts reach the caller. Everything else is logged and becomes
"Internal error". ILIAS drops the code of the exception and always sends the fault code `SOAP-ENV:Server`
(`soap/include/inc.soap_functions.php`), so a caller can tell faults apart by the text only.

An `ilDatabaseException` can contain the whole SQL statement with the remark. The log entry therefore has the exception
class, the SQLSTATE, the driver error number and the place in the code, not the message. For an `ilDatabaseException`
both values come from the fixed start of the message, because ILIAS does not keep them in another way. When the ILIAS
logger itself fails, the entry goes to the PHP error log and the caller still gets the generic fault. Rejected: logging the message as
`CourseUserFields` does, because the rows here are personal data.

### 11. Characters above U+FFFF are refused
ILIAS replaces them silently before it writes, because it does not support `utf8mb4`. A mirror must not change a text
without a message. Rejected: storing the remark encoded, because other readers of the table could not read it.

### 12. Uninstall runs in the Administration
ILIAS 10 has no setup command that uninstalls a plugin. README describes the Administration page. The test calls the same
method of ILIAS that the page calls.

### 13. The update script does not skip an existing table
A left-over table can lack the unique key or hold old personal data. `createTable` then fails, and the administrator
cleans up by hand. Rejected: `tableExists`, because it would register such a table as installed.

### 14. Version
`plugin.php` says `0.1.0`; the changelog keeps the content under "Unreleased" until Jan decides on a release.

## Risks / Trade-offs

- [Rows of a deleted course cannot be reached over SOAP] → README says: delete the rows first. An `EventHook` plugin is
  the later solution.
- [A caller deletes rows and the source sends them again] → the caller must stop the source first. README says so.
- [PHP caches the WSDL for 24 hours, so new methods can fail with "Procedure not present"] → README names the cache files.
- [An active plugin whose class is not in the class map breaks every ILIAS page] → README gives the order of the steps and
  the way back.
- [CI cannot run without a remote] → the same commands run locally in PHP 8.2 and 8.3 containers. The report says
  "written, not run on a CI server".
- [The Docker machine has 4 GB] → one ILIAS stack at a time. ILIAS 10.13 is the last step.

## Migration Plan

Local development system only: dump the database, uninstall the spike (this is also the first uninstall test), install the
new version. Way back: load the dump and install the spike again. No server installation is part of this change.
