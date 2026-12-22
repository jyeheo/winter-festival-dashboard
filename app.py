"""겨울 축제의 지역·테마·등록기간을 비교하는 Dash 대시보드."""
from __future__ import annotations

import argparse
import math
import re
from pathlib import Path
from urllib.parse import quote, urlparse

from dash import ALL, Dash, Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate

from analysis import (BANDS, COLORS, DATE_GRID, ROOT, THEMES,
                      findings, load_data, make_context, select, stats)
from figures import duration_strip, overlap_line, region_bar
from popup_map import MEMBERS, SHORT, THEME_ICON, holes_svg, region_pieces, trail_cards

DATA, REPORT = load_data()
REGIONS = sorted(DATA.sido.unique())
TOURAPI = REPORT.get("tourapi")
app = Dash(__name__, title="겨울축제지도 · 2026–2027", update_title="겨울 축제를 펼치고 있어요…")
server = app.server
CONFIG = {"displaylogo": False, "responsive": True,
          "toImageButtonOptions": {"format": "png", "scale": 2}}


def graph(name, height):
    return dcc.Graph(id=name, responsive=True, config=CONFIG, style={"height": f"{height}px", "width": "100%"}, className="chart")


def heading(title, caption, tag=None):
    children = [html.H2(title), html.P(caption)]
    if tag:  # 카드 위에 붙인 종이 라벨(Q1~Q3)
        children.insert(0, html.Span(tag, className=f"paper-tag {tag.lower()}"))
    return html.Div(children, className="card-heading")


# 윗장에 내리는 눈송이: (가로 위치 %, 크기 px, 낙하 시간 s, 시작 지연 s, 좌우 흔들림 px)
SNOWFALL = [(2,13,9,1,14),(7,10,11,6,-10),(12,15,10,3,12),(17,9,12,8,-8),(22,12,9,5,10),(28,10,13,2,-12),
            (33,14,11,9,8),(39,9,10,4,-10),(45,12,12,7,12),(51,10,9,1,-8),(56,15,11,5,10),(62,9,13,10,-12),
            (67,12,10,3,8),(72,10,12,6,-10),(78,14,9,2,12),(83,9,11,8,-8),(88,13,10,4,10),(94,10,12,7,-12),(98,12,11,0,8),
            (4,11,12,4,-8),(10,9,10,9,10),(15,13,13,6,-12),(20,10,11,2,8),(25,15,12,10,-10),(31,9,9,7,12),
            (36,12,13,1,-8),(42,10,10,6,10),(48,14,12,3,-12),(54,9,10,9,8),(59,13,12,2,-10),(65,10,9,8,12),
            (70,15,13,5,-8),(75,9,11,1,10),(81,12,10,6,-12),(86,10,13,3,8),(91,14,9,9,-10),(96,9,12,5,12)]


def popup_scene():
    """펼친 카드 윗장에 세워진 종이 풍경(장식, 스크린리더에서 숨김)."""
    tree = lambda cls, layers: html.Div([html.I() for _ in range(layers)], className=f"paper-tree {cls}")
    return html.Div([
        *[html.Span("❄" if i % 3 else "✦", className="paper-flake falling",
                    style={"--x": f"{x}%", "--size": f"{size}px", "--dur": f"{dur}s", "--delay": f"-{delay}s", "--drift": f"{drift}px"})
          for i, (x, size, dur, delay, drift) in enumerate(SNOWFALL)],
        html.Div(className="paper-hill back"), html.Div(className="paper-hill mid"),
        tree("t1", 3), tree("t2", 2), tree("t3", 3), tree("t4", 2), tree("t5", 3), tree("t6", 2), tree("t7", 2),
        html.Div(className="paper-hill front"),
    ], className="popup-scene", **{"aria-hidden": "true"})


def finding(name):
    """차트 아래 결론 쪽지: 데이터가 찾은 답. 첫 줄은 한 줄 결론, 나머지는 근거."""
    return html.Div([html.Strong("데이터가 찾은 답", className="finding-label"), html.Div(id=name, className="finding-body")], className="chart-finding", role="note")


NUMBER = re.compile(r"(\d+(?:\.\d+)?/\d+건|\d+월\s?\d+(?:\.\d+)?건|\d+/\d+|\d+(?:\.\d+)?\s?(?:건|일|%|개|월))")


def finding_view(text):
    """결론 문장을 한 줄씩 나누고 숫자만 강조한다(문장 내용은 analysis.findings 그대로)."""
    if not text:
        return []
    lines = [t.strip() for t in re.split(r"(?<=[다요)]\.)\s+", text) if t.strip()]
    items = []
    for n, line in enumerate(lines):
        parts = NUMBER.split(line)
        items.append(html.Li([html.B(part) if i % 2 else part for i, part in enumerate(parts) if part], className="lead" if n == 0 else None))
    return html.Ul(items, className="finding-list")


def kpi(title, value, note, accent=False):
    value=str(value)
    has_unit=value[-1:] in {"건","일","개"} and value[:-1].replace(".","",1).isdigit()
    number,unit=(value[:-1],value[-1]) if has_unit else (value,"")
    emphasis=html.Strong([html.Span(number,className="kpi-number"),html.Span(unit,className="kpi-unit")],className="kpi-value")
    children = [html.P(title, className="kpi-label"), emphasis]
    if note:
        children.append(html.P(note, className="kpi-note"))
    return html.Div(children, className="kpi accent" if accent else "kpi")


