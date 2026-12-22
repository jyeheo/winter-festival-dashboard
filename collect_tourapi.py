"""Collect a credential-free snapshot; the service key stays in process memory."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from getpass import getpass
import hashlib
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
ENDPOINT = "https://apis.data.go.kr/B551011/KorService2/searchFestival2"
SOURCE_URL = "https://www.data.go.kr/data/15101578/openapi.do"


class CollectionError(RuntimeError):
    pass


def request_page(params, endpoint=ENDPOINT):
    # Never print the URL or original network exception: both can contain the key.
    allowed = {ENDPOINT, ENDPOINT.replace("searchFestival2", "detailCommon2"), ENDPOINT.replace("searchFestival2", "detailIntro2")}
    if endpoint not in allowed:
        raise CollectionError("허용된 한국관광공사 API 주소가 아닙니다.")
    url = endpoint + "?" + urlencode(params)
    for attempt in range(3):
        try:
            with urlopen(url, timeout=40) as response:
                body = response.read()
            return json.loads(body.decode("utf-8-sig"))
        except HTTPError as error:
            if error.code in {429, 500, 502, 503, 504} and attempt < 2:
                time.sleep(attempt + 1)
                continue
            raise CollectionError(f"TourAPI HTTP {error.code}. 인증키·활용승인·호출한도를 확인하세요.") from None
        except (URLError, TimeoutError, OSError):
            if attempt < 2:
                time.sleep(attempt + 1)
                continue
            raise CollectionError("TourAPI 연결 실패. 인터넷 연결과 서비스 상태를 확인하세요.") from None
        except (ValueError, UnicodeError):
            raise CollectionError("JSON 응답이 아닙니다. 인증키·활용승인 상태를 확인하세요.") from None


def unpack_page(payload):
    try:
        response = payload["response"]
        code = str(response["header"]["resultCode"])
        if code not in {"0000", "00"}:
            # Only the numeric code, never an untrusted server message that may echo inputs.
            safe_code = code if code.isdecimal() else "오류"
            raise CollectionError(f"TourAPI 응답 코드 {safe_code}. 인증키·활용승인 상태를 확인하세요.")
        body = response["body"]
        total = int(body["totalCount"])
        container = body.get("items") or {}
        items = container.get("item", []) if isinstance(container, dict) else []
        if isinstance(items, dict):
            items = [items]
        if total < 0 or not isinstance(items, list) or any(not isinstance(x, dict) for x in items):
            raise ValueError
        return items, total
    except (KeyError, TypeError, ValueError):
        raise CollectionError("TourAPI 응답 구조가 예상과 다릅니다. 원본을 덮어쓰지 않았습니다.") from None


def collect(service_key, output=None, fetch_page=request_page):
    key = unquote(service_key.strip())  # Accept either Encoding or Decoding key, encode once.
    if not key:
        raise CollectionError("인증키가 비어 있습니다.")
    # 120-day maximum implies an eligible winter-overlap event starts no earlier
    # than Aug 4. Query the full year to avoid guessing the API's boundary semantics.
    public = {"MobileOS": "ETC", "MobileApp": "WinterFestivalDash", "_type": "json",
              "arrange": "A", "eventStartDate": "20260101", "eventEndDate": "20270228",
              "numOfRows": 100}
    records, expected, signatures = [], None, set()
    for page in range(1, 501):
        items, total = unpack_page(fetch_page({**public, "pageNo": page, "serviceKey": key}))
        if expected is None:
            expected = total
        elif total != expected:
            raise CollectionError("수집 중 전체 건수가 변경됐습니다. 잠시 후 재수집하세요.")
        signature = json.dumps(items, ensure_ascii=False, sort_keys=True)
        if not items and len(records) < total:
            raise CollectionError("일부 페이지가 비어 있어 불완전한 수집을 중단했습니다.")
        if items and signature in signatures:
            raise CollectionError("같은 페이지가 반복돼 수집을 중단했습니다.")
        signatures.add(signature)
        records.extend(items)
        if len(records) >= total:
            if len(records) != total:
                raise CollectionError("응답 건수가 전체 건수와 일치하지 않습니다.")
            break
    else:
        raise CollectionError("페이지 안전 한도를 초과했습니다. 조회 범위를 점검하세요.")
    # An allowlist prevents accidental persistence of request credentials or echoed fields.
    fields = {"contentid", "title", "eventstartdate", "eventenddate", "addr1", "addr2",
              "mapx", "mapy", "modifiedtime", "cat1", "cat2", "cat3", "tel", "overview"}
    snapshot = {"metadata": {"source_url": SOURCE_URL, "endpoint": ENDPOINT,
                "collected_at": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
                "query": public, "pages": page, "total_count": len(records)},
                "items": [{k: v for k, v in item.items() if k in fields} for item in records]}
    text = json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    if key in text or service_key.strip() in text:
        raise CollectionError("응답 내 인증키가 감지돼 저장을 중단했습니다.")
    output = Path(output or ROOT / "data/source/tourapi_festivals.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding="utf-8")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(".sha256").write_text(digest + "\n", encoding="ascii")
    return snapshot


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = collect(getpass("TourAPI service key (hidden input): "), args.output)
        print(f"수집 완료: {len(result['items'])}건. 인증키는 저장하지 않았습니다.")
    except (CollectionError, KeyboardInterrupt, EOFError) as error:
        print(str(error) if isinstance(error, CollectionError) else "수집을 취소했습니다.")
        raise SystemExit(1) from None
