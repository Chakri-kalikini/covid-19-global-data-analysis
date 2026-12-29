"""
COVID-19 Global Data Analysis - cleaning & transformation pipeline (Pandas)

Input : owid-covid-data.csv (Our World in Data, ~430k daily records)
        https://raw.githubusercontent.com/owid/covid-19-data/master/public/data/owid-covid-data.csv
Output: covid_clean.csv      - tidy daily table used by the SQL analysis
        covid_dashboard.json - compact weekly dataset used by the web dashboard

Usage : python covid_cleaning.py owid-covid-data.csv --out-dir .
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = [
    "iso_code", "continent", "location", "date",
    "total_cases", "new_cases", "total_deaths", "new_deaths",
    "total_vaccinations", "people_vaccinated", "people_fully_vaccinated",
    "population",
]
FLOW_COLS = ["new_cases", "new_deaths"]                       # daily counts
STOCK_COLS = ["total_cases", "total_deaths", "total_vaccinations",
              "people_vaccinated", "people_fully_vaccinated"]  # running totals


def load(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, usecols=COLUMNS, dtype={"iso_code": "string",
                                                   "continent": "string",
                                                   "location": "string"})
    print(f"Loaded            : {len(df):>9,} rows, {df['iso_code'].nunique()} locations")
    return df


def clean(df: pd.DataFrame) -> pd.DataFrame:
    # 1. Fix data types ---------------------------------------------------
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    for col in FLOW_COLS + STOCK_COLS + ["population"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in ["iso_code", "continent", "location"]:
        df[col] = df[col].str.strip()

    # 2. Drop rows that cannot be used -------------------------------------
    df = df.dropna(subset=["iso_code", "location", "date"])
    # OWID aggregate rows (World, continents, income groups) have no continent.
    # They would double count when we aggregate ourselves, so remove them.
    before = len(df)
    df = df[df["continent"].notna() & ~df["iso_code"].str.startswith("OWID_WRL")]
    print(f"Aggregates removed: {before - len(df):>9,} rows")

    # 3. Remove duplicates -------------------------------------------------
    before = len(df)
    df = df.drop_duplicates()
    df = df.drop_duplicates(subset=["iso_code", "date"], keep="last")
    print(f"Duplicates removed: {before - len(df):>9,} rows")

    df = df.sort_values(["iso_code", "date"]).reset_index(drop=True)

    # 4. Handle incorrect values -------------------------------------------
    # Negative daily counts are reporting corrections, not real events.
    for col in FLOW_COLS:
        negatives = int((df[col] < 0).sum())
        df.loc[df[col] < 0, col] = np.nan
        print(f"Negative {col:<10}: {negatives:>9,} values set to missing")

    # 5. Handle missing values ---------------------------------------------
    # Daily counts: a missing day means nothing was reported -> 0.
    df[FLOW_COLS] = df[FLOW_COLS].fillna(0)
    # Running totals: carry the last known value forward within each country,
    # and use 0 before the first report.
    grouped = df.groupby("iso_code", sort=False)
    df[STOCK_COLS] = grouped[STOCK_COLS].ffill().fillna(0)
    # Running totals can never decrease.
    df[STOCK_COLS] = df.groupby("iso_code", sort=False)[STOCK_COLS].cummax()
    df["population"] = df.groupby("iso_code")["population"].transform("max")

    # 6. Drop locations with no usable data --------------------------------
    has_cases = df.groupby("iso_code")["total_cases"].transform("max") > 0
    df = df[has_cases & df["population"].notna() & (df["population"] > 0)]

    # 7. Final types -------------------------------------------------------
    int_cols = FLOW_COLS + STOCK_COLS + ["population"]
    df[int_cols] = df[int_cols].round().astype("int64")
    df["continent"] = df["continent"].astype("category")

    # 8. Derived metrics for EDA -------------------------------------------
    df["case_fatality_rate"] = np.where(
        df["total_cases"] > 0, df["total_deaths"] / df["total_cases"] * 100, np.nan
    ).round(3)
    df["cases_per_million"] = (df["total_cases"] / df["population"] * 1e6).round(1)
    df["deaths_per_million"] = (df["total_deaths"] / df["population"] * 1e6).round(1)
    df["pct_fully_vaccinated"] = (
        df["people_fully_vaccinated"] / df["population"] * 100
    ).clip(upper=100).round(2)

    print(f"Clean             : {len(df):>9,} rows, {df['iso_code'].nunique()} countries, "
          f"{df['date'].min():%Y-%m-%d} to {df['date'].max():%Y-%m-%d}")
    return df.reset_index(drop=True)


def eda(df: pd.DataFrame) -> None:
    latest = df.sort_values("date").groupby("iso_code").tail(1)
    cases, deaths = latest["total_cases"].sum(), latest["total_deaths"].sum()
    print("\n--- EDA summary ---")
    print(f"Global cases  : {cases:,}")
    print(f"Global deaths : {deaths:,}")
    print(f"Global CFR    : {deaths / cases * 100:.2f}%")
    print(f"Fully vaccinated: {latest['people_fully_vaccinated'].sum() / latest['population'].sum() * 100:.1f}% of population")
    print("\nBy continent:")
    by_cont = latest.groupby("continent", observed=True).agg(
        cases=("total_cases", "sum"), deaths=("total_deaths", "sum"),
        fully_vaccinated=("people_fully_vaccinated", "sum"), population=("population", "sum"))
    by_cont["cfr_pct"] = (by_cont["deaths"] / by_cont["cases"] * 100).round(2)
    by_cont["vaccinated_pct"] = (by_cont["fully_vaccinated"] / by_cont["population"] * 100).round(1)
    print(by_cont.sort_values("cases", ascending=False).to_string())
    print("\nTop 10 countries by deaths per million:")
    print(latest.nlargest(10, "deaths_per_million")[["location", "deaths_per_million"]].to_string(index=False))


def to_dashboard(df: pd.DataFrame) -> dict:
    """Weekly dataset: sums for daily counts, end-of-week value for totals."""
    df = df.copy()
    df["week"] = df["date"].dt.to_period("W-SUN").dt.end_time.dt.normalize()
    weeks = pd.DatetimeIndex(sorted(df["week"].unique()))
    countries = []
    for iso, g in df.groupby("iso_code", sort=True):
        w = g.groupby("week").agg(
            c=("new_cases", "sum"), d=("new_deaths", "sum"),
            v=("people_vaccinated", "max"), f=("people_fully_vaccinated", "max"),
            t=("total_vaccinations", "max"))
        w = w.reindex(weeks)
        w[["c", "d"]] = w[["c", "d"]].fillna(0)
        w[["v", "f", "t"]] = w[["v", "f", "t"]].ffill().fillna(0)
        countries.append({
            "iso": iso, "name": g["location"].iloc[0], "continent": str(g["continent"].iloc[0]),
            "pop": int(g["population"].iloc[0]),
            **{k: w[k].astype("int64").tolist() for k in ["c", "d", "v", "f", "t"]},
        })
    return {"weeks": [d.strftime("%Y-%m-%d") for d in weeks], "countries": countries}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv")
    parser.add_argument("--out-dir", default=".")
    args = parser.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    clean_df = clean(load(args.csv))
    eda(clean_df)
    clean_df.to_csv(out / "covid_clean.csv", index=False, date_format="%Y-%m-%d")
    with open(out / "covid_dashboard.json", "w") as fh:
        json.dump(to_dashboard(clean_df), fh, separators=(",", ":"))
    print(f"\nSaved covid_clean.csv and covid_dashboard.json to {out.resolve()}")
