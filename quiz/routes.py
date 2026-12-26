from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from helpers import login_required

quiz_bp = Blueprint("quiz", __name__)


def get_db():
    return current_app.config["DB"]


@quiz_bp.route("/")
@login_required
def home():
    db = get_db()
    quizzes = db.execute("SELECT id, title, description FROM quizzes ORDER BY id DESC")
    use = db.execute("SELECT username FROM users WHERE id = ?", session["user_id"])
    if not use:
        session.clear()
        return redirect("/login")

    user = use[0]["username"]
    return render_template("homepage.html", user=user, quizzes=quizzes)


@quiz_bp.route("/create", methods=["GET", "POST"])
@login_required
def create():
    db = get_db()
    if request.method == "POST":
        title = request.form.get("title")
        description = request.form.get("description")

        quiz_number = db.execute(
            "INSERT INTO quizzes(user_id, title, description) VALUES(?, ?, ?)",
            session["user_id"],
            title,
            description,
        )
        return redirect(url_for("quiz.add", quiz_id=quiz_number))

    return render_template("create.html")


@quiz_bp.route("/add", methods=["GET", "POST"])
@login_required
def add():
    db = get_db()
    if request.method == "POST":
        quiz_id = request.form.get("quiz_id")
        question = request.form.get("question")
        correct_answer = request.form.get("answer")
        option = [request.form.get(f"option{i}") for i in range(4)]

        question_id = db.execute(
            "INSERT INTO questions(quiz_id, question_text) VALUES(?, ?)",
            quiz_id,
            question,
        )
        for opt in option:
            is_correct = 1 if opt == correct_answer else 0
            db.execute(
                "INSERT INTO options(question_id, option_text, is_correct) VALUES(?, ?, ?)",
                question_id,
                opt,
                is_correct,
            )

        count_data = db.execute(
            "SELECT COUNT(*) AS total FROM questions WHERE quiz_id = ?", quiz_id
        )
        total_questions = count_data[0]["total"]

        if request.form.get("action") == "finish":
            if total_questions < 5:
                remaining = 5 - total_questions
                flash(f"You need at least 5 questions. Please add {remaining} more!")
                return redirect(url_for("quiz.add", quiz_id=quiz_id))
            return redirect(url_for("quiz.home"))

        return redirect(url_for("quiz.add", quiz_id=quiz_id))

    quiz_id = request.args.get("quiz_id")
    count_data = db.execute(
        "SELECT COUNT(*) AS total FROM questions WHERE quiz_id = ?", quiz_id
    )
    total_questions = count_data[0]["total"] if count_data else 0
    return render_template("add.html", quiz_id=quiz_id, total_questions=total_questions)


@quiz_bp.route("/play")
@login_required
def play_index():
    return redirect(url_for("quiz.home"))


@quiz_bp.route("/play/<int:quiz_id>", methods=["GET", "POST"])
@login_required
def play(quiz_id):
    db = get_db()
    quiz = db.execute("SELECT * FROM quizzes WHERE id = ?", quiz_id)
    if not quiz:
        flash("The quiz has been deleted/eradicated.")
        return redirect(url_for("quiz.home"))

    if request.method == "POST":
        questions = db.execute(
            "SELECT id, COALESCE(question_type, 'mcq') AS question_type FROM questions WHERE quiz_id = ?",
            quiz_id,
        )
        total = len(questions)
        score = 0

        for q in questions:
            user_input = request.form.get(f"question_{q['id']}", "").strip()
            if not user_input:
                continue

            if q["question_type"] == "text":
                correct_row = db.execute(
                    "SELECT option_text FROM options WHERE question_id = ? AND is_correct = 1 LIMIT 1",
                    q["id"],
                )
                if correct_row and user_input.lower() == correct_row[0]["option_text"].strip().lower():
                    score += 1
            else:
                correct = db.execute(
                    "SELECT is_correct FROM options WHERE id = ? AND question_id = ?",
                    user_input,
                    q["id"],
                )
                if correct and correct[0]["is_correct"] == 1:
                    score += 1

        db.execute(
            "INSERT INTO scores (user_id, quiz_id, score, total, timestamp) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
            session["user_id"],
            quiz_id,
            score,
            total,
        )

        stats = db.execute(
            """
            SELECT
                COUNT(id) AS total_attempts,
                ROUND(AVG(score), 1) AS avg_score,
                MAX(score) AS max_score
            FROM scores
            WHERE quiz_id = ?
            """,
            quiz_id,
        )[0]

        top_scores = db.execute(
            """
            SELECT users.username, users.logo_url, scores.score, scores.total
            FROM scores
            JOIN users ON scores.user_id = users.id
            WHERE scores.quiz_id = ?
            ORDER BY scores.score DESC, scores.timestamp ASC
            LIMIT 5
            """,
            quiz_id,
        )

        user_percentage = round((score / total) * 100) if total > 0 else 0
        avg_score_val = stats["avg_score"] or 0
        avg_percentage = round((avg_score_val / total) * 100) if total > 0 else 0

        return render_template(
            "result.html",
            quiz=quiz[0],
            score=score,
            total=total,
            user_percentage=user_percentage,
            stats=stats,
            avg_percentage=avg_percentage,
            top_scores=top_scores,
        )

    questions = db.execute(
        "SELECT id, question_text, COALESCE(question_type, 'mcq') AS question_type FROM questions WHERE quiz_id = ?",
        quiz_id,
    )
    for q in questions:
        if q["question_type"] == "mcq":
            q["options"] = db.execute(
                "SELECT id, option_text FROM options WHERE question_id = ?",
                q["id"],
            )

    return render_template("play.html", quiz=quiz[0], questions=questions)


