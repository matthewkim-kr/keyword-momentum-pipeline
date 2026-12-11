# make_sample_data.py - 테스트용 샘플 CSV 생성
# python make_sample_data.py

import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import config
from src.utils import ensure_dirs

random.seed(42)

CARDS = ["A카드", "B카드", "C카드"]
AREAS = ["PC검색", "모바일검색", "PC콘텐츠"]
KEYWORDS = [
    "신용카드 발급", "카드 추천", "연회비 없는 카드", "적립 카드", "혜택 카드",
    "체크카드", "신용카드 비교", "캐시백 카드", "주유 카드", "항공 마일리지 카드",
    "쇼핑 카드", "해외여행 카드", "할인 카드", "포인트 카드", "카드 혜택 비교",
]


def make_row(d: date, card: str, area: str, kw: str, base_imp: float, base_click: float) -> dict:
    # 특정 키워드에 모멘텀 주입
    momentum_factor = 1.0
    if kw in ("신용카드 발급", "카드 추천") and d >= date(2024, 2, 10):
        momentum_factor = random.uniform(1.6, 2.5)

    imp = max(0, int(base_imp * momentum_factor * random.uniform(0.8, 1.3)))
    click = max(0, int(base_click * momentum_factor * random.uniform(0.7, 1.5)))
    cost = max(0, int(imp * random.uniform(50, 200) + click * random.uniform(500, 2000)))

    return {
        "날짜": d.strftime("%Y-%m-%d"),
        "카드사": "테스트카드사",
        "카드이름": card,
        "그룹명": f"{card}_그룹",
        "노출영역": area,
        "노출세부영역1": "",
        "노출세부영역2": "",
        "키워드": kw,
        "노출수": imp,
        "상품 클릭수": int(click * 0.3),
        "콜센터 신청 클릭수": int(click * 0.1),
        "홈페이지 신청 클릭수": click,
        "상품 CTR": round(click / imp, 4) if imp > 0 else 0,
        "콜센터 신청 CTR": 0,
        "홈페이지 신청 CTR": round(click / imp, 4) if imp > 0 else 0,
        "평균노출순위": round(random.uniform(1.0, 5.0), 1),
        "전환수": int(click * 0.05),
        "전환율": 0.05,
        "평균신청클릭당 비용": round(cost / click, 0) if click > 0 else 0,
        "평균전환당 비용": 0,
        "총비용": cost,
    }


def generate_sample_csv(output_path: Path, n_days: int = 45) -> None:
    import csv

    ensure_dirs(output_path.parent)
    rows = []
    end = date(2024, 2, 20)
    start = end - timedelta(days=n_days - 1)

    for day_offset in range(n_days):
        d = start + timedelta(days=day_offset)
        for card in CARDS:
            for area in AREAS:
                for kw in KEYWORDS:
                    base_imp = random.randint(200, 3000)
                    base_click = random.randint(1, 50)
                    rows.append(make_row(d, card, area, kw, base_imp, base_click))

    fieldnames = list(rows[0].keys())
    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"샘플 CSV 생성 완료: {output_path} ({len(rows):,}행)")


if __name__ == "__main__":
    out = config.RAW_CSV_DIR / "sample_data.csv"
    generate_sample_csv(out)
