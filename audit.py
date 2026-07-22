# audit.py
"""감사 로그 기록 헬퍼.

관리자 행위 + 자동 차단/휴면 등 민감 행위를 audit_log에 남긴다.
commit은 호출자가 같은 트랜잭션 안에서 처리한다(여기선 하지 않는다).
"""
import uuid
from datetime import datetime, timezone

from flask import request

from db import get_db


def write_audit(actor_id, action: str, target=None, detail=None):
    db = get_db()
    ip = request.remote_addr if request else None
    db.execute(
        "INSERT INTO audit_log (id, actor_id, action, target, detail, ip, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), actor_id, action, target, detail, ip,
         datetime.now(timezone.utc).isoformat()),
    )
