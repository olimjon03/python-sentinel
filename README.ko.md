# Python Sentinel

> **웹사이트·API 모니터링 · 장애 관리 · AI 기반 진단 지원**

[**웹 데모 실행**](https://python-sentinel.vercel.app) · [English](README.md) · [로컬 실행 가이드](docs/RELEASE.md) · [기술 참고 문서](docs/OPERATOR_REFERENCE.md)

| 제품 상태 | 프런트엔드 | 백엔드 | 인프라 |
|---|---|---|---|
| 로컬 릴리스 후보 | Next.js · TypeScript | Python · FastAPI | PostgreSQL · Redis · Celery |

---

## 1. 프로젝트 소개

Python Sentinel은 개발자와 서비스 운영자가 모니터링 권한을 보유한 웹사이트 및 API의 접근 가능 여부, 응답 속도, 장애 발생과 복구 과정을 파악할 수 있도록 설계한 풀스택 서비스 안정성 모니터링 프로젝트입니다.

개별 URL을 수동으로 확인하는 대신, 워크스페이스에서 모니터 실행 주기, 점검 기록, 장애 확인 및 복구, 진단 신호와 알림 미리보기를 하나의 대시보드로 관리할 수 있습니다. 웹 시스템이나 유료 API 없이도 독립적인 Python CLI를 사용할 수 있습니다.

**대상 사용자:** 개인 프로젝트를 운영하는 개발자, 소규모 엔지니어링 팀, 관측 가능성(Observability), 안전한 API 설계, 비동기 작업, 장애 대응을 실습하려는 학습자입니다.

> [!NOTE]
> 공개 Vercel 사이트는 합성 데이터를 사용하는 인터랙티브 포트폴리오 데모입니다. 실제 웹사이트 점검, 사용자 로그인, 외부 알림 발송 및 워크스페이스 API 노출은 비활성화되어 있습니다. 별도의 로컬 워크스페이스 구현은 일회용 테스트 인프라에서 검증했으며, 모니터링 백엔드의 운영 환경 호스팅은 아직 검증하지 않았습니다.

## 2. 웹 대시보드 체험

| 대시보드 영역 | 공개 데모에서 체험할 수 있는 기능 |
|---|---|
| 모니터 개요 | 활성 및 일시 중지 모니터, 도메인 만료 상태, 상태별 요약 |
| 모니터 제어 | 검색, 필터, 실행 주기 변경, 일시 중지·재개 및 예시 모니터 보관 |
| 점검 기록 | 응답 시간 차트, 최근 성공 비율, 최대 지연 시간, 점검 간격 누락 표시 |
| 장애 관리 | 예시 장애·복구 타임라인 조회 및 진행 중인 장애 확인 |
| 알림 설정 | 모니터별 채널 활성화 및 재알림 제한 시간 변경 |
| 데모 초기화 | 초기 합성 데이터 복원. 변경 사항은 세션 외부에 저장되지 않음 |

[python-sentinel.vercel.app](https://python-sentinel.vercel.app)에 접속한 뒤 모니터의 **History**를 선택하세요. 차트와 장애 타임라인을 확인하고 장애의 **Acknowledge**를 누른 다음, **Reset demo**로 초기화할 수 있습니다.

## 3. 시스템 아키텍처

```mermaid
flowchart TB
    subgraph Public["공개 포트폴리오 배포"]
        Visitor["방문자 / 모바일·데스크톱"] --> Demo["Vercel · Next.js<br/>합성 데이터 데모"]
        Demo --> Fixture["메모리 내 예시 데이터"]
    end
    subgraph Private["별도로 구성하는 로컬 워크스페이스"]
        Operator["권한 있는 운영자"] --> Dashboard["Next.js 워크스페이스 대시보드"]
        Dashboard -->|REST + WebSocket| API["FastAPI · 접근 제어"]
        Auth["Supabase Auth / Google 어댑터"] --> API
        API <--> DB[("PostgreSQL<br/>모니터 · 결과 · 장애")]
        Beat["Celery Beat"] --> Broker[("비공개 Redis")]
        DB --> Beat
        Broker --> Worker["Celery 워커<br/>승인 및 외부 연결 검사"]
        Worker --> Target["승인된 HTTPS 대상"]
        Worker --> DB
        DB --> Analyst["오프라인 진단 및 이상 탐지"]
        Analyst --> API
        DB --> Outbox["알림 아웃박스<br/>미리보기 전용"]
        API --> Metrics["선택형 Prometheus 지표"]
        Metrics --> Grafana["로컬 Grafana 대시보드"]
    end
    subgraph CLI["독립 로컬 도구"]
        Shell["Python CLI"] --> Check["단일 / 제한된 배치 점검"]
        Check --> SQLite[("선택형 SQLite 기록")]
        SQLite --> LocalUI["읽기 전용 로컬 대시보드"]
    end
    classDef demo fill:#0f766e,color:#fff,stroke:#0f766e
    classDef core fill:#1d4ed8,color:#fff,stroke:#1d4ed8
    class Demo,Fixture demo
    class API,Worker,DB core
```

공개 데모는 비공개 워크스페이스에 연결되지 않습니다. CLI는 독립적인 신뢰 경계를 가진 도구이며 권한 있는 운영자만 사용해야 합니다. 관측 가능성 샌드박스는 별도로 구성하며 워커 또는 프런트엔드를 자동 실행하지 않습니다.

## 4. 주요 기능

| 기능 | 상세 설명 | 제공 범위 |
|---|---|---|
| HTTP 모니터링 | 상태 코드, 응답 헤더까지의 지연 시간, UP/DOWN, 정제된 타임아웃·연결·TLS 오류 | CLI 및 구성된 워커 |
| 엔드포인트 검증 | 최근 저장된 응답이 예상 상태 코드와 지연 시간 한도를 충족하는지 비교 | 워크스페이스 API |
| TLS 및 도메인 만료 | 검증된 HTTPS 서버 인증서 만료 기록, 운영자 입력 도메인 등록 만료일 표시 | 워크스페이스 |
| 실행 스케줄링 | 30초·1분·5분·10분 간격, 일시 중지·재개, 실행 수 제한 및 행 잠금 | 구성된 워커 |
| 모니터 관리 | 워크스페이스 단위 등록, 주기 변경, 보관. 승인된 대상만 등록 | 워크스페이스 / 데모 예시 제어 |
| 결과 스트리밍 | WebSocket 재연결 및 기록 갱신, 응답 시간과 샘플 성공 비율 표시 | 워크스페이스 / 데모 예시 차트 |
| 장애 생명주기 | 실패 기록, 진행 중 장애 확인, 복구 이력 보존, 중복 상태 전이 방지 | 워크스페이스 / 데모 예시 타임라인 |
| 알림 | 트랜잭션 아웃박스, 제한된 재시도 및 채널·재알림 간격 설정. Telegram, 이메일, Slack, Discord, Web Push | 모의 발송 전용 |
| AI 진단 지원 | 관측된 실패 유형 요약 및 다음 확인 항목 제시. 선택형 OpenAI/DeepSeek 호환 클라이언트로 우선순위 결정 | 기본 오프라인 / 어댑터 모의 테스트 |
| 이상 탐지 | 최근 지연 시간 및 선택형 트래픽 집계와 과거 기준 비교, 최근 실패 위험 신호 표시 | 워크스페이스 / 통계적 휴리스틱 |
| 상태 페이지 | 소유자가 공개할 구성 요소와 이름을 선택. 비공개 대상과 원시 로그는 공개하지 않음 | 로컬 API / 명시적 공개 설정 |
| 관리자 기능 | 소유자 권한으로 viewer/editor 역할 관리, API 키 교체·폐기, 감사 이력 조회 | 구성된 워크스페이스 |
| 관측 및 복구 | Prometheus, Grafana, 일회용 Compose 테스트, 데이터베이스 영속성 및 복원 검증 | 로컬 샌드박스 |

샘플 성공 비율은 저장된 점검 중 성공한 비율이며 시간 가중 가동률이 아닙니다. 애플리케이션 트래픽을 분석하려면 권한 있는 수집기가 완료된 1분 단위의 요청 수를 제공해야 합니다. 프로브 빈도는 사용자 트래픽이 아닙니다. 위험 신호는 휴리스틱이며, 보정된 예측 확률이나 확정적인 원인 분석을 의미하지 않습니다.

## 5. 모니터링 작동 방식

```mermaid
flowchart LR
    A["대상 승인 및<br/>점검 주기 설정"] --> B["스케줄러가 실행 대상 선택"]
    B --> C["워커가 승인 상태,<br/>목적지, 중지 상태 검사"]
    C --> D["HTTP / HTTPS 점검"]
    D --> E["정제된 결과 저장"]
    E --> F["기록 및 장애 상태 갱신"]
    F --> G["대시보드 / WebSocket"]
    F --> H["알림 미리보기"]
    F --> I["진단 신호"]
    classDef action fill:#1d4ed8,color:#fff,stroke:#1d4ed8
    class C,E,F action
```

### 장애 생명주기

```mermaid
stateDiagram-v2
    state "정상" as Healthy
    state "장애 발생" as Open
    state "운영자 확인" as Acknowledged
    state "복구 완료" as Recovered
    [*] --> Healthy
    Healthy --> Open: 점검 실패
    Open --> Open: 추가 실패
    Open --> Acknowledged: 운영자 확인
    Acknowledged --> Acknowledged: 추가 실패
    Open --> Recovered: 점검 성공
    Acknowledged --> Recovered: 점검 성공
    Recovered --> Healthy: 모니터링 계속
```

복구 이후에도 장애 이력은 보존됩니다. 확인 요청을 반복하더라도 최초 확인 시각은 변경되지 않습니다. 실행 주기는 작업 시작 사이의 최소 간격으로, 큐 용량 및 워커 상태에 따라 달라질 수 있습니다. 워커가 비정상 종료되면 점검이 다시 수행될 수 있습니다.

## 6. 기술 스택

| 계층 | 사용 기술 | 담당 역할 |
|---|---|---|
| 프런트엔드 | Next.js, React, TypeScript, CSS | 반응형 대시보드 및 예시 워크플로 |
| API | Python, FastAPI, Uvicorn, WebSocket | 요청 검증, 접근 제어, 저장 결과 및 스트리밍 |
| 저장소 | PostgreSQL, SQLite | 워크스페이스 데이터 및 선택형 CLI 로컬 기록 |
| 백그라운드 작업 | Redis, Celery, Celery Beat | 스케줄링, 워커 실행, 알림 미리보기 처리 |
| 인증 | Supabase Auth, Google 로그인 어댑터 | 검증된 세션 및 워크스페이스 접근 권한 |
| 데이터 분석 | Python 통계, 선택형 모델 클라이언트 인터페이스 | 관측 근거에 기반한 진단 및 이상 탐지 |
| DevOps | Docker Compose, Prometheus, Grafana, GitHub Actions | 로컬 관측, 자동화 테스트, 복원 검증 |
| 호스팅 | Vercel | 공개 합성 데이터 프런트엔드 데모 |

## 7. 빠른 시작

### A. 독립 Python CLI

Python 3.11 이상이 필요하며 이 모드에는 외부 패키지나 유료 API가 필요하지 않습니다.

```sh
git clone https://github.com/olimjon03/python-sentinel.git
cd python-sentinel
python3 -m sentinel --help
python3 -m sentinel https://example.com --timeout 10 --json
python3 -m sentinel https://example.com --json --save
python3 -m sentinel --history --summary --limit 50 --json
python3 -m sentinel --dashboard
```

[localhost:8765](http://127.0.0.1:8765)를 엽니다. 예시 URL은 자신이 소유하거나 점검 권한을 보유한 대상으로 변경하세요. 기록 저장, 필터, 종료 코드 및 배치 점검은 [기술 참고 문서](docs/OPERATOR_REFERENCE.md)를 참고하세요. CLI 대시보드는 루프백 주소에서만 사용합니다.

### B. Next.js 인터랙티브 데모

Node.js 22 또는 24가 필요합니다. 저장소 루트에서 실행합니다.

```sh
cd web
npm ci
npm run build
npm start
```

[localhost:3000](http://127.0.0.1:3000)을 엽니다. 워크스페이스 환경 변수를 설정하지 않으면 합성 데이터를 사용하는 데모가 실행됩니다.

### C. 선택형 로컬 API 및 인프라

전용 Python 가상 환경, 구성된 PostgreSQL 데이터베이스 및 비공개 Redis를 사용합니다. [로컬 릴리스 가이드](docs/RELEASE.md), [워크스페이스 구성](web/README.md), [워커 가이드](docs/worker.md), [관측 가능성 샌드박스](docs/LOCAL_STACK.md)를 참고하세요. 새 전용 데이터베이스에 마이그레이션 001–012를 순서대로 적용합니다. 로컬 신뢰 설정을 외부에 공개하거나 프런트엔드 소스에 비밀 정보를 입력하지 마세요.

## 8. 보안 및 검증

- 승인된 워크스페이스 대상만 실행 가능하며, 외부 연결 목적지는 허용된 IPv4 목록 및 TLS 호스트 이름 검증을 거칩니다. 별도의 네트워크 외부 연결 제한도 필요합니다.
- 워크스페이스 역할과 API 키 범위에 따라 접근을 제한합니다. 키는 해시로 저장되고 폐기 가능합니다. 상태 페이지는 명시적으로 공개한 구성 요소만 표시합니다.
- CLI는 신뢰할 수 있는 로컬 운영자용 도구입니다. 사설 주소를 차단하지 않으며 공개 URL 요청 서비스가 아닙니다.
- 알림 미리보기는 외부 수신자에게 메시지를 보내지 않습니다. 진단은 기본적으로 오프라인이며 유료 모델 호출이 필요하지 않습니다.
- GitHub Actions 검증: Python 3.11/3.12, CLI 및 Node 테스트, API 테스트, 일회용 PostgreSQL·Redis/Celery, Chromium 대시보드 테스트, Compose 영속성 및 백업·복원 검증.

```sh
python3 -m unittest discover -s tests -v
node --test tests/test_*.mjs
```

[CI 워크플로](https://github.com/olimjon03/python-sentinel/actions) · [릴리스 및 복원 가이드](docs/RELEASE.md)

## 9. 저장소 구조

```text
python-sentinel/
├── sentinel/             # CLI, FastAPI, 워커, 저장소 및 분석
├── web/                  # Next.js 대시보드 및 인증 어댑터
├── migrations/           # PostgreSQL 스키마 마이그레이션
├── tests/                # CLI, 진단, 보안 및 UI 테스트 데이터
├── api_tests/            # 서비스 및 스트리밍 테스트
├── db_tests/             # 워크스페이스, 장애, 워커 통합 테스트
├── ops/                  # 지표, Grafana, 브로커 및 복원 도구
├── docs/                 # 로컬 운영, 구성 및 릴리스 가이드
└── .github/workflows/    # 자동화 검증
```

## 10. 릴리스 상태

- **공개 데모:** Vercel에 배포했으며 문서 응답 HTTP 200, 비공개 워크스페이스 API 경로 404를 확인했습니다. 소스 스냅샷: `7b57b68`.
- **로컬 워크스페이스:** 구현 완료 및 모의 데이터·일회용 서비스에서 검증. 공개 운영용 모니터링 백엔드는 아닙니다.
- **운영 환경 미검증:** 실제 Google OAuth, 외부 알림 발송, 유료 모델 호출, 공개 백엔드 보안 및 운영 규모의 부하입니다.
- **배포 연동:** GitHub 소스 스냅샷에서 데모를 배포했습니다. 자동 GitHub → Vercel 배포는 별도의 GitHub 연동 설정이 필요합니다.

---

**Python Sentinel** · [Olimjon](https://github.com/olimjon03)의 엔지니어링 포트폴리오 프로젝트  
[English README](README.md) · [웹 데모 실행](https://python-sentinel.vercel.app)
