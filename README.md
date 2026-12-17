# EnrolmentStates

An ILIAS 10 `SoapHook` plugin that mirrors enrolment states of a course, with their history.

Checked on ILIAS 10.11 and ILIAS 10.13: all end-to-end and lifecycle checks pass on both (see Development).

ILIAS knows three enrolment states: member, join request and waiting list. It keeps no trace of a cancelled
enrolment and no history. This plugin keeps one row per state change in its own table `enrsoap_log`. A state
belongs to a course, a user and a source (the system that writes it, for example `hr`). The user does not
need to be a course member.

The plugin only mirrors. It changes no membership, join request or waiting list, and it sends no mail.

## Methods (namespace `urn:EnrolmentStates`)

| Method | Returns |
|---|---|
| `setEnrolmentState(sid, ref_id, user_id, source, state, changed_at, remark)` | `1` written, `0` the same change was already stored |
| `getEnrolmentStates(sid, ref_id, source, after_user_id, limit)` | XML: the current state per user of one source, ordered by user id |
| `getEnrolmentStateHistory(sid, ref_id, user_id)` | XML: all changes of one user from all sources, oldest first |
| `deleteEnrolmentStates(sid, ref_id, user_id)` | number of deleted rows (all sources); final |

All methods need a valid session and the permission `manage_members` on the course, checked for the user of the
SOAP session. `ref_id` must name a course. The user of `getEnrolmentStateHistory` and `deleteEnrolmentStates`
does not need to exist any more.

### Input rules

| Parameter | Rule |
|---|---|
| `source` | 1 to 32 characters of `a-z`, `0-9`, `_`, `-` |
| `state` | 1 to 32 characters of `A-Z`, `0-9`, `_`, `.`, `-`, for example `HR.CANCELLED`. The plugin does not know the codes and does not enforce an order. |
| `changed_at` | when the state changed in the source system: `YYYY-MM-DDThh:mm:ss` plus `Z` or `+hh:mm` (`-hh:mm` also works); no fractions; at most 300 seconds in the future |
| `remark` | at most 512 characters up to U+FFFF; may be empty. Characters above U+FFFF (emojis) are refused, because ILIAS would replace them without a message. |
| `limit` | 1 to 1000 |
| `after_user_id` | 0 or more. `0` starts the first page. |
| `user_id` | `setEnrolmentState`: an existing ILIAS user. The other methods: 1 or more. |

`ref_id`, `user_id`, `after_user_id` and `limit` must be whole numbers. A value such as `334.9` or `1e3` is refused
with a fault that names the parameter (`Invalid user_id: must be a whole number`), and nothing is cut to an integer.

A wrong value returns a fault that names the parameter. All faults of the plugin have the fault code `SOAP-ENV:Server`.

### Rules

- The same course, user, source, state and `changed_at` are stored once. A repeated call returns `0`, also when
  two equal calls arrive at the same time.
- The current state of a user is the change with the latest `changed_at`, not the one written last. For equal
  times the change written later wins.
- Sources do not hide each other: each source has its own current state.
- Paging: pass `0`, then the last `usr_id` of the page before. A page with fewer rows than `limit` is the last
  one. A user who gets a first state behind the cursor shows up in the next run from `0`.
- Each row also stores when it was written (`recorded_at`) and by which SOAP user (`recorded_by`).
- Times in the XML are UTC. The remark is the text of the `State` element.
- `deleteEnrolmentStates` writes one line to the ILIAS log (level warning) with the course, the user id, the
  number of rows and the caller. The line has no states and no remarks.
- An unexpected error returns `Internal error. See the ILIAS log for details.` The ILIAS log has the exception
  class, the codes and the place, but no SQL text and no remark.
- No method loads the member list of the course.

```xml
<EnrolmentStates ref_id="171" obj_id="512">
  <State usr_id="334" source="hr" state="HR.CANCELLED" changed_at="2026-12-10T15:45:00Z"
         recorded_at="2026-12-14T19:10:02Z" recorded_by="6">remark text</State>
</EnrolmentStates>
```

`getEnrolmentStateHistory` returns the root `EnrolmentStateHistory`.

### Limits