def safe_link(url):
    if isinstance(url, str) and urlparse(url.strip()).scheme in {"https", "http"} and urlparse(url.strip()).netloc:
        return url.strip()
    return None



def external_map_links(row):
    name=str(row.get("축제명", ""))
    address=str(row.get("소재지도로명주소", "") or row.get("소재지지번주소", "") or row.get("개최장소", ""))
    query=f"{name} {address}".strip()
    links=[html.A("네이버 지도에서 보기 ↗",href="https://map.naver.com/p/search/"+quote(query,safe=""),target="_blank",rel="noopener noreferrer",className="detail-link detail-chip-link")]
    place=str(row.get("개최장소", "") or name).strip()
    parking_query=f"{row.get('sido', '')} {place} 주차장".strip()
    links.append(html.A("인근 주차장 검색 ↗",href="https://map.naver.com/p/search/"+quote(parking_query,safe=""),target="_blank",rel="noopener noreferrer",className="detail-link detail-chip-link",title="외부 지도 검색 결과입니다. 행사 전용 주차장 여부와 운영시간은 별도로 확인하세요."))
    try:
        lat,lon=float(row.get("위도")),float(row.get("경도"))
        valid=bool(row.get("has_coords",False)) and math.isfinite(lat) and math.isfinite(lon) and 33<=lat<=39.5 and 124<=lon<=132
    except (TypeError,ValueError):
        valid=False
    if valid:
        links.append(html.A("카카오맵 위치 보기 ↗",href=f"https://map.kakao.com/link/map/{quote(name,safe='')},{lat},{lon}",target="_blank",rel="noopener noreferrer",className="detail-link detail-chip-link"))
        links.append(html.A("카카오맵 길찾기 ↗",href=f"https://map.kakao.com/link/to/{quote(place,safe='')},{lat},{lon}",target="_blank",rel="noopener noreferrer",className="detail-link detail-chip-link",title="도착지를 지정합니다. 출발지와 이동수단은 카카오맵에서 선택하세요."))
    return links


def detail_text(row, field):
    value=row.get(field, "")
    value="" if value is None else str(value).strip()
    return "" if value.lower() in {"nan", "none", "<na>", "null"} else value


def format_detail_text(value):
    value=re.sub(r"\s+(?=\d{1,2}[.)]\s)", "\n\n", value)
    return re.sub(r"[ \t]+(?=[-•]\s)", "\n", value)


def festival_intro(row):
    intro=detail_text(row,"overview") or detail_text(row,"축제내용")
    performance=detail_text(row,"performance")
    if performance:
        intro=intro.replace(performance,"").strip()
    intro=re.split(r"(?:\s|^)(?:\d{1,2}[.)]\s*(?:메인|주요|부대|체험|공연|기타)|[-•]\s*주요\s*프로그램)",intro,maxsplit=1)[0].strip()
    sentences=re.split(r"(?<=[.!?。])\s+",intro)
    short=" ".join(sentences[:3])
    if len(short)>420:
        short=short[:420].rsplit(" ",1)[0]+"…"
    elif len(sentences)>3:
        short+=" …"
    return short or "등록된 소개가 없습니다. 공식 행사 홈페이지에서 확인하세요."


def optional_detail_sections(row):
    sections=[]
    if performance:=detail_text(row,"performance"):
        sections.append(html.Details([html.Summary("공연·프로그램 보기"),html.P(format_detail_text(performance))],className="detail-extra program-details"))
    filename=detail_text(row,"booth_map")
    if filename and Path(filename).name==filename and "\\" not in filename and Path(filename).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} and (ROOT/"assets/booths"/filename).is_file():
        sections.append(html.Div([html.Strong("부스 배치도",className="meta-label"),html.Img(src="/assets/booths/"+quote(filename,safe=""),alt=f"{row.get('축제명','축제')} 부스 배치도",className="booth-map")],className="detail-extra"))
    return sections


