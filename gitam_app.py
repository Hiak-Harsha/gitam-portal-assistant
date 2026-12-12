import os
import re
import sys
import time
import argparse
import shlex
import difflib
import subprocess
from pathlib import Path

# Force UTF-8 encoding on Windows console
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

# Load credentials safely from local .env
env_file = Path(__file__).parent / ".env"
if env_file.exists():
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
    except Exception:
        pass

STUDENT_ID = os.getenv("GITAM_STUDENT_ID", "")
PASSWORD = os.getenv("GITAM_PASSWORD", "")

PORTAL_HOME = "https://gstudent.gitam.edu/Home"
LOGIN_URL = "https://login.gitam.edu/Login.aspx"

# Paths (portable defaults with environment overrides)
BASE_DIR = Path(__file__).resolve().parent
BRAVE_EXE = os.getenv(
    "GITAM_BRAVE_EXE",
    os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"),
)
BRAVE_USER_DATA = os.getenv(
    "GITAM_BRAVE_USER_DATA",
    os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data"),
)
BRAVE_PROFILE_NAME = os.getenv("GITAM_BRAVE_PROFILE", "Profile 6")
CAPTCHA_EXT = os.getenv("GITAM_CAPTCHA_EXT", "")
GITAM_EXT = os.getenv("GITAM_EXT_DIR", str(BASE_DIR / "extension"))
CUSTOM_CSS_PATH = os.getenv("GITAM_CUSTOM_CSS", str(Path(GITAM_EXT) / "custom_styles.css"))
PROFILE_DIR = BRAVE_USER_DATA
MATERIALS_BASE_DIR = os.getenv("GITAM_MATERIALS_DIR", str(Path.home() / "GITAM_Materials"))

# ==============================================================================
# GSTUDENT APPLICATION ARCHITECTURE & ROUTE MAP (In-and-Out Knowledge)
# ==============================================================================
PORTAL_ROUTES = {
    "home": "https://gstudent.gitam.edu/Home",
    "dashboard": "https://gstudent.gitam.edu/Home",
    "attendance": "https://gstudent.gitam.edu/Student/Attendance",
    "timetable": "https://gstudent.gitam.edu/Student/TimeTable",
    "schedule": "https://gstudent.gitam.edu/Student/TimeTable",
    "courses": "https://gstudent.gitam.edu/Courses",
    "course": "https://gstudent.gitam.edu/Courses",
    "lms": "https://gstudent.gitam.edu/Courses",
    "assignments": "https://gstudent.gitam.edu/CourseWork/Assignments",
    "assignment": "https://gstudent.gitam.edu/CourseWork/Assignments",
    "results": "https://gstudent.gitam.edu/Results",
    "grades": "https://gstudent.gitam.edu/Results",
    "marks": "https://gstudent.gitam.edu/Results",
    "gpa": "https://gstudent.gitam.edu/Results",
    "fee": "https://gstudent.gitam.edu/Fee",
    "fees": "https://gstudent.gitam.edu/Fee",
    "dues": "https://gstudent.gitam.edu/Fee",
    "registration": "https://gstudent.gitam.edu/CourseRegistration",
    "reg": "https://gstudent.gitam.edu/CourseRegistration",
    "hallticket": "https://gstudent.gitam.edu/HallTicket",
    "admitcard": "https://gstudent.gitam.edu/HallTicket",
    "profile": "https://gstudent.gitam.edu/Student/Profile",
    "feedback": "https://gstudent.gitam.edu/Feedback",
    "logout": "https://gstudent.gitam.edu/Home/Logout"
}

COMMAND_ALIASES = {
    "open": ["open", "opn", "oepn", "goto", "go", "launch", "view", "start"],
    "logout": ["logout", "signout", "logoff", "signoff", "exit_session"],
    "attendance": ["attendance", "attendence", "atendance", "attndance", "att", "attend", "atndnc"],
    "timetable": ["timetable", "timetabl", "schedule", "routine"],
    "courses": ["courses", "course", "corse", "cours", "crs", "subject", "subjects", "lms"],
    "quiz": ["quiz", "quz", "qiuz", "quizz", "test", "assessment", "exam", "exm"],
    "download": ["download", "dowload", "downlod", "dwonload", "dwnload", "dl", "get", "materials", "material"],
    "submit": ["submit", "submt", "submitt", "upload", "upld", "assignment", "assigment"],
    "reg": ["reg", "register", "regester", "faculty", "fac", "registration"],
    "grades": ["grades", "grade", "results", "result", "marks", "gpa"],
    "fee": ["fee", "fees", "dues", "payment"],
    "style": ["style", "stlye", "sytle", "css", "customize", "look"],
    "theme": ["theme", "teme", "thme", "dark", "light", "mode"],
    "map": ["map", "routes", "info", "help", "structure"],
    "exit": ["exit", "quit", "q", "close", "bye"]
}


