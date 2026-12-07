# Q Stone Park Variable Fund Analyzer

메트라이프 변액보험 펀드 고객 상담용 독립 웹 대시보드. 기존 Stock Analyzer와 저장소, 데이터, 배포 및 자동화를 공유하지 않는다.

## 확정 범위
- 라이트그린 반응형 웹, 펀드 및 KOSPI/S&P 500 체크박스, 전체 선택/해제.
- 일별 연초 대비 수익률: 전년도 마지막 공시 기준가 대비. 당해 연도와 직전 3개년 비교.
- 기간별 수익률: 1/3/6개월, 1/3년, 직접 설정. 시작일 기준을 명시.
- S&P 500 기본 USD 가격지수, KOSPI 가격지수. 통화 및 배당 차이 표시.
- 평일 신규 공시 확인, 실패 시 30분 간격 최대 2회 재시도 및 최종 실패 알림. 미공시/결측치를 실제 값으로 꾸미지 않음.
- GitHub Pages / Actions 무료 운영 목표. 데이터 이용·재배포 조건 확인 후 공개 배포. 고객 개인정보 저장 금지.

## 데이터 출처 후보
- 메트라이프 상품 공시: https://brand.metlife.co.kr/pn/paReal/retrieveVrinsPaYieldPcndSearch.do?fndDvsnId=&pageIndex=1&insProdSeq=10964&scd=Y&submitType=
- 지수 출처 및 과거 일별 기준가는 검증 후 확정.

## 현재 상태
초기 저장소 구성 단계. 실제 데이터 수집, 과거 이력, 계산 검증, 자동화, Pages 배포는 미완료. 테스트 데이터는 반드시 예시로 명시하며 운영 데이터에 혼입하지 않는다.
