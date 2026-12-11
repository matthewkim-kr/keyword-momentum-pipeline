# src/utils.py - 공통 유틸리티 함수

import logging
from pathlib import Path
from typing import Optional

import duckdb


def get_logger(name: str = "keyword_momentum") -> logging.Logger:
    """공통 로거 반환"""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def ensure_dirs(*dirs: Path) -> None:
    """디렉토리가 없으면 생성"""
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)


def get_duckdb_conn(read_only: bool = False) -> duckdb.DuckDBPyConnection:
    """인메모리 DuckDB 연결 반환 (파일 없이 메모리 전용)"""
    conn = duckdb.connect(database=":memory:", read_only=read_only)
    return conn


def safe_divide(numerator: float, denominator: float, default: float = 0.0) -> float:
    """0 나눗셈 안전 처리"""
    if denominator == 0 or denominator is None:
        return default
    return numerator / denominator


def parquet_exists(path: Path) -> bool:
    """parquet 파일 존재 여부 확인"""
    return path.exists() and path.stat().st_size > 0


def export_alerts_for_notification(
    alerts_parquet_path: Path,
    output_format: str = "dict",
) -> list[dict]:
    """
    알림 데이터를 외부 알림 시스템(Gmail/Slack 등)에 전달하기 위한 export 함수.
    향후 Gmail/Slack 연동 시 이 함수에서 데이터를 가져와 사용하면 됩니다.

    Args:
        alerts_parquet_path: keyword_alerts.parquet 경로
        output_format: 'dict' (리스트 of dict) 반환

    Returns:
        알림 대상 키워드 정보 리스트
    """
    logger = get_logger(__name__)
    if not parquet_exists(alerts_parquet_path):
        logger.warning(f"alerts 파일이 없습니다: {alerts_parquet_path}")
        return []

    conn = get_duckdb_conn()
    try:
        df = conn.execute(
            f"SELECT * FROM read_parquet('{alerts_parquet_path}')"
        ).df()
        records = df.to_dict(orient="records")
        logger.info(f"알림 대상 {len(records)}건 export 완료")
        return records
    except Exception as e:
        logger.error(f"알림 export 실패: {e}")
        return []
    finally:
        conn.close()
