# TODO / 작업 인수인계 문서

> 데스크탑에서 이어서 작업하기 위한 상세 기록.
> 마지막 업데이트: 2026-07-22 (KST)

---

## 0. 한 줄 요약

중고거래 플랫폼(Secure Coding 과제). **기능 11단계 + UI 재디자인까지 전부 완료**.
pytest 49개 전부 통과. **단, 마지막 작업분(에러 핸들러 + UI)이 아직 커밋 안 됨 → 데스크탑에서 제일 먼저 커밋할 것.**

---

## 1. 지금 당장 해야 할 일 (데스크탑 접속 직후)

### 1-1. 커밋 안 된 변경사항 먼저 커밋 ⚠️

현재 `git status`에 **17개 파일이 수정된 채 커밋 안 됨**. 내용은 세 덩어리:
- 단계 10: 에러 핸들러(400/403/404/429/500) + 로깅
- UI 재디자인: 다크 모던 마켓(검정·남색·회색), 카드 그리드
- 마지막 수정: KST 시간 표시, 파일 입력 스타일, 채팅 연결 게이팅

커밋을 3개로 나누는 걸 권장 (관심사 분리):

```bash
# (1) 에러 핸들러 — app.py의 에러핸들러/로깅 부분, error.html
git add templates/error.html
git commit -m "feat(security): error handlers, logging (no stack trace leak)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"

# (2) UI 재디자인
git add static/style.css templates/base.html templates/dashboard.html \
        templates/search.html templates/product_detail.html \
        templates/login.html templates/register.html templates/transfer.html \
        blueprints/products.py
git commit -m "style(ui): dark modern marketplace redesign

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"

# (3) 마지막 수정 (KST/파일입력/채팅게이팅)
git add app.py static/js/chat.js static/js/dm.js templates/
git commit -m "fix(ui): KST time display, file input styling, chat connection gating

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

> 나눠 커밋이 번거로우면 `git add -A && git commit -m "..."` 로 한 번에 해도 무방.
> `.env`, `market.db`, `.venv/`는 `.gitignore` 처리되어 안전.

### 1-2. 실행 환경 재구성

```bash
cd /path/to/secure-market
python3.11 -m venv .venv          # 데스크탑에 venv 새로 생성
source .venv/bin/activate
pip install -r requirements.txt

# socket.io 클라이언트는 static/js/socket.io.min.js 로 커밋되어 있음(vendoring).
# 없다면: curl -sSL -o static/js/socket.io.min.js https://cdn.socket.io/4.7.5/socket.io.min.js

