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


@bp.route("/product/<product_id>/delete", methods=["POST"])
@admin_required
def delete_product(product_id):
    db = get_db()
    target = db.execute(
        "SELECT id FROM product WHERE id = ?", (product_id,)  # 파라미터 바인딩
    ).fetchone()
    if target is None:
        abort(404)  # 이미 없는 상품 → 존재 검증

    db.execute("DELETE FROM product WHERE id = ?", (product_id,))
    # 관리자 행위는 반드시 감사 로그에 남긴다(5.7). 이게 이 라우트를 따로 만든 핵심 이유.
    # 기존 products.delete는 감사기록이 없어 관리자 삭제에 쓰면 5.7 위반이다.
    write_audit(g.user["id"], "admin.delete_product", target=product_id)
    db.commit()  # 삭제와 감사기록을 같은 트랜잭션으로 커밋
    flash("상품이 삭제되었습니다.")
    return redirect(url_for("admin.dashboard"))


@bp.route("/chat/global/clear", methods=["POST"])
@admin_required
def clear_global_chat():
    # 전체 채팅(global room)만 비운다. 1:1 DM은 건드리지 않는다.
    # GLOBAL_ROOM은 chat.py의 상수를 재사용 — 방 이름 매직문자열 중복 방지.
    from blueprints.chat import GLOBAL_ROOM

    db = get_db()
    cur = db.execute("DELETE FROM message WHERE room = ?", (GLOBAL_ROOM,))
    write_audit(g.user["id"], "admin.clear_global_chat",
                detail=f"deleted={cur.rowcount}")
    db.commit()
    flash(f"전체 채팅 {cur.rowcount}건을 삭제했습니다.")
    return redirect(url_for("admin.dashboard"))