def sanitize_filename(name):
    return re.sub(r'[\\/*?:"<>|]', "", name).strip()


def resolve_command(user_cmd):
    clean = user_cmd.lower().strip()
    for canonical, aliases in COMMAND_ALIASES.items():
        if clean in aliases:
            return canonical
    all_cmds = list(COMMAND_ALIASES.keys())
    matches = difflib.get_close_matches(clean, all_cmds, n=1, cutoff=0.55)
    return matches[0] if matches else clean


def clean_orphan_locks():
    pass


def _launch_context(p, headless=True):
    kwargs = {
        "user_data_dir": BRAVE_USER_DATA,
        "headless": headless,
        "viewport": {"width": 1280, "height": 800},
        "args": [
            f"--profile-directory={BRAVE_PROFILE_NAME}",
            "--disable-blink-features=AutomationControlled"
        ]
    }
    if os.path.exists(BRAVE_EXE):
        kwargs["executable_path"] = BRAVE_EXE
    return p.chromium.launch_persistent_context(**kwargs)


def _extract_page_data(page):
    return page.evaluate("""() => {
        const clean = (s) => (s || '').replace(/\\s+/g, ' ').trim();

        const tables = [];
        document.querySelectorAll('table').forEach((tbl) => {
            if (tbl.offsetParent === null) return;
            const rows = [];
            tbl.querySelectorAll('tr').forEach((tr) => {
                if (tr.querySelector('table')) return;
                const cells = Array.from(tr.querySelectorAll('th, td')).map(c => clean(c.innerText));
                if (cells.some(Boolean)) rows.push(cells);
            });
            if (rows.length > 0) tables.push(rows);
        });

        const cards = [];
        document.querySelectorAll('.card, .info-box, .small-box, .panel, .box, .alert').forEach((card) => {
            if (card.offsetParent === null) return;
            if (card.querySelector('table')) return;
            const text = clean(card.innerText);
            if (text && text.length > 3 && text.length < 400 && !cards.includes(text)) {
                cards.push(text);
            }
        });

        const headings = Array.from(document.querySelectorAll('h1, h2, h3, h4'))
            .filter(h => h.offsetParent !== null)
            .map(h => clean(h.innerText))
            .filter(Boolean);

        return {
            title: document.title || '',
            url: window.location.href,
            headings: [...new Set(headings)].slice(0, 6),
            cards: cards.slice(0, 20),
            tables: tables.slice(0, 8)
        };
    }""")


def _print_extracted_data(label, data):
    print("\n" + "=" * 72)
    print(f"[GITAM] {label.upper()}  ({data.get('url', '')})")
    print("=" * 72)

    if data.get("headings"):
        print("Sections: " + " | ".join(data["headings"]))
        print("-" * 72)

    if data.get("cards"):
        print("\n[Summary]")
        for c in data["cards"]:
            print(f"  * {c}")

    if data.get("tables"):
        for idx, rows in enumerate(data["tables"], 1):
            print(f"\n[Table {idx}]")
            col_count = max(len(r) for r in rows)
            widths = [0] * col_count
            for r in rows:
                for i, cell in enumerate(r):
                    widths[i] = min(max(widths[i], len(cell)), 34)
            for r_idx, r in enumerate(rows):
                padded = []
                for i in range(col_count):
                    val = r[i] if i < len(r) else ""
                    if len(val) > 34:
                        val = val[:31] + "..."
                    padded.append(val.ljust(widths[i]))
                print("  " + " | ".join(padded))
                if r_idx == 0:
                    print("  " + "-+-".join("-" * w for w in widths))

    if not data.get("cards") and not data.get("tables"):
        print("\n[Info] No structured tables or summary cards found on this page.")
        print("Tip: Run 'open " + label + "' to view it directly in Brave.")

    print("=" * 72 + "\n")


