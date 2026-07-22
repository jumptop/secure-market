# blueprints/profile.py
from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, g, abort
)
from werkzeug.security import generate_password_hash, check_password_hash

from db import get_db
from decorators import login_required
from validators import validate_bio, validate_password

bp = Blueprint("profile", __name__)


@bp.route("/profile")
@login_required
def me():
    # g.user는 login_required가 채워준 현재 사용자 row.
    return render_template("profile.html", user=g.user)


@bp.route("/profile/bio", methods=["POST"])
@login_required
def update_bio():
    bio = request.form.get("bio", "")

    ok, err = validate_bio(bio)
    if not ok:
        flash(err)
        return redirect(url_for("profile.me"))

    db = get_db()
    db.execute("UPDATE user SET bio = ? WHERE id = ?", (bio, g.user["id"]))
    db.commit()
    flash("소개글이 수정되었습니다.")
    return redirect(url_for("profile.me"))


@bp.route("/profile/password", methods=["POST"])
@login_required
def change_password():
    current = request.form.get("current_password", "")
    new = request.form.get("new_password", "")

    # 민감 작업 재인증: 현재 비밀번호를 다시 확인한다.
    # 이게 없으면 세션이 탈취됐을 때 공격자가 곧바로 비번을 갈아 계정을 완전히 뺏는다.
    if not check_password_hash(g.user["password_hash"], current):
        flash("현재 비밀번호가 올바르지 않습니다.")
        return redirect(url_for("profile.me"))

    ok, err = validate_password(new)
    if not ok:
        flash(err)
        return redirect(url_for("profile.me"))

    db = get_db()
    db.execute(
        "UPDATE user SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new), g.user["id"]),
    )
    db.commit()
    flash("비밀번호가 변경되었습니다.")
    return redirect(url_for("profile.me"))


@bp.route("/user/<user_id>")
@login_required
def public_profile(user_id):
    db = get_db()
    # 공개 프로필: username, bio, created_at 만 노출한다.
    # password_hash, balance, is_admin, failed_logins 등은 SELECT에 아예 넣지 않는다.
    # "화면에서 안 보이게"가 아니라 "쿼리에서 안 가져오게" 한다.
    user = db.execute(
        "SELECT id, username, bio, created_at, status FROM user WHERE id = ?",
        (user_id,),
    ).fetchone()

    if user is None:
        abort(404)

    return render_template("user.html", user=user)
