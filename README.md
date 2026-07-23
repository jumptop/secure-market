# Secure Market — 중고거래 플랫폼 개발 보고서 - 정환희

## 목차

1. [프로젝트 개요](#1-프로젝트-개요)
2. [요구사항 분석](#2-요구사항-분석)
3. [시스템 설계](#3-시스템-설계)
4. [파일·디렉터리 구조](#4-파일디렉터리-구조)
5. [구현 상세](#5-구현-상세)
6. [보안 설계 종합](#6-보안-설계-종합)
7. [개발 과정에서 발견한 보안 약점과 조치](#7-개발-과정에서-발견한-보안-약점과-조치)
8. [체크리스트 및 테스트](#8-체크리스트-및-테스트)
9. [유지보수 및 향후 과제](#9-유지보수-및-향후-과제)
10. [실행](#10-실행)
11. [github](#11-github)

---

## 1. 프로젝트 개요

### 1.1 핵심 원칙

프로젝트 전반에 걸쳐 아래 10개 규칙을 절대 규칙으로 삼고, 코드를 작성할 때마다 위반 여부를 점검했습니다.
claude code의 도움을 받아 코드 작성 -> 검증(수작업 + codex) -> git commit 순서로 진행하였습니다.

| # | 규칙 | 방어하는 공격 |
|---|---|---|
| 1 | SQL은 반드시 파라미터 바인딩 | SQL Injection |
| 2 | 비밀번호 평문 저장 금지 (scrypt 해시) | DB 유출 시 계정 탈취 |
| 3 | 모든 상태변경에 CSRF 토큰 | Cross-Site Request Forgery |
| 4 | 서버측 입력 검증 | 클라이언트 검증 우회 |
| 5 | 템플릿 출력에 `|safe` 금지 | XSS |
| 6 | 인증 라우트에 `@login_required` | 인증 우회 |
| 7 | 소유권 검사와 인증 검사 분리 | IDOR |
| 8 | 에러에 내부 정보 노출 금지 | 정보 유출 |
| 9 | 금액 계산에 float 금지 (정수) | 금액 오차 |
| 10 | 시크릿 하드코딩 금지 (환경변수) | 세션 위조 |

---

## 2. 요구사항 분석

### 2.1 기능 요구사항

과제의 필수 요소와 개인적으로 필요하다고 느낀 부분들을 모듈화하여 세분화하고, blueprints 폴더로 관리하였습니다.

| # | 요구사항 | 구현 위치 |
|---|---|---|
| F1 | 회원가입 / 로그인 / 로그아웃 | `blueprints/auth.py` |
| F2 | 마이페이지 · 타 사용자 프로필 조회 | `blueprints/profile.py` |
| F3 | 상품 등록 / 조회 / 수정 / 삭제 | `blueprints/products.py` |
| F4 | 상품 검색 | `blueprints/products.py` |
| F5 | 전체 실시간 채팅 | `blueprints/chat.py` |
| F6 | 1:1 실시간 채팅 | `blueprints/chat.py` |
| F7 | 신고 접수 | `blueprints/reports.py` |
| F8 | 악성 유저/상품 자동 차단 | `blueprints/reports.py` |
| F9 | 가상화폐 송금 | `blueprints/wallet.py` |
| F10 | 관리자 전체 관리 | `blueprints/admin.py` |

### 2.2 비기능 요구사항 (보안)

기능 요구사항과 별개로, 위 절대 규칙 10개를 비기능 요구사항으로 정의하고 각 기능 구현 시 함께 충족시켰습니다. 특히 송금(F9)은 금전이 걸린 만큼 경합 조건(race condition) 방어를 최우선 과제로 식별했습니다.

---

## 3. 시스템 설계

### 3.1 아키텍처

앱 팩토리(Application Factory) 패턴을 채택했습니다.

```
create_app(config)  →  Flask 앱 인스턴스 생성
   ├── 설정 로드 (config.py)
   ├── 확장 초기화 (CSRF, RateLimit, SocketIO)
   ├── DB 배선 (db.py)
   ├── 블루프린트 등록 (기능별 라우트 묶음)
   ├── 보안 헤더 (after_request)
   └── 에러 핸들러 (400/403/404/429/500)
```

팩토리 패턴을 택한 이유는 다음과 같습니다. 전역 `app = Flask(__name__)` 방식은 import 시점에 설정이 고정되어, 테스트에서 별도 설정(테스트 DB)으로 앱을 띄울 수 없습니다. 함수로 감싸면 테스트마다 독립된 앱을 생성할 수 있습니다.

### 3.2 데이터베이스 설계

필수 요구조건들과 개인적으로 필요하다고 느낀 로그를 추가하여 데이터베이스를 설계했습니다.

| 테이블 | 역할 | 필요한 이유 |
|---|---|---|
| `user` | 사용자 | 기본 요구. 잔액·상태·로그인잠금 필드 포함 |
| `product` | 상품 | 기본 요구. 상태(active/blocked/sold) 포함 |
| `report` | 신고 | 기본 요구. 중복신고 방지 제약 포함 |
| `message` | 채팅 | 확장 — 전체/1:1 채팅을 `room`으로 구분해 한 테이블로 |
| `transfer` | 송금 원장 | 확장 — append-only. 잔액의 근거(감사 가능) |
| `audit_log` | 감사 로그 | 확장 — 관리자·자동차단 행위 추적 |

핵심 설계 결정은 다음과 같습니다.

첫째, 기본키를 UUID로 정했습니다. 자동증가 정수(`1,2,3…`)는 `/product/1`, `/product/2`로 순회하는 열거(enumeration) 공격에 노출됩니다. UUID는 추측이 불가능합니다.

둘째, 금액은 INTEGER로 저장합니다. `float`는 부동소수 오차가 곧 금액 오차가 됩니다(절대규칙 9). `balance`, `amount`, `price`를 모두 정수로 두었습니다.

셋째, DB 레벨 CHECK 제약으로 이중 방어를 진행했습니다. 애플리케이션 검증(`validators.py`)에 구멍이 나거나 관리자 페이지에서 검증을 빠뜨려도 DB가 막습니다.

```sql
CHECK (balance >= 0)              -- 음수 잔액 원천 차단
CHECK (amount > 0)               -- 0원/음수 송금 차단
CHECK (from_id <> to_id)         -- 자기 송금 차단
CHECK (status IN ('active',...)) -- 임의 상태값 차단
```

넷째, 대소문자 무시 유니크 인덱스를 두었습니다. `Admin`과 `admin`이 동시에 가입되는 피싱 계정 문제를, 애플리케이션 코드(TOCTOU 취약)가 아니라 DB 인덱스로 원자적으로 차단합니다.

```sql
CREATE UNIQUE INDEX idx_user_username_nocase ON user(LOWER(username));
```

### 3.3 라우트 설계

전체 25개 엔드포인트로 구성했습니다. 상태 변경(POST)은 전부 CSRF 토큰을 요구합니다.

| 메서드 | 경로 | 인증 | 기능 |
|---|---|---|---|
| GET/POST | `/register`, `/login` | - | 인증 |
| POST | `/logout` | 필요 | 로그아웃 (POST 강제) |
| GET | `/dashboard` | 필요 | 상품 목록 |
| GET/POST | `/profile`, `/profile/bio`, `/profile/password` | 필요 | 프로필 |
| GET | `/user/<id>` | 필요 | 타 사용자 조회 |
| GET/POST | `/product/new` | 필요 | 상품 등록 |
| GET | `/product/<id>` | - | 상품 상세 |
| POST | `/product/<id>/edit`, `/delete` | 소유자 | 상품 수정/삭제 |
| GET | `/search` | - | 검색 |
| GET/POST | `/report` | 필요 | 신고 |
| GET/POST | `/wallet`, `/wallet/transfer` | 필요 | 지갑/송금 |
| GET | `/chat`, `/dm`, `/dm/<id>` | 필요 | 채팅 |
| GET | `/admin` | 관리자 | 관리 대시보드 |
| POST | `/admin/user/<id>/status` | 관리자 | 사용자 상태 |
| POST | `/admin/product/<id>/status`, `/delete` | 관리자 | 상품 관리 |
| POST | `/admin/chat/global/clear` | 관리자 | 전체채팅 비우기 |

SocketIO 이벤트는 `connect`(인증), `join_global`/`join_dm`(방 입장), `send_message`/`send_dm`(전송)으로 구성했습니다.

---

## 4. 파일·디렉터리 구조

### 4.1 전체 구조 (claude code의 도움을 받아 도식화하였습니다.)

```
secure-market/
├── app.py                 # 앱 팩토리, 보안헤더, 에러핸들러, KST필터
├── config.py              # 환경별 설정 (Dev/Test/Prod)
├── db.py                  # DB 커넥션 관리, init-db CLI
├── schema.sql             # 테이블 6개 DDL
├── extensions.py          # CSRF/RateLimit/SocketIO 인스턴스
├── decorators.py          # @login_required, @admin_required
├── validators.py          # 서버측 입력 검증 (단일 진입점)
├── audit.py               # 감사 로그 기록 헬퍼
├── seed_admin.py          # 관리자 계정 생성 전용 스크립트
├── blueprints/            # 기능별 라우트 묶음
│   ├── auth.py            #   인증
│   ├── profile.py        #   프로필
│   ├── products.py       #   상품 CRUD + 검색
│   ├── chat.py           #   전체/1:1 채팅 (SocketIO)
│   ├── reports.py        #   신고 + 자동차단
│   ├── wallet.py         #   지갑 + 송금
│   └── admin.py          #   관리자
├── templates/             # Jinja2 (자동 이스케이프)
├── static/
│   ├── style.css         #   다크 모던 디자인
│   └── js/
│       ├── chat.js       #   전체채팅 클라이언트
│       ├── dm.js         #   1:1 채팅 클라이언트
│       └── socket.io.min.js  # vendoring (CSP 준수)
├── tests/                 # pytest 53개
├── pytest.ini
├── requirements.txt
└── .env                   # 시크릿 (gitignore)
```

### 4.2 설계 철학 — 한 파일은 한 가지 일만 (관심사 분리)

파일이 많아 보이지만, 각 파일이 작고 독립적이라 오히려 이해·수정·디버깅이 쉽습니다.

| 질문 | 답이 있는 곳 | 분리한 이유 |
|---|---|---|
| 설정값은? | `config.py` | 환경별 차이를 한 곳에서 관리, 시크릿 노출 방지 |
| DB 연결은? | `db.py` | 커넥션·트랜잭션 경계를 한 곳에서 통제 |
| 입력이 유효한가? | `validators.py` | 검증이 흩어지면 빠뜨림 → 단일 관문 |
| 로그인했나? | `decorators.py` | 라우트마다 복붙 시 한 곳 누락 = 보안 구멍 |
| 확장 인스턴스는? | `extensions.py` | 순환 import(app↔blueprint) 방지 |
| 기능별 로직은? | `blueprints/*.py` | 기능 간 독립 → 한 기능 수정이 다른 기능에 영향 없음 |

특별히 분리한 파일들의 근거는 다음과 같습니다.

`extensions.py`는 CSRF/Limiter/SocketIO를 `app.py`에 두면, 블루프린트가 `limiter` 데코레이터를 쓰려고 import할 때 `app → blueprint → app` 순환 참조가 발생하기 때문에 인스턴스만 별도로 분리했습니다.

`seed_admin.py`는 관리자를 회원가입 폼으로 만들 수 없게(권한 상승 방지) 별도 스크립트로만 생성 경로를 통제하기 위해 두었습니다.

`audit.py`는 감사 로그 기록 로직을 신고(reports)와 관리자(admin) 양쪽에서 재사용하기 위해 분리했습니다.

---

## 5. 구현 상세

여기서는 구현 파일이 무슨 기능을 하는지, 무슨 공격때문에 이렇게 만들었는지 간단히 설명하겠습니다.

### 5.1 인증 (auth.py)

**회원가입, 로그인(실패 잠금·타이밍 방어), 로그아웃, 가입 시 초기 잔액 10,000 지급**

보안 근거는 다음과 같습니다. 비밀번호는 scrypt로 해시합니다. 평문 저장 시 DB 유출로 전 계정이 즉시 탈취되고 타 사이트 크리덴셜 스터핑에 악용됩니다. 로그인 실패 5회 시 15분간 계정을 잠가 무제한 브루트포스를 막습니다. 존재하지 않는 아이디도 더미 해시로 검증을 태워, 응답 시간 차이로 계정 존재 여부가 새지 않게 합니다(타이밍 공격 완화). 로그인 성공 시 `session.clear()` 후 재발급하여 공격자가 심어둔 세션 ID를 무효화합니다(세션 고정 방지). 로그아웃은 POST와 CSRF 토큰을 요구합니다. GET 방식이면 `<img src="/logout">` 한 줄로 강제 로그아웃당합니다.

### 5.2 프로필 (profile.py)

**소개글 수정, 비밀번호 변경(현재 비번 재확인), 민감정보 제외한 공개 프로필**

비밀번호 변경 시 현재 비밀번호를 재인증합니다. 세션이 탈취됐을 때 공격자가 즉시 비번을 갈아 계정을 영구 탈취하는 것을 막는 마지막 관문입니다. 공개 프로필은 `password_hash`, `balance`, `is_admin` 같은 민감 컬럼을 화면에서 숨기는 것이 아니라 SELECT에서 아예 가져오지 않습니다. 데이터가 서버 메모리에도 올라오지 않습니다.

### 5.3 상품 CRUD (products.py)

**등록/조회/수정/삭제, 이미지 업로드, 목록(카드 그리드)/상세**

상품 수정과 삭제는 처음에는 로그인 여부만 확인하면 충분하다고 생각했습니다. 하지만 URL의 id만 바꿔도 다른 사용자의 상품에 접근할 수 있는 IDOR 문제가 생길 수 있다는 점을 확인했고, 수정·삭제 요청마다 product.seller_id와 현재 로그인한 사용자를 비교하도록 구현했습니다. 화면에서 버튼을 숨기는 것만으로는 직접 요청을 보내는 공격을 막을 수 없기 때문에, 권한 검사는 항상 서버에서 수행하도록 했습니다.
이미지 업로드도 처음에는 확장자만 검사하면 될 것 같았지만, 확장자는 얼마든지 변경할 수 있다는 점이 문제였습니다. 그래서 파일의 매직바이트를 함께 확인해 실제 이미지인지 검증하도록 했고, 저장할 때는 원본 파일명을 사용하지 않고 UUID를 새로 생성하도록 변경했습니다. 이렇게 하면 파일명 충돌뿐 아니라 경로 조작과 같은 문제도 함께 방지할 수 있습니다.

### 5.4 검색 (products.py)

**상품명 LIKE 검색과 페이지네이션**

파라미터 바인딩(`?`)은 값만 안전하게 할 뿐, `LIKE` 안에서 `%`와 `_`가 와일드카드로 해석되는 것은 막지 못합니다. 사용자가 `%`만 입력하면 전체가 매칭되어 필터를 우회합니다. `escape_like()`와 `ESCAPE '\'`로 방어합니다. 페이지네이션의 `LIMIT`도 방어 역할을 합니다. `LIMIT`이 없으면 대량 데이터가 한 요청에 유출됩니다.

### 5.5 전체 채팅 (chat.py, chat.js)

**SocketIO 기반 실시간 전체 채팅과 최근 50개 히스토리**

채팅을 구현하면서 HTTP에서 사용하던 @login_required를 그대로 사용할 수 있을 거라고 생각했습니다. 하지만 Socket.IO 이벤트에는 적용되지 않는다는 점을 확인했고, connect 단계에서 직접 세션을 검사하도록 수정했습니다. 인증되지 않은 사용자는 return False를 반환해 연결 자체를 거부하도록 했습니다. 보낸 사람은 서버 세션에서 결정합니다. 클라이언트가 `sender_id`를 payload로 보내도 무시합니다. 이 검증이 없으면 아무나 관리자로 위장(스푸핑)해 메시지를 뿌릴 수 있습니다. 저장형 XSS는 저장은 원문 그대로 하고 출력은 클라이언트가 `textContent`로 처리해 방어합니다. `innerHTML`을 쓰면 `<script>`가 수신자 브라우저에서 실행됩니다. socket.io 클라이언트는 CSP(`script-src 'self'`)가 CDN을 막으므로 프로젝트에 직접 포함(vendoring)했습니다.

### 5.6 1:1 채팅 (chat.py, dm.js)

**두 사용자 간 DM과 대화 목록**

방 이름은 `":".join(sorted([uidA, uidB]))`로 생성합니다. 클라이언트는 임의의 room 문자열을 emit할 수 있으므로, room을 쪼갠 두 id 중 하나가 내 id가 아니면 남의 대화를 엿보려는 시도로 보고 차단합니다. 입장(join)뿐 아니라 전송(send)마다 검증합니다.

### 5.7 신고 / 자동 차단 (reports.py, audit.py)

**신고 접수, 임계치 도달 시 자동 차단(상품 3건은 blocked, 사용자 5건은 dormant)**

신고는 그 자체로 "임의 사용자를 차단시키는 버튼"이 될 수 있어 악용을 방지해야 합니다. 중복 신고 차단(UNIQUE 제약), 자기 신고 차단, 일일 10건 한도로, 한 명이 신고를 도배해 남을 차단시키는 것을 막습니다. 서로 다른 5명이어야 dormant가 됩니다. 자동 처리는 DB 트리거가 아니라 애플리케이션 로직으로 수행하고, 근거(`reports=3`)를 감사 로그에 남깁니다. 트리거는 추적이 어렵기 때문입니다. 시스템 자동 처리는 `actor_id=NULL`로 사람 행위와 구분합니다.

### 5.8 송금 (wallet.py)

**가상화폐 송금, 지갑/거래내역, 재인증입니다. 이 단계가 보안적으로 가장 중요**

TOCTOU(Time-Of-Check-To-Time-Of-Use)와 경합 조건 방어가 핵심입니다. `SELECT → 계산 → UPDATE` 패턴은 동시 요청이 모두 "잔액 있음"을 보고 통과해 잔액이 복제됩니다. 대신 조건부 UPDATE로 확인과 차감을 하나의 원자적 연산으로 합쳤습니다.

```sql
UPDATE user SET balance = balance - :amt WHERE id = :from AND balance >= :amt
-- rowcount == 0 이면 잔액 부족 → 롤백
```

SQLite가 쓰기를 직렬화하므로 동시 20건 중 정확히 잔액만큼만 성공합니다. 송금 시 비밀번호를 재확인해 세션 탈취가 전액 탈취로 이어지지 않게 합니다. 원장(transfer)이 잔액의 근거입니다. `user.balance`는 캐시이고, 모든 송금은 append-only 원장에 기록됩니다. 출금 합계와 입금 합계, 잔액 변동이 일치함을 테스트로 검증했습니다.

### 5.9 관리자 (admin.py, seed_admin.py)

**대시보드(사용자/상품/신고/감사로그), 상태 변경, 상품 삭제, 전체채팅 비우기**

`@admin_required`는 `login_required`를 품고 `is_admin`을 검사합니다. `/admin`을 직접 입력해도, POST를 직접 쏴도 403입니다. 화면 링크를 숨기는 것과 무관하게 서버가 막습니다. 관리자는 seed 스크립트로만 생성합니다. 회원가입 INSERT는 `is_admin`을 건드리지 않으며(DB 기본값 0), 폼에 `is_admin=1`을 주입해도 무시됩니다. 상태값은 `{active, dormant, banned}` 화이트리스트로만 받고, 모든 관리자 조치를 `actor_id`와 함께 감사 로그에 기록합니다.

### 5.10 전역 보안 (app.py)

보안 헤더(after_request)로 `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`를 적용합니다. 에러 핸들러(400/403/404/429/500)는 사용자에게 일반 메시지만 보여주고 상세(스택트레이스/SQL/경로)는 로그로만 남깁니다. 운영 시 `debug=False`로 Werkzeug 콘솔의 원격 코드 실행을 막습니다. Rate Limit은 `/login` 5/분, `/register` 3/분, `/report` 10/일, `/wallet/transfer` 10/분으로 설정했습니다.

---

## 6. 보안 설계 종합

본 프로젝트가 상정한 주요 위협과, 각 위협에 대한 방어를 종합하면 다음과 같습니다.

| 위협 | 위험 | 본 프로젝트의 방어 |
|---|---|---|
| 시크릿 하드코딩 | 세션 쿠키 위조 | 환경변수 + 32바이트 랜덤 |
| 비밀번호 평문 | DB 유출 시 전 계정 탈취 | scrypt 해시 + salt |
| CSRF 토큰 없음 | 외부 사이트발 송금/탈퇴 | CSRFProtect 전역 |
| 서버 검증 없음 | 클라이언트 우회 | validators.py 단일 관문 |
| price TEXT | 정렬·비교 오작동 | INTEGER + 범위 검증 |
| 소유권 검사 없음 | IDOR | owner 검사 (인증 ≠ 인가) |
| 소켓 무검증 브로드캐스트 | sender 스푸핑, XSS 유포 | 서버 세션 결정 + textContent |
| 신고 무검증 | 신고 폭탄 | UNIQUE + 존재검증 + 한도 |
| GET 로그아웃 | 강제 로그아웃 | POST + CSRF |
| debug=True | 원격 코드 실행 | 환경변수 분기 |
| 보안 헤더 없음 | 클릭재킹·MIME스니핑 | 4종 헤더 |
| 로그인 제한 없음 | 브루트포스 | Limiter + 계정 잠금 |

세션 관리는 서버 서명(itsdangerous) 세션 쿠키 방식을 사용합니다. 쿠키에는 `user_id`만 담고 민감정보는 매 요청 DB에서 재조회합니다. 쿠키 플래그는 `HttpOnly`(JS 탈취 방지), `SameSite=Lax`(CSRF 2차 방어), 운영 시 `Secure`(HTTPS 전용), 30분 만료로 설정했습니다.

---

## 7. 개발 과정에서 발견한 보안 약점과 조치

기능을 구현하고 검증하는 과정에서 발견한 보안 관련 약점과, 이를 어떻게 조치했는지 기록했습니다.

### 7.1 요약

| # | 발견한 약점 | 영향 | 조치 |
|---|---|---|---|
| W1 | 관리자 상품 삭제가 감사 로그 없이 수행될 뻔함 | 관리자 행위 추적 불가(요구사항 위반) | 감사 기록 전용 라우트 분리 |
| W2 | 인라인 스타일이 CSP에 차단됨 | 완화 유혹(unsafe-inline)이 XSS 방어를 약화 | CSP를 완화하지 않고 스타일을 외부 파일로 이동 |
| W3 | 웹소켓 연결이 CSP에 차단됨 | 채팅 동작 불가 | 와일드카드 대신 `connect-src 'self'` 명시 |
| W4 | 개발 서버의 소켓 실행 플래그 | 운영에서 켜지면 위험 | 개발 환경에서만 조건부 허용 |

### 7.2 상세

W1 — 관리자 상품 삭제의 감사 로그 누락. 관리자 대시보드에서 상품을 삭제할 때 기존 상품 소유자용 삭제 로직(`products.delete`)을 재사용하려 했으나, 이 경로에는 감사 로그 기록이 없었습니다. 요구사항상 모든 관리자 행위는 감사 로그에 남아야 합니다(누가 무엇을 삭제했는지 추적 불가 시 내부자 오남용을 잡을 수 없음). 감사 기록을 포함한 관리자 전용 라우트(`admin.delete_product`)를 별도로 만들고, 삭제와 감사 기록을 같은 트랜잭션으로 커밋하도록 했습니다.

W2 — 인라인 스타일과 CSP 충돌. 화면을 수정하다 보니 상품 이미지에 style="max-width:100%"가 남아 있었는데, CSP(default-src 'self') 때문에 스타일이 적용되지 않았습니다. 처음에는 unsafe-inline을 허용할까도 생각했지만, 저장형 XSS를 막기 위해 적용한 CSP의 효과가 약해질 수 있다고 판단했습니다. 결국 인라인 스타일을 전부 CSS로 분리했고, 보안 정책을 변경하지 않고도 화면 문제를 해결할 수 있었습니다.

W3 — 채팅 기능을 구현하는 과정에서 일부 브라우저에서 웹소켓 연결이 차단되는 문제가 있었습니다. 확인해 보니 default-src 'self'만으로는 ws:// 연결이 허용되지 않아 connect-src를 별도로 지정해야 했습니다. connect-src '*'로 설정하면 바로 동작했지만, 외부 웹소켓까지 모두 허용하는 것은 의도한 정책이 아니었습니다. 그래서 connect-src 'self'만 추가해 기존 CSP 정책을 유지하면서 문제를 해결했습니다.

W4 — Flask-SocketIO를 개발하면서 allow_unsafe_werkzeug 옵션이 필요하다는 점을 확인했습니다. 하지만 이 옵션은 개발용 서버 실행을 허용하기 위한 것이어서 운영 환경까지 그대로 적용하는 것은 적절하지 않다고 판단했습니다. 그래서 DEBUG가 활성화된 경우에만 해당 옵션을 사용하도록 분기했고, 운영 환경에서는 설정 실수로 인해 개발 서버가 실행되지 않도록 구성했습니다.

### 7.3 시사점

발견된 항목들의 공통점은, 문제가 생겼을 때 손쉬운 우회책(CSP 완화, 감사 없는 로직 재사용, 와일드카드 허용)이 대부분 보안을 약화시키는 방향이었다는 점입니다. 각 경우에 보안 정책을 유지하는 쪽으로 조치했고, 조치 후에는 자동화 테스트로 재발을 방지하도록 했습니다.

---

## 8. 체크리스트 및 테스트

### 8.1 자동화 테스트 (pytest 53개)

기능별로 테스트 파일을 분리하고, `pytest` 한 번으로 전체 검증이 가능합니다.

| 파일 | 검증 대상 |
|---|---|
| `test_auth.py` | 해시·SQLi·계정잠금·세션·CSRF |
| `test_products.py` | IDOR·매직바이트·가격검증 |
| `test_search.py` | LIKE 이스케이프·SQLi |
| `test_profile.py` | XSS·재인증·민감정보 |
| `test_reports.py` | 자기/중복신고·자동차단·audit |
| `test_wallet.py` | 초과/자기송금·재인증·동시 20건 경합 |
| `test_admin.py` | 403·권한상승·전체채팅비우기 |
| `test_chat.py` | 소켓인증·스푸핑·DM 엿듣기/주입 |
| `test_security_headers.py` | 헤더·스택트레이스 |

테스트 설계상 한 가지 결정을 언급하면, SQLite `:memory:` DB는 커넥션마다 별개라 요청 간 테이블이 공유되지 않습니다. 이를 해결하기 위해 테스트마다 임시 파일 DB를 생성하는 픽스처(`conftest.py`)를 구현했습니다. CSRF 방어 자체를 검증하는 테스트는 CSRF를 켠 별도 앱 픽스처를 사용합니다.

### 8.2 보안 테스트 케이스 (반드시 실패해야 정상)

| 공격 시도 | 기대 결과 | 검증 |
|---|---|---|
| username에 `' OR 1=1 --` | 로그인 실패 | 통과 |
| 상품/채팅에 `<script>` | 텍스트로 출력, 미실행 | 통과 |
| CSRF 토큰 없이 POST | 400 | 통과 |
| 미로그인 `/product/new` | 302 /login | 통과 |
| 타인 상품 delete | 403 | 통과 |
| 잔액 100인데 200 송금 | 거부, 잔액 불변 | 통과 |
| 동시 송금 20건 병렬 | 잔액 합계 보존 | 통과 |
| 로그인 6회 실패 | 계정 잠금 | 통과 |
| 일반 계정으로 `/admin` | 403 | 통과 |
| 소켓 미인증 연결 | 거부 | 통과 |
| 잘못된 요청 | 스택트레이스 미노출 | 통과 |
| `.php` 업로드 | 거부 | 통과 |

### 8.3 수동 테스트 체크리스트

브라우저에서 직접 확인하는 체크리스트를 별도 문서(`test_checklist.md`)로 작성했습니다. 각 요구사항별로 정상 동작과, 반드시 막혀야 하는 공격을 구분해 기술했습니다.

---

## 9. 유지보수 및 향후 과제

### 9.1 유지보수성 확보

관심사 분리 덕분에 버그가 생기면 해당 블루프린트만 확인하면 되고, 다른 기능을 건드릴 위험이 없습니다. 커밋은 `type(scope): 요약` 컨벤션으로 히스토리를 기능 단위로 추적할 수 있습니다. DB 접근을 `db.py` 한 곳에 모아, 향후 PostgreSQL 전환 시 변경 지점을 최소화했습니다.

### 9.2 알려진 제약 및 향후 과제

| 항목 | 현황 | 향후 |
|---|---|---|
| DB | SQLite (단일 파일) | 운영 규모 시 PostgreSQL 전환 (동시성·권한 분리) |
| Rate Limit 저장소 | in-memory | 운영은 Redis 권장 |
| 송금 중복제출 | 조건부 UPDATE로 복제는 차단 | idempotency nonce 추가 여지 |
| 소켓 서버 | 개발용 werkzeug | 운영은 gunicorn + eventlet |

### 9.3 운영 시 체크포인트

`.env`의 `FLASK_ENV=production`으로 두면 `debug=False`와 쿠키 `Secure=True`가 자동 적용됩니다. `SECRET_KEY`는 배포 환경 환경변수로 주입하며 코드·저장소에는 두지 않습니다. HTTPS(WSS)는 세션 쿠키와 웹소켓 암호화를 위해 필수입니다.

---

## 10. 실행

### 10.1 실행 방법

```bash
# 1. 환경 구성
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. .env 생성 (예시)
#   FLASK_ENV=development
#   SECRET_KEY=<python -c "import secrets;print(secrets.token_hex(32))">
#   DATABASE=market.db

# 3. DB 초기화 및 실행
flask --app app init-db
python app.py                     # http://127.0.0.1:5050

# 4. 관리자 계정 생성
python seed_admin.py admin <password>

# 5. 테스트
pytest                            # 53 passed
```

### 10.2 기술 스택 상세

| 항목 | 선택 | 이유 |
|---|---|---|
| 언어 | Python 3.11 | 명세 기준 |
| 프레임워크 | Flask | 경량, 명시적 제어 |
| DB | SQLite (WAL) | 단일 파일, 이식성 |
| 실시간 | Flask-SocketIO | 전체/1:1 채팅 |
| CSRF | Flask-WTF | 전역 토큰 |
| Rate Limit | Flask-Limiter | 브루트포스 방어 |
| 해시 | Werkzeug (scrypt) | 비밀번호 |
| 테스트 | pytest | 53개 |

### 10.3 개발 단계 요약

| 단계 | 내용 | 완료 기준 |
|---|---|---|
| 0 | 스캐폴딩 | 기동 + 테이블 생성 |
| 1 | 인증 | 평문 비밀번호 0건 |
| 2 | 프로필 | 비번 변경 재인증 |
| 3 | 상품 CRUD | 타인 상품 수정 403 |
| 4 | 검색 | LIKE 이스케이프 통과 |
| 5 | 전체 채팅 | 미인증 소켓 거부 |
| 6 | 1:1 채팅 | 제3자 room 차단 |
| 7 | 신고/자동차단 | 임계치 자동 처리 |
| 8 | 송금 | 동시 송금 잔액 보존 |
| 9 | 관리자 | 일반 접근 403 |
| 10 | 보안 마무리 | 헤더·에러핸들러 |
| 11 | 테스트 | 53개 통과 |

---

## 11. github

https://github.com/jumptop/secure-market