def fetch_portal_info(label, url):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[ERROR] Playwright is not installed in .venv. Falling back to Brave.")
        launch_brave_natively(url)
        return

    print(f"[GITAM] Fetching {label} using Brave ({BRAVE_PROFILE_NAME} / HIAK)...")

    with sync_playwright() as p:
        # 1. Try attaching to an already-running HIAK Brave instance with CDP if available
        try:
            browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=1500)
            ctx = browser.contexts[0] if browser.contexts else browser.new_context()
            page = ctx.new_page()
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(1500)
                if "login.gitam.edu" in page.url.lower():
                    print("[AUTH] Please log in in your open Brave (HIAK) window, then re-run this command.")
                else:
                    data = _extract_page_data(page)
                    _print_extracted_data(label, data)
            finally:
                try:
                    page.close()
                except Exception:
                    pass
                browser.close()
            return
        except Exception:
            pass

        # 2. Otherwise launch Brave directly with the HIAK profile (Profile 1)
        ctx = None
        try:
            ctx = _launch_context(p, headless=True)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(1500)

            if "login.gitam.edu" in page.url.lower():
                ctx.close()
                ctx = None
                print("[AUTH] HIAK profile is not logged in. Opening Brave (HIAK) login window...")
                print("       Please log in (and complete CAPTCHA) in the browser window.")
                vis_ctx = _launch_context(p, headless=False)
                try:
                    vpage = vis_ctx.pages[0] if vis_ctx.pages else vis_ctx.new_page()
                    vpage.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
                    vpage.wait_for_url(lambda u: "gstudent.gitam.edu" in u.lower(), timeout=180000)
                    print("[AUTH] Login detected! Fetching your data...")
                    vpage.goto(url, wait_until="domcontentloaded", timeout=25000)
                    vpage.wait_for_timeout(1800)
                    data = _extract_page_data(vpage)
                    _print_extracted_data(label, data)
                finally:
                    vis_ctx.close()
                return

            data = _extract_page_data(page)
            _print_extracted_data(label, data)
        except Exception as err:
            err_msg = str(err)
            if "Singleton" in err_msg or "Target page, context or browser has been closed" in err_msg or "lock" in err_msg.lower():
                print("[INFO] Brave (HIAK) is already open and locking Profile 1.")
                print("       Close Brave once and re-run this command, OR use 'open " + label + "' to view it in your open HIAK window.")
            else:
                print(f"[ERROR] Failed to fetch {label}: {err}")
                print(f"Tip: Use 'open {label}' to open it in Brave (HIAK) directly.")
        finally:
            if ctx is not None:
                try:
                    ctx.close()
                except Exception:
                    pass


def interactive_login():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        launch_brave_natively(LOGIN_URL)
        return

    clean_orphan_locks()
    print("[AUTH] Opening login window. Complete login + CAPTCHA to save your CLI session...")
    with sync_playwright() as p:
        ctx = _launch_context(p, headless=False)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_url(lambda u: "gstudent.gitam.edu" in u.lower(), timeout=180000)
            print("[SUCCESS] Session saved! You can now run 'attendance', 'courses', 'grades', etc. directly in the CLI.")
        except Exception as err:
            print(f"[ERROR] Login timed out or failed: {err}")
        finally:
            ctx.close()


def launch_brave_natively(url):
    target_url = url if url else PORTAL_HOME
    print(f"[GITAM] Opening in Brave (HIAK / {BRAVE_PROFILE_NAME}) -> {target_url}")
    try:
        subprocess.Popen([
            BRAVE_EXE,
            f"--profile-directory={BRAVE_PROFILE_NAME}",
            "--remote-debugging-port=9222",
            target_url
        ])
        print("[SUCCESS] Launched successfully in Brave!")
        return True
    except Exception as e:
        print(f"[ERROR] Could not launch Brave: {e}")
        return False


def show_application_map():
    print("\n" + "=" * 70)
    print("GITAM GSTUDENT APPLICATION ARCHITECTURE & ROUTE MAP")
    print("=" * 70)
    print(f"{'SECTION / MODULE':<22} | {'COMMAND':<18} | DIRECT URL")
    print("-" * 70)
    print(f"{'Student Dashboard':<22} | {'open home':<18} | {PORTAL_ROUTES['home']}")
    print(f"{'Attendance System':<22} | {'attendance':<18} | {PORTAL_ROUTES['attendance']}")
    print(f"{'Class Timetable':<22} | {'timetable':<18} | {PORTAL_ROUTES['timetable']}")
    print(f"{'Courses & LMS':<22} | {'courses':<18} | {PORTAL_ROUTES['courses']}")
    print(f"{'Assignments':<22} | {'open assignments':<18} | {PORTAL_ROUTES['assignments']}")
    print(f"{'Semester Results':<22} | {'grades':<18} | {PORTAL_ROUTES['results']}")
    print(f"{'Fee Payments':<22} | {'fee':<18} | {PORTAL_ROUTES['fee']}")
    print(f"{'Course Registration':<22} | {'reg <faculty>':<18} | {PORTAL_ROUTES['registration']}")
    print(f"{'Exam Hall Ticket':<22} | {'open hallticket':<18} | {PORTAL_ROUTES['hallticket']}")
    print(f"{'Student Profile':<22} | {'open profile':<18} | {PORTAL_ROUTES['profile']}")
    print(f"{'Faculty Feedback':<22} | {'open feedback':<18} | {PORTAL_ROUTES['feedback']}")
    print("=" * 70)
    print("Tip: Type any command above to open that section directly in Brave!\n")