def sources():
    return html.Details([
        html.Summary("데이터 출처와 분석 기준 보기"),
        html.Div([
            html.Article([html.H3("어떤 자료인가요?"), html.P([html.A("공공데이터포털 · 전국문화축제표준데이터", href=REPORT["source_url"], target="_blank", rel="noreferrer"), "의 2026-12-04 수집본입니다. 공식 조회 결과 1,390행을 CSV로 저장했습니다."]),
                html.P(f"표준자료는 겨울 기간과 겹치는 29행에서 중복 1행과 120일 초과 5행을 제외했습니다. 현재 최종 {len(DATA)}건·좌표 유효 {int(DATA.has_coords.sum())}건입니다."),
                html.P([html.A("한국관광공사 TourAPI", href="https://www.data.go.kr/data/15101578/openapi.do", target="_blank", rel="noreferrer"),
                          f" · 신규 {TOURAPI['added_rows']}건, 중복 병합 {TOURAPI['matched_records']}건. 상세 출처는 행사 카드와 CSV에서 확인합니다." if TOURAPI else " · 현재 분석 자료에는 포함되지 않았습니다."])]),
            html.Article([html.H3("숫자는 무엇을 뜻하나요?"), html.P("등록기간은 종료일−시작일+1입니다. 기간 필터는 하루라도 겹치는 행사를 선택합니다. 테마별 중앙값과 기간 점그래프는 전체 등록기간을 사용하고, 겹침 추이는 선택한 날짜 안에서만 셉니다. 등록기간이 1일부터 93일까지 넓게 퍼져 있어 점그래프는 로그 눈금을 씁니다. 단기(1–3일)와 장기(15일 이상)로 양분된 분포여서 전체 중앙값 대신 단기·장기 건수와 테마별 중앙값을 제시합니다."),
                html.P("각 차트 아래 '데이터가 찾은 답'은 현재 필터 결과로 자동 계산한 문장입니다. 선택 건수가 8건 미만이면 일반화 주의를, 테마별 3건 미만이면 '참고용'을 함께 표시합니다."),
                html.P(f"지도 표시 {int(DATA.has_coords.sum())}건 중 {REPORT.get('coordinate_completion',{}).get('applied_rows',0)}건은 공공자료로 보완한 장소 대표 좌표입니다. 무대·출입구의 정확한 좌표와 다를 수 있으며 상세 화면에 출처를 표시합니다. 남은 좌표 누락 {int((~DATA.has_coords).sum())}건도 통계와 목록에는 유지합니다. 등록 기록이 없는 지역을 실제 축제가 없는 지역으로 해석하지 않습니다.")]),
            html.Article([html.H3("어떤 판단이 들어갔나요?"), html.P("표준자료는 축제명·내용 키워드로 분류하고, TourAPI 추가 자료는 개요·주요 프로그램을 대조해 대표 테마와 포함 여부를 검토했습니다. 수동 판정과 근거는 tourapi_decisions.csv에 남겼습니다. 등록기간 120일 상한과 대표 테마는 이 대시보드의 분석 기준이며 공식 분류가 아닙니다."),
                html.P("중복 수성빛예술제는 위치가 더 구체적인 수성구 제공 자료를 유지했습니다. 전남광주통합특별시 등 첨부 자료의 행정구역 표기를 유지·정규화했습니다. 원문, 제외 행, SHA256과 재생성 코드는 함께 제공합니다.")]),
            html.Article([html.H3("해석할 때 기억할 점"), html.P("공식 등록 축제의 일부이며 미등록 민간 행사·갱신 지연·좌표 누락이 있습니다. 방문객·예산·교통량 정보가 없어 혼잡이나 경제효과는 판단하지 않습니다."),
                html.P("건수가 적은 테마는 일반화하지 않습니다. 연계·복합 행사와 같은 장소의 별도 등록 행사가 포함돼, 등록 행사 수가 독립 관광지 수와 같지 않습니다. 운정은 불빛정원 기간을 포함하며, 함평은 주최측 확인 후 본행사 일정으로 수정했습니다. 방문 전 공식 일정을 확인하세요.")])
        ], className="method-grid")
    ], className="method-panel card")


