# ❄️ 겨울 축제 탐색 대시보드

Dash로 만든 겨울 축제 탐색 및 기간·지역 비교 대시보드

날짜와 지역, 테마를 선택하면 지도와 목록에서 조건에 맞는 축제를 확인할 수 있습니다. 분석 탭에서는 지역별 축제 수, 테마별 운영 기간, 여러 축제가 겹치는 날짜를 비교합니다.

## 실행 준비

1. `python -m pip install -r requirements.txt`로 필요한 패키지를 설치합니다.
2. `data/` 폴더에 정제된 축제 목록 `winter_festivals_clean.csv`와 품질 보고서 `quality_report.json`을 넣습니다. 상세 소개를 표시하려면 `detail_summaries.csv`도 같은 폴더에 넣습니다.
3. `python app.py`를 실행하고 터미널에 표시되는 주소를 엽니다.

저장소에는 코드와 화면 구성 파일이 들어 있습니다. 실행에 필요한 데이터 파일은 별도로 준비해야 합니다.

## 데이터 출처

- [전국문화축제표준데이터](https://www.data.go.kr/data/15013104/standard.do)
- [한국관광공사 국문 관광정보 서비스](https://www.data.go.kr/data/15101578/openapi.do)
