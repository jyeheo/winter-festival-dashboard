"""Plotly linked comparisons; charts never discard unmapped records."""
from datetime import timedelta
import math
import pandas as pd
import plotly.graph_objects as go

from analysis import COLORS, DATE_GRID, THEMES, daily_overlap

FONT = "GowunDodum, Pretendard, Malgun Gothic, Apple SD Gothic Neo, sans-serif"
INK, MUTED = "#183d37", "#62776f"
# 지도 탐색 카드·목록 표와 같은 테마 색을 써서 화면 전체에서 색이 한 가지 뜻을 갖게 한다.
CHART_COLORS = COLORS
MEDIAN_COLOR="#253f52"
SHORT = {"크리스마스·빛": "크리스마스·빛", "해맞이·송년": "해맞이·송년", "전통·먹거리": "전통·먹거리", "눈·얼음": "눈·얼음"}
REGION_SHORT = {"서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천", "경기도": "경기", "강원특별자치도": "강원", "충청남도": "충남", "충청북도": "충북", "전북특별자치도": "전북", "전남광주통합특별시": "전남광주", "경상북도": "경북", "경상남도": "경남", "제주특별자치도": "제주"}
REGION_SHORT.update({"대전광역시":"대전","울산광역시":"울산","세종특별자치시":"세종"})


def styled(fig, height=320):
    fig.update_layout(template="plotly_white", height=height, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font={"family": FONT, "size": 14, "color": INK},
                      margin={"l": 42, "r": 22, "t": 12, "b": 42}, legend={"orientation": "h", "x": 0, "y": 1.12, "font": {"size": 13}}, hoverlabel={"font": {"family": FONT, "size": 14}})
    fig.update_xaxes(zeroline=False, gridcolor="rgba(70,55,35,.13)",tickfont={"size":14},automargin=True)
    fig.update_yaxes(zeroline=False, gridcolor="rgba(70,55,35,.13)",tickfont={"size":14},automargin=True)
    return fig


def empty(message="선택한 조건의 등록 축제가 없습니다.<br>지역·테마·기간 조건을 넓혀 보세요.", height=320):
    fig = styled(go.Figure(), height)
    fig.add_annotation(x=.5, y=.5, xref="paper", yref="paper", text=message, showarrow=False, font={"size": 14, "color": MUTED})
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def region_bar(data):
    if data.empty:
        return empty(height=420)
    counts = data.groupby(["sido", "theme"]).size().reset_index(name="count")
    order = data.groupby("sido").size().sort_values(ascending=False, kind="stable").index.tolist()
    fig = go.Figure()
    for theme in THEMES:
        part = counts[counts.theme.eq(theme)].set_index("sido")
        values = [int(part.loc[s, "count"]) if s in part.index else 0 for s in order]
        if not sum(values):
            continue  # 선택되지 않은 테마는 범례에서도 뺀다.
        fig.add_trace(go.Bar(x=values, y=[REGION_SHORT.get(s, s) for s in order], name=theme, orientation="h", marker_color=CHART_COLORS[theme],
                            customdata=[[s, theme] for s in order], hovertemplate="%{customdata[0]} · %{customdata[1]}<br>%{x}건<extra></extra>"))
    styled(fig, 420)
    fig.update_traces(marker_line_color="white", marker_line_width=1)
    fig.update_layout(barmode="stack", showlegend=True, margin={"l": 78, "r": 28, "t": 52, "b": 56}, bargap=.34, clickmode="event+select",
                      legend={"orientation": "h", "x": 0, "y": 1.02, "xanchor": "left", "yanchor": "bottom", "traceorder": "normal",
                              "font": {"size": 14}, "itemclick": False, "itemdoubleclick": False, "title": {"text": "테마 "}})
    # 지역 이름이 자리 부족으로 건너뛰어지지 않게 모든 눈금을 고정
    labels = [REGION_SHORT.get(s, s) for s in order]
    fig.update_yaxes(autorange="reversed", showgrid=False, tickmode="array", tickvals=labels, ticktext=labels)
    fig.update_xaxes(title_text="등록 축제 수(건)", dtick=1, range=[0, max(1, int(data.groupby("sido").size().max()))+.65])
    return fig


