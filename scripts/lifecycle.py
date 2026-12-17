"""Checks of the scenarios of openspec/specs/plugin-lifecycle against the local development ILIAS only.

  uv run --with zeep python scripts/lifecycle.py <path to composer.phar>

Settings: the environment variables of scripts/soap.py (the host must be localhost or 127.0.0.1, and the docker CLI
must talk to a local socket). It needs `docker exec` access to the ILIAS and database containers of the stack under
test: `ilias-dev-ilias-1` and `ilias-dev-db-1`, or those named by ENR_ILIAS_CONTAINER and ENR_DB_CONTAINER.

The development stack also has the active SoapHook plugin CourseUserFields (plugin id `cufsoap`). The checks that the
uninstall leaves it alone run only when it is registered and active at the start; otherwise the script says so and
skips them (the ILIAS 10.13 test stack does not have it).

Steps: install, install again with rows, uninstall, install again, install with a left-over table (must fail),
cleanup as in the README, install. It ends with the plugin installed, active and without rows. Exit code 0 only when
every check passed. The rows it writes have the course id 999999 and the source `lifecycle`.
"""
import re
import subprocess
import sys
import time
from urllib.parse import urlsplit

import soap

ILIAS = soap.ILIAS_CONTAINER
DB = soap.DB_CONTAINER
METHODS = ("setEnrolmentState", "getEnrolmentStates", "getEnrolmentStateHistory", "deleteEnrolmentStates")
FOREIGN_METHODS = ("getCourseUserFields", "getCourseUserFieldValues", "setCourseUserFieldValues")
# the plugin's own tables and registration; the other three change because the uninstall script signs in as an
# ILIAS user (session, last login, online time)
OWN_OR_BUSY = {"enrsoap_log", "enrsoap_log_seq", "il_plugin", "usr_session", "usr_data", "ut_online"}
HERE = __file__.rsplit("/", 1)[0]
results: list[bool] = []
http = soap.http_session()
sibling = False  # the other SoapHook plugin is registered and active; set at the start of main()


def check(ok: bool, text: str, detail: str = "") -> bool:
    results.append(bool(ok))
    print(("ok   " if ok else "FAIL ") + text + ("" if ok or not detail else f"   [{detail[:300]}]"))
    return bool(ok)


