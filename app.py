"""АРМ «Элективті пәндерге жауапты маман» — Flask веб-қосымшасы."""
import csv
import io
import os
import sqlite3
from functools import wraps

from flask import (Flask, Response, abort, flash, g, redirect, render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import services as sv
from services import BusinessError

BASE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
app.config.update(SECRET_KEY=os.environ.get("SECRET_KEY", "arm-electives-dev-key"),
                  DATABASE=os.environ.get("ARM_DB", os.path.join(BASE, "arm_electives.db")))

ROLE_NAMES = {"admin": "Әкімші", "manager": "Элективтерге жауапты маман",
              "teacher": "Оқытушы", "student": "Студент"}


# ================================================================ дерекқор
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(path=None):
    path = path or app.config["DATABASE"]
    con = sqlite3.connect(path)
    with open(os.path.join(BASE, "schema.sql"), encoding="utf-8") as f:
        con.executescript(f.read())
    con.close()


# ================================================================ авторизация
def current_user():
    if "uid" not in session:
        return None
    if "user" not in g:
        g.user = get_db().execute("SELECT u.*, r.code AS role FROM users u JOIN roles r ON r.id=u.role_id "
                                  "WHERE u.id=? AND u.is_active=1", (session["uid"],)).fetchone()
    return g.user


def login_required(*roles):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            u = current_user()
            if not u:
                return redirect(url_for("login", next=request.path))
            if roles and u["role"] not in roles:
                abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


@app.context_processor
def inject():
    return {"me": current_user(), "ROLE_NAMES": ROLE_NAMES, "ENTITIES": ENTITIES}


@app.template_filter("badge")
def badge(status):
    colors = {"Бекітілді": "green", "Расталды": "green", "Ағынға қосылды": "green", "Ағын құрылды": "green",
              "Тіркеу ашық": "green", "Оқиды": "green", "Ағындар қалыптастырылды": "green",
              "Келісуде": "amber", "Жіберілді": "amber", "Тіркеу жабық": "amber", "Оқытушы тағайындалды": "blue",
              "Қайта бөлінді": "blue", "Қалыптастырылды": "blue", "Жоспарланған": "gray", "Жоба": "gray",
              "Аяқталды": "gray", "Қайтарып алынды": "gray", "Академиялық демалыс": "amber"}
    return colors.get(status, "red")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        u = get_db().execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if not username or not request.form.get("password"):
            flash("Логин мен құпиясөзді енгізіңіз", "error")
        elif not u or not check_password_hash(u["password_hash"], request.form["password"]):
            flash("Логин немесе құпиясөз қате", "error")
        elif not u["is_active"]:
            flash("Есептік жазба бұғатталған. Әкімшіге хабарласыңыз", "error")
        else:
            session.clear()
            session["uid"] = u["id"]
            sv.log(get_db(), u["id"], "Жүйеге кірді", "users", u["id"])
            get_db().commit()
            return redirect(request.args.get("next") or url_for("dashboard"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ================================================================ басты бет
@app.route("/")
@login_required()
def dashboard():
    db, u = get_db(), current_user()
    if u["role"] == "student":
        return redirect(url_for("choose"))
    if u["role"] == "teacher":
        return redirect(url_for("streams"))
    sem = db.execute("SELECT * FROM semesters WHERE is_archived=0 ORDER BY CASE status WHEN 'Тіркеу ашық' THEN 0 "
                     "WHEN 'Тіркеу жабық' THEN 1 ELSE 2 END, academic_year DESC, term DESC LIMIT 1").fetchone()
    sid = sem["id"] if sem else 0
    q = lambda sql, *p: db.execute(sql, p).fetchone()[0]
    kpi = {
        "catalog": q("SELECT COUNT(*) FROM catalog_items WHERE semester_id=? AND is_archived=0", sid),
        "approved": q("SELECT COUNT(*) FROM catalog_items WHERE semester_id=? AND status IN ('Бекітілді','Ағын құрылды')", sid),
        "review": q("SELECT COUNT(*) FROM catalog_items WHERE semester_id=? AND status='Келісуде'", sid),
        "apps": q("SELECT COUNT(*) FROM applications a JOIN catalog_items c ON c.id=a.catalog_item_id "
                  "WHERE c.semester_id=? AND a.status NOT IN ('Қайтарып алынды')", sid),
        "pending": q("SELECT COUNT(*) FROM applications a JOIN catalog_items c ON c.id=a.catalog_item_id "
                     "WHERE c.semester_id=? AND a.status='Жіберілді'", sid),
        "students": q("SELECT COUNT(*) FROM students WHERE is_archived=0 AND status='Оқиды'"),
        "chosen": q("SELECT COUNT(DISTINCT a.student_id) FROM applications a JOIN catalog_items c ON c.id=a.catalog_item_id "
                    "WHERE c.semester_id=? AND a.status NOT IN ('Қайтарып алынды','Қабылданбады')", sid),
        "streams": q("SELECT COUNT(*) FROM streams s JOIN catalog_items c ON c.id=s.catalog_item_id WHERE c.semester_id=?", sid),
    }
    top = db.execute("""SELECT d.name, COUNT(a.id) AS n, ci.max_students, ci.min_students FROM catalog_items ci
                        JOIN disciplines d ON d.id=ci.discipline_id
                        LEFT JOIN applications a ON a.catalog_item_id=ci.id AND a.status NOT IN ('Қайтарып алынды','Қабылданбады')
                        WHERE ci.semester_id=? AND ci.status NOT IN ('Жоба','Қабылданбады','Келісуде')
                        GROUP BY ci.id ORDER BY n DESC LIMIT 8""", (sid,)).fetchall()
    recent = db.execute("SELECT l.*, u.full_name FROM audit_log l LEFT JOIN users u ON u.id=l.user_id "
                        "ORDER BY l.id DESC LIMIT 7").fetchall()
    return render_template("dashboard.html", sem=sem, kpi=kpi, top=top, recent=recent,
                           maxn=max([r["n"] for r in top] + [1]))


# ================================================================ анықтамалықтар (жалпы CRUD)
def opts(sql):
    return lambda db: [(r[0], r[1]) for r in db.execute(sql)]


def fixed(values):
    return lambda db: [(v, v) for v in values]


DEP_OPTS = opts("SELECT id, name FROM departments WHERE is_archived=0 ORDER BY name")
PROG_OPTS = opts("SELECT id, code || ' ' || name FROM programs WHERE is_archived=0 ORDER BY code")
GROUP_OPTS = opts("SELECT id, name FROM groups WHERE is_archived=0 ORDER BY name")

# field: (name, label, type, required, options)
ENTITIES = {
    "departments": dict(
        title="Кафедралар", single="кафедра", roles_edit=("admin",), roles_view=("admin", "manager"),
        fields=[("code", "Коды", "code", True, None), ("name", "Атауы", "text", True, None),
                ("head", "Кафедра меңгерушісі", "text", False, None), ("phone", "Телефон", "text", False, None)],
        select="SELECT d.*, (SELECT COUNT(*) FROM teachers t WHERE t.department_id=d.id AND t.is_archived=0) AS teachers_n "
               "FROM departments d",
        columns=[("code", "Коды"), ("name", "Атауы"), ("head", "Меңгеруші"), ("phone", "Телефон"),
                 ("teachers_n", "Оқытушылар")],
        search=["d.code", "d.name", "d.head"], filters=[], alias="d"),
    "programs": dict(
        title="Білім беру бағдарламалары", single="бағдарлама", roles_edit=("admin",), roles_view=("admin", "manager"),
        fields=[("code", "Шифры", "code", True, None), ("name", "Атауы", "text", True, None),
                ("level", "Деңгейі", "select", True, fixed(["Бакалавриат", "Магистратура", "Докторантура"])),
                ("department_id", "Кафедра", "select", True, DEP_OPTS)],
        select="SELECT p.*, d.name AS department FROM programs p JOIN departments d ON d.id=p.department_id",
        columns=[("code", "Шифры"), ("name", "Атауы"), ("level", "Деңгейі"), ("department", "Кафедра")],
        search=["p.code", "p.name"], filters=[("department_id", "Кафедра", "p.department_id", DEP_OPTS)], alias="p"),
    "groups": dict(
        title="Академиялық топтар", single="топ", roles_edit=("admin",), roles_view=("admin", "manager"),
        fields=[("name", "Топ атауы", "code", True, None), ("program_id", "Білім беру бағдарламасы", "select", True, PROG_OPTS),
                ("course", "Курс", "int", True, fixed([1, 2, 3, 4])), ("admission_year", "Түскен жылы", "int", True, None)],
        select="SELECT gr.*, p.code AS program, (SELECT COUNT(*) FROM students s WHERE s.group_id=gr.id AND s.is_archived=0) AS n "
               "FROM groups gr JOIN programs p ON p.id=gr.program_id",
        columns=[("name", "Топ"), ("program", "ББ"), ("course", "Курс"), ("admission_year", "Түскен жылы"), ("n", "Студенттер")],
        search=["gr.name", "p.code"], filters=[("program_id", "ББ", "gr.program_id", PROG_OPTS),
                                              ("course", "Курс", "gr.course", fixed([1, 2, 3, 4]))], alias="gr"),
    "students": dict(
        title="Студенттер", single="студент", roles_edit=("admin",), roles_view=("admin", "manager"),
        fields=[("student_code", "Сынақ кітапшасы №", "code", True, None), ("full_name", "Аты-жөні", "text", True, None),
                ("group_id", "Топ", "select", True, GROUP_OPTS), ("email", "E-mail", "email", False, None),
                ("gpa", "GPA", "float", False, None), ("status", "Мәртебесі", "select", True, fixed(sv.STUDENT_STATUSES))],
        select="SELECT s.*, gr.name AS grp, gr.course FROM students s JOIN groups gr ON gr.id=s.group_id",
        columns=[("student_code", "№"), ("full_name", "Аты-жөні"), ("grp", "Топ"), ("course", "Курс"),
                 ("gpa", "GPA"), ("status", "Мәртебесі")],
        search=["s.full_name", "s.student_code", "s.email"],
        filters=[("group_id", "Топ", "s.group_id", GROUP_OPTS), ("status", "Мәртебесі", "s.status", fixed(sv.STUDENT_STATUSES))],
        alias="s", badge="status"),
    "teachers": dict(
        title="Оқытушылар", single="оқытушы", roles_edit=("admin",), roles_view=("admin", "manager"),
        fields=[("full_name", "Аты-жөні", "text", True, None), ("department_id", "Кафедра", "select", True, DEP_OPTS),
                ("position", "Лауазымы", "select", False, fixed(["аға оқытушы", "оқытушы", "қауымдастырылған профессор", "профессор"])),
                ("degree", "Ғылыми дәрежесі", "text", False, None), ("email", "E-mail", "email", False, None),
                ("max_streams", "Макс. ағын саны", "int", True, None)],
        select="SELECT t.*, d.name AS department, (SELECT COUNT(*) FROM streams x WHERE x.teacher_id=t.id) AS load "
               "FROM teachers t JOIN departments d ON d.id=t.department_id",
        columns=[("full_name", "Аты-жөні"), ("department", "Кафедра"), ("position", "Лауазымы"), ("degree", "Дәрежесі"),
                 ("load", "Ағындар"), ("max_streams", "Макс.")],
        search=["t.full_name", "t.email"], filters=[("department_id", "Кафедра", "t.department_id", DEP_OPTS)], alias="t"),
    "disciplines": dict(
        title="Элективті пәндер анықтамалығы", single="пән", roles_edit=("admin", "manager"),
        roles_view=("admin", "manager", "teacher"),
        fields=[("code", "Пән коды", "code", True, None), ("name", "Атауы", "text", True, None),
                ("credits", "Кредит (ECTS)", "int", True, None), ("department_id", "Кафедра", "select", True, DEP_OPTS),
                ("language", "Оқыту тілі", "select", True, fixed(["қазақ", "орыс", "ағылшын"])),
                ("description", "Сипаттамасы", "textarea", False, None)],
        select="SELECT di.*, d.name AS department FROM disciplines di JOIN departments d ON d.id=di.department_id",
        columns=[("code", "Коды"), ("name", "Атауы"), ("credits", "Кредит"), ("language", "Тілі"), ("department", "Кафедра")],
        search=["di.code", "di.name", "di.description"],
        filters=[("department_id", "Кафедра", "di.department_id", DEP_OPTS),
                 ("language", "Тілі", "di.language", fixed(["қазақ", "орыс", "ағылшын"]))], alias="di"),
    "semesters": dict(
        title="Семестрлер және тіркеу науқаны", single="семестр", roles_edit=("admin", "manager"),
        roles_view=("admin", "manager"),
        fields=[("academic_year", "Оқу жылы", "year", True, None), ("term", "Семестр", "int", True, fixed([1, 2])),
                ("reg_start", "Тіркеу басталуы", "date", True, None), ("reg_end", "Тіркеу аяқталуы", "date", True, None),
                ("max_choices", "Студентке макс. таңдау", "int", True, None)],
        select="SELECT sm.*, (SELECT COUNT(*) FROM catalog_items c WHERE c.semester_id=sm.id) AS items FROM semesters sm",
        columns=[("academic_year", "Оқу жылы"), ("term", "Семестр"), ("reg_start", "Басталуы"), ("reg_end", "Аяқталуы"),
                 ("max_choices", "Макс. таңдау"), ("items", "Каталогта"), ("status", "Күйі")],
        search=["sm.academic_year"], filters=[("status", "Күйі", "sm.status", fixed(sv.SEMESTER_STATUSES))],
        alias="sm", badge="status"),
}


def validate_form(ent, form, db):
    data = {}
    for name, label, typ, req, _o in ent["fields"]:
        v = (form.get(name) or "").strip()
        if req and v == "":
            raise BusinessError(f"«{label}» өрісі міндетті")
        if v == "":
            data[name] = None
            continue
        if typ == "int" or (typ == "select" and name.endswith("_id")):
            try:
                v = int(v)
            except ValueError:
                raise BusinessError(f"«{label}» бүтін сан болуы керек")
        elif typ == "float":
            try:
                v = float(v.replace(",", "."))
            except ValueError:
                raise BusinessError(f"«{label}» сан болуы керек")
        elif typ == "email":
            sv.check_email(v)
        elif typ == "code":
            sv.check_code(v, label)
        elif typ == "date":
            sv.parse_date(v, label)
        elif typ == "year":
            sv.check_academic_year(v)
        elif typ == "text" and len(v) < 2:
            raise BusinessError(f"«{label}» тым қысқа")
        data[name] = v
    # өріс аралық ережелер
    if data.get("gpa") is not None and not 0 <= data["gpa"] <= 4:
        raise BusinessError("GPA 0 мен 4 аралығында болуы керек")
    if "credits" in data and not 1 <= (data["credits"] or 0) <= 15:
        raise BusinessError("Кредит саны 1…15 аралығында болуы керек")
    if "admission_year" in data and not 2015 <= (data["admission_year"] or 0) <= 2030:
        raise BusinessError("Түскен жылы 2015…2030 аралығында болуы керек")
    if "max_streams" in data and not 1 <= (data["max_streams"] or 0) <= 20:
        raise BusinessError("Макс. ағын саны 1…20 аралығында")
    if "max_choices" in data and not 1 <= (data["max_choices"] or 0) <= 10:
        raise BusinessError("Макс. таңдау саны 1…10 аралығында")
    if data.get("reg_start") and data.get("reg_end") and data["reg_end"] < data["reg_start"]:
        raise BusinessError("Тіркеудің аяқталу күні басталу күнінен кейін болуы керек")
    return data


def list_query(db, sql, alias, search_cols, filters, sortable, default_sort, extra_where=None, extra_params=()):
    """Іздеу, сүзгілеу және сұрыптау параметрлерін SQL сұранысқа қосады."""
    where, params = [], list(extra_params)
    if extra_where:
        where.append(extra_where)
    if alias and request.args.get("archived") != "1":
        where.append(f"{alias}.is_archived=0")
    q = request.args.get("q", "").strip()
    if q:
        where.append("(" + " OR ".join(f"{c} LIKE ?" for c in search_cols) + ")")
        params += [f"%{q}%"] * len(search_cols)
    for param, _l, col, _o in filters:
        v = request.args.get(param)
        if v:
            where.append(f"{col}=?")
            params.append(v)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sort = request.args.get("sort", default_sort)
    desc = sort.startswith("-")
    col = sort.lstrip("-")
    if col not in sortable:
        col, desc = default_sort.lstrip("-"), default_sort.startswith("-")
    return db.execute(f"SELECT * FROM ({sql}) ORDER BY {col} COLLATE NOCASE {'DESC' if desc else 'ASC'}",
                      params).fetchall()


def check_role(roles):
    if current_user()["role"] not in roles:
        abort(403)


@app.route("/ref/<entity>")
@login_required()
def entity_list(entity):
    ent = ENTITIES.get(entity) or abort(404)
    check_role(ent["roles_view"])
    db = get_db()
    rows = list_query(db, ent["select"], ent["alias"], ent["search"], ent["filters"],
                      [c for c, _ in ent["columns"]], ent["columns"][0][0])
    filters = [(p, l, o(db)) for p, l, _c, o in ent["filters"]]
    return render_template("entity_list.html", ent=ent, entity=entity, rows=rows, filters=filters,
                           can_edit=current_user()["role"] in ent["roles_edit"])


@app.route("/ref/<entity>/new", methods=["GET", "POST"])
@app.route("/ref/<entity>/<int:rid>/edit", methods=["GET", "POST"])
@login_required()
def entity_form(entity, rid=None):
    ent = ENTITIES.get(entity) or abort(404)
    check_role(ent["roles_edit"])
    db = get_db()
    row = db.execute(f"SELECT * FROM {entity} WHERE id=?", (rid,)).fetchone() if rid else None
    if rid and not row:
        abort(404)
    values = dict(row) if row else {}
    if request.method == "POST":
        values = request.form.to_dict()
        try:
            data = validate_form(ent, request.form, db)
            cols = list(data)
            if rid:
                db.execute(f"UPDATE {entity} SET {', '.join(c + '=?' for c in cols)} WHERE id=?",
                           [data[c] for c in cols] + [rid])
                sv.log(db, current_user()["id"], "Өзгертілді", entity, rid)
            else:
                rid = db.execute(f"INSERT INTO {entity}({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                                 [data[c] for c in cols]).lastrowid
                sv.log(db, current_user()["id"], "Қосылды", entity, rid)
            db.commit()
            flash("Деректер сақталды", "success")
            return redirect(url_for("entity_list", entity=entity))
        except BusinessError as e:
            flash(str(e), "error")
        except sqlite3.IntegrityError as e:
            db.rollback()
            flash("Мұндай жазба бар немесе деректер шектеулерге сәйкес емес" if "UNIQUE" in str(e)
                  else f"Деректер тұтастығы бұзылды: {e}", "error")
    fields = [(n, l, t, r, o(db) if o else None) for n, l, t, r, o in ent["fields"]]
    return render_template("entity_form.html", ent=ent, entity=entity, fields=fields, values=values, rid=rid)


@app.route("/ref/<entity>/<int:rid>/archive", methods=["POST"])
@login_required()
def entity_archive(entity, rid):
    ent = ENTITIES.get(entity) or abort(404)
    check_role(ent["roles_edit"])
    db = get_db()
    row = db.execute(f"SELECT is_archived FROM {entity} WHERE id=?", (rid,)).fetchone() or abort(404)
    new = 0 if row["is_archived"] else 1
    db.execute(f"UPDATE {entity} SET is_archived=? WHERE id=?", (new, rid))
    sv.log(db, current_user()["id"], "Мұрағатқа жіберілді" if new else "Мұрағаттан қалпына келтірілді", entity, rid)
    db.commit()
    flash("Жазба мұрағатқа жіберілді" if new else "Жазба қалпына келтірілді", "success")
    return redirect(request.referrer or url_for("entity_list", entity=entity))


@app.route("/semesters/<int:sid>/<action>", methods=["POST"])
@login_required("admin", "manager")
def semester_action(sid, action):
    db = get_db()
    try:
        if action == "form":
            r = sv.form_streams(db, sid, current_user()["id"])
            msg = (f"Ағындар қалыптастырылды: {r['formed']} пән ашылды, {r['cancelled']} пән ашылмады, "
                   f"{r['streams']} ағын, {r['students']} студент")
        elif action == "redistribute":
            moved, left = sv.redistribute(db, sid, current_user()["id"])
            msg = f"Қайта бөлінді: {moved} студент. Орын табылмады: {left}"
        elif action == "confirm_all":
            msg = f"Расталған өтінімдер: {sv.confirm_all(db, sid, current_user()['id'])}"
        else:
            msg = "Жаңа күй: " + sv.change_semester_status(db, sid, action, current_user()["id"])
        db.commit()
        flash(msg, "success")
    except BusinessError as e:
        db.rollback()
        flash(str(e), "error")
    return redirect(request.referrer or url_for("entity_list", entity="semesters"))


# ================================================================ каталог
CAT_SQL = """SELECT ci.*, d.code, d.name, d.credits, d.language, dep.name AS department, t.full_name AS teacher,
                    sm.academic_year || ' / ' || sm.term AS semester, sm.status AS sem_status,
                    (SELECT COUNT(*) FROM applications a WHERE a.catalog_item_id=ci.id
                       AND a.status NOT IN ('Қайтарып алынды','Қабылданбады')) AS apps,
                    (SELECT GROUP_CONCAT(p.code, ', ') FROM catalog_programs cp JOIN programs p ON p.id=cp.program_id
                       WHERE cp.catalog_item_id=ci.id) AS programs
             FROM catalog_items ci JOIN disciplines d ON d.id=ci.discipline_id
             JOIN departments dep ON dep.id=d.department_id JOIN semesters sm ON sm.id=ci.semester_id
             LEFT JOIN teachers t ON t.id=ci.teacher_id"""
SEM_OPTS = opts("SELECT id, academic_year || ' / ' || term || '-семестр' FROM semesters WHERE is_archived=0 "
                "ORDER BY academic_year DESC, term DESC")
CAT_FILTERS = [("semester_id", "Семестр", "ci.semester_id", SEM_OPTS),
               ("status", "Күйі", "ci.status", fixed(sv.CATALOG_STATUSES)),
               ("course", "Курс", "ci.course", fixed([1, 2, 3, 4])),
               ("department_id", "Кафедра", "d.department_id", DEP_OPTS)]


@app.route("/catalog")
@login_required("admin", "manager", "teacher")
def catalog():
    db, u = get_db(), current_user()
    rows = list_query(db, CAT_SQL, "ci", ["d.name", "d.code", "t.full_name"], CAT_FILTERS,
                      ["code", "name", "course", "credits", "apps", "status", "teacher", "semester"], "name")
    return render_template("catalog.html", rows=rows, filters=[(p, l, o(db)) for p, l, _c, o in CAT_FILTERS])


def teacher_can_edit(item):
    u = current_user()
    return u["role"] in ("admin", "manager") or (
        u["role"] == "teacher" and item["teacher_id"] == u["teacher_id"] and item["status"] in (sv.CAT_DRAFT, sv.CAT_REJECTED))


@app.route("/catalog/new", methods=["GET", "POST"])
@app.route("/catalog/<int:cid>/edit", methods=["GET", "POST"])
@login_required("admin", "manager", "teacher")
def catalog_form(cid=None):
    db, u = get_db(), current_user()
    item = db.execute("SELECT * FROM catalog_items WHERE id=?", (cid,)).fetchone() if cid else None
    if cid and (not item or not teacher_can_edit(item)):
        abort(403 if item else 404)
    values = dict(item) if item else {"min_students": 10, "max_students": 25,
                                      "teacher_id": u["teacher_id"] if u["role"] == "teacher" else None}
    progs = [r[0] for r in db.execute("SELECT program_id FROM catalog_programs WHERE catalog_item_id=?", (cid,))] if cid else []
    if request.method == "POST":
        f = request.form
        values, progs = f.to_dict(), [int(x) for x in f.getlist("programs")]
        try:
            for k, lbl in (("semester_id", "Семестр"), ("discipline_id", "Пән"), ("course", "Курс"),
                           ("min_students", "Минимум"), ("max_students", "Максимум")):
                if not f.get(k, "").strip().isdigit():
                    raise BusinessError(f"«{lbl}» өрісін дұрыс толтырыңыз")
            mn, mx = int(f["min_students"]), int(f["max_students"])
            if not 1 <= mn <= mx <= 200:
                raise BusinessError("Студенттер саны: 1 ≤ минимум ≤ максимум ≤ 200")
            teacher_id = int(f["teacher_id"]) if f.get("teacher_id") else None
            if u["role"] == "teacher":
                teacher_id = u["teacher_id"]
            sem = db.execute("SELECT status FROM semesters WHERE id=?", (f["semester_id"],)).fetchone()
            if not sem or sem["status"] in (sv.SEM_FORMED, sv.SEM_FINISHED):
                raise BusinessError("Бұл семестрдің каталогы жабық")
            if teacher_id:
                same = db.execute("SELECT 1 FROM teachers t JOIN disciplines d ON d.department_id=t.department_id "
                                  "WHERE t.id=? AND d.id=?", (teacher_id, f["discipline_id"])).fetchone()
                if not same:
                    raise BusinessError("Оқытушы пән бекітілген кафедраға жатуы керек")
            vals = (int(f["semester_id"]), int(f["discipline_id"]), int(f["course"]), teacher_id, mn, mx, f.get("note") or None)
            if cid:
                db.execute("UPDATE catalog_items SET semester_id=?, discipline_id=?, course=?, teacher_id=?, "
                           "min_students=?, max_students=?, note=? WHERE id=?", vals + (cid,))
                sv.log(db, u["id"], "Каталог өзгертілді", "catalog_items", cid)
            else:
                cid = db.execute("INSERT INTO catalog_items(semester_id, discipline_id, course, teacher_id, min_students, "
                                 "max_students, note, created_by) VALUES (?,?,?,?,?,?,?,?)", vals + (u["id"],)).lastrowid
                sv.log(db, u["id"], "Каталогқа ұсыныс қосылды", "catalog_items", cid)
            db.execute("DELETE FROM catalog_programs WHERE catalog_item_id=?", (cid,))
            for p in progs:
                db.execute("INSERT INTO catalog_programs VALUES (?,?)", (cid, p))
            db.commit()
            flash("Каталог позициясы сақталды", "success")
            return redirect(url_for("catalog_view", cid=cid))
        except BusinessError as e:
            db.rollback()
            flash(str(e), "error")
        except sqlite3.IntegrityError:
            db.rollback()
            flash("Бұл пән осы семестр мен курс үшін каталогта бар", "error")
    disc_sql = "SELECT id, code || ' — ' || name FROM disciplines WHERE is_archived=0"
    disc_args = ()
    if u["role"] == "teacher":
        disc_sql += " AND department_id=(SELECT department_id FROM teachers WHERE id=?)"
        disc_args = (u["teacher_id"],)
    return render_template(
        "catalog_form.html", values=values, progs=progs, cid=cid,
        semesters=db.execute("SELECT id, academic_year || ' / ' || term || '-семестр' AS t FROM semesters "
                             "WHERE status IN ('Жоспарланған','Тіркеу ашық','Тіркеу жабық') AND is_archived=0").fetchall(),
        disciplines=db.execute(disc_sql + " ORDER BY name", disc_args).fetchall(),
        teachers=db.execute("SELECT t.id, t.full_name || ' (' || d.code || ')' AS t FROM teachers t "
                            "JOIN departments d ON d.id=t.department_id WHERE t.is_archived=0 ORDER BY t.full_name").fetchall(),
        programs=db.execute("SELECT id, code, name FROM programs WHERE is_archived=0 ORDER BY code").fetchall())


@app.route("/catalog/<int:cid>")
@login_required("admin", "manager", "teacher")
def catalog_view(cid):
    db = get_db()
    item = db.execute(CAT_SQL + " WHERE ci.id=?", (cid,)).fetchone() or abort(404)
    apps = db.execute("""SELECT a.*, s.full_name, s.student_code, s.gpa, g.name AS grp FROM applications a
                         JOIN students s ON s.id=a.student_id JOIN groups g ON g.id=s.group_id
                         WHERE a.catalog_item_id=? ORDER BY a.priority, s.gpa DESC""", (cid,)).fetchall()
    streams_ = db.execute("SELECT sr.*, t.full_name AS teacher, (SELECT COUNT(*) FROM stream_students x "
                          "WHERE x.stream_id=sr.id) AS n FROM streams sr LEFT JOIN teachers t ON t.id=sr.teacher_id "
                          "WHERE sr.catalog_item_id=?", (cid,)).fetchall()
    prereq = db.execute("SELECT d.code, d.name FROM prerequisites p JOIN disciplines d ON d.id=p.required_discipline_id "
                        "WHERE p.discipline_id=?", (item["discipline_id"],)).fetchall()
    return render_template("catalog_view.html", item=item, apps=apps, streams=streams_, prereq=prereq,
                           can_edit=teacher_can_edit(item))


@app.route("/catalog/<int:cid>/<action>", methods=["POST"])
@login_required("admin", "manager", "teacher")
def catalog_action(cid, action):
    db, u = get_db(), current_user()
    item = db.execute("SELECT * FROM catalog_items WHERE id=?", (cid,)).fetchone() or abort(404)
    try:
        if action == "archive":
            check_role(("admin", "manager"))
            db.execute("UPDATE catalog_items SET is_archived=1-is_archived WHERE id=?", (cid,))
            sv.log(db, u["id"], "Каталог: мұрағат", "catalog_items", cid)
        else:
            if u["role"] == "teacher" and (action != "submit" or item["teacher_id"] != u["teacher_id"]):
                abort(403)
            sv.change_catalog_status(db, cid, action, u["id"], request.form.get("note"))
        db.commit()
        flash("Каталог позициясының күйі өзгертілді", "success")
    except BusinessError as e:
        db.rollback()
        flash(str(e), "error")
    return redirect(request.referrer or url_for("catalog_view", cid=cid))


# ================================================================ студент: таңдау
def my_student_id():
    u = current_user()
    if not u["student_id"]:
        abort(403)
    return u["student_id"]


@app.route("/choose", methods=["GET", "POST"])
@login_required("student")
def choose():
    db, sid = get_db(), my_student_id()
    if request.method == "POST":
        try:
            if request.form.get("withdraw"):
                sv.withdraw_application(db, int(request.form["withdraw"]), sid, current_user()["id"])
                flash("Өтінім қайтарып алынды", "success")
            else:
                sv.submit_application(db, sid, int(request.form.get("item_id", 0)),
                                      request.form.get("priority"), current_user()["id"])
                flash("Таңдауыңыз тіркелді. Өтінім жауапты маманға жіберілді", "success")
            db.commit()
        except BusinessError as e:
            db.rollback()
            flash(str(e), "error")
        return redirect(url_for("choose"))
    student = db.execute("SELECT s.*, g.name AS grp, g.course, p.code AS program, p.name AS pname FROM students s "
                         "JOIN groups g ON g.id=s.group_id JOIN programs p ON p.id=g.program_id WHERE s.id=?",
                         (sid,)).fetchone()
    sem = db.execute("SELECT * FROM semesters WHERE status='Тіркеу ашық' LIMIT 1").fetchone()
    mine = db.execute("""SELECT a.*, d.code, d.name, d.credits, sm.academic_year || ' / ' || sm.term AS semester,
                                (SELECT sr.name FROM stream_students x JOIN streams sr ON sr.id=x.stream_id
                                 WHERE x.student_id=a.student_id AND sr.catalog_item_id=a.catalog_item_id) AS stream
                         FROM applications a JOIN catalog_items ci ON ci.id=a.catalog_item_id
                         JOIN disciplines d ON d.id=ci.discipline_id JOIN semesters sm ON sm.id=ci.semester_id
                         WHERE a.student_id=? ORDER BY sm.academic_year DESC, sm.term DESC, a.priority""", (sid,)).fetchall()
    items = sv.available_items(db, sid)
    chosen = {a["catalog_item_id"] for a in mine if a["status"] in sv.ACTIVE_APP}
    used = {a["priority"] for a in mine if a["status"] in sv.ACTIVE_APP and sem and a["semester"] ==
            f"{sem['academic_year']} / {sem['term']}"}
    return render_template("choose.html", student=student, sem=sem, items=items, mine=mine, chosen=chosen,
                           free=[p for p in range(1, (sem["max_choices"] if sem else 0) + 1) if p not in used])


# ================================================================ өтінімдер (маман)
APP_SQL = """SELECT a.*, s.full_name, s.student_code, s.gpa, g.name AS grp, d.name AS discipline, d.code,
                    sm.academic_year || ' / ' || sm.term AS semester, ci.semester_id
             FROM applications a JOIN students s ON s.id=a.student_id JOIN groups g ON g.id=s.group_id
             JOIN catalog_items ci ON ci.id=a.catalog_item_id JOIN disciplines d ON d.id=ci.discipline_id
             JOIN semesters sm ON sm.id=ci.semester_id"""
APP_FILTERS = [("semester_id", "Семестр", "ci.semester_id", SEM_OPTS),
               ("status", "Күйі", "a.status", fixed(sv.APPLICATION_STATUSES)),
               ("group_id", "Топ", "s.group_id", GROUP_OPTS)]


@app.route("/applications", methods=["GET", "POST"])
@login_required("admin", "manager")
def applications():
    db = get_db()
    if request.method == "POST":
        try:
            sv.decide_application(db, int(request.form["app_id"]), request.form["decision"],
                                  current_user()["id"], request.form.get("comment"))
            db.commit()
            flash("Шешім сақталды", "success")
        except BusinessError as e:
            db.rollback()
            flash(str(e), "error")
        return redirect(request.full_path)
    rows = list_query(db, APP_SQL, None, ["s.full_name", "s.student_code", "d.name"], APP_FILTERS,
                      ["full_name", "grp", "discipline", "priority", "gpa", "status", "created_at"], "-created_at")
    sems = db.execute("SELECT * FROM semesters WHERE status IN ('Тіркеу ашық','Тіркеу жабық') ORDER BY id").fetchall()
    return render_template("applications.html", rows=rows, sems=sems,
                           filters=[(p, l, o(db)) for p, l, _c, o in APP_FILTERS])


# ================================================================ ағындар
@app.route("/streams")
@login_required("admin", "manager", "teacher")
def streams():
    db, u = get_db(), current_user()
    sql = """SELECT sr.*, d.name AS discipline, d.code, d.credits, t.full_name AS teacher, ci.course, ci.semester_id,
                    sm.academic_year || ' / ' || sm.term AS semester,
                    (SELECT COUNT(*) FROM stream_students x WHERE x.stream_id=sr.id) AS n
             FROM streams sr JOIN catalog_items ci ON ci.id=sr.catalog_item_id JOIN disciplines d ON d.id=ci.discipline_id
             JOIN semesters sm ON sm.id=ci.semester_id LEFT JOIN teachers t ON t.id=sr.teacher_id"""
    filters = [("semester_id", "Семестр", "ci.semester_id", SEM_OPTS),
               ("status", "Күйі", "sr.status", fixed(sv.STREAM_STATUSES))]
    rows = list_query(db, sql, None, ["d.name", "sr.name", "t.full_name"], filters,
                      ["name", "discipline", "teacher", "n", "status", "course"], "name",
                      "sr.teacher_id=?" if u["role"] == "teacher" else None,
                      (u["teacher_id"],) if u["role"] == "teacher" else ())
    return render_template("streams.html", rows=rows, filters=[(p, l, o(db)) for p, l, _c, o in filters])


@app.route("/streams/<int:sid>", methods=["GET", "POST"])
@login_required("admin", "manager", "teacher")
def stream_view(sid):
    db, u = get_db(), current_user()
    sr = db.execute("""SELECT sr.*, d.name AS discipline, d.code, d.credits, d.department_id, t.full_name AS teacher,
                              ci.course, sm.academic_year || ' / ' || sm.term AS semester
                       FROM streams sr JOIN catalog_items ci ON ci.id=sr.catalog_item_id
                       JOIN disciplines d ON d.id=ci.discipline_id JOIN semesters sm ON sm.id=ci.semester_id
                       LEFT JOIN teachers t ON t.id=sr.teacher_id WHERE sr.id=?""", (sid,)).fetchone() or abort(404)
    if u["role"] == "teacher" and sr["teacher_id"] != u["teacher_id"]:
        abort(403)
    if request.method == "POST":
        check_role(("admin", "manager"))
        try:
            if request.form.get("action") == "approve":
                sv.approve_stream(db, sid, u["id"])
            else:
                sv.assign_teacher(db, sid, int(request.form.get("teacher_id") or 0), u["id"])
            db.commit()
            flash("Ағын жаңартылды", "success")
        except BusinessError as e:
            db.rollback()
            flash(str(e), "error")
        return redirect(url_for("stream_view", sid=sid))
    students = db.execute("SELECT s.*, g.name AS grp FROM stream_students x JOIN students s ON s.id=x.student_id "
                          "JOIN groups g ON g.id=s.group_id WHERE x.stream_id=? ORDER BY s.full_name", (sid,)).fetchall()
    teachers = db.execute("SELECT t.*, (SELECT COUNT(*) FROM streams x WHERE x.teacher_id=t.id) AS load FROM teachers t "
                          "WHERE t.department_id=? AND t.is_archived=0 ORDER BY t.full_name", (sr["department_id"],)).fetchall()
    return render_template("stream_view.html", sr=sr, students=students, teachers=teachers)


# ================================================================ есептер
def report_data(code, db, semester_id):
    p = (semester_id,)
    if code == "demand":
        return ("Пәндер бойынша өтінімдер саны (сұраныс талдауы)",
                ["Код", "Пән", "Кафедра", "Курс", "Мин.", "Макс.", "1-басымдық", "Барлық өтінім", "Күйі"],
                db.execute("""SELECT d.code, d.name, dep.code, ci.course, ci.min_students, ci.max_students,
                       SUM(a.priority=1 AND a.status NOT IN ('Қайтарып алынды','Қабылданбады')),
                       COUNT(CASE WHEN a.status NOT IN ('Қайтарып алынды','Қабылданбады') THEN 1 END), ci.status
                       FROM catalog_items ci JOIN disciplines d ON d.id=ci.discipline_id
                       JOIN departments dep ON dep.id=d.department_id
                       LEFT JOIN applications a ON a.catalog_item_id=ci.id
                       WHERE ci.semester_id=? AND ci.status NOT IN ('Жоба','Келісуде','Қабылданбады')
                       GROUP BY ci.id ORDER BY 8 DESC""", p).fetchall(), 7)
    if code == "streams":
        return ("Ағындардың толымдылығы",
                ["Ағын", "Пән", "Оқытушы", "Сыйымдылық", "Студент саны", "Толымдылық, %", "Күйі"],
                db.execute("""SELECT sr.name, d.name, COALESCE(t.full_name,'— тағайындалмаған —'), sr.capacity,
                       COUNT(x.student_id), ROUND(COUNT(x.student_id)*100.0/sr.capacity, 1), sr.status
                       FROM streams sr JOIN catalog_items ci ON ci.id=sr.catalog_item_id
                       JOIN disciplines d ON d.id=ci.discipline_id LEFT JOIN teachers t ON t.id=sr.teacher_id
                       LEFT JOIN stream_students x ON x.stream_id=sr.id WHERE ci.semester_id=?
                       GROUP BY sr.id ORDER BY sr.name""", p).fetchall(), 5)
    if code == "no_choice":
        return ("Таңдау жасамаған студенттер",
                ["Сынақ кітапшасы", "Аты-жөні", "Топ", "Курс", "ББ", "E-mail"],
                db.execute("""SELECT s.student_code, s.full_name, g.name, g.course, p.code, s.email
                       FROM students s JOIN groups g ON g.id=s.group_id JOIN programs p ON p.id=g.program_id
                       WHERE s.is_archived=0 AND s.status='Оқиды'
                         AND EXISTS (SELECT 1 FROM catalog_items ci JOIN catalog_programs cp ON cp.catalog_item_id=ci.id
                                     WHERE ci.semester_id=? AND ci.course=g.course AND cp.program_id=g.program_id)
                         AND s.id NOT IN (SELECT a.student_id FROM applications a JOIN catalog_items ci
                                     ON ci.id=a.catalog_item_id WHERE ci.semester_id=?
                                     AND a.status NOT IN ('Қайтарып алынды','Қабылданбады'))
                       ORDER BY g.name, s.full_name""", p * 2).fetchall(), None)
    if code == "teachers":
        return ("Оқытушылардың элективті пәндер бойынша жүктемесі",
                ["Оқытушы", "Кафедра", "Ағын саны", "Макс.", "Студент саны", "Кредит (жиыны)"],
                db.execute("""SELECT t.full_name, dep.code, COUNT(DISTINCT sr.id), t.max_streams,
                       (SELECT COUNT(*) FROM stream_students x JOIN streams s2 ON s2.id=x.stream_id
                        JOIN catalog_items c2 ON c2.id=s2.catalog_item_id WHERE s2.teacher_id=t.id AND c2.semester_id=?),
                       COALESCE(SUM(d.credits), 0)
                       FROM teachers t JOIN departments dep ON dep.id=t.department_id
                       LEFT JOIN streams sr ON sr.teacher_id=t.id
                         AND sr.catalog_item_id IN (SELECT id FROM catalog_items WHERE semester_id=?)
                       LEFT JOIN catalog_items ci ON ci.id=sr.catalog_item_id
                       LEFT JOIN disciplines d ON d.id=ci.discipline_id
                       WHERE t.is_archived=0 GROUP BY t.id ORDER BY 3 DESC, t.full_name""", p * 2).fetchall(), 4)
    if code == "programs":
        return ("Білім беру бағдарламалары бойынша таңдау белсенділігі",
                ["ББ", "Атауы", "Студенттер", "Таңдау жасағандар", "Қамту, %", "Өтінім саны"],
                db.execute("""SELECT p.code, p.name, COUNT(DISTINCT s.id),
                       COUNT(DISTINCT CASE WHEN a.id IS NOT NULL THEN s.id END),
                       ROUND(COUNT(DISTINCT CASE WHEN a.id IS NOT NULL THEN s.id END)*100.0/MAX(COUNT(DISTINCT s.id),1),1),
                       COUNT(a.id)
                       FROM programs p JOIN groups g ON g.program_id=p.id
                       JOIN students s ON s.group_id=g.id AND s.is_archived=0 AND s.status='Оқиды'
                       LEFT JOIN applications a ON a.student_id=s.id AND a.status NOT IN ('Қайтарып алынды','Қабылданбады')
                         AND a.catalog_item_id IN (SELECT id FROM catalog_items WHERE semester_id=?)
                       WHERE p.is_archived=0 GROUP BY p.id ORDER BY p.code""", p).fetchall(), 4)
    if code == "redistribute":
        return ("Пәні ашылмаған, қайта бөлуді күтетін студенттер",
                ["Аты-жөні", "Топ", "Курс"],
                [(r["full_name"], r["grp"], r["course"]) for r in sv.students_to_redistribute(db, semester_id)], None)
    abort(404)


REPORTS = [("demand", "Пәндер бойынша өтінімдер (сұраныс)"), ("streams", "Ағындардың толымдылығы"),
           ("no_choice", "Таңдау жасамаған студенттер"), ("teachers", "Оқытушылар жүктемесі"),
           ("programs", "ББ бойынша таңдау белсенділігі"), ("redistribute", "Қайта бөлуді күтетіндер")]


@app.route("/reports")
@app.route("/reports/<code>")
@login_required("admin", "manager")
def reports(code=None):
    db = get_db()
    sems = db.execute("SELECT id, academic_year || ' / ' || term || '-семестр' AS t FROM semesters "
                      "ORDER BY academic_year DESC, term DESC").fetchall()
    if not code:
        return render_template("reports.html", reports=REPORTS, sems=sems)
    sid = int(request.args.get("semester_id") or (sems[0]["id"] if sems else 0))
    title, head, rows, chart_col = report_data(code, db, sid)
    if request.args.get("format") == "csv":
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow(head)
        w.writerows([tuple(r) for r in rows])
        return Response("﻿" + buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=report_{code}.csv"})
    maxv = max([r[chart_col] or 0 for r in rows] + [1]) if chart_col is not None else 1
    return render_template("report.html", title=title, head=head, rows=rows, code=code, sems=sems, sid=sid,
                           chart_col=chart_col, maxv=maxv, reports=REPORTS)


# ================================================================ пайдаланушылар, журнал
@app.route("/users")
@login_required("admin")
def users():
    db = get_db()
    rows = list_query(db, "SELECT u.*, r.name AS role_name, r.code AS role FROM users u JOIN roles r ON r.id=u.role_id",
                      None, ["u.username", "u.full_name"], [("role_id", "Рөл", "u.role_id", None)],
                      ["username", "full_name", "role_name", "is_active", "created_at"], "username")
    return render_template("users.html", rows=rows, roles=db.execute("SELECT * FROM roles").fetchall())


@app.route("/users/new", methods=["GET", "POST"])
@app.route("/users/<int:uid>/edit", methods=["GET", "POST"])
@login_required("admin")
def user_form(uid=None):
    db = get_db()
    row = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone() if uid else None
    values = dict(row) if row else {"is_active": 1}
    if request.method == "POST":
        f = request.form
        values = f.to_dict()
        try:
            username, pwd = f.get("username", "").strip(), f.get("password", "")
            if not sv.re.match(r"^[a-z0-9_.]{3,30}$", username):
                raise BusinessError("Логин: 3–30 латын кіші әріп, сан, «_» немесе «.»")
            if len(f.get("full_name", "").strip()) < 3:
                raise BusinessError("Аты-жөнін толық енгізіңіз")
            if not uid and len(pwd) < 6 or pwd and len(pwd) < 6:
                raise BusinessError("Құпиясөз кемінде 6 таңба болуы керек")
            role = db.execute("SELECT code FROM roles WHERE id=?", (f.get("role_id"),)).fetchone()
            if not role:
                raise BusinessError("Рөлді таңдаңыз")
            st = int(f["student_id"]) if f.get("student_id") else None
            te = int(f["teacher_id"]) if f.get("teacher_id") else None
            if role["code"] == "student" and not st:
                raise BusinessError("Студент рөлі үшін студентті байланыстырыңыз")
            if role["code"] == "teacher" and not te:
                raise BusinessError("Оқытушы рөлі үшін оқытушыны байланыстырыңыз")
            args = [username, f["full_name"].strip(), int(f["role_id"]), st if role["code"] == "student" else None,
                    te if role["code"] == "teacher" else None, 1 if f.get("is_active") else 0]
            if uid:
                db.execute("UPDATE users SET username=?, full_name=?, role_id=?, student_id=?, teacher_id=?, is_active=? "
                           "WHERE id=?", args + [uid])
                if pwd:
                    db.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(pwd), uid))
            else:
                uid = db.execute("INSERT INTO users(username, full_name, role_id, student_id, teacher_id, is_active, "
                                 "password_hash) VALUES (?,?,?,?,?,?,?)", args + [generate_password_hash(pwd)]).lastrowid
            sv.log(db, current_user()["id"], "Пайдаланушы сақталды", "users", uid, username)
            db.commit()
            flash("Пайдаланушы сақталды", "success")
            return redirect(url_for("users"))
        except BusinessError as e:
            flash(str(e), "error")
        except sqlite3.IntegrityError:
            db.rollback()
            flash("Мұндай логин бар", "error")
    return render_template("user_form.html", values=values, uid=uid,
                           roles=db.execute("SELECT * FROM roles").fetchall(),
                           students=db.execute("SELECT id, full_name FROM students WHERE is_archived=0 ORDER BY full_name").fetchall(),
                           teachers=db.execute("SELECT id, full_name FROM teachers WHERE is_archived=0 ORDER BY full_name").fetchall())


@app.route("/audit")
@login_required("admin")
def audit():
    rows = list_query(get_db(), "SELECT l.*, u.full_name FROM audit_log l LEFT JOIN users u ON u.id=l.user_id",
                      None, ["l.action", "l.entity", "u.full_name", "l.details"], [], ["id", "created_at"], "-id")
    return render_template("audit.html", rows=rows[:300])


@app.errorhandler(403)
def forbidden(_e):
    return render_template("error.html", code=403, msg="Бұл бетке кіруге рұқсатыңыз жоқ"), 403


@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404, msg="Бет табылмады"), 404


if __name__ == "__main__":
    if not os.path.exists(app.config["DATABASE"]):
        import seed
        seed.run(app.config["DATABASE"])
    app.run(debug=True, port=int(os.environ.get("PORT", 5000)))
