# config.py - 설정값 중앙 관리
# 기준 배수, streak 기준, strict mode 기준 등 모든 파라미터를 여기서 관리

from pathlib import Path

# ─── 경로 설정 ───────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
RAW_CSV_DIR = DATA_DIR / "raw_csv"
STAGING_DIR = DATA_DIR / "staging"
OUTPUT_DIR = DATA_DIR / "output"

STAGING_RAW_PARQUET = STAGING_DIR / "raw_filtered.parquet"
STAGING_DAILY_PARQUET = STAGING_DIR / "keyword_daily.parquet"
OUTPUT_MOMENTUM_PARQUET = OUTPUT_DIR / "keyword_momentum.parquet"
OUTPUT_MOMENTUM_CSV = OUTPUT_DIR / "keyword_momentum.csv"
OUTPUT_ALERTS_PARQUET = OUTPUT_DIR / "keyword_alerts.parquet"
OUTPUT_ALERTS_CSV = OUTPUT_DIR / "keyword_alerts.csv"

# ─── 원본 CSV 컬럼명 ──────────────────────────────────────────────────────────
REQUIRED_COLUMNS = [
    "날짜",
    "카드이름",
    "노출영역",
    "키워드",
    "노출수",
    "홈페이지 신청 클릭수",
    "총비용",
]

ALL_EXPECTED_COLUMNS = [
    "날짜", "카드사", "카드이름", "그룹명", "노출영역", "노출세부영역1", "노출세부영역2",
    "키워드", "노출수", "상품 클릭수", "콜센터 신청 클릭수", "홈페이지 신청 클릭수",
    "상품 CTR", "콜센터 신청 CTR", "홈페이지 신청 CTR", "평균노출순위",
    "전환수", "전환율", "평균신청클릭당 비용", "평균전환당 비용", "총비용",
]

# ─── 모멘텀 계산 기준 ─────────────────────────────────────────────────────────
# baseline 윈도우
BASELINE_WINDOW_DAYS: int = 14

# z-score 윈도우
ZSCORE_WINDOW_DAYS: int = 7

# 모멘텀 조건 임계값
IMP_RATIO_THRESHOLD: float = 1.5       # 노출 ratio 임계값
CLICK_RATIO_THRESHOLD: float = 1.5     # 클릭 ratio 임계값
DAY_OVER_DAY_GROWTH_THRESHOLD: float = 0.30  # 전일 대비 증가율 30%
ZSCORE_THRESHOLD: float = 1.5          # z-score 임계값

# 모멘텀 조건 만족 개수 (3개 중 N개 이상)
MOMENTUM_MIN_CONDITIONS: int = 2

# ─── 최소 분석 대상 필터 ──────────────────────────────────────────────────────
MIN_DAYS_IN_14: int = 5          # 최근 14일 중 최소 등장일수
MIN_TOTAL_IMP_14: int = 100      # 최근 14일 총 노출수
MIN_TOTAL_CLICK_14: int = 1      # 최근 14일 총 홈페이지 신청 클릭수

# ─── 알림 조건 (기본) ─────────────────────────────────────────────────────────
ALERT_MIN_STREAK: int = 2
ALERT_MIN_CLICKS: int = 3
ALERT_MIN_SCORE: float = 60.0

# ─── strict mode 알림 조건 ────────────────────────────────────────────────────
STRICT_MIN_IMP_MOMENTUM_DAYS: int = 2     # 최근 3일 중 imp_momentum True 최소일수
STRICT_MIN_CLICK_MOMENTUM_DAYS: int = 2   # 최근 3일 중 click_momentum True 최소일수
STRICT_MIN_CLICKS_3DAY: int = 5           # 최근 3일 총 홈페이지 신청 클릭수
STRICT_COST_CLICK_RATIO_MAX: float = 2.0  # cost_ratio / click_ratio 최대 배수

# ─── 점수화 가중치 ────────────────────────────────────────────────────────────
SCORE_IMP_MULTIPLIER: float = 40.0
SCORE_CLICK_MULTIPLIER: float = 40.0
SCORE_STREAK_MULTIPLIER: float = 20.0
SCORE_OVERHEAT_PENALTY_MULTIPLIER: float = 30.0
SCORE_IMP_WEIGHT: float = 0.4
SCORE_CLICK_WEIGHT: float = 0.4
SCORE_STREAK_WEIGHT: float = 0.2
SCORE_PENALTY_WEIGHT: float = 0.2

# ─── 비용 과열 기준 ───────────────────────────────────────────────────────────
COST_OVERHEAT_THRESHOLD: float = 1.0  # cost_ratio - click_ratio > 이 값이면 과열
