-- ============================================================================
-- COVID-19 Global Data Analysis - SQL queries
-- Table: covid_clean (output of covid_cleaning.py), one row per country per day
-- Dialect: standard SQL (tested on DuckDB; also runs on PostgreSQL)
--
-- Load in DuckDB:
--   CREATE TABLE covid_clean AS SELECT * FROM read_csv_auto('covid_clean.csv');
-- ============================================================================

-- 1. Global KPIs (aggregate functions + CTE) ---------------------------------
WITH latest AS (
    SELECT iso_code, MAX(total_cases) AS cases, MAX(total_deaths) AS deaths,
           MAX(people_fully_vaccinated) AS fully_vaccinated, MAX(population) AS population
    FROM covid_clean
    GROUP BY iso_code
)
SELECT SUM(cases)                                             AS total_cases,
       SUM(deaths)                                            AS total_deaths,
       ROUND(SUM(deaths) * 100.0 / SUM(cases), 2)             AS case_fatality_rate_pct,
       ROUND(SUM(fully_vaccinated) * 100.0 / SUM(population), 1) AS fully_vaccinated_pct,
       COUNT(*)                                               AS countries
FROM latest;

-- 2. Totals by continent (GROUP BY + HAVING) ---------------------------------
WITH latest AS (
    SELECT continent, iso_code, MAX(total_cases) AS cases, MAX(total_deaths) AS deaths,
           MAX(population) AS population
    FROM covid_clean
    GROUP BY continent, iso_code
)
SELECT continent,
       COUNT(*)                                        AS countries,
       SUM(cases)                                      AS total_cases,
       SUM(deaths)                                     AS total_deaths,
       ROUND(SUM(deaths) * 100.0 / SUM(cases), 2)      AS case_fatality_rate_pct,
       ROUND(SUM(deaths) * 1000000.0 / SUM(population), 0) AS deaths_per_million
FROM latest
GROUP BY continent
HAVING SUM(cases) > 0
ORDER BY total_cases DESC;

-- 3. Top 10 countries by total cases, with share of global total -------------
WITH latest AS (
    SELECT location, MAX(total_cases) AS cases
    FROM covid_clean
    GROUP BY location
)
SELECT location,
       cases,
       ROUND(cases * 100.0 / SUM(cases) OVER (), 2) AS pct_of_global,
       RANK() OVER (ORDER BY cases DESC)            AS global_rank
FROM latest
ORDER BY cases DESC
LIMIT 10;

-- 4. Top 3 countries per continent by deaths per million (window: RANK) ------
WITH latest AS (
    SELECT continent, location,
           MAX(total_deaths) * 1000000.0 / MAX(population) AS deaths_per_million
    FROM covid_clean
    GROUP BY continent, location
    HAVING MAX(population) >= 1000000
),
ranked AS (
    SELECT *, RANK() OVER (PARTITION BY continent ORDER BY deaths_per_million DESC) AS rank_in_continent
    FROM latest
)
SELECT continent, rank_in_continent, location, ROUND(deaths_per_million, 0) AS deaths_per_million
FROM ranked
WHERE rank_in_continent <= 3
ORDER BY continent, rank_in_continent;

-- 5. Global monthly trend with month-over-month change (window: LAG) ---------
WITH monthly AS (
    SELECT DATE_TRUNC('month', date) AS month,
           SUM(new_cases)  AS new_cases,
           SUM(new_deaths) AS new_deaths
    FROM covid_clean
    GROUP BY DATE_TRUNC('month', date)
)
SELECT month,
       new_cases,
       new_deaths,
       LAG(new_cases) OVER (ORDER BY month) AS prev_month_cases,
       ROUND((new_cases - LAG(new_cases) OVER (ORDER BY month)) * 100.0
             / NULLIF(LAG(new_cases) OVER (ORDER BY month), 0), 1) AS cases_mom_change_pct
FROM monthly
ORDER BY month;

-- 6. 7-day moving average of new cases per country (window frame) ------------
SELECT location,
       date,
       new_cases,
       ROUND(AVG(new_cases) OVER (
           PARTITION BY iso_code ORDER BY date
           ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS new_cases_7d_avg
FROM covid_clean
WHERE location IN ('India', 'United States', 'Brazil')
ORDER BY location, date;

-- 7. Peak day of new cases for every country (window: ROW_NUMBER) ------------
WITH ranked AS (
    SELECT location, date, new_cases,
           ROW_NUMBER() OVER (PARTITION BY iso_code ORDER BY new_cases DESC, date) AS rn
    FROM covid_clean
)
SELECT location, date AS peak_date, new_cases AS peak_new_cases
FROM ranked
WHERE rn = 1
ORDER BY peak_new_cases DESC
LIMIT 20;

-- 8. Running total of global cases by year (window: cumulative SUM) ----------
WITH yearly AS (
    SELECT EXTRACT(YEAR FROM date) AS year,
           SUM(new_cases) AS new_cases, SUM(new_deaths) AS new_deaths
    FROM covid_clean
    GROUP BY EXTRACT(YEAR FROM date)
)
SELECT year, new_cases, new_deaths,
       SUM(new_cases)  OVER (ORDER BY year) AS cumulative_cases,
       SUM(new_deaths) OVER (ORDER BY year) AS cumulative_deaths,
       ROUND(new_deaths * 100.0 / NULLIF(new_cases, 0), 2) AS cfr_pct_in_year
FROM yearly
ORDER BY year;

-- 9. Vaccination progress: date each country first reached 50% fully vaccinated
WITH progress AS (
    SELECT continent, location, date,
           people_fully_vaccinated * 100.0 / population AS pct_fully
    FROM covid_clean
),
milestone AS (
    SELECT continent, location, MIN(date) AS reached_50_pct_on
    FROM progress
    WHERE pct_fully >= 50
    GROUP BY continent, location
)
SELECT continent, location, reached_50_pct_on,
       DENSE_RANK() OVER (ORDER BY reached_50_pct_on) AS order_reached
FROM milestone
ORDER BY reached_50_pct_on
LIMIT 25;

-- 10. Vaccination vs mortality: countries grouped into vaccination quartiles --
WITH latest AS (
    SELECT location,
           LEAST(MAX(people_fully_vaccinated) * 100.0 / MAX(population), 100) AS pct_fully,
           MAX(total_deaths) * 100.0 / NULLIF(MAX(total_cases), 0)            AS cfr_pct
    FROM covid_clean
    GROUP BY location
    HAVING MAX(people_fully_vaccinated) > 0
),
bucketed AS (
    SELECT *, NTILE(4) OVER (ORDER BY pct_fully) AS vaccination_quartile
    FROM latest
)
SELECT vaccination_quartile,
       COUNT(*)                 AS countries,
       ROUND(MIN(pct_fully), 1) AS min_pct_fully,
       ROUND(MAX(pct_fully), 1) AS max_pct_fully,
       ROUND(AVG(cfr_pct), 2)   AS avg_case_fatality_rate_pct
FROM bucketed
GROUP BY vaccination_quartile
ORDER BY vaccination_quartile;