def duration_strip(data):
    if data.empty:
        return empty(height=420)
    fig = go.Figure()
    annotations = []
    for idx, theme in enumerate(THEMES):
        part = data[data.theme.eq(theme)].sort_values(["duration_days", "event_id"]).copy()
        if part.empty:
            continue
        # Deterministic small offsets reveal equal-duration records. x remains
        # the exact integer registered duration; only the categorical y jitters.
        offsets = part.groupby("duration_days").cumcount()
        sizes = part.groupby("duration_days")["event_id"].transform("size")
        y = [idx*1.5 + ((int(i)-(int(n)-1)/2)*min(.2,.88/max(int(n),1)) if n>1 else (position%3-1)*.18) for position,(i,n) in enumerate(zip(offsets,sizes))]
        fig.add_trace(go.Scatter(x=part.duration_days.tolist(), y=y, mode="markers", name=theme, marker={"size": 12, "color": CHART_COLORS[theme], "opacity": .75, "line": {"color": "white", "width": 1}},
            customdata=part[["event_id", "축제명", "sido"]].values.tolist(), hovertemplate="<b>%{customdata[1]}</b><br>%{customdata[2]}<br>등록기간 %{x}일<extra></extra>"))
        median = float(part.duration_days.median())
        fig.add_trace(go.Scatter(x=[median], y=[idx*1.5], mode="markers", showlegend=False, marker={"symbol": "diamond", "size": 19, "color": MEDIAN_COLOR, "line": {"color": "white", "width": 2}},
                                hovertemplate=f"{theme}<br>중앙값 {median:g}일 · {len(part)}건<extra></extra>"))
        annotations.append({"x": 1.02, "y": idx*1.5, "xref": "paper", "yref": "y", "text": f"{median:g}일 · {len(part)}건", "xanchor": "left", "yanchor": "middle", "yshift": 0, "showarrow": False, "font": {"size": 14, "color": MUTED}})
    styled(fig, 420)
    fig.update_layout(showlegend=False, annotations=annotations, margin={"l": 118, "r": 110, "t": 42, "b": 58}, clickmode="event+select")
    fig.update_yaxes(range=[5.25,-.75], tickmode="array", tickvals=[i*1.5 for i in range(4)], ticktext=THEMES, showgrid=False, fixedrange=True, ticklabelstandoff=10)
    # 1–2일 행사와 30–90일 행사가 함께 있어 선형 축에서는 단기 행사가 한 점으로 뭉친다.
    # 로그 눈금으로 펼치고, 실제 일수를 눈금 글자로 그대로 보여 준다.
    ticks = [1, 3, 7, 14, 30, 90]
    longest = max(10, int(data.duration_days.max()))
    fig.update_xaxes(type="log", tickangle=0, title_text="전체 등록기간(일, 로그 눈금) · ◆ 중앙값",
                     range=[math.log10(.75), math.log10(longest*1.35)], tickvals=[t for t in ticks if t <= longest*1.35], ticktext=[f"{t}일" for t in ticks if t <= longest*1.35])
    for x0, x1 in [(.75, 3.5), (14.5, longest*1.35)]:
        fig.add_vrect(x0=x0, x1=x1, fillcolor="#8a7d6a", opacity=.07, line_width=0, layer="below")
    fig.add_annotation(x=math.log10(1.6), y=1, xref="x", yref="paper", text="단기 1–3일", showarrow=False, yshift=12, font={"size": 13, "color": MUTED})
    fig.add_annotation(x=math.log10(min(longest*1.35, 40)), y=1, xref="x", yref="paper", text="장기 15일+", showarrow=False, yshift=12, font={"size": 13, "color": MUTED})
    return fig


def overlap_line(data, context):
    if data.empty:
        return empty(height=420)
    overlap = daily_overlap(data, context)
    fig = go.Figure(go.Scatter(x=overlap.date, y=overlap["count"], mode="lines+markers", line={"color": "#4a4238", "width": 3, "shape": "hv"}, marker={"size": 4}, fill="tozeroy", fillcolor="rgba(74,66,56,.08)",
                              hovertemplate="%{x|%Y-%m-%d}<br>등록기간 겹침 %{y}건<extra></extra>"))
    styled(fig, 420)
    for day, label, color in [("2026-12-25", "12/25", "#bd3853"), ("2027-01-01", "1/1", "#b97b20")]:
        d = pd.Timestamp(day)
        if DATE_GRID[context["lo"]] <= d <= DATE_GRID[context["hi"]]:
            fig.add_vline(x=d.timestamp()*1000, line_dash="dot", line_color=color, line_width=1)
            fig.add_annotation(x=d, y=1, xref="x", yref="paper", text=label, showarrow=False, yshift=11,
                               xanchor="right" if label == "12/25" else "left", xshift=-3 if label == "12/25" else 3,
                               font={"size": 13, "color": color})
    begin, finish = DATE_GRID[context["lo"]].to_pydatetime(), DATE_GRID[context["hi"]].to_pydatetime()
    padding = timedelta(hours=12)
    fig.update_xaxes(title_text="선택한 여행 기간(날짜)", tickformat="%m/%d", range=[begin-padding, finish+padding], showgrid=False)
    peak=max(1,int(overlap['count'].max()))
    fig.update_yaxes(title_text="등록기간 겹침(건)", range=[0,peak*1.2], dtick=max(1,math.ceil(peak/6)))
    fig.update_layout(margin={"l": 54, "r": 26, "t": 30, "b": 58}, hovermode="x unified", showlegend=False)
    return fig
