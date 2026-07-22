# decorators.py
"""인증/인가 데코레이터 (절대규칙 6, 7).

라우트마다 `if 'user_id' in session`을 복붙하지 않는다.
복붙은 언젠가 한 곳을 빠뜨리고, 그 한 곳이 인증 우회 구멍이 된다.
"""
from functools import wraps

from flask import g, redirect, session, url_for, abort

from db import get_db


def login_required(view):
    """로그인하지 않았으면 로그인 페이지로 보낸다.

    부수효과로 g.user에 현재 사용자 row를 채운다.
    이후 뷰에서 재조회 없이 g.user를 쓸 수 있다.
    """
    @wraps(view)
    def wrapped(*args, **kwargs):
        user_id = session.get("user_id")
        if user_id is None:
            return redirect(url_for("auth.login"))

        db = get_db()
        user = db.execute(
            "SELECT * FROM user WHERE id = ?", (user_id,)  # 파라미터 바인딩(절대규칙 1)
        ).fetchone()

        # 세션엔 user_id가 있는데 DB에 없는 경우: 계정 삭제됨 or 세션 위조.
        # 세션을 비우고 로그인으로 돌려보낸다.
        if user is None:
            session.clear()
            return redirect(url_for("auth.login"))

        # 차단/휴면 사용자는 로그인 상태를 유지시키지 않는다(5.5).
        if user["status"] in ("banned", "dormant"):
            session.clear()
            return redirect(url_for("auth.login"))

        g.user = user
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    """관리자만 허용. URL 추측만으로는 절대 통과 못 한다(5.7).

    login_required를 안에 품어서 g.user를 채운 뒤 is_admin을 검사한다.
    """
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not g.user["is_admin"]:
            # 403: 인증은 됐으나 권한 없음. 존재를 숨기려면 404도 방법이지만
            # 관리자 경로는 403으로 명확히 한다.
            abort(403)
        return view(*args, **kwargs)

    return wrapped
