# Multilingual Sentiment Analysis Service — FastAPI · Celery · Redis · PostgreSQL

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Hugging Face](https://img.shields.io/badge/Transformers-FFD21E?style=flat-square&logo=huggingface&logoColor=black)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy_2-D71F00?style=flat-square&logo=sqlalchemy&logoColor=white)
![Celery](https://img.shields.io/badge/Celery-37814A?style=flat-square&logo=celery&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white)

> [포트폴리오 홈](https://github.com/ariuck) · 다음 단계: [이미지 분류 API (fastapi_resnet18)](https://github.com/ariuck/fastapi_resnet18) — 같은 캐시·비동기 구조를 Vision 모델에 적용

문장을 입력하면 Hugging Face 다국어 감정분석 모델로 **긍정·부정 감정과 점수**를 알려 주는 웹 서비스입니다.
한 번만 분석하는 **동기 API**와, 글을 저장해 두고 분석은 Worker가 맡는 **비동기 CRUD**를 같은 서비스 안에서 비교할 수 있게 만들었습니다.

| 항목 | 내용 |
|---|---|
| 모델 | [`tabularisai/multilingual-sentiment-analysis`](https://huggingface.co/tabularisai/multilingual-sentiment-analysis) (Transformers `pipeline`, 프로세스당 1회 로드) |
| 기능 | 즉시 분석(저장 안 함) · 글 작성/조회/수정/삭제 · 수정 시 재분석 · 상태 자동 갱신 |
| 비동기 | 저장 → Celery에 **ID만** 전달 → 즉시 응답(303), Worker가 분석 후 DB 갱신 |
| 캐시 | Redis, 키 = `SHA-256(모델ID + 문장)`, TTL 600초 — MISS 1.2s → HIT **0.0004s** |
| DB | PostgreSQL (`text_items`), SQLAlchemy 2.0 ORM |

## 아키텍처

```mermaid
flowchart LR
    B["Browser<br/>Jinja2 템플릿"]

    subgraph app["FastAPI"]
        R["router.py<br/>입력 검증 1~500자"]
        S["services.py<br/>analyze_text()"]
    end

    subgraph docker["Docker Compose"]
        RC[("Redis DB/1<br/>분석 캐시")]
        RB[("Redis DB/2·3<br/>Broker · Result")]
        PG[("PostgreSQL<br/>text_items")]
    end

    W["Celery Worker<br/>analyze_textitem_task"]
    M["HF Transformers<br/>감정분석 모델"]

    B -- "POST /predict/ (동기)" --> R --> S --> M
    B -- "POST /new/ · /items/{id}/edit/" --> R
    R -- "PENDING 저장" --> PG
    R -- "item_id, revision" --> RB --> W
    W --> S
    S <-- "HIT / MISS" --> RC
    W -- "DONE / FAILED" --> PG
    B -- "GET /items/{id}/status (2초)" --> R
```

## 비동기 처리 흐름

```mermaid
sequenceDiagram
    actor U as 사용자
    participant F as FastAPI
    participant DB as PostgreSQL
    participant Q as Redis Broker
    participant W as Celery Worker
    participant C as Redis Cache

    U->>F: POST /new/ (문장)
    F->>DB: TextItem 저장 (PENDING, revision=1)
    F->>Q: analyze_textitem_task(id, revision)
    F-->>U: 303 → 상세 화면 (즉시)
    Q->>W: 작업 전달
    W->>DB: id로 조회, revision 확인
    W->>C: 캐시 조회
    alt MISS
        W->>W: 모델 추론 (~1.2s)
        W->>C: 결과 저장 (TTL 600s)
    end
    W->>DB: label · score · DONE
    loop PENDING 동안 2초마다
        U->>F: GET /items/{id}/status
    end
    F-->>U: DONE → 화면 새로고침
```

## 구현 포인트

| 문제 | 처리 |
|---|---|
| 분석 중에 글을 수정하면, 늦게 끝난 **이전 작업이 새 내용을 덮어씀** | 수정할 때마다 `revision += 1`, Worker는 시작 전·저장 직전 두 번 revision을 비교해 오래된 작업은 `ignored` |
| Broker(Redis)가 꺼져 작업 등록이 실패하면 글이 영원히 PENDING | 등록 실패 시 `FAILED` + `BROKER_UNAVAILABLE` 즉시 기록 |
| Worker 내부 예외가 화면에 그대로 노출 | 예외 **클래스 이름만** `error_message`에 저장 |
| 같은 문장을 반복 분석 | 모델 ID를 키에 포함한 SHA-256 캐시 — 모델을 바꾸면 이전 캐시를 자동으로 쓰지 않음 |
| 동기 API와 비동기 경로 비교 | 동기 `/predict/`는 `use_cache=False`로 항상 모델 시간을 측정, Worker는 캐시 사용 |
| 기존 테이블에 비동기 컬럼 추가 | `migrate_06.py` — 없는 컬럼만 `ALTER TABLE`, 반복 실행 가능 |

## 측정 결과

| 항목 | 결과 |
|---|---|
| 동기 `/predict/` 응답 | 약 1초 (CPU 추론) |
| 비동기 `/new/` 응답 | **25ms** (303), Worker가 1.2초 후 `DONE` |
| 같은 문장 재분석 | 캐시 HIT **0.006초** (Worker 전체), 캐시 조회 자체 0.0004초 |
| 입력 검증 | 빈 문장 · 501자 → 400 |
| 수정 · 삭제 | 수정 시 재분석(Positive 0.83 → Negative 0.80), 삭제 후 404 |

## 화면 · API

| 경로 | 설명 |
|---|---|
| `GET/POST /predict/` | 즉시 분석 (저장 안 함, 동기) |
| `GET /items/` | 글 목록 · 상태 |
| `GET/POST /new/` | 글 작성 → 비동기 분석 |
| `GET /items/{id}/` | 상세 (PENDING이면 2초마다 상태 조회 후 자동 새로고침) |
| `GET /items/{id}/status` | 상태 JSON (`status`, `label`, `score`) |
| `GET/POST /items/{id}/edit/` | 수정 → 재분석 |
| `GET/POST /items/{id}/delete/` | 삭제 |
| `GET /health` · `/docs` | 상태 확인 · Swagger |

## 실행

```bash
git clone https://github.com/ariuck/fastapi_sentiment.git
cd fastapi_sentiment
cp .env.example .env                  # DATABASE_URL 입력 (PostgreSQL :5433)
docker compose up -d                  # Redis(:6380) · PostgreSQL(:5433)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m sentiment.migrate_06        # 테이블 · 컬럼 준비
```

터미널 2개:

```bash
# Worker
celery -A sentiment.celery_app:celery_app worker --loglevel=info --pool=solo
# Web
uvicorn main:app --reload
```

브라우저: http://127.0.0.1:8000/items/ · 최초 실행 시 모델을 내려받으므로 인터넷이 필요합니다. `setup_and_run.sh`는 uv 설치 → 가상환경 → 패키지 → 테스트 → 실행을 한 번에 처리합니다.

```bash
python -m pytest -q    # health · CRUD · predict (모델은 monkeypatch로 대체)
```

## 구조

```text
fastapi_sentiment/
├── main.py                 # FastAPI 앱, 테이블 생성, /health
├── sentiment/
│   ├── router.py           # 화면 · CRUD · 상태 API, 입력 검증, 작업 등록
│   ├── services.py         # Redis 캐시 + 모델 호출
│   ├── hf_model.py         # pipeline 로드(lru_cache) · 결과 정규화
│   ├── tasks.py            # Celery 작업 (revision 검사)
│   ├── celery_app.py       # Broker · Result backend 설정
│   ├── models.py · db.py   # SQLAlchemy 모델 · 세션
│   └── migrate_06.py       # 비동기 컬럼 추가 마이그레이션
├── templates/sentiment/    # 목록 · 상세 · 폼 · 삭제 확인 · 즉시 분석
├── static/css/
├── tests/test_web.py
└── compose.yaml            # Redis · PostgreSQL
```

## 배운 점

- **비동기는 "빠르게 응답"하는 것이지 "빨리 끝나는" 것이 아니다.** 접수 응답은 25ms지만 결과는 Worker 처리 시간 + 폴링 간격만큼 늦게 보인다.
- **작업 큐에는 데이터 대신 ID를 넘긴다.** Worker가 DB에서 최신 상태를 다시 읽어야 수정·삭제된 글을 올바르게 처리할 수 있다.
- **캐시 키에 모델 버전을 넣어야** 모델 교체 후에도 이전 결과가 섞이지 않는다.
