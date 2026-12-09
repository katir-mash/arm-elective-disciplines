"""Бизнес-процестер мен деректерді тексеру ережелері.

Барлық функциялар sqlite3.Connection қабылдайды және қате болған жағдайда
BusinessError шығарады, сондықтан оларды веб-интерфейстен де, тесттерден де
қолдануға болады.
"""
import math
import re
from datetime import date

# ---------------------------------------------------------------- статустар
CAT_DRAFT, CAT_REVIEW, CAT_APPROVED, CAT_REJECTED, CAT_CANCELLED, CAT_FORMED = (
    "Жоба", "Келісуде", "Бекітілді", "Қабылданбады", "Ашылмады", "Ағын құрылды")
CATALOG_STATUSES = [CAT_DRAFT, CAT_REVIEW, CAT_APPROVED, CAT_REJECTED, CAT_CANCELLED, CAT_FORMED]

SEM_PLANNED, SEM_OPEN, SEM_CLOSED, SEM_FORMED, SEM_FINISHED = (
    "Жоспарланған", "Тіркеу ашық", "Тіркеу жабық", "Ағындар қалыптастырылды", "Аяқталды")
SEMESTER_STATUSES = [SEM_PLANNED, SEM_OPEN, SEM_CLOSED, SEM_FORMED, SEM_FINISHED]

APP_SENT, APP_CONFIRMED, APP_REJECTED, APP_WITHDRAWN, APP_ENROLLED, APP_NOT_OPENED, APP_MOVED = (
    "Жіберілді", "Расталды", "Қабылданбады", "Қайтарып алынды", "Ағынға қосылды",
    "Пән ашылмады", "Қайта бөлінді")
APPLICATION_STATUSES = [APP_SENT, APP_CONFIRMED, APP_REJECTED, APP_WITHDRAWN,
                        APP_ENROLLED, APP_NOT_OPENED, APP_MOVED]
ACTIVE_APP = (APP_SENT, APP_CONFIRMED, APP_ENROLLED, APP_MOVED)

STR_FORMED, STR_TEACHER, STR_APPROVED = "Қалыптастырылды", "Оқытушы тағайындалды", "Бекітілді"
STREAM_STATUSES = [STR_FORMED, STR_TEACHER, STR_APPROVED]

STUDENT_STATUSES = ["Оқиды", "Академиялық демалыс", "Шығарылды"]

# Семестр күйлерінің рұқсат етілген ауысулары
SEMESTER_FLOW = {
    "open": (SEM_PLANNED, SEM_OPEN),
    "close": (SEM_OPEN, SEM_CLOSED),
    "reopen": (SEM_CLOSED, SEM_OPEN),
    "finish": (SEM_FORMED, SEM_FINISHED),
}
# Каталог позициясының ауысулары: action -> (рұқсат етілген бастапқы күйлер, жаңа күй)
CATALOG_FLOW = {
    "submit": ((CAT_DRAFT, CAT_REJECTED), CAT_REVIEW),
    "approve": ((CAT_REVIEW,), CAT_APPROVED),
    "reject": ((CAT_REVIEW,), CAT_REJECTED),
    "to_draft": ((CAT_REVIEW, CAT_APPROVED), CAT_DRAFT),
}


class BusinessError(Exception):
    """Бизнес-ереже бұзылғанда шығарылатын қате."""


# ---------------------------------------------------------------- тексерулер
EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
CODE_RE = re.compile(r"^[A-ZА-ЯӘҒҚҢӨҰҮҺІ0-9][A-ZА-ЯӘҒҚҢӨҰҮҺІ0-9\-_.]{1,19}$", re.I)
YEAR_RE = re.compile(r"^(20\d\d)-(20\d\d)$")


def check_email(value):
    if value and not EMAIL_RE.match(value):
        raise BusinessError("Электрондық пошта форматы қате (мысалы: name@univ.kz)")


def check_code(value, label="Код"):
    if not CODE_RE.match(value or ""):
        raise BusinessError(f"{label}: 2–20 таңба, әріп/сан/«-» ғана рұқсат етіледі")


