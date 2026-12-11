# app.py - 키워드 모멘텀 대시보드
# 실행: streamlit run app.py

import sys
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))

import config
from src.utils import parquet_exists

st.set_page_config(
    page_title="키워드 모멘텀",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
.kw-card {
    background: #ffffff;
    border: 1px solid #e0e0e0;
    border-left: 6px solid #ccc;
    border-radius: 8px;
    padding: 16px 20px;
    margin-bottom: 10px;
}
.kw-card.strong { border-left-color: #d32f2f; }
.kw-card.imp    { border-left-color: #1976d2; }
.kw-card.click  { border-left-color: #388e3c; }
.kw-card.cost   { border-left-color: #f57c00; }

/* 키워드: 크고 굵게 */
.kw-keyword {
    font-size: 1.35rem;
    font-weight: 800;
    color: #111;
    letter-spacing: -0.3px;
    margin-bottom: 3px;
}
/* 카드명·영역: 작고 흐리게 */
.kw-card-name {
    font-size: 0.8rem;
    color: #999;
    margin-bottom: 8px;
}
.kw-msg {
    font-size: 0.93rem;
    color: #333;
    line-height: 1.6;
    margin-bottom: 8px;
}
.kw-badge {
    display: inline-block;
    font-size: 0.72rem;
    font-weight: 700;
    padding: 2px 9px;
    border-radius: 12px;
    margin-right: 4px;
}
.badge-imp   { background:#e3f2fd; color:#1565c0; }
.badge-click { background:#e8f5e9; color:#2e7d32; }
.badge-both  { background:#fce4ec; color:#c62828; }
.badge-cost  { background:#fff3e0; color:#e65100; }
.kw-stats    { font-size: 0.8rem; color: #888; margin-left: 6px; }
</style>
""", unsafe_allow_html=True)


# ─── 데이터 로드 ──────────────────────────────────────────────────────────────
@st.cache_data(ttl=60)
def load_data() -> pd.DataFrame | None:
    if not parquet_exists(config.OUTPUT_MOMENTUM_PARQUET):
        return None
    conn = duckdb.connect(":memory:")
    df = conn.execute(
        f"SELECT * FROM read_parquet('{config.OUTPUT_MOMENTUM_PARQUET}')"
    ).df()
    conn.close()
    df["날짜"] = pd.to_datetime(df["날짜"])
    return df


def run_pipeline() -> bool:
    from pipeline import run_pipeline as _run
    return _run()


def make_summary(row: pd.Series) -> str:
    """키워드 상태를 자연어 한 문장으로 요약"""
    streak = int(row.get("momentum_streak", 0) or 0)
    imp    = bool(row.get("imp_momentum", False))
    click  = bool(row.get("click_momentum", False))
    imp_dod   = row.get("imp_dod") or 0
    click_dod = row.get("click_dod") or 0
    signal = row.get("signal_type", "")

    # 지속일수 표현
    streak_txt = f"최근 {streak}일 연속" if streak >= 2 else "오늘"

    # 증가 항목
    parts = []
    if imp:
        pct = f"{imp_dod*100:.0f}%" if imp_dod and imp_dod > 0 else ""
        parts.append(f"노출수{'가 전일 대비 ' + pct + ' 증가' if pct else ' 증가'}")
    if click:
        pct = f"{click_dod*100:.0f}%" if click_dod and click_dod > 0 else ""
        parts.append(f"홈페이지 신청 클릭수{'가 전일 대비 ' + pct + ' 증가' if pct else ' 증가'}")

    if not parts:
        return "모멘텀 신호 감지됨"

    items = " · ".join(parts)
    suffix = ""
    if signal == "강한 실수요 신호":
        suffix = " — 실수요 유입 가능성 높음"
    elif signal == "비효율 신호":
        suffix = " — 비용 증가 과열 주의"

    return f"{streak_txt} {items} 중{suffix}"


def card_class(row: pd.Series) -> str:
    imp   = bool(row.get("imp_momentum", False))
    click = bool(row.get("click_momentum", False))
    sig   = row.get("signal_type", "")
    if sig == "비효율 신호":
        return "cost"
    if imp and click:
        return "strong"
    if imp:
        return "imp"
    if click:
        return "click"
    return ""


def badge_html(row: pd.Series) -> str:
    imp   = bool(row.get("imp_momentum", False))
    click = bool(row.get("click_momentum", False))
    sig   = row.get("signal_type", "")
    streak = int(row.get("momentum_streak", 0) or 0)

    badges = []
    if imp and click:
        badges.append('<span class="kw-badge badge-both">노출+클릭</span>')
    elif imp:
        badges.append('<span class="kw-badge badge-imp">노출 증가</span>')
    elif click:
        badges.append('<span class="kw-badge badge-click">클릭 증가</span>')

    if sig == "비효율 신호":
        badges.append('<span class="kw-badge badge-cost">비용 과열</span>')
    if streak >= 3:
        badges.append(f'<span class="kw-badge badge-both">{streak}일 연속</span>')

    return " ".join(badges)


# ─── 사이드바 ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("CSV 업로드")
    uploaded = st.file_uploader("파일 선택", type=["csv"], accept_multiple_files=True)

    if uploaded:
        for f in uploaded:
            (config.RAW_CSV_DIR / f.name).write_bytes(f.read())
        st.success(f"{len(uploaded)}개 저장됨")

    existing = sorted(config.RAW_CSV_DIR.glob("*.csv"))
    if existing:
        st.caption("적재 파일: " + " · ".join(f.name for f in existing))

    if st.button("▶ 분석 실행", type="primary", use_container_width=True):
        if not existing:
            st.error("CSV를 먼저 업로드하세요.")
        else:
            with st.spinner("분석 중..."):
                ok = run_pipeline()
            if ok:
                load_data.clear()
                st.rerun()
            else:
                st.error("오류 발생 — 터미널 로그 확인")

    st.divider()
    st.header("필터")

    df_all = load_data()
    if df_all is not None and not df_all.empty:
        dates = df_all["날짜"].dt.date
        d_from, d_to = dates.min(), dates.max()
        dr = st.date_input("날짜", value=(d_from, d_to), min_value=d_from, max_value=d_to)
        if isinstance(dr, tuple) and len(dr) == 2:
            d_from, d_to = dr

        mom_type = st.radio("모멘텀 유형", ["전체", "노출만 증가", "클릭만 증가", "노출+클릭 동시"])

        cards = st.multiselect("카드이름", sorted(df_all["카드이름"].dropna().unique()))
        areas = st.multiselect("노출영역", sorted(df_all["노출영역"].dropna().unique()))
        kw_q  = st.text_input("키워드 검색")
        min_streak = st.slider("최소 연속일수", 0, 14, 0)
    else:
        d_from = d_to = None
        mom_type = "전체"
        cards = areas = []
        kw_q = ""
        min_streak = 0


# ─── 메인 ─────────────────────────────────────────────────────────────────────
st.title("📈 키워드 모멘텀")

df_all = load_data()
if df_all is None or df_all.empty:
    st.info("왼쪽 사이드바에서 CSV를 업로드하고 **▶ 분석 실행**을 누르세요.")
    st.stop()

# ─── 필터 적용 ────────────────────────────────────────────────────────────────
df = df_all.copy()
df = df[(df["날짜"].dt.date >= d_from) & (df["날짜"].dt.date <= d_to)]

# 모멘텀 발생 행만
df_sig = df[(df["imp_momentum"] == True) | (df["click_momentum"] == True)].copy()

if mom_type == "노출만 증가":
    df_sig = df_sig[(df_sig["imp_momentum"] == True) & (df_sig["click_momentum"] == False)]
elif mom_type == "클릭만 증가":
    df_sig = df_sig[(df_sig["click_momentum"] == True) & (df_sig["imp_momentum"] == False)]
elif mom_type == "노출+클릭 동시":
    df_sig = df_sig[(df_sig["imp_momentum"] == True) & (df_sig["click_momentum"] == True)]

if cards:
    df_sig = df_sig[df_sig["카드이름"].isin(cards)]
if areas:
    df_sig = df_sig[df_sig["노출영역"].isin(areas)]
if kw_q:
    df_sig = df_sig[df_sig["키워드"].str.contains(kw_q, case=False, na=False)]
if min_streak > 0:
    df_sig = df_sig[df_sig["momentum_streak"] >= min_streak]

df_sig = df_sig.sort_values(["날짜", "momentum_score"], ascending=[False, False])

# ─── KPI ──────────────────────────────────────────────────────────────────────
latest = df_all["날짜"].max()
df_today = df_all[df_all["날짜"] == latest]

c1, c2, c3 = st.columns(3)
c1.metric(
    "노출수 증가 키워드",
    f"{int(df_today['imp_momentum'].sum())}개",
    help=f"{latest.strftime('%Y-%m-%d')} 기준"
)
c2.metric(
    "클릭수 증가 키워드",
    f"{int(df_today['click_momentum'].sum())}개",
    help="홈페이지 신청 클릭수 기준"
)
c3.metric(
    "노출+클릭 동시 증가",
    f"{int((df_today['imp_momentum'] & df_today['click_momentum']).sum())}개",
    help="가장 주목할 키워드"
)

st.caption(f"기준일: {latest.strftime('%Y-%m-%d')}  |  클릭수는 모두 **홈페이지 신청 클릭수** 기준입니다.")
st.divider()

# ─── 키워드 카드 목록 ─────────────────────────────────────────────────────────
if df_sig.empty:
    st.info("조건에 맞는 모멘텀 키워드가 없습니다.")
    st.stop()

# 날짜별로 그룹
dates_in_view = sorted(df_sig["날짜"].dt.date.unique(), reverse=True)

for date in dates_in_view:
    day_df = df_sig[df_sig["날짜"].dt.date == date]
    st.markdown(f"### {date.strftime('%Y-%m-%d')} — {len(day_df)}개 키워드")

    for _, row in day_df.iterrows():
        css = card_class(row)
        summary = make_summary(row)
        badges = badge_html(row)
        imp_val   = int(row["노출수"]) if pd.notna(row["노출수"]) else 0
        click_val = int(row["홈페이지_신청_클릭수"]) if pd.notna(row["홈페이지_신청_클릭수"]) else 0

        st.markdown(f"""
<div class="kw-card {css}">
  <div class="kw-keyword">{row['키워드']}</div>
  <div class="kw-card-name">{row['카드이름']} · {row['노출영역']}</div>
  <div class="kw-msg">{summary}</div>
  <div>
    {badges}
    <span class="kw-stats">노출 {imp_val:,}회 · 클릭 {click_val}회</span>
  </div>
</div>
""", unsafe_allow_html=True)

    st.divider()

# ─── 키워드 상세 시계열 ───────────────────────────────────────────────────────
with st.expander("키워드 상세 시계열 보기"):
    kw_list = sorted(df_sig["키워드"].dropna().unique().tolist())
    sel = st.selectbox("키워드 선택", kw_list, key="detail_kw")
    if sel:
        df_kw = df_all[df_all["키워드"] == sel].sort_values("날짜")
        df_kw_idx = df_kw.set_index("날짜")

        c_l, c_r = st.columns(2)
        with c_l:
            st.caption("노출수 추이")
            st.line_chart(df_kw_idx["노출수"])
        with c_r:
            st.caption("홈페이지 신청 클릭수 추이")
            st.line_chart(df_kw_idx["홈페이지_신청_클릭수"])

# ─── CSV 다운로드 ─────────────────────────────────────────────────────────────
dl_cols = ["날짜", "카드이름", "노출영역", "키워드",
           "노출수", "홈페이지_신청_클릭수",
           "imp_momentum", "click_momentum", "momentum_streak", "signal_type"]
dl_df = df_sig[[c for c in dl_cols if c in df_sig.columns]].copy()
dl_df["날짜"] = dl_df["날짜"].dt.strftime("%Y-%m-%d")
dl_df = dl_df.rename(columns={
    "imp_momentum": "노출모멘텀",
    "click_momentum": "클릭모멘텀",
    "홈페이지_신청_클릭수": "홈페이지신청클릭수",
    "momentum_streak": "연속일수",
    "signal_type": "신호유형",
})
st.download_button(
    "전체 결과 CSV 다운로드",
    dl_df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig"),
    "momentum_keywords.csv",
    "text/csv",
)
