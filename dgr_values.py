# dgr_values.py
"""
Return scalar values and summary+PLF calculations.
"""
from typing import Dict, Optional
from datetime import datetime
import pandas as pd

import dgr_connector
import mongo_connector
from config import PLF_BASE_KW, AC_CAPACITY_MW

def _ensure_total_column(df: pd.DataFrame, total_col: str = "Total_Daily_Generation") -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=[total_col])
    if total_col in df.columns:
        df[total_col] = pd.to_numeric(df[total_col], errors="coerce").fillna(0.0)
        return df
    inv_cols = [c for c in df.columns if ('inv' in c.lower() and 'generation' in c.lower())]
    if not inv_cols:
        numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and c.lower() not in ("ts", "ts_norm", "timestamp", "_id")]
        if numeric_cols:
            inv_cols = numeric_cols
    if not inv_cols:
        df[total_col] = 0.0
        return df
    for c in inv_cols:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    df[total_col] = df[inv_cols].sum(axis=1)
    return df

def get_generation_values(collection_or_customer: str, date_str: str, n_from_end: int = 10) -> Dict[str, float]:
    out = {"daily": 0.0, "mtd": 0.0, "ytd": 0.0}
    try:
        daily_df = dgr_connector.extract_generation_per_day(mongo_connector.fetch_daily(collection_or_customer, date_str), n_from_end=n_from_end)
        mtd_df = dgr_connector.extract_generation_per_day(mongo_connector.fetch_month_to_date(collection_or_customer, date_str), n_from_end=n_from_end)
        ytd_df = dgr_connector.extract_generation_per_day(mongo_connector.fetch_year_to_date(collection_or_customer, date_str), n_from_end=n_from_end)

        daily_df = _ensure_total_column(daily_df)
        mtd_df = _ensure_total_column(mtd_df)
        ytd_df = _ensure_total_column(ytd_df)

        out["daily"] = float(daily_df["Total_Daily_Generation"].iloc[0]) if not daily_df.empty and "Total_Daily_Generation" in daily_df.columns else 0.0
        out["mtd"] = float(mtd_df["Total_Daily_Generation"].sum()) if not mtd_df.empty and "Total_Daily_Generation" in mtd_df.columns else 0.0
        out["ytd"] = float(ytd_df["Total_Daily_Generation"].sum()) if not ytd_df.empty and "Total_Daily_Generation" in ytd_df.columns else 0.0

        out["daily"] = round(out["daily"], 2)
        out["mtd"] = round(out["mtd"], 2)
        out["ytd"] = round(out["ytd"], 2)
        return out
    except Exception:
        return {"daily": 0.0, "mtd": 0.0, "ytd": 0.0}

def get_summary_with_plf(collection_or_customer: str, date_str: str, n_from_end: int = 10,
                         plf_base_map: Optional[dict] = None) -> Dict[str, Optional[float]]:
    vals = get_generation_values(collection_or_customer, date_str, n_from_end=n_from_end)
    daily = float(vals.get("daily", 0.0))
    mtd = float(vals.get("mtd", 0.0))
    ytd = float(vals.get("ytd", 0.0))

    plf_percent = None
    # try plf_base_map first then config PLF_BASE_KW
    base_kw = None
    if plf_base_map and collection_or_customer in plf_base_map:
        base_kw = plf_base_map.get(collection_or_customer)
    elif collection_or_customer in PLF_BASE_KW:
        base_kw = PLF_BASE_KW.get(collection_or_customer)

    if base_kw and base_kw > 0:
        try:
            plf_percent = round((daily / (base_kw * 24.0)) * 100.0, 2)
        except Exception:
            plf_percent = None

    return {
        "daily": round(daily, 2),
        "mtd": round(mtd, 2),
        "ytd": round(ytd, 2),
        "plf_percent": plf_percent
    }