def check_academic_year(value):
    m = YEAR_RE.match(value or "")
    if not m or int(m.group(2)) - int(m.group(1)) != 1:
        raise BusinessError("Оқу жылы «2026-2027» форматында болуы керек")


def parse_date(value, label):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise BusinessError(f"{label}: күн форматы қате (ЖЖЖЖ-АА-КК)")


def log(db, user_id, action, entity, entity_id=None, details=None):
    db.execute("INSERT INTO audit_log(user_id, action, entity, entity_id, details) VALUES (?,?,?,?,?)",
               (user_id, action, entity, entity_id, details))


# ------------------------------------------------- БП-1: каталогты бекіту
def change_catalog_status(db, item_id, action, user_id, note=None):
    item = db.execute("SELECT ci.*, s.status AS sem_status FROM catalog_items ci "
                      "JOIN semesters s ON s.id = ci.semester_id WHERE ci.id=?", (item_id,)).fetchone()
    if not item:
        raise BusinessError("Каталог позициясы табылмады")
    if action not in CATALOG_FLOW:
        raise BusinessError("Белгісіз әрекет")
    allowed, new_status = CATALOG_FLOW[action]
    if item["status"] not in allowed:
        raise BusinessError(f"«{item['status']}» күйіндегі позицияға бұл әрекет қолданылмайды")
    if item["sem_status"] in (SEM_FORMED, SEM_FINISHED):
        raise BusinessError("Семестр бойынша ағындар қалыптастырылған, каталогты өзгертуге болмайды")
    if action == "submit":
        n = db.execute("SELECT COUNT(*) FROM catalog_programs WHERE catalog_item_id=?", (item_id,)).fetchone()[0]
        if n == 0:
            raise BusinessError("Келісуге жіберу үшін кемінде бір білім беру бағдарламасын таңдаңыз")
    if action == "reject" and not (note or "").strip():
        raise BusinessError("Қабылдамау себебін көрсетіңіз")
    if action == "to_draft" and item["status"] == CAT_APPROVED:
        n = db.execute("SELECT COUNT(*) FROM applications WHERE catalog_item_id=? AND status IN (?,?)",
                       (item_id, APP_SENT, APP_CONFIRMED)).fetchone()[0]
        if n:
            raise BusinessError("Бұл пәнге студенттер өтінім берген, жобаға қайтаруға болмайды")
    db.execute("UPDATE catalog_items SET status=?, note=COALESCE(?, note), approved_by=? WHERE id=?",
               (new_status, note or None, user_id if action == "approve" else item["approved_by"], item_id))
    log(db, user_id, f"Каталог: {item['status']} → {new_status}", "catalog_items", item_id, note)
    return new_status


# ------------------------------------------------- БП-2: тіркеу науқаны
def change_semester_status(db, semester_id, action, user_id):
    sem = db.execute("SELECT * FROM semesters WHERE id=?", (semester_id,)).fetchone()
    if not sem:
        raise BusinessError("Семестр табылмады")
    if action not in SEMESTER_FLOW:
        raise BusinessError("Белгісіз әрекет")
    src, dst = SEMESTER_FLOW[action]
    if sem["status"] != src:
        raise BusinessError(f"Семестр «{sem['status']}» күйінде, бұл әрекет мүмкін емес")
    if action == "open":
        other = db.execute("SELECT COUNT(*) FROM semesters WHERE status=? AND id<>?",
                           (SEM_OPEN, semester_id)).fetchone()[0]
        if other:
            raise BusinessError("Басқа семестрде тіркеу ашық тұр. Бір уақытта тек бір науқан жүреді")
        n = db.execute("SELECT COUNT(*) FROM catalog_items WHERE semester_id=? AND status=? AND is_archived=0",
                       (semester_id, CAT_APPROVED)).fetchone()[0]
        if n == 0:
            raise BusinessError("Каталогта бекітілген пән жоқ, тіркеуді ашуға болмайды")
    db.execute("UPDATE semesters SET status=? WHERE id=?", (dst, semester_id))
    log(db, user_id, f"Семестр: {src} → {dst}", "semesters", semester_id)
    return dst


