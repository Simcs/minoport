# Minoport

개인용 멀티 포트폴리오 · 계좌 · 자산배분 · 리밸런싱 관리 웹 애플리케이션입니다.  
여러 증권사·거래소에 흩어진 자산(국내/미국 주식·ETF, KRX 금현물, 업비트 암호화폐, 현금/CMA)을 통합 추적하고, 목표 비중 기반 적립 매수·리밸런싱, 외부 순입금 원장 기반 성과 분석, 프라이빗 디스플레이 및 서버 단 읽기 전용 외부 공유 기능을 제공합니다.

> [!NOTE]
> 이 프로젝트는 **AWS AI-DLC (AI-Driven Development Life Cycle)** 워크플로우를 활용해 요구사항 분석(Inception) → 유닛 분할·기능 설계·코드 생성·속성 기반 테스트(Construction) → 빌드/통합 검증 단계를 거쳐 작성되었습니다.  
> 워크플로우 규칙은 `.aidlc/` 디렉터리에 포함되어 있습니다.

![Minoport 메인 대시보드 (프라이빗 디스플레이 블러 모드)](docs/images/dashboard-main.png)

---

## 주요 기능

### 1. 통합 대시보드 & 프라이빗 디스플레이
- **멀티 포트폴리오 · 계좌 통합 집계**: 포트폴리오별 목표 vs 실제 비중을 이중 도넛 차트(`비교` / `실제` / `목표`)와 괴리율(`%p`)로 시각화합니다.
- **프라이빗 디스플레이 (기본 블러)**: 로그인 시 모든 금액·손익·수익률이 기본 블러 처리되며, 개별 클릭 해제 또는 상단 토글로 전환할 수 있습니다. (같은 탭 새로고침 유지, 로그아웃·새 탭 시 기본 가림 복귀)
- **공유 모드 (1,000만 원 기준 비율 환산)**: 화면 시연·캡처 시 총 평가금을 `1,000만 원`으로 비례 환산하고 투자원금·평단가·손익·수익률은 `-`로 비노출합니다.
- **서버 단 읽기 전용 외부 공유 링크 (`/share/[token]`)**: 관리자 로그인 없이 공유 토큰으로 포트폴리오 비중과 1,000만 원 환산 평가 추이만 열람할 수 있으며, 실제 원금·수익·계좌·자격증명 정보는 서버 응답에서 원천 제외됩니다.

### 2. 실시간 시세 · 브로커 자동 동기화
- **공개 시세 자동 수집 (`APScheduler`)**: Yahoo Finance(국내/미국 주식·ETF, `USD/KRW` 환율), 업비트 공개 시세, 네이버/KRX 금현물 1g 시세를 장중 5분 / 장외 60분 주기로 갱신합니다.
- **브로커 API 연동**:
  - **업비트 (`UPBIT`)**: 잔고(보유 수량·평단가·KRW 예수금) 자동 조회(`SYNC_ONLY`) 및 자동 주문(`FULL_AUTO`) 지원
  - **한국투자증권 (`KIS_REAL` / `KIS_PAPER`)**: OAuth2 토큰 자동 캐싱, 국내·미국 잔고 조회 및 주문 지원
  - **수동 계좌 (`MANUAL`)**: 삼성증권(위탁·ISA·연금·CMA·금현물) 등 API 미지원 계좌는 인라인 수량/평단가 보정 및 수동 체결 확인으로 관리
- 모든 API 키·시크릿·계좌번호는 **Fernet(AES-128-CBC + HMAC)** 암호화 저장되며 응답 시 마스킹됩니다.

### 3. 여유금 배분 매수 & 정기 리밸런싱 (`/trading`)
- **여유금 배분 매수**: 이번 달 투자 가능 금액을 입력하면 `괴리율 보정` 또는 `고정 비중` 방식으로 종목별 매수 수량·금액을 자동 계산합니다.
- **정기 리밸런싱**: 설정된 리밸런싱 주기가 도래하면 헤더 배지로 알림을 표시하고 매도/매수 계획을 산출합니다.
- **자동 실행 & 수동 체결 가이드**: `FULL_AUTO` 계좌는 승인 후 주문 실행(또는 `Dry-run`), 수동 계좌는 실제 체결 수량·단가를 입력해 이동평균 단가로 즉시 반영합니다.

### 4. 순입금 원장 · 기간 투자성과 (`From~To`) · 월별 자산 추이 (`/history`)
- **기간 투자성과 분석 (`From ~ To`)**: 매일 `23:45 KST` 및 동기화 시 자동으로 일별 스냅샷(`daily_snapshots`)을 누적 저장하고, 원하는 시작일~종료일(또는 `1주` / `1개월` / `3개월` / `6개월` / `YTD` / `1년` / `전체`) 기준으로 **투자손익 · 투자수익률(일수 가중 Modified Dietz) · 시간가중수익률(TWR) · 기초/기말 평가금액 · 순 입출금 · 기간 가중 투자원금**을 전체 통합 및 포트폴리오별로 비교합니다.
- **포트폴리오별 외부 순입금 원장**: 리밸런싱·익절 재매수로 왜곡되는 매수원가 대신, 실제 외부 입출금(`초기 기준 순입금` / `추가 입금` / `외부 출금`) 기준으로 실현+미실현 통합 수익금과 수익률을 계산합니다.
- **월별 스냅샷**: 매월 말일 `23:30 KST` 자동 캡처, 수동 캡처, 특정 월 직접 추가·보정·삭제 및 구간 수익률 요약을 지원합니다.

