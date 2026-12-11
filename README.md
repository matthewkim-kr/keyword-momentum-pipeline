# Keyword Momentum Pipeline

검색광고 키워드의 노출·클릭·비용 일별 데이터를 정제·집계해 **급등 키워드를 자동으로 판정**하는 SQL·Python 파이프라인입니다.
실무(신용카드 검색광고, 키워드 4,815개·일별 약 100만 행)에서 만들어 쓴 구조를, 실제 데이터를 빼고 **샘플 데이터로 재현**한 공개 버전입니다.

- **적재·정제 (`src/ingest.py`)** — 필수 컬럼 누락 검사, 날짜 포맷 4종(YYYY-MM-DD·YYYYMMDD·점·슬래시) 통일 후 `TRY_CAST`, 텍스트 컬럼 공백 정리
- **일별 집계 (`sql/build_daily.sql`)** — 카드·노출영역·키워드 단위 `GROUP BY`
- **급등 판정 (`sql/build_momentum.sql`)** — 윈도우 함수(`LAG`, 최근 7일 `AVG`/`STDDEV`)로 7일 평균 대비 비율·전일 대비 증가율·z-score를 계산하고 3개 중 2개 이상 충족 시 모멘텀으로 판정. strict 모드는 최근 3일 중 2일 이상 지속된 경우만 알림 (임계값은 `config.py`)
- **대시보드 (`app.py`)** — Streamlit으로 급등 키워드·신호 유형 확인
- 구현은 Claude Code로 진행했고, 쿼리 결과는 원자료와 대조해 검증했습니다.

```bash
pip install -r requirements.txt
python make_sample_data.py   # data/raw_csv/sample_data.csv 생성 (실제 데이터 아님)
python pipeline.py           # 적재 → 일별 집계 → 모멘텀 계산 → 알림 추출 → CSV
streamlit run app.py
```

---

# 키워드 모멘텀 모니터링 대시보드

신용카드 발급수 증대 캠페인용 키워드 모멘텀 자동 탐지 시스템입니다.

## 폴더 구조

```
keyword_momentum_dashboard/
├── app.py               # Streamlit 대시보드 메인
├── pipeline.py          # 전체 파이프라인 실행
├── config.py            # 설정값 중앙 관리
├── requirements.txt
├── README.md
├── data/
│   ├── raw_csv/         # ← CSV 파일을 여기에 넣으세요
│   ├── staging/         # 중간 parquet (raw_filtered, keyword_daily)
│   └── output/          # 최종 결과 parquet/csv
├── src/
│   ├── __init__.py
│   ├── ingest.py        # CSV 적재 및 정제
│   ├── build_daily.py   # 일별 집계
│   ├── detect_momentum.py  # 모멘텀 지표 계산 + 알림 추출
│   ├── metrics.py       # 점수화 및 signal_type 분류
│   └── utils.py         # 공통 유틸리티
└── sql/
    ├── build_daily.sql     # 일별 집계 SQL 참조 문서
    └── build_momentum.sql  # 모멘텀 계산 SQL 참조 문서
```

## 원본 CSV 컬럼

아래 컬럼이 반드시 포함되어야 합니다:

| 컬럼명 | 설명 |
|--------|------|
| 날짜 | YYYY-MM-DD 또는 YYYYMMDD 또는 YYYY.MM.DD |
| 카드이름 | 카드 상품명 |
| 노출영역 | 광고 노출 영역 |
| 키워드 | 검색 키워드 |
| 노출수 | 광고 노출 수 |
| 홈페이지 신청 클릭수 | 홈페이지를 통한 신청 클릭 수 |
| 총비용 | 광고 총비용 |

## 실행 방법

### 1. 가상환경 생성 및 패키지 설치

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### 2. CSV 파일 배치

```bash
# CSV 파일을 아래 폴더에 넣으세요 (복수 파일 가능)
data/raw_csv/your_data.csv
```

### 3. 파이프라인 실행

```bash
# 기본 실행
python pipeline.py

# strict mode (더 엄격한 알림 조건)
python pipeline.py --strict
```

### 4. 대시보드 실행

```bash
streamlit run app.py
```

브라우저에서 http://localhost:8501 로 접속하세요.

## 모멘텀 지표 설명

### baseline
- 직전 14일 노출수 / 클릭수 / 비용의 **중앙값**

### ratio
- `imp_ratio` = 당일 노출수 / 14일 중앙값
- `click_ratio` = 당일 클릭수 / 14일 중앙값
- `cost_ratio` = 당일 비용 / 14일 중앙값

### z-score
- 최근 7일 평균/표준편차 기반

### 모멘텀 조건 (3개 중 2개 이상)
- **노출 모멘텀**: imp_ratio ≥ 1.5 / 전일대비 +30% / imp_z ≥ 1.5
- **클릭 모멘텀**: click_ratio ≥ 1.5 / 전일대비 +30% / click_z ≥ 1.5

### momentum_score
```
imp_score    = min(100, imp_ratio × 40)
click_score  = min(100, click_ratio × 40)
streak_score = min(100, streak × 20)
penalty      = max(0, (cost_ratio - click_ratio) × 30)

score = 0.4×imp + 0.4×click + 0.2×streak - 0.2×penalty
```

## 신호 유형

| 유형 | 조건 |
|------|------|
| 강한 실수요 신호 | 노출+클릭 동시 모멘텀, 클릭≥비용 증가 |
| 탐색형 신호 | 노출 모멘텀만 |
| 유입 단독 신호 | 클릭 모멘텀만 |
| 비효율 신호 | 노출 모멘텀 있으나 비용 과열 |
| 일반 | 해당 없음 |

## 알림 조건

**기본 조건:**
- momentum_streak ≥ 2일
- 홈페이지 신청 클릭수 ≥ 3
- momentum_score ≥ 60

**Strict Mode 추가 조건:**
- cost_ratio가 click_ratio의 2배 이하

## 향후 알림 연동 (Gmail/Slack)

`src/utils.py`의 `export_alerts_for_notification()` 함수를 활용하세요:

```python
from src.utils import export_alerts_for_notification
import config

alerts = export_alerts_for_notification(config.OUTPUT_ALERTS_PARQUET)
# alerts: List[Dict] 형태로 알림 데이터 반환
# 이후 Gmail/Slack API로 전송
```

## 설정 변경

`config.py`에서 모든 기준값을 수정할 수 있습니다:

- `BASELINE_WINDOW_DAYS`: baseline 계산 기간 (기본 14일)
- `IMP_RATIO_THRESHOLD`: 노출 ratio 임계값 (기본 1.5)
- `ALERT_MIN_SCORE`: 알림 최소 점수 (기본 60)
- 기타 다수