# ------------------------------------------------- БП-3: студенттің таңдауы
def available_items(db, student_id):
    """Студент таңдай алатын бекітілген пәндер (курсы мен ББ сәйкес)."""
    return db.execute(
        """SELECT ci.id, d.code, d.name, d.credits, d.language, d.description, dep.name AS department,
                  t.full_name AS teacher, ci.min_students, ci.max_students, s.academic_year, s.term,
                  (SELECT COUNT(*) FROM applications a WHERE a.catalog_item_id=ci.id
                     AND a.status IN ('Жіберілді','Расталды')) AS apps
           FROM catalog_items ci
           JOIN semesters s ON s.id=ci.semester_id
           JOIN disciplines d ON d.id=ci.discipline_id
           JOIN departments dep ON dep.id=d.department_id
           LEFT JOIN teachers t ON t.id=ci.teacher_id
           JOIN students st ON st.id=?
           JOIN groups g ON g.id=st.group_id
           WHERE ci.status=? AND ci.is_archived=0 AND s.status=? AND ci.course=g.course
             AND EXISTS (SELECT 1 FROM catalog_programs cp WHERE cp.catalog_item_id=ci.id
                         AND cp.program_id=g.program_id)
           ORDER BY d.name""", (student_id, CAT_APPROVED, SEM_OPEN)).fetchall()


def submit_application(db, student_id, item_id, priority, user_id, today=None):
    today = today or date.today()
    st = db.execute("SELECT s.*, g.course, g.program_id FROM students s JOIN groups g ON g.id=s.group_id "
                    "WHERE s.id=?", (student_id,)).fetchone()
    if not st or st["is_archived"]:
        raise BusinessError("Студент табылмады")
    if st["status"] != "Оқиды":
        raise BusinessError(f"Студент мәртебесі «{st['status']}», таңдау жасауға болмайды")
    item = db.execute("SELECT ci.*, s.status AS sem_status, s.reg_start, s.reg_end, s.max_choices, "
                      "d.name AS dname FROM catalog_items ci JOIN semesters s ON s.id=ci.semester_id "
                      "JOIN disciplines d ON d.id=ci.discipline_id WHERE ci.id=?", (item_id,)).fetchone()
    if not item or item["is_archived"] or item["status"] != CAT_APPROVED:
        raise BusinessError("Пән каталогта бекітілмеген")
    if item["sem_status"] != SEM_OPEN:
        raise BusinessError("Бұл семестр үшін тіркеу ашық емес")
    if not (parse_date(item["reg_start"], "Басталуы") <= today <= parse_date(item["reg_end"], "Аяқталуы")):
        raise BusinessError(f"Тіркеу мерзімі: {item['reg_start']} – {item['reg_end']}")
    if item["course"] != st["course"]:
        raise BusinessError("Пән басқа курсқа арналған")
    ok = db.execute("SELECT 1 FROM catalog_programs WHERE catalog_item_id=? AND program_id=?",
                    (item_id, st["program_id"])).fetchone()
    if not ok:
        raise BusinessError("Пән сіздің білім беру бағдарламаңызға ұсынылмаған")
    try:
        priority = int(priority)
    except (TypeError, ValueError):
        raise BusinessError("Басымдық сан болуы керек")
    if not 1 <= priority <= item["max_choices"]:
        raise BusinessError(f"Басымдық 1…{item['max_choices']} аралығында болуы керек")
    mine = db.execute(
        f"""SELECT a.id, a.catalog_item_id, a.priority, a.status FROM applications a
            JOIN catalog_items ci ON ci.id=a.catalog_item_id
            WHERE a.student_id=? AND ci.semester_id=? AND a.status IN ({','.join('?'*len(ACTIVE_APP))})""",
        (student_id, item["semester_id"], *ACTIVE_APP)).fetchall()
    if any(a["catalog_item_id"] == item_id for a in mine):
        raise BusinessError("Бұл пәнге өтінім бұрын берілген")
    if len(mine) >= item["max_choices"]:
        raise BusinessError(f"Бір семестрде ең көбі {item['max_choices']} пән таңдауға болады")
    if any(a["priority"] == priority for a in mine):
        raise BusinessError(f"{priority}-басымдық бұрын басқа пәнге берілген")
    missing = db.execute(
        """SELECT d.name FROM prerequisites p JOIN disciplines d ON d.id=p.required_discipline_id
           WHERE p.discipline_id=? AND p.required_discipline_id NOT IN
                 (SELECT discipline_id FROM completed_disciplines WHERE student_id=?)""",
        (item["discipline_id"], student_id)).fetchall()
    if missing:
        raise BusinessError("Пререквизит меңгерілмеген: " + ", ".join(r["name"] for r in missing))
    old = db.execute("SELECT id FROM applications WHERE student_id=? AND catalog_item_id=?",
                     (student_id, item_id)).fetchone()
    if old:  # бұрын қайтарып алынған/қабылданбаған өтінімді қайта жіберу
        db.execute("UPDATE applications SET status=?, priority=?, created_at=datetime('now','localtime'), "
                   "decided_at=NULL, decided_by=NULL, comment=NULL WHERE id=?", (APP_SENT, priority, old["id"]))
        app_id = old["id"]
    else:
        app_id = db.execute("INSERT INTO applications(student_id, catalog_item_id, priority) VALUES (?,?,?)",
                            (student_id, item_id, priority)).lastrowid
    log(db, user_id, "Өтінім жіберілді", "applications", app_id, item["dname"])
    return app_id