app.layout = html.Div([
    dcc.Store(id="selection"),
    html.Div([
        html.Button("닫기",id="modal-backdrop",n_clicks=0,className="modal-backdrop",tabIndex=-1,**{"aria-label":"상세 정보 닫기"}),
        html.Div([html.Div([html.Span("WINTER FESTIVAL",className="modal-eyebrow"),html.Button("닫기 ×",id="modal-close",n_clicks=0,className="modal-close")],className="modal-top"),
                  html.H2("축제 상세 정보",id="modal-title",className="sr-only"),html.Div(id="modal-detail",className="detail-body")],className="modal-card",role="dialog",**{"aria-modal":"true","aria-labelledby":"modal-title"})
    ],id="event-modal",className="event-modal",style={"display":"none"}),
    html.Header([
        popup_scene(),
        html.Div([
            
            html.H1([
                html.Span(className="title-sparkle left",**{"aria-hidden":"true"}),
                html.Span("겨울",className="title-winter"),
                html.Span("축제지도",className="title-map"),
                html.Span(className="title-sparkle right",**{"aria-hidden":"true"}),
                html.Img(src="/assets/paper-sleigh.svg", alt="", className="paper-sleigh", **{"aria-hidden":"true"}),
            ],className="poster-title"),
            html.P("테마·지역·기간을 골라 겨울 축제 후보를 지도와 차트로 한눈에 비교해요.", className="header-tagline"),
            
            html.Div([
                html.Button([html.I(className="dot red",**{"aria-hidden":"true"}),"지도 탐색"],id="nav-poster",className="view-tab is-active",role="tab",**{"aria-controls":"festival-atlas","aria-selected":"true"}),
                html.Button([html.I(className="dot green",**{"aria-hidden":"true"}),"데이터 분석"],id="nav-analysis",className="view-tab",role="tab",tabIndex=-1,**{"aria-controls":"analysis-section","aria-selected":"false"}),
                html.Button("축제 목록",id="nav-records",className="view-tab",role="tab",tabIndex=-1,**{"aria-controls":"records-section","aria-selected":"false"})
            ],className="hero-links",role="tablist",**{"aria-label":"대시보드 화면 선택"}),
        ], className="header-inner")
    ], className="winter-header"),
    html.Main([
        html.Div([
            html.Section([
            html.Div([html.H2([html.Span("어디로 떠나볼까요?", className="glass-title"), html.Span("여행 조건", className="plan-title")]), html.Div([html.Button("조건 초기화", id="reset", n_clicks=0, className="text-button")], className="filter-actions")], className="filter-title"),
            html.Div([
                html.Div([html.Label("축제 테마"), dcc.Checklist(id="theme-filter", options=[{"label":t,"value":t} for t in THEMES], value=THEMES, className="theme-checks", inputClassName="check")], className="filter-block"),
                html.Div([html.Label("대상 지역(시·도)", htmlFor="sido-filter"), dcc.Dropdown(id="sido-filter", options=[{"label":r,"value":r} for r in REGIONS], value=[], multi=True, placeholder="전체 등록 지역"), html.Small("비워두면 전체 지역")], className="filter-block"),
                html.Div([html.Div([html.Label("여행 기간"), html.Strong(id="range-label", className="range-label")], className="date-heading"),
                    html.Div([html.Button("전체 겨울", id="preset-all", className="preset"), html.Button("성탄절", id="preset-christmas", className="preset"), html.Button("연말연시", id="preset-newyear", className="preset")], className="presets"),
                    dcc.RangeSlider(id="date-slider", min=0, max=89, step=1, value=[0,89], allowCross=False, marks={0:"12.1",31:"1.1",62:"2.1",89:"2.28"})], className="filter-block date-block"),
                html.Div([html.Label("전체 등록기간 길이"), dcc.Checklist(id="duration-filter", options=[{"label":b.replace("15일 이상","15일+"),"value":b} for b in BANDS], value=BANDS, className="band-checks", inputClassName="check")], className="filter-block duration-block")
            ], className="filter-grid"),
            html.Small("지역은 지도에서 ↓", className="map-hint")
            ], className="filters card")
        ], id="festival-filters", className="filter-drawer"),
        html.Div(id="insight", className="insight", role="status", **{"aria-live":"polite"}),
        html.Section([
            html.Div([html.H2("한눈에 펼쳐보는 겨울 축제"), html.P("세워진 뒷장의 얼음 유리판에서 테마·기간을 고르고, 바닥 지도에서 지역 조각을 누르면 루돌프들이 축제 카드까지 끌고 가요.")], className="atlas-heading"),
            html.Div(className="popup-back", **{"aria-hidden": "true"}),
            html.Div([
                html.Div([html.Img(id="floor-holes", src=holes_svg([]), alt="", className="floor-holes"), *region_pieces(REGIONS)],
                         className="floor-map", role="group", **{"aria-label": "시·도 지도 조각: 눌러서 지역 선택, 다시 누르면 해제"}),
            ], className="popup-floor"),
            html.Div([html.Span([html.I(className="key red"), "선택 지역"]), html.Span([html.I(className="key green"), "마우스 올린 지역"]),
                      html.Span([html.I(className="key paper"), "숫자 = 축제 수"]), html.Span("시·도 개략 모양 · 광역시는 둘러싼 도에 포함", className="legend-note")], className="popup-legend"),
            html.Div([html.Div(id="trail-content", className="trail-content"),
                      html.P("카드를 누르면 일정·장소·길찾기 상세가 열려요", className="trail-hint"),
                      html.P("※ 공식 등록기간 기준이며, 세부 프로그램 일정은 일자별로 다를 수 있습니다.", className="poster-footnote")], id="trail-panel", className="trail-panel"),
        ], id="festival-atlas", className="festival-atlas",role="tabpanel",**{"aria-labelledby":"nav-poster"}),
        html.Section([
            html.Div([html.P("LOOK A LITTLE CLOSER", className="section-eyebrow"),html.H2("겨울 축제, 데이터를 펼쳐보면"),
                      html.Div([html.P([html.Strong("누가, 왜 보나요? "),"지도 탐색이 여행자가 날짜와 지역에 맞는 축제를 고르는 화면이라면, 이 화면은 지역 축제나 여행상품을 기획하는 사람이 지역, 테마, 시기별 분포를 비교하는 화면입니다. 조건을 바꾸면 필터와 차트가 함께 움직입니다."]),
                                html.Ol([html.Li([html.B("Q1 "),"지역마다 어떤 테마의 축제가 등록돼 있나?"]),
                                         html.Li([html.B("Q2 "),"테마에 따라 등록기간(운영 일수)이 얼마나 다른가?"]),
                                         html.Li([html.B("Q3 "),"어느 날짜에 등록기간이 많이 겹쳐 축제가 몰리는가?"])],className="analysis-questions")],className="analysis-purpose")], className="analysis-heading"),
            html.Div(id="kpi-row", className="kpi-grid"),
            html.Div([
                html.Article([heading("지역마다 어떤 테마가 있을까?", "등록 자료 기준 · 막대를 누르면 지역 선택, 다시 누르면 해제", "Q1"),graph("sido-bar",420),finding("finding-region")],className="card"),
                html.Article([heading("어떤 테마가 오래 운영될까?", "개별 점 + ◆ 중앙값 · 오른쪽 숫자는 중앙값·건수", "Q2"),graph("duration-strip",420),finding("finding-duration")],className="card"),
                html.Article([heading("등록기간은 언제 많이 겹칠까?", "등록기간의 겹침 · 현장 혼잡이나 방문객 수 아님", "Q3"),graph("overlap-line",420),finding("finding-overlap")],className="card")
            ],className="analytics-grid"),
            html.P("※ 공식 등록 자료 기준이라 전국 전수조사가 아니며, 등록기간 겹침은 실제 운영일·방문객 수·현장 혼잡도를 뜻하지 않습니다. 건수가 적은 테마(8건 미만)는 일반화하지 않습니다.", className="analysis-limit")
        ], id="analysis-section",role="tabpanel",**{"aria-labelledby":"nav-analysis"}),
        html.Div([
        html.Div([
        html.Div([
            html.Article([heading("선택한 축제 목록","좌표가 없는 행사를 포함한 전체 선택 결과"),html.Div(id="records-summary",className="records-summary",role="status",**{"aria-live":"polite"}),html.Div(id="festival-table",className="table-wrap",tabIndex=0,role="region",**{"aria-label":"선택한 축제 목록"})],className="card list-card"),
        ],className="list-panel-left"),
        html.Div([
            html.Aside([
                html.P([html.A("전국문화축제표준데이터 · 지자체",href=REPORT["source_url"],target="_blank",rel="noopener noreferrer"),f" | {REPORT['snapshot_date']} 수집"]),
                html.P([html.A("한국관광공사 · TourAPI",href="https://www.data.go.kr/data/15101578/openapi.do",target="_blank",rel="noopener noreferrer"),f" | {TOURAPI['collected_at'][:10]} 수집" if TOURAPI else " | 분석 자료 미포함"]),
            ],className="source-summary",**{"aria-label":"데이터 출처와 수집일"}),
            html.Article([
                heading("어떤 축제가 궁금하세요?","카드·지도 번호·분포의 점을 누르거나 이름으로 검색하세요."),
                html.Div(dcc.Dropdown(id="festival-choice",options=[],value=None,placeholder="축제 이름으로 검색·선택",clearable=True),className="choice"),
                html.Div(id="festival-detail",className="detail-body")
            ],id="event-details",className="card detail-card"),
        sources(),
        html.Footer([html.Span("WINTER FESTIVAL MAP · Python Dash"),html.A("표준데이터",href=REPORT["source_url"],target="_blank",rel="noreferrer"),html.A("TourAPI",href="https://www.data.go.kr/data/15101578/openapi.do",target="_blank",rel="noreferrer")])
        ],className="list-panel-right"),
        ],className="list-source-grid"),
        ],id="records-section",role="tabpanel",**{"aria-labelledby":"nav-records"}),
    ],className="winter-page")
],id="dashboard-root",className="winter-app view-poster")



