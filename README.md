# 02 감정분석 실습

프로젝트: /home/user1/fastapi_sentiment

## 지금 실행

기존 VS Code의 WSL Ubuntu 터미널에서:

```bash
cd ~/fastapi_sentiment
bash setup_and_run.sh
```

스크립트는 uv 준비 → Python 3.12 가상환경 → 패키지 설치 → 교재 pytest → 실제 모델과 웹 요청 검증 → Uvicorn 실행 순서로 진행합니다.
최초 패키지와 모델 다운로드는 인터넷 연결이 필요하고 시간이 걸릴 수 있습니다.
시스템 Python이나 셸 설정을 변경하지 않으며, uv가 없으면 프로젝트의 .tools/bin에 설치합니다.
PyTorch는 GPU 드라이버 설정이 필요 없는 CPU 버전으로 준비합니다.

브라우저: http://127.0.0.1:8000/predict/
상태 확인: http://127.0.0.1:8000/health
API 문서: http://127.0.0.1:8000/docs
종료: Ctrl+C

## 다음 실행

```bash
bash run.sh
```

교재 명령을 직접 실행하려면:

```bash
source .venv/bin/activate
python -m pytest -q
python model_test.py
python -m uvicorn main:app --reload
```

## 준비 및 검증 상태

- 교재 02의 Python, HTML, CSS 및 테스트 코드 7개를 원문 그대로 생성했습니다.
- 파일 내용이 교재와 일치하고 Linux LF 줄바꿈이며 UTF-8 BOM이 없음을 확인했습니다.
- 사용자가 setup_and_run.sh를 실행한 결과를 .setup/setup.log와 .setup/runtime_check.json에서 확인했습니다. Python 3.12 가상환경과 패키지 설치 완료, pytest 3개 통과, 실제 모델 추론 및 모든 웹 요청 검증 성공입니다. 서버 실행 후 정상 종료된 로그가 있습니다. Codex에서 직접 재실행하는 것은 Wsl/E_ACCESSDENIED로 차단됩니다.
- .setup/runtime_check.json: /health 200, /predict/ GET 200, 빈 입력 및 501자 POST 400, 정상 입력 POST 200, CSS 200, /docs 200. 실제 모델 결과는 Positive, score 0.831065833568573입니다.
- 설치 및 실행 로그: .setup/setup.log
- requirements.in은 교재의 패키지 범위이며, 실제 설치 후 requirements.txt에 버전을 저장합니다.

## 04 SQLAlchemy CRUD 실습 (완료)

교재 04의 파일을 원문 그대로 추가·교체했습니다.

- 신규: `sentiment/db.py`, `sentiment/models.py`, `sentiment/services.py`, `templates/sentiment/textitem_{list,detail,form,confirm_delete}.html`
- 전체 교체: `sentiment/router.py`, `main.py`, `tests/test_web.py`
- 패키지: `sqlalchemy==2.1.6` 설치 후 `requirements.txt` 갱신 (`requirements.in`은 교재 02 범위 그대로)
- DB: 프로젝트 루트의 `sentiment.db` (SQLite, 서버 시작 시 `text_items` 테이블 자동 생성)

경로: `/predict/`(저장 안 함), `/items/`(목록), `/new/`(작성), `/items/{id}/`(상세), `/items/{id}/edit/`(수정·재분석), `/items/{id}/delete/`(삭제)

검증 결과:
- `python -m pytest -q` → 3 passed (test_health, test_crud, test_predict)
- 실제 Hugging Face 모델로 CRUD 전체 확인: 작성 303 → 상세 Positive 0.8311 → 수정 후 Negative 0.8030 → 삭제 303 → 삭제 후 404, 빈 입력/501자 400
- 주의: 테스트는 가짜 모델을 쓰지만 DB는 실제 `sentiment.db`를 사용합니다. 테스트가 만든 글은 마지막에 삭제됩니다.
- 04 단계는 Docker·Redis·Celery 없이 실행됩니다. 06에서 비동기 처리로 바꿉니다.

공식 설치 안내:
- https://docs.astral.sh/uv/getting-started/installation/
- https://docs.astral.sh/uv/reference/installer/
- https://pytorch.org/get-started/locally/

## 06 Redis · Celery 비동기 (13번까지 진행)

교재 06의 1~13번까지 진행했습니다. 14번 이후(동기/비동기 비교 측정, 18번 테스트 교체)는 아직 하지 않았습니다.

- Docker: `compose.yaml`로 Redis 컨테이너 실행 (`127.0.0.1:6380`)
- 패키지: `celery[redis]`, `redis` 설치 후 `requirements.txt` 갱신
- 신규: `sentiment/settings.py`, `sentiment/celery_app.py`, `sentiment/migrate_06.py`, `sentiment/tasks.py`
- 교체: `sentiment/models.py`(컬럼 4개 추가), `sentiment/services.py`(Redis 캐시), `sentiment/router.py`(비동기 Create/Update), `main.py`, `templates/sentiment/textitem_{list,detail,form}.html`(상태 표시·2초 자동 갱신)
- 교체 전 파일 백업: `.setup/backup_before_06/`

### 실행 순서 (13번, 터미널 3개)

```bash
# A. Redis
cd ~/fastapi_sentiment && docker compose up -d && docker compose exec redis redis-cli ping

# B. Celery Worker (닫지 않기)
cd ~/fastapi_sentiment && source .venv/bin/activate
celery -A sentiment.celery_app:celery_app worker --loglevel=info --pool=solo

# C. FastAPI
cd ~/fastapi_sentiment && source .venv/bin/activate
python -m sentiment.migrate_06
python -m uvicorn main:app --reload
```

브라우저: http://127.0.0.1:8000/new/ (비동기), http://127.0.0.1:8000/predict/ (동기), http://127.0.0.1:8000/items/ (목록)

### 현재 동작 주의

- `/new/`와 수정은 이제 Celery에 작업을 등록합니다. **Worker를 켜지 않으면 계속 `PENDING`** 입니다.
- 상세 화면은 `PENDING` 동안 2초마다 `/items/{id}/status`를 호출하고, `DONE`/`FAILED`가 되면 자동 새로고침합니다(Worker가 켜져 있어야 함).
- `tests/test_web.py`는 아직 04 버전입니다. 이 상태에서 실행하면 맞지 않으므로 18번에서 교체한 뒤 실행합니다.

### 검증 (글을 만들지 않는 방식)

- `main` → `router` → `tasks` → `celery_app` import 성공, `sentiment.tasks.analyze_textitem_task` 등록 확인
- `/health`, `/predict/`, `/items/`, `/new/` GET 200, `/items/{id}/status` 라우트 등록 확인
- Redis 캐시: MISS 1.2s → HIT 0.0004s, TTL 600초, `use_cache=False`는 캐시 무시
- 12번 화면: 임시 행(PENDING/DONE/FAILED)으로 목록·상세·폼·상태 API 렌더링 확인 후 임시 행 삭제
- 13번 실제 실행: Worker가 `sentiment.tasks.analyze_textitem_task`를 등록하고 대기, `/new/` POST 25ms(303) → `PENDING` → Worker가 1.2초 후 `DONE`(캐시 MISS), 같은 문장은 0.006초(캐시 HIT), 수정 시 재분석, 삭제 후 404 확인. `/predict/` 동기 응답은 약 1초
