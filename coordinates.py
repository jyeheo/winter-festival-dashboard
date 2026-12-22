"""Apply reviewed representative coordinates without changing the original snapshots."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

import pandas as pd

from preprocess import digest


def apply_coordinate_overrides(data, overrides_path, output_dir):
    result=data.copy()
    result["original_latitude"]=result["위도"]
    result["original_longitude"]=result["경도"]
    result["coordinate_origin"]="원본 제공"
    result.loc[~result.has_coords,"coordinate_origin"]="좌표 없음"
    for field in ["coordinate_source_name","coordinate_source_url","coordinate_checked_on","coordinate_note"]:
        result[field]=""
    path=Path(overrides_path)
    overrides=pd.read_csv(path,dtype=str,keep_default_na=False)
    required={"event_id","축제명","latitude","longitude","source_name","source_url","checked_on","note"}
    if not required.issubset(overrides.columns) or overrides.event_id.duplicated().any():
        raise ValueError("좌표 보완 파일에 필수 열 누락 또는 중복 event_id가 있습니다.")
    audit=[]
    for record in overrides.to_dict("records"):
        matched=result.index[result.event_id.eq(record["event_id"])]
        if len(matched)!=1 or result.loc[matched[0],"축제명"]!=record["축제명"]:
            raise ValueError("좌표 보완 파일의 행사 ID·이름을 원자료와 대조하세요.")
        index=matched[0]
        parsed=urlparse(record["source_url"])
        lat,lon=pd.to_numeric(record["latitude"],errors="coerce"),pd.to_numeric(record["longitude"],errors="coerce")
        checked=pd.to_datetime(record["checked_on"],format="%Y-%m-%d",errors="coerce")
        if not (33<=lat<=39.5 and 124<=lon<=132) or parsed.scheme not in {"http","https"} or not parsed.netloc or pd.isna(checked) or not record["note"] or not record["source_name"]:
            raise ValueError("좌표 범위·출처·확인일·대표 지점 설명을 확인하세요.")
        already_valid=bool(result.loc[index,"has_coords"])
        audit.append({"event_id":record["event_id"],"축제명":record["축제명"],
                      "original_latitude":result.loc[index,"위도"],"original_longitude":result.loc[index,"경도"],
                      "representative_latitude":lat,"representative_longitude":lon,
                      "action":"원본 좌표 유지" if already_valid else "보완 대표 좌표 적용",
                      "source_name":record["source_name"],"source_url":record["source_url"],"checked_on":record["checked_on"],"note":record["note"]})
        if already_valid:
            continue
        result.loc[index,["위도","경도"]]=[lat,lon]
        result.loc[index,"has_coords"]=True
        result.loc[index,"coordinate_origin"]="보완 대표 좌표"
        for target,source in [("coordinate_source_name","source_name"),("coordinate_source_url","source_url"),("coordinate_checked_on","checked_on"),("coordinate_note","note")]:
            result.loc[index,target]=record[source]
    columns=["event_id","축제명","original_latitude","original_longitude","representative_latitude","representative_longitude","action","source_name","source_url","checked_on","note"]
    audit_frame=pd.DataFrame(audit,columns=columns)
    audit_frame.to_csv(Path(output_dir)/"coordinate_audit.csv",index=False,encoding="utf-8-sig",lineterminator="\n")
    evidence=path.parent/"source/coordinate_evidence.json"
    return result,{"overrides_file":path.name,"overrides_sha256":digest(path),"reviewed_rows":len(overrides),
                   "evidence_file":evidence.name if evidence.exists() else None,"evidence_sha256":digest(evidence) if evidence.exists() else None,
                   "applied_rows":int(audit_frame.action.eq("보완 대표 좌표 적용").sum()),
                   "kept_original_rows":int(audit_frame.action.eq("원본 좌표 유지").sum()),
                   "meaning":"공공자료의 관광지·공원·광장 주변 시설 대표 지점이며 무대·출입구의 정확한 좌표가 아님"}
