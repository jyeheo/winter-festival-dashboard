"""Rebuild standard data, then merge a TourAPI snapshot with an explicit review trail."""
from __future__ import annotations

import argparse
from datetime import datetime
from difflib import SequenceMatcher
from getpass import getpass
from html.parser import HTMLParser
import html
import json
import math
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import urlparse

import pandas as pd

from collect_tourapi import CollectionError, SOURCE_URL, collect
from preprocess import BEGIN, FINISH, ROOT, THEMES, classify_theme, digest, event_id, infer_sido, prepare

REVIEW_COLUMNS = ["contentid", "title", "start", "end", "theme", "decision", "match_event_id", "reason"]


class TextAndLinks(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.links=[]
    def handle_starttag(self, tag, attrs):
        if tag in {"br", "p", "div", "li"}:
            self.parts.append(" ")
        for key,value in attrs:
            if tag == "a" and key == "href" and value:
                parsed=urlparse(value)
                if parsed.scheme in {"https", "http"} and parsed.netloc:
                    self.links.append(value)
    def handle_data(self, data):
        self.parts.append(data)


def plain_text(value):
    parser=TextAndLinks(); parser.feed(str(value or ""))
    return re.sub(r"\s+", " ", html.unescape("".join(parser.parts))).strip()


def homepage_url(value):
    parser=TextAndLinks(); parser.feed(str(value or ""))
    if parser.links:
        return parser.links[0]
    match=re.search(r"https?://[^\s<>\"']+", html.unescape(str(value or "")))
    value=match.group(0) if match else ""
    parsed=urlparse(value)
    return value if parsed.scheme in {"http","https"} and parsed.netloc else ""


def normalized_title(title):
    title = re.sub(r"20\d{2}(?:년)?|제\s*\d+\s*회", "", str(title))
    return re.sub(r"[^가-힣a-z0-9]", "", title.lower())


def distance(a, b):
    try:
        lat1, lon1, lat2, lon2 = map(float, (a["위도"], a["경도"], b["위도"], b["경도"]))
        if not all(math.isfinite(x) for x in (lat1, lon1, lat2, lon2)):
            return math.inf
        x = math.sin(math.radians(lat2-lat1)/2)**2 + math.cos(math.radians(lat1))*math.cos(math.radians(lat2))*math.sin(math.radians(lon2-lon1)/2)**2
        return 6371 * 2 * math.asin(math.sqrt(min(1, x)))
    except (TypeError, ValueError):
        return math.inf


def same_place(a, b):
    if distance(a, b) <= 5:
        return True
    left, right = str(a["소재지도로명주소"]).split(), str(b["소재지도로명주소"]).split()
    return len(left) >= 2 and len(right) >= 2 and a["sido"] == b["sido"] and left[1] == right[1]


def convert(item, collected_at):
    description=" ".join(plain_text(item.get(k,"")) for k in ["overview","_program"] if item.get(k))
    row = {"축제명": str(item.get("title", "")).strip(), "개최장소": plain_text(item.get("_eventplace") or item.get("addr2", "") or item.get("addr1", "")),
           "축제내용": description or "TourAPI 행사 목록에 상세 프로그램 미포함. 공식 행사 페이지 확인 필요.",
           "소재지도로명주소": str(item.get("addr1", "")), "소재지지번주소": "", "주관기관명": plain_text(item.get("_organizer","")),
           "제공기관명": "한국관광공사 TourAPI", "홈페이지주소": homepage_url(item.get("homepage","")), "위도": item.get("mapy", ""), "경도": item.get("mapx", ""),
           "데이터기준일자": str(item.get("modifiedtime", ""))[:8], "verification_note": "TourAPI 행사 목록 기준. 실제 운영일·프로그램은 방문 전 확인 필요.",
           "verification_url": "", "source_names": "TourAPI", "tourapi_contentids": str(item.get("contentid", "")), "source_collected_at": collected_at}
    contentid = row["tourapi_contentids"]
    if contentid.isdecimal():
        # contentid is NOT VisitKorea's UUID cotid. Keep the valid API-source page.
        row["verification_url"] = SOURCE_URL
    if item.get("_playtime"):
        row["verification_note"] += " 등록 운영시간: " + plain_text(item["_playtime"])
    reference_date=pd.to_datetime(str(item.get("modifiedtime", ""))[:8],format="%Y%m%d",errors="coerce")
    row["데이터기준일자"]=str(reference_date.date()) if pd.notna(reference_date) else ""
    for target, field in [("축제시작일자", "eventstartdate"), ("축제종료일자", "eventenddate")]:
        date = pd.to_datetime(str(item.get(field, "")), format="%Y%m%d", errors="coerce")
        if pd.isna(date):
            return None, "날짜 누락·형식 오류"
        row[target] = str(date.date())
    start, end = pd.Timestamp(row["축제시작일자"]), pd.Timestamp(row["축제종료일자"])
    duration = (end-start).days+1
    if not row["축제명"] or not contentid:
        return None, "이름 또는 contentid 누락"
    if duration <= 0 or duration > 120:
        return None, "등록기간 오류 또는 120일 초과"
    if start > FINISH or end < BEGIN:
        return None, "12~2월과 겹치지 않음"
    row.update(duration_days=duration, duration_band="단기 1–3일" if duration <= 3 else "중기 4–14일" if duration <= 14 else "장기 15일 이상",
               season_overlap_days=(min(end, FINISH)-max(start, BEGIN)).days+1)
    row["sido"] = infer_sido(row)
    row["theme"] = classify_theme(row)
    if row["theme"] == "전통·먹거리":
        text = row["축제명"] + " " + row["축제내용"]
        if any(w in text for w in ["성탄", "윈터페스타", "일루미네이션", "불빛"]):
            row["theme"] = "크리스마스·빛"
        elif any(w in text for w in ["눈꽃", "썰매", "스키"]):
            row["theme"] = "눈·얼음"
    for c in ["위도", "경도"]:
        row[c] = pd.to_numeric(row[c], errors="coerce")
    row["has_coords"] = bool(33 <= row["위도"] <= 39.5 and 124 <= row["경도"] <= 132)
    row["event_id"] = event_id(row)
    return row, ""


def winter_relevant(row):
    text = row["축제명"] + " " + row["축제내용"]
    words = ["겨울", "크리스마스", "성탄", "산타", "트리축제", "트리 축제", "빛축제", "빛 축제", "불빛", "일루미네이션", "윈터", "눈꽃", "얼음", "빙어", "송어", "산천어", "눈축제", "눈 축제", "썰매", "해맞이", "해돋이", "해넘이", "송년", "타종", "신년", "정월", "대보름", "달집", "곶감"]
    return any(word in text for word in words)


def theme_needs_review(row):
    return row["theme"] == "전통·먹거리" and not any(w in row["축제명"] for w in ["정월", "대보름", "달집", "곶감", "대게", "먹거리"])


def merge_snapshot(base, base_report, snapshot, snapshot_path, output_dir, decisions_path=None, details_path=None, coordinates_path=None):
    records = base.to_dict("records")
    for row in records:
        row.update(source_names="전국문화축제표준데이터", tourapi_contentids="", source_collected_at=base_report["snapshot_date"],fee="",performance="",booth_map="",operating_hours="",overview="")
    decisions = {}
    if decisions_path and Path(decisions_path).exists():
        for r in pd.read_csv(decisions_path, dtype=str, keep_default_na=False).to_dict("records"):
            if r["contentid"] in decisions:
                raise ValueError("검토 파일에 중복 contentid가 있습니다.")
            if r["decision"] not in {"", "include", "exclude", "merge"}:
                raise ValueError("decision은 include/exclude/merge 또는 빈칸이어야 합니다.")
            if r.get("theme", "") and r["theme"] not in THEMES:
                raise ValueError("theme은 앱에 있는 네 테마 중 하나여야 합니다.")
            if r.get("schedule_source", "") not in {"", "standard", "tourapi"}:
                raise ValueError("schedule_source는 standard 또는 tourapi여야 합니다.")
            decisions[r["contentid"]] = r
    audit, pending, seen = [], [], set()
    added = matched = 0
    items = snapshot.get("items")
    if not isinstance(items, list):
        raise ValueError("TourAPI 스냅샷 items가 목록이 아닙니다.")
    details={}
    if details_path:
        detail_payload=json.loads(Path(details_path).read_text(encoding="utf-8"))
        if detail_payload.get("metadata",{}).get("list_snapshot_sha256") != digest(snapshot_path):
            raise ValueError("상세정보와 행사 목록 스냅샷 해시가 일치하지 않습니다.")
        details={str(r["contentid"]):r for r in detail_payload["items"]}
    for original in items:
        item=dict(original)
        detail=details.get(str(item.get("contentid","")),{})
        common,intro=detail.get("common",{}),detail.get("intro",{})
        item.update({k:common[k] for k in ["overview","homepage"] if common.get(k)})
        item.update({"_eventplace":intro.get("eventplace",""), "_organizer":intro.get("sponsor2") or intro.get("sponsor1",""),
                     "_program":intro.get("program",""), "_playtime":intro.get("playtime","")})
        row, reason = convert(item, snapshot.get("metadata", {}).get("collected_at", "미상"))
        if row is not None:
            row.update(fee=plain_text(intro.get("usetimefestival", "")),performance=plain_text(intro.get("program", "")),booth_map="",operating_hours=plain_text(intro.get("playtime", "")),overview=plain_text(common.get("overview", "")))
        review = {"contentid": str(item.get("contentid", "")), "title": str(item.get("title", "")),
                  "start": str(item.get("eventstartdate", "")), "end": str(item.get("eventenddate", "")), "theme": row["theme"] if row else "", "decision": "", "match_event_id": "", "reason": reason}
        if row is None:
            audit.append({**review, "decision": "exclude"})
            continue
        if review["contentid"] in seen:
            audit.append({**review, "decision": "exclude", "reason": "동일 contentid 반복"})
            continue
        seen.add(review["contentid"])
        decision = decisions.get(review["contentid"], {})
        action = decision.get("decision", "")
        if decision.get("theme") and action == "include":
            row["theme"] = decision["theme"]
            review["theme"] = row["theme"]
        if action == "exclude":
            audit.append({**review, "decision": action, "reason": decision.get("reason", "수동 제외")})
            continue
        candidates = []
        for old in records:
            overlap = old["축제시작일자"] <= row["축제종료일자"] and old["축제종료일자"] >= row["축제시작일자"]
            a, b = normalized_title(old["축제명"]), normalized_title(row["축제명"])
            similarity = SequenceMatcher(None, a, b).ratio()
            if overlap and (a == b or (same_place(old, row) and (similarity >= .65 or (min(len(a), len(b)) >= 4 and (a in b or b in a))))):
                candidates.append(old)
        exact = [old for old in candidates if normalized_title(old["축제명"]) == normalized_title(row["축제명"])
                 and same_place(old, row) and old["축제시작일자"] == row["축제시작일자"] and old["축제종료일자"] == row["축제종료일자"]]
        target = None
        if action == "merge":
            target = next((r for r in records if r["event_id"] == decision.get("match_event_id")), None)
            if target is None:
                raise ValueError("검토 파일의 merge 대상 event_id가 없습니다.")
        elif action != "include" and len(exact) == 1:
            target = exact[0]
        elif action != "include" and (candidates or not winter_relevant(row) or theme_needs_review(row) or row["sido"] == "지역 미상"):
            review["match_event_id"] = "|".join(r["event_id"] for r in candidates)
            review["reason"] = "유사 행사·일정 차이 검토" if candidates else "겨울 테마·지역 수동 검토 필요"
            pending.append(review)
            audit.append({**review, "decision": "pending"})
            continue
        if target is not None:
            target["source_names"] = " | ".join(dict.fromkeys(target["source_names"].split(" | ")+["TourAPI"]))
            target["tourapi_contentids"] = "|".join(filter(None, [target["tourapi_contentids"], row["tourapi_contentids"]]))
            for field in ["홈페이지주소", "주관기관명", "fee", "performance", "operating_hours", "overview"]:
                if not target[field] and row[field]:
                    target[field]=row[field]
            if action == "merge" and decision.get("schedule_source") == "tourapi":
                if not homepage_url(decision.get("verification_url", "")):
                    raise ValueError("일정을 TourAPI로 수정하려면 확인 근거 URL이 필요합니다.")
                previous = target["축제시작일자"] + "–" + target["축제종료일자"]
                for field in ["축제시작일자", "축제종료일자", "duration_days", "duration_band", "season_overlap_days"]:
                    target[field] = row[field]
                target["verification_note"] += f" 표준자료 일정({previous})과 상충하여 주최측 확인 후 TourAPI 일정 채택."
            if decision.get("verification_note"):
                target["verification_note"] += " " + plain_text(decision["verification_note"])
            if homepage_url(decision.get("verification_url", "")):
                target["verification_url"] = homepage_url(decision["verification_url"])
            if not target["has_coords"] and row["has_coords"]:
                for c in ["위도", "경도", "has_coords"]:
                    target[c] = row[c]
                target["verification_note"] += " TourAPI 좌표로 보완."
            matched += 1
            schedule_note = "주최측 확인 후 TourAPI 기간 채택. " if decision.get("schedule_source") == "tourapi" else "기존 기간 유지. "
            audit.append({**review, "theme":target["theme"], "decision": "merge", "match_event_id": target["event_id"], "reason": ("수동 병합: " + schedule_note + decision.get("reason", "")) if action == "merge" else "정규화 이름·기간·지역 일치"})
        else:
            if row["event_id"] in {r["event_id"] for r in records}:
                raise ValueError("event_id 충돌: 검토 파일에서 merge 또는 exclude를 지정하세요.")
            if decision.get("verification_note"):
                row["verification_note"] += " " + plain_text(decision["verification_note"])
            if homepage_url(decision.get("verification_url", "")):
                row["verification_url"] = homepage_url(decision["verification_url"])
            records.append(row)
            added += 1
            audit.append({**review, "decision": "include", "reason": ("수동 포함. " + decision.get("reason", "")) if action == "include" else "겨울 키워드·기간 조건 충족"})
    clean = pd.DataFrame(records).sort_values(["축제시작일자", "축제명"], kind="stable").reset_index(drop=True)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    coordinate_report=None
    if coordinates_path:
        from coordinates import apply_coordinate_overrides
        clean,coordinate_report=apply_coordinate_overrides(clean,coordinates_path,output_dir)
    clean.to_csv(output_dir / "winter_festivals_clean.csv", index=False, encoding="utf-8-sig", lineterminator="\n")
    pd.DataFrame(audit, columns=REVIEW_COLUMNS).to_csv(output_dir / "tourapi_audit.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(pending, columns=REVIEW_COLUMNS).to_csv(output_dir / "tourapi_review.csv", index=False, encoding="utf-8-sig")
    report = {**base_report, "base_standard_report": base_report, "tourapi": {
        "source_url": SOURCE_URL, "snapshot_file": Path(snapshot_path).name, "snapshot_sha256": digest(snapshot_path),
        "collected_at": snapshot.get("metadata", {}).get("collected_at", "미상"), "raw_rows": len(items),
        "added_rows": added, "matched_records": matched, "pending_rows": len(pending),
        "manually_reviewed_rows": sum(bool(r.get("decision")) for r in decisions.values()),
        "audit_decision_counts":pd.Series([r["decision"] for r in audit]).value_counts().to_dict(),
        "decisions_sha256": digest(decisions_path) if decisions_path and Path(decisions_path).exists() else None,
        "details_file": Path(details_path).name if details_path else None,
        "details_sha256": digest(details_path) if details_path else None},
        "final_rows": len(clean), "map_rows": int(clean.has_coords.sum()), "unmapped_rows": int((~clean.has_coords).sum()),
        "regions": int(clean.sido.nunique()), "theme_counts": clean.theme.value_counts().to_dict(),
        "output_sha256": digest(output_dir / "winter_festivals_clean.csv")}
    if coordinate_report:
        report["coordinate_completion"]=coordinate_report
    (output_dir / "quality_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return clean, report


def expand(snapshot_path=None, decisions_path=None, service_key=None, details_path=None, coordinates_path=None):
    snapshot_path = Path(snapshot_path or ROOT / "data/source/tourapi_festivals.json")
    if service_key is not None:
        collect(service_key, snapshot_path)
        from enrich_tourapi import collect_details
        collect_details(service_key, snapshot_path)
    if details_path is None and snapshot_path.with_name("tourapi_details.json").exists():
        details_path=snapshot_path.with_name("tourapi_details.json")
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    if coordinates_path is None and (ROOT/"data/coordinate_overrides.csv").exists():
        coordinates_path=ROOT/"data/coordinate_overrides.csv"
    with TemporaryDirectory(prefix="winter-merge-") as temporary:
        stage = Path(temporary)
        base, report = prepare(output_dir=stage)
        _, report = merge_snapshot(base, report, snapshot, snapshot_path, stage, decisions_path, details_path, coordinates_path)
        backup = ROOT / "data/backups" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup.mkdir(parents=True)
        files = [p for p in stage.iterdir() if p.is_file()]
        for p in files:
            current = ROOT / "data" / p.name
            if current.exists():
                shutil.copy2(current, backup / p.name)
        try:
            for p in files:
                shutil.copy2(p, ROOT / "data" / p.name)
        except OSError:
            for p in files:
                previous = backup / p.name
                current = ROOT / "data" / p.name
                if previous.exists():
                    shutil.copy2(previous, current)
                else:
                    current.unlink(missing_ok=True)
            raise
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, help="Use an already collected snapshot; no key/network needed")
    parser.add_argument("--decisions", type=Path, help="Reviewed CSV: decision=include/exclude/merge")
    parser.add_argument("--details", type=Path, help="Matching common/intro details snapshot; defaults to sibling tourapi_details.json")
    parser.add_argument("--coordinates",type=Path,help="Reviewed representative coordinates; defaults to data/coordinate_overrides.csv when present")
    args = parser.parse_args()
    try:
        result = expand(args.snapshot, args.decisions, None if args.snapshot else getpass("TourAPI service key (hidden input): "), args.details, args.coordinates)
        t = result["tourapi"]
        print(f"표준자료 {result['base_standard_report']['final_rows']}건 → {result['final_rows']}건. 신규 {t['added_rows']}건, 중복 병합 {t['matched_records']}건, 검토 대기 {t['pending_rows']}건.")
        print("검토 대기는 통계에 포함하지 않습니다. data/tourapi_review.csv를 확인하세요. 앱을 재시작하면 반영됩니다.")
    except (CollectionError, ValueError, OSError, KeyboardInterrupt, EOFError) as error:
        if isinstance(error, CollectionError):
            print(error)
        else:
            print("수집·병합이 완료되지 않았습니다. 스냅샷·검토 파일을 확인하세요. 기존 분석 CSV는 보존됩니다.")
        raise SystemExit(1) from None
