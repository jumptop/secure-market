# app.py
import os
import logging

from dotenv import load_dotenv

# 앱 설정을 읽기 전에 .env를 환경변수로 올린다.
# config.py의 os.environ["SECRET_KEY"] 가 이 시점 이후에 평가되어야 하므로
# import 순서상 load_dotenv()가 가장 먼저다.
load_dotenv()

from flask import Flask, render_template

import db
from config import get_config
from extensions import csrf, limiter, socketio
from blueprints.auth import bp as auth_bp
from blueprints.profile import bp as profile_bp
from blueprints.products import bp as products_bp
from blueprints.chat import bp as chat_bp
# chat 모듈을 import하면 @socketio.on(...) 핸들러가 등록된다(import 부수효과).
from blueprints.reports import bp as reports_bp
from blueprints.wallet import bp as wallet_bp
from blueprints.admin import bp as admin_bp


def create_app(config_name: str | None = None) -> Flask:
    """앱 팩토리.

    전역 app = Flask(__name__) 대신 팩토리로 만드는 이유:
    테스트에서 TestConfig로 별도 앱을 띄워야 하고(8장), 전역 앱은
    import 시점에 한 번 고정되어 설정 교체가 불가능하다.
    """
    app = Flask(__name__)
    app.config.from_object(get_config(config_name))

    # --- 로깅 (10장) ---
    # 상세 오류는 여기로만 흐른다. 사용자 응답에는 절대 노출하지 않는다.
    logging.basicConfig(
        level=logging.INFO if not app.config["DEBUG"] else logging.DEBUG,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    # --- 전역 보안 확장 ---
    # CSRFProtect: 모든 POST/PUT/DELETE에 토큰을 요구한다.
    # 이 한 줄로 상태 변경 라우트 전체가 CSRF 방어에 들어간다(절대규칙 3).
    csrf.init_app(app)

    # Flask-Limiter: 라우트별 @limiter.limit 데코레이터가 동작하게 앱에 연결.
    limiter.init_app(app)

    # Flask-SocketIO: 실시간 채팅. init_app으로 앱에 연결.
    socketio.init_app(app)

    # --- DB 배선 ---
    # teardown 훅(close_db)과 `flask init-db` CLI를 등록한다.
    db.init_app(app)

    # --- 블루프린트 등록 ---
    app.register_blueprint(auth_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(wallet_bp)
    app.register_blueprint(admin_bp)

    # 업로드 폴더가 없으면 만든다(첫 실행 대비).
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # created_at 등은 UTC ISO8601로 저장한다. 화면에는 한국시간(KST, UTC+9)으로 보여준다.
    from datetime import datetime, timedelta, timezone as _tz
    _KST = _tz(timedelta(hours=9))

    @app.template_filter("kst")
    def kst_filter(iso_str, fmt="%Y-%m-%d %H:%M"):
        if not iso_str:
            return ""
        try:
            dt = datetime.fromisoformat(iso_str)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=_tz.utc)
            return dt.astimezone(_KST).strftime(fmt)
        except (ValueError, TypeError):
            return iso_str

    # 모든 템플릿에서 현재 사용자의 관리자 여부를 쓸 수 있게 주입.
    # nav의 관리자 링크 노출 판단용. (실제 접근 방어는 @admin_required가 한다)
    @app.context_processor
    def inject_current_user():
        from flask import session
        uid = session.get("user_id")
        if not uid:
            return {"current_is_admin": False}
        row = db.get_db().execute(
            "SELECT is_admin FROM user WHERE id = ?", (uid,)
        ).fetchone()
        return {"current_is_admin": bool(row["is_admin"]) if row else False}

    # --- 보안 헤더 (10장) ---
    @app.after_request
    def set_security_headers(resp):
        # 클릭재킹 방지: 우리 페이지를 iframe에 못 넣게 한다
        resp.headers["X-Frame-Options"] = "DENY"
        # MIME 스니핑 방지: 브라우저가 Content-Type을 멋대로 추측하지 못하게
        resp.headers["X-Content-Type-Options"] = "nosniff"
        # Referer로 내부 URL/토큰이 외부로 새지 않게
        resp.headers["Referrer-Policy"] = "no-referrer"
        # XSS 완화의 핵심. 인라인 스크립트 차단 → 저장형 XSS가 떠도 실행이 막힌다.
        # (CLAUDE.md 6장: 인라인 <script>는 외부 파일로 분리해야 함)
        # connect-src 'self': SocketIO의 ws:// 연결을 명시적으로 허용.
        # 일부 브라우저가 websocket을 default-src의 'self'로 안 쳐서 막히는 걸 방지.
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; connect-src 'self'; "
            "img-src 'self' data:; object-src 'none'; frame-ancestors 'none'"
        )
        return resp

    # --- 에러 핸들러 (10장) ---
    # 사용자에게는 일반 메시지만. 상세(스택트레이스/SQL/경로)는 로그로만(절대규칙 8).
    @app.errorhandler(400)
    def err_400(e):
        return render_template("error.html", code=400, msg="잘못된 요청입니다."), 400

    @app.errorhandler(403)
    def err_403(e):
        return render_template("error.html", code=403, msg="접근 권한이 없습니다."), 403

    @app.errorhandler(404)
    def err_404(e):
        return render_template("error.html", code=404, msg="페이지를 찾을 수 없습니다."), 404

    @app.errorhandler(429)
    def err_429(e):
        return render_template("error.html", code=429, msg="요청이 너무 많습니다. 잠시 후 다시 시도하세요."), 429

    @app.errorhandler(500)
    def err_500(e):
        # 500은 예상 못한 오류. 상세는 로그로 남기고 사용자에겐 일반 메시지.
        app.logger.exception("Internal server error")
        return render_template("error.html", code=500, msg="서버 오류가 발생했습니다."), 500

    # --- 임시 랜딩 (단계 0 기동 확인용. 이후 dashboard 등으로 대체) ---
    @app.route("/")
    def index():
        return render_template("index.html")

    return app


# `flask run` 진입점.
# FLASK_APP=app:app 또는 flask --app app run 으로 참조된다.
app = create_app()


if __name__ == "__main__":
    # 웹소켓을 위해 app.run 대신 socketio.run 을 쓴다.
    # 포트는 환경변수로 조절. 기본 5050 (macOS는 5000을 AirPlay가 점유하므로 피함).
    port = int(os.environ.get("PORT", "5050"))
    # allow_unsafe_werkzeug: werkzeug 개발서버로 소켓을 돌리기 위한 플래그.
    # 개발 환경에서만 허용한다. 운영은 gunicorn+eventlet 등 프로덕션 서버를 쓴다.
    socketio.run(app, host="127.0.0.1", port=port,
                 allow_unsafe_werkzeug=app.config.get("DEBUG", False))