def pattern_clicks():
    """패턴(ALL) 입력에서 실제로 눌린 버튼의 n_clicks. ctx.triggered의 value는 이 경우 None으로 온다."""
    for group in ctx.inputs_list:
        for item in group if isinstance(group, list) else []:
            if item.get("id") == ctx.triggered_id:
                return item.get("value")
    return None


@app.callback(Output("dashboard-root","className"),
              Output("nav-poster","className"),Output("nav-analysis","className"),Output("nav-records","className"),
              Output("nav-poster","aria-selected"),Output("nav-analysis","aria-selected"),Output("nav-records","aria-selected"),
              Output("nav-poster","tabIndex"),Output("nav-analysis","tabIndex"),Output("nav-records","tabIndex"),
              Input("nav-poster","n_clicks"),Input("nav-analysis","n_clicks"),Input("nav-records","n_clicks"))
def switch_view(*clicks):
    view={"nav-poster":"poster","nav-analysis":"analysis","nav-records":"records"}.get(ctx.triggered_id,"poster")
    selected=[view==name for name in ["poster","analysis","records"]]
    return ("winter-app view-"+view,)+tuple("view-tab is-active" if yes else "view-tab" for yes in selected)+tuple("true" if yes else "false" for yes in selected)+tuple(0 if yes else -1 for yes in selected)


@app.callback(Output("theme-filter", "value"), Output("sido-filter", "value"), Output("date-slider", "value"), Output("duration-filter", "value"), Output("sido-bar", "clickData"),
              Input("reset", "n_clicks"), Input("preset-all", "n_clicks"), Input("preset-christmas", "n_clicks"), Input("preset-newyear", "n_clicks"), Input("sido-bar", "clickData"),
              Input({"type": "region-piece", "sido": ALL}, "n_clicks"),
              State("sido-filter", "value"), prevent_initial_call=True)
def change_controls(*values):
    trigger = ctx.triggered_id
    current_regions = values[-1] or []
    if isinstance(trigger, dict) and trigger.get("type") == "region-piece":
        # 지도 조각은 여러 개를 고를 수 있다: 누르면 세우고, 다시 누르면 눕힌다.
        members = [m for m in MEMBERS.get(trigger["sido"], []) if m in REGIONS]
        if not pattern_clicks() or not members:
            raise PreventUpdate
        # 조각 하나에 도와 광역시가 함께 들어 있다: 모두 골라져 있으면 빼고, 아니면 모두 넣는다.
        if all(m in current_regions for m in members):
            regions = [r for r in current_regions if r not in members]
        else:
            regions = current_regions + [m for m in members if m not in current_regions]
        return no_update, regions, no_update, no_update, no_update
    if trigger == "reset":
        return THEMES, [], [0, 89], BANDS, no_update
    if trigger == "sido-bar":
        try:
            region = values[-3]["points"][0]["customdata"][0]
        except (TypeError, KeyError, IndexError):
            raise PreventUpdate
        if region not in REGIONS:
            raise PreventUpdate
        # 이미 그 지역만 선택된 상태에서 같은 막대를 다시 누르면 선택을 해제해 전체 지역으로 돌아간다.
        # clickData를 비워야 같은 막대를 다시 눌렀을 때도 콜백이 실행된다.
        return no_update, [] if current_regions == [region] else [region], no_update, no_update, None
    ranges = {"preset-all": [0, 89], "preset-christmas": [23, 25], "preset-newyear": [30, 31]}
    if trigger not in ranges:
        raise PreventUpdate
    return no_update, no_update, ranges[trigger], no_update, no_update


