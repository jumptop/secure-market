# seed_admin.py
"""관리자 계정 생성 전용 스크립트.

관리자는 회원가입 폼으로 만들 수 없다(is_admin은 폼에서 세팅 불가).
오직 이 스크립트로만 생성/승격한다(5.7).

사용법:
    python seed_admin.py <username> <password>
"""
import sys
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
load_dotenv()

from werkzeug.security import generate_password_hash

from app import create_app
from db import get_db
from validators import validate_username, validate_password


def main():
    if len(sys.argv) != 3:
        print("사용법: python seed_admin.py <username> <password>")
        sys.exit(1)

    username, password = sys.argv[1], sys.argv[2]

    ok, err = validate_username(username)
    if not ok:
        print(f"오류: {err}"); sys.exit(1)
    ok, err = validate_password(password)
    if not ok:
        print(f"오류: {err}"); sys.exit(1)

    app = create_app()
    with app.app_context():
        db = get_db()
        existing = db.execute(
            "SELECT id FROM user WHERE LOWER(username) = LOWER(?)", (username,)
        ).fetchone()

        if existing:
            # 이미 있으면 관리자로 승격
            db.execute("UPDATE user SET is_admin = 1 WHERE id = ?", (existing["id"],))
            db.commit()
            print(f"기존 사용자 '{username}'를 관리자로 승격했습니다.")
        else:
            db.execute(
                "INSERT INTO user (id, username, password_hash, is_admin, created_at) "
                "VALUES (?, ?, ?, 1, ?)",
                (str(uuid.uuid4()), username, generate_password_hash(password),
                 datetime.now(timezone.utc).isoformat()),
            )
            db.commit()
            print(f"관리자 '{username}' 생성 완료.")


if __name__ == "__main__":
    main()
