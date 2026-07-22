# extensions.py
"""Flask 확장 인스턴스를 한 곳에 모은다.

블루프린트(auth.py 등)가 limiter 데코레이터를 쓰려면 limiter를 import 해야 하는데,
그게 app.py에 있으면 app -> auth -> app 순환 import가 난다.
확장 인스턴스만 여기 두고, 실제 init_app(app)은 app.py에서 한다.
"""
from flask_wtf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_socketio import SocketIO

csrf = CSRFProtect()

# 기본 한도 없이 생성하고, 라우트별로 @limiter.limit(...)을 붙인다.
# key_func: 클라이언트 IP 기준으로 카운트한다.
limiter = Limiter(key_func=get_remote_address)

# cors_allowed_origins 기본값은 same-origin이라 별도 지정하지 않는다.
# "*"로 열면 임의 사이트에서 우리 소켓에 붙을 수 있으므로 절대 열지 않는다.
socketio = SocketIO()