@app.callback(Output("preset-all","className"),Output("preset-christmas","className"),Output("preset-newyear","className"),
              Output("preset-all","aria-pressed"),Output("preset-christmas","aria-pressed"),Output("preset-newyear","aria-pressed"),
              Input("date-slider","value"))
def highlight_date_preset(window):
    presets=([0,89],[23,25],[30,31])
    selected=[window==dates for dates in presets]
    return tuple("preset active" if active else "preset" for active in selected)+tuple("true" if active else "false" for active in selected)


def table_content(data):
    if data.empty:
        return html.P("선택한 조건의 등록 기록이 없습니다. 조건을 넓혀 보세요.", className="empty-text")
    # 한 행 = 축제 카드 한 장: 이름 아래 테마 테이프·지역, 날짜는 월.일만 굵게(연도는 작게), 숫자는 크게
    headers = ["축제", "등록기간", "전체 기간", "선택기간과 겹침", "지도"]
    rows = []
    for r in data.sort_values(["축제시작일자", "축제명"]).to_dict("records"):
        if r.get("coordinate_origin") == "보완 대표 좌표":
            coord, kind = "보완 좌표", "coord-fix"
        else:
            coord, kind = ("원본 좌표", "coord-ok") if r["has_coords"] else ("좌표 없음", "coord-none")
        start, end = r["축제시작일자"], r["축제종료일자"]
        years = start[:4] if start[:4] == end[:4] else f"{start[:4]} → {end[:4]}"
        name = html.Td([html.Strong(r["축제명"], className="rec-name"),
                        html.Span([html.Span(r["theme"], className=f"trail-theme {THEME_ICON.get(r['theme'], '')}", style={"--theme-bg": COLORS[r["theme"]]}),
                                   html.Span(r["sido"], className="rec-sido")], className="rec-tags")])
        dates = html.Td([html.B(f"{fmt_md(start)} – {fmt_md(end)}", className="rec-dates"), html.Small(years, className="rec-year")])
        number = lambda n, cls: html.Td(html.Span([html.B(f"{n}"), "일"], className=f"rec-days {cls}"))
        rows.append(html.Tr([name, dates, number(r["duration_days"], ""), number(r["selected_overlap_days"], "overlap"),
                             html.Td(html.Span(coord, className=f"coord-pill {kind}"))]))
    return html.Table([html.Thead(html.Tr([html.Th(h, scope="col") for h in headers])), html.Tbody(rows)], className="rec-table")


def fmt_md(day):
    return f"{int(day[5:7])}.{day[8:10]}"


@app.callback(Output("selection", "data"), Output("kpi-row", "children"), Output("insight", "children"), Output("sido-bar", "figure"),
              Output("duration-strip", "figure"), Output("overlap-line", "figure"), Output("festival-choice", "options"), Output("festival-table", "children"), Output("range-label", "children"), Output("trail-content", "children"),
              Output("finding-region", "children"), Output("finding-duration", "children"), Output("finding-overlap", "children"),
              Input("theme-filter", "value"), Input("sido-filter", "value"), Input("date-slider", "value"), Input("duration-filter", "value"))
def update_charts(themes, regions, window, bands):
    context = make_context(themes, regions, window, bands)
    data = select(context)
    s = stats(data, context)
    context["event_ids"] = data.event_id.tolist()
    begin, finish = DATE_GRID[context["lo"]], DATE_GRID[context["hi"]]
    range_label = [html.Span(f"{begin:%Y.%m.%d}–{finish:%Y.%m.%d}" if begin.year != finish.year else f"{begin:%Y.%m.%d}–{finish:%m.%d}", className="range-full"),
                   html.Span(f"{begin:%m.%d} – {finish:%m.%d}", className="range-short")]
    first_peak = s["peak_date"][5:].replace("-", "/") if s["peak_date"] else "—"
    peak_note = html.Span(f"등록기간 {s['peak']}건 겹침", title=(f"최다 겹침 날짜는 {s['peak_ties']}일이며, 가장 이른 날짜를 표시합니다." if s['peak_ties'] > 1 else "등록된 축제 기간 기준이며, 실제 운영 여부나 현장 혼잡도를 뜻하지 않습니다.")) if s["total"] else "선택된 기록 없음"
    cards = [kpi("선택한 등록 축제", f"{s['total']}건", "", True),
             kpi("단기 · 장기 행사", f"{s['short']} · {s['long']}" if s["total"] else "—", f"1–3일 {s['short']}건 · 15일 이상 {s['long']}건 · 중기 {s['mid']}건" if s["total"] else "선택된 기록 없음"),
             kpi("등록기간이 가장 많이 겹친 날", first_peak, peak_note),
             kpi("포함 지역", f"{s['regions']}개", "")]
    if not s["total"]:
        insight = [html.Span("조건에 맞는 축제가 없습니다",className="status-pill")]
    else:
        explanation="등록된 축제 기간이 겹치는 건수 기준이며, 실제 현장 혼잡도를 뜻하지 않습니다."
        if s["peak_ties"]>1:
            explanation+=f" 같은 최댓값인 날짜는 {s['peak_ties']}일이며 가장 이른 날짜를 표시합니다."
        insight = [html.Span(["조회 결과 ",html.Strong(f"{s['total']}건")],className="status-pill"),
                   html.Span(["최다 겹침 ",html.Strong(f"{first_peak} ({s['peak']}건)")],className="status-pill accent"),
                   html.Span("ⓘ",className="info-tip",title=explanation,tabIndex=0,role="img",**{"aria-label":explanation})]
    options = [{"label": f"{r['축제명']} · {r['sido']}" + (" · 좌표 없음" if not r["has_coords"] else " · 대표 좌표 보완" if r.get("coordinate_origin")=="보완 대표 좌표" else ""), "value": r["event_id"]} for r in data.to_dict("records")]
    return (context, cards, insight, region_bar(data), duration_strip(data), overlap_line(data, context), options, table_content(data), range_label, trail_cards(data, context["regions"]), *[finding_view(t) for t in findings(data, context).values()])


