# src/detect_momentum.py - 모멘텀 지표 계산 및 알림 추출
# keyword_daily.parquet → keyword_momentum.parquet / keyword_alerts.parquet

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import config
from src.utils import ensure_dirs, get_logger, get_duckdb_conn, parquet_exists
from src.metrics import add_signal_and_score_sql

logger = get_logger(__name__)


def _build_momentum_query(daily_path: Path) -> str:
    """
    모멘텀 지표 계산 전체 SQL 반환.
    build_momentum.sql 로직을 Python 파라미터 바인딩 형태로 구성.
    """
    dp = str(daily_path)
    bw = config.BASELINE_WINDOW_DAYS   # 14
    zw = config.ZSCORE_WINDOW_DAYS     # 7
    ir = config.IMP_RATIO_THRESHOLD    # 1.5
    cr = config.CLICK_RATIO_THRESHOLD  # 1.5
    dod = config.DAY_OVER_DAY_GROWTH_THRESHOLD  # 0.30
    zt = config.ZSCORE_THRESHOLD       # 1.5
    mn = config.MOMENTUM_MIN_CONDITIONS # 2

    return f"""
    -- Step 1: baseline (직전 {bw}일 중앙값) + z-score용 통계
    WITH baseline AS (
        SELECT
            날짜,
            카드이름,
            노출영역,
            키워드,
            노출수,
            홈페이지_신청_클릭수,
            총비용,

            MEDIAN(노출수) OVER (
                PARTITION BY 카드이름, 노출영역, 키워드
                ORDER BY 날짜
                ROWS BETWEEN {bw} PRECEDING AND 1 PRECEDING
            ) AS imp_baseline,

            MEDIAN(홈페이지_신청_클릭수) OVER (
                PARTITION BY 카드이름, 노출영역, 키워드
                ORDER BY 날짜
                ROWS BETWEEN {bw} PRECEDING AND 1 PRECEDING
            ) AS click_baseline,

            MEDIAN(총비용) OVER (
                PARTITION BY 카드이름, 노출영역, 키워드
                ORDER BY 날짜
                ROWS BETWEEN {bw} PRECEDING AND 1 PRECEDING
            ) AS cost_baseline,

            LAG(노출수, 1) OVER (
                PARTITION BY 카드이름, 노출영역, 키워드
                ORDER BY 날짜
            ) AS prev_imp,

            LAG(홈페이지_신청_클릭수, 1) OVER (
                PARTITION BY 카드이름, 노출영역, 키워드
                ORDER BY 날짜
            ) AS prev_click,

            AVG(노출수) OVER (
                PARTITION BY 카드이름, 노출영역, 키워드
                ORDER BY 날짜
                ROWS BETWEEN {zw} PRECEDING AND 1 PRECEDING
            ) AS imp_avg_7d,

            STDDEV_SAMP(노출수) OVER (
                PARTITION BY 카드이름, 노출영역, 키워드
                ORDER BY 날짜
                ROWS BETWEEN {zw} PRECEDING AND 1 PRECEDING
            ) AS imp_std_7d,

            AVG(홈페이지_신청_클릭수) OVER (
                PARTITION BY 카드이름, 노출영역, 키워드
                ORDER BY 날짜
                ROWS BETWEEN {zw} PRECEDING AND 1 PRECEDING
            ) AS click_avg_7d,

            STDDEV_SAMP(홈페이지_신청_클릭수) OVER (
                PARTITION BY 카드이름, 노출영역, 키워드
                ORDER BY 날짜
                ROWS BETWEEN {zw} PRECEDING AND 1 PRECEDING
            ) AS click_std_7d

        FROM read_parquet('{dp}')
    ),

    -- Step 2: ratio, z-score, 전일 대비 증가율
    momentum_raw AS (
        SELECT
            *,
            CASE WHEN imp_baseline > 0
                THEN 노출수 / imp_baseline   ELSE NULL END AS imp_ratio,
            CASE WHEN click_baseline > 0
                THEN 홈페이지_신청_클릭수 / click_baseline ELSE NULL END AS click_ratio,
            CASE WHEN cost_baseline > 0
                THEN 총비용 / cost_baseline  ELSE NULL END AS cost_ratio,

            CASE WHEN prev_imp > 0
                THEN (노출수 - prev_imp) / prev_imp         ELSE NULL END AS imp_dod,
            CASE WHEN prev_click > 0
                THEN (홈페이지_신청_클릭수 - prev_click) / prev_click ELSE NULL END AS click_dod,

            CASE WHEN COALESCE(imp_std_7d, 0) > 0
                THEN (노출수 - imp_avg_7d) / imp_std_7d     ELSE NULL END AS imp_z,
            CASE WHEN COALESCE(click_std_7d, 0) > 0
                THEN (홈페이지_신청_클릭수 - click_avg_7d) / click_std_7d ELSE NULL END AS click_z
        FROM baseline
    ),

    -- Step 3: 모멘텀 조건 플래그 (3개 중 {mn}개 이상)
    momentum_flag AS (
        SELECT
            *,
            (
                CASE WHEN COALESCE(imp_ratio, 0) >= {ir}  THEN 1 ELSE 0 END
              + CASE WHEN COALESCE(imp_dod, 0)   >= {dod} THEN 1 ELSE 0 END
              + CASE WHEN COALESCE(imp_z, 0)     >= {zt}  THEN 1 ELSE 0 END
            ) AS imp_conditions_met,
            (
                CASE WHEN COALESCE(click_ratio, 0) >= {cr}  THEN 1 ELSE 0 END
              + CASE WHEN COALESCE(click_dod, 0)   >= {dod} THEN 1 ELSE 0 END
              + CASE WHEN COALESCE(click_z, 0)     >= {zt}  THEN 1 ELSE 0 END
            ) AS click_conditions_met
        FROM momentum_raw
    ),

    momentum_bool AS (
        SELECT
            *,
            (imp_conditions_met   >= {mn}) AS imp_momentum,
            (click_conditions_met >= {mn}) AS click_momentum
        FROM momentum_flag
    ),

    -- Step 4: 연속일수(momentum_streak) 계산
    -- imp_momentum OR click_momentum = TRUE인 연속 행 번호 계산
    streak_grp AS (
        SELECT
            *,
            ROW_NUMBER() OVER (
                PARTITION BY 카드이름, 노출영역, 키워드
                ORDER BY 날짜
            ) AS rn,
            CASE WHEN (imp_momentum OR click_momentum) THEN 1 ELSE 0 END AS is_momentum
        FROM momentum_bool
    ),
    streak_island AS (
        SELECT
            *,
            -- island 기법: 행번호 - 모멘텀 행만의 누적합 → 같은 섬(연속구간)은 같은 값
            CASE WHEN is_momentum = 1
                THEN rn - SUM(is_momentum) OVER (
                    PARTITION BY 카드이름, 노출영역, 키워드
                    ORDER BY 날짜
                    ROWS UNBOUNDED PRECEDING
                )
                ELSE NULL
            END AS island_id
        FROM streak_grp
    ),
    streak_rank AS (
        SELECT
            *,
            CASE WHEN is_momentum = 1
                THEN ROW_NUMBER() OVER (
                    PARTITION BY 카드이름, 노출영역, 키워드, island_id
                    ORDER BY 날짜
                )
                ELSE 0
            END AS momentum_streak
        FROM streak_island
    ),

    -- Step 5: 최소 분석 대상 필터 (최근 14일 기준)
    -- 분석 최대 날짜 기준
    max_date_tbl AS (
        SELECT MAX(날짜) AS max_date FROM read_parquet('{dp}')
    ),
    keyword_stats_14d AS (
        SELECT
            카드이름,
            노출영역,
            키워드,
            COUNT(DISTINCT 날짜)      AS days_14d,
            SUM(노출수)               AS total_imp_14d,
            SUM(홈페이지_신청_클릭수) AS total_click_14d
        FROM read_parquet('{dp}'), max_date_tbl
        WHERE 날짜 >= max_date - INTERVAL {config.BASELINE_WINDOW_DAYS} DAY
        GROUP BY 카드이름, 노출영역, 키워드
    ),
    eligible_keywords AS (
        SELECT 카드이름, 노출영역, 키워드
        FROM keyword_stats_14d
        WHERE days_14d        >= {config.MIN_DAYS_IN_14}
          AND total_imp_14d   >= {config.MIN_TOTAL_IMP_14}
          AND total_click_14d >= {config.MIN_TOTAL_CLICK_14}
    ),

    -- Step 6: signal_type + momentum_score 추가
    with_signal AS (
        {add_signal_and_score_sql(None, "streak_rank")}
    )

    -- 최종: 최소 분석 대상 필터 적용
    SELECT ws.*
    FROM with_signal ws
    INNER JOIN eligible_keywords ek
        ON ws.카드이름  = ek.카드이름
       AND ws.노출영역  = ek.노출영역
       AND ws.키워드    = ek.키워드
    ORDER BY ws.날짜 DESC, ws.momentum_score DESC
    """


