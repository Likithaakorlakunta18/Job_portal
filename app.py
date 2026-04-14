import os
import sqlite3
import smtplib
import uuid

from flask import Flask, render_template, request, redirect, session, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from email.mime.text import MIMEText

app = Flask(__name__)
app.secret_key = "secret123"

# 📁 Upload folder
UPLOAD_FOLDER = "uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# 🔗 DB connection
def connect_db():
    return sqlite3.connect("database.db")

# 📧 EMAIL FUNCTION
def send_email(username, job_title):
    sender_email = "yourgmail@gmail.com"
    sender_password = "your_app_password"

    receiver_email = "admin@gmail.com"

    subject = "New Job Application 🚀"
    body = f"""
New Application Received

User: {username}
Job: {job_title}

Check admin panel.
"""

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = sender_email
    msg["To"] = receiver_email

    try:
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(sender_email, sender_password)
        server.send_message(msg)
        server.quit()
    except Exception as e:
        print("Email failed:", e)

# 🧱 CREATE TABLES
def create_tables():
    conn = connect_db()
    cur = conn.cursor()

    # USERS
    cur.execute('''CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        password TEXT,
        email TEXT
    )''')

    # JOBS
    cur.execute('''CREATE TABLE IF NOT EXISTS jobs(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        company TEXT,
        location TEXT,
        salary TEXT,
        description TEXT,
        logo TEXT
    )''')

    # APPLICATIONS
    cur.execute('''CREATE TABLE IF NOT EXISTS applications(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        job_id INTEGER,
        resume TEXT
    )''')

    conn.commit()
    conn.close()

create_tables()

# 🏠 HOME + FILTER
@app.route("/", methods=["GET", "POST"])
def home():
    conn = connect_db()
    cur = conn.cursor()

    if request.method == "POST":
        title = request.form.get("title", "")
        location = request.form.get("location", "")
        salary = request.form.get("salary", "")

        cur.execute("""
            SELECT * FROM jobs
            WHERE title LIKE ?
            AND location LIKE ?
            AND salary LIKE ?
        """, (
            '%' + title + '%',
            '%' + location + '%',
            '%' + salary + '%'
        ))
    else:
        cur.execute("SELECT * FROM jobs")

    jobs = cur.fetchall()
    conn.close()

    return render_template("index.html", jobs=jobs)

# 📝 REGISTER
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = generate_password_hash(request.form["password"])
        email = request.form["email"]

        conn = connect_db()
        cur = conn.cursor()

        cur.execute("INSERT INTO users(username, password, email) VALUES(?,?,?)",
                    (username, password, email))

        conn.commit()
        conn.close()

        return redirect("/login")

    return render_template("register.html")

# 🔐 LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = connect_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE username=?", (username,))
        user = cur.fetchone()
        conn.close()

        if user and check_password_hash(user[2], password):
            session["user"] = username

            if username == "admin":
                return redirect("/admin")

            return redirect("/dashboard")

        return "Invalid credentials ❌"

    return render_template("login.html")

# 🧑‍💼 DASHBOARD (POST JOB)
@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    if "user" not in session:
        return redirect("/login")

    if request.method == "POST":
        title = request.form["title"]
        company = request.form["company"]
        location = request.form["location"]
        salary = request.form["salary"]
        description = request.form["description"]

        file = request.files.get("logo")

        filename = None
        if file and file.filename != "":
            filename = file.filename
            filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(filepath)

        conn = connect_db()
        cur = conn.cursor()

        cur.execute("""
            INSERT INTO jobs(title, company, location, salary, description, logo)
            VALUES(?,?,?,?,?,?)
        """, (title, company, location, salary, description, filename))

        conn.commit()
        conn.close()

        return redirect("/")

    return render_template("dashboard.html")

# 📄 JOB DETAILS
@app.route("/job/<int:job_id>")
def job_detail(job_id):
    conn = connect_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM jobs WHERE id=?", (job_id,))
    job = cur.fetchone()
    conn.close()

    return render_template("job_details.html", job=job)

# 📤 APPLY JOB
@app.route("/apply/<int:job_id>", methods=["GET", "POST"])
def apply(job_id):
    if "user" not in session:
        return redirect("/login")

    if request.method == "POST":
        file = request.files["resume"]

        filename = file.filename
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(filepath)

        conn = connect_db()
        cur = conn.cursor()

        cur.execute("INSERT INTO applications(username, job_id, resume) VALUES(?,?,?)",
                    (session["user"], job_id, filename))

        cur.execute("SELECT title FROM jobs WHERE id=?", (job_id,))
        job = cur.fetchone()

        conn.commit()
        conn.close()

        send_email(session["user"], job[0])

        return redirect("/")

    return render_template("apply.html", job_id=job_id)

# 👨‍💼 ADMIN PANEL
@app.route("/admin")
def admin():
    if "user" not in session or session["user"] != "admin":
        return "Access Denied ❌"

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("SELECT * FROM users")
    users = cur.fetchall()

    cur.execute("SELECT * FROM jobs")
    jobs = cur.fetchall()

    cur.execute("""
        SELECT applications.id,
               applications.username,
               jobs.title,
               applications.resume
        FROM applications
        JOIN jobs ON applications.job_id = jobs.id
    """)
    applications = cur.fetchall()

    conn.close()

    return render_template("admin.html",
                           users=users,
                           jobs=jobs,
                           applications=applications)

# 📥 DOWNLOAD FILE
@app.route("/download/<filename>")
def download(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename, as_attachment=True)

# 🖼️ SERVE UPLOADS
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# 🚪 LOGOUT
@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect("/")

# ▶️ RUN
if __name__ == "__main__":
    app.run(debug=True)