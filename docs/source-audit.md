# 데이터 출처 1차 검증 (2026-12-07)

## 메트라이프 공식 공시
- 대상 상품: insProdSeq=10964. 사용자가 제공한 수익률 상세 URL 직접 조회는 현재 웹 조회 도구에서 실패했다. 실제 상품명, 펀드 목록 및 일별 기준가 행은 미확인.
- 기준가 목록: https://brand.metlife.co.kr/pn/paReal/retrieveVrinsPaBprcPcndList.do — 검색 색인에서 상품별 기준가 조회 메뉴 확인.
- 다른 상품의 수익률 상세: https://brand.metlife.co.kr/pn/paReal/retrieveVrinsPaYieldPcndSearch.do?insProdSeq=5604&pageIndex=8 — 펀드 선택 및 기간 검색 UI 확인. 대상 상품과 동일하다고 가정하지 않는다.

## 공식 보조 경로
- https://www.data.go.kr/data/15094793/openapi.do 금융위원회 변액보험기본정보: 무료 API, 회사/펀드코드 및 기준일 범위 검색 가능. 상세 설명상 월 1회, 익월 초 전월말까지 공개되므로 당일 자동 갱신의 단독 출처로 부적절. 실제 과거 일별 행 존재 및 커버리지는 인증키를 이용한 조회 후 판정한다.
- https://pub.insure.or.kr 생명보험협회 공시실: 대체 일별 데이터 후보. 실제 요청 규격 및 이용 조건 미확인.

## 합격 조건
1. 대상 상품의 펀드코드·명칭 확인, 중복 명칭 분리.
2. 최근 3개 달력연도(2024~2026년) 실제 일별 기준가 확보. 2024년 연초 대비 기준 계산용으로 2023년 마지막 유효 기준가만 추가 확보. 매년 표시 연도 자동 전환. 최근 3년 기간 수익률에 필요한 시작값이 없으면 데이터 부족으로 표시.
3. 신규 펀드의 전년도 말 기준가가 없으면 해당 연도 YTD 미산출; 설정 이후 수익률은 별도 지표.
4. 공식 공시 일자 및 기준가 대조, 결측 및 공시 시차 표시.
5. 수집과 재배포 이용 조건 확인 후 운영 자동화.

현재 실제 기준가 수집 성공 및 과거 이력 확보는 미확인. 기존 주식 분석 저장소 수정 없음.

## GitHub Actions 실측 (2026-12-07 15:28 KST)
- 실행 47764025928, job 146444929425. 스크립트 문법 검사 통과.
- 기준가 목록과 지정 상품 수익률 상세 URL 모두 HTTP 302 오류로 종료. 리디렉션 원인은 추가 확인 필요. 정상 표 및 일별 기준가 수집 0건. 실행 단계 성공은 데이터 수집 성공을 의미하지 않는다.
- 생명보험협회 공시실을 보조 경로로 검토하고, 공공데이터포털 API는 인증키 필요 및 월별 공개 지연으로 과거 이력 보완 후보로 유지한다.
- 2024~2026년 범위와 2023년 말 기준가만 확보하는 정책 유지. 실제 데이터 공개 및 평일 운영 자동화는 검증 전 보류.

## 2차 검증 (2026-12-07 15:35 KST)
- Actions 47764948242: 메트라이프 홈페이지, 기준가 목록, 대상 상품 수익률 모두 HTTP 302 /error/info.html. 접근 제한의 구체적 원인은 미확정. 우회하지 않음.
- 생명보험협회 https://pub.insure.or.kr/ HTTP 200, 공개 홈페이지 HTML 확보. 상품비교공시 > 변액보험 > 상품별 펀드운영현황/상품별 과거수익률/펀드현황 메뉴 확인. 상세 조회 규격·실제 NAV는 미확인.
- 금융위원회 변액보험 API https://www.data.go.kr/data/15094793/openapi.do 무료, 이용허락범위 제한 없음 표기, 서비스키 필수, 회사/펀드/날짜 필터 제공. 설명상 월초 갱신. 인증키 없는 실제 호출 미검증. 일별 과거 행 제공 범위 미확정.
- KOSPI: KRX API https://openapi.krx.co.kr/contents/OPP/INFO/service/OPPINFO004.cmd 일별 지수 자료 2010년부터. 금융위원회 지수 API https://www.data.go.kr/data/15094807/openapi.do 무료 조회이나 제3자 제공/재배포 제한, 상업적 이용 금지. 공개 상담용 사이트에 해당 API 데이터 업로드하지 않음.
- S&P 500: https://fred.stlouisfed.org/series/SP500 조회 후보이나 FRED의 S&P 저작권 안내상 재현에 사전 서면 허가 필요. https://fred.stlouisfed.org/legal/ . 무료 공개 재배포 가능 출처 미확정. 두 지수 모두 정식 연동 보류; 기존 모델 인증키/자료 공유 금지.
- 계산 모듈 scripts/returns.py: 합성 데이터 단위 테스트 7/7 통과(Actions 47765015125). 전년도 말 기준, 누락, 중복, 미래 날짜 제한, 기간 수익률 및 연도 전환 검증. 10일 허용 간격은 잠정 정책으로 실제 공시 달력 확인 필요. 실데이터 대조 및 운영 검증 미완료.

## 3차 검증 (2026-12-07)
- Actions 47765894248: 생명보험협회 fundDay/list.do, prodFund/list.do, pastProfit/list.do HTTP 200. 기준가격은 fundDay 목록에 존재하며 pastProfit은 보험료 대비 상품 수익률로 펀드 수익률과 혼용 금지.
- Actions 47766016823: 조사 스크립트 정규식 오류 발생. 수정 후 47766174616에서 HTTP 200 및 검색 양식 확인. fundDay/list.do에 search_stdYmd, search_memberCd, pageIndex, pageUnit; 공개 HTML에서 fundInfoViewPopup.do와 excelDownload.do 확인. 상품별 펀드 조회 profitViewPopup.do도 확인. 실제 대상 상품·펀드코드 매핑 및 날짜별 NAV 추출은 아직 미검증.
- scripts/build_dataset.py 및 scripts/test_dataset.py: Actions 47766236561에서 수익률 테스트 7건 + 데이터셋 테스트 6건 모두 통과. 테스트는 합성 데이터, 실제 관측값 없음. 공개 이용 승인 입력값은 운영자의 확인을 요구하는 표시이며 법적 허용을 자동 검증하지 않음.