- The rows are personal data. Nothing deletes them when ILIAS deletes a user or a course. The caller deletes
  them with `deleteEnrolmentStates`.
- Delete the rows before the course. `deleteEnrolmentStates` needs the course: once the course is gone, the call
  fails with "not a course", and the rows stay with no method to remove them. Then only SQL on the table helps
  (`DELETE FROM enrsoap_log WHERE obj_id = <obj_id of the old course>`), and the administrator must do it.
- Stop the source before a delete. The delete removes the rows of one user in one course, whatever the source.
  A source that writes the same user again after the delete creates the rows again. Stop the writing source,
  delete, then check with `getEnrolmentStateHistory` that nothing comes back.
- A call with an unknown, expired or logged-out session id never gets through. What the caller sees depends on the
  ILIAS version. ILIAS 10.11 treats the id as the anonymous user, so the caller gets the permission fault
  (`Permission denied: manage_members is required on the course`). ILIAS 10.13 refuses the session itself
  (`Session invalid`). On 10.11 the role "Anonymous" must never have the permission `manage_members` on a course,
  or every caller without a session could use the four methods.
- Nothing shows the states inside ILIAS.
- No correction of a wrong row, and no list of allowed codes.
- A control character in a remark (U+0000 to U+001F except tab, line feed and carriage return, also U+FFFE and
  U+FFFF) cannot be written in XML 1.0. The SOAP layer of ILIAS refuses it before the plugin runs, raw or as a
  character reference: HTTP 500, `SOAP-ENV:Client`, "Bad Request". Nothing is stored. Tab, line feed and carriage
  return are accepted. A raw carriage return in the XML text, or a carriage return and line feed pair, becomes a
  line feed (the XML line-end rule). Sent as `&#13;` it is stored as it is.

### Log

The plugin writes to the ILIAS log, and it never writes a state, a remark or the text of a database message.

- Delete: two lines of level `WARNING`. The first is written before the delete
  (`deleteEnrolmentStates deletes the rows of user U in course ref_id R (obj_id O), called by user A`). The second
  follows after it and adds the number (`... removed N row(s) of user U ...`). If the first line cannot be written,
  nothing is deleted and the caller gets the generic fault. If the second cannot be written, the rows are gone, the
  first line is the proof, the caller still gets the number, and the second line goes to the PHP `error_log`
  (the web server error log) instead. There is no transaction, because the database layer of ILIAS has none on
  MySQL and MariaDB.
- Unexpected error: one line of level `ERROR` with the method class, the exception class, the code, and for a
  database error the SQLSTATE and the driver code (`SQLSTATE 42S02, driver code 1146`), and the place in the code.
  The message of the exception is not logged, because a constraint message can hold a column value. If the logger
  fails, the same line goes to `error_log` and the caller still gets "Internal error. See the ILIAS log for details.".

The settings of ILIAS decide whether a line arrives (read from the ILIAS code, `ilLoggerFactory`):

- `ilias.ini.php`: section `[log]`, `enabled = "1"`. With `0` ILIAS writes nothing, not even an error.
  `path` and `file` in the same section give the log file (`/var/www/html/logs/ilias.log` in the development stack).
- Administration, Logging: the level of the root logger (component `log_root`) must be `WARNING` or lower
  (`NOTICE`, `INFO`, `DEBUG`). If `log_root` has no level of its own, the global level of the same page counts
  (`ilLoggingDBSettings::getLevelByComponent`). With `ERROR` or higher the two delete lines are lost. The default is `INFO`.
- The log cache (`logging.cache`) holds entries until one of the cache level arrives (default `DEBUG`). With the
  cache on and its level above `WARNING`, the delete lines are dropped unless a higher entry follows. Turn the cache
  off, or set its level to `WARNING` or lower.

## Calling the methods

SOAP must be enabled for the ILIAS client. Log in first to get the session id `sid`:

```python
from zeep import Client

c = Client("https://ilias.example.org/soap/server.php?client_id=CLIENT&wsdl")
sid = c.service.login(client="CLIENT", username="user", password="secret")

c.service.setEnrolmentState(sid=sid, ref_id=171, user_id=334, source="hr", state="HR.CANCELLED",
                            changed_at="2026-12-10T16:45:00+01:00", remark="")
print(c.service.getEnrolmentStates(sid=sid, ref_id=171, source="hr", after_user_id=0, limit=100))
print(c.service.getEnrolmentStateHistory(sid=sid, ref_id=171, user_id=334))
print(c.service.deleteEnrolmentStates(sid=sid, ref_id=171, user_id=334))
```

Scripts such as `scripts/e2e.py` read the settings only from environment variables: `ILIAS_SOAP_URL`
(`http://localhost:8080/soap/server.php`), `ILIAS_CLIENT`, `ILIAS_USERNAME` and `ILIAS_PASSWORD`, and optionally
`ILIAS_CONNECT_PORT`. A missing variable stops the script with its name. Never put the values in a file of the repository.

## Install, update and uninstall

Run the commands in the ILIAS installation root, as the web server user. Run the classmap and build steps
before you install the plugin: an active plugin whose class is not in the classmap breaks every ILIAS page.

1. Copy `plugin/` to `public/Customizing/global/plugins/Services/WebServices/SoapHook/EnrolmentStates/`.
   The web server user must own the files.
2. `composer dump-autoload --no-dev`, then `php cli/setup.php build --yes --no-interaction`.
3. `php cli/setup.php install --legacy-plugin=EnrolmentStates --yes --no-interaction` installs the plugin,
   creates the table `enrsoap_log` and the sequence `enrsoap_log_seq` from `sql/dbupdate.php`, and activates it.
4. PHP caches the WSDL for 24 hours. Delete the cached file (`/tmp/wsdl-*` in the ILIAS container) or the four
   methods fail with "Procedure not present" until the cache expires.

`scripts/install.sh <ilias container> <path to composer.phar>` does these steps for a local container. Observed
on ILIAS 10.11 (container with PHP 8.3, MariaDB 11): about 12 seconds, exit code 0. Afterwards the plugin is
active in `il_plugin`, the WSDL lists the four methods and the login page works.

- The table has `id` (bigint, primary key), a unique key `u1_idx` (`obj_id`, `usr_id`, `source`, `changed_at`,
  `state`) and a read index `i1_idx` (`obj_id`, `source`, `usr_id`, `changed_at`, `id`).
- A plugin that is active but missing from the classmap breaks every page: ILIAS redirects to `error.php` with
  `Class "ilEnrolmentStatesPlugin" not found`, and every SOAP call returns the same fault. It happens when the
  classmap was built while the plugin directory was absent, and the database still says active. Tried in the
  development stack (ILIAS 10.11, after a database dump): the classmap was rebuilt without the plugin directory, the
  directory was put back, and all pages redirected to `error.php`. This recovered it, run as the web server user in
  the ILIAS root: `composer dump-autoload --no-dev`, then `php cli/setup.php build --yes --no-interaction`, then
  delete `/tmp/wsdl-*`. The login page answered 200 again and the WSDL listed the four methods. Take a database dump
  before you try it on another system.
- A left-over table makes the installation fail on purpose. Step 1 of `sql/dbupdate.php` has no `tableExists`
  guard, because an old table can lack the unique key or hold personal data. On ILIAS 10.11 the install exits with a non-zero code
  and `SQLSTATE[42S01]: Base table or view already exists: 1050 Table 'enrsoap_log' already exists`; the plugin is
  not registered and the old rows stay. Look at the rows first. If they are not needed, remove the leftovers in the
  database and install again: `DROP TABLE IF EXISTS enrsoap_log;` and `DROP TABLE IF EXISTS enrsoap_log_seq;`. The
  steps above then succeed with an empty table (`scripts/lifecycle.py` runs this case).
- Running the install command again on a system where the plugin is installed succeeds and keeps every row
  (3 rows before and after).
- Update to a newer plugin version: only the same version number was tried. `scripts/install.sh` copies the files
  again and runs the same install command; the table and its rows stay. The ILIAS update runs `dbupdate.php`
  only when the version in `plugin.php` is higher than the stored one. A real upgrade has not been tried.
