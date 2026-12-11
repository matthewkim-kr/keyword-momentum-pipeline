-- sql/build_momentum.sql
-- 키워드별 모멘텀 지표 계산
-- 참고: 실제 실행은 src/detect_momentum.py 에서 파라미터 바인딩 후 수행
-- 이 SQL은 로직 참조용 문서 역할도 겸함

-- Step 1: 직전 14일 baseline 중앙값 계산
WITH baseline AS (
    SELECT
        날짜,
        카드이름,
        노출영역,
        키워드,
        노출수,
        홈페이지_신청_클릭수,
        총비용,

        -- 직전 14일 중앙값 (당일 제외)
        MEDIAN(노출수) OVER (
            PARTITION BY 카드이름, 노출영역, 키워드
            ORDER BY 날짜
            ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING
        ) AS imp_baseline,

        MEDIAN(홈페이지_신청_클릭수) OVER (
            PARTITION BY 카드이름, 노출영역, 키워드
            ORDER BY 날짜
            ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING
        ) AS click_baseline,

        MEDIAN(총비용) OVER (
            PARTITION BY 카드이름, 노출영역, 키워드
            ORDER BY 날짜
            ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING
        ) AS cost_baseline,

        -- 전일 값 (day-over-day 계산용)
        LAG(노출수, 1) OVER (
            PARTITION BY 카드이름, 노출영역, 키워드
            ORDER BY 날짜
        ) AS prev_imp,

        LAG(홈페이지_신청_클릭수, 1) OVER (
            PARTITION BY 카드이름, 노출영역, 키워드
            ORDER BY 날짜
        ) AS prev_click,

        -- 최근 7일 평균/표준편차 (z-score용, 당일 제외)
        AVG(노출수) OVER (
            PARTITION BY 카드이름, 노출영역, 키워드
            ORDER BY 날짜
            ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING
        ) AS imp_avg_7d,

        STDDEV(노출수) OVER (
            PARTITION BY 카드이름, 노출영역, 키워드
            ORDER BY 날짜
            ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING
        ) AS imp_std_7d,

        AVG(홈페이지_신청_클릭수) OVER (
            PARTITION BY 카드이름, 노출영역, 키워드
            ORDER BY 날짜
            ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING
        ) AS click_avg_7d,

        STDDEV(홈페이지_신청_클릭수) OVER (
            PARTITION BY 카드이름, 노출영역, 키워드
            ORDER BY 날짜
            ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING
        ) AS click_std_7d

    FROM read_parquet(':daily_path')
),

-- Step 2: ratio, z-score, 모멘텀 조건 계산
momentum_raw AS (
    SELECT
        *,

        -- ratio 계산 (0 나눗셈 방지)
        CASE WHEN imp_baseline > 0
            THEN 노출수 / imp_baseline ELSE NULL END AS imp_ratio,
        CASE WHEN click_baseline > 0
            THEN 홈페이지_신청_클릭수 / click_baseline ELSE NULL END AS click_ratio,
        CASE WHEN cost_baseline > 0
            THEN 총비용 / cost_baseline ELSE NULL END AS cost_ratio,

        -- 전일 대비 증가율
        CASE WHEN prev_imp > 0
            THEN (노출수 - prev_imp) / prev_imp ELSE NULL END AS imp_dod,
        CASE WHEN prev_click > 0
            THEN (홈페이지_신청_클릭수 - prev_click) / prev_click ELSE NULL END AS click_dod,

        -- z-score
        CASE WHEN imp_std_7d > 0
            THEN (노출수 - imp_avg_7d) / imp_std_7d ELSE NULL END AS imp_z,
        CASE WHEN click_std_7d > 0
            THEN (홈페이지_신청_클릭수 - click_avg_7d) / click_std_7d ELSE NULL END AS click_z

    FROM baseline
),

-- Step 3: 모멘텀 조건 판정 (3개 중 2개 이상)
momentum_flag AS (
    SELECT
        *,
        -- 노출 모멘텀 조건 개수
        (CASE WHEN imp_ratio >= 1.5 THEN 1 ELSE 0 END
         + CASE WHEN imp_dod >= 0.3 THEN 1 ELSE 0 END
         + CASE WHEN imp_z >= 1.5 THEN 1 ELSE 0 END) AS imp_conditions_met,

        -- 클릭 모멘텀 조건 개수
        (CASE WHEN click_ratio >= 1.5 THEN 1 ELSE 0 END
         + CASE WHEN click_dod >= 0.3 THEN 1 ELSE 0 END
         + CASE WHEN click_z >= 1.5 THEN 1 ELSE 0 END) AS click_conditions_met

    FROM momentum_raw
)

SELECT
    *,
    (imp_conditions_met >= 2)   AS imp_momentum,
    (click_conditions_met >= 2) AS click_momentum
FROM momentum_flag
ORDER BY 키워드, 카드이름, 노출영역, 날짜
