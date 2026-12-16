# Smart Fuzzer 시연 화면 · 2026년 12월 14일

[검증 보고서](REPORT.md) · [비용 비교](results/c1.csv) · [시간 초과 민감도](results/timeout_sensitivity.csv) · [+cov 반입](results/imports.csv) · [발표용 그래프](results/cost_reduction.png) · [대시보드 실행 방법](../../README.md)

**실험 결과 설명에는 MuJS 화면 11장**을 사용합니다. 크래시와 실시간 갱신을 보여 주는 calc 화면 2장은 **합성 시연 자료**입니다. PNG를 열어 원본 해상도로 확인할 수 있습니다.

## 변경 전후

| 이전 화면 · `d99de1b` | 최종 화면 · `4e90796` |
| --- | --- |
| [![이전 개요](comparison/before_overview.png)](comparison/before_overview.png) | [![최종 개요](comparison/after_overview.png)](comparison/after_overview.png) |

두 화면 모두 실제 MuJS M5 05회차의 첫 화면입니다. 동일한 1920 × 1080 영역에서 상단 지표와 그래프 배치를 비교할 수 있습니다.

## 전체 페이지

| 화면 | 한국어 | 영어 | 데이터와 용도 |
| --- | --- | --- | --- |
| 실험 개요 | [01 한국어](ko/01_overview_ko.png) | [01 English](en/01_overview_en.png) | 실제 MuJS M5 05회차. 비용, 호출, Edge 추정치, 토큰과 반입 요약 |
| LLM 호출 분석 | [02 한국어](ko/02_analytics_ko.png) | [02 English](en/02_analytics_en.png) | 실제 05회차. 호출 분포와 Roadblock별 사용량 등 내부 분석 |
| 실험 비교 | [03 한국어](ko/03_comparison_ko.png) | [03 English](en/03_comparison_en.png) | 실제 MuJS M5 01~05회차. M5 필터를 적용한 반복 실행 비교. 기준선과의 비용 비교는 보고서 참조 |

## 발표용 상세 화면

| 화면 | 자료 | 촬영 범위와 해석 |
| --- | --- | --- |
| [04 Edge 그래프](ko/04_coverage_detail_ko.png) | 실제 MuJS 05 | 확대. AFL Bitmap에서 추정한 Edge 추이. 공식 P1은 미측정 |
| [05 누적 비용과 토큰](ko/05_cost_detail_ko.png) | 실제 MuJS 05 | 확대. 호출 누적 비용과 토큰 구성 |
| [06 +cov 반입](ko/06_import_detail_ko.png) | 실제 MuJS 05 | 확대. +cov가 발생한 호출 26회와 입력 75개 |
| [07 크래시와 입력 상세](ko/07_crash_detail_ko.png) | **합성 calc** | 전체 페이지. 모의 기록 2건과 펼친 예시 텍스트. 실제 크래시 증거로 사용할 수 없음 |
| [08 실시간 모니터링](ko/08_live_monitoring_ko.png) | **합성 calc** | 첫 화면. 60분 고정 시간축과 5초 자동 갱신 후 상태. 실제 실행 시간과 무관 |

## 촬영 조건

- Chromium 156.0.8078.79에서 로컬 읽기 전용 서버를 사용했습니다. 일반 화면은 1920 × 1080 기준이며 전체 페이지는 내용 높이까지 포함합니다. 04~06은 폭 850 CSS 픽셀의 반응형 화면에서 해당 패널을 3.5~4배 픽셀 밀도로 촬영했습니다.
- 실제 자료는 종료된 실험의 사본입니다. 이전 화면을 제외한 구현 기준은 `4e90796280c84df7eefebd73d4a3b4148755be7e`입니다. [재시작 예외](../../../eval/mujs_restart.json)는 M5의 두 커밋에만 적용합니다.
- 공개용 비교 화면에서 코어, 시드 경로, 장비 셀을 촬영 시점에만 가렸습니다. 원본과 API 응답은 유지했습니다. 합성 화면에는 ‘합성 시연’과 ‘합성 실험 자료’가 표시됩니다.
- 이전 스크린샷은 [기존 대시보드 문서](../../README.md)에 남아 있습니다.
