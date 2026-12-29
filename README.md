# COVID-19 Global Data Analysis

End-to-end data analysis of the global COVID-19 pandemic using **Python (Pandas)** and **SQL**, with an interactive dashboard.

## Live dashboard

[Open the COVID-19 Global Data Analysis Dashboard](https://covid-19globaldataanalysis.lovable.app/)

## Highlights

- Cleaned and transformed **429,000+ daily records** (Our World in Data) with Pandas: fixed data types, removed duplicates and aggregate rows, handled missing values. Result: **388,431 clean rows for 232 countries**, Jan 2020 – Aug 2024.
- Exploratory analysis of pandemic trends, mortality rates and vaccination progress.
- 10 SQL queries using `GROUP BY`, aggregate functions, CTEs and window functions (`RANK`, `ROW_NUMBER`, `LAG`, `NTILE`, moving averages, running totals).
- Interactive dashboard with KPI cards, charts, a world map and filters.

## Key findings

| Metric | Value |
| --- | --- |
| Confirmed cases | 775.9 million |
| Deaths | 7.06 million |
| Case fatality rate | 0.91% |
| Population fully vaccinated | 65.0% |
| Vaccine doses given | 13.5 billion |

## Files

| File | Description |
| --- | --- |
| `covid_cleaning.py` | Pandas cleaning, transformation and EDA pipeline |
| `covid_analysis.sql` | SQL analysis queries (DuckDB / PostgreSQL) |
| `data/covid_clean.csv.gz` | Cleaned daily dataset (compressed, 388,431 rows) |
| `data/covid_weekly.json` | Weekly summary used by the dashboard |
| `requirements.txt` | Python dependencies |

## How to run

```bash
pip install -r requirements.txt

# raw data (about 98 MB, not stored in this repository)
curl -L -o owid-covid-data.csv https://raw.githubusercontent.com/owid/covid-19-data/master/public/data/owid-covid-data.csv

python covid_cleaning.py owid-covid-data.csv --out-dir output
```

SQL queries with DuckDB (reads the compressed file directly):

```bash
duckdb covid.duckdb "CREATE TABLE covid_clean AS SELECT * FROM read_csv_auto('data/covid_clean.csv.gz');"
duckdb covid.duckdb < covid_analysis.sql
```

## Data source

[Our World in Data – COVID-19 dataset](https://github.com/owid/covid-19-data) (CC BY 4.0).
