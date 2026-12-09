"""Интерфейс скриншоттарын автоматты түрде түсіру (Playwright + Chrome)."""
import os
import sys
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "screenshots")
os.makedirs(OUT, exist_ok=True)


def shot(page, name, url=None, full=False):
    if url:
        page.goto(BASE + url)
    page.wait_for_load_state("networkidle")
    page.screenshot(path=os.path.join(OUT, name + ".png"), full_page=full)
    print("✓", name)


def login(page, user):
    page.goto(BASE + "/logout")
    page.fill("input[name=username]", user)
    page.fill("input[name=password]", "123456")
    page.click("button")
    page.wait_for_load_state("networkidle")


with sync_playwright() as p:
    exe = os.environ.get("CHROME", "/usr/bin/google-chrome")
    b = p.chromium.launch(executable_path=exe if os.path.exists(exe) else None, args=["--no-sandbox"])
    page = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
    page.goto(BASE + "/login")
    shot(page, "01_login")
    page.fill("input[name=username]", "admin"); page.fill("input[name=password]", "x"); page.click("button")
    shot(page, "02_login_error")

    login(page, "manager")
    shot(page, "03_dashboard", full=True)
    shot(page, "04_catalog", "/catalog?semester_id=2", full=True)
    shot(page, "05_catalog_form", "/catalog/new")
    page.click("button.primary")
    shot(page, "06_catalog_form_validation")
    shot(page, "07_catalog_review", "/catalog/16")
    shot(page, "08_catalog_view", "/catalog/12", full=True)
    shot(page, "09_semesters", "/ref/semesters")
    shot(page, "10_applications", "/applications?semester_id=2&status=Жіберілді")
    shot(page, "11_streams", "/streams?semester_id=1", full=True)
    shot(page, "12_stream_view", "/streams/7")
    shot(page, "13_reports", "/reports")
    shot(page, "14_report_demand", "/reports/demand?semester_id=2", full=True)
    shot(page, "15_report_streams", "/reports/streams?semester_id=1", full=True)
    shot(page, "16_report_no_choice", "/reports/no_choice?semester_id=2")
    shot(page, "17_report_teachers", "/reports/teachers?semester_id=1")
    shot(page, "18_report_programs", "/reports/programs?semester_id=2")
    shot(page, "19_disciplines", "/ref/disciplines?sort=-credits")
    shot(page, "20_students_filter", "/ref/students?group_id=2&q=ов")

    login(page, "admin")
    shot(page, "21_users", "/users?role_id=3", full=True)
    page.goto(BASE + "/ref/students/new")
    page.fill("input[name=student_code]", "S2026TEST"); page.fill("input[name=full_name]", "Тест Студент")
    page.select_option("select[name=group_id]", index=1); page.fill("input[name=email]", "test@")
    page.fill("input[name=gpa]", "4.5"); page.select_option("select[name=status]", index=1)
    page.click("button.primary")
    shot(page, "22_validation_error")
    shot(page, "23_audit", "/audit")

    login(page, "student1")
    shot(page, "24_student_choose", full=True)
    page.locator("form.choose-form").first.locator("button").click()
    shot(page, "25_student_choice_saved")

    login(page, "teacher1")
    shot(page, "26_teacher_streams")
    page.goto(BASE + "/applications")
    shot(page, "27_teacher_forbidden")
    b.close()