# .env 파일이 필요함 (gitignore라 저장소에 없음). 아래 형식으로 새로 생성:
#   FLASK_ENV=development
#   SECRET_KEY=<python -c "import secrets;print(secrets.token_hex(32))">
#   DATABASE=market.db
```

### 1-3. DB 초기화 후 실행

```bash
flask --app app init-db          # 테이블 6개 생성
python app.py                    # http://127.0.0.1:5050
# 관리자 계정 만들려면:
python seed_admin.py admin <password>
```

### 1-4. 테스트

```bash
pytest                           # 49개 전부 통과해야 정상
```

---

## 2. 프로젝트 개요

- **스택**: Python 3.11 / Flask / SQLite(WAL) / Flask-SocketIO / Flask-WTF(CSRF) / Flask-Limiter
- **목적**: 시큐어 코딩 과제. 기능 완성보다 **보안 결정의 이유**가 핵심.
- **지침서**: `claude.md` (절대규칙 10개 + 단계별 계획). 반드시 참고.
- **DB**: SQLite 단일 파일 `market.db`. (PostgreSQL 전환은 시간상 보류 — 4장 참고)

---

## 3. 완료된 작업 (11단계 + UI)

| 단계 | 내용 | 파일 | 상태 |
|---|---|---|---|
| 0 | 스캐폴딩 (config/db/schema/app) | `config.py` `db.py` `schema.sql` `app.py` | ✅ 커밋됨 |
| 1 | 인증 (가입/로그인/로그아웃) | `blueprints/auth.py` `decorators.py` `validators.py` `extensions.py` | ✅ 커밋됨 |
| 2 | 프로필/사용자조회 | `blueprints/profile.py` | ✅ 커밋됨 |
| 3 | 상품 CRUD + 이미지업로드 | `blueprints/products.py` | ✅ 커밋됨 |
| 4 | 검색 + 페이지네이션 | `blueprints/products.py` | ✅ 커밋됨 |
| 5 | 전체 채팅 (SocketIO) | `blueprints/chat.py` `static/js/chat.js` | ✅ 커밋됨 |
| 6 | 1:1 채팅 (DM) + 목록 | `blueprints/chat.py` `static/js/dm.js` | ✅ 커밋됨 |
| 7 | 신고 + 자동차단/휴면 | `blueprints/reports.py` `audit.py` | ✅ 커밋됨 |
| 8 | 지갑/송금 (경합안전) | `blueprints/wallet.py` | ✅ 커밋됨 |
| 9 | 관리자 (RBAC) | `blueprints/admin.py` `seed_admin.py` | ✅ 커밋됨 |
| 10 | 에러핸들러/로깅 | `app.py` `templates/error.html` | ⚠️ **커밋 안 됨** |
| 11 | pytest 49개 | `tests/` `pytest.ini` | ✅ 커밋됨 |
| — | UI 다크 재디자인 | `static/style.css` `templates/*` | ⚠️ **커밋 안 됨** |
| — | KST시간/파일입력/채팅게이팅 | `app.py` `static/js/*` `templates/*` | ⚠️ **커밋 안 됨** |

### 핵심 보안 구현 (claude.md 8.2 보안테스트 12개 전부 통과)
- SQL 파라미터 바인딩 (전 쿼리), 비밀번호 scrypt 해시
- CSRF 전역(Flask-WTF), 세션 고정 방지, 로그인 5회 잠금
- IDOR 방어(상품 소유권 검사), 이미지 매직바이트 검사 + uuid 파일명
- LIKE 와일드카드 이스케이프(`ESCAPE '\'`)
- 소켓 인증(connect에서 return False), sender 서버 세션 결정, DM room 참여자 검증
- 신고 중복/자기신고/일일한도, 자동 차단은 앱 로직 + audit_log
- **송금 TOCTOU 방어**: 조건부 UPDATE(`WHERE balance >= amount`), 동시 20건 테스트 통과
- 관리자 `@admin_required`, is_admin은 seed_admin.py로만 설정
- 보안 헤더(CSP/X-Frame-Options/nosniff/Referrer-Policy), 에러시 스택트레이스 미노출

---

## 4. 앞으로 할 일 (남은 작업)

### 4-1. 필수/권장
- [ ] **커밋** (위 1-1) — 최우선
- [ ] **secure_coding_checklist.csv 대조** (claude.md 8.3)
      - 저장소에 CSV 파일이 없어서 아직 못 함. 파일 확보 후 각 항목 O/X + 근거 파일:라인 기록.
- [ ] **README.md 작성** — 채점자용 실행법. (지금은 이 todo.md가 대체 중)
      - 실행법, .env 예시, 관리자 시드법, 테스트법, 기술스택.

### 4-2. 선택 (여유 되면)
- [ ] **주석 정리 / 이해 리뷰** — 진행하다 중단됨. `config.py`, `schema.sql`만 설명 끝냄.
      나머지 파일(db/validators/decorators/auth/chat/wallet 등)은 "코드 보면 아는 주석" 삭제,
      "왜 이렇게 했나(공격 시나리오)" 주석만 남기기. (개인 학습용)
- [ ] **관리자 대시보드 UI** — 기능은 되나 테이블 디자인이 기본적. 필요시 다듬기.
- [ ] **채팅 시간 표시** — chat.html/dm.html 히스토리에 메시지 시각 표시 안 함(현재 이름+내용만).
      원하면 `{{ m.created_at | kst('%H:%M') }}` 추가.
- [ ] **송금 중복제출(idempotency) nonce** — claude.md 5.6에 언급. 현재 미구현.
      더블클릭/리플레이 방지용 1회용 토큰. (조건부 UPDATE로 잔액복제는 이미 막힘)
- [ ] **Rate Limit 저장소** — 현재 in-memory(경고 뜸). 운영은 Redis 권장. 과제엔 무방.

### 4-3. 하지 않기로 한 것 (기록용)
- PostgreSQL 전환: 시간 부족으로 SQLite 유지. (동시성 실습 일부 손해, 체크리스트에 N/A 근거 기록)
- `allow_unsafe_werkzeug=True`: 개발서버 소켓 실행용. 운영은 gunicorn+eventlet 써야 함(현재 dev만 허용).

---

## 5. 아키텍처 / 파일 맵

```
app.py              앱 팩토리, 블루프린트 등록, 보안헤더, 에러핸들러, kst필터, context_processor
config.py           환경별 설정(Dev/Test/Prod), 쿠키 보안 플래그
db.py               커넥션 관리(g캐시), PRAGMA(FK/WAL/busy_timeout), init-db CLI
schema.sql          테이블 6개: user/product/report/message/transfer/audit_log
extensions.py       csrf, limiter, socketio 인스턴스 (순환import 방지)
decorators.py       @login_required, @admin_required
validators.py       입력검증 단일 진입점 (username/password/상품/이미지/검색/신고/메시지)
audit.py            감사로그 기록 헬퍼 write_audit()
seed_admin.py       관리자 계정 생성 전용 (회원가입으론 불가)
blueprints/
  auth.py           가입/로그인(잠금·타이밍방어)/로그아웃
  profile.py        내프로필/소개글/비번변경(재인증)/공개프로필
  products.py       상품 CRUD/목록/상세/검색(LIKE이스케이프)/소유권검사
  chat.py           전체채팅 + DM(room참여자검증) + 소켓핸들러 + DM목록
  reports.py        신고접수 + 자동차단/휴면 로직
  wallet.py         지갑/송금(조건부UPDATE 경합방어 + 재인증)
  admin.py          관리자 대시보드 + 상태변경(화이트리스트 + audit)
templates/          Jinja2 (자동이스케이프, |safe 금지)
static/
  style.css         다크 모던 디자인 시스템 (검정·남색·회색)
  js/chat.js        전체채팅 클라이언트 (textContent XSS방어, 연결게이팅)
  js/dm.js          DM 클라이언트
  js/socket.io.min.js  vendoring된 socket.io 4.7.5 (CSP때문에 로컬)
tests/              pytest 49개 + conftest.py(임시파일DB 픽스처)
```

---

## 6. 테스트 계정 / 데이터 (현재 market.db 기준)

> ⚠️ market.db는 gitignore라 데스크탑엔 없음. init-db 후 새로 만들어야 함.
> 로컬 개발 시 아래처럼 만들어 쓰면 편함:

- `seller_kim` / `password123` — 상품 "아이폰 13 팝니다" 보유
- `buyer_lee` / `password123` — seller_kim과 DM 기록 있음
- 관리자: `python seed_admin.py admin <password>`

---

## 7. 알아둘 함정 (겪은 것들)

1. **포트 5050**: macOS는 AirPlay가 5000 점유 → 5050 사용. 환경변수 `PORT`로 변경 가능.
2. **채팅 타이밍**: 소켓 연결 전 전송하면 메시지 유실 → 입력창 연결게이팅으로 해결함.
   테스트 시 페이지 로드 후 1~2초 기다렸다 전송.
3. **:memory: DB**: 커넥션마다 별개 → 테스트는 임시 '파일' DB 사용(conftest.py).
4. **app.py 수정 후 서버 재시작 필수**: 템플릿은 자동리로드되나 app.py(필터/핸들러)는 재시작 필요.
5. **소켓 실행**: `python app.py`(socketio.run) 사용. `flask run`은 웹소켓 제약 있음.
6. **DM 실시간 확인**: 브라우저 2개(일반+시크릿) 필요. 혼자선 확인 어려움.

---

## 8. 참고

- 프로젝트 지침 전문: `claude.md` (절대규칙 10개, 단계별 완료기준, 안티패턴 대조표)
- 과제 원본: `secure-coding-slide.v2.pdf` (저장소엔 없을 수 있음)
- 커밋 컨벤션: `type(scope): 영문 요약` — feat/fix/refactor/test/chore, 보안은 `fix(security):`

# 추가사항
- 전체 대화나 일반 대화내역에 입력한 시간 표기하기