# src/ingest.py - CSV 적재 및 정제
# raw_csv 폴더의 CSV 파일들을 읽어 필요한 컬럼만 추출하고 staging/raw_filtered.parquet로 저장

import sys
from pathlib import Path
from typing import Optional

import duckdb

# 프로젝트 루트를 sys.path에 추가
sys.path.insert(0, str(Path(__file__).parent.parent))

import config
from src.utils import ensure_dirs, get_logger, get_duckdb_conn

logger = get_logger(__name__)


def discover_csv_files(raw_dir: Path) -> list[Path]:
    """raw_csv 폴더 내 CSV 파일 목록 반환"""
    files = sorted(raw_dir.glob("*.csv"))
    if not files:
        logger.warning(f"CSV 파일이 없습니다: {raw_dir}")
    else:
        logger.info(f"발견된 CSV 파일 {len(files)}개: {[f.name for f in files]}")
    return files


def validate_columns(conn: duckdb.DuckDBPyConnection, table_name: str) -> None:
    """필수 컬럼 존재 여부 검증"""
    existing_cols = {
        row[0] for row in conn.execute(f"DESCRIBE {table_name}").fetchall()
    }
    missing = [c for c in config.REQUIRED_COLUMNS if c not in existing_cols]
    if missing:
        raise ValueError(
            f"[ingest] 필수 컬럼 누락: {missing}\n"
            f"현재 컬럼: {sorted(existing_cols)}\n"
            f"CSV 파일의 컬럼명을 확인하세요."
        )
    logger.info("필수 컬럼 검증 통과")


