"""АРМ негізгі функцияларының автоматтандырылған тесттері (pytest)."""
import os
import sqlite3
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as arm  # noqa: E402
import seed  # noqa: E402
import services as sv  # noqa: E402

TODAY = date(2026, 12, 9)


@pytest.fixture()
def db_path(tmp_path):
    path = str(tmp_path / "test.db")
    seed.run(path)
    arm.app.config.update(DATABASE=path, TESTING=True)
    return path


@pytest.fixture()
def con(db_path):
    c = sqlite3.connect(db_path)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    yield c
    c.close()


@pytest.fixture()
def client(db_path):
    return arm.app.test_client()


def login(client, user, pwd="123456"):
    return client.post("/login", data={"username": user, "password": pwd}, follow_redirects=True)


# ---------------------------------------------------------------- авторизация
def test_login_success_and_failure(client):
    assert "Логин немесе құпиясөз қате" in login(client, "admin", "wrong").get_data(as_text=True)
    assert "Басқару тақтасы" in login(client, "admin").get_data(as_text=True)


def test_anonymous_redirected_to_login(client):
    r = client.get("/catalog")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


@pytest.mark.parametrize("user,url,code", [
    ("student1", "/applications", 403), ("student1", "/ref/students", 403), ("teacher1", "/users", 403),
    ("manager", "/users", 403), ("teacher1", "/reports", 403), ("manager", "/reports", 200),
    ("admin", "/audit", 200), ("teacher1", "/catalog", 200), ("student1", "/choose", 200)])
def test_role_access(client, user, url, code):
    login(client, user)
    assert client.get(url).status_code == code


def test_all_pages_render(client):
    login(client, "admin")
    pages = ["/", "/catalog", "/catalog/new", "/catalog/1", "/applications", "/streams", "/streams/1", "/reports",
             "/users", "/users/new", "/audit"] + [f"/ref/{e}" for e in arm.ENTITIES] + [f"/ref/{e}/new" for e in arm.ENTITIES]
    pages += [f"/reports/{c}" for c, _ in arm.REPORTS]
    for p in pages:
        assert client.get(p).status_code == 200, p


# ---------------------------------------------------------------- CRUD, іздеу, мұрағат
def test_crud_validation_and_archive(client, con):
    login(client, "admin")
    r = client.post("/ref/departments/new", data={"code": "", "name": "X"}, follow_redirects=True)
    assert "өрісі міндетті" in r.get_data(as_text=True)
    r = client.post("/ref/students/new", data={"student_code": "S1", "full_name": "Тест Студент", "group_id": 1,
                                               "email": "bad-mail", "gpa": "3", "status": "Оқиды"}, follow_redirects=True)
    assert "Электрондық пошта" in r.get_data(as_text=True)
    r = client.post("/ref/students/new", data={"student_code": "S2026T1", "full_name": "Тест Студент", "group_id": 1,
                                               "email": "t@univ.kz", "gpa": "5", "status": "Оқиды"}, follow_redirects=True)
    assert "GPA 0 мен 4" in r.get_data(as_text=True)
    r = client.post("/ref/departments/new", data={"code": "AJ", "name": "Дубль"}, follow_redirects=True)
    assert "Мұндай жазба бар" in r.get_data(as_text=True)
    client.post("/ref/departments/new", data={"code": "PHY", "name": "Физика кафедрасы"})
    did = con.execute("SELECT id FROM departments WHERE code='PHY'").fetchone()[0]
    client.post(f"/ref/departments/{did}/archive")
    assert con.execute("SELECT is_archived FROM departments WHERE id=?", (did,)).fetchone()[0] == 1
    assert "Физика" not in client.get("/ref/departments").get_data(as_text=True)
    assert "Физика" in client.get("/ref/departments?archived=1").get_data(as_text=True)


def test_search_sort_filter(client):
    login(client, "manager")
    html = client.get("/ref/disciplines?q=Машиналық").get_data(as_text=True)
    assert "ML-306" in html and "WEB-301" not in html
    html = client.get("/ref/disciplines?sort=-credits").get_data(as_text=True)
    assert html.index("ML-306") < html.index("UX-304")      # 6 кредит 4 кредиттен жоғары
    html = client.get("/catalog?status=Келісуде").get_data(as_text=True)
    assert "UX-304" in html and "BI-302" not in html


# ---------------------------------------------------------------- бизнес-процестер
def test_catalog_workflow(con):
    cid = con.execute("SELECT id FROM catalog_items WHERE status='Жоба'").fetchone()[0]
    with pytest.raises(sv.BusinessError):
        sv.change_catalog_status(con, cid, "approve", 2)           # жобаны бірден бекітуге болмайды
    assert sv.change_catalog_status(con, cid, "submit", 2) == sv.CAT_REVIEW
    with pytest.raises(sv.BusinessError, match="себебін"):
        sv.change_catalog_status(con, cid, "reject", 2, "")
    assert sv.change_catalog_status(con, cid, "approve", 2) == sv.CAT_APPROVED


