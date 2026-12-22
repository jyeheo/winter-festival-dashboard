"""팝업 카드 지도: 시·도를 종이 조각으로 오려 바닥 면에 눕혀 두고, 고른 지역은 세워 보여 준다.

경계는 실제 행정 경계를 단순화한 개략 모양(꼭짓점 수십 개)이다. 거리나 면적을 재는 지도가 아니며,
정확한 위치는 축제 상세의 외부 지도 링크로 확인한다. 같은 경계는 같은 꼭짓점을 공유해 조각끼리 맞물린다.
"""
from __future__ import annotations

import base64

from dash import html

from analysis import COLORS

# ── 시안(region_mock3) 그대로의 개략 조각 ───────────────────────────
# 좌표는 포스터 무대(1300×830px) 위 픽셀. 시안은 (155,438)에서 세로를 .56배로 눌러 그렸다.
OY = 40                       # 뒷장을 40px 높여 바닥 면도 그만큼 내려간다
K, CX, TOP = 1.32, 357, 478   # 시안보다 지도를 1.32배 키운다(가운데 x=357, 접힘선 아래 y=478 기준)


def _big(x, y):
    return CX + (x - CX) * K, TOP + (y - TOP) * K


def _mock(*pts):
    return [_big(155 + x, TOP + y * .56) for x, y in zip(pts[::2], pts[1::2])]


def _ellipse(cx, cy, rx, ry, n=18):
    import math
    return [_big(155 + cx + rx * math.cos(2 * math.pi * i / n), TOP + (cy + ry * math.sin(2 * math.pi * i / n)) * .56) for i in range(n)]


# (조각 이름, 포함 시·도, 다각형, 이름 글자 기준선 위치, 바탕색, 종류)
REGIONS = [
    ("서울·경기·인천", ["서울특별시", "경기도", "인천광역시"], _mock(95, 40, 175, 30, 195, 95, 185, 150, 120, 165, 85, 130, 100, 95), (295, 494), "#fdfcf8", "land"),
    ("강원", ["강원특별자치도"], _mock(175, 30, 235, 10, 275, 70, 300, 150, 250, 170, 195, 150, 195, 95), (398, 498), "#fdfcf8", "land"),
    ("충북", ["충청북도"], _mock(185, 150, 250, 170, 240, 215, 205, 240, 180, 205), (369, 546), "#f6f2e9", "land"),
    ("충남·대전", ["충청남도", "대전광역시", "세종특별자치시"], _mock(85, 165, 120, 165, 185, 150, 180, 205, 205, 240, 160, 255, 110, 250, 80, 215), (283, 557), "#faf7f0", "land"),
    ("경북·대구", ["경상북도", "대구광역시"], _mock(250, 170, 300, 150, 320, 230, 315, 300, 265, 310, 225, 280, 205, 240, 240, 215), (427, 573), "#fdfcf8", "land"),
    ("전북", ["전북특별자치도"], _mock(80, 255, 110, 250, 160, 255, 205, 240, 200, 300, 150, 310, 85, 300), (295, 597), "#f6f2e9", "land"),
    ("전남·광주", ["전남광주통합특별시"], _mock(85, 300, 150, 310, 200, 300, 195, 330, 215, 370, 170, 400, 120, 410, 70, 380, 60, 330), (285, 640), "#fdfcf8", "land"),
    ("경남·부산·울산", ["경상남도", "부산광역시", "울산광역시"], _mock(205, 240, 225, 280, 265, 310, 315, 300, 310, 345, 270, 375, 215, 370, 195, 330, 200, 300), (407, 628), "#fdfcf8", "land"),
    ("제주", ["제주특별자치도"], _ellipse(130, 458, 42, 16), (285, 699), "#f6f2e9", "land small"),
]
MEMBERS = {name: members for name, members, *_ in REGIONS}
SHORT = {"서울특별시": "서울", "경기도": "경기", "인천광역시": "인천", "강원특별자치도": "강원", "충청북도": "충북", "충청남도": "충남",
         "대전광역시": "대전", "세종특별자치시": "세종", "전북특별자치도": "전북", "전남광주통합특별시": "전남·광주", "경상북도": "경북",
         "대구광역시": "대구", "경상남도": "경남", "부산광역시": "부산", "울산광역시": "울산", "제주특별자치도": "제주"}
# 축제 카드 테마 배지의 아이콘(style.css의 .ti-* 가 흰 아이콘을 그린다)
THEME_ICON = {"크리스마스·빛": "ti-star", "해맞이·송년": "ti-sun", "전통·먹거리": "ti-bowl", "눈·얼음": "ti-snow"}
FULL = {"강원": "강원특별자치도", "충북": "충청북도", "전북": "전북특별자치도", "제주": "제주특별자치도"}

STAND = 1.7   # 고른 조각이 바닥 접힘선을 딛고 일어서며 늘어나는 세로 배율(시안의 강원)
GAP = 1.5     # 조각 사이 흰 오림 틈(시안의 흰 테두리 3px의 절반)


def _shrink(points, gap):
    import math
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    out = []
    for x, y in points:
        t = min(.5, gap / max(1e-6, math.hypot(cx - x, cy - y)))
        out.append((x + (cx - x) * t, y + (cy - y) * t))
    return out


def clip(points):
    return "polygon(" + ",".join(f"{x:.1f}px {y:.1f}px" for x, y in points) + ")"