- Uninstall: ILIAS 10 has no setup command for it. The Administration page calls `ilPlugin::uninstall()`, and so
  does `scripts/uninstall.sh <ilias container> <client id> <ILIAS user>` (a local container). It drops `enrsoap_log` and `enrsoap_log_seq` and removes the registration in
  `il_plugin`. It changes no other table; the sessions table changes by itself because the script signs in. The
  plugin files stay on disk, so remove the directory by hand if you want it gone. Delete the cached WSDL
  (`/tmp/wsdl-*` in the ILIAS container) after an uninstall by hand; `scripts/uninstall.sh` does it. After the
  uninstall the WSDL no longer lists the methods, and the login page and other SoapHook plugins keep working. Install again with the
  steps above: the table is empty again.
- Uninstall on the Administration page: the Plugins page (Extending ILIAS) has the action "Uninstall" for the
  plugin, and it asks to confirm. It calls the same `ilPlugin::uninstall()`, so the table is dropped with all its
  rows. This was read in the ILIAS code (`ilObjComponentSettingsGUI::uninstallPlugin`); the page was not clicked.
  When ILIAS cannot activate the plugin, only the question text changes (it names the reason). The same
  `ilPlugin::uninstall()` runs and drops both tables with all rows. Take a database dump first.

### Size

Measured on a local development stack (ILIAS 10.11, MariaDB 11.8, Docker on a laptop) with 20,000 users, two
sources and three changes per user and source: 120,000 rows in one course. The times are the median of seven calls
of `getEnrolmentStates` over SOAP with `limit` 1000, including the permission check and 139 KB of XML. The session id is reused.

| Page | `after_user_id` | Rows | Time |
|---|---|---|---|
| first (source `hr`) | 0 | 1000 | 30 ms |
| middle | 109999 | 1000 | 30 ms |
| last full page | 118999 | 1000 | 30 ms |
| last page, one row | 119999 | 1 | 20 ms |
| first (source `ilias`) | 0 | 1000 | 28 ms |
| last full page (source `ilias`) | 118999 | 1000 | 30 ms |

Reading all 20,000 users of one source took 21 calls and 0.63 seconds. The time does not grow with the cursor.
`EXPLAIN` of the paged read (the SQL of `currentStates`, with `LIMIT 1000`):

```
id  select_type          table  type   key     key_len  rows    Extra
1   PRIMARY              l      range  i1_idx  106      119836  Using index condition; Using where
2   DEPENDENT SUBQUERY   l2     ref    i1_idx  106      2       Using where; Using index
```

Both parts use `i1_idx`. The outer read follows the index in `usr_id` order, so there is no filesort and the
`LIMIT` stops it early. The estimate of 119,836 rows for the outer read is the range before the `LIMIT`; with
`after_user_id` 119999 it is 3 rows. The subquery finds the latest change of a user in the index alone.

## Development

```
composer install
find plugin tests scripts -name '*.php' -print0 | xargs -0 -n1 php -l   # syntax, scripts included
vendor/bin/php-cs-fixer fix --dry-run --diff     # code style (PSR-12, also scripts/*.php)
vendor/bin/phpunit                               # unit tests, no ILIAS needed
uv run --with zeep python scripts/e2e.py         # end-to-end checks, local development ILIAS only
uv run --with zeep python scripts/lifecycle.py /path/to/composer.phar   # install, uninstall, left-over table
```

`scripts/e2e.py` and `scripts/lifecycle.py` refuse every host except `localhost` and `127.0.0.1`. The end-to-end
script makes its own users, courses and category and removes them at the end. The lifecycle script uninstalls and
installs the plugin in the local container and ends with the plugin installed and no rows. Both read the SOAP
settings from the environment variables above. Both refuse a docker CLI that does not talk to a local socket
(`scripts/require_local_docker.sh`, also used by `scripts/install.sh` and `scripts/uninstall.sh`). They work on the
containers `ilias-dev-ilias-1` and `ilias-dev-db-1`; set `ENR_ILIAS_CONTAINER` and `ENR_DB_CONTAINER` for another local
stack, and `ILIAS_CONNECT_PORT` when the published port is not the port of the base URL. The CI workflow runs the first four commands on PHP 8.2 and 8.3.

## License

GPL-3.0-only. See `LICENSE`.
