from dotenv import load_dotenv
import os
import requests
import resend

load_dotenv(override=True)

resend.api_key = os.getenv("RESEND_API_KEY")
print("--> LOADED KEY PREFIX:", str(resend.api_key)[:6])

from bs4 import BeautifulSoup
from cs50 import SQL
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from helpers import login_required, error, validate
from quiz.routes import quiz_bp

# Configure Application
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "EFGBVMU_LFZ_gps_mpdbm_qspkfdu")

# Use DATABASE_URL if set (e.g., Neon PostgreSQL), falling back to local SQLite
db_url = os.environ.get("DATABASE_URL") or "sqlite:///quiz.db"
db = SQL(db_url)
app.config["DB"] = db

# Register Quiz Matrix under /quiz
app.register_blueprint(quiz_bp, url_prefix="/quiz")


@app.route("/")
@login_required
def home():
    use = db.execute("SELECT username FROM users WHERE id = ?", session["user_id"])
    if not use:
        session.clear()
        return redirect("/login")

    user = use[0]["username"]
    sites = [
        {
            "name": "Quiz Matrix",
            "description": "Create, edit, and play quizzes with live scoreboards.",
            "url": url_for("quiz.home"),
            "badge": "Live",
        },
        {
            "name": "SD Card Image Recovery",
            "description": "Best-effort photo recovery from camera SD card images.",
            "url": "/recover",
            "badge": "Coming Soon",
        },
    ]
    return render_template("hub.html", user=user, sites=sites)


@app.route("/hub")
@login_required
def hub():
    return redirect("/")


@app.route("/me", methods=["GET", "POST"])
@login_required
def me():
    if request.method == "POST":
        new_username = request.form.get("username")
        logo_url = request.form.get("logo_url")

        if new_username:
            existing = db.execute(
                "SELECT id FROM users WHERE username = ? AND id != ?",
                new_username,
                session["user_id"],
            )
            if existing:
                flash("Username is already taken.")
                return redirect("/me")
            db.execute(
                "UPDATE users SET username = ? WHERE id = ?",
                new_username,
                session["user_id"],
            )

        if logo_url:
            db.execute(
                "UPDATE users SET logo_url = ? WHERE id = ?",
                logo_url,
                session["user_id"],
            )

        flash("Profile updated successfully!")
        return redirect("/me")

    user = db.execute(
        "SELECT id, username, logo_url, is_admin FROM users WHERE id = ?",
        session["user_id"],
    )[0]
    my_quizzes = db.execute(
        "SELECT id, title, description FROM quizzes WHERE user_id = ? ORDER BY id DESC",
        session["user_id"],
    )

    return render_template("me.html", user=user, quizzes=my_quizzes)


@app.route("/login", methods=["GET", "POST"])
def login():
    session.clear()
    if request.method == "POST":
        username, password, err = validate()
        if err:
            return error(err=err)
        user = db.execute("SELECT * FROM users WHERE username = ?", username)
        if not user:
            return error(err="Invalid user")
        hashtag = user[0]["hash"]
        if not check_password_hash(hashtag, password):
            return error(err="Your password doesn't match")
        session["user_id"] = user[0]["id"]
        return redirect("/")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    session.clear()
    if request.method == "POST":
        username, password, err = validate()
        if err:
            return error(err=err)
        user = db.execute("SELECT COUNT(*) FROM users WHERE username = ?", username)
        if user[0]["COUNT(*)"] > 0:
            return error(err="Sorry, but this username has been already taken.")
        hashed = generate_password_hash(password)
        user_id = db.execute(
            "INSERT INTO users(username, hash) VALUES (?, ?)", username, hashed
        )
        session["user_id"] = user_id
        return redirect("/")
    return render_template("register.html")


@app.route("/leave", methods=["GET", "POST"])
@login_required
def leave():
    if request.method == "POST":
        confirmation = request.form.get("confirmation")
        password = request.form.get("password")

        if confirmation != "DELETE" or not password:
            flash("Type DELETE and enter your password to confirm.")
            return redirect("/leave")

        user = db.execute("SELECT hash FROM users WHERE id = ?", session["user_id"])[0]
        if not check_password_hash(user["hash"], password):
            flash("Incorrect password.")
            return redirect("/leave")

        db.execute("DELETE FROM users WHERE id = ?", session["user_id"])
        session.clear()
        flash("Your account and all associated data have been permanently deleted.")
        return redirect("/login")

    return render_template("leave.html")


@app.route("/contact", methods=["GET", "POST"])
@login_required
def contact():
    admin_row = db.execute("SELECT id FROM users WHERE is_admin = 1 LIMIT 1")
    if not admin_row:
        admin_row = db.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1")

    if not admin_row:
        return "No admin or users found in database", 500

    DEVELOPER_ID = admin_row[0]["id"]

    if request.method == "POST":
        message = request.form.get("message", "").strip()
        if message:
            recipient_id = int(request.form.get("recipient_id", DEVELOPER_ID))
            db.execute(
                """
                INSERT INTO messages (sender_id, recipient_id, message_text)
                VALUES (?, ?, ?)
                """,
                session["user_id"],
                recipient_id,
                message,
            )
        return