def withdraw_application(db, app_id, student_id, user_id):
    a = db.execute("SELECT a.*, s.status AS sem_status FROM applications a JOIN catalog_items ci "
                   "ON ci.id=a.catalog_item_id JOIN semesters s ON s.id=ci.semester_id WHERE a.id=?",
                   (app_id,)).fetchone()
    if not a or a["student_id"] != student_id:
        raise BusinessError("Өтінім табылмады")
    if a["sem_status"] != SEM_OPEN or a["status"] not in (APP_SENT, APP_CONFIRMED):
        raise BusinessError("Өтінімді тек тіркеу ашық кезде қайтарып алуға болады")
    db.execute("UPDATE applications SET status=? WHERE id=?", (APP_WITHDRAWN, app_id))
    log(db, user_id, "Өтінім қайтарып алынды", "applications", app_id)


def decide_application(db, app_id, decision, user_id, comment=None):
    a = db.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone()
    if not a:
        raise BusinessError("Өтінім табылмады")
    if a["status"] != APP_SENT:
        raise BusinessError(f"Өтінім «{a['status']}» күйінде, шешім қабылдау мүмкін емес")
    if decision == "confirm":
        new = APP_CONFIRMED
    elif decision == "reject":
        if not (comment or "").strip():
            raise BusinessError("Қабылдамау себебін жазыңыз")
        new = APP_REJECTED
    else:
        raise BusinessError("Белгісіз шешім")
    db.execute("UPDATE applications SET status=?, comment=?, decided_at=datetime('now','localtime'), "
               "decided_by=? WHERE id=?", (new, comment, user_id, app_id))
    log(db, user_id, f"Өтінім: {new}", "applications", app_id, comment)
    return new


def confirm_all(db, semester_id, user_id):
    ids = [r[0] for r in db.execute(
        "SELECT a.id FROM applications a JOIN catalog_items ci ON ci.id=a.catalog_item_id "
        "WHERE ci.semester_id=? AND a.status=?", (semester_id, APP_SENT))]
    for i in ids:
        decide_application(db, i, "confirm", user_id)
    return len(ids)


