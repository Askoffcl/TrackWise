from flask import Flask, render_template, request, redirect, session, flash
from flask_session import Session
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from functools import wraps

app = Flask(__name__)
app.secret_key = "change-this-secret-key-before-deploying"

app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

DATABASE = "project.db"


def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in first.")
            return redirect("/login")
        return f(*args, **kwargs)
    return decorated_function


def init_db():
    conn = get_db_connection()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            hash TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            company TEXT NOT NULL,
            role TEXT NOT NULL,
            status TEXT NOT NULL,
            date_applied TEXT NOT NULL,
            notes TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
        """
    )
    conn.commit()
    conn.close()


@app.route("/")
@login_required
def dashboard():
    status_filter = request.args.get("status", "").strip()

    conn = get_db_connection()

    if status_filter:
        applications = conn.execute(
            """
            SELECT * FROM applications
            WHERE user_id = ? AND status = ?
            ORDER BY date_applied DESC, id DESC
            """,
            (session["user_id"], status_filter)
        ).fetchall()
    else:
        applications = conn.execute(
            """
            SELECT * FROM applications
            WHERE user_id = ?
            ORDER BY date_applied DESC, id DESC
            """,
            (session["user_id"],)
        ).fetchall()

    counts = {
        "total": conn.execute(
            "SELECT COUNT(*) FROM applications WHERE user_id = ?",
            (session["user_id"],)
        ).fetchone()[0],
        "applied": conn.execute(
            "SELECT COUNT(*) FROM applications WHERE user_id = ? AND status = ?",
            (session["user_id"], "Applied")
        ).fetchone()[0],
        "interview": conn.execute(
            "SELECT COUNT(*) FROM applications WHERE user_id = ? AND status = ?",
            (session["user_id"], "Interview")
        ).fetchone()[0],
        "rejected": conn.execute(
            "SELECT COUNT(*) FROM applications WHERE user_id = ? AND status = ?",
            (session["user_id"], "Rejected")
        ).fetchone()[0],
        "selected": conn.execute(
            "SELECT COUNT(*) FROM applications WHERE user_id = ? AND status = ?",
            (session["user_id"], "Selected")
        ).fetchone()[0],
    }

    conn.close()

    return render_template(
        "dashboard.html",
        applications=applications,
        counts=counts,
        current_filter=status_filter
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirmation = request.form.get("confirmation", "")

        if not username or not password or not confirmation:
            flash("Please fill in all fields.")
            return redirect("/register")

        if password != confirmation:
            flash("Passwords do not match.")
            return redirect("/register")

        if len(password) < 6:
            flash("Password should be at least 6 characters long.")
            return redirect("/register")

        hashed_password = generate_password_hash(password)

        try:
            conn = get_db_connection()
            conn.execute(
                "INSERT INTO users (username, hash) VALUES (?, ?)",
                (username, hashed_password)
            )
            conn.commit()
            conn.close()
        except sqlite3.IntegrityError:
            flash("That username already exists.")
            return redirect("/register")

        flash("Registered successfully. Please log in.")
        return redirect("/login")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        session.clear()

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        conn = get_db_connection()
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()
        conn.close()

        if user is None or not check_password_hash(user["hash"], password):
            flash("Invalid username or password.")
            return redirect("/login")

        session["user_id"] = user["id"]
        session["username"] = user["username"]
        flash("Welcome back!")
        return redirect("/")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.")
    return redirect("/login")


@app.route("/add", methods=["GET", "POST"])
@login_required
def add_application():
    if request.method == "POST":
        company = request.form.get("company", "").strip()
        role = request.form.get("role", "").strip()
        status = request.form.get("status", "").strip()
        date_applied = request.form.get("date_applied", "").strip()
        notes = request.form.get("notes", "").strip()

        if not company or not role or not status or not date_applied:
            flash("Please fill in all required fields.")
            return redirect("/add")

        conn = get_db_connection()
        conn.execute(
            """
            INSERT INTO applications (user_id, company, role, status, date_applied, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (session["user_id"], company, role, status, date_applied, notes)
        )
        conn.commit()
        conn.close()

        flash("Application added successfully.")
        return redirect("/")

    return render_template("add_application.html")


@app.route("/edit/<int:id>", methods=["GET", "POST"])
@login_required
def edit_application(id):
    conn = get_db_connection()
    application = conn.execute(
        "SELECT * FROM applications WHERE id = ? AND user_id = ?",
        (id, session["user_id"])
    ).fetchone()

    if application is None:
        conn.close()
        flash("Application not found.")
        return redirect("/")

    if request.method == "POST":
        company = request.form.get("company", "").strip()
        role = request.form.get("role", "").strip()
        status = request.form.get("status", "").strip()
        date_applied = request.form.get("date_applied", "").strip()
        notes = request.form.get("notes", "").strip()

        if not company or not role or not status or not date_applied:
            conn.close()
            flash("Please fill in all required fields.")
            return redirect(f"/edit/{id}")

        conn.execute(
            """
            UPDATE applications
            SET company = ?, role = ?, status = ?, date_applied = ?, notes = ?
            WHERE id = ? AND user_id = ?
            """,
            (company, role, status, date_applied, notes, id, session["user_id"])
        )
        conn.commit()
        conn.close()

        flash("Application updated successfully.")
        return redirect("/")

    conn.close()
    return render_template("edit_application.html", application=application)


@app.route("/delete/<int:id>", methods=["POST"])
@login_required
def delete_application(id):
    conn = get_db_connection()
    conn.execute(
        "DELETE FROM applications WHERE id = ? AND user_id = ?",
        (id, session["user_id"])
    )
    conn.commit()
    conn.close()

    flash("Application deleted.")
    return redirect("/")


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
