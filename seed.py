"""Дерекқорды құру және тестілік деректермен толтыру.

Іске қосу:  python seed.py            (arm_electives.db файлын қайта құрады)
"""
import os
import random
import sqlite3
import sys

from werkzeug.security import generate_password_hash

import services as sv

BASE = os.path.dirname(os.path.abspath(__file__))
PWD = "123456"

DEPARTMENTS = [
    ("AJ", "Ақпараттық жүйелер кафедрасы", "Сейітқали Б.М.", "+7 727 250-11-01"),
    ("KG", "Компьютерлік ғылымдар кафедрасы", "Әбенов Д.С.", "+7 727 250-11-02"),
    ("MAT", "Математика кафедрасы", "Жұмабаева Г.Қ.", "+7 727 250-11-03"),
    ("EK", "Экономика және менеджмент кафедрасы", "Нұрланов Е.Т.", "+7 727 250-11-04"),
]
PROGRAMS = [
    ("6B06101", "Ақпараттық жүйелер", "AJ"),
    ("6B06102", "Есептеу техникасы және бағдарламалық қамтамасыз ету", "KG"),
    ("6B06301", "Ақпараттық қауіпсіздік жүйелері", "KG"),
    ("6B05401", "Математика", "MAT"),
    ("6B04101", "Экономика", "EK"),
]
TEACHERS = [
    ("Сейітқали Бауыржан Маратұлы", "AJ", "қауымдастырылған профессор", "PhD"),
    ("Омарова Әйгерім Серікқызы", "AJ", "аға оқытушы", "т.ғ.м."),
    ("Қасымов Ержан Болатұлы", "AJ", "аға оқытушы", "PhD"),
    ("Тұрсынбекова Динара Ағзамқызы", "AJ", "оқытушы", "т.ғ.м."),
    ("Әбенов Данияр Сәкенұлы", "KG", "профессор", "т.ғ.д."),
    ("Ким Алексей Викторович", "KG", "аға оқытушы", "PhD"),
    ("Жақсылықова Мадина Ерланқызы", "KG", "аға оқытушы", "т.ғ.к."),
    ("Бекмұхамбетов Арман Қайратұлы", "KG", "оқытушы", "т.ғ.м."),
    ("Жұмабаева Гүлнар Қанатқызы", "MAT", "қауымдастырылған профессор", "ф.-м.ғ.к."),
    ("Сұлтанов Нұрлан Әділұлы", "MAT", "аға оқытушы", "PhD"),
    ("Нұрланов Ерлан Төлегенұлы", "EK", "профессор", "э.ғ.д."),
    ("Иманғалиева Сәуле Бақытқызы", "EK", "аға оқытушы", "PhD"),
]
# code, name, credits, dep, lang, description
DISCIPLINES = [
    ("DB-201", "Деректер қоры негіздері", 5, "AJ", "қазақ", "Реляциялық модель, SQL, нормализация."),
    ("PRG-101", "Бағдарламалау негіздері", 5, "KG", "қазақ", "Алгоритмдер және Python тілі."),
    ("WEB-301", "Веб-қосымшаларды әзірлеу", 5, "AJ", "қазақ", "HTML/CSS, JavaScript, Flask/Django фреймворктері."),
    ("BI-302", "Business Intelligence және деректерді талдау", 5, "AJ", "ағылшын", "Power BI, OLAP, деректер қоймалары."),
    ("ERP-303", "Корпоративтік ақпараттық жүйелер (ERP)", 5, "AJ", "орыс", "1С, SAP негіздері, бизнес-процестерді автоматтандыру."),
    ("UX-304", "Интерфейстерді жобалау (UI/UX)", 4, "AJ", "қазақ", "Пайдаланушы тәжірибесі, Figma, прототиптеу."),
    ("NOSQL-305", "NoSQL дерекқорлары", 4, "AJ", "қазақ", "MongoDB, Redis, графтық ДҚ."),
    ("ML-306", "Машиналық оқыту", 6, "KG", "ағылшын", "Регрессия, классификация, нейрондық желілер."),
    ("MOB-307", "Мобильді қосымшаларды әзірлеу", 5, "KG", "қазақ", "Flutter, Android, кросс-платформалық әзірлеу."),
    ("CLD-308", "Бұлтты технологиялар", 4, "KG", "орыс", "AWS, Docker, Kubernetes негіздері."),
    ("SEC-309", "Желілік қауіпсіздік", 5, "KG", "қазақ", "Шабуыл түрлері, firewall, IDS/IPS."),
    ("CRY-310", "Қолданбалы криптография", 5, "KG", "қазақ", "Симметриялық және асимметриялық шифрлау."),
    ("DEV-311", "DevOps практикалары", 4, "KG", "ағылшын", "CI/CD, Git, автоматтандыру."),
    ("GAME-312", "Ойын әзірлеу негіздері", 4, "KG", "қазақ", "Unity, ойын механикасы, 2D/3D графика."),
    ("STAT-201", "Ықтималдықтар теориясы және статистика", 5, "MAT", "қазақ", "Кездейсоқ шамалар, гипотезаларды тексеру."),
    ("OPT-313", "Оңтайландыру әдістері", 5, "MAT", "орыс", "Сызықтық бағдарламалау, градиенттік әдістер."),
    ("NUM-314", "Сандық әдістер", 5, "MAT", "қазақ", "Теңдеулерді жуықтап шешу, интерполяция."),
    ("DM-315", "Дискретті математика және графтар", 4, "MAT", "қазақ", "Комбинаторика, графтар теориясы."),
    ("FIN-316", "Цифрлық экономика және финтех", 5, "EK", "қазақ", "Блокчейн, цифрлық төлемдер, e-commerce."),
    ("PM-317", "IT-жобаларды басқару", 4, "EK", "орыс", "Agile, Scrum, жоба жоспарлау."),
    ("MKT-318", "Цифрлық маркетинг", 4, "EK", "қазақ", "SEO, SMM, веб-аналитика."),
    ("ENT-319", "IT-кәсіпкерлік", 4, "EK", "қазақ", "Стартап құру, бизнес-модель, инвестиция."),
]
PREREQ = [("WEB-301", "PRG-101"), ("NOSQL-305", "DB-201"), ("BI-302", "DB-201"), ("ML-306", "STAT-201"),
          ("ML-306", "PRG-101"), ("CRY-310", "DM-315")]