@app.callback(Output({"type":"region-wrap","sido":ALL},"className"), Output({"type":"region-piece","sido":ALL},"aria-pressed"),
              Output({"type":"region-count","sido":ALL},"children"), Output("floor-holes","src"),
              Input("theme-filter","value"), Input("sido-filter","value"), Input("date-slider","value"), Input("duration-filter","value"))
def update_map(themes, regions, window, bands):
    """지도 조각 상태: 고른 지역은 일어서고(standing), 숫자는 지역 조건을 뺀 나머지 조건의 등록 축제 수."""
    counts = select(make_context(themes, [], window, bands)).sido.value_counts()
    regions = regions or []
    classes, pressed, numbers = [], [], []
    standing = []
    for item in ctx.outputs_list[0]:
        group = item["id"]["sido"]
        members = MEMBERS[group]
        n = int(sum(counts.get(m, 0) for m in members))
        up = any(m in regions for m in members)
        if up:
            standing.append(group)
        classes.append("piece-wrap land" + (" standing" if up else "") + ("" if n else " empty"))
        pressed.append("true" if up else "false")
        numbers.append(str(n) if any(m in REGIONS for m in members) else "")
    return classes, pressed, numbers, holes_svg(standing)


@app.callback(Output("festival-choice", "value"), Input("duration-strip", "clickData"), Input("selection", "data"), Input({"type":"poster-event", "event_id":ALL, "kind":ALL}, "n_clicks"), State("festival-choice", "value"), prevent_initial_call=True)
def choose_event(dot_click, selection, poster_clicks, current):
    valid = set((selection or {}).get("event_ids", []))
    if ctx.triggered_id == "selection":
        return current if current in valid else None
    trigger = ctx.triggered_id
    if isinstance(trigger, dict) and trigger.get("type") == "poster-event":
        if not pattern_clicks():
            raise PreventUpdate
        return trigger["event_id"] if trigger["event_id"] in valid else no_update
    click = dot_click
    try:
        event = click["points"][0]["customdata"][0]
    except (TypeError, KeyError, IndexError):
        raise PreventUpdate
    return event if event in valid else no_update


@app.callback(Output({"type":"poster-event", "event_id":ALL, "kind":ALL}, "className"),
              Input("festival-choice", "value"), Input("selection", "data"),
              State({"type":"poster-event", "event_id":ALL, "kind":ALL}, "id"))
def highlight_poster(event, selection, identifiers):
    valid=set((selection or {}).get("event_ids", []))
    classes={"card":"trail-card", "pin":"poster-pin", "unmapped":"unmapped-card"}
    return [classes[item["kind"]]+(" selected" if item["event_id"]==event and event in valid else "") for item in identifiers]


def load_summaries():
    """data/detail_summaries.csv: 상세 팝업에 쓰는 짧은 소개·프로그램·일정 메모(원문에서 핵심만 추려 쓴 것). 없으면 원문 규칙으로 대신한다."""
    path=ROOT/"data/detail_summaries.csv"
    if not path.is_file():
        return {}
    import pandas as pd
    table=pd.read_csv(path,keep_default_na=False,encoding="utf-8-sig")
    return {str(r["event_id"]):r for r in table.to_dict("records")}


SUMMARIES=load_summaries()


def board_note(kind, label, value, sub=None):
    body=[html.Span(label,className="note-label"),html.P(value or "등록 정보 없음",className="note-value"+("" if value else " empty"))]
    if sub:
        body.append(html.P(sub,className="note-sub"))
    return html.Div(body,className=f"board-note {kind}")


def board_sheet(kind, title, children):
    return html.Section([html.H4(title),*children],className=f"board-sheet {kind}")