def db(sql: str) -> str:
    """Runs SQL as the database root user; the password comes from the container's own environment."""
    cmd = ["docker", "exec", DB, "sh", "-c", 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" ilias -N -B -e "$0"', sql]
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()


def run(*cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, cwd=HERE + "/..")


def checksums() -> dict[str, str]:
    tables = db("SELECT GROUP_CONCAT(CONCAT('ilias.`', table_name, '`') SEPARATOR ',') FROM information_schema.tables "
                "WHERE table_schema='ilias' AND table_type='BASE TABLE'")
    rows = db(f"CHECKSUM TABLE {tables}").splitlines()
    return {r.split("\t")[0].removeprefix("ilias."): r.split("\t")[1] for r in rows}


def changed(before: dict[str, str], after: dict[str, str]) -> set[str]:
    return {t for t in before.keys() | after.keys() if before.get(t) != after.get(t)}


def base() -> str:
    u = urlsplit(soap.URL)
    return f"{u.scheme}://{u.netloc}"


def wsdl() -> str:
    # PHP caches the WSDL for 24 hours. The install and uninstall scripts delete the cached file, so this request
    # shows what they left. The session applies ILIAS_CONNECT_PORT, as the end-to-end script does.
    return http.get(f"{soap.URL}?client_id={soap.CLIENT_ID}&wsdl", timeout=120).text


def login_page_ok() -> bool:
    r = http.get(f"{base()}/login.php?cmd=force_login", timeout=120)
    return r.status_code == 200 and 'name="login_form' in r.text and "error.php" not in r.url


def plugin_row() -> str:
    return db("SELECT CONCAT(last_update_version, ' active=', active, ' db=', db_version) FROM il_plugin WHERE plugin_id='enrsoap'")


def table_state(label: str, present: bool) -> None:
    t = db("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='ilias' AND table_name='enrsoap_log'")
    s = db("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='ilias' AND table_name='enrsoap_log_seq'")
    check((t, s) == (("1", "1") if present else ("0", "0")),
          f"{label}: table enrsoap_log and sequence enrsoap_log_seq are {'there' if present else 'gone'}", f"table={t} sequence={s}")


def installed(label: str, rows: int | None = None) -> None:
    check(plugin_row().endswith("active=1 db=1"), f"{label}: the plugin is registered and active", plugin_row())
    table_state(label, True)
    keys = db("SELECT GROUP_CONCAT(CONCAT(index_name, ':', non_unique, ':', cols) ORDER BY index_name SEPARATOR ' ') FROM "
              "(SELECT index_name, non_unique, GROUP_CONCAT(column_name ORDER BY seq_in_index) cols FROM information_schema.statistics "
              "WHERE table_schema='ilias' AND table_name='enrsoap_log' GROUP BY index_name, non_unique) x")
    check(keys == "i1_idx:1:obj_id,source,usr_id,changed_at,id PRIMARY:0:id u1_idx:0:obj_id,usr_id,source,changed_at,state",
          f"{label}: primary key, unique key u1_idx and index i1_idx are as designed", keys)
    w = wsdl()
    check(all(f'name="{m}"' in w for m in METHODS), f"{label}: the WSDL lists the four methods")
    if sibling:
        check(all(f'name="{m}"' in w for m in FOREIGN_METHODS), f"{label}: the WSDL still lists the methods of the other plugin")
    check(login_page_ok(), f"{label}: the login page works")
    if rows is not None:
        n = db("SELECT COUNT(*) FROM enrsoap_log")
        check(n == str(rows), f"{label}: the table has {rows} row(s)", n)


def main(composer: str) -> None:
    global sibling
    user, client = soap.setting("ILIAS_USERNAME"), soap.CLIENT_ID
    sibling = db("SELECT COUNT(*) FROM il_plugin WHERE plugin_id='cufsoap' AND active=1") == "1"
    if not sibling:
        print("skipped from here on: the checks of the other SoapHook plugin (cufsoap is not registered and active)")
    install = ["scripts/install.sh", ILIAS, composer]
    uninstall = ["scripts/uninstall.sh", ILIAS, client, user]

    print("first installation (the plugin may be installed already: it is uninstalled first)")
    if plugin_row():
        r = run(*uninstall)
        check(r.returncode == 0, "setup: an installed plugin is uninstalled first", r.stderr[-300:])
    if not check(db("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='ilias' AND table_name LIKE 'enrsoap%'") == "0",
                 "setup: no table of the plugin is left"):
        raise RuntimeError("a table of the plugin is left at the start; look at its rows, drop it by hand, then run again")
    r = run(*install)
    check(r.returncode == 0, "install: the install script exits with 0", (r.stdout + r.stderr)[-300:])
    installed("install", rows=0)

    print("\ninstall again with rows")
    db("INSERT INTO enrsoap_log (id, obj_id, usr_id, source, state, changed_at, recorded_at, recorded_by, remark) VALUES "
       "(1, 999999, 1, 'lifecycle', 'HR.PENDING', 1000, 1000, 6, NULL), (2, 999999, 1, 'lifecycle', 'HR.CANCELLED', 2000, 2000, 6, 'x'), "
       "(3, 999999, 2, 'lifecycle', 'HR.CANCELLED', 2000, 2000, 6, NULL)")
    before_rows = db("SELECT * FROM enrsoap_log ORDER BY id")
    r = run(*install)
    check(r.returncode == 0, "install again: the install script exits with 0", (r.stdout + r.stderr)[-300:])
    installed("install again", rows=3)
    check(db("SELECT * FROM enrsoap_log ORDER BY id") == before_rows, "install again: no row changed")

    print("\nuninstall")
    before = checksums()
    r = run(*uninstall)
    check(r.returncode == 0 and "uninstalled" in r.stdout, "uninstall: the uninstall script exits with 0", (r.stdout + r.stderr)[-300:])
    check(plugin_row() == "", "uninstall: the registration is gone", plugin_row())
    table_state("uninstall", False)
    w = wsdl()
    check(not any(f'name="{m}"' in w for m in METHODS), "uninstall: the WSDL no longer lists the four methods")
    if sibling:
        check(all(f'name="{m}"' in w for m in FOREIGN_METHODS), "uninstall: the WSDL still lists the methods of the other plugin")
    check(login_page_ok(), "uninstall: the login page works")
    after = checksums()
    other = changed(before, after) - OWN_OR_BUSY
    check(not other, "uninstall: no table changed apart from the plugin's own, il_plugin and the sign-in of the script", ", ".join(sorted(other)))
    check(len(after) == len(before) - 2, "uninstall: exactly two tables are gone", f"{len(before)} -> {len(after)}")
    if sibling:
        check("cufsoap" in db("SELECT plugin_id FROM il_plugin WHERE active=1 AND plugin_id='cufsoap'"),
              "uninstall: the other SoapHook plugin is still registered and active")

    print("\ninstall again after the uninstall")
    r = run(*install)
    check(r.returncode == 0, "install after uninstall: the install script exits with 0", (r.stdout + r.stderr)[-300:])
    installed("install after uninstall", rows=0)

    print("\nleft-over table")
    r = run(*uninstall)
    check(r.returncode == 0, "left-over: the plugin is uninstalled", r.stderr[-300:])
    db("CREATE TABLE enrsoap_log (id INT NOT NULL)")  # an old table without the unique key
    try:
        db("INSERT INTO enrsoap_log VALUES (1)")
        r = run(*install)
        check(r.returncode != 0, "left-over: the install fails", f"exit {r.returncode}")
        err = re.findall(r"(?i)[^\n]*(?:already exists|ilDB Error|createTable)[^\n]*", r.stdout + r.stderr)
        check(bool(err), "left-over: the output says why", (r.stdout + r.stderr)[-300:])
        print(f"     error lines: {[e.strip()[:160] for e in err[:3]]}")
        check(plugin_row() == "", "left-over: the failed install left no registration", plugin_row())
        check(db("SELECT COUNT(*) FROM enrsoap_log") == "1", "left-over: the left-over row is untouched")
    finally:
        # the cleanup of the README: drop the table and the sequence if there is one, also after a failed check
        db("DROP TABLE IF EXISTS enrsoap_log")
        db("DROP TABLE IF EXISTS enrsoap_log_seq")
    r = run(*install)
    check(r.returncode == 0, "left-over: after the cleanup of the README the install works", (r.stdout + r.stderr)[-300:])
    installed("left-over cleanup", rows=0)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    started = time.time()
    try:
        main(sys.argv[1])
    except BaseException as e:  # report, then count as failed
        results.append(False)
        print(f"ABORT {type(e).__name__}: {e}")
    print(f"\n{sum(results)}/{len(results)} checks passed in {time.time() - started:.0f} s")
    sys.exit(0 if results and all(results) else 1)
