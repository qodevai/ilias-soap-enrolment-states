# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.1.0] - 2026-12-17

First release. EnrolmentStates (plugin id `enrsoap`) is a SoapHook plugin for ILIAS 10. It mirrors enrolment states from another system, with their history, in its own table `enrsoap_log`. It changes no membership in ILIAS and sends no mail.

### SOAP methods
- `setEnrolmentState(sid, ref_id, user_id, source, state, changed_at, remark)` records one state change. `source` and `changed_at` are required. A repeated call returns `0`, also when two equal calls arrive at the same time (unique key).
- `getEnrolmentStates(sid, ref_id, source, after_user_id, limit)` lists the current state per user of one source. Pages continue after a user id.
- `getEnrolmentStateHistory` returns every change of one user, each with its `source`.
- `deleteEnrolmentStates` deletes all rows of one user in one course, also when the ILIAS account is gone. It writes a line to the ILIAS log before the delete and one after it with the number of rows. Nothing is deleted when the first line cannot be written.

### Input rules
- States are upper case, sources lower case. Texts with characters above U+FFFF are refused.
- A number parameter (`ref_id`, `user_id`, `after_user_id`, `limit`) that is not a whole number, such as `334.9` or `1e3`, is refused with a fault that names it.

### Errors
- An unexpected error reaches the caller as "Internal error", without SQL text. The log has the class, code, place, SQLSTATE and driver code, never the message of the exception. A failing logger falls back to the PHP error log.

### Install and uninstall
- Install with the ILIAS setup command line. A left-over `enrsoap_log` table stops the installation.
- Uninstall always drops the whole state history.
- `scripts/uninstall.sh` uninstalls the plugin from a local ILIAS and deletes the cached WSDL.
- The README covers the operating rules: delete a user's rows before the course is deleted, stop the source before a delete, log settings, recovery when an active plugin is missing from the classmap, and uninstall on the Administration page.

### Development
- Unit tests, a code style check (PSR-12) and CI for PHP 8.2 and 8.3.
- `scripts/e2e.py` and `scripts/lifecycle.py` check the plugin on a local ILIAS. Both pass on ILIAS 10.11 and 10.13.
- `scripts/soap.py` reads its settings from environment variables. The scripts refuse a docker CLI that does not talk to a local socket; `ENR_ILIAS_CONTAINER` and `ENR_DB_CONTAINER` name the containers of another local stack.
- GPL-3.0-only licence and SECURITY.md.
