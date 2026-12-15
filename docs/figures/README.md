# 발표 및 보고서 그림 목록

[분석 본문](../../eval/reports/submission/chapter05.md) · [검증 및 재현](../../eval/reports/submission/verification.md) · [설명용 그림 근거](diagram_source_notes.md)

## 4장 · 종료 사본을 연결한 실제 화면

2026-12-15 Chromium 156, 한국어, 가로 1,920px, 배율 1. 원본 화면에서 시연 영역만 캡처했다. 실험 진행 도중의 녹화 프레임은 없다. 모든 데이터는 종료 사본에서 읽었고 합성 데이터는 포함하지 않았다. 생성 방법은 [capture.py](../../eval/reports/submission/reproduce/capture.py)에 있다.

| 번호 · 위치 | 그림 제목과 경로 | 본문 요점 · 권장 캡션 | 보고서 / 발표 |
|---|---|---|---|
| 4-1 · 단일 실행 | [jq 전체 개요](chapter04/jq_overview.png) | jq-smart-m5_05에서 185회 호출과 누적 환산 비용, 토큰·반입 수를 함께 확인했다. 실시간 지표의 종료 시점 화면이다. | 필수 / 사용 |
| 4-2 · 모니터링 | [calc 개요 상단](chapter04/calc_overview.png) | calc-smart-01의 저장 크래시 118건과 Edge 추정치. 이 곡선은 gcovr P1과 구분한다. | 권장 / 사용 |
| B-1 · 검산 | [MuJS 실험 비교](chapter04/mujs_comparison.png) | mujs-smart-m5_05 선택. 비교 카드의 누계와 B6의 평균 비율을 구분한다. 실제 시간 일치 조건으로 AFL 4건이 표시된다. | 권장 / 보조 |
| B-2 · 검산 | [jq 실험 비교](chapter04/jq_comparison.png) | jq-smart-m5_05 선택. 5회씩 비교한 비용 절감률과 유지율이다. | 권장 / 보조 |
| B-3 · 검사 | [분석 및 검사 출력](appendix/verification.png) | 종료 사본 재분석 및 자동 검사의 실제 출력 발췌를 Chromium에서 열었다. | 권장 / 보조 |

## 5·6장 · 제출용 그래프

[figures.py](../../eval/reports/submission/reproduce/figures.py)로 [확정 CSV](../../eval/reports/submission/tables)를 읽어 각각 PNG(320 DPI)와 SVG를 생성했다. 5-1~4의 막대와 수치는 실행 평균이며 점 하나는 독립 실행 하나다. 같은 값은 좌우로 분리했다. 오차막대는 없다. 5-4는 종류별 토큰 수를 숫자와 밑줄 길이로 표시했다. 비용은 USD, P1은 최종 분기 커버리지다.

| 번호 · 위치 | 제목과 경로 | 근거 표 | 본문 요점 · 권장 캡션 | 보고서 / 발표 |
|---|---|---|---|---|
| 5-1 · 5.2 | [평균 비용과 분포](chapter05/02_C1_usd.png) · [SVG](chapter05/02_C1_usd.svg) | final_run_metrics | 두 대상 모두 Smart Fuzzer의 5회 비용은 모두 HyLLfuzz보다 낮았다. | 필수 / 사용 |
| 5-2 · 5.2 | [최종 커버리지와 분포](chapter05/03_P1_percent.png) · [SVG](chapter05/03_P1_percent.svg) | final_run_metrics | MuJS의 분기 수 차이는 크고 jq의 차이는 작았다. | 필수 / 사용 |
| 5-3 · 5.3 | [LLM 호출 수](chapter05/04_C3_calls.png) · [SVG](chapter05/04_C3_calls.svg) | final_run_metrics | 시간 초과와 오류를 포함해 집계한 실행당 호출 수다. | 권장 / 사용 |
| 5-4 · 5.3 | [토큰 구성](chapter05/06_tokens.png) · [SVG](chapter05/06_tokens.svg) | final_run_metrics | 입력의 캐시 쓰기·읽기와 일반 입력을 분리했다. | 권장 / 보조 |
| 5-5 · 5.5 | [M5 오프라인 비교](chapter05/07_offline.png) · [SVG](chapter05/07_offline.svg) | final_m5_offline | 동일한 60문제에서 새 Edge가 관측된 비율이 35%에서 90%로 달라졌다. | 권장 / 사용 |
| 5-6 · 5.6 | [calc 사례](chapter05/05_calc.png) · [SVG](chapter05/05_calc.svg) | final_run_metrics | 비교군별로 1회씩 관측한 P1과 P6이다. 데모는 제외했다. | 필수 / 사용 |
| 6-1 · 결론 | [비용 절감과 분기 유지 목표](chapter05/01_goals.png) · [SVG](chapter05/01_goals.svg) | final_objectives | 점선은 각각 30%, 95%다. MuJS와 jq 모두 사전 기준을 충족했다. | 필수 / 사용 |

## 촬영 상태와 남은 자료

- 이전 [두 언어 화면](../../dashboard/docs/20261214/README.md)은 개발 이력용이다. 이전 합성 시연 화면은 공식 수치의 근거에서 제외했다.
- 실제 동작 중인 Smart Fuzzer 터미널과 시연 영상은 이번 자료에 없다. A가 보관한 calc demo_01 녹화에서 실행명이 보이는 대시보드와 누적 비용이 바뀌는 두 프레임을 원본 해상도로 내보내고 영상 시각과 ‘데모, 공식 실험 제외’를 적는다. 터미널은 기존 녹화에 있는 경우에만 사용자 경로와 민감한 내용을 제외한 상태 영역을 쓴다. 추가 실행은 필요 없다.
- 설치 당시 화면은 미전달이다. 부록에는 실제 검증 명령과 결과를 제공했다. 크래시 재현 화면과 오류 원문은 공개하지 않고 집계표로 제시했다. 필요하면 담당자가 검토한 비식별 집계 화면을 추가한다.
- 시간대별 P1은 자료가 없다. 목표선과 분포는 통합 그림으로 제공하며 내부 판정 비용, 민감도, +cov는 표로만 제시한다.

## 3·4장 · 추가 설명 그림

필수 자료 게시 후 제작했다. 화면 캡처와 구분되는 설명용 도식이다. [근거 자료](diagram_source_notes.md)와 [생성 스크립트](diagrams/draw.py)를 제공한다. 저장소 최상위에서 `python3 docs/figures/diagrams/draw.py "$WORK/diagrams"`로 PNG 320 DPI와 SVG를 생성한다.

| 번호 · 위치 | 제목과 경로 | 핵심 내용 · 권장 캡션 | 보고서 / 발표 |
|---|---|---|---|
| 3-2 · 방법 차이 | [호출과 입력 집계](diagrams/units.png) · [SVG](diagrams/units.svg) | MuJS 5회 합계에서 Smart Fuzzer는 +cov 입력 576개와 해당 호출 238회를 구분한다. final_run_metrics.csv 기반이다. | 권장 / 사용 |
| 4-3 · 구성요소 | [실험 기록의 전달 구조](diagrams/architecture.png) · [SVG](diagrams/architecture.svg) | 대시보드 실행 누계와 종료 후 비교 집계는 같은 실행 기록을 사용한다. | 권장 / 사용 |
| 4-4 · 평가 도구 | [B1~B6 검증 과정](diagrams/validation.png) · [SVG](diagrams/validation.svg) | 조건과 측정값을 실행 ID로 연결한다. 화살표는 자료 대조 순서를 뜻한다. | 권장 / 사용 |
