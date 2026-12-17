# enrolment-states Specification

## Purpose
The SOAP methods of the EnrolmentStates plugin: they write, read, page and delete enrolment states with their history in the plugin's own table. The table mirrors a source system; the plugin changes no membership in ILIAS and sends no mail.

## Requirements

### Requirement: Access is checked for the SOAP user
Every method SHALL require a valid ILIAS session and the permission `manage_members` on the course for the user of that
session. `ref_id` MUST name a course. A refused call SHALL return a fault and change nothing.
An unknown or expired session id SHALL end in a fault: ILIAS 10.11 treats it as the anonymous user, so the caller gets the
permission fault; ILIAS 10.13 refuses it with `Session invalid`.

#### Scenario: Caller without permission
- **WHEN** a user without `manage_members` on the course calls any of the four methods
- **THEN** the call returns a fault that names `manage_members`
- **AND** no row is written or deleted

#### Scenario: Invalid session
- **WHEN** a caller uses an unknown or expired session id
- **THEN** the call returns a fault

#### Scenario: Not a course
- **WHEN** `ref_id` names a category, a group or nothing
- **THEN** the call returns a fault that says it is not a course

### Requirement: Record a state change
`setEnrolmentState(sid, ref_id, user_id, source, state, changed_at, remark)` SHALL store one change with the time of
writing and the SOAP user who wrote it, and return `1`. The user MUST exist in ILIAS and does not need to be a course
member.

#### Scenario: User who is not a course member
- **WHEN** a caller records state `HR.CANCELLED` for an existing user who is not a member of the course
- **THEN** the call returns `1`
- **AND** the history of the user contains the change with `recorded_at` and `recorded_by`

#### Scenario: Unknown user
- **WHEN** `user_id` names no ILIAS user
- **THEN** the call returns a fault and stores nothing

### Requirement: Input format
The plugin SHALL accept `state` as 1 to 32 characters of `A-Z`, `0-9`, `_`, `.`, `-`; `source` as 1 to 32 characters of
`a-z`, `0-9`, `_`, `-`; `changed_at` as `YYYY-MM-DDThh:mm:ss` with an offset (`Z`, `+hh:mm` or `-hh:mm`), at most 300 seconds in the
future; and `remark` as at most 512 characters up to U+FFFF, which may be empty. Number parameters SHALL be whole numbers.
Any other value SHALL return a fault that names the parameter.

#### Scenario: Number with a fraction
- **WHEN** `user_id` is sent as `334.9`
- **THEN** the call returns a fault that names `user_id`, and the rows of user 334 are unchanged

#### Scenario: Missing source or time
- **WHEN** `source` or `changed_at` is empty
- **THEN** the call returns a fault that names the parameter and stores nothing

#### Scenario: Lower-case state code
- **WHEN** `state` is `hr.cancelled`
- **THEN** the call returns a fault that names `state`

#### Scenario: Time without offset
- **WHEN** `changed_at` is `2026-12-10T16:45:00`
- **THEN** the call returns a fault that shows the expected format

#### Scenario: Fractions of a second
- **WHEN** `changed_at` is `2026-12-10T16:45:00.500+01:00`
- **THEN** the call returns a fault and stores nothing

#### Scenario: Impossible date
- **WHEN** `changed_at` is `2026-02-30T10:00:00+01:00`
- **THEN** the call returns a fault

#### Scenario: Remark with special characters
- **WHEN** the remark contains `<`, `&`, quotes and umlauts
- **THEN** every read method returns exactly the same text

#### Scenario: Remark with an emoji
- **WHEN** the remark contains a character above U+FFFF, which ILIAS would replace without a message
- **THEN** the call returns a fault that names `remark` and stores nothing

### Requirement: Repeated writes are safe
The same course, user, source, state and `changed_at` SHALL be stored once. A repeated call SHALL return `0` and change
nothing, also when two such calls arrive at the same time.

#### Scenario: Retry after a timeout
- **WHEN** a caller sends the same change twice
- **THEN** the first call returns `1`, the second returns `0`, and the history contains one row

#### Scenario: Two equal calls at the same time
- **WHEN** two callers send the same change at the same moment
- **THEN** one call returns `1`, the other returns `0`, and the history contains one row

#### Scenario: Same state and time from another source
- **WHEN** `hr` and `ilias` both record the same state with the same `changed_at`
- **THEN** both calls return `1` and the history contains two rows

### Requirement: Current state per source
`getEnrolmentStates(sid, ref_id, source, after_user_id, limit)` SHALL return, for one source, the latest change of each
user by `changed_at`, not by the order of writing. For equal times the change with the higher record number wins. For
calls one after the other, this is the change that was written last.

#### Scenario: Sources do not hide each other
- **WHEN** `hr` recorded `HR.CANCELLED` on 10 December and `ilias` recorded `MEMBER` on 12 December for one user
- **THEN** the list for `hr` shows `HR.CANCELLED`
- **AND** the list for `ilias` shows `MEMBER`

