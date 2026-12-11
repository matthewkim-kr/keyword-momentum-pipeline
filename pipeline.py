# pipeline.py - 전체 파이프라인 실행 엔트리포인트
# python pipeline.py 로 실행

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import config
from src.ingest import ingest_csv_to_parquet
from src.build_daily import build_daily_aggregation
from src.detect_momentum import detect_momentum, extract_alerts, export_momentum_csv
from src.utils import get_logger, ensure_dirs

logger = get_logger("pipeline")


def run_pipeline(strict_mode: bool = False) -> bool:
    """
    전체 파이프라인 실행.
    1. CSV → raw_filtered.parquet
    2. raw_filtered → keyword_daily.parquet
    3. keyword_daily → keyword_momentum.parquet
    4. keyword_momentum → keyword_alerts.parquet/csv
    5. keyword_momentum → keyword_momentum.csv

    Returns:
        성공 여부 (bool)
    """
    ensure_dirs(
        config.RAW_CSV_DIR,
        config.STAGING_DIR,
        config.OUTPUT_DIR,
    )

    start = time.time()
    logger.info("=" * 60)
    logger.info("키워드 모멘텀 파이프라인 시작")
    logger.info("=" * 60)

    try:
        # Step 1: Ingest
        logger.info("[1/5] CSV 적재 및 정제 중...")
        ingest_csv_to_parquet()

        # Step 2: Daily Aggregation
        logger.info("[2/5] 일별 집계 중...")
        build_daily_aggregation()

        # Step 3: Momentum Detection
        logger.info("[3/5] 모멘텀 지표 계산 중...")
        detect_momentum()

        # Step 4: Alert Extraction
        logger.info(f"[4/5] 알림 추출 중 (strict_mode={strict_mode})...")
        extract_alerts(strict_mode=strict_mode)

        # Step 5: CSV Export
        logger.info("[5/5] CSV 내보내기 중...")
        export_momentum_csv()

        elapsed = time.time() - start
        logger.info("=" * 60)
        logger.info(f"파이프라인 완료 ({elapsed:.1f}초)")
        logger.info(f"  - 모멘텀 결과: {config.OUTPUT_MOMENTUM_PARQUET}")
        logger.info(f"  - 알림 결과:   {config.OUTPUT_ALERTS_PARQUET}")
        logger.info("=" * 60)
        return True

    except FileNotFoundError as e:
        logger.error(f"파일 없음 오류: {e}")
        return False
    except ValueError as e:
        logger.error(f"데이터 오류: {e}")
        return False
    except Exception as e:
        logger.exception(f"예기치 못한 오류: {e}")
        return False


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="키워드 모멘텀 파이프라인")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="strict mode로 알림 추출 (더 엄격한 조건 적용)",
    )
    args = parser.parse_args()

    success = run_pipeline(strict_mode=args.strict)
    sys.exit(0 if success else 1)
