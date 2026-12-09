-- АРМ «Элективті пәндерге жауапты маман» — дерекқор құрылымы (SQLite)
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS stream_students;
DROP TABLE IF EXISTS streams;
DROP TABLE IF EXISTS applications;
DROP TABLE IF EXISTS completed_disciplines;
DROP TABLE IF EXISTS prerequisites;
DROP TABLE IF EXISTS catalog_programs;
DROP TABLE IF EXISTS catalog_items;
DROP TABLE IF EXISTS disciplines;
DROP TABLE IF EXISTS semesters;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS teachers;
DROP TABLE IF EXISTS students;
DROP TABLE IF EXISTS groups;
DROP TABLE IF EXISTS programs;
DROP TABLE IF EXISTS departments;
DROP TABLE IF EXISTS roles;

-- 1. Рөлдер
CREATE TABLE roles (
    id      INTEGER PRIMARY KEY,
    code    TEXT NOT NULL UNIQUE,          -- admin / manager / teacher / student
    name    TEXT NOT NULL
);

-- 2. Кафедралар
CREATE TABLE departments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    head        TEXT,
    phone       TEXT,
    is_archived INTEGER NOT NULL DEFAULT 0
);

-- 3. Білім беру бағдарламалары
CREATE TABLE programs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    code          TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL,
    level         TEXT NOT NULL DEFAULT 'Бакалавриат',
    department_id INTEGER NOT NULL REFERENCES departments(id),
    is_archived   INTEGER NOT NULL DEFAULT 0
);

-- 4. Академиялық топтар
CREATE TABLE groups (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL UNIQUE,
    program_id     INTEGER NOT NULL REFERENCES programs(id),
    course         INTEGER NOT NULL CHECK (course BETWEEN 1 AND 4),
    admission_year INTEGER NOT NULL,
    is_archived    INTEGER NOT NULL DEFAULT 0
);

-- 5. Студенттер
CREATE TABLE students (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    student_code TEXT NOT NULL UNIQUE,
    full_name    TEXT NOT NULL,
    group_id     INTEGER NOT NULL REFERENCES groups(id),
    email        TEXT,
    gpa          REAL CHECK (gpa IS NULL OR (gpa >= 0 AND gpa <= 4)),
    status       TEXT NOT NULL DEFAULT 'Оқиды',
    is_archived  INTEGER NOT NULL DEFAULT 0
);

-- 6. Оқытушылар
CREATE TABLE teachers (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT NOT NULL,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    position      TEXT,
    degree        TEXT,
    email         TEXT,
    max_streams   INTEGER NOT NULL DEFAULT 4 CHECK (max_streams BETWEEN 1 AND 20),
    is_archived   INTEGER NOT NULL DEFAULT 0
);

-- 7. Пайдаланушылар
CREATE TABLE users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name     TEXT NOT NULL,
    role_id       INTEGER NOT NULL REFERENCES roles(id),
    student_id    INTEGER REFERENCES students(id),
    teacher_id    INTEGER REFERENCES teachers(id),
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- 8. Семестрлер және тіркеу науқаны
CREATE TABLE semesters (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year TEXT NOT NULL,                 -- 2026-2027
    term          INTEGER NOT NULL CHECK (term IN (1, 2)),
    reg_start     TEXT NOT NULL,
    reg_end       TEXT NOT NULL,
    max_choices   INTEGER NOT NULL DEFAULT 3 CHECK (max_choices BETWEEN 1 AND 10),
    status        TEXT NOT NULL DEFAULT 'Жоспарланған',
    is_archived   INTEGER NOT NULL DEFAULT 0,
    UNIQUE (academic_year, term),
    CHECK (reg_end >= reg_start)
);

-- 9. Элективті пәндер (анықтамалық)
CREATE TABLE disciplines (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    code          TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL,
    credits       INTEGER NOT NULL CHECK (credits BETWEEN 1 AND 15),
    department_id INTEGER NOT NULL REFERENCES departments(id),
    language      TEXT NOT NULL DEFAULT 'қазақ',
    description   TEXT,
    is_archived   INTEGER NOT NULL DEFAULT 0
);