@app.callback(Output("festival-detail", "children"), Input("festival-choice", "value"), Input("selection", "data"))
def show_detail(event, selection):
    valid = set((selection or {}).get("event_ids", []))
    if not valid:
        return html.P("조건에 맞는 등록 기록이 없습니다.", className="muted")
    if not event or event not in valid:
        return html.Div([html.Strong("관심 있는 축제를 선택해 보세요."), html.P("위 검색창에서 이름을 고르거나, 지도 탐색의 축제 카드·데이터 분석의 점을 누르면 일정·장소·프로그램이 여기에 열려요.")], className="detail-placeholder")
    r = DATA.set_index("event_id").loc[event]
    summary = SUMMARIES.get(str(event), {})
    color = COLORS[r.theme]
    head = html.Div([
        html.Div([html.Span(r.theme, className=f"trail-theme {THEME_ICON.get(r.theme, '')}", style={"--theme-bg": color}),
                  html.Span(r.sido, className="board-sido")], className="detail-tags"),
        html.H3(r["축제명"]),
        html.P([html.B(f"{r['축제시작일자'].replace('-', '.')} – {r['축제종료일자'].replace('-', '.')}"),
                html.Span(f"전체 등록기간 {r.duration_days}일")], className="detail-date"),
    ], className="board-sheet board-head", style={"--theme-bg": color})
    place=detail_text(r,"개최장소")
    address=detail_text(r,"소재지도로명주소") or detail_text(r,"소재지지번주소")
    notes = html.Div([
        board_note("note-fee","입장·이용요금",detail_text(r,"fee")),
        board_note("note-time","운영시간",detail_text(r,"operating_hours")),
        board_note("note-place","장소",place or address, address if place and address and address!=place else None),
        board_note("note-host","주관",detail_text(r,"주관기관명")),
    ], className="board-notes")
    content = [head, notes]
    links = external_map_links(r)
    for label, url in [("홈페이지", r["홈페이지주소"]), ("일정 확인 자료", r.verification_url),("대표 좌표 출처",r.get("coordinate_source_url",""))]:
        url = safe_link(url)
        if url:
            links.append(html.A(label, href=url, target="_blank", rel="noopener noreferrer", className="detail-link detail-chip-link"))
    content.append(html.Div(links, className="detail-links detail-link-group"))
    if r.get("coordinate_origin")=="보완 대표 좌표":
        content.append(html.Details([html.Summary("보완한 장소 대표 좌표 · 위치 확인 필요"),html.P(r.coordinate_note),
                                    html.Small(f"출처: {r.coordinate_source_name} · 확인일 {r.coordinate_checked_on}")],className="detail-extra coordinate-details"))
    elif not r.has_coords:
        content.append(html.P("좌표가 없어 위치·길찾기 링크는 제공하지 않습니다. 주소로 검색해 주세요.",className="detail-status"))
    intro = summary.get("intro_short") or festival_intro(r)
    sheets = [board_sheet("board-intro","축제 소개",[html.P(intro)])]
    points = [p.strip() for p in str(summary.get("program_points","")).split("|") if p.strip()]
    if points:
        sheets.append(board_sheet("board-program","공연·프로그램",[html.Ul([html.Li(p) for p in points])]))
    elif performance:=detail_text(r,"performance"):
        sheets.append(board_sheet("board-program","공연·프로그램",[html.P(format_detail_text(performance))]))
    verification_note=r.verification_note.split(" 등록 운영시간:",1)[0].strip()
    default_note="TourAPI 행사 목록 기준. 실제 운영일·프로그램은 방문 전 확인 필요."
    special_note=summary.get("schedule_short") or verification_note.removeprefix(default_note).strip()
    if special_note:
        sheets.append(board_sheet("board-schedule","등록 일정 확인",[html.P(special_note)]))
    content.append(html.Div(sheets, className="board-sheets"))
    content.extend(s for s in optional_detail_sections(r) if "program-details" not in str(getattr(s, "className", "")))
    source=r.get("source_names", "전국문화축제표준데이터")
    contentids=detail_text(r,"tourapi_contentids")
    if contentids:
        source+=f" ({contentids})"
    content.append(html.P(f"출처: {source} · 실제 운영일·요금·프로그램은 방문 전 확인하세요.",className="detail-source-line"))
    return html.Div(content, className="board")



@app.callback(Output("event-modal", "style"), Output("modal-detail", "children"),
              Input("festival-choice", "value"), Input("selection", "data"),
              Input("modal-close", "n_clicks"), Input("modal-backdrop", "n_clicks"),
              Input({"type":"poster-event", "event_id":ALL, "kind":ALL}, "n_clicks"))
def show_modal(event, selection, close_clicks, backdrop_clicks, poster_clicks):
    trigger=ctx.triggered_id
    if trigger=="modal-close" or trigger=="modal-backdrop":
        return {"display":"none"}, no_update
    if isinstance(trigger,dict):
        if not pattern_clicks():
            raise PreventUpdate
        event=trigger.get("event_id")
    valid=set((selection or {}).get("event_ids", []))
    if not event or event not in valid:
        return {"display":"none"}, []
    if trigger=="selection":
        return no_update, show_detail(event, selection)
    return {"display":"flex"}, show_detail(event, selection)



@app.callback(Output("records-summary", "children"), Input("selection", "data"))
def records_summary(selection):
    """축제 목록 제목 아래: 지금 조건으로 남은 건수와 조건 요약(조건을 바꾸면 바로 보이게)."""
    if not selection:
        raise PreventUpdate
    themes, regions, bands = selection.get("themes", []), selection.get("regions", []), selection.get("bands", [])
    begin, finish = DATE_GRID[selection["lo"]], DATE_GRID[selection["hi"]]
    chips = ["전체 테마" if len(themes) == len(THEMES) else (" · ".join(themes) or "테마 없음"),
             f"{begin:%m.%d} – {finish:%m.%d}",
             "전체 지역" if not regions else " · ".join(SHORT.get(r, r) for r in regions[:3]) + (f" 외 {len(regions) - 3}곳" if len(regions) > 3 else ""),
             "단기·중기·장기 모두" if len(bands) == len(BANDS) else (" · ".join(bands) or "기간 길이 없음")]
    return [html.Span([html.B(f"{len(selection.get('event_ids', []))}"), "건"], className="records-count"),
            html.Span([html.Span(c, className="records-chip") for c in chips], className="records-chips")]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8053)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    app.run(host=args.host, port=args.port, debug=False)
