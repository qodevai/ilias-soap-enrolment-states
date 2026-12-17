"""End-to-end checks of the EnrolmentStates plugin over real SOAP, against the local development ILIAS only.

  uv run --with zeep python scripts/e2e.py

The script makes its own courses, category and users (random names, random passwords that are never printed),
runs all checks and removes everything it made, also after a failure. It needs:
  - the environment variables of scripts/soap.py (the host must be localhost or 127.0.0.1),
  - `docker exec` access to the containers of the development stack: the database `ilias-dev-db-1` (database
    user ilias/ilias; for the failure trigger the root user, password in E2E_DB_ROOT_PASSWORD, default "root"
    as in the local stack) and the ILIAS container for the ILIAS log (E2E_LOG_FILE overrides the log path).
    The containers are `ilias-dev-db-1` and `ilias-dev-ilias-1`; ENR_DB_CONTAINER and ENR_ILIAS_CONTAINER name
    those of another local stack, for example the ILIAS 10.13 test stack (see scripts/soap.py).
Exit code 0 only when every check passed and the cleanup left nothing behind.
"""
import os
import re
import secrets
import subprocess
import sys
import threading
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

import soap
from lxml import etree
from zeep.exceptions import Fault

soap.require_local(soap.URL)  # again, before anything is created

DB_CONTAINER = soap.DB_CONTAINER
ILIAS_CONTAINER = soap.ILIAS_CONTAINER
LOG_FILE = os.environ.get("E2E_LOG_FILE", "/var/www/html/logs/ilias.log")
RUN = secrets.token_hex(3)
GENERIC = "Internal error. See the ILIAS log for details."

results: list[tuple[bool, str]] = []


def check(ok: bool, text: str, detail: str = "") -> bool:
    results.append((bool(ok), text))
    print(("ok   " if ok else "FAIL ") + text + ("" if ok or not detail else f"   [{detail[:300]}]"))
    return bool(ok)


# -- database and log access ------------------------------------------------------------------------------

def db(sql: str, root: bool = False) -> str:
    env = dict(os.environ)
    cmd = ["docker", "exec"]
    if root:
        env["MYSQL_PWD"] = os.environ.get("E2E_DB_ROOT_PASSWORD", "root")
        cmd += ["-e", "MYSQL_PWD"]
        auth = ["-uroot"]
    else:
        auth = ["-uilias", "-pilias"]
    cmd += [DB_CONTAINER, "mariadb", *auth, "ilias", "-N", "-B", "-e", sql]
    return subprocess.run(cmd, capture_output=True, text=True, check=True, env=env).stdout.strip()


def grep_ok(out: subprocess.CompletedProcess) -> subprocess.CompletedProcess:
    """grep exits with 0 (found) or 1 (not found). Anything else, such as 2 for a missing file, is an error of the
    search and must not read as "not found"."""
    if out.returncode not in (0, 1):
        raise RuntimeError(f"log search failed with exit code {out.returncode}: {out.stderr.strip()[:200]}")
    return out


def log_lines(pattern: str, path: str = LOG_FILE) -> list[str]:
    out = grep_ok(subprocess.run(["docker", "exec", ILIAS_CONTAINER, "grep", "-a", "-E", pattern, path],
                                 capture_output=True, text=True))
    return out.stdout.splitlines()


def logs_containing(text: str) -> list[str]:
    """Every place where the ILIAS container writes: ilias.log, the per-error dump files next to it, and the
    output of the container itself (web server and PHP). The fixed-string search takes the text as it is."""
    found = grep_ok(subprocess.run(["docker", "exec", ILIAS_CONTAINER, "grep", "-r", "-a", "-l", "-F", text, os.path.dirname(LOG_FILE)],
                                   capture_output=True, text=True)).stdout.splitlines()
    out = subprocess.run(["docker", "logs", ILIAS_CONTAINER], capture_output=True, text=True)
    if text in out.stdout or text in out.stderr:
        found.append("docker logs")
    return found


def container_log_count(text: str) -> int:
    """How often the output of the ILIAS container (web server and PHP error log) contains the text."""
    out = subprocess.run(["docker", "logs", ILIAS_CONTAINER], capture_output=True, text=True)
    return (out.stdout + out.stderr).count(text)


def db_error(sql: str) -> str:
    """The error message of a statement that must fail: only the `ERROR ...` line of the client. The client also
    echoes the statement itself, and a marker inside the statement must not count as part of the message."""
    out = subprocess.run(["docker", "exec", DB_CONTAINER, "mariadb", "-uilias", "-pilias", "ilias", "-N", "-B", "-e", sql],
                         capture_output=True, text=True)
    return "\n".join(line for line in out.stderr.splitlines() if line.startswith("ERROR")) if out.returncode != 0 else ""


def trigger(name: str, event: str, condition: str, message: str = "'forced failure'") -> None:
    """A trigger that refuses the statement. The message may use NEW.remark: the database then puts the remark into
    the error text (a message is at most 128 characters), as a real constraint message can."""
    db(f"DELIMITER //\nCREATE TRIGGER {name} BEFORE {event} ON enrsoap_log FOR EACH ROW BEGIN DECLARE m VARCHAR(128); "
       f"IF {condition} THEN SET m = {message}; SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = m; END IF; END//", root=True)


# -- SOAP helpers -----------------------------------------------------------------------------------------

c = soap.client()
http = soap.http_session()
sid = soap.login(c)
svc = c.service
CLIENT_ID = soap.CLIENT_ID
ADMIN_ID = int(db(f"SELECT usr_id FROM usr_data WHERE login='{os.environ['ILIAS_USERNAME']}'"))


def fault_of(call) -> Fault | None:
    try:
        call()
    except Fault as e:
        return e
    return None