### 5. 설정 · 시트 이관 · 백업 (`/settings`)
- 기존 구글 시트(`.xlsx` / `.csv`) 일괄 파싱·미리보기·이관
- 전체 데이터 JSON/Excel 백업 내보내기 (암호화 시크릿 제외)
- 브로커 자격증명·계좌 CRUD, 포트폴리오/자산군/목표 비중 편집, 외부 공유 링크 발급·회수

---

## 기술 스택

| 영역 | 기술 |
|---|---|
| **Backend** | Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, SQLite, APScheduler, httpx, Cryptography (Fernet), Argon2id, PyJWT |
| **Frontend** | Next.js 15 (App Router), React 19, TypeScript, Recharts, Lucide Icons, Pretendard |
| **Test** | pytest, Hypothesis (Property-Based Testing), Vitest, React Testing Library |
| **Infra** | Docker Compose (Multi-stage build), 로컬 SQLite 볼륨 (`./data:/app/data`) |

---

## 디렉터리 구조

```text
minoport/
├── apps/
│   ├── backend/                 # FastAPI API 서버 · 도메인 엔진 · 어댑터 · 스케줄러 · Alembic
│   │   ├── alembic/versions/    # DB 마이그레이션 (0001 ~ 0005)
│   │   ├── app/
│   │   │   ├── adapters/        # KIS · Upbit 브로커 어댑터 & 공개 시세 클라이언트
│   │   │   ├── core/            # 설정, DB, 보안(Argon2/Fernet/JWT), 장시간 판별
│   │   │   ├── domain/          # 고정소수점 평가 엔진, 매수/리밸런싱 플래너, 시트 파서
│   │   │   ├── models/          # SQLAlchemy ORM 모델
│   │   │   ├── repositories/    # 데이터 접근 계층
│   │   │   ├── routers/         # REST API 엔드포인트
│   │   │   ├── scheduler/       # 시세/계좌 Polling 및 월말 스냅샷 스케줄러
│   │   │   └── services/        # 비즈니스 서비스 계층
│   │   └── tests/               # 단위 · Hypothesis PBT · 통합 테스트
│   └── frontend/                # Next.js 15 웹 애플리케이션
│       ├── app/                 # /, /portfolios/[id], /trading, /history, /settings, /share/[token]
│       ├── components/          # 대시보드 차트·테이블, 매매, 이력/순입금, 설정 컴포넌트
│       ├── contexts/            # AuthContext, PrivacyContext
│       └── tests/               # Vitest + RTL 테스트
├── .aidlc/                      # AI-DLC 워크플로우 규칙 정의
├── docs/images/                 # README 스크린샷
├── docker-compose.yml
└── .env.example
```

---

## 시작하기

### 1. 환경변수 설정 (`.env`)

루트의 `.env.example`을 복사해 `.env`를 생성하고 필수 키를 채웁니다.

```bash
cp .env.example .env
```

키 생성 예시:
```bash
# MASTER_ENCRYPTION_KEY (Fernet 32-byte URL-safe base64)
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# JWT_SECRET (32자 이상 랜덤 시크릿)
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

주요 환경변수:
- `MASTER_ENCRYPTION_KEY` (필수): 브로커 API 키·계좌번호 암호화 키
- `JWT_SECRET` (필수): 관리자 JWT 서명 시크릿
- `DATABASE_URL`: Docker 기본값 `sqlite:////app/data/minoport.db` (로컬 실행 시 `sqlite:///./data/minoport.db`)
- `CORS_ORIGINS`: 기본값 `http://localhost:3000`
- `ADMIN_INITIAL_USERNAME`, `ADMIN_INITIAL_PASSWORD`: 선택 사항 (비워두면 최초 `/setup` 화면에서 관리자 계정 등록)
- `POLL_INTERVAL_OPEN_MINUTES` (기본 `5`) / `POLL_INTERVAL_OFF_MINUTES` (기본 `60`)
- `SCHEDULER_ENABLED` (기본 `true`) / `DEFAULT_USD_KRW_RATE` (기본 `1350.0000`)

### 2. Docker Compose 실행 (권장)

```bash
docker compose up --build -d
```

- 웹 UI: `http://localhost:3000`
- 백엔드 API: `http://localhost:8000` (헬스체크: `GET /api/health`)
- 컨테이너 기동 시 `alembic upgrade head`가 자동 실행되며 SQLite DB는 `./data/minoport.db`에 영구 저장됩니다.

---

## 로컬 개발 & 테스트

### 백엔드 (`apps/backend`)

```bash
cd apps/backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

백엔드 테스트 실행 (단위 · Hypothesis PBT · API 통합 테스트 85건):
```bash
pytest -v
```

### 프론트엔드 (`apps/frontend`)

```bash
cd apps/frontend
npm install
npm run dev
```

프론트엔드 테스트 · 타입 체크 · 프로덕션 빌드 (Vitest 9개 파일 / 38건):
```bash
npm test
npm run typecheck
npm run build
```

---

## 원격 접속 & 외부 읽기 전용 공유 (Tailscale 예시)

- **본인 전용 원격 접속**: Tailscale 설치 후 `http://<Tailscale-IP>:3000`으로 PC·모바일에서 안전하게 접속할 수 있습니다.
- **타인 읽기 전용 공유**:
  1. `/settings` → **외부 공유** 탭에서 공유 링크(`/share/<토큰>`) 발급
  2. 외부 공개가 필요할 때만 `tailscale funnel --bg 3000` 실행 후 `https://<tailscale-host>/share/<토큰>` 전달
  3. 공유 종료 시 링크 회수 및 `tailscale funnel --bg off`로 포트 닫기
