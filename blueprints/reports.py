# blueprints/reports.py
import uuid
from datetime import datetime, timezone, timedelta

from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, g, abort
)

from db import get_db
from extensions import limiter
from decorators import login_required
from audit import write_audit
from validators import validate_report_reason, validate_target_type

bp = Blueprint("reports", __name__)

# 자동 처리 임계치 (5.5)
PRODUCT_BLOCK_THRESHOLD = 3   # 상품 신고 3건 → blocked
USER_DORMANT_THRESHOLD = 5    # 사용자 신고 5건 → dormant
DAILY_REPORT_LIMIT = 10       # 사용자당 하루 신고 10건


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _target_exists(db, target_type, target_id) -> bool:
    table = "user" if target_type == "user" else "product"
    # target_type은 화이트리스트(validate_target_type)를 통과한 값이라 안전.
    # 그래도 문자열 포매팅이 아니라 분기로 테이블을 고른다.
    row = db.execute(
        f"SELECT 1 FROM {table} WHERE id = ?", (target_id,)
    ).fetchone()
    return row is not None


@bp.route("/report", methods=["GET", "POST"])
@login_required
@limiter.limit("10 per day", methods=["POST"])  # 신고 폭탄 억제(IP 기준)
def report():
    if request.method == "POST":
        target_type = request.form.get("target_type", "")
        target_id = request.form.get("target_id", "")
        reason = request.form.get("reason", "")

        ok, err = validate_target_type(target_type)
        if not ok:
            flash(err); return render_template("report.html"), 400
        ok, err = validate_report_reason(reason)
        if not ok:
            flash(err); return render_template("report.html"), 400

        db = get_db()

        # 대상 존재 검증
        if not _target_exists(db, target_type, target_id):
            flash("신고 대상을 찾을 수 없습니다.")
            return render_template("report.html"), 404

        # 자기 자신 신고 차단
        if target_type == "user" and target_id == g.user["id"]:
            flash("자기 자신은 신고할 수 없습니다.")
            return render_template("report.html"), 400

        # 하루 신고 한도 (남용 방지)
        since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        today_count = db.execute(
            "SELECT COUNT(*) FROM report WHERE reporter_id = ? AND created_at >= ?",
            (g.user["id"], since),
        ).fetchone()[0]
        if today_count >= DAILY_REPORT_LIMIT:
            flash("오늘의 신고 한도를 초과했습니다.")
            return render_template("report.html"), 429

        # 신고 삽입. UNIQUE(reporter, type, target)로 중복은 DB가 막는다.
        try:
            db.execute(
                "INSERT INTO report (id, reporter_id, target_type, target_id, reason, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), g.user["id"], target_type, target_id, reason, _now_iso()),
            )
        except Exception:
            db.rollback()
            flash("이미 신고한 대상입니다.")
            return render_template("report.html"), 400

        # 누적 신고 수 집계 후 임계치 도달 시 자동 처리.
        # 트리거가 아니라 애플리케이션 로직으로 하고 audit_log에 남긴다(5.5).
        _apply_auto_action(db, target_type, target_id)

        db.commit()
        flash("신고가 접수되었습니다.")
        return redirect(url_for("products.dashboard"))

    # GET: 대상 정보를 쿼리스트링으로 미리 채운다(상품/프로필의 신고 링크에서 옴).
    return render_template(
        "report.html",
        target_type=request.args.get("target_type", ""),
        target_id=request.args.get("target_id", ""),
    )


def _apply_auto_action(db, target_type, target_id):
    """대상의 누적 신고 수가 임계치를 넘으면 자동 차단/휴면 처리."""
    count = db.execute(
        "SELECT COUNT(*) FROM report WHERE target_type = ? AND target_id = ?",
        (target_type, target_id),
    ).fetchone()[0]

    if target_type == "product" and count >= PRODUCT_BLOCK_THRESHOLD:
        db.execute(
            "UPDATE product SET status = 'blocked' WHERE id = ? AND status != 'blocked'",
            (target_id,),
        )
        write_audit(None, "auto.block_product", target=target_id,
                    detail=f"reports={count}")

    elif target_type == "user" and count >= USER_DORMANT_THRESHOLD:
        db.execute(
            "UPDATE user SET status = 'dormant' WHERE id = ? AND status = 'active'",
            (target_id,),
        )
        write_audit(None, "auto.dormant_user", target=target_id,
                    detail=f"reports={count}")
