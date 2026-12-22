"""Rebuild the submitted winter festival dataset; preserve source rows and audit decisions."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

import pandas as pd

ROOT = Path(__file__).resolve().parent
BEGIN, FINISH = pd.Timestamp("2026-12-01"), pd.Timestamp("2027-02-28")
THEMES = ["크리스마스·빛", "해맞이·송년", "전통·먹거리", "눈·얼음"]
SOURCE_URL = "https://www.data.go.kr/data/15013104/standard.do"
SIDO_NAMES = ["서울특별시", "부산광역시", "대구광역시", "인천광역시", "대전광역시", "울산광역시", "세종특별자치시", "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도", "전남광주통합특별시", "경상북도", "경상남도", "제주특별자치도"]
ALIASES = {"서울": "서울특별시", "부산": "부산광역시", "대구": "대구광역시", "인천": "인천광역시", "대전": "대전광역시", "울산": "울산광역시", "세종": "세종특별자치시", "경기": "경기도", "강원도": "강원특별자치도", "강원": "강원특별자치도", "충북": "충청북도", "충남": "충청남도", "전라북도": "전북특별자치도", "전북": "전북특별자치도", "전라남도": "전남광주통합특별시", "광주광역시": "전남광주통합특별시", "전남": "전남광주통합특별시", "광주": "전남광주통합특별시", "경북": "경상북도", "경남": "경상남도", "제주도": "제주특별자치도", "제주": "제주특별자치도"}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def classify_theme(row):
    text = f"{row['축제명']} {row['축제내용']}".lower()
    rules = [("해맞이·송년", ["송년", "해넘이", "해맞이", "타종", "신년", "해돋이"]),
             ("크리스마스·빛", ["크리스마스", "산타", "트리", "빛", "불꽃", "위시빌리지"]),
             ("눈·얼음", ["산천어", "얼음", "눈", "빙어", "송어"])]
    for theme, keywords in rules:
        if any(word in text for word in keywords):
            return theme
    return "전통·먹거리"


def infer_sido(row):
    # Empty strings as well as NaN need a fallback. Keep the 2026 merged
    # administrative name present in the supplied dataset; don't split it.
    for field in ["소재지도로명주소", "소재지지번주소", "제공기관명", "sido"]:
        value = str(row.get(field, "") or "").strip()
        if value:
            token = value.split()[0]
            if token == "서울시":
                token = "서울특별시"
            token = ALIASES.get(token, token)
            if token in SIDO_NAMES:
                return token
    return "지역 미상"


def event_id(row):
    content = "|".join(re.sub(r"\s+", "", str(row.get(c, ""))) for c in ["축제명", "축제시작일자", "축제종료일자", "개최장소"])
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:14]


def prepare(raw_path=None, output_dir=None):
    raw_path = Path(raw_path) if raw_path else ROOT / "data/source/festival_source.csv"
    output_dir = Path(output_dir) if output_dir else ROOT / "data"
    frame = pd.read_csv(raw_path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    required = {"축제명", "축제시작일자", "축제종료일자", "축제내용", "개최장소", "위도", "경도", "제공기관명"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Missing source columns: {required-set(frame.columns)}")
    for c in ["소재지도로명주소", "소재지지번주소", "주관기관명", "홈페이지주소", "데이터기준일자"]:
        if c not in frame:
            frame[c] = ""
    frame["start_date"] = pd.to_datetime(frame["축제시작일자"], errors="coerce")
    frame["end_date"] = pd.to_datetime(frame["축제종료일자"], errors="coerce")
    valid = frame.start_date.notna() & frame.end_date.notna() & frame.end_date.ge(frame.start_date)
    winter = frame[valid & frame.start_date.le(FINISH) & frame.end_date.ge(BEGIN)].copy()
    candidate_count = len(winter)
    # For this snapshot the sole same-name/date collision is Suseong Light
    # Festival, reported by both city and district. Prefer the district source.
    # Do not silently merge generic same-name events in different municipalities.
    duplicate_keys = ["축제명", "축제시작일자", "축제종료일자"]
    for _, group in winter[winter.duplicated(duplicate_keys, keep=False)].groupby(duplicate_keys):
        if group["축제명"].iloc[0] != "제8회 수성빛예술제":
            raise ValueError("Unreviewed same-name/date collision; inspect location before deduplicating.")
    winter["_district"] = ~winter["제공기관명"].isin(SIDO_NAMES)
    winter["_ref"] = pd.to_datetime(winter["데이터기준일자"], errors="coerce")
    winter = winter.sort_values(["_district", "_ref"], ascending=[False, False], kind="stable")
    duplicated = winter.duplicated(duplicate_keys)
    discarded = winter.loc[duplicated].copy()
    discarded["reason"] = "같은 축제명·기간 중복: 기초지자체 자료 우선"
    winter = winter.loc[~duplicated].copy()
    winter["duration_days"] = (winter.end_date-winter.start_date).dt.days+1
    too_long = winter.duration_days.gt(120)
    excluded = winter.loc[too_long].copy()
    excluded["reason"] = "등록기간 120일 초과: 분석 범위에서 제외"
    winter = winter.loc[~too_long].copy()
    winter["sido"] = winter.apply(infer_sido, axis=1)
    winter["theme"] = winter.apply(classify_theme, axis=1)
    for c in ["위도", "경도"]:
        winter[c] = pd.to_numeric(winter[c], errors="coerce")
    winter["has_coords"] = winter["위도"].between(33, 39.5) & winter["경도"].between(124, 132)
    winter["event_id"] = winter.apply(event_id, axis=1)
    if winter.event_id.duplicated().any():
        raise ValueError("Duplicate event identifiers")
    winter["duration_band"] = pd.cut(winter.duration_days, bins=[0, 3, 14, 120], labels=["단기 1–3일", "중기 4–14일", "장기 15일 이상"]).astype(str)
    winter["season_overlap_days"] = ((winter.end_date.clip(upper=FINISH)-winter.start_date.clip(lower=BEGIN)).dt.days+1).astype(int)
    winter["verification_note"] = ""
    winter["verification_url"] = ""
    paju = winter["축제명"].eq("2026년 제8회 운정호수공원 불꽃축제")
    winter.loc[paju, "verification_note"] = "불꽃쇼·본행사는 10/31. 겨울 선택기간에는 불빛정원 운영기간이 포함됨(10/31–12/31). 불꽃쇼가 매일 열리는 것이 아님."
    winter.loc[paju, "verification_url"] = "https://tour.paju.go.kr/user/link/cultural/BD_selectCulturalView.do?cultMstSn=967"
    cols = ["event_id", "축제명", "theme", "sido", "개최장소", "축제시작일자", "축제종료일자", "duration_days", "duration_band", "season_overlap_days", "축제내용", "주관기관명", "홈페이지주소", "소재지도로명주소", "소재지지번주소", "위도", "경도", "has_coords", "제공기관명", "데이터기준일자", "verification_note", "verification_url"]
    clean = winter[cols].sort_values(["축제시작일자", "축제명"], kind="stable").reset_index(drop=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    clean.to_csv(output_dir / "winter_festivals_clean.csv", index=False, encoding="utf-8-sig", lineterminator="\n")
    audit_cols = ["축제명", "축제시작일자", "축제종료일자", "개최장소", "제공기관명", "reason"]
    pd.concat([discarded, excluded], ignore_index=True)[audit_cols].to_csv(output_dir / "excluded_records.csv", index=False, encoding="utf-8-sig", lineterminator="\n")
    reference = ROOT / "data/source/user_winter_festivals.csv"
    comparison = None
    if reference.exists():
        provided = pd.read_csv(reference, encoding="utf-8-sig", dtype=str, keep_default_na=False)
        k = ["축제명", "축제시작일자", "축제종료일자"]
        comparison = {"rows": len(provided), "sha256": digest(reference), "same_event_keys": set(map(tuple, provided[k].values)) == set(map(tuple, clean[k].values)),
                      "same_theme_region_assignments": set(map(tuple, provided[k+["theme", "sido"]].values)) == set(map(tuple, clean[k+["theme", "sido"]].values))}
    report = {"source_url": SOURCE_URL, "snapshot_date": "2026-12-04", "verification_date": "2026-12-05", "source_file": raw_path.name, "source_sha256": digest(raw_path),
              "season_begin": str(BEGIN.date()), "season_end": str(FINISH.date()), "raw_rows": len(frame), "invalid_date_rows": int((~valid).sum()),
              "winter_overlap_rows": candidate_count, "duplicate_rows_removed": len(discarded), "over_120_days_removed": len(excluded), "final_rows": len(clean),
              "map_rows": int(clean.has_coords.sum()), "unmapped_rows": int((~clean.has_coords).sum()), "regions": int(clean.sido.nunique()),
              "theme_counts": clean.theme.value_counts().to_dict(), "provided_csv_comparison": comparison, "output_sha256": digest(output_dir / "winter_festivals_clean.csv"),
              "notes": ["등록기간 겹침은 매일 실제 개최·혼잡·방문객 수를 의미하지 않습니다.", "키워드 분류와 120일 상한은 이 대시보드의 분석 기준이며 공식 축제 분류가 아닙니다."]}
    (output_dir / "quality_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return clean, report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "data/source/festival_source.csv")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data")
    args = parser.parse_args()
    _, report = prepare(args.source, args.output_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2))
