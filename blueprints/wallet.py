# blueprints/wallet.py
import uuid
from datetime import datetime, timezone

from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, g, session
)
from werkzeug.security import check_password_hash

from db import get_db
from extensions import limiter
from decorators import login_required

bp = Blueprint("wallet", __name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@bp.route("/wallet")
@login_required
def wallet():
    db = get_db()
    # 잔액은 user 테이블에서, 거래내역은 transfer 원장에서.
    balance = db.execute(
        "SELECT balance FROM user WHERE id = ?", (g.user["id"],)
    ).fetchone()["balance"]
    transfers = db.execute(
        "SELECT t.amount, t.memo, t.created_at, "
        "       f.username AS from_name, x.username AS to_name "
        "FROM transfer t "
        "JOIN user f ON f.id = t.from_id "
        "JOIN user x ON x.id = t.to_id "
        "WHERE t.from_id = ? OR t.to_id = ? "
        "ORDER BY t.created_at DESC LIMIT 50",
        (g.user["id"], g.user["id"]),
    ).fetchall()
    return render_template("wallet.html", balance=balance, transfers=transfers,
                           me=g.user["id"])


@bp.route("/wallet/transfer", methods=["GET", "POST"])
@login_required
@limiter.limit("10 per minute", methods=["POST"])
def transfer():
    if request.method == "POST":
        to_username = request.form.get("to_username", "").strip()
        amount_raw = request.form.get("amount", "")
        password = request.form.get("password", "")
        memo = request.form.get("memo", "")

        # 1) 금액 파싱: float 금지, 정수만. 0 이하 거부.
        try:
            amount = int(amount_raw)
        except (ValueError, TypeError):
            flash("금액은 정수여야 합니다.")
            return render_template("transfer.html"), 400
        if amount <= 0:
            flash("금액은 1 이상이어야 합니다.")
            return render_template("transfer.html"), 400

        if len(memo) > 200:
            flash("메모는 200자 이하여야 합니다.")
            return render_template("transfer.html"), 400

        # 2) 민감 작업 재인증: 비밀번호 재확인.
        #    세션이 탈취돼도 비번 없이는 송금 못 하게.
        if not check_password_hash(g.user["password_hash"], password):
            flash("비밀번호가 올바르지 않습니다.")
            return render_template("transfer.html"), 403

        db = get_db()
        recipient = db.execute(
            "SELECT id FROM user WHERE LOWER(username) = LOWER(?)", (to_username,)
        ).fetchone()
        if recipient is None:
            flash("받는 사람을 찾을 수 없습니다.")
            return render_template("transfer.html"), 404

        # 3) 자기 자신에게 송금 금지.
        if recipient["id"] == g.user["id"]:
            flash("자기 자신에게는 송금할 수 없습니다.")
            return render_template("transfer.html"), 400

        # 4) 단일 트랜잭션 + 조건부 UPDATE로 경합/TOCTOU 방어.
        ok = _do_transfer(db, g.user["id"], recipient["id"], amount, memo)
        if not ok:
            flash("잔액이 부족합니다.")
            return render_template("transfer.html"), 400

        flash("송금이 완료되었습니다.")
        return redirect(url_for("wallet.wallet"))

    return render_template("transfer.html")


def _do_transfer(db, from_id, to_id, amount, memo) -> bool:
    """송금을 하나의 트랜잭션으로 처리한다. 성공 True, 잔액부족 False.

    핵심: 'SELECT 후 계산 후 UPDATE'(TOCTOU)를 쓰지 않는다.
    조건부 UPDATE(WHERE balance >= amount) 한 방으로 확인과 차감을 원자화한다.
    동시 요청이 와도 SQLite가 쓰기를 직렬화하고, 두 번째 요청의 조건부 UPDATE는
    이미 차감된 잔액을 보고 WHERE에서 걸러지므로 잔액 복제가 불가능하다.
    (명시적 BEGIN은 파이썬 sqlite3의 암묵 트랜잭션과 충돌하므로 쓰지 않는다.)
    """
    try:
        # 차감: 잔액이 충분할 때만 성공. rowcount==0 이면 잔액 부족.
        # 이 UPDATE가 첫 쓰기라 여기서 트랜잭션이 시작되고 행 잠금이 잡힌다.
        cur = db.execute(
            "UPDATE user SET balance = balance - ? WHERE id = ? AND balance >= ?",
            (amount, from_id, amount),
        )
        if cur.rowcount == 0:
            db.rollback()
            return False

        # 증가
        db.execute(
            "UPDATE user SET balance = balance + ? WHERE id = ?",
            (amount, to_id),
        )

        # 원장 기록: 잔액의 근거. append-only.
        db.execute(
            "INSERT INTO transfer (id, from_id, to_id, amount, memo, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), from_id, to_id, amount, memo or None, _now_iso()),
        )

        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
