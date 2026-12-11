# src/metrics.py - 점수화 및 signal_type 분류 로직

import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).parent.parent))

import config
from src.utils import get_logger

logger = get_logger(__name__)


def classify_signal_type(
    imp_momentum: bool | None,
    click_momentum: bool | None,
    cost_ratio: float | None,
    click_ratio: float | None,
) -> str:
    """
    신호 유형 분류 함수.

    - 강한 실수요 신호: 노출/클릭 동시 + 클릭 증가가 비용 증가보다 건강함
    - 탐색형 신호: 노출만
    - 유입 단독 신호: 클릭만
    - 비효율 신호: 노출 있고 비용 과열
    - 일반: 그 외
    """
    imp = bool(imp_momentum)
    clk = bool(click_momentum)
    cr = cost_ratio or 0.0
    clkr = click_ratio or 0.0

    if imp and clk:
        # 클릭 증가가 비용 증가보다 건강함 = click_ratio >= cost_ratio
        if clkr >= cr:
            return "강한 실수요 신호"
        else:
            return "비효율 신호"
    elif imp and not clk:
        # 노출은 있으나 비용 증가 과열 여부 확인
        if cr > clkr + config.COST_OVERHEAT_THRESHOLD:
            return "비효율 신호"
        return "탐색형 신호"
    elif not imp and clk:
        return "유입 단독 신호"
    else:
        return "일반"


def calculate_momentum_score(
    imp_ratio: float | None,
    click_ratio: float | None,
    cost_ratio: float | None,
    momentum_streak: int | None,
) -> float:
    """
    momentum_score 계산 함수.

    imp_score   = min(100, imp_ratio * 40)
    click_score = min(100, click_ratio * 40)
    streak_score = min(100, momentum_streak * 20)
    overheat_penalty = max(0, (cost_ratio - click_ratio) * 30)

    score = 0.4 * imp_score + 0.4 * click_score + 0.2 * streak_score
            - 0.2 * overheat_penalty
    """
    imp_r = imp_ratio or 0.0
    clk_r = click_ratio or 0.0
    cst_r = cost_ratio or 0.0
    streak = momentum_streak or 0

    imp_score = min(100.0, imp_r * config.SCORE_IMP_MULTIPLIER)
    click_score = min(100.0, clk_r * config.SCORE_CLICK_MULTIPLIER)
    streak_score = min(100.0, streak * config.SCORE_STREAK_MULTIPLIER)
    overheat_penalty = max(0.0, (cst_r - clk_r) * config.SCORE_OVERHEAT_PENALTY_MULTIPLIER)

    score = (
        config.SCORE_IMP_WEIGHT * imp_score
        + config.SCORE_CLICK_WEIGHT * click_score
        + config.SCORE_STREAK_WEIGHT * streak_score
        - config.SCORE_PENALTY_WEIGHT * overheat_penalty
    )
    return max(0.0, round(score, 2))


def add_signal_and_score_sql(conn: duckdb.DuckDBPyConnection, source_view: str) -> str:
    """
    DuckDB에서 signal_type과 momentum_score를 SQL로 계산하는 서브쿼리 반환.
    Python UDF 방식 대신 SQL CASE로 처리하여 성능 극대화.
    """
    sql = f"""
    SELECT
        *,

        -- signal_type 분류
        CASE
            WHEN imp_momentum AND click_momentum AND (COALESCE(click_ratio, 0) >= COALESCE(cost_ratio, 0))
                THEN '강한 실수요 신호'
            WHEN imp_momentum AND click_momentum
                THEN '비효율 신호'
            WHEN imp_momentum AND NOT click_momentum
                AND COALESCE(cost_ratio, 0) > COALESCE(click_ratio, 0) + {config.COST_OVERHEAT_THRESHOLD}
                THEN '비효율 신호'
            WHEN imp_momentum AND NOT click_momentum
                THEN '탐색형 신호'
            WHEN NOT imp_momentum AND click_momentum
                THEN '유입 단독 신호'
            ELSE '일반'
        END AS signal_type,

        -- momentum_score 계산
        GREATEST(0.0,
            {config.SCORE_IMP_WEIGHT} * LEAST(100.0, COALESCE(imp_ratio, 0) * {config.SCORE_IMP_MULTIPLIER})
            + {config.SCORE_CLICK_WEIGHT} * LEAST(100.0, COALESCE(click_ratio, 0) * {config.SCORE_CLICK_MULTIPLIER})
            + {config.SCORE_STREAK_WEIGHT} * LEAST(100.0, COALESCE(momentum_streak, 0) * {config.SCORE_STREAK_MULTIPLIER})
            - {config.SCORE_PENALTY_WEIGHT} * GREATEST(0.0,
                (COALESCE(cost_ratio, 0) - COALESCE(click_ratio, 0)) * {config.SCORE_OVERHEAT_PENALTY_MULTIPLIER}
              )
        ) AS momentum_score

    FROM {source_view}
    """
    return sql
