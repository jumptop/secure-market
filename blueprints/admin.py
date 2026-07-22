# blueprints/admin.py
from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, g, abort
)

from db import get_db
from decorators import admin_required
from audit import write_audit

bp = Blueprint("admin", __name__, url_prefix="/admin")

# 허용된 상태 값. 화이트리스트로만 UPDATE를 허용한다.
USER_STATUSES = {"active", "dormant", "banned"}
PRODUCT_STATUSES = {"active", "blocked", "sold"}


@bp.route("")
@admin_required
def dashboard():
    db = get_db()
    users = db.execute(
        "SELECT id, username, status, is_admin, balance FROM user ORDER BY created_at DESC LIMIT 100"
    ).fetchall()
    products = db.execute(
        "SELECT id, title, status, seller_id FROM product ORDER BY created_at DESC LIMIT 100"
    ).fetchall()
    reports = db.execute(
        "SELECT target_type, target_id, reason, created_at FROM report ORDER BY created_at DESC LIMIT 100"
    ).fetchall()
    logs = db.execute(
        "SELECT action, target, detail, actor_id, created_at FROM audit_log ORDER BY created_at DESC LIMIT 50"
    ).fetchall()
    return render_template("admin.html", users=users, products=products,
                           reports=reports, logs=logs)


@bp.route("/user/<user_id>/status", methods=["POST"])
@admin_required
def set_user_status(user_id):
    new_status = request.form.get("status", "")
    if new_status not in USER_STATUSES:
        abort(400)

    # 자기 자신은 강등/차단 못 하게(관리자가 실수로 자신을 잠그는 것 방지).
    if user_id == g.user["id"]:
        flash("자기 자신의 상태는 변경할 수 없습니다.")
        return redirect(url_for("admin.dashboard"))

    db = get_db()
    target = db.execute("SELECT id FROM user WHERE id = ?", (user_id,)).fetchone()
    if target is None:
        abort(404)

    db.execute("UPDATE user SET status = ? WHERE id = ?", (new_status, user_id))
    write_audit(g.user["id"], "admin.set_user_status", target=user_id,
                detail=f"status={new_status}")
    db.commit()
    flash("사용자 상태가 변경되었습니다.")
    return redirect(url_for("admin.dashboard"))


@bp.route("/product/<product_id>/status", methods=["POST"])
@admin_required
def set_product_status(product_id):
    new_status = request.form.get("status", "")
    if new_status not in PRODUCT_STATUSES:
        abort(400)

    db = get_db()
    target = db.execute("SELECT id FROM product WHERE id = ?", (product_id,)).fetchone()
    if target is None:
        abort(404)

    db.execute("UPDATE product SET status = ? WHERE id = ?", (new_status, product_id))
    write_audit(g.user["id"], "admin.set_product_status", target=product_id,
                detail=f"status={new_status}")
    db.commit()
    flash("상품 상태가 변경되었습니다.")
    return redirect(url_for("admin.dashboard"))