-- 10. Элективті пәндер каталогы (семестр бойынша ұсыныс)
CREATE TABLE catalog_items (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    semester_id   INTEGER NOT NULL REFERENCES semesters(id),
    discipline_id INTEGER NOT NULL REFERENCES disciplines(id),
    course        INTEGER NOT NULL CHECK (course BETWEEN 1 AND 4),
    teacher_id    INTEGER REFERENCES teachers(id),          -- ұсынған оқытушы
    min_students  INTEGER NOT NULL DEFAULT 10,
    max_students  INTEGER NOT NULL DEFAULT 25,
    status        TEXT NOT NULL DEFAULT 'Жоба',
    note          TEXT,
    created_by    INTEGER REFERENCES users(id),
    approved_by   INTEGER REFERENCES users(id),
    created_at    TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    is_archived   INTEGER NOT NULL DEFAULT 0,
    UNIQUE (semester_id, discipline_id, course),
    CHECK (min_students >= 1 AND max_students >= min_students)
);

-- 11. Каталог позициясына рұқсат етілген ББ (M:N)
CREATE TABLE catalog_programs (
    catalog_item_id INTEGER NOT NULL REFERENCES catalog_items(id) ON DELETE CASCADE,
    program_id      INTEGER NOT NULL REFERENCES programs(id),
    PRIMARY KEY (catalog_item_id, program_id)
);

-- 12. Пререквизиттер
CREATE TABLE prerequisites (
    discipline_id          INTEGER NOT NULL REFERENCES disciplines(id),
    required_discipline_id INTEGER NOT NULL REFERENCES disciplines(id),
    PRIMARY KEY (discipline_id, required_discipline_id),
    CHECK (discipline_id <> required_discipline_id)
);

-- 13. Студенттің меңгерген пәндері (пререквизит тексеру үшін)
CREATE TABLE completed_disciplines (
    student_id    INTEGER NOT NULL REFERENCES students(id),
    discipline_id INTEGER NOT NULL REFERENCES disciplines(id),
    grade         TEXT,
    PRIMARY KEY (student_id, discipline_id)
);

-- 14. Студенттердің таңдауы (өтінімдер)
CREATE TABLE applications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id      INTEGER NOT NULL REFERENCES students(id),
    catalog_item_id INTEGER NOT NULL REFERENCES catalog_items(id),
    priority        INTEGER NOT NULL CHECK (priority BETWEEN 1 AND 10),
    status          TEXT NOT NULL DEFAULT 'Жіберілді',
    comment         TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    decided_at      TEXT,
    decided_by      INTEGER REFERENCES users(id),
    UNIQUE (student_id, catalog_item_id)
);

-- 15. Ағындар (потоктар)
CREATE TABLE streams (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    catalog_item_id INTEGER NOT NULL REFERENCES catalog_items(id),
    name            TEXT NOT NULL,
    teacher_id      INTEGER REFERENCES teachers(id),
    capacity        INTEGER NOT NULL CHECK (capacity > 0),
    status          TEXT NOT NULL DEFAULT 'Қалыптастырылды',
    created_at      TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- 16. Ағын құрамы
CREATE TABLE stream_students (
    stream_id  INTEGER NOT NULL REFERENCES streams(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id),
    PRIMARY KEY (stream_id, student_id)
);

-- 17. Әрекеттер журналы
CREATE TABLE audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER REFERENCES users(id),
    action     TEXT NOT NULL,
    entity     TEXT NOT NULL,
    entity_id  INTEGER,
    details    TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE INDEX idx_app_student ON applications(student_id);
CREATE INDEX idx_app_item ON applications(catalog_item_id);
CREATE INDEX idx_stream_item ON streams(catalog_item_id);
CREATE INDEX idx_students_group ON students(group_id);
