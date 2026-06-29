from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, jsonify
import sqlite3, hashlib, os, io, random
from functools import wraps
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'eduplan_secret_2024'
DB = 'instance/eduplan.db'

PERIODS = [
    (1, '8:30', '9:30'),
    (2, '9:30', '10:25'),
    ('BREAK', '10:25', '10:35'),
    (3, '10:35', '11:30'),
    (4, '11:30', '12:25'),
    ('LUNCH', '12:25', '1:15'),
    (5, '1:15', '2:10'),
    (6, '2:10', '3:05'),
    (7, '3:05', '4:00'),
]
DAYS = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT']
WORK_PERIODS = [1,2,3,4,5,6,7]
SAT_PERIODS = [1,2,3,4]

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'user'
        );
        CREATE TABLE IF NOT EXISTS departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS teachers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            department_id INTEGER,
            FOREIGN KEY(department_id) REFERENCES departments(id)
        );
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            code TEXT,
            department_id INTEGER,
            subject_type TEXT DEFAULT 'theory',
            credits INTEGER DEFAULT 3,
            theory_hours INTEGER DEFAULT 3,
            lab_hours INTEGER DEFAULT 0,
            semester INTEGER DEFAULT 1,
            FOREIGN KEY(department_id) REFERENCES departments(id)
        );
        CREATE TABLE IF NOT EXISTS timetables (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            department_id INTEGER,
            semester TEXT,
            created_at TEXT,
            created_by INTEGER,
            class_advisor TEXT,
            class_chair TEXT,
            student_rep TEXT,
            FOREIGN KEY(department_id) REFERENCES departments(id)
        );
        CREATE TABLE IF NOT EXISTS timetable_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timetable_id INTEGER,
            day TEXT,
            period INTEGER,
            subject_id INTEGER,
            teacher_id INTEGER,
            is_lab INTEGER DEFAULT 0,
            lab_pair INTEGER DEFAULT 0,
            FOREIGN KEY(timetable_id) REFERENCES timetables(id),
            FOREIGN KEY(subject_id) REFERENCES subjects(id),
            FOREIGN KEY(teacher_id) REFERENCES teachers(id)
        );
    ''')
    # Default admin
    pw = hashlib.sha256('admin123'.encode()).hexdigest()
    try:
        c.execute("INSERT INTO users (username,password,role) VALUES ('admin',?,'admin')", (pw,))
    except:
        pass
    # Default teacher
    pw_t = hashlib.sha256('teacher123'.encode()).hexdigest()
    try:
        c.execute("INSERT INTO users (username,password,role) VALUES ('teacher',?,'teacher')", (pw_t,))
    except:
        pass
    # Sample departments
    for dept in ['Computer Science','Electronics','Mechanical','Civil']:
        try:
            c.execute("INSERT INTO departments (name) VALUES (?)", (dept,))
        except:
            pass
    conn.commit()
    conn.close()

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            flash('Admin access required.', 'danger')
            return role_redirect()
        return f(*args, **kwargs)
    return decorated

def role_required(*allowed_roles):
    """Restrict a route to one or more roles, e.g. @role_required('admin','teacher')"""
    def wrapper(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user_id' not in session:
                return redirect(url_for('login'))
            if session.get('role') not in allowed_roles:
                flash('You do not have permission to access that page.', 'danger')
                return role_redirect()
            return f(*args, **kwargs)
        return decorated
    return wrapper

def hash_pw(p): return hashlib.sha256(p.encode()).hexdigest()

# ─── AUTH ───────────────────────────────────────────────
@app.route('/')
def index(): return redirect(url_for('login'))

def role_redirect():
    """Send the logged-in user to the dashboard for their role."""
    role = session.get('role')
    if role == 'admin':
        return redirect(url_for('admin_dashboard'))
    elif role == 'teacher':
        return redirect(url_for('teacher_dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        u = request.form['username']
        p = request.form['password']
        role = request.form.get('role')
        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE username=? AND password=? AND role=?",
            (u, hash_pw(p), role)
        ).fetchone()
        conn.close()
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            return role_redirect()
        flash('Invalid username, password, or role.', 'danger')
    return render_template('login.html')

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        u = request.form['username']
        p = request.form['password']
        role = request.form.get('role', '')

        if role not in ('admin', 'teacher', 'student'):
            flash('Please select a valid role.', 'danger')
            return render_template('register.html')

        try:
            conn = get_db()
            conn.execute(
                "INSERT INTO users (username,password,role) VALUES (?,?,?)",
                (u, hash_pw(p), role)
            )
            conn.commit()
            conn.close()
            flash('Registered! Please login.', 'success')
            return redirect(url_for('login'))
        except:
            flash('Username already exists.', 'danger')
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ─── DASHBOARD ──────────────────────────────────────────
@app.route('/dashboard')
@login_required
def dashboard():
    """Legacy entry point - redirects to the correct role-based dashboard."""
    return role_redirect()

def _dashboard_data():
    conn = get_db()
    stats = {
        'teachers': conn.execute("SELECT COUNT(*) FROM teachers").fetchone()[0],
        'subjects': conn.execute("SELECT COUNT(*) FROM subjects").fetchone()[0],
        'timetables': conn.execute("SELECT COUNT(*) FROM timetables").fetchone()[0],
        'departments': conn.execute("SELECT COUNT(*) FROM departments").fetchone()[0],
    }
    recent = conn.execute("""
        SELECT t.id, t.semester, t.created_at, d.name as dept
        FROM timetables t JOIN departments d ON t.department_id=d.id
        ORDER BY t.id DESC LIMIT 5
    """).fetchall()
    conn.close()
    return stats, recent

@app.route('/admin_dashboard')
@role_required('admin')
def admin_dashboard():
    stats, recent = _dashboard_data()
    return render_template('admin_dashboard.html', stats=stats, recent=recent)

@app.route('/teacher_dashboard')
@role_required('admin', 'teacher')
def teacher_dashboard():
    stats, recent = _dashboard_data()
    return render_template('teacher_dashboard.html', stats=stats, recent=recent)



# ─── ADMIN PANEL ────────────────────────────────────────
@app.route('/admin')
@admin_required
def admin():
    conn = get_db()
    active_tab = request.args.get('tab', 'teachers')
    teacher_dept_id = request.args.get('teacher_dept', type=int)
    subject_dept_id = request.args.get('subject_dept', type=int)
    subject_sem = request.args.get('subject_sem')

    departments = conn.execute("SELECT * FROM departments").fetchall()

    if teacher_dept_id:
        teachers = conn.execute("SELECT t.*,d.name as dept FROM teachers t LEFT JOIN departments d ON t.department_id=d.id WHERE t.department_id=?", (teacher_dept_id,)).fetchall()
        teacher_dept_name = conn.execute("SELECT name FROM departments WHERE id=?", (teacher_dept_id,)).fetchone()['name']
    else:
        teachers = []
        teacher_dept_name = None

    if subject_dept_id and subject_sem:
        subjects = conn.execute("SELECT s.*,d.name as dept FROM subjects s LEFT JOIN departments d ON s.department_id=d.id WHERE s.department_id=? AND s.semester=?", (subject_dept_id, subject_sem)).fetchall()
        subject_dept_name = conn.execute("SELECT name FROM departments WHERE id=?", (subject_dept_id,)).fetchone()['name']
    else:
        subjects = []
        subject_dept_name = None

    users = conn.execute("SELECT id,username,role FROM users").fetchall()
    conn.close()
    return render_template('admin.html', teachers=teachers, subjects=subjects, departments=departments,
                            users=users, active_tab=active_tab,
                            teacher_dept_id=teacher_dept_id, teacher_dept_name=teacher_dept_name,
                            subject_dept_id=subject_dept_id, subject_dept_name=subject_dept_name,
                            subject_sem=subject_sem)

@app.route('/delete_user/<int:user_id>', methods=['POST'])
@admin_required
def delete_user(user_id):
    if user_id == session.get('user_id'):
        flash('You cannot delete your own account while logged in.', 'danger')
        return redirect(url_for('admin', tab='users'))
    conn = get_db()
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    flash('User deleted.', 'success')
    return redirect(url_for('admin', tab='users'))

@app.route('/admin/add_teacher', methods=['POST'])
@admin_required
def add_teacher():
    name = request.form['name']
    dept_id = request.form['department_id']
    redirect_dept = request.form.get('redirect_dept', dept_id)
    conn = get_db()
    conn.execute("INSERT INTO teachers (name,department_id) VALUES (?,?)", (name, dept_id))
    conn.commit()
    conn.close()
    flash('Teacher added!', 'success')
    return redirect(url_for('admin', tab='teachers', teacher_dept=redirect_dept))

@app.route('/admin/delete_teacher/<int:tid>')
@admin_required
def delete_teacher(tid):
    conn = get_db()
    conn.execute("DELETE FROM teachers WHERE id=?", (tid,))
    conn.commit()
    conn.close()
    flash('Teacher deleted.', 'info')
    tab = request.args.get('tab', 'teachers')
    teacher_dept = request.args.get('teacher_dept')
    return redirect(url_for('admin', tab=tab, teacher_dept=teacher_dept))

@app.route('/admin/add_subject', methods=['POST'])
@admin_required
def add_subject():
    f = request.form
    redirect_dept = f.get('redirect_dept', f['department_id'])
    redirect_sem = f.get('redirect_sem', f.get('semester', ''))
    conn = get_db()
    conn.execute("""INSERT INTO subjects (name,code,department_id,subject_type,credits,theory_hours,lab_hours,semester)
                    VALUES (?,?,?,?,?,?,?,?)""",
        (f['name'], f['code'], f['department_id'], f['subject_type'],
         f['credits'], f['theory_hours'], f.get('lab_hours',0), f.get('semester', 1)))
    conn.commit()
    conn.close()
    flash('Subject added!', 'success')
    return redirect(url_for('admin', tab='subjects', subject_dept=redirect_dept, subject_sem=redirect_sem))

@app.route('/admin/delete_subject/<int:sid>')
@admin_required
def delete_subject(sid):
    conn = get_db()
    conn.execute("DELETE FROM subjects WHERE id=?", (sid,))
    conn.commit()
    conn.close()
    flash('Subject deleted.', 'info')
    tab = request.args.get('tab', 'subjects')
    subject_dept = request.args.get('subject_dept')
    subject_sem = request.args.get('subject_sem')
    return redirect(url_for('admin', tab=tab, subject_dept=subject_dept, subject_sem=subject_sem))

@app.route('/admin/add_department', methods=['POST'])
@admin_required
def add_department():
    name = request.form['name']
    try:
        conn = get_db()
        conn.execute("INSERT INTO departments (name) VALUES (?)", (name,))
        conn.commit()
        conn.close()
        flash('Department added!', 'success')
    except:
        flash('Department already exists.', 'danger')
    return redirect(url_for('admin', tab='departments'))

@app.route('/admin/delete_department/<int:dept_id>')
@admin_required
def delete_department(dept_id):
    conn = get_db()
    conn.execute("DELETE FROM departments WHERE id=?", (dept_id,))
    conn.commit()
    conn.close()
    flash('Department deleted.', 'info')
    tab = request.args.get('tab', 'departments')
    return redirect(url_for('admin', tab=tab))

@app.route('/api/dept_data/<int:dept_id>')
@role_required('admin', 'teacher')
def dept_data(dept_id):
    semester = request.args.get('semester')
    conn = get_db()
    teachers = [dict(r) for r in conn.execute("SELECT id,name FROM teachers WHERE department_id=?", (dept_id,)).fetchall()]
    if semester:
        sem_num = ''.join(filter(str.isdigit, semester))
        subjects = [dict(r) for r in conn.execute(
            "SELECT id,name,code,subject_type,theory_hours,lab_hours,credits FROM subjects WHERE department_id=? AND semester=?",
            (dept_id, sem_num)).fetchall()]
    else:
        subjects = [dict(r) for r in conn.execute(
            "SELECT id,name,code,subject_type,theory_hours,lab_hours,credits FROM subjects WHERE department_id=?",
            (dept_id,)).fetchall()]
    conn.close()
    return jsonify({'teachers': teachers, 'subjects': subjects})

# ─── TIMETABLE GENERATOR ────────────────────────────────
@app.route('/generate', methods=['GET','POST'])
@role_required('admin', 'teacher')
def generate():
    conn = get_db()
    departments = conn.execute("SELECT * FROM departments").fetchall()
    if request.method == 'POST':
        dept_id = int(request.form['department_id'])
        semester = request.form['semester']
        class_advisor = request.form.get('class_advisor', '')
        class_chair = request.form.get('class_chair', '')
        student_rep = request.form.get('student_rep', '')

        assignments = {}  # subject_id -> {teacher_id, theory_h, lab_h, type}
        sem_num = ''.join(filter(str.isdigit, semester))
        subjects_raw = conn.execute("SELECT * FROM subjects WHERE department_id=? AND semester=?", (dept_id, sem_num)).fetchall()
        for s in subjects_raw:
            tid_key = f"teacher_{s['id']}"
            if tid_key in request.form and request.form[tid_key]:
                assignments[s['id']] = {
                    'teacher_id': int(request.form[tid_key]),
                    'theory_hours': s['theory_hours'],
                    'lab_hours': s['lab_hours'],
                    'subject_type': s['subject_type'],
                    'name': s['name'],
                }
        # Create timetable record
        cur = conn.execute("""INSERT INTO timetables
            (department_id,semester,created_at,created_by,class_advisor,class_chair,student_rep)
            VALUES (?,?,?,?,?,?,?)""",
            (dept_id, semester, datetime.now().strftime('%Y-%m-%d %H:%M'), session['user_id'],
             class_advisor, class_chair, student_rep))
        tt_id = cur.lastrowid
        conn.commit()
        # Generate schedule
        schedule = generate_schedule(assignments, tt_id, conn)
        conn.close()

        # ── Weekly Hours Validation (39 hours target) — informational only, never blocks ──
        EXPECTED_WEEKLY_HOURS = 39
        total_hours = 0
        for info in assignments.values():
            if info['subject_type'] == 'theory':
                total_hours += info['theory_hours']
            elif info['subject_type'] == 'lab':
                total_hours += info['lab_hours']
            else:
                total_hours += info['theory_hours'] + info['lab_hours']

        if total_hours == EXPECTED_WEEKLY_HOURS:
            flash(f'Timetable generated successfully! Total Hours: {total_hours} (Perfect)', 'success')
        elif total_hours < EXPECTED_WEEKLY_HOURS:
            flash(f'Timetable generated successfully! Total Hours: {total_hours} (Below Minimum)', 'warning')
        else:
            flash(f'Timetable generated successfully! Total Hours: {total_hours} (Above Limit)', 'warning')

        return redirect(url_for('view_timetable', tt_id=tt_id))
    conn.close()
    return render_template('generate.html', departments=departments)

SAT_GROUPS = [[1, 2], [3, 4]]
WEEKDAY_GROUPS = [[1, 2], [3, 4], [5, 6, 7]]


def generate_schedule(assignments, tt_id, conn):
    """Smart timetable generator with STRICT, continuous LAB block allocation."""

    teacher_busy = {}  # teacher_id -> set of (day, period)
    placed = []
    day_period_used = {d: set() for d in DAYS}

    def get_groups(day):
        return SAT_GROUPS if day == 'SAT' else WEEKDAY_GROUPS

    def can_place(teacher_id, day, period):
        return (day, period) not in teacher_busy.get(teacher_id, set())

    def place(teacher_id, day, period, subject_id, is_lab=0, lab_pair=0):
        teacher_busy.setdefault(teacher_id, set()).add((day, period))
        conn.execute("""INSERT INTO timetable_entries
            (timetable_id,day,period,subject_id,teacher_id,is_lab,lab_pair)
            VALUES (?,?,?,?,?,?,?)""",
            (tt_id, day, period, subject_id, teacher_id, is_lab, lab_pair))
        placed.append((day, period))
        day_period_used[day].add(period)

    def try_block_in_periods(teacher_id, day, periods, lab_h):
        """Find a single continuous window of EXACTLY lab_h free periods inside `periods`."""
        if lab_h > len(periods):
            return None
        window_starts = list(range(0, len(periods) - lab_h + 1))
        random.shuffle(window_starts)
        for w in window_starts:
            candidate = periods[w:w + lab_h]
            if all(p not in day_period_used[day] for p in candidate) and \
               all(can_place(teacher_id, day, p) for p in candidate):
                return candidate
        return None

    # ── STEP 1: DETECT LAB SUBJECTS & PLACE AS FULL CONTINUOUS BLOCKS ──
    for sub_id, info in assignments.items():
        if info['subject_type'] not in ('lab', 'theory_lab'):
            continue

        lab_h = int(info['lab_hours'] or 0)
        if lab_h <= 0:
            continue

        teacher_id = info['teacher_id']
        block_placed = False

        days_shuffled = DAYS[:]
        random.shuffle(days_shuffled)

        # Prefer a window that fits cleanly inside one break/lunch-free group
        # (e.g. [1,2], [3,4], [5,6,7]) so the lab never crosses BREAK/LUNCH.
        for day in days_shuffled:
            groups = get_groups(day)[:]
            random.shuffle(groups)
            for group in groups:
                candidate = try_block_in_periods(teacher_id, day, group, lab_h)
                if candidate:
                    for p in candidate:
                        place(teacher_id, day, p, sub_id, is_lab=1, lab_pair=candidate[0])
                    block_placed = True
                    break
            if block_placed:
                break

        # Fallback: lab_h is larger than any single group on every day.
        # Still allocate the FULL block (no partial/no split) by scanning the
        # day's entire period range as one continuous window.
        if not block_placed:
            for day in days_shuffled:
                periods = list(SAT_PERIODS if day == 'SAT' else WORK_PERIODS)
                candidate = try_block_in_periods(teacher_id, day, periods, lab_h)
                if candidate:
                    for p in candidate:
                        place(teacher_id, day, p, sub_id, is_lab=1, lab_pair=candidate[0])
                    block_placed = True
                    break

        # STRICT LOOP CONTROL: never silently skip/drop lab hours.
        if not block_placed:
            raise ValueError(
                f"LAB ALLOCATION FAILED for subject_id={sub_id}: "
                f"could not find {lab_h} continuous free periods for the assigned teacher. "
                f"Reduce conflicting assignments or free up a day with {lab_h} consecutive slots."
            )

    # ── STEP 2: PLACE THEORY HOURS (one period at a time) ──
    for sub_id, info in assignments.items():
        teacher_id = info['teacher_id']
        theory_h = info['theory_hours'] if info['subject_type'] != 'lab' else 0
        for _ in range(theory_h):
            days_shuffled = DAYS[:]
            random.shuffle(days_shuffled)
            placed_this_hour = False
            for day in days_shuffled:
                avail = [p for p in (SAT_PERIODS if day == 'SAT' else WORK_PERIODS)
                         if p not in day_period_used[day] and can_place(teacher_id, day, p)]
                if avail:
                    p = random.choice(avail)
                    place(teacher_id, day, p, sub_id, is_lab=0)
                    placed_this_hour = True
                    break
            if not placed_this_hour:
                raise ValueError(
                    f"THEORY ALLOCATION FAILED for subject_id={sub_id}: "
                    f"no free period left for the assigned teacher."
                )

    # ── STEP 3: FINAL VALIDATION — assigned hours must EXACTLY match required hours ──
    rows = conn.execute(
        """SELECT subject_id, is_lab, COUNT(*) as cnt FROM timetable_entries
           WHERE timetable_id=? GROUP BY subject_id, is_lab""",
        (tt_id,)
    ).fetchall()
    assigned = {}
    for r in rows:
        assigned.setdefault(r['subject_id'], {'lab': 0, 'theory': 0})
        if r['is_lab']:
            assigned[r['subject_id']]['lab'] = r['cnt']
        else:
            assigned[r['subject_id']]['theory'] = r['cnt']

    for sub_id, info in assignments.items():
        required_lab = int(info['lab_hours'] or 0) if info['subject_type'] in ('lab', 'theory_lab') else 0
        required_theory = int(info['theory_hours'] or 0) if info['subject_type'] != 'lab' else 0
        got = assigned.get(sub_id, {'lab': 0, 'theory': 0})

        if got['lab'] != required_lab:
            raise ValueError(
                f"VALIDATION FAILED — LAB hour mismatch for subject_id={sub_id}: "
                f"required {required_lab}, assigned {got['lab']}"
            )
        if got['theory'] != required_theory:
            raise ValueError(
                f"VALIDATION FAILED — THEORY hour mismatch for subject_id={sub_id}: "
                f"required {required_theory}, assigned {got['theory']}"
            )

    conn.commit()
    return placed

# ─── VIEW TIMETABLE ─────────────────────────────────────
@app.route('/timetable/<int:tt_id>')
@login_required
def view_timetable(tt_id):
    conn = get_db()
    tt = conn.execute("""SELECT t.*,d.name as dept FROM timetables t
                         JOIN departments d ON t.department_id=d.id WHERE t.id=?""", (tt_id,)).fetchone()
    if not tt:
        flash('Timetable not found.', 'danger')
        return redirect(url_for('dashboard'))
    entries = conn.execute("""SELECT te.*,s.name as sub_name,s.code,tc.name as teacher_name
                              FROM timetable_entries te
                              JOIN subjects s ON te.subject_id=s.id
                              JOIN teachers tc ON te.teacher_id=tc.id
                              WHERE te.timetable_id=?""", (tt_id,)).fetchall()
    conn.close()
    # Build grid
    grid = {day: {} for day in DAYS}
    for e in entries:
        grid[e['day']][e['period']] = e
    return render_template('timetable.html', tt=tt, grid=grid, periods=PERIODS, days=DAYS)

@app.route('/timetables')
@role_required('admin', 'teacher')
def all_timetables():
    conn = get_db()
    tts = conn.execute("""SELECT t.*,d.name as dept FROM timetables t
                          JOIN departments d ON t.department_id=d.id
                          ORDER BY t.id DESC""").fetchall()
    conn.close()
    return render_template('timetables.html', tts=tts)

@app.route('/timetable/delete/<int:tt_id>')
@role_required('admin')
def delete_timetable(tt_id):
    conn = get_db()
    conn.execute("DELETE FROM timetable_entries WHERE timetable_id=?", (tt_id,))
    conn.execute("DELETE FROM timetables WHERE id=?", (tt_id,))
    conn.commit()
    conn.close()
    flash('Timetable deleted.', 'info')
    return redirect(url_for('all_timetables'))

# ─── TEACHER VIEW ────────────────────────────────────────
@app.route('/teacher_view')
@role_required('admin', 'teacher')
def teacher_view():
    conn = get_db()
    departments = conn.execute("SELECT * FROM departments").fetchall()
    selected_dept_id = request.args.get('dept', type=int)

    if selected_dept_id:
        teachers = conn.execute(
            "SELECT t.*,d.name as dept FROM teachers t LEFT JOIN departments d ON t.department_id=d.id WHERE t.department_id=?",
            (selected_dept_id,)
        ).fetchall()
    else:
        teachers = conn.execute(
            "SELECT t.*,d.name as dept FROM teachers t LEFT JOIN departments d ON t.department_id=d.id"
        ).fetchall()

    conn.close()
    return render_template('teacher_view.html', teachers=teachers, departments=departments, selected_dept_id=selected_dept_id)

@app.route('/teacher_view/<int:teacher_id>')
@role_required('admin', 'teacher')
def teacher_schedule(teacher_id):
    conn = get_db()
    teacher = conn.execute("SELECT t.*,d.name as dept FROM teachers t LEFT JOIN departments d ON t.department_id=d.id WHERE t.id=?", (teacher_id,)).fetchone()
    entries = conn.execute("""SELECT te.*,s.name as sub_name,s.code,tt.semester,d.name as dept
                              FROM timetable_entries te
                              JOIN subjects s ON te.subject_id=s.id
                              JOIN timetables tt ON te.timetable_id=tt.id
                              JOIN departments d ON tt.department_id=d.id
                              WHERE te.teacher_id=?""", (teacher_id,)).fetchall()
    conn.close()
    grid = {day: {} for day in DAYS}
    for e in entries:
        grid[e['day']][e['period']] = e
    return render_template('teacher_schedule.html', teacher=teacher, grid=grid, periods=PERIODS, days=DAYS)

# ─── PDF DOWNLOAD (Official College Format) ─────────────
def _subject_abbr(name):
    """Build a short abbreviation from a subject name, e.g. 'Cloud Computing' -> 'CC'."""
    words = [w for w in name.split() if w]
    abbr = ''.join(w[0] for w in words).upper()
    return abbr[:5] if abbr else 'SUB'

@app.route('/timetable/<int:tt_id>/pdf')
@role_required('admin', 'teacher')
def download_pdf(tt_id):
    conn = get_db()
    tt = conn.execute("""SELECT t.*,d.name as dept FROM timetables t
                         JOIN departments d ON t.department_id=d.id WHERE t.id=?""", (tt_id,)).fetchone()
    if not tt:
        conn.close()
        flash('Timetable not found.', 'danger')
        return redirect(url_for('dashboard'))

    entries = conn.execute("""SELECT te.*,s.name as sub_name,s.code,s.credits,s.theory_hours,s.lab_hours,
                                      s.subject_type,tc.name as teacher_name,tc.id as teacher_id
                              FROM timetable_entries te
                              JOIN subjects s ON te.subject_id=s.id
                              JOIN teachers tc ON te.teacher_id=tc.id
                              WHERE te.timetable_id=?""", (tt_id,)).fetchall()

    sem_num = ''.join(filter(str.isdigit, tt['semester'] or '')) or None
    if sem_num:
        subject_rows = conn.execute(
            "SELECT * FROM subjects WHERE department_id=? AND semester=?",
            (tt['department_id'], sem_num)).fetchall()
    else:
        subject_rows = conn.execute(
            "SELECT * FROM subjects WHERE department_id=?", (tt['department_id'],)).fetchall()
    conn.close()

    # ── Build timetable grid ──
    grid = {day: {} for day in DAYS}
    for e in entries:
        grid[e['day']][e['period']] = e

    # ── Map subject_id -> assigned teacher name (from entries, since that's what was actually scheduled) ──
    subj_teacher_map = {}
    for e in entries:
        subj_teacher_map[e['subject_id']] = e['teacher_name']

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4),
                            leftMargin=1.3*cm, rightMargin=1.3*cm,
                            topMargin=1*cm, bottomMargin=1*cm)
    styles = getSampleStyleSheet()
    story = []

    # ════════════════════════════════════════════
    # HEADER — left logo, college info, right logo
    # ════════════════════════════════════════════
    logo_path = os.path.join(app.root_path, 'static', 'logo.png')
    has_logo = os.path.isfile(logo_path)

    cname_style = ParagraphStyle('cname', parent=styles['Normal'], fontSize=15, fontName='Helvetica-Bold',
                                  alignment=TA_CENTER, textColor=colors.HexColor('#111111'), leading=18)
    csub_style = ParagraphStyle('csub', parent=styles['Normal'], fontSize=9, alignment=TA_CENTER,
                                 textColor=colors.HexColor('#333333'), leading=13)
    dept_style = ParagraphStyle('dept', parent=styles['Normal'], fontSize=10.5, fontName='Helvetica-Bold',
                                 alignment=TA_CENTER, textColor=colors.HexColor('#1a237e'), leading=14, spaceBefore=2)

    college_block = [
        Paragraph("St. Peter's College of Engineering and Technology", cname_style),
        Paragraph(f"DEPARTMENT OF {tt['dept'].upper()}", dept_style),
        Paragraph("(An Autonomous Institution)<br/>Affiliated to Anna University&nbsp;&nbsp;|&nbsp;&nbsp;Approved by AICTE<br/>Avadi, Chennai &ndash; 600 054", csub_style),
    ]

    if has_logo:
        left_logo = Image(logo_path, width=1.8*cm, height=1.8*cm)
        right_logo = Image(logo_path, width=1.8*cm, height=1.8*cm)
    else:
        left_logo = Paragraph("", styles['Normal'])
        right_logo = Paragraph("", styles['Normal'])

    header_table = Table([[left_logo, college_block, right_logo]],
                          colWidths=[2.5*cm, 21*cm, 2.5*cm])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('ALIGN', (0,0), (0,0), 'CENTER'),
        ('ALIGN', (2,0), (2,0), 'CENTER'),
        ('BOX', (0,0), (-1,-1), 1.2, colors.HexColor('#999999')),
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 0.3*cm))

    # ── Sub-header line: Year / Semester / Block info ──
    info_style = ParagraphStyle('info', parent=styles['Normal'], fontSize=9.5, alignment=TA_CENTER,
                                 textColor=colors.HexColor('#222222'), fontName='Helvetica-Bold')
    story.append(Paragraph(f"TIMETABLE &nbsp;&nbsp;|&nbsp;&nbsp; SEMESTER: {tt['semester']} &nbsp;&nbsp;|&nbsp;&nbsp; GENERATED: {tt['created_at']}", info_style))
    story.append(Spacer(1, 0.35*cm))

    # ════════════════════════════════════════════
    # TIMETABLE GRID — FIXED STRUCTURE (non-negotiable):
    # P1 | P2 | BREAK | P3 | P4 | LUNCH | P5 | P6 | P7
    # BREAK and LUNCH are ALWAYS shown as their own columns.
    # ════════════════════════════════════════════
    period_headers = []
    for p in PERIODS:
        if p[0] == 'BREAK':
            period_headers.append(Paragraph(f"<b>BREAK</b><br/>10.25-10.35",
                                   ParagraphStyle('phb', fontSize=6.5, alignment=TA_CENTER, textColor=colors.HexColor('#8d6e00'), leading=8)))
        elif p[0] == 'LUNCH':
            period_headers.append(Paragraph(f"<b>LUNCH</b><br/>12.25-1.15",
                                   ParagraphStyle('phl', fontSize=6.5, alignment=TA_CENTER, textColor=colors.HexColor('#880e4f'), leading=8)))
        else:
            period_headers.append(Paragraph(f"<b>P{p[0]}</b><br/>{p[1]}-{p[2]}",
                                   ParagraphStyle('ph', fontSize=7.5, alignment=TA_CENTER, textColor=colors.HexColor('#111111'))))

    data = [['Day'] + period_headers]

    for day in DAYS:
        row = [Paragraph(f"<b>{day}</b>", ParagraphStyle('dy', fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor('#111111')))]
        for p in PERIODS:
            if p[0] == 'BREAK':
                row.append(Paragraph("<b>BREAK</b>", ParagraphStyle('brk', fontSize=7, alignment=TA_CENTER, textColor=colors.HexColor('#8d6e00'))))
                continue
            if p[0] == 'LUNCH':
                row.append(Paragraph("<b>LUNCH</b>", ParagraphStyle('lun', fontSize=7, alignment=TA_CENTER, textColor=colors.HexColor('#880e4f'))))
                continue
            pnum = p[0]
            if day == 'SAT' and pnum not in SAT_PERIODS:
                row.append(Paragraph("&mdash;", ParagraphStyle('dash', fontSize=8, alignment=TA_CENTER, textColor=colors.HexColor('#999999'))))
            elif pnum in grid[day]:
                e = grid[day][pnum]
                abbr = _subject_abbr(e['sub_name'])
                if e['is_lab']:
                    cell_text = f"<b>{abbr} LAB</b><br/>{e['teacher_name']}"
                else:
                    cell_text = f"<b>{abbr}</b><br/>{e['teacher_name']}"
                cell_color = colors.HexColor('#b71c1c') if e['is_lab'] else colors.HexColor('#111111')
                row.append(Paragraph(cell_text, ParagraphStyle('cell', fontSize=7, alignment=TA_CENTER, textColor=cell_color, leading=9)))
            else:
                row.append(Paragraph("", ParagraphStyle('blank', fontSize=7, alignment=TA_CENTER)))
        data.append(row)

    # Column widths: Day, P1, P2, BREAK(narrow), P3, P4, LUNCH(narrow), P5, P6, P7
    col_widths = [1.5*cm, 2.7*cm, 2.7*cm, 1.7*cm, 2.7*cm, 2.7*cm, 1.7*cm, 2.7*cm, 2.7*cm, 2.7*cm]
    t = Table(data, colWidths=col_widths, repeatRows=1)

    break_col_idx = 3   # 0=Day,1=P1,2=P2,3=BREAK
    lunch_col_idx = 6   # 4=P3,5=P4,6=LUNCH

    t.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#eeeeee')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.HexColor('#111111')),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,0), 8),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('GRID', (0,0), (-1,-1), 0.6, colors.HexColor('#999999')),
        ('BACKGROUND', (0,1), (0,-1), colors.HexColor('#f5f5f5')),
        ('FONTNAME', (0,1), (0,-1), 'Helvetica-Bold'),
        ('TOPPADDING', (0,0), (-1,-1), 5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 5),
        # BREAK column highlight (header + all rows)
        ('BACKGROUND', (break_col_idx,0), (break_col_idx,-1), colors.HexColor('#fff8e1')),
        # LUNCH column highlight (header + all rows)
        ('BACKGROUND', (lunch_col_idx,0), (lunch_col_idx,-1), colors.HexColor('#fce4ec')),
    ]))
    story.append(t)
    story.append(Spacer(1, 0.5*cm))

    # ════════════════════════════════════════════
    # SUBJECT DETAILS TABLE
    # ════════════════════════════════════════════
    subj_title_style = ParagraphStyle('st', parent=styles['Normal'], fontSize=10.5, fontName='Helvetica-Bold',
                                       textColor=colors.HexColor('#111111'))
    story.append(Paragraph("SUBJECT DETAILS", subj_title_style))
    story.append(Spacer(1, 0.15*cm))

    sub_header_style = ParagraphStyle('sh', fontSize=8, alignment=TA_CENTER, textColor=colors.HexColor('#111111'), fontName='Helvetica-Bold')
    sub_cell_style = ParagraphStyle('sc', fontSize=8, alignment=TA_CENTER, textColor=colors.HexColor('#111111'))
    sub_cell_left = ParagraphStyle('scl', fontSize=8, alignment=TA_LEFT, textColor=colors.HexColor('#111111'))

    subj_data = [[
        Paragraph('SUB CODE', sub_header_style),
        Paragraph('SUBJECT NAME', sub_header_style),
        Paragraph('SUBJECT ABBR', sub_header_style),
        Paragraph('CREDITS', sub_header_style),
        Paragraph('NO. OF PERIODS<br/>(Theory + Lab)', sub_header_style),
        Paragraph('FACULTY NAME with Dept', sub_header_style),
    ]]

    for idx, s in enumerate(subject_rows, start=1):
        code = s['code'] if s['code'] else f"S{idx:03d}"
        abbr = _subject_abbr(s['name'])
        if s['subject_type'] == 'theory':
            periods = f"{s['theory_hours']}+0"
        elif s['subject_type'] == 'lab':
            periods = f"0+{s['lab_hours']}"
        else:
            periods = f"{s['theory_hours']}+{s['lab_hours']}"
        faculty = subj_teacher_map.get(s['id'], '—')
        subj_data.append([
            Paragraph(code, sub_cell_style),
            Paragraph(s['name'], sub_cell_left),
            Paragraph(abbr, sub_cell_style),
            Paragraph(str(s['credits']), sub_cell_style),
            Paragraph(periods, sub_cell_style),
            Paragraph(f"{faculty}, {tt['dept']}" if faculty != '—' else '—', sub_cell_left),
        ])

    if len(subj_data) == 1:
        subj_data.append([Paragraph('No subjects found for this department/semester.', sub_cell_style)] + ['']*5)

    subj_col_widths = [2.2*cm, 6*cm, 2.8*cm, 2.2*cm, 3.5*cm, 7.3*cm]
    subj_table = Table(subj_data, colWidths=subj_col_widths, repeatRows=1)
    subj_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#eeeeee')),
        ('GRID', (0,0), (-1,-1), 0.6, colors.HexColor('#999999')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('TOPPADDING', (0,0), (-1,-1), 5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(subj_table)
    story.append(Spacer(1, 0.5*cm))

    # ════════════════════════════════════════════
    # BOTTOM INFO — Class Advisor / Chairperson / Student Reps
    # ════════════════════════════════════════════
    bottom_label_style = ParagraphStyle('bl', fontSize=8, fontName='Helvetica-Bold',
                                         textColor=colors.HexColor('#444444'))
    bottom_value_style = ParagraphStyle('bv', fontSize=9, textColor=colors.HexColor('#111111'), spaceBefore=2)

    advisor = tt['class_advisor'] or '—'
    chair = tt['class_chair'] or '—'
    rep = tt['student_rep'] or '—'

    bottom_data = [
        [Paragraph('CLASS ADVISOR', bottom_label_style), Paragraph('STUDENT REPRESENTATIVES', bottom_label_style)],
        [Paragraph(advisor, bottom_value_style), Paragraph(rep, bottom_value_style)],
        [Paragraph('CLASS COMMITTEE CHAIRPERSON', bottom_label_style), Paragraph('', bottom_label_style)],
        [Paragraph(chair, bottom_value_style), Paragraph('', bottom_value_style)],
    ]
    bottom_table = Table(bottom_data, colWidths=[12*cm, 12*cm])
    bottom_table.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 0.6, colors.HexColor('#999999')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('LEFTPADDING', (0,0), (-1,-1), 10),
    ]))
    story.append(bottom_table)

    doc.build(story)
    buf.seek(0)
    filename = f"Timetable_{tt['dept']}_{tt['semester']}.pdf".replace(' ','_')
    return send_file(buf, mimetype='application/pdf', as_attachment=True, download_name=filename)

if __name__ == '__main__':
    os.makedirs('instance', exist_ok=True)
    init_db()
    app.run(debug=True)