def expect_fault(text: str, call, *needles: str, server: bool = True) -> Fault | None:
    f = fault_of(call)
    if f is None:
        check(False, f"{text} -> fault", "no fault")
        return None
    msg = f.message or ""
    check(all(n in msg for n in needles) and (not server or "Server" in str(f.code)),
          f"{text} -> fault naming {needles}" + (", code Server" if server else ""),
          f"code={f.code} message={msg}")
    return f


def states(ref, source, after=0, limit=1000, session=None) -> list[ET.Element]:
    return ET.fromstring(svc.getEnrolmentStates(sid=session or sid, ref_id=ref, source=source,
                                                after_user_id=after, limit=limit)).findall("State")


def history(ref, user) -> list[ET.Element]:
    return ET.fromstring(svc.getEnrolmentStateHistory(sid=sid, ref_id=ref, user_id=user)).findall("State")


def put(ref, user, source, state, changed_at, remark="", session=None):
    return svc.setEnrolmentState(sid=session or sid, ref_id=ref, user_id=user, source=source, state=state,
                                 changed_at=changed_at, remark=remark)


def post_remark(ref: int, user: int, remark: bytes) -> tuple[int, str]:
    """Posts setEnrolmentState with a hand-made remark, because zeep and lxml refuse to write control characters."""
    msg = c.create_message(c.service, "setEnrolmentState", sid=sid, ref_id=ref, user_id=user, source="hr",
                           state="HR.CANCELLED", changed_at=T10, remark="MARK")
    body = etree.tostring(msg, xml_declaration=True, encoding="UTF-8")
    r = http.post(f"{soap.URL}?client_id={CLIENT_ID}", data=body.replace(b"MARK", remark), timeout=60,
                      headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": "urn:EnrolmentStates#setEnrolmentState"})
    return r.status_code, re.sub(r"\s+", " ", r.text)


def raw_fault(method: str, replace: dict[str, str], **kw) -> str:
    """Sends a call with the text of some parameters replaced by hand (zeep refuses 334.9 for an int) and returns the
    fault text, or "no fault"."""
    msg = c.create_message(c.service, method, sid=sid, **kw)
    body = etree.tostring(msg, xml_declaration=True, encoding="UTF-8")
    for name, text in replace.items():
        body, n = re.subn(rb"(<%s[^>]*>)[^<]*(</%s>)" % (name.encode(), name.encode()), rb"\g<1>" + text.encode() + rb"\g<2>", body)
        assert n == 1, name
    r = http.post(f"{soap.URL}?client_id={CLIENT_ID}", data=body, timeout=60,
                      headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": f"urn:EnrolmentStates#{method}"})
    m = re.search(r"<faultstring>(.*?)</faultstring>", r.text, re.S)
    return m.group(1) if m else "no fault"


def rows(obj: int, user: int | None = None) -> int:
    where = f"obj_id={obj}" + (f" AND usr_id={user}" if user is not None else "")
    return int(db(f"SELECT COUNT(*) FROM enrsoap_log WHERE {where}"))


# -- test objects -----------------------------------------------------------------------------------------

users: dict[str, int] = {}
logins: dict[str, str] = {}
passwords: dict[str, str] = {}
courses: dict[str, tuple[int, int]] = {}  # name -> (ref_id, obj_id)
category: tuple[int, int] | None = None
group: tuple[int, int] | None = None
leftovers: list[str] = []


def user_xml(login: str, password: str, action: str) -> str:
    if action == "Delete":  # ILIAS refuses every other element for this action
        return f'<Users><User Language="en" Action="Delete"><Login>{login}</Login></User></Users>'
    return ('<Users><User Language="en" Action="%s"><Login>%s</Login><Password Type="PLAIN">%s</Password>'
            "<Gender>m</Gender><Firstname>E2E</Firstname><Lastname>%s</Lastname><Email>%s@example.invalid</Email>"
            '<Role Id="il_0_role_4" Type="Global" Action="Assign">User</Role></User></Users>'
            % (action, login, password, login, login))


def make_user(name: str) -> None:
    login = f"e2e_{RUN}_{name}"
    password = "Aa1!" + secrets.token_hex(8)
    svc.importUsers(sid=sid, folder_id=7, usr_xml=user_xml(login, password, "Insert"), conflict_rule=1,
                    send_account_mail=0)
    users[name] = int(db(f"SELECT usr_id FROM usr_data WHERE login='{login}'"))
    logins[name], passwords[name] = login, password


def make_course(name: str) -> None:
    title = f"E2E {RUN} {name}"
    ref = int(svc.addCourse(sid=sid, target_id=1, crs_xml=(
        '<Course><MetaData><General Structure="Hierarchical"><Identifier Catalog="ILIAS" Entry=""/>'
        f"<Title>{title}</Title>"
        '<Language Language="en"/><Description/><Keyword Language="en"/></General></MetaData>'
        '<Settings><Availability><NotAvailable/></Availability><Syllabus/><ImportantInformation/><Target/>'
        '<Registration registrationType="3" maxMembers="0" notification="No" waitingList="No"><Unlimited/>'
        "</Registration></Settings></Course>")))
    courses[name] = (ref, int(db(f"SELECT obj_id FROM object_reference WHERE ref_id={ref}")))


def make_category() -> tuple[int, int]:
    title = f"E2E {RUN} category"
    # ILIAS 10.11 needs the ImportId element, or addObject fails with 'Undefined array key "import_id"'
    svc.addObject(sid=sid, target_id=1, object_xml=('<Objects><Object type="cat"><Title>%s</Title><Description/>'
                                                    "<ImportId>e2e-%s-cat</ImportId></Object></Objects>" % (title, RUN)))
    obj = int(db(f"SELECT obj_id FROM object_data WHERE type='cat' AND title='{title}'"))
    return int(db(f"SELECT ref_id FROM object_reference WHERE obj_id={obj}")), obj


def make_group() -> tuple[int, int]:
    """addObject cannot make a group in ILIAS 10.11 (it calls a missing method); addGroup can."""
    title = f"E2E {RUN} group"
    ref = int(svc.addGroup(sid=sid, target_id=1, group_xml=(
        f'<group exportVersion="2" id="il_0_grp_0" type="closed"><title>{title}</title><description/><information/>'
        '<registration type="1" waitingList="No"><maxMembers enabled="No">0</maxMembers><minMembers>0</minMembers>'
        '</registration><admin id="il_0_usr_6" notification="No"/></group>')))
    return ref, int(db(f"SELECT obj_id FROM object_reference WHERE ref_id={ref}"))


def remove_object(ref: int, obj: int, kind: str) -> None:
    """removeFromSystemByImportId deletes for good. deleteCourse and deleteObject only move to the trash."""
    import_id = f"e2e-{RUN}-{obj}"
    db(f"UPDATE object_data SET import_id='{import_id}' WHERE obj_id={obj}")
    try:
        svc.removeFromSystemByImportId(sid=sid, import_id=import_id)
    except Fault as e:
        print(f"note: removeFromSystemByImportId failed for {kind} ref {ref}: {e.message}; moving it to the trash")
        (svc.deleteCourse(sid=sid, course_id=ref) if kind == "course" else svc.deleteObject(sid=sid, reference_id=ref))
    if db(f"SELECT COUNT(*) FROM object_data WHERE obj_id={obj}") != "0":
        leftovers.append(f"{kind} ref_id {ref} is in the ILIAS trash (title starts with 'E2E {RUN}')")


def cleanup() -> None:
    for t in ("e2e_fail_" + RUN, "e2e_faildel_" + RUN):
        db(f"DROP TRIGGER IF EXISTS {t}", root=True)
    if db(f"SHOW TABLES LIKE 'enrsoap_log_{RUN}'") != "" and db("SHOW TABLES LIKE 'enrsoap_log'") == "":
        db(f"RENAME TABLE enrsoap_log_{RUN} TO enrsoap_log", root=True)
    for ref, obj in courses.values():
        db(f"DELETE FROM enrsoap_log WHERE obj_id={obj}")
        db(f"DELETE FROM il_subscribers WHERE obj_id={obj}")
        db(f"DELETE FROM crs_waiting_list WHERE obj_id={obj}")
        remove_object(ref, obj, "course")
    if category:
        remove_object(category[0], category[1], "category")
    if group:
        remove_object(group[0], group[1], "group")
    for name, uid in users.items():
        if db(f"SELECT COUNT(*) FROM usr_data WHERE usr_id={uid}") != "0":
            # conflict_rule 1 (FAIL) keeps the action as written; the parser deletes the account with Action="Delete"
            svc.importUsers(sid=sid, folder_id=7, usr_xml=user_xml(logins[name], passwords[name], "Delete"),
                            conflict_rule=1, send_account_mail=0)
        if db(f"SELECT COUNT(*) FROM usr_data WHERE usr_id={uid}") != "0":
            leftovers.append(f"user {logins[name]} is still there")
    left_rows = db("SELECT COUNT(*) FROM enrsoap_log WHERE obj_id IN ("
                   + ",".join(str(o) for _, o in courses.values()) + ")") if courses else "0"
    check(left_rows == "0", "cleanup: no state rows of the test courses are left", left_rows)
    check(db(f"SHOW TRIGGERS WHERE `Trigger` LIKE 'e2e_fail%{RUN}'", root=True) == "", "cleanup: the failure triggers are gone")
    check(db("SHOW TABLES LIKE 'enrsoap_log'") != "" and db(f"SHOW TABLES LIKE 'enrsoap_log_{RUN}'") == "",
          "cleanup: the table enrsoap_log is in place")
    check(not leftovers, "cleanup: nothing else is left", "; ".join(leftovers))
    tagged = db(f"SELECT COUNT(*) FROM object_data WHERE title LIKE 'E2E {RUN}%' OR title LIKE 'E2E e2e\\_{RUN}%' "
                f"OR import_id LIKE 'e2e-{RUN}%'")
    check(tagged == "0" and db(f"SELECT COUNT(*) FROM usr_data WHERE login LIKE 'e2e\\_{RUN}\\_%'") == "0",
          "cleanup: no object (trash included) and no user of this run is in the ILIAS database", tagged)


T1 = "2026-12-01T08:00:00+01:00"
T3 = "2026-12-03T11:30:00+01:00"
T10 = "2026-12-10T16:45:00+01:00"
T12 = "2026-12-12T09:00:00Z"
REMARK = 'storniert: Schicht <Nacht> & "krank" \'x\' äöü'


def snapshot(ids: list[int], objs: list[int]) -> dict[str, str]:
    u, o = ",".join(map(str, ids)), ",".join(map(str, objs))
    return {
        "obj_members": db(f"SELECT * FROM obj_members WHERE obj_id IN ({o}) ORDER BY obj_id, usr_id"),
        "il_subscribers": db(f"SELECT * FROM il_subscribers WHERE obj_id IN ({o}) ORDER BY obj_id, usr_id"),
        "crs_waiting_list": db(f"SELECT * FROM crs_waiting_list WHERE obj_id IN ({o}) ORDER BY obj_id, usr_id"),
        "mail": db(f"SELECT * FROM mail WHERE user_id IN ({u}) OR sender_id IN ({u}) ORDER BY mail_id"),
        "rbac_ua": db(f"SELECT * FROM rbac_ua WHERE usr_id IN ({u}) ORDER BY usr_id, rol_id"),
        # the whole mail system, not only the rows of the test users: a stray mail to anybody would show here
        "mail (all rows: count, highest id)": db("SELECT COUNT(*), IFNULL(MAX(mail_id), 0) FROM mail"),
        "mail_saved (all rows: count)": db("SELECT COUNT(*) FROM mail_saved"),
    }


def main() -> None:
    global category, group
    print(f"run {RUN}: making users, courses and a category")
    for name in ("early", "g1", "g2", "g3", "g4", "g5", "gone", "del", "member", "noperm", "cadmin"):
        make_user(name)
    ids = sorted(users[n] for n in ("early", "g1", "g2", "g3", "g4", "g5"))
    check(ids == [users[n] for n in ("early", "g1", "g2", "g3", "g4", "g5")], "setup: user ids grow in creation order")
    make_course("one")
    make_course("two")
    category = make_category()
    group = make_group()
    ref, obj = courses["one"]
    ref2, obj2 = courses["two"]
    svc.assignCourseMember(sid=sid, course_id=ref, user_id=users["member"], type="Member")
    svc.assignCourseMember(sid=sid, course_id=ref, user_id=users["cadmin"], type="Admin")
    # the account of "gone" is deleted during the run, so it is not part of the mirror snapshot
    snap_users = [users[n] for n in users if n != "gone"]
    # a join request and a waiting-list entry of test users of this run: the mirror check must see them unchanged
    db(f"INSERT INTO il_subscribers (usr_id, obj_id, subject, sub_time) VALUES ({users['early']}, {obj}, 'e2e', 1000)")
    db(f"INSERT INTO crs_waiting_list (obj_id, usr_id, sub_time) VALUES ({obj2}, {users['noperm']}, 1000)")
    before = snapshot(snap_users, [obj, obj2])
    check(before["il_subscribers"] != "" and before["crs_waiting_list"] != "" and before["obj_members"] != "",
          "setup: the snapshot holds a membership, a join request and a waiting-list entry")

    noperm_sid = soap.login(c, logins["noperm"], passwords["noperm"])
    member_sid = soap.login(c, logins["member"], passwords["member"])

    # ---- access
    print("\naccess")
    put(ref, users["g1"], "hr", "HR.CANCELLED", T10, REMARK)  # a row that the refused calls must not change
    base = rows(obj)
    for who, s in (("user without rights", noperm_sid), ("course member", member_sid)):
        calls = {
            "setEnrolmentState": lambda: put(ref, users["g2"], "hr", "HR.DIRECT", T3, "", session=s),
            "getEnrolmentStates": lambda: states(ref, "hr", session=s),
            "getEnrolmentStateHistory": lambda: svc.getEnrolmentStateHistory(sid=s, ref_id=ref, user_id=users["g1"]),
            "deleteEnrolmentStates": lambda: svc.deleteEnrolmentStates(sid=s, ref_id=ref, user_id=users["g1"]),
        }
        for method, call in calls.items():
            expect_fault(f"{method} by {who}", call, "manage_members")
    check(rows(obj) == base and rows(obj, users["g1"]) == 1, "refused calls wrote and deleted nothing")
    # An unknown or ended session never gets through. ILIAS 10.11 does not fault on it: the anonymous user takes over
    # and the permission check of the plugin refuses it. ILIAS 10.13 refuses the session itself ("Session invalid").
    # Both texts are pinned here; any other answer, or none, fails.
    # the logged-out session belongs to an ILIAS administrator: were it still valid, every call would succeed
    gone_sid = soap.login(c)
    svc.logout(sid=gone_sid)
    for what, bad in (("an unknown session", "no-session::" + CLIENT_ID), ("a logged-out session", gone_sid)):
        for method, call in {
            "setEnrolmentState": lambda: put(ref, users["g2"], "hr", "HR.DIRECT", T3, "", session=bad),
            "getEnrolmentStates": lambda: states(ref, "hr", session=bad),
            "getEnrolmentStateHistory": lambda: svc.getEnrolmentStateHistory(sid=bad, ref_id=ref, user_id=users["g1"]),
            "deleteEnrolmentStates": lambda: svc.deleteEnrolmentStates(sid=bad, ref_id=ref, user_id=users["g1"]),
        }.items():
            f = fault_of(call)
            check(f is not None and f.message in ("Permission denied: manage_members is required on the course", "Session invalid"),
                  f"{method} with {what} -> the permission fault of the plugin or 'Session invalid' of ILIAS", f"{f and f.message}")
    check(rows(obj) == base, "calls with an invalid session wrote and deleted nothing")
    # a course administrator who is not an ILIAS administrator may use all four methods
    ca = users["cadmin"]
    check(db(f"SELECT COUNT(*) FROM rbac_ua WHERE usr_id={ca} AND rol_id=2") == "0"
          and db(f"SELECT COUNT(*) FROM rbac_ua WHERE usr_id={ca}") != "0",
          "course administrator: has a course role and not the system administrator role")
    ca_sid = soap.login(c, logins["cadmin"], passwords["cadmin"])
    g2 = users["g2"]
    try:
        check(put(ref, g2, "cadm", "HR.CANCELLED", T10, "", session=ca_sid) == 1, "course administrator: setEnrolmentState writes one row")
        check([s.get("usr_id") for s in states(ref, "cadm", session=ca_sid)] == [str(g2)], "course administrator: getEnrolmentStates lists it")
        check(len(ET.fromstring(svc.getEnrolmentStateHistory(sid=ca_sid, ref_id=ref, user_id=g2)).findall("State")) == 1,
              "course administrator: getEnrolmentStateHistory returns it")
    finally:
        check(int(svc.deleteEnrolmentStates(sid=ca_sid, ref_id=ref, user_id=g2)) == 1,
              "course administrator: deleteEnrolmentStates removes it")
    for what, target in (("category", category[0]), ("group", group[0]), ("missing ref_id", 99999999)):
        expect_fault(f"setEnrolmentState on a {what}", lambda: put(target, users["g2"], "hr", "HR.DIRECT", T3), "not a course")
        expect_fault(f"getEnrolmentStates on a {what}", lambda: states(target, "hr"), "not a course")
        expect_fault(f"getEnrolmentStateHistory on a {what}",
                     lambda: svc.getEnrolmentStateHistory(sid=sid, ref_id=target, user_id=1), "not a course")
        expect_fault(f"deleteEnrolmentStates on a {what}",
                     lambda: svc.deleteEnrolmentStates(sid=sid, ref_id=target, user_id=1), "not a course")
    check(rows(obj) == base, "faults for the wrong object wrote nothing")

    # ---- input format
    print("\ninput format")
    for text, args, name in [
        ("empty source", dict(source="", state="HR.CANCELLED", changed_at=T10), "source"),
        ("empty changed_at", dict(source="hr", state="HR.CANCELLED", changed_at=""), "changed_at"),
        ("upper-case source", dict(source="Hr", state="HR.CANCELLED", changed_at=T10), "source"),
        ("lower-case state", dict(source="hr", state="hr.cancelled", changed_at=T10), "state"),
        ("state of 33 characters", dict(source="hr", state="A" * 33, changed_at=T10), "state"),
        ("time without offset", dict(source="hr", state="HR.CANCELLED", changed_at="2026-12-10T16:45:00"), "YYYY-MM-DDThh:mm:ss"),
        ("fractions of a second", dict(source="hr", state="HR.CANCELLED", changed_at="2026-12-10T16:45:00.500+01:00"), "changed_at"),
        ("impossible date", dict(source="hr", state="HR.CANCELLED", changed_at="2026-02-30T10:00:00+01:00"), "changed_at"),
        ("time in the future", dict(source="hr", state="HR.CANCELLED", changed_at="2099-01-01T00:00:00Z"), "changed_at"),
        ("remark of 513 characters", dict(source="hr", state="HR.CANCELLED", changed_at=T10, remark="x" * 513), "remark"),
        ("remark with an emoji", dict(source="hr", state="HR.CANCELLED", changed_at=T10, remark="ok \U0001F600"), "remark"),
    ]:
        expect_fault(f"setEnrolmentState: {text}", lambda: put(ref, g2, **args), name)
    expect_fault("setEnrolmentState: unknown user", lambda: put(ref, 99999999, "hr", "HR.CANCELLED", T10), "99999999")
    check(rows(obj, g2) == 0, "rejected input stored nothing")
    check(put(ref, g2, "hr", "X" * 32, T10, "y" * 512) == 1 and put(ref, g2, "a" * 32, "HR.CANCELLED", T10) == 1,
          "limits are accepted: 32 characters of state and source, remark of 512 characters")
    db(f"DELETE FROM enrsoap_log WHERE obj_id={obj} AND usr_id={g2}")
    # A control character cannot be written in XML 1.0. The SOAP layer of ILIAS (libxml) refuses it before the
    # plugin runs, raw and as a character reference, so the plugin has no rule of its own for it.
    for text, raw in (("U+0000 raw", b"a\x00b"), ("U+0001 raw", b"a\x01b"), ("U+0001 as &#1;", b"a&#1;b"),
                      ("U+001F raw", b"a\x1fb"), ("U+0008 as &#x8;", b"a&#x8;b"), ("U+FFFE raw", "a\ufffeb".encode()),
                      ("U+FFFF as &#xFFFF;", b"a&#xFFFF;b")):
        status, answer = post_remark(ref, g2, raw)
        check(status == 500 and "Bad Request" in answer, f"remark with a control character ({text}): the SOAP layer refuses it",
              f"{status} {answer[:150]}")
    check(rows(obj, g2) == 0, "remarks with control characters stored nothing")
    odd = "a\tb\nc\rd\r\ne"
    put(ref, g2, "hr", "HR.CANCELLED", T10, odd)
    check([s.text for s in states(ref, "hr") if s.get("usr_id") == str(g2)] == [odd]
          and [s.text for s in history(ref, g2)] == [odd], "remark with tab, line feed and carriage return comes back exactly")
    db(f"DELETE FROM enrsoap_log WHERE obj_id={obj} AND usr_id={g2}")

    # ---- record, repeat, current state
    print("\nrecord and current state")
    g1, g3, g4, g5, member = (users[n] for n in ("g1", "g3", "g4", "g5", "member"))
    check(rows(obj, g1) == 1 and history(ref, g1)[0].get("recorded_by") == str(ADMIN_ID)
          and history(ref, g1)[0].get("recorded_at", "").endswith("Z"), "user who is not a member: row has recorded_at and recorded_by")
    check(put(ref, g1, "hr", "HR.CANCELLED", T10, REMARK) == 0 and rows(obj, g1) == 1, "same change again returns 0, one row")
    cur = states(ref, "hr")
    mine = [s for s in cur if s.get("usr_id") == str(g1)]
    check(len(mine) == 1 and mine[0].text == REMARK, "remark with <, &, quotes and umlauts comes back exactly (states)")
    check(history(ref, g1)[0].text == REMARK, "remark comes back exactly (history)")
    check(mine[0].get("changed_at") == "2026-12-10T15:45:00Z", "changed_at comes back in UTC")
    check(put(ref, g1, "ilias", "HR.CANCELLED", T10) == 1 and rows(obj, g1) == 2, "same state and time from another source: both stored")
    # equal times
    check(put(ref, g3, "hr", "HR.REQUESTED", T10) == 1 and put(ref, g3, "hr", "HR.CANCELLED", T10) == 1, "equal times: two states written")
    cur3 = [s for s in states(ref, "hr") if s.get("usr_id") == str(g3)]
    check(len(cur3) == 1 and cur3[0].get("state") == "HR.CANCELLED", "equal times: the later write is the current state")
    check([s.get("state") for s in history(ref, g3)] == ["HR.REQUESTED", "HR.CANCELLED"], "equal times: history shows HR.REQUESTED before HR.CANCELLED")
    # older change written later
    check(put(ref, g4, "hr", "HR.CANCELLED", T10) == 1 and put(ref, g4, "hr", "HR.REQUESTED", T3) == 1, "older change written after a newer one")
    cur4 = [s for s in states(ref, "hr") if s.get("usr_id") == str(g4)]
    check(len(cur4) == 1 and cur4[0].get("state") == "HR.CANCELLED", "older change written later does not become current")
    check([s.get("state") for s in history(ref, g4)] == ["HR.REQUESTED", "HR.CANCELLED"], "history is ordered by changed_at")
    # sources do not hide each other
    check(put(ref, g5, "hr", "HR.CANCELLED", T10) == 1 and put(ref, g5, "ilias", "MEMBER", T12) == 1, "two sources for one user")
    pick = lambda src, u: [s.get("state") for s in states(ref, src) if s.get("usr_id") == str(u)]  # noqa: E731
    check(pick("hr", g5) == ["HR.CANCELLED"] and pick("ilias", g5) == ["MEMBER"], "sources do not hide each other")
    check([(s.get("source"), s.get("state")) for s in history(ref, g5)] == [("hr", "HR.CANCELLED"), ("ilias", "MEMBER")],
          "history of two sources, oldest first, each with its source")
    check(states(ref, "nosuchsource") == [], "source without rows: empty list, no fault")
    check(states(ref2, "hr") == [], "another course has no rows")

    # member: a state does not change the membership
    check(put(ref, member, "hr", "HR.CANCELLED", T10) == 1, "state recorded for a course member")
    check(db(f"SELECT COUNT(*) FROM obj_members WHERE obj_id={obj} AND usr_id={member}") == "1", "the member is still a member")

    # ---- 20 equal calls at the same time
    print("\nparallel")
    out: list[int | str] = []
    barrier = threading.Barrier(20)
    lock = threading.Lock()

    def worker() -> None:
        cl = soap.client()
        barrier.wait()
        try:
            r = cl.service.setEnrolmentState(sid=sid, ref_id=ref, user_id=g5, source="race", state="HR.PENDING",
                                             changed_at=T1, remark="")
        except Fault as e:
            r = "fault: " + (e.message or "")
        with lock:
            out.append(r)

    threads = [threading.Thread(target=worker) for _ in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    check(sorted(map(str, out)) == sorted(["1"] + ["0"] * 19) and rows(obj, g5) == 3,
          "20 equal calls at the same time: one 1, 19 times 0, one new row", f"{sorted(map(str, out))} rows={rows(obj, g5)}")

    # ---- paging
    print("\npaging")
    early = users["early"]
    page_users = [users[n] for n in ("g1", "g2", "g3", "g4", "g5")]
    for u in page_users:
        put(ref, u, "pg", "HR.CANCELLED", T10)
    got, after, pages = [], 0, 0
    while True:
        page = states(ref, "pg", after=after, limit=2)
        pages += 1
        got += [int(s.get("usr_id")) for s in page]
        if len(page) < 2:
            break
        after = int(page[-1].get("usr_id"))
    check(got == sorted(page_users) and pages == 3, "all pages: every user once, ordered by user id", f"{got} pages={pages}")
    p1 = states(ref, "pg", after=0, limit=2)
    cursor = int(p1[-1].get("usr_id"))
    put(ref, early, "pg", "HR.CANCELLED", T10)  # id below the cursor
    rest = [int(s.get("usr_id")) for s in states(ref, "pg", after=cursor, limit=1000)]
    fresh = [int(s.get("usr_id")) for s in states(ref, "pg", after=0, limit=1000)]
    check(early not in rest and early in fresh and fresh == sorted(fresh), "new user behind the cursor: not on the next page, on a new run")
    first_user = int(p1[0].get("usr_id"))
    svc.deleteEnrolmentStates(sid=sid, ref_id=ref, user_id=first_user)  # also removes hr/ilias rows of g1
    rest2 = [int(s.get("usr_id")) for s in states(ref, "pg", after=cursor, limit=1000)]
    check(rest2 == rest, "user deleted between pages: the next page is the same, nobody is skipped")
    for lim in (0, 1001):
        expect_fault(f"getEnrolmentStates with limit {lim}", lambda: states(ref, "pg", limit=lim), "1 to 1000")
    expect_fault("getEnrolmentStates with negative after_user_id", lambda: states(ref, "pg", after=-1), "after_user_id")
    expect_fault("getEnrolmentStates with upper-case source", lambda: states(ref, "PG"), "source")
    check(len(states(ref, "pg", limit=1)) == 1, "limit 1 returns one row")

    # ---- delete
    print("\ndelete")
    d = users["del"]
    for src, st, t in (("hr", "HR.PENDING", T1), ("hr", "HR.CANCELLED", T10), ("ilias", "MEMBER", T12)):
        put(ref, d, src, st, t, "geheim-remark")
    put(ref2, d, "hr", "HR.CANCELLED", T10)
    other_before, other_course_before = rows(obj, g3), rows(obj2, d)
    check(int(svc.deleteEnrolmentStates(sid=sid, ref_id=ref, user_id=d)) == 3, "delete returns the number of rows (3)")
    check(history(ref, d) == [] and rows(obj, d) == 0, "history of the user is empty")
    check(rows(obj, g3) == other_before and rows(obj2, d) == other_course_before == 1,
          "rows of other users and of the same user in another course are unchanged")
    where = rf"user {d} in course ref_id {ref} \(obj_id {obj}\), called by user {ADMIN_ID}"
    lines = log_lines(rf"deleteEnrolmentStates (deletes the rows|removed 3 row\(s\)) of {where}")
    check(len(lines) == 2 and "deletes the rows" in lines[0] and "removed 3 row(s)" in lines[1],
          "the ILIAS log has two lines: first that the rows are deleted, then how many, each with course, user and caller",
          str(lines))
    check(not any("HR.CANCELLED" in ln or "geheim-remark" in ln for ln in lines), "the log lines have no state and no remark")
    check(int(svc.deleteEnrolmentStates(sid=sid, ref_id=ref, user_id=users["noperm"])) == 0, "nothing to delete returns 0, no fault")
    n = rows(obj)
    for bad_id in (0, -5):
        expect_fault(f"deleteEnrolmentStates with user_id {bad_id}", lambda: svc.deleteEnrolmentStates(sid=sid, ref_id=ref, user_id=bad_id), "user_id")
        expect_fault(f"getEnrolmentStateHistory with user_id {bad_id}", lambda: svc.getEnrolmentStateHistory(sid=sid, ref_id=ref, user_id=bad_id), "user_id")
    check(rows(obj) == n, "invalid user ids deleted nothing")
    expect_fault("setEnrolmentState with user_id 0", lambda: put(ref, 0, "hr", "HR.CANCELLED", T10), "Invalid user_id")
    # numbers that are not whole: zeep refuses to send them, so the request is edited by hand. PHP's SoapServer hands
    # 334.9 and 1e3 to the plugin as floats.
    neighbour = rows(obj, g3)
    for text in ("334.9", "1e3", "99999999999999999999"):
        for method, extra in (("deleteEnrolmentStates", {}), ("getEnrolmentStateHistory", {}),
                              ("setEnrolmentState", dict(source="hr", state="HR.CANCELLED", changed_at=T10, remark=""))):
            got = raw_fault(method, {"user_id": text}, ref_id=ref, user_id=g3, **extra)
            check(got == "Invalid user_id: must be a whole number", f"{method} with user_id {text} -> fault naming user_id", got)
    for name, text in (("ref_id", "92.0"), ("after_user_id", "1e1"), ("limit", "1e1")):
        args = dict(ref_id=ref, source="hr", after_user_id=0, limit=10)
        got = raw_fault("getEnrolmentStates", {name: text}, **args)
        check(got == f"Invalid {name}: must be a whole number", f"getEnrolmentStates with {name} {text} -> fault naming {name}", got)
    check(rows(obj, g3) == neighbour, "whole-number faults deleted and wrote nothing")

    # deleted ILIAS account
    gone = users["gone"]
    put(ref, gone, "hr", "HR.PENDING", T1)
    put(ref, gone, "hr", "HR.CANCELLED", T10)
    svc.importUsers(sid=sid, folder_id=7, usr_xml=user_xml(logins["gone"], passwords["gone"], "Delete"),
                    conflict_rule=1, send_account_mail=0)
    check(db(f"SELECT COUNT(*) FROM usr_data WHERE usr_id={gone}") == "0", "the ILIAS account of the user is deleted")
    check([s.get("state") for s in history(ref, gone)] == ["HR.PENDING", "HR.CANCELLED"], "history works for a deleted account")
    check(int(svc.deleteEnrolmentStates(sid=sid, ref_id=ref, user_id=gone)) == 2, "delete works for a deleted account, returns 2")
    expect_fault("setEnrolmentState for the deleted account", lambda: put(ref, gone, "hr", "HR.CANCELLED", T10), str(gone))

    # ---- internal error
    print("\ninternal error")
    # A real constraint message can carry the value of a column. The trigger does that on purpose: it puts the remark
    # into the message of the database error, so a plugin that logs or returns the message would leak it.
    marker = f"marker-{secrets.token_hex(6)}"
    trigger("e2e_fail_" + RUN, "INSERT", f"NEW.remark = '{marker}'", "CONCAT('forced failure ', NEW.remark)")
    control = db_error(f"INSERT INTO enrsoap_log (id, obj_id, usr_id, source, state, changed_at, recorded_at, recorded_by, remark) "
                       f"VALUES (0, 0, 0, 'x', 'X', 0, 0, 0, '{marker}')")
    check(marker in control and "forced failure" in control,
          "database error: the trigger puts the remark into the database error text (positive control)", control[:200])
    seen = len(log_lines("ilEnrolmentStatesSetStateMethod: .*driver code"))
    g4_rows = rows(obj, g4)
    f = fault_of(lambda: put(ref, g4, "hr", "HR.XX", T10, marker))
    db(f"DROP TRIGGER IF EXISTS e2e_fail_{RUN}", root=True)
    msg = f.message if f else ""
    check(f is not None and msg == GENERIC, "database error: the fault text is the generic text", msg)
    check("Server" in str(f.code if f else ""), "database error: fault code is Server", str(f.code if f else ""))
    check(not any(w in msg for w in ("forced failure", "SQL", "INSERT", "enrsoap", "Exception", "PDO", marker)),
          "database error: no SQL text, table, class name or remark in the fault")
    new_lines = log_lines("ilEnrolmentStatesSetStateMethod: .*driver code")[seen:]
    check(len(new_lines) >= 1 and "PDOException" in new_lines[-1] and "SQLSTATE 45000" in new_lines[-1]
          and "driver code 1644" in new_lines[-1],
          "database error: the ILIAS log has the cause (class, SQLSTATE, driver code, place)", str(new_lines[-1:]))
    # the search must find something before "not found" means anything
    check(logs_containing("driver code 1644") != [], "database error: the log search finds a text that is there (positive control)")
    check(logs_containing(marker) == [], "database error: no ILIAS log file and no container log contains the remark",
          str(logs_containing(marker)))
    try:
        log_lines("x", "/var/www/html/logs/no-such-file.log")
        check(False, "log search: a missing file is an error of the search")
    except RuntimeError as e:
        check("exit code 2" in str(e), "log search: a missing file is an error of the search, not an empty result", str(e))
    check(rows(obj, g4) == g4_rows, "database error: nothing was stored")
    check(put(ref, g4, "hr", "HR.XX", T10, marker) == 1, "after the error the same call works")

    # a failed read: the table is not there, so the database says SQLSTATE 42S02 (code 1146)
    print("\nfailed read")
    db(f"RENAME TABLE enrsoap_log TO enrsoap_log_{RUN}", root=True)
    try:
        for method, call, cls in (
            ("getEnrolmentStates", lambda: states(ref, "hr"), "ilEnrolmentStatesGetStatesMethod"),
            ("getEnrolmentStateHistory", lambda: history(ref, g4), "ilEnrolmentStatesGetHistoryMethod"),
        ):
            seen = len(log_lines(f"{cls}: "))
            f = fault_of(call)
            check(f is not None and f.message == GENERIC, f"failed read: {method} returns the generic fault", f"{f and f.message}")
            new_lines = log_lines(f"{cls}: ")[seen:]
            check(len(new_lines) >= 1 and "SQLSTATE 42S02" in new_lines[-1] and "driver code 1146" in new_lines[-1]
                  and "QUERY" not in new_lines[-1] and "SELECT" not in new_lines[-1],
                  f"failed read: {method} puts SQLSTATE and number into the log, and no query", str(new_lines[-1:]))
    finally:
        db(f"RENAME TABLE enrsoap_log_{RUN} TO enrsoap_log", root=True)
    check(len(states(ref, "hr")) > 0, "after the failed read the same call works")

    # a failed delete: the database refuses it. The rows stay, entry 1 is in the log, entry 2 is not.
    print("\nfailed delete")
    fd = users["g2"]
    put(ref, fd, "hr", "HR.CANCELLED", T10, marker)
    fd_rows = rows(obj, fd)
    trigger("e2e_faildel_" + RUN, "DELETE", f"OLD.remark = '{marker}'", "CONCAT('forced failure ', OLD.remark)")
    control = db_error(f"DELETE FROM enrsoap_log WHERE obj_id={obj} AND usr_id={fd}")
    check(marker in control, "failed delete: the trigger puts the remark into the database error text (positive control)", control[:200])
    where = rf"user {fd} in course ref_id {ref} \(obj_id {obj}\), called by user {ADMIN_ID}"
    pattern = rf"deleteEnrolmentStates (deletes the rows|removed [0-9]+ row\(s\)) of {where}"
    seen, seen_err = len(log_lines(pattern)), len(log_lines("ilEnrolmentStatesDeleteMethod: .*driver code"))
    f = fault_of(lambda: svc.deleteEnrolmentStates(sid=sid, ref_id=ref, user_id=fd))
    db(f"DROP TRIGGER IF EXISTS e2e_faildel_{RUN}", root=True)
    check(f is not None and f.message == GENERIC, "failed delete: the generic fault", f"{f and f.message}")
    new_lines = log_lines(pattern)[seen:]
    check(len(new_lines) == 1 and "deletes the rows" in new_lines[0], "failed delete: entry 1 is in the log, entry 2 is not", str(new_lines))
    err = log_lines("ilEnrolmentStatesDeleteMethod: .*driver code")[seen_err:]
    check(len(err) >= 1 and "SQLSTATE 45000" in err[-1] and "driver code 1644" in err[-1],
          "failed delete: SQLSTATE and number are in the log", str(err[-1:]))
    check(rows(obj, fd) == fd_rows, "failed delete: the rows are still there")
    check(logs_containing(marker) == [], "failed delete: no log contains the remark", str(logs_containing(marker)))
    check(int(svc.deleteEnrolmentStates(sid=sid, ref_id=ref, user_id=fd)) == fd_rows, "after the failed delete the same call works")
    new_lines = log_lines(pattern)[seen:]
    check(len(new_lines) == 3 and f"removed {fd_rows} row(s)" in new_lines[-1],
          "failed delete: the second try logs entry 1 and entry 2 with the row count", str(new_lines))

    # the logger fails: the log file cannot be written by the web server user (mode 444; the container user root
    # could still write, so the check runs as www-data through the web server only). The mode is restored in finally.
    print("\nfailing logger")
    fl = users["g2"]
    put(ref, fl, "hr", "HR.CANCELLED", T10, "")
    fl_rows = rows(obj, fl)
    mode = subprocess.run(["docker", "exec", ILIAS_CONTAINER, "stat", "-c", "%a", LOG_FILE], capture_output=True, text=True, check=True).stdout.strip()
    err_before = container_log_count("ilEnrolmentStatesGetStatesMethod")
    try:
        subprocess.run(["docker", "exec", ILIAS_CONTAINER, "chmod", "444", LOG_FILE], check=True)
        f = fault_of(lambda: svc.deleteEnrolmentStates(sid=sid, ref_id=ref, user_id=fl))
        check(f is not None and f.message == GENERIC, "failing logger: delete returns the generic fault", f"{f and f.message}")
        check(rows(obj, fl) == fl_rows, "failing logger: the first log line failed, so nothing was deleted")
        db(f"RENAME TABLE enrsoap_log TO enrsoap_log_{RUN}", root=True)
        try:
            f = fault_of(lambda: states(ref, "hr"))
        finally:
            db(f"RENAME TABLE enrsoap_log_{RUN} TO enrsoap_log", root=True)
        check(f is not None and f.message == GENERIC, "failing logger: an unexpected error still returns the generic fault", f"{f and f.message}")
    finally:
        subprocess.run(["docker", "exec", ILIAS_CONTAINER, "chmod", mode, LOG_FILE], check=True)
    check(container_log_count("ilEnrolmentStatesGetStatesMethod") > err_before,
          "failing logger: the line of the error went to the PHP error log (docker logs)")
    check(int(svc.deleteEnrolmentStates(sid=sid, ref_id=ref, user_id=fl)) == fl_rows, "failing logger: after the log file is writable again the delete works")

    # ---- mirror only
    print("\nmirror only")
    after_snap = snapshot(snap_users, [obj, obj2])
    for table in before:
        check(before[table] == after_snap[table], f"mirror only: rows of {table} are unchanged", f"{before[table][:100]!r} vs {after_snap[table][:100]!r}")
    print("not covered here: that the container sent no mail to the outside (see the README and the report)")


failed = False
try:
    main()
except BaseException as e:  # report, then clean up in finally
    failed = True
    print(f"ABORT {type(e).__name__}: {e}")
finally:
    try:
        cleanup()
    except BaseException as e:
        failed = True
        print(f"CLEANUP FAILED {type(e).__name__}: {e}")
bad_checks = [t for ok, t in results if not ok]
print(f"\n{len(results) - len(bad_checks)}/{len(results)} checks passed")
sys.exit(1 if failed or bad_checks else 0)
