# src/build_daily.py - 일별 집계 테이블 생성
# staging/raw_filtered.parquet → staging/keyword_daily.parquet

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import config
from src.utils import ensure_dirs, get_logger, get_duckdb_conn, parquet_exists

logger = get_logger(__name__)


def build_daily_aggregation(
    input_path: Path | None = None,
    output_path: Path | None = None,
) -> Path:
    """
    raw_filtered.parquet을 읽어 날짜/카드이름/노출영역/키워드 기준으로 일별 집계.
    build_daily.sql의 로직을 Python에서 실행.

    Returns:
        저장된 keyword_daily.parquet 경로
    """
    input_path = input_path or config.STAGING_RAW_PARQUET
    output_path = output_path or config.STAGING_DAILY_PARQUET

    ensure_dirs(output_path.parent)

    if not parquet_exists(input_path):
        raise FileNotFoundError(
            f"정제된 parquet 파일이 없습니다: {input_path}\n"
            "먼저 ingest.py를 실행하세요."
        )

    # SQL 파일 로드 (로직 참조용 경로)
    sql_path = config.BASE_DIR / "sql" / "build_daily.sql"

    conn = get_duckdb_conn()
    try:
        # DuckDB COPY ... TO 로 직접 parquet 저장
        query = f"""
            COPY (
                SELECT
                    날짜,
                    카드이름,
                    노출영역,
                    키워드,
                    SUM(노출수)               AS 노출수,
                    SUM(홈페이지_신청_클릭수) AS 홈페이지_신청_클릭수,
                    SUM(총비용)               AS 총비용
                FROM read_parquet('{input_path}')
                GROUP BY
                    날짜,
                    카드이름,
                    노출영역,
                    키워드
                ORDER BY
                    날짜 ASC,
                    카드이름 ASC,
                    노출영역 ASC,
                    키워드 ASC
            )
            TO '{output_path}'
            (FORMAT PARQUET, COMPRESSION SNAPPY)
        """
        conn.execute(query)

        cnt = conn.execute(
            f"SELECT COUNT(*) FROM read_parquet('{output_path}')"
        ).fetchone()[0]
        logger.info(f"일별 집계 완료: {cnt:,}행 → {output_path}")
        return output_path

    finally:
        conn.close()