#### Scenario: Older change written later
- **WHEN** a caller records a change of 3 December after a change of 10 December from the same source
- **THEN** the current state is still the change of 10 December

#### Scenario: Equal times
- **WHEN** a caller records `HR.REQUESTED` and then `HR.CANCELLED` with the same `changed_at` from the same source
- **THEN** the current state is `HR.CANCELLED` and the history shows `HR.REQUESTED` before `HR.CANCELLED`

#### Scenario: Source without rows
- **WHEN** no row of the source exists in the course
- **THEN** the list is empty and the call returns no fault

### Requirement: Paging by user id
`getEnrolmentStates` SHALL return one row per user, ordered by user id, starting after `after_user_id`, with at most
`limit` rows. `limit` MUST be 1 to 1000 and `after_user_id` MUST NOT be negative. A page with fewer rows than `limit` is
the last page.

#### Scenario: Read all pages
- **WHEN** nobody writes or deletes rows of the source, and a caller starts with `after_user_id` 0 and then always passes
  the last user id of the page before
- **THEN** the caller gets every user exactly once

#### Scenario: New user behind the cursor
- **WHEN** a first state is written for a user whose id is lower than the current `after_user_id`
- **THEN** the remaining pages do not show this user, and a new run from 0 does

#### Scenario: User deleted between two pages
- **WHEN** rows of a user from an earlier page are deleted before the next page is read
- **THEN** the next page still starts at the correct user and skips nobody

#### Scenario: Limit out of range
- **WHEN** `limit` is 0 or 1001
- **THEN** the call returns a fault that shows the allowed range

### Requirement: History of one user
`getEnrolmentStateHistory(sid, ref_id, user_id)` SHALL return all changes of the user in the course from all sources,
ordered by `changed_at` and then by record number, each with its source. It SHALL work for a user whose ILIAS account is deleted.

#### Scenario: Two sources
- **WHEN** two sources recorded changes for the user
- **THEN** the history contains all of them, oldest first, each with its `source`

#### Scenario: Deleted user
- **WHEN** the ILIAS account is deleted and rows still exist
- **THEN** the history returns these rows

### Requirement: Delete the rows of one user in one course
`deleteEnrolmentStates(sid, ref_id, user_id)` SHALL delete all rows of the user in the course from all sources and return
the number of deleted rows. It SHALL work for a user whose ILIAS account is deleted. The deletion is final. It SHALL
write an ILIAS log entry with the course, the user id and the caller before it deletes, and a second entry with the number
of rows after it. Both are without states and remarks. When writing the first entry fails, nothing SHALL be deleted. The README names the ILIAS log settings that the entry needs.

#### Scenario: Log entry fails
- **WHEN** ILIAS throws an error while the first entry is written
- **THEN** the call returns the internal error fault and all rows still exist

#### Scenario: Delete
- **WHEN** a user has 3 rows in the course and a caller deletes them
- **THEN** the call returns `3` and the history of the user is empty
- **AND** rows of other users and rows of the same user in other courses are unchanged

#### Scenario: Deleted ILIAS account
- **WHEN** the ILIAS account of the user is deleted and rows still exist
- **THEN** the call deletes the rows and returns their number

#### Scenario: Nothing to delete
- **WHEN** the user has no rows in the course
- **THEN** the call returns `0` and no fault

#### Scenario: Invalid user id
- **WHEN** `user_id` is 0 or negative
- **THEN** the call returns a fault and deletes nothing

### Requirement: XML output
Read methods SHALL return XML with the attributes `ref_id` and `obj_id` on the root, and per change a `State` element with
`usr_id`, `source`, `state`, `changed_at`, `recorded_at` and `recorded_by`. Times SHALL be in UTC. The remark SHALL be the
text of the element.

#### Scenario: Time with offset
- **WHEN** a change was recorded with `2026-12-10T16:45:00+01:00`
- **THEN** it is returned as `2026-12-10T15:45:00Z`

### Requirement: Mirror only
No method SHALL change a membership, join request or waiting list of ILIAS, or send a mail.

#### Scenario: Record a cancellation for a member
- **WHEN** a caller records `HR.CANCELLED` for a user who is a course member
- **THEN** the user is still a member and ILIAS sends no mail

### Requirement: Internal errors stay internal
An unexpected error SHALL return the fault text `Internal error. See the ILIAS log for details.` without SQL text, class
names or row content. The ILIAS log SHALL contain the details, and no remark. All faults of the plugin have the fault code
`SOAP-ENV:Server`.

#### Scenario: Database error
- **WHEN** the database refuses a write for a reason other than a repeated change
- **THEN** the caller gets a generic fault
- **AND** the ILIAS log contains the cause
