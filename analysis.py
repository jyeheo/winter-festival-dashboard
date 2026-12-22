"""Filtering and aggregation, with one shared selection for every chart."""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
BEGIN, FINISH = pd.Timestamp("2026-12-01"), pd.Timestamp("2027-02-28")
DATE_GRID = pd.date_range(BEGIN, FINISH, freq="D")
THEMES = ["크리스마스·빛", "해맞이·송년", "전통·먹거리", "눈·얼음"]
COLORS = {"크리스마스·빛": "#bd3853", "해맞이·송년": "#b97b20", "전통·먹거리": "#267b61", "눈·얼음": "#3279bb"}
BANDS = ["단기 1–3일", "중기 4–14일", "장기 15일 이상"]


@lru_cache(maxsize=1)
def load_data():
    data = pd.read_csv(ROOT / "data/winter_festivals_clean.csv", keep_default_na=False)
    data["start_date"] = pd.to_datetime(data["축제시작일자"], errors="raise")
    data["end_date"] = pd.to_datetime(data["축제종료일자"], errors="raise")
    for col in ["위도", "경도"]:
        data[col] = pd.to_numeric(data[col], errors="coerce")
    data["has_coords"] = data["위도"].between(33, 39.5) & data["경도"].between(124, 132)
    report = json.loads((ROOT / "data/quality_report.json").read_text(encoding="utf-8"))
    return data, report


def make_context(themes=None, regions=None, window=None, bands=None):
    themes = THEMES if themes is None else [t for t in themes if t in THEMES]
    regions = list(dict.fromkeys(regions or []))
    bands = BANDS if bands is None else [b for b in bands if b in BANDS]
    try:
        lo, hi = sorted(max(0, min(len(DATE_GRID)-1, int(x))) for x in (window if window is not None else [0, 89]))
    except (ValueError, TypeError):
        lo, hi = 0, 89
    return {"themes": themes, "regions": regions, "lo": lo, "hi": hi, "bands": bands}


def select(context):
    data, _ = load_data()
    begin, finish = DATE_GRID[context["lo"]], DATE_GRID[context["hi"]]
    mask = data.theme.isin(context["themes"]) & data.duration_band.isin(context["bands"]) & data.start_date.le(finish) & data.end_date.ge(begin)
    if context["regions"]:
        mask &= data.sido.isin(context["regions"])
    result = data.loc[mask].copy()
    result["selected_overlap_days"] = (result.end_date.clip(upper=finish)-result.start_date.clip(lower=begin)).dt.days+1
    return result


def daily_overlap(data, context):
    days = DATE_GRID[context["lo"]:context["hi"]+1]
    result = pd.DataFrame({"date": days})
    result["count"] = [int((data.start_date.le(d) & data.end_date.ge(d)).sum()) for d in days]
    return result


def stats(data, context):
    daily = daily_overlap(data, context)
    peak = int(daily["count"].max()) if len(data) else 0
    peak_dates = daily.loc[daily["count"].eq(peak), "date"] if len(data) else pd.Series(dtype="datetime64[ns]")
    return {"total": len(data), "mapped": int(data.has_coords.sum()), "unmapped": int((~data.has_coords).sum()),
            "representative":int(data.coordinate_origin.eq("보완 대표 좌표").sum()) if "coordinate_origin" in data else 0,
            "median": float(data.duration_days.median()) if len(data) else None,
            "min_duration": int(data.duration_days.min()) if len(data) else None,
            "max_duration": int(data.duration_days.max()) if len(data) else None,
            "short": int(data.duration_band.eq(BANDS[0]).sum()), "mid": int(data.duration_band.eq(BANDS[1]).sum()),
            "long": int(data.duration_band.eq(BANDS[2]).sum()),
            "regions": int(data.sido.nunique()), "peak": peak,
            "peak_date": peak_dates.iloc[0].strftime("%Y-%m-%d") if len(peak_dates) else None,
            "peak_ties": len(peak_dates)}


def _josa(word, with_final, without_final):
    """받침 유무에 맞는 조사를 붙인다. 예: 서울특별시가, 눈·얼음이."""
    ch = str(word)[-1]
    if "가" <= ch <= "힣":
        return word + (with_final if (ord(ch) - 0xAC00) % 28 else without_final)
    return word + with_final


def _md(m, d):
    return f"{m}/{d}"