@quiz_bp.route("/scoreboard/<int:quiz_id>")
@login_required
def scoreboard(quiz_id):
    db = get_db()
    quiz = db.execute("SELECT id, title FROM quizzes WHERE id = ?", quiz_id)
    if not quiz:
        flash("Quiz not found.")
        return redirect(url_for("quiz.home"))

    leaderboard = db.execute(
        """
        SELECT users.username, users.logo_url, scores.score, scores.total, scores.timestamp
        FROM scores
        JOIN users ON scores.user_id = users.id
        WHERE scores.quiz_id = ?
        ORDER BY scores.score DESC, scores.timestamp ASC
        LIMIT 10
        """,
        quiz_id,
    )

    return render_template("scoreboard.html", quiz=quiz[0], leaderboard=leaderboard)


@quiz_bp.route("/question/<int:question_id>/delete", methods=["POST"])
@login_required
def delete_question(question_id):
    db = get_db()
    question = db.execute("SELECT * FROM questions WHERE id = ?", question_id)
    if not question:
        flash("Question not found.")
        return redirect(url_for("quiz.home"))

    quiz_id = question[0]["quiz_id"]
    current_count = db.execute(
        "SELECT COUNT(*) AS total FROM questions WHERE quiz_id = ?", quiz_id
    )[0]["total"]

    if current_count <= 5:
        flash("Error: A quiz must have at least 5 questions. Cannot delete.")
        return redirect(url_for("quiz.edit_quiz", quiz_id=quiz_id))

    db.execute("DELETE FROM questions WHERE id = ?", question_id)
    flash("Question deleted successfully.")
    return redirect(url_for("quiz.edit_quiz", quiz_id=quiz_id))


@quiz_bp.route("/<int:quiz_id>/add_question", methods=["POST"])
@login_required
def add_question(quiz_id):
    db = get_db()
    question_text = request.form.get("question")
    if not question_text:
        flash("Question text cannot be empty.")
        return redirect(url_for("quiz.edit_quiz", quiz_id=quiz_id))

    db.execute(
        "INSERT INTO questions (quiz_id, question_text) VALUES (?, ?)",
        quiz_id,
        question_text,
    )
    flash("New question added!")
    return redirect(url_for("quiz.edit_quiz", quiz_id=quiz_id))


@quiz_bp.route("/delete_quiz/<int:quiz_id>", methods=["POST"])
@login_required
def delete_quiz(quiz_id):
    db = get_db()
    user = db.execute("SELECT is_admin FROM users WHERE id = ?", session["user_id"])
    quiz = db.execute("SELECT user_id FROM quizzes WHERE id = ?", quiz_id)

    if not quiz:
        flash("Quiz not found.")
        return redirect(url_for("quiz.home"))

    if user[0]["is_admin"] == 1 or quiz[0]["user_id"] == session["user_id"]:
        db.execute("DELETE FROM quizzes WHERE id = ?", quiz_id)
        flash("Quiz deleted successfully.")
    else:
        flash("You do not have permission to delete this quiz.")

    return redirect(url_for("quiz.home"))


@quiz_bp.route("/<int:quiz_id>/edit", methods=["GET", "POST"])
@login_required
def edit_quiz(quiz_id):
    db = get_db()
    quiz = db.execute("SELECT * FROM quizzes WHERE id = ?", quiz_id)
    if not quiz or quiz[0]["user_id"] != session["user_id"]:
        flash("You do not have permission to edit this quiz.")
        return redirect(url_for("quiz.home"))

    if request.method == "POST":
        title = request.form.get("title")
        description = request.form.get("description")

        if not title:
            flash("Quiz title cannot be blank.")
            return redirect(url_for("quiz.edit_quiz", quiz_id=quiz_id))

        db.execute(
            "UPDATE quizzes SET title = ?, description = ? WHERE id = ?",
            title,
            description,
            quiz_id,
        )
        flash("Quiz updated successfully!")
        return redirect(url_for("quiz.home"))

    return render_template("edit_quiz.html", quiz=quiz[0])