def detect_momentum(
    daily_path: Path | None = None,
    output_path: Path | None = None,
) -> Path:
    """
    일별 집계 parquet → 모멘텀 지표 계산 → output/keyword_momentum.parquet 저장.

    Returns:
        저장된 parquet 경로
    """
    daily_path = daily_path or config.STAGING_DAILY_PARQUET
    output_path = output_path or config.OUTPUT_MOMENTUM_PARQUET

    ensure_dirs(output_path.parent)

    if not parquet_exists(daily_path):
        raise FileNotFoundError(
            f"일별 집계 파일이 없습니다: {daily_path}\n"
            "먼저 build_daily.py를 실행하세요."
        )

    conn = get_duckdb_conn()
    try:
        sql = _build_momentum_query(daily_path)
        logger.info("모멘텀 계산 쿼리 실행 중...")
        conn.execute(f"""
            COPY ({sql})
            TO '{output_path}'
            (FORMAT PARQUET, COMPRESSION SNAPPY)
        """)

        cnt = conn.execute(
            f"SELECT COUNT(*) FROM read_parquet('{output_path}')"
        ).fetchone()[0]
        logger.info(f"모멘텀 계산 완료: {cnt:,}행 → {output_path}")
        return output_path

    finally:
        conn.close()


def extract_alerts(
    momentum_path: Path | None = None,
    output_parquet: Path | None = None,
    output_csv: Path | None = None,
    strict_mode: bool = False,
) -> tuple[Path, Path]:
    """
    모멘텀 결과에서 알림 조건 만족 행 추출.
    strict_mode=True 시 추가 필터 적용.

    Returns:
        (alerts_parquet 경로, alerts_csv 경로)
    """
    momentum_path = momentum_path or config.OUTPUT_MOMENTUM_PARQUET
    output_parquet = output_parquet or config.OUTPUT_ALERTS_PARQUET
    output_csv = output_csv or config.OUTPUT_ALERTS_CSV

    ensure_dirs(output_parquet.parent)

    if not parquet_exists(momentum_path):
        raise FileNotFoundError(f"모멘텀 파일이 없습니다: {momentum_path}")

    # 기본 알림 조건
    base_where = f"""
        momentum_streak >= {config.ALERT_MIN_STREAK}
        AND 홈페이지_신청_클릭수 >= {config.ALERT_MIN_CLICKS}
        AND momentum_score >= {config.ALERT_MIN_SCORE}
    """

    # strict mode 추가 조건
    # strict mode는 최근 3일 통계가 필요하므로 window 재계산
    # 여기서는 기본 조건에 추가로 적용 가능한 컬럼 기반 필터만 추가
    strict_where = ""
    if strict_mode:
        strict_where = f"""
            AND COALESCE(cost_ratio, 0) <= COALESCE(click_ratio, 0) * {config.STRICT_COST_CLICK_RATIO_MAX}
        """

    conn = get_duckdb_conn()
    try:
        query = f"""
            SELECT *
            FROM read_parquet('{momentum_path}')
            WHERE {base_where} {strict_where}
            ORDER BY momentum_score DESC, 날짜 DESC
        """

        # parquet 저장
        conn.execute(f"COPY ({query}) TO '{output_parquet}' (FORMAT PARQUET, COMPRESSION SNAPPY)")

        # CSV 저장
        conn.execute(f"COPY ({query}) TO '{output_csv}' (FORMAT CSV, HEADER true)")

        cnt = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{output_parquet}')").fetchone()[0]
        logger.info(f"알림 추출 완료: {cnt:,}건 (strict={strict_mode})")
        return output_parquet, output_csv

    finally:
        conn.close()


def export_momentum_csv(
    momentum_path: Path | None = None,
    output_csv: Path | None = None,
) -> Path:
    """momentum parquet → CSV 내보내기"""
    momentum_path = momentum_path or config.OUTPUT_MOMENTUM_PARQUET
    output_csv = output_csv or config.OUTPUT_MOMENTUM_CSV

    conn = get_duckdb_conn()
    try:
        conn.execute(f"""
            COPY (SELECT * FROM read_parquet('{momentum_path}'))
            TO '{output_csv}'
            (FORMAT CSV, HEADER true)
        """)
        logger.info(f"CSV 내보내기 완료: {output_csv}")
        return output_csv
    finally:
        conn.close()