def findings(data, context):
    """각 차트가 던진 질문에 답하는 한두 문장. 선택 조건에 따라 숫자가 바뀐다."""
    total = len(data)
    if not total:
        return {"region": "", "duration": "", "overlap": ""}
    caution = " 선택 건수가 적어 일반화하기 어렵습니다." if total < 8 else ""

    # 1) 지역 × 테마
    by_region = data.groupby("sido").size().sort_values(ascending=False, kind="stable")
    top_region, top_n = by_region.index[0], int(by_region.iloc[0])
    top_theme_counts = data[data.sido.eq(top_region)].theme.value_counts()
    theme_counts = data.theme.value_counts()
    lead_theme, lead_n = theme_counts.index[0], int(theme_counts.iloc[0])
    if len(by_region) == 1:
        region = f"선택한 {top_region} {top_n}건 중 {int(top_theme_counts.iloc[0])}건이 {top_theme_counts.index[0]}입니다."
    else:
        region = f"{_josa(top_region, '이', '가')} {top_n}건으로 가장 많고, 그중 {int(top_theme_counts.iloc[0])}건이 {top_theme_counts.index[0]}입니다."
        if len(theme_counts) > 1:
            region += f" 전체 {total}건 중 {_josa(lead_theme, '이', '가')} {lead_n}건({lead_n/total:.0%})으로 가장 큰 비중입니다."
    hubs = []
    for theme in THEMES:
        part = data[data.theme.eq(theme)]
        if theme == lead_theme or len(part) < 3 or len(by_region) == 1:
            continue
        counts = part.sido.value_counts()
        if int(counts.iloc[0]) >= 2 and counts.iloc[0] / len(part) >= .4:
            hubs.append(f"{_josa(theme, '은', '는')} {counts.index[0]}({int(counts.iloc[0])}/{len(part)}건)")
    if hubs:
        region += " " + ", ".join(hubs) + "에 몰려 있습니다."
    region += caution

    # 2) 테마별 등록기간
    medians = data.groupby("theme").duration_days.agg(["median", "size"]).reindex([t for t in THEMES if t in set(data.theme)])
    def label(theme, row):
        note = ", 참고용" if row["size"] < 3 else ""
        return f"{theme}({row['median']:g}일·{int(row['size'])}건{note})"
    long_ = [label(t, r) for t, r in medians.iterrows() if r["median"] >= 15]
    short = [label(t, r) for t, r in medians.iterrows() if r["median"] <= 3]
    mid = [label(t, r) for t, r in medians.iterrows() if 3 < r["median"] < 15]
    # 한 문장에 한 묶음씩: 긴 테마 / 짧은 테마 / 중간 테마
    parts = []
    if long_:
        parts.append("2주 이상 길게 여는 테마는 " + ", ".join(long_) + "입니다.")
    if short:
        parts.append("1–3일로 짧게 끝나는 테마는 " + ", ".join(short) + "입니다.")
    if mid:
        parts.append("그 사이(4–14일)인 테마는 " + ", ".join(mid) + "입니다.")
    if parts:
        parts[0] = "등록기간 중앙값으로 보면, " + parts[0]
    duration = " ".join(parts)
    bands = data.duration_band.value_counts()
    n_short, n_mid, n_long = (int(bands.get(b, 0)) for b in BANDS)
    if n_short and n_long and n_mid < min(n_short, n_long):
        duration += (f" 단기 {n_short}건·장기 {n_long}건에 비해 중기는 {n_mid}건뿐이라 분포가 양쪽으로 갈립니다. "
                     f"그래서 전체 중앙값({float(data.duration_days.median()):g}일)보다 테마별 중앙값을 보는 것이 적절합니다.")
    duration += caution

    # 3) 날짜별 겹침
    daily = daily_overlap(data, context)
    peak = int(daily["count"].max())
    peak_day = daily.loc[daily["count"].eq(peak), "date"].iloc[0]
    active = data[data.start_date.le(peak_day) & data.end_date.ge(peak_day)]
    n_short_peak = int(active.duration_days.le(3).sum())
    overlap = f"{_md(peak_day.month, peak_day.day)}에 {peak}건이 겹쳐 가장 많습니다"
    if n_short_peak:
        overlap += f"(그중 {n_short_peak}건은 1–3일 단기 행사)"
    overlap += "."
    monthly = daily.groupby(daily.date.dt.to_period("M"))["count"].mean()
    if len(monthly) > 1:
        overlap += " 하루 평균 겹침 건수는 " + " → ".join(f"{p.month}월 {v:.1f}건" for p, v in monthly.items()) + "입니다."
        if monthly.iloc[-1] < monthly.iloc[0] / 2:
            overlap += " 연말 이후 등록 행사가 빠르게 줄어 늦은 겨울에는 선택지가 적습니다."
    overlap += caution
    return {"region": region, "duration": duration, "overlap": overlap}

