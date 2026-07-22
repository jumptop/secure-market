# tests/conftest.py
"""pytest 공용 픽스처.

TestConfig의 :memory: DB는 커넥션마다 별개라 요청 간 테이블이 공유되지 않는다.
그래서 테스트마다 임시 '파일' DB를 만들어 쓰고, 끝나면 지운다.
"""
import os
import re
import tempfile

import pytest

# .env가 없어도 테스트가 돌도록 SECRET_KEY를 미리 보장(config.py가 필수로 읽음).
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")

from app import create_app
import db as db_module


def _make_app(csrf: bool):
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    upload_dir = tempfile.mkdtemp()

    app = create_app("testing")
    app.config["DATABASE"] = path
    app.config["UPLOAD_FOLDER"] = upload_dir
    app.config["WTF_CSRF_ENABLED"] = csrf

    with app.app_context():
        db_module.init_db()

    app._db_path = path  # teardown에서 지우려고 보관
    return app


@pytest.fixture
def app():
    """기능 테스트용. CSRF 비활성(요청마다 토큰 심는 번거로움 제거)."""
    application = _make_app(csrf=False)
    yield application
    for ext in ("", "-wal", "-shm"):
        try:
            os.remove(application._db_path + ext)
        except OSError:
            pass


@pytest.fixture
def csrf_app():
    """CSRF 방어 자체를 검증하는 테스트용. CSRF 활성."""
    application = _make_app(csrf=True)
    yield application
    for ext in ("", "-wal", "-shm"):
        try:
            os.remove(application._db_path + ext)
        except OSError:
            pass


@pytest.fixture
def client(app):
    return app.test_client()


# --- 헬퍼 (CSRF 비활성 앱에서 사용) ---
def register(client, username, password="password123"):
    return client.post("/register", data={"username": username, "password": password})


def login(client, username, password="password123"):
    return client.post("/login", data={"username": username, "password": password})


def register_and_login(app, username, password="password123"):
    c = app.test_client()
    register(c, username, password)
    login(c, username, password)
    return c


def get_csrf_token(client, path):
    """CSRF 활성 앱에서 폼의 토큰을 뽑는다."""
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def user_id(app, username):
    import sqlite3
    return sqlite3.connect(app._db_path).execute(
        "SELECT id FROM user WHERE username = ?", (username,)
    ).fetchone()[0]


def raw_db(app):
    import sqlite3
    return sqlite3.connect(app._db_path)