# ------------------------------------------------- БП-4: ағындарды қалыптастыру
def form_streams(db, semester_id, user_id):
    sem = db.execute("SELECT * FROM semesters WHERE id=?", (semester_id,)).fetchone()
    if not sem:
        raise BusinessError("Семестр табылмады")
    if sem["status"] != SEM_CLOSED:
        raise BusinessError("Ағындарды тек тіркеу жабылғаннан кейін қалыптастыруға болады")
    pending = db.execute("SELECT COUNT(*) FROM applications a JOIN catalog_items ci ON ci.id=a.catalog_item_id "
                         "WHERE ci.semester_id=? AND a.status=?", (semester_id, APP_SENT)).fetchone()[0]
    if pending:
        raise BusinessError(f"{pending} өтінім әлі қаралмаған. Алдымен оларды растаңыз немесе қабылдамаңыз")
    result = {"formed": 0, "cancelled": 0, "streams": 0, "students": 0}
    items = db.execute("SELECT ci.*, d.code FROM catalog_items ci JOIN disciplines d ON d.id=ci.discipline_id "
                       "WHERE ci.semester_id=? AND ci.status=? AND ci.is_archived=0",
                       (semester_id, CAT_APPROVED)).fetchall()
    for it in items:
        apps = db.execute(
            "SELECT a.id, a.student_id FROM applications a JOIN students s ON s.id=a.student_id "
            "WHERE a.catalog_item_id=? AND a.status=? ORDER BY a.priority, s.gpa DESC, a.created_at",
            (it["id"], APP_CONFIRMED)).fetchall()
        if len(apps) < it["min_students"]:
            db.execute("UPDATE catalog_items SET status=?, note=? WHERE id=?",
                       (CAT_CANCELLED, f"Өтінім саны {len(apps)} < минимум {it['min_students']}", it["id"]))
            db.execute("UPDATE applications SET status=?, decided_at=datetime('now','localtime') "
                       "WHERE catalog_item_id=? AND status=?", (APP_NOT_OPENED, it["id"], APP_CONFIRMED))
            result["cancelled"] += 1
            continue
        k = math.ceil(len(apps) / it["max_students"])
        size = math.ceil(len(apps) / k)
        for i in range(k):
            sid = db.execute("INSERT INTO streams(catalog_item_id, name, teacher_id, capacity, status) "
                             "VALUES (?,?,?,?,?)",
                             (it["id"], f"{it['code']}-{i + 1}", it["teacher_id"], it["max_students"],
                              STR_TEACHER if it["teacher_id"] else STR_FORMED)).lastrowid
            for a in apps[i * size:(i + 1) * size]:
                db.execute("INSERT INTO stream_students(stream_id, student_id) VALUES (?,?)", (sid, a["student_id"]))
                db.execute("UPDATE applications SET status=? WHERE id=?", (APP_ENROLLED, a["id"]))
                result["students"] += 1
            result["streams"] += 1
        db.execute("UPDATE catalog_items SET status=? WHERE id=?", (CAT_FORMED, it["id"]))
        result["formed"] += 1
    db.execute("UPDATE semesters SET status=? WHERE id=?", (SEM_FORMED, semester_id))
    log(db, user_id, "Ағындар қалыптастырылды", "semesters", semester_id, str(result))
    return result


# ------------------------------------------------- БП-5: студенттерді қайта бөлу
def students_to_redistribute(db, semester_id):
    """Таңдаған пәні ашылмай, бірде-бір ағынға кірмеген студенттер."""
    return db.execute(
        """SELECT DISTINCT st.id, st.full_name, g.name AS grp, g.course, g.program_id
           FROM applications a JOIN catalog_items ci ON ci.id=a.catalog_item_id
           JOIN students st ON st.id=a.student_id JOIN groups g ON g.id=st.group_id
           WHERE ci.semester_id=? AND a.status=?
             AND st.id NOT IN (SELECT a2.student_id FROM applications a2 JOIN catalog_items c2
                               ON c2.id=a2.catalog_item_id WHERE c2.semester_id=? AND a2.status IN (?,?))
           ORDER BY st.full_name""",
        (semester_id, APP_NOT_OPENED, semester_id, APP_ENROLLED, APP_MOVED)).fetchall()


