# Proposal

## Why

ILIAS 10 knows three enrolment states: member, join request and waiting list. It keeps no trace of a cancelled
enrolment and no history, so a system that reads ILIAS cannot see what an HR system decided. A local
spike (commit 302170e) showed that a SOAP plugin with its own table can keep these states. The spike has no tests,
licence, changelog or tested uninstall, and it mixes the states of different source systems.

Jan decided on 2026-12-16: make the minimal version ready for production, add a delete method, keep the current state
per source, and only mirror states.

## What Changes

The plugin `EnrolmentStates` offers four SOAP methods (namespace `urn:EnrolmentStates`):

- `setEnrolmentState` records one state change of a user in a course for one source. `source` and `changed_at`
  become required. Both were optional in the spike. The order of the parameters changes.
- `getEnrolmentStates` lists the current state per user **of one source**. Pages continue after a user id instead of
  an offset. The filter for one user is removed, because the history answers that question.
- `getEnrolmentStateHistory` lists all changes of one user from all sources.
- `deleteEnrolmentStates` (new) deletes all rows of one user in one course, also when the user account is gone.

Around the methods:

- Unit tests, end-to-end checks, code style, and a CI workflow for PHP 8.2 and 8.3.
- GPL-3.0-only licence, README with install, update and uninstall text, CHANGELOG, SECURITY.
- Uninstall removes the table and is tested.
- A check on ILIAS 10.13, the version that the production system runs, next to 10.11.

## Capabilities

### New Capabilities
- `enrolment-states`: record, read and delete mirrored enrolment states per course, user and source over SOAP.
- `plugin-lifecycle`: install, update and uninstall the plugin on ILIAS 10.

### Modified Capabilities

None.

## Out of scope

- **A listener for changes made in ILIAS itself.** A membership changed in the ILIAS interface does not appear in the
  log unless a caller writes it.
- **Automatic deletion** when ILIAS deletes a user or a course. This needs a plugin in another slot (`EventHook`). The
  caller deletes the rows of a deleted user with `deleteEnrolmentStates`. Rows of a **deleted course** can no longer be
  reached over SOAP, so the caller deletes them before the course is deleted.
- **Retention periods.** Rows stay until they are deleted.
- **Correction of one wrong row.** The caller writes a newer state, or deletes the user's rows in the course and writes
  them again.
- **A list of allowed codes or an order of states.** The plugin checks the format only.
- **A change feed.** A caller that needs changes reads the current states again.
- **A view in the ILIAS interface.** This needs a `UserInterfaceHook` plugin.
- **States of groups.** Courses only.
- **The caller side** (the systems that call the plugin). It is a change in those systems.
- **Any installation on a server, a public repository, and a release.** Each needs its own decision.

## Impact

- Code: `plugin/`, `scripts/`, new `tests/`, `docker/`, `.github/workflows/`.
- Data: table `enrsoap_log` gets a new shape. Only local development systems hold the spike's table. They uninstall
  the spike first.
- ILIAS core: no change. No ILIAS table is written.
