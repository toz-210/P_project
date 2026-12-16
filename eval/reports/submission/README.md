# Smart Fuzzer · 최종 평가

[통합 검증](../../../docs/RELEASE.md) · [최종 B6 집계](../final_b6/README.md). 아래 표 파일은 기존 인계 당시의 엄격한 실행 시간 조건을 보존한다. 제출용 MuJS E2는 종료 지연 2초를 허용한 AFL 5회 기준을 사용한다.

**MuJS와 jq에서 각각 비용 절감 30% 이상, 분기 커버리지 유지 95% 이상을 충족했다.** MuJS 15건, jq 15건, calc 사례 3건을 확인했다. jq의 오후 04·05를 포함한다. 31건 인계본은 변경 이력으로 보관한다.

| 대상 | 기준선 → Smart 평균 USD | 비용 절감 | 기준선 → Smart 최종 P1 | 유지율 |
|---|---:|---:|---:|---:|
| MuJS | 4.0822 → 1.4622 | 64.18% | 53.23% → 59.06% | 110.95% |
| jq | 5.8676 → 3.1673 | 46.02% | 22.10% → 22.13% | 100.09% |

기준선은 HyLLfuzz다. 각 집단은 독립 실행 5회이며 반올림 전의 평균으로 비교했다. calc에서는 저장 크래시와 최종 분기 수가 기준선보다 작았다. 비교군별 1회라 검정 대상에서 제외했다.

![평균 비용 절감률과 최종 분기 커버리지 유지율](../../../docs/figures/chapter05/01_goals.png)

- 보고서 본문은 [제5장](chapter05.md), [제6장](chapter06.md), [부록 B](appendix_B.md) 순서로 읽는다.
- [그림 목록·캡션](../../../docs/figures/README.md) · [검증 기록과 재현](verification.md) · [해시](inputs.sha256) · [파일 목록](files.txt)
- [회차별 지표](tables/final_run_metrics.csv) · [실행 명세](tables/final_run_manifest.csv) · [제외 사유](tables/final_excluded_runs.csv)
- [비교군 평균](tables/final_summary.csv) · [기술통계](tables/final_descriptive.csv) · [양측 검정](tables/final_statistics.csv) · [목표](tables/final_objectives.csv)
- [비용 구성](tables/final_cost_breakdown.csv) · [민감도](tables/final_sensitivity.csv) · [분기 측정](tables/final_coverage.csv) · [독립 대조](tables/p1_independent.csv) · [E2](tables/E2.csv)
- [오프라인 60쌍](tables/final_m5_offline.csv) · [calc 사례와 데모 구분](tables/final_calc_crashes.csv)
- [통합 JSON](tables/final_results.json) · [검증 요약](tables/final_validation.json)

공식 표에서 제외된 기록은 internal_queue 및 internal_usage에 진단용으로 분리했다. 통합 JSON에도 같은 이름으로 구분한다. 제외 목록과 검증 상태는 별도 파일이다. 산출 불가는 CSV에서 N/A, JSON에서 null로 표시한다. 표의 비용은 소수 넷째 자리, 비율은 둘째 자리, p값은 다섯째 자리를 기본으로 하며 정밀한 검산은 CSV를 사용한다.