def piece_geometry():
    out = {}
    for name, _, pts, label, fill, kind in REGIONS:
        bottom = max(y for _, y in pts)
        top = min(y for _, y in pts)
        tx, ty = min(pts, key=lambda p: p[1])
        out[name] = {"points": pts, "clip": clip(_shrink(pts, GAP)), "bottom": bottom, "top": top, "label": label, "fill": fill, "kind": kind,
                     # 일어선 조각의 꼭대기: 썰매가 올라앉는 자리
                     "anchor": (tx, bottom - (bottom - ty) * STAND)}
    return out


GEOMETRY = piece_geometry()
ORDER = sorted(GEOMETRY, key=lambda s: GEOMETRY[s]["bottom"])


def region_pieces(available):
    """정적 레이아웃: 지도 조각 버튼(조각 하나 = 도 + 그 안의 광역시). 상태(선택·건수)는 콜백이 className과 라벨만 바꾼다."""
    pieces = []
    for name in ORDER:
        g = GEOMETRY[name]
        lx, ly = _big(g["label"][0], g["label"][1] + OY)
        usable = any(m in available for m in MEMBERS[name])
        style = {"--clip": g["clip"], "--hinge": f"{g['bottom']:.1f}px", "--lx": f"{lx}px", "--ly": f"{ly - 12}px", "--fill": g["fill"],
                 "--z": str(int(g["bottom"]))}
        label = html.Span([html.B(name, className="piece-name"), html.Span("", id={"type": "region-count", "sido": name}, className="piece-count")],
                          className="piece-label " + g["kind"], **{"aria-hidden": "true"})
        pieces.append(html.Div([
            html.Button("", id={"type": "region-piece", "sido": name}, n_clicks=0, disabled=not usable,
                        className="region-piece" + ("" if usable else " no-data"), title=" · ".join(MEMBERS[name][:3]) if usable else f"{name} · 등록 축제 없음",
                        **{"aria-label": f"{name} 지역 선택", "aria-pressed": "false",
                           "data-anchor-x": f"{g['anchor'][0]:.1f}", "data-anchor-y": f"{g['anchor'][1]:.1f}"}),
            label,
        ], id={"type": "region-wrap", "sido": name}, className="piece-wrap " + g["kind"].split()[0], style=style))
    return pieces


def holes_svg(selected):
    """고른 조각이 일어서고 남은 자리(점선으로 오려 낸 구멍)와 접힘 탭 그림자. 무대 전체(1300×830)를 덮는 SVG."""
    parts = []
    for name in selected:
        g = GEOMETRY.get(name)
        if not g:
            continue
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in g["points"])
        parts.append(f'<polygon points="{pts}" fill="#c9d3da" stroke="#b9c5cd" stroke-width="1.5" stroke-dasharray="4 4" stroke-linejoin="round"/>')
    for name in selected:
        g = GEOMETRY.get(name)
        if not g:
            continue
        cut = g["bottom"] - (g["bottom"] - g["top"]) * .25
        base = sorted((p for p in g["points"] if p[1] >= cut), key=lambda p: p[0])
        if len(base) >= 2:
            d = " L".join(f"{x + 2:.1f} {y + 2:.1f}" for x, y in base)
            parts.append(f'<path d="M{d}" stroke="#a52f33" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" fill="none" opacity=".55"/>')
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1300" height="900" viewBox="0 0 1300 900">' + "".join(parts) + "</svg>"
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def fmt(day):
    return day[5:].replace("-", ".")


def trail_cards(data, regions):
    """오른쪽 펼친 면: 고른 지역의 축제 카드. 카드마다 루돌프가 고삐를 물고 있다."""
    regions = [r for r in (regions or []) if r in SHORT]
    groups = [name for name, members, *_ in REGIONS if any(r in members for r in regions)]
    if not regions:
        tag, note = "전국 어디든", "지도에서 지역 조각을 누르면 그 지역 축제만 모아 보여 줘요."
    else:
        names = [FULL.get(g, g) for g in groups] if len(groups) == 1 else groups
        tag, note = " · ".join(names[:2]) + (f" 외 {len(names) - 2}곳" if len(names) > 2 else ""), ""
    head = html.Div([html.Span(tag, className="trail-tag"),
                     html.Span([html.Small("등록 축제"), html.B(f"{len(data)}"), html.Span("건")], className="trail-count")], className="trail-head")
    if data.empty:
        body = [html.Div([html.Strong("지금 조건에 맞는 축제가 없어요"), html.P("테마·기간을 넓히거나 다른 지역 조각을 눌러 보세요.")], className="trail-empty")]
    else:
        body = []
        for r in data.sort_values(["축제시작일자", "축제명"]).to_dict("records"):
            color = COLORS[r["theme"]]
            meta = f"{fmt(r['축제시작일자'])} – {fmt(r['축제종료일자'])} · {r['duration_days']}일"
            side = html.Span([html.Span(r["theme"], className=f"trail-theme {THEME_ICON.get(r['theme'], '')}", style={"--theme-bg": color}),
                              html.Span(SHORT.get(r["sido"], r["sido"]), className="trail-sido")], className="trail-side")
            body.append(html.Div([
                html.Span(className="trail-deer", **{"aria-hidden": "true"}),
                html.Button([html.Span([html.Strong(r["축제명"], className="trail-long" if len(r["축제명"]) > 24 else None), html.Span(meta, className="trail-meta")], className="trail-text"), side],
                            id={"type": "poster-event", "event_id": r["event_id"], "kind": "card"}, n_clicks=0, className="trail-card",
                            style={"--event-color": color}, title=f"{r['축제명']} · {r['sido']} · 등록기간 기준", **{"aria-label": f"{r['축제명']} 상세 정보"}),
            ], className="trail-row"))
    return [head, html.P(note, className="trail-note") if note else None, html.Div(body, className="trail-list", tabIndex=0, role="region", **{"aria-label": "선택한 지역의 축제 카드"})]
