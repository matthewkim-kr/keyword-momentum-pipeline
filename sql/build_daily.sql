-- sql/build_daily.sql
-- 날짜 / 카드이름 / 노출영역 / 키워드 기준 일별 집계
-- Python에서 :staging_path 파라미터를 치환하여 사용

SELECT
    날짜,
    카드이름,
    노출영역,
    키워드,
    SUM(노출수)            AS 노출수,
    SUM(홈페이지_신청_클릭수) AS 홈페이지_신청_클릭수,
    SUM(총비용)            AS 총비용
FROM read_parquet(':staging_path')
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