def redistribute(db, semester_id, user_id):
    sem = db.execute("SELECT status FROM semesters WHERE id=?", (semester_id,)).fetchone()
    if not sem or sem["status"] != SEM_FORMED:
        raise BusinessError("Қайта бөлу ағындар қалыптастырылғаннан кейін ғана жүргізіледі")
    moved, left = 0, 0
    for st in students_to_redistribute(db, semester_id):
        target = db.execute(
            """SELECT sr.id AS stream_id, ci.id AS item_id, sr.capacity,
                      (SELECT COUNT(*) FROM stream_students x WHERE x.stream_id=sr.id) AS cnt
               FROM streams sr JOIN catalog_items ci ON ci.id=sr.catalog_item_id
               WHERE ci.semester_id=? AND ci.status=? AND ci.course=?
                 AND EXISTS (SELECT 1 FROM catalog_programs cp WHERE cp.catalog_item_id=ci.id AND cp.program_id=?)
                 AND ci.id NOT IN (SELECT catalog_item_id FROM applications WHERE student_id=?)
                 AND NOT EXISTS (SELECT 1 FROM prerequisites p WHERE p.discipline_id=ci.discipline_id
                       AND p.required_discipline_id NOT IN
                       (SELECT discipline_id FROM completed_disciplines WHERE student_id=?))
               ORDER BY cnt * 1.0 / sr.capacity""",
            (semester_id, CAT_FORMED, st["course"], st["program_id"], st["id"], st["id"])).fetchall()
        target = next((t for t in target if t["cnt"] < t["capacity"]), None)
        if not target:
            left += 1
            continue
        app_id = db.execute("INSERT INTO applications(student_id, catalog_item_id, priority, status, comment, "
                            "decided_at, decided_by) VALUES (?,?,?,?,?,datetime('now','localtime'),?)",
                            (st["id"], target["item_id"], 10, APP_MOVED, "Автоматты түрде қайта бөлінді",
                             user_id)).lastrowid
        db.execute("INSERT INTO stream_students(stream_id, student_id) VALUES (?,?)", (target["stream_id"], st["id"]))
        log(db, user_id, "Студент қайта бөлінді", "applications", app_id, st["full_name"])
        moved += 1
    return moved, left


# ------------------------------------------------- БП-6: оқытушыны тағайындау
def assign_teacher(db, stream_id, teacher_id, user_id):
    sr = db.execute("SELECT sr.*, d.department_id FROM streams sr JOIN catalog_items ci ON ci.id=sr.catalog_item_id "
                    "JOIN disciplines d ON d.id=ci.discipline_id WHERE sr.id=?", (stream_id,)).fetchone()
    if not sr:
        raise BusinessError("Ағын табылмады")
    if sr["status"] == STR_APPROVED:
        raise BusinessError("Ағын бекітілген, оқытушыны ауыстыруға болмайды")
    t = db.execute("SELECT * FROM teachers WHERE id=? AND is_archived=0", (teacher_id,)).fetchone()
    if not t:
        raise BusinessError("Оқытушы табылмады")
    if t["department_id"] != sr["department_id"]:
        raise BusinessError("Оқытушы пәнді жүргізетін кафедраға жатпайды")
    load = db.execute("SELECT COUNT(*) FROM streams WHERE teacher_id=? AND id<>?", (teacher_id, stream_id)).fetchone()[0]
    if load >= t["max_streams"]:
        raise BusinessError(f"Оқытушының жүктемесі толық ({load}/{t['max_streams']} ағын)")
    db.execute("UPDATE streams SET teacher_id=?, status=? WHERE id=?", (teacher_id, STR_TEACHER, stream_id))
    log(db, user_id, "Оқытушы тағайындалды", "streams", stream_id, t["full_name"])


def approve_stream(db, stream_id, user_id):
    sr = db.execute("SELECT * FROM streams WHERE id=?", (stream_id,)).fetchone()
    if not sr:
        raise BusinessError("Ағын табылмады")
    if not sr["teacher_id"]:
        raise BusinessError("Алдымен оқытушыны тағайындаңыз")
    if sr["status"] == STR_APPROVED:
        raise BusinessError("Ағын бұрын бекітілген")
    db.execute("UPDATE streams SET status=? WHERE id=?", (STR_APPROVED, stream_id))
    log(db, user_id, "Ағын бекітілді", "streams", stream_id)