def edit_styles():
    print(f"\nOpening custom stylesheet in Notepad...")
    subprocess.Popen(["notepad.exe", CUSTOM_CSS_PATH])
    print("Edit your CSS rules, press Ctrl+S to save, and reload portal to see changes!")


def interactive_cli():
    print("=" * 68)
    print("[GITAM] GStudent Master Controller (Native & Zero-Friction)")
    print(f"Student ID: {STUDENT_ID} | Profile: Brave (Profile 1)")
    print("=" * 68)
    print("Command Shortcuts:")
    print("  attendance / timetable          - Fetch & display live data in this terminal")
    print("  courses / grades / fee          - Fetch & display live data in this terminal")
    print("  assignments / profile           - Fetch & display live data in this terminal")
    print("  open [tab/page]                 - Open dashboard or section visually in Brave")
    print("  login / logout                  - Save or clear CLI session")
    print("  map                             - Display complete portal routes & structure")
    print("  style                           - Open custom CSS in Notepad to change portal look")
    print("  exit                            - Quit CLI")
    print("=" * 68)

    while True:
        try:
            raw = input("\ngitam> ").strip()
            if not raw:
                continue

            parts = raw.split()
            first_word = parts[0].lower()
            cmd = resolve_command(first_word)

            if cmd != first_word:
                print(f"[AUTO-CORRECT] '{first_word}' -> '{cmd}'")

            if cmd == "exit":
                print("Exiting GStudent Controller.")
                break

            elif cmd == "map":
                show_application_map()

            elif cmd == "login":
                interactive_login()

            elif cmd == "logout":
                print("[LOGOUT] Terminating active GStudent session...")
                for cookie_glob in ["Cookies", "Cookies-journal"]:
                    p = Path(PROFILE_DIR) / "Default" / "Network" / cookie_glob
                    if p.exists():
                        try:
                            p.unlink()
                        except Exception:
                            pass
                launch_brave_natively("https://gstudent.gitam.edu/Home/Logout")

            elif cmd == "style":
                edit_styles()

            elif cmd == "open":
                if len(parts) > 1:
                    target = raw[len(parts[0]):].strip().lower()
                    matched_route = PORTAL_ROUTES.get(target)
                    if not matched_route:
                        close = difflib.get_close_matches(target, list(PORTAL_ROUTES.keys()), n=1, cutoff=0.5)
                        if close:
                            matched_route = PORTAL_ROUTES[close[0]]
                    launch_brave_natively(matched_route or PORTAL_HOME)
                else:
                    launch_brave_natively(PORTAL_HOME)

            elif cmd in PORTAL_ROUTES:
                fetch_portal_info(cmd, PORTAL_ROUTES[cmd])

            elif cmd == "quiz":
                launch_brave_natively(PORTAL_ROUTES["courses"])

            elif cmd in ["download", "dl"]:
                print(f"[ACTION] Opening Courses page to download materials...")
                launch_brave_natively(PORTAL_ROUTES["courses"])

            elif cmd == "submit":
                print(f"[ACTION] Opening Assignments page...")
                launch_brave_natively(PORTAL_ROUTES["assignments"])

            elif cmd == "reg":
                launch_brave_natively(PORTAL_ROUTES["registration"])

            elif cmd == "help":
                show_application_map()

            else:
                close = difflib.get_close_matches(raw.lower(), list(PORTAL_ROUTES.keys()), n=1, cutoff=0.5)
                if close:
                    launch_brave_natively(PORTAL_ROUTES[close[0]])
                else:
                    launch_brave_natively(PORTAL_HOME)

        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")
            break
        except Exception as err:
            print(f"[ERROR] {err}")


def main():
    parser = argparse.ArgumentParser(description="GStudent Master Controller")
    parser.add_argument("command", nargs="?", default="cli", help="Command to run")
    parser.add_argument("--target", help="Specific target to open")

    args = parser.parse_args()

    if args.command == "open":
        route = PORTAL_ROUTES.get(args.target.lower()) if args.target else PORTAL_HOME
        launch_brave_natively(route)
    elif args.command == "login":
        interactive_login()
    elif args.command in PORTAL_ROUTES:
        fetch_portal_info(args.command, PORTAL_ROUTES[args.command])
    elif args.command == "map":
        show_application_map()
    elif args.command == "style":
        edit_styles()
    else:
        interactive_cli()


if __name__ == "__main__":
    main()
