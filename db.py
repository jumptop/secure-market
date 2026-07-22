# db.py
import sqlite3
import click
from flask import current_app, g


def get_db() -> sqlite3.Connection:
    """요청당 커넥션 하나를 재사용한다.

    매 쿼리마다 새로 여는 대신 g에 캐시한다. teardown에서 닫는다.
    """
    if "db" not in g:
        g.db = sqlite3.connect(
            current_app.config["DATABASE"],
            # created_at 같은 TEXT를 파이썬 타입으로 자동 변환하지 않는다.
            # 우리는 ISO8601 문자열을 그대로 다루므로 오히려 이게 명확하다.
            detect_types=0,
        )
        # sqlite3.Row: 결과를 dict처럼 row['username']로 접근.
        # 튜플 인덱스(row[3])는 컬럼 순서가 바뀌면 조용히 틀린 값을 읽는다.
        g.db.row_factory = sqlite3.Row

        # --- 커넥션마다 반드시 켜야 하는 PRAGMA ---
        # foreign_keys: SQLite는 기본 OFF. 안 켜면 schema.sql의 REFERENCES가
        #   전부 장식이 되고, 존재하지 않는 seller_id로 상품이 등록된다.
        g.db.execute("PRAGMA foreign_keys = ON")
        # journal_mode WAL: 읽기와 쓰기가 서로를 막지 않는다.
        #   전체채팅 조회 중에도 송금 쓰기가 가능해진다. (동시성)
        g.db.execute("PRAGMA journal_mode = WAL")
        # busy_timeout: 쓰기 락이 잡혀 있으면 즉시 에러 내지 말고 5초 기다린다.
        #   8장 '동시 송금 20건' 테스트에서 'database is locked'로 죽는 걸 막는다.
        g.db.execute("PRAGMA busy_timeout = 5000")

    return g.db


def close_db(e=None):
    """앱 컨텍스트가 끝날 때 커넥션을 닫는다. teardown에 등록된다."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """schema.sql을 실행해 테이블을 (재)생성한다.

    schema.sql에 DROP TABLE IF EXISTS가 있으므로 이 호출은 파괴적이다.
    실제 데이터가 있는 DB에 함부로 부르면 안 된다.
    """
    db = get_db()
    # 앱 루트 기준 상대경로로 읽는다. 파일 경로를 하드코딩하지 않는다.
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf-8"))


@click.command("init-db")
def init_db_command():
    """터미널에서 `flask init-db` 로 호출한다."""
    init_db()
    click.echo("DB 초기화 완료.")


def init_app(app):
    """앱 팩토리에서 호출. teardown 훅과 CLI 명령을 등록한다."""
    app.teardown_appcontext(close_db)   # 요청 끝날 때마다 close_db 자동 호출
    app.cli.add_command(init_db_command)