# Tasks

## 1. Repository basics

- [x] 1.1 Add LICENSE (GPL-3.0-only, also in `plugin/`), SECURITY.md, `.editorconfig`, PHP-CS-Fixer config, composer.json and phpunit.xml in the style of `CourseUserFields`, and SPDX headers in all PHP files. Verify: `composer install` and the code style check pass.
- [x] 1.2 Add `.github/workflows/ci.yml` for PHP 8.2 and 8.3. Verify: each of its commands passes locally in `php:8.2-cli` and `php:8.3-cli`.
- [x] 1.3 Add CHANGELOG.md with an "Unreleased" section and set the version in `plugin/plugin.php` to 0.1.0. Verify: both files read back.

## 2. Methods and table

- [x] 2.0 Convert `scripts/e2e.py` to named parameters and the new signatures, with its own course and users that it creates and removes. Verify: a second run passes without manual cleanup.
- [x] 2.1 Rewrite step 1 of `plugin/sql/dbupdate.php` with the table, unique key and index of design decision 7. Verify: the table definition in the development ILIAS after installation.
- [x] 2.2 Move the input checks into a class without ILIAS dependencies and cover every rule of the requirement "Input format" with unit tests. Verify: unit tests pass.
- [x] 2.3 Change `setEnrolmentState` to the new parameters and the safe repeated write. Verify: end-to-end checks for repeat, second source, equal times with different states, and 20 equal calls at the same time (one `1`, 19 times `0`, one row).
- [x] 2.4 Change `getEnrolmentStates` to one source and paging after a user id. Verify: end-to-end checks for the scenarios of both requirements.
- [x] 2.5 Add `deleteEnrolmentStates` with the log entry. Verify: end-to-end checks for all scenarios, also with a deleted ILIAS account.
- [x] 2.6 Catch unexpected errors in the base class. Verify: an end-to-end check with a forced database error shows no SQL text.
- [x] 2.7 Cover the XML writer with unit tests (attributes, UTC times, special characters). Verify: unit tests pass.
- [x] 2.8 Add end-to-end checks for access: a user without `manage_members` is refused by each of the four methods and nothing changes; invalid session; `ref_id` of a category. Verify: checks pass.
- [x] 2.9 Add an end-to-end check for "Mirror only": the rows of ILIAS' member, request, waiting-list and mail tables are equal before and after all four methods ran. Verify: check passes.
- [x] 2.10 Describe the four methods, the rules and the limits in README.md. Verify: each example call runs as written.

## 3. Lifecycle

- [x] 3.1 Dump the development database, uninstall the spike, and check table, sequence, WSDL and login page. Verify: the scenario "Uninstall".
- [x] 3.2 Install the new version with the README steps and run all end-to-end checks on ILIAS 10.11. Verify: all pass.
- [x] 3.3 Uninstall and install the new version again. Verify: the scenarios of `plugin-lifecycle`.
- [x] 3.4 Write the install, update and uninstall text of README.md from the observed behaviour. Verify: steps 3.2 and 3.3 followed the text.

## 3b. Findings of the code review

- [x] 3b.1 Log entry before and after the delete, whole numbers only, database error codes in the log, generic fault also when the logger fails, no `tableExists` guard. Verify: unit tests and end-to-end checks for each.
- [x] 3b.2 Make the checks able to fail: a course administrator who is not an ILIAS administrator succeeds with all four methods; the fault text of a wrong and of a logged-out session; the remark inside the forced database error; a join request and a waiting-list entry before the "Mirror only" comparison; unit tests of the repository for a duplicate key. Verify: each check fails when the code under test is broken on purpose.
- [x] 3b.3 Add a script for the checks of `plugin-lifecycle`. Verify: it passes on ILIAS 10.11.
- [x] 3b.4 README: delete the rows before the course, stop the source before a delete, log settings, recovery when an active plugin is not in the classmap, left-over table, uninstall on the Administration page. Verify: read against the code.

## 4. Scale and ILIAS 10.13

- [x] 4.1 Measure first and last page with 20,000 users and two sources. Verify: query plan uses the index, times in the README.
- [x] 4.2 Run all end-to-end checks and the lifecycle checks on a separate ILIAS 10.13 stack, with the development stack stopped. Verify: all pass.
