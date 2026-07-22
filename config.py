import os
from datetime import timedelta

class BaseConfig:
    SECRET_KEY = os.environ["SECRET_KEY"]
    DATABASE = os.environ.get("DATABASE", "market.db")

    # Session Cookie
    SESSION_COOKIE_HTTPONLY = True # JS(document.cookie)로 세션 탈취 차단
    SESSION_COOKIE_SAMESITE = "Lax" # 외부 사이트발 POST에 Cookie 미첨부
    SESSION_COOKIE_SECURE = True # HTTPS에서만 Cookie 전송
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30) # 세션 시간, 아무것도 안하고 30분 있으면 로그인 해제
    SESSION_REFRESH_EACH_REQUEST = True

    # Upload
    # 요청 본문이 이 크기를 넘는다면 Flask가 413으로 즉시 끊는다.
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "uploads")
    ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

    # CSRF
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600 # 토큰 1시간 만료

    DEBUG = False
    TESTING = False

class DevConfig(BaseConfig):
    DEBUG = True
    # localhost는 http라 Secure 쿠키가 아예 전송 안됨 -> Login 안됨
    SESSION_COOKIE_SECURE = False # 그래서 Dev에서만 이를 꺼서 쿠키 전송이 가능하도록 함

class TestConfig(BaseConfig):
    TESTING = True
    DATABASE = ":memory:" # DB마다 메모리에서 실행
    SESSION_COOKIE_SECURE = False
    WTF_CSRF_ENABLED = False # 테스트 편의, 단 CSRF 전용 테스트는 이걸 켜고 돌리도록 설정
    RATELIMIT_ENABLED = False # 레이트리밋이 다른 테스트를 오염시키지 않도록 False 설정

class ProdConfig(BaseConfig):
    DEBUG = False

_CONFIGS = {
    "development": DevConfig,
    "testing": TestConfig,
    "production": ProdConfig,
}

def get_config(name: str | None = None):
    name = name or os.environ.get("FLASK_ENV", "production")
    return _CONFIGS.get(name, ProdConfig)