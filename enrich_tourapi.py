"""Collect festival descriptions and organisers into a separate credential-free snapshot."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from getpass import getpass
import hashlib
import json
from pathlib import Path
from urllib.parse import unquote

import pandas as pd

from collect_tourapi import CollectionError, ENDPOINT, ROOT, SOURCE_URL, request_page, unpack_page


def collect_details(key, snapshot_path, output=None, fetch_page=request_page):
    key = unquote(key.strip())
    if not key:
        raise CollectionError("인증키가 비어 있습니다.")
    snapshot_path = Path(snapshot_path)
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    begin, finish = pd.Timestamp("2026-12-01"), pd.Timestamp("2027-02-28")
    candidates = []
    for item in snapshot["items"]:
        start = pd.to_datetime(str(item.get("eventstartdate", "")), format="%Y%m%d", errors="coerce")
        end = pd.to_datetime(str(item.get("eventenddate", "")), format="%Y%m%d", errors="coerce")
        if pd.notna(start) and pd.notna(end) and 1 <= (end-start).days+1 <= 120 and start <= finish and end >= begin:
            candidates.append(str(item["contentid"]))
    candidates = list(dict.fromkeys(candidates))
    common_fields = {"contentid", "title", "homepage", "overview", "addr1", "addr2", "mapx", "mapy", "modifiedtime", "tel", "telname"}
    intro_fields = {"contentid", "eventplace", "sponsor1", "sponsor2", "sponsor1tel", "eventstartdate", "eventenddate", "playtime", "program", "usetimefestival", "subevent"}
    def fetch(contentid):
        record = {"contentid": contentid}
        errors = []
        for operation, fields, name in [("detailCommon2", common_fields, "common"), ("detailIntro2", intro_fields, "intro")]:
            params = {"MobileOS":"ETC", "MobileApp":"WinterFestivalDash", "_type":"json", "contentId":contentid, "serviceKey":key, "numOfRows":10, "pageNo":1}
            if operation == "detailIntro2":
                params["contentTypeId"] = 15
            try:
                items, _ = unpack_page(fetch_page(params, endpoint=ENDPOINT.replace("searchFestival2", operation)))
                record[name] = {k:v for k,v in (items[0] if items else {}).items() if k in fields}
            except CollectionError:
                record[name] = {}
                errors.append(name)
        if errors:
            record["failed_operations"] = errors
        return record
    with ThreadPoolExecutor(max_workers=4) as executor:
        records = list(executor.map(fetch, candidates))
    if candidates and not any(r.get("common") or r.get("intro") for r in records):
        raise CollectionError("상세정보를 수집하지 못했습니다. 기존 상세 스냅샷은 보존합니다.")
    payload = {"metadata": {"source_url":SOURCE_URL, "collected_at":datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
                            "list_snapshot_sha256":hashlib.sha256(snapshot_path.read_bytes()).hexdigest(),
                            "operations":["detailCommon2","detailIntro2"], "candidates":len(candidates),
                            "failed_operations":sum(len(r.get("failed_operations",[])) for r in records)}, "items":records}
    text = json.dumps(payload, ensure_ascii=False, indent=2)+"\n"
    if key in text:
        raise CollectionError("응답 내 인증키 감지: 저장을 중단했습니다.")
    output = Path(output or snapshot_path.with_name("tourapi_details.json"))
    output.write_text(text, encoding="utf-8")
    output.with_suffix(".sha256").write_text(hashlib.sha256(output.read_bytes()).hexdigest()+"\n", encoding="ascii")
    return payload


if __name__ == "__main__":
    try:
        result = collect_details(getpass("TourAPI service key (hidden input): "), ROOT/"data/source/tourapi_festivals.json")
        print(f"상세정보 수집: {len(result['items'])}개 행사, 실패 작업 {result['metadata']['failed_operations']}개. 인증키는 저장하지 않았습니다.")
    except (CollectionError, ValueError, OSError, EOFError, KeyboardInterrupt) as error:
        print(str(error) if isinstance(error, CollectionError) else "상세정보 수집을 완료하지 못했습니다.")
        raise SystemExit(1) from None