def ingest_csv_to_parquet(
    raw_dir: Optional[Path] = None,
    output_path: Optional[Path] = None,
) -> Path:
    """
    raw_csv 폴더 내 CSV 파일을 읽어 정제 후 parquet 저장.

    처리 내용:
    - 필수 컬럼 추출
    - 날짜 → DATE 타입
    - 노출수, 홈페이지 신청 클릭수, 총비용 → DOUBLE
    - 키워드/카드이름/노출영역 trim 및 공백 제거
    - 완전 공백 키워드 제거

    Returns:
        저장된 parquet 파일 경로
    """
    raw_dir = raw_dir or config.RAW_CSV_DIR
    output_path = output_path or config.STAGING_RAW_PARQUET

    ensure_dirs(raw_dir, output_path.parent)

    csv_files = discover_csv_files(raw_dir)
    if not csv_files:
        raise FileNotFoundError(
            f"data/raw_csv/ 폴더에 CSV 파일이 없습니다.\n"
            f"분석할 CSV 파일을 {raw_dir} 에 넣어주세요."
        )

    # glob 패턴으로 복수 CSV 일괄 처리 (DuckDB read_csv_auto 지원)
    csv_glob = str(raw_dir / "*.csv")

    conn = get_duckdb_conn()
    try:
        # 1단계: CSV 전체 로드 (DuckDB가 타입 자동 추론)
        conn.execute(f"""
            CREATE OR REPLACE VIEW raw_all AS
            SELECT * FROM read_csv_auto(
                '{csv_glob}',
                header=true,
                ignore_errors=true,
                sample_size=10000
            )
        """)

        # 2단계: 컬럼 검증
        validate_columns(conn, "raw_all")

        # 3단계: 정제 및 필요 컬럼만 추출
        # 날짜 포맷 패턴 (raw string 사용으로 escape warning 제거)
        pat_ymd  = r"^\d{4}-\d{2}-\d{2}$"
        pat_8d   = r"^\d{8}$"
        pat_dot  = r"^\d{4}\.\d{2}\.\d{2}$"
        pat_sl   = r"^\d{4}/\d{2}/\d{2}$"

        conn.execute(f"""
            CREATE OR REPLACE VIEW raw_filtered AS
            SELECT
                -- 날짜: DATE 타입으로 변환 (다양한 포맷 지원)
                TRY_CAST(
                    CASE
                        WHEN regexp_matches(CAST("날짜" AS VARCHAR), '{pat_ymd}')
                            THEN CAST("날짜" AS VARCHAR)
                        WHEN regexp_matches(CAST("날짜" AS VARCHAR), '{pat_8d}')
                            THEN substr(CAST("날짜" AS VARCHAR), 1, 4) || '-'
                              || substr(CAST("날짜" AS VARCHAR), 5, 2) || '-'
                              || substr(CAST("날짜" AS VARCHAR), 7, 2)
                        WHEN regexp_matches(CAST("날짜" AS VARCHAR), '{pat_dot}')
                            THEN replace(CAST("날짜" AS VARCHAR), '.', '-')
                        WHEN regexp_matches(CAST("날짜" AS VARCHAR), '{pat_sl}')
                            THEN replace(CAST("날짜" AS VARCHAR), '/', '-')
                        ELSE CAST("날짜" AS VARCHAR)
                    END AS DATE
                ) AS 날짜,

                -- 문자열 컬럼 trim
                TRIM(CAST("카드이름" AS VARCHAR))   AS 카드이름,
                TRIM(CAST("노출영역" AS VARCHAR))   AS 노출영역,
                TRIM(CAST("키워드"   AS VARCHAR))   AS 키워드,

                -- 숫자형 변환 (쉼표/공백 제거 후 변환)
                TRY_CAST(
                    regexp_replace(CAST("노출수" AS VARCHAR), '[,\\s]', '', 'g')
                    AS DOUBLE
                ) AS 노출수,
                TRY_CAST(
                    regexp_replace(CAST("홈페이지 신청 클릭수" AS VARCHAR), '[,\\s]', '', 'g')
                    AS DOUBLE
                ) AS 홈페이지_신청_클릭수,
                TRY_CAST(
                    regexp_replace(CAST("총비용" AS VARCHAR), '[,\\s]', '', 'g')
                    AS DOUBLE
                ) AS 총비용

            FROM raw_all

            -- 날짜 파싱 실패 행 제거
            WHERE TRY_CAST(
                CASE
                    WHEN regexp_matches(CAST("날짜" AS VARCHAR), '{pat_ymd}')
                        THEN CAST("날짜" AS VARCHAR)
                    WHEN regexp_matches(CAST("날짜" AS VARCHAR), '{pat_8d}')
                        THEN substr(CAST("날짜" AS VARCHAR), 1, 4) || '-'
                          || substr(CAST("날짜" AS VARCHAR), 5, 2) || '-'
                          || substr(CAST("날짜" AS VARCHAR), 7, 2)
                    WHEN regexp_matches(CAST("날짜" AS VARCHAR), '{pat_dot}')
                        THEN replace(CAST("날짜" AS VARCHAR), '.', '-')
                    WHEN regexp_matches(CAST("날짜" AS VARCHAR), '{pat_sl}')
                        THEN replace(CAST("날짜" AS VARCHAR), '/', '-')
                    ELSE CAST("날짜" AS VARCHAR)
                END AS DATE
            ) IS NOT NULL
            -- 완전 공백 키워드 제거
            AND TRIM(CAST("키워드" AS VARCHAR)) != ''
            AND TRIM(CAST("키워드" AS VARCHAR)) IS NOT NULL
        """)

        # 4단계: 건수 확인
        cnt = conn.execute("SELECT COUNT(*) FROM raw_filtered").fetchone()[0]
        logger.info(f"정제 후 행 수: {cnt:,}건")

        if cnt == 0:
            raise ValueError("정제 후 데이터가 0건입니다. CSV 내용을 확인하세요.")

        # 5단계: parquet 저장
        conn.execute(f"""
            COPY (SELECT * FROM raw_filtered)
            TO '{output_path}'
            (FORMAT PARQUET, COMPRESSION SNAPPY)
        """)
        logger.info(f"저장 완료: {output_path}")
        return output_path

    finally:
        conn.close()