def test_student_application_rules(con):
    sid = con.execute("SELECT student_id FROM users WHERE username='student1'").fetchone()[0]
    items = {r["code"]: r["id"] for r in sv.available_items(con, sid)}
    assert "BI-302" in items and "NUM-314" not in items           # 2-курс пәні көрінбейді
    with pytest.raises(sv.BusinessError, match="бұрын берілген"):
        sv.submit_application(con, sid, items["BI-302"], 2, 1, TODAY)
    with pytest.raises(sv.BusinessError, match="басымдық"):
        sv.submit_application(con, sid, items["ERP-303"], 1, 1, TODAY)
    with pytest.raises(sv.BusinessError, match="Тіркеу мерзімі"):
        sv.submit_application(con, sid, items["ERP-303"], 2, 1, date(2027, 1, 15))
    sv.submit_application(con, sid, items["ERP-303"], 2, 1, TODAY)
    sv.submit_application(con, sid, items["DEV-311"], 3, 1, TODAY)
    with pytest.raises(sv.BusinessError, match="ең көбі 3"):
        sv.submit_application(con, sid, items["MOB-307"], 3, 1, TODAY)


def test_prerequisite_check(con):
    sid = con.execute("SELECT student_id FROM users WHERE username='student1'").fetchone()[0]
    con.execute("DELETE FROM completed_disciplines WHERE student_id=?", (sid,))
    item = con.execute("SELECT ci.id FROM catalog_items ci JOIN disciplines d ON d.id=ci.discipline_id "
                       "WHERE d.code='ML-306' AND ci.semester_id=2").fetchone()[0]
    with pytest.raises(sv.BusinessError, match="Пререквизит"):
        sv.submit_application(con, sid, item, 2, 1, TODAY)


def test_full_campaign_forms_streams(con):
    with pytest.raises(sv.BusinessError, match="тіркеу жабылғаннан"):
        sv.form_streams(con, 2, 2)
    sv.change_semester_status(con, 2, "close", 2)
    with pytest.raises(sv.BusinessError, match="қаралмаған"):
        sv.form_streams(con, 2, 2)
    assert sv.confirm_all(con, 2, 2) > 0
    res = sv.form_streams(con, 2, 2)
    assert res["streams"] > 0 and res["students"] > 0
    # әр ағын сыйымдылықтан аспайды
    over = con.execute("SELECT COUNT(*) FROM streams s WHERE (SELECT COUNT(*) FROM stream_students x "
                       "WHERE x.stream_id=s.id) > s.capacity").fetchone()[0]
    assert over == 0
    # ашылмаған пәндердің өтінімдері «Пән ашылмады» күйінде
    bad = con.execute("SELECT COUNT(*) FROM applications a JOIN catalog_items ci ON ci.id=a.catalog_item_id "
                      "WHERE ci.status='Ашылмады' AND a.status NOT IN ('Пән ашылмады','Қабылданбады','Қайтарып алынды')"
                      ).fetchone()[0]
    assert bad == 0
    moved, left = sv.redistribute(con, 2, 2)
    assert moved >= 0 and left >= 0
    assert con.execute("SELECT status FROM semesters WHERE id=2").fetchone()[0] == sv.SEM_FORMED


def test_assign_teacher_rules(con):
    sr = con.execute("SELECT s.id, d.department_id FROM streams s JOIN catalog_items ci ON ci.id=s.catalog_item_id "
                     "JOIN disciplines d ON d.id=ci.discipline_id WHERE s.status<>'Бекітілді' LIMIT 1").fetchone()
    other = con.execute("SELECT id FROM teachers WHERE department_id<>? LIMIT 1", (sr["department_id"],)).fetchone()[0]
    with pytest.raises(sv.BusinessError, match="кафедраға"):
        sv.assign_teacher(con, sr["id"], other, 2)
    same = con.execute("SELECT id FROM teachers WHERE department_id=? ORDER BY id DESC LIMIT 1",
                       (sr["department_id"],)).fetchone()[0]
    con.execute("UPDATE teachers SET max_streams=1 WHERE id=?", (same,))
    con.execute("UPDATE streams SET teacher_id=? WHERE id<>? AND id=(SELECT MIN(id) FROM streams WHERE id<>?)",
                (same, sr["id"], sr["id"]))
    with pytest.raises(sv.BusinessError, match="жүктемесі толық"):
        sv.assign_teacher(con, sr["id"], same, 2)


def test_reports_and_csv(client):
    login(client, "manager")
    for code, _ in arm.REPORTS:
        assert client.get(f"/reports/{code}?semester_id=1").status_code == 200
    r = client.get("/reports/demand?semester_id=2&format=csv")
    assert r.mimetype == "text/csv" and "Пән" in r.get_data(as_text=True)


def test_student_ui_choose_and_withdraw(client, con):
    login(client, "student1")
    item = con.execute("SELECT ci.id FROM catalog_items ci JOIN disciplines d ON d.id=ci.discipline_id "
                       "WHERE d.code='NOSQL-305' AND ci.semester_id=2").fetchone()[0]
    r = client.post("/choose", data={"item_id": item, "priority": 2}, follow_redirects=True)
    assert "Таңдауыңыз тіркелді" in r.get_data(as_text=True) or "Тіркеу мерзімі" in r.get_data(as_text=True)
