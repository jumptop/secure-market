# blueprints/auth.py
import uuid
from datetime import datetime, timedelta, timezone

from flask import (
    Blueprint, render_template, request, redirect, url_for, session, flash, g
)
from werkzeug.security import generate_password_hash, check_password_hash

from db import get_db
from extensions import limiter
from decorators import login_required
from validators import validate_username, validate_password

bp = Blueprint("auth", __name__)

# 로그인 실패 임계치와 잠금 시간 (5.1)
MAX_FAILED_LOGINS = 5
LOCK_DURATION = timedelta(minutes=15)

# 신규 가입 시 지급하는 초기 잔액(가상화폐). 정수(minor unit), float 금지(절대규칙 9).
SIGNUP_BONUS = 10000


def _now_iso() -> str:
    # 저장은 항상 UTC ISO8601. 정렬=시간순이 보장된다.
    return datetime.now(timezone.utc).isoformat()


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("3 per minute", methods=["POST"])  # 자동 가입 봇 억제
def register():
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")

        # 1) 형식 검증 (서버측. 클라이언트 검증은 신뢰 안 함)
        ok, err = validate_username(username)
        if not ok:
            flash(err)
            return render_template("register.html"), 400
        ok, err = validate_password(password)
        if not ok:
            flash(err)
            return render_template("register.html"), 400

        db = get_db()

        # 2) 대소문자 무시 중복 검사.
        #    DB의 UNIQUE INDEX(LOWER(username))가 최종 방어선이고,
        #    여기선 사용자에게 친절한 메시지를 주기 위한 사전 검사다.
        exists = db.execute(
            "SELECT 1 FROM user WHERE LOWER(username) = LOWER(?)", (username,)
        ).fetchone()
        if exists:
            flash("이미 사용 중인 아이디입니다.")
            return render_template("register.html"), 400

        # 3) 비밀번호 해시. 평문 저장 절대 금지(절대규칙 2).
        #    generate_password_hash 기본 알고리즘은 scrypt. salt 자동 포함.
        password_hash = generate_password_hash(password)

        user_id = str(uuid.uuid4())  # 정수 자동증가 대신 uuid — 열거 공격 방지
        try:
            db.execute(
                "INSERT INTO user (id, username, password_hash, balance, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, username, password_hash, SIGNUP_BONUS, _now_iso()),
            )
            db.commit()
        except Exception:
            # UNIQUE INDEX 경합(동시 가입)으로 IntegrityError가 날 수 있다.
            # 내부 정보 노출 없이 일반 메시지만 준다(절대규칙 8).
            db.rollback()
            flash("이미 사용 중인 아이디입니다.")
            return render_template("register.html"), 400

        flash("회원가입이 완료되었습니다. 로그인해 주세요.")
        return redirect(url_for("auth.login"))

    return render_template("register.html")


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])  # 브루트포스 억제(네트워크 레벨)
def login():
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")

        db = get_db()
        user = db.execute(
            "SELECT * FROM user WHERE LOWER(username) = LOWER(?)", (username,)
        ).fetchone()

        # --- 계정 잠금 확인 (5.1) ---
        # 사용자 존재 여부와 무관하게, 존재하면 잠금부터 본다.
        if user is not None and user["locked_until"]:
            locked_until = datetime.fromisoformat(user["locked_until"])
            if datetime.now(timezone.utc) < locked_until:
                # 잠긴 동안은 비밀번호가 맞아도 통과시키지 않는다.
                flash("로그인 시도가 많아 계정이 잠겼습니다. 잠시 후 다시 시도하세요.")
                return render_template("login.html"), 403

        # --- 자격 검증 ---
        # user가 None이어도 check_password_hash를 더미로 한 번 태워서
        # 응답 시간 차이로 '아이디 존재 여부'가 새지 않게 한다(타이밍 공격 완화, 5.1).
        stored_hash = user["password_hash"] if user else (
            "scrypt:32768:8:1$dummy$0"  # 형식만 맞춘 더미 해시 (항상 실패)
        )
        password_ok = check_password_hash(stored_hash, password)

        if user is None or not password_ok:
            # 실패 카운트 증가 (존재하는 계정에 한해)
            if user is not None:
                _register_failed_login(db, user)
            # 실패 메시지는 항상 동일하게 — 어느 쪽이 틀렸는지 알려주지 않는다.
            flash("아이디 또는 비밀번호가 올바르지 않습니다.")
            return render_template("login.html"), 401

        # --- 로그인 성공 ---
        # 실패 카운터/잠금 초기화
        db.execute(
            "UPDATE user SET failed_logins = 0, locked_until = NULL WHERE id = ?",
            (user["id"],),
        )
        db.commit()

        # 세션 고정 공격 방지: 기존 세션을 완전히 비우고 새로 발급(5.1).
        # 로그인 전 공격자가 심어둔 세션 ID를 무효화한다.
        session.clear()
        session["user_id"] = user["id"]
        session.permanent = True

        # 로그인 성공 시 바로 상품 목록으로.
        return redirect(url_for("products.dashboard"))

    return render_template("login.html")


def _register_failed_login(db, user):
    """실패 카운트를 올리고, 임계치 도달 시 계정을 잠근다."""
    failed = user["failed_logins"] + 1
    if failed >= MAX_FAILED_LOGINS:
        locked_until = (datetime.now(timezone.utc) + LOCK_DURATION).isoformat()
        db.execute(
            "UPDATE user SET failed_logins = ?, locked_until = ? WHERE id = ?",
            (failed, locked_until, user["id"]),
        )
    else:
        db.execute(
            "UPDATE user SET failed_logins = ? WHERE id = ?",
            (failed, user["id"]),
        )
    db.commit()


@bp.route("/logout", methods=["POST"])  # GET 금지: <img src=/logout>로 강제 로그아웃 방지(안티패턴 #9)
@login_required
def logout():
    session.clear()
    return redirect(url_for("index"))