SURNAMES_M = ["Ахметов", "Серікбаев", "Жұмабеков", "Тоқтаров", "Нұрғалиев", "Бекболатов", "Есенов", "Қайратов",
              "Мұхтаров", "Оспанов", "Сағынтаев", "Ермеков", "Әлімжанов", "Төлеуов", "Құрманов", "Байжанов"]
NAMES_M = ["Нұрсұлтан", "Ерасыл", "Әлихан", "Дидар", "Санжар", "Бекзат", "Арнұр", "Темірлан", "Ақжол", "Ильяс",
           "Мирас", "Алмас", "Абылай", "Даулет", "Нұрдәулет", "Әділет"]
NAMES_F = ["Аружан", "Дана", "Айгерім", "Жансая", "Мөлдір", "Томирис", "Әсел", "Інжу", "Камила", "Аяулым",
           "Балнұр", "Дильназ", "Нұрай", "Сабина", "Мадина", "Ақбота"]


def fem(surname):
    return surname[:-2] + "ова" if surname.endswith("ов") else surname[:-2] + "ева" if surname.endswith("ев") else surname + "а"


def run(path):
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    with open(os.path.join(BASE, "schema.sql"), encoding="utf-8") as f:
        con.executescript(f.read())
    rnd = random.Random(15)
    ex = con.execute

    for i, (c, n) in enumerate([("admin", "Әкімші"), ("manager", "Элективтерге жауапты маман"),
                                ("teacher", "Оқытушы"), ("student", "Студент")], 1):
        ex("INSERT INTO roles VALUES (?,?,?)", (i, c, n))
    dep = {}
    for code, name, head, phone in DEPARTMENTS:
        dep[code] = ex("INSERT INTO departments(code,name,head,phone) VALUES (?,?,?,?)", (code, name, head, phone)).lastrowid
    prog = {}
    for code, name, d in PROGRAMS:
        prog[code] = ex("INSERT INTO programs(code,name,department_id) VALUES (?,?,?)", (code, name, dep[d])).lastrowid
    teach = []
    for i, (fn, d, pos, deg) in enumerate(TEACHERS, 1):
        teach.append(ex("INSERT INTO teachers(full_name,department_id,position,degree,email,max_streams) VALUES (?,?,?,?,?,?)",
                        (fn, dep[d], pos, deg, f"teacher{i}@univ.kz", 4)).lastrowid)
    disc = {}
    for code, name, cr, d, lang, desc in DISCIPLINES:
        disc[code] = ex("INSERT INTO disciplines(code,name,credits,department_id,language,description) VALUES (?,?,?,?,?,?)",
                        (code, name, cr, dep[d], lang, desc)).lastrowid
    for a, b in PREREQ:
        ex("INSERT INTO prerequisites VALUES (?,?)", (disc[a], disc[b]))

    # топтар мен студенттер
    short = {"6B06101": "АЖ", "6B06102": "ВТ", "6B06301": "АҚ", "6B05401": "МАТ", "6B04101": "ЭК"}
    students, n = [], 0
    for pcode in short:
        for course in (2, 3):
            year = 2026 - course
            gid = ex("INSERT INTO groups(name,program_id,course,admission_year) VALUES (?,?,?,?)",
                     (f"{short[pcode]}-{str(year)[2:]}-1", prog[pcode], course, year)).lastrowid
            for _ in range(rnd.randint(9, 12) if pcode in ("6B06101", "6B06102") else rnd.randint(7, 9)):
                n += 1
                sur = rnd.choice(SURNAMES_M)
                name = f"{sur} {rnd.choice(NAMES_M)}" if rnd.random() < .5 else f"{fem(sur)} {rnd.choice(NAMES_F)}"
                status = "Оқиды" if rnd.random() > .04 else "Академиялық демалыс"
                sid = ex("INSERT INTO students(student_code,full_name,group_id,email,gpa,status) VALUES (?,?,?,?,?,?)",
                         (f"S{year}{n:04d}", name, gid, f"s{n:04d}@stud.univ.kz", round(rnd.uniform(2.1, 4.0), 2),
                          status)).lastrowid
                students.append((sid, pcode, course))
                # бұрын меңгерген базалық пәндер
                for base in ("PRG-101", "DB-201", "STAT-201", "DM-315"):
                    if rnd.random() < .85:
                        ex("INSERT INTO completed_disciplines VALUES (?,?,?)", (sid, disc[base], rnd.choice("ABC")))

    # пайдаланушылар
    h = generate_password_hash(PWD)
    U = lambda u, f, r, s=None, t=None: ex("INSERT INTO users(username,password_hash,full_name,role_id,student_id,teacher_id) "
                                            "VALUES (?,?,?,?,?,?)", (u, h, f, r, s, t)).lastrowid
    admin = U("admin", "Жүйе әкімшісі Қ. Серіков", 1)
    manager = U("manager", "Сәрсенбаева Жанар Ерланқызы", 2)
    U("manager2", "Әбдірахманова Ләззат", 2)
    for i, t in enumerate(teach, 1):
        U(f"teacher{i}", TEACHERS[i - 1][0], 3, t=t)
    # student1 — АЖ, 3-курс студенті (демо үшін)
    aj3 = [s for s in students if s[1] == "6B06101" and s[2] == 3]
    ordered = aj3 + [s for s in students if s not in aj3]
    for i, (sid, _p, _c) in enumerate(ordered, 1):
        fn = con.execute("SELECT full_name FROM students WHERE id=?", (sid,)).fetchone()[0]
        U(f"student{i}", fn, 4, s=sid)
    con.execute("UPDATE students SET status='Оқиды' WHERE id=?", (aj3[0][0],))

    # ------------------------------------------------------ семестрлер
    past = ex("INSERT INTO semesters(academic_year,term,reg_start,reg_end,max_choices,status) VALUES (?,?,?,?,?,?)",
              ("2026-2027", 1, "2026-04-10", "2026-05-05", 2, sv.SEM_CLOSED)).lastrowid
    cur = ex("INSERT INTO semesters(academic_year,term,reg_start,reg_end,max_choices,status) VALUES (?,?,?,?,?,?)",
             ("2026-2027", 2, "2026-12-01", "2026-12-25", 3, sv.SEM_OPEN)).lastrowid
    ex("INSERT INTO semesters(academic_year,term,reg_start,reg_end,max_choices,status) VALUES (?,?,?,?,?,?)",
       ("2027-2028", 1, "2027-04-10", "2027-05-05", 3, sv.SEM_PLANNED))

    IT = ["6B06101", "6B06102", "6B06301"]
    ALL = list(short)

    def item(sem, code, course, tidx, progs, status, mn=8, mx=15, note=None):
        cid = ex("INSERT INTO catalog_items(semester_id,discipline_id,course,teacher_id,min_students,max_students,status,"
                 "note,created_by,approved_by) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (sem, disc[code], course, teach[tidx] if tidx is not None else None, mn, mx, status, note, manager,
                  manager if status == sv.CAT_APPROVED else None)).lastrowid
        for p in progs:
            ex("INSERT INTO catalog_programs VALUES (?,?)", (cid, prog[p]))
        return cid

    # өткен семестр (2026-2027/1): ағындар қалыптастырылған
    past_items = [item(past, "WEB-301", 3, 0, IT, sv.CAT_APPROVED, 6, 12),
                  item(past, "SEC-309", 3, 6, IT, sv.CAT_APPROVED, 6, 14),
                  item(past, "UX-304", 3, 3, IT, sv.CAT_APPROVED, 6, 14),
                  item(past, "GAME-312", 3, 7, IT, sv.CAT_APPROVED, 8, 14),
                  item(past, "PM-317", 3, 10, ALL, sv.CAT_APPROVED, 6, 15),
                  item(past, "DM-315", 2, 8, ALL, sv.CAT_APPROVED, 8, 15),
                  item(past, "MKT-318", 2, 11, ALL, sv.CAT_APPROVED, 8, 15),
                  item(past, "CLD-308", 2, 5, IT, sv.CAT_APPROVED, 6, 12)]
    weights_past = [6, 3, 4, 1, 3, 5, 4, 2]

    def pick_apps(sem, items, weights, kmax, status, share, date_from):
        for sid, pcode, course in students:
            if rnd.random() > share:
                continue
            ok = [(c, w) for c, w in zip(items, weights) if con.execute(
                "SELECT 1 FROM catalog_items ci JOIN catalog_programs cp ON cp.catalog_item_id=ci.id "
                "WHERE ci.id=? AND ci.course=? AND cp.program_id=? AND ci.status IN (?,?)",
                (c, course, prog[pcode], sv.CAT_APPROVED, sv.CAT_FORMED)).fetchone()]
            chosen = []
            while ok and len(chosen) < kmax:
                c = rnd.choices([o[0] for o in ok], [o[1] for o in ok])[0]
                chosen.append(c)
                ok = [o for o in ok if o[0] != c]
            for pr, c in enumerate(chosen, 1):
                st = status(rnd) if callable(status) else status
                ex("INSERT INTO applications(student_id,catalog_item_id,priority,status,created_at,decided_at,decided_by) "
                   "VALUES (?,?,?,?,?,?,?)",
                   (sid, c, pr, st, f"{date_from}{rnd.randint(1, 9)} {rnd.randint(9, 20):02d}:{rnd.randint(0, 59):02d}:00",
                    None if st == sv.APP_SENT else f"{date_from}9 17:00:00", None if st == sv.APP_SENT else manager))

    pick_apps(past, past_items, weights_past, 2, sv.APP_CONFIRMED, .92, "2026-04-1")
    con.commit()
    sv.form_streams(con, past, manager)
    sv.redistribute(con, past, manager)
    # ағындарға оқытушылар, бекіту
    for (sr,) in con.execute("SELECT id FROM streams WHERE teacher_id IS NOT NULL").fetchall()[:6]:
        sv.approve_stream(con, sr, manager)

    # ағымдағы семестр (2026-2027/2): тіркеу ашық
    cur_items = [item(cur, "BI-302", 3, 0, ["6B06101", "6B06102"], sv.CAT_APPROVED, 8, 15),
                 item(cur, "ERP-303", 3, 1, ["6B06101", "6B04101"], sv.CAT_APPROVED, 8, 15),
                 item(cur, "NOSQL-305", 3, 2, IT, sv.CAT_APPROVED, 8, 15),
                 item(cur, "ML-306", 3, 4, IT + ["6B05401"], sv.CAT_APPROVED, 8, 15),
                 item(cur, "MOB-307", 3, 7, IT, sv.CAT_APPROVED, 8, 15),
                 item(cur, "CRY-310", 3, 6, ["6B06301", "6B06102"], sv.CAT_APPROVED, 6, 12),
                 item(cur, "DEV-311", 3, 5, IT, sv.CAT_APPROVED, 8, 15),
                 item(cur, "FIN-316", 3, 11, ALL, sv.CAT_APPROVED, 8, 15),
                 item(cur, "OPT-313", 3, 9, ["6B05401", "6B06102"], sv.CAT_APPROVED, 6, 12),
                 item(cur, "ENT-319", 3, 10, ALL, sv.CAT_APPROVED, 8, 15),
                 item(cur, "NUM-314", 2, 9, ["6B05401", "6B06102"], sv.CAT_APPROVED, 6, 15),
                 item(cur, "STAT-201", 2, 8, ALL, sv.CAT_APPROVED, 8, 15),
                 item(cur, "WEB-301", 2, 1, IT, sv.CAT_APPROVED, 8, 15),
                 item(cur, "PM-317", 2, 10, ALL, sv.CAT_APPROVED, 8, 15)]
    weights_cur = [5, 2, 4, 6, 5, 2, 3, 2, 1, 2, 2, 4, 6, 3]
    item(cur, "UX-304", 3, 3, ["6B06101"], sv.CAT_REVIEW, 8, 15)
    item(cur, "GAME-312", 2, 7, IT, sv.CAT_REVIEW, 8, 15)
    item(cur, "CLD-308", 3, 5, IT, sv.CAT_DRAFT, 8, 15)
    item(cur, "MKT-318", 3, 11, ["6B04101"], sv.CAT_REJECTED, 8, 15,
         "Бағдарламада осыған ұқсас міндетті пән бар, силлабусты жаңарту қажет")
    stud1 = aj3[0][0]
    students_cur = [s for s in students if s[0] != stud1]
    saved = students
    students = students_cur
    pick_apps(cur, cur_items, weights_cur, 3,
              lambda r: sv.APP_CONFIRMED if r.random() < .55 else sv.APP_SENT, .8, "2026-12-0")
    students = saved
    # бірнеше өтінім қабылданбады / қайтарып алынды
    for (aid,) in con.execute("SELECT a.id FROM applications a JOIN catalog_items ci ON ci.id=a.catalog_item_id "
                              "WHERE ci.semester_id=? AND a.status=? LIMIT 3", (cur, sv.APP_SENT)).fetchall():
        ex("UPDATE applications SET status=?, comment=?, decided_by=? WHERE id=?",
           (sv.APP_REJECTED, "Студент академиялық қарызы бар", manager, aid))
    for (aid,) in con.execute("SELECT a.id FROM applications a JOIN catalog_items ci ON ci.id=a.catalog_item_id "
                              "WHERE ci.semester_id=? AND a.status=? ORDER BY a.id DESC LIMIT 2", (cur, sv.APP_SENT)).fetchall():
        ex("UPDATE applications SET status=? WHERE id=?", (sv.APP_WITHDRAWN, aid))
    # student1: бір пән таңдалған
    ex("INSERT INTO applications(student_id,catalog_item_id,priority,status,created_at) VALUES (?,?,1,?,?)",
       (stud1, cur_items[0], sv.APP_SENT, "2026-12-08 10:15:00"))
    # журналға бастапқы жазбалар
    for act, ent in [("Семестр: Жоспарланған → Тіркеу ашық", "semesters"), ("Каталог: Келісуде → Бекітілді", "catalog_items")]:
        sv.log(con, manager, act, ent, cur)
    con.commit()
    con.close()
    return path


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, "arm_electives.db")
    run(target)
    print("Дерекқор дайын:", target)
