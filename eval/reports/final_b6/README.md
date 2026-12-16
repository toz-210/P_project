# B6 최종 비교 검증 · 2026-12-16

종료한 4시간 실험 33건을 기존 B6로 다시 집계했다. 독립 표본은 실행 1회다.
MuJS와 jq는 AFL, HyLLfuzz, Smart Fuzzer(M5) 각 5회, calc는 각 1회다.
아래 목표와 검정은 Smart Fuzzer를 HyLLfuzz와 비교한 결과다.

| 대상 | 그룹별 n | C1 비용 절감률 | C1 양측 p | P1 유지율 | P1 양측 p | C1 / P1 판정 |
|---|---:|---:|---:|---:|---:|---|
| MuJS | 5 | 64.18% | 0.008 | 110.95% | 0.032 | met / met |
| jq | 5 | 46.02% | 0.008 | 100.09% | 0.040 | met / met |
| calc | 1 | — | — | — | — | undetermined / undetermined |

| 대상 | C1 평균 USD (HyLLfuzz → Smart) | P1 평균 분기 커버리지 (AFL / HyLLfuzz / Smart) | C1 U / Â12 | P1 U / Â12 |
|---|---|---|---|---|
| MuJS | 4.082222 → 1.462187 | 42.61% / 53.23% / 59.06% | 0 / 0.00 | 23 / 0.92 |
| jq | 5.867619 → 3.167310 | 21.98% / 22.10% / 22.13% | 0 / 0.00 | 21 / 0.84 |
| calc | 1.132399 → 1.108709 | 22.23% / 24.93% / 24.21% | — | — |

- C1은 기록 토큰의 프로젝트 단가 환산액이다. 절감률은 100 × (1 − Smart 평균 / HyLLfuzz 평균)으로 구하며 30% 이상이 목표다. 그림의 정규화 비용은 참고값이다.
- P1은 기존 gcovr의 최종 분기 측정값이다. 대상별 분모 일치를 확인한 뒤 반올림 전 평균 분기 수의 비율 × 100을 사용한다. 95% 이상 유지가 목표다. jq의 차이는 약 0.02%p다.
- Mann–Whitney U는 Smart가 첫 집단이다. 동률은 평균 순위로 계산하고 5 대 5의 라벨 배치 252개로 양측 순열 검정을 수행했다. Â12는 Smart 값이 더 클 확률에 동률 확률의 절반을 더한다. 비용은 작을수록, 커버리지는 클수록 유리하다.
- 유의수준은 0.05이며 기존 방식대로 다중 비교 보정은 없다. 표본이 작고 95% 유지 판정은 서술적 기준이므로 통계적 비열등성을 입증하지 않는다. calc에서는 Smart의 최종 분기 수가 더 적었다. 사례 1회로 통계적 우위를 판단할 수 없다.

## 제출 자료

[비교표 CSV](artifacts/comparison.csv) · [지표표 CSV](artifacts/presentation.csv) · [요약과 승인 근거 JSON](artifacts/results.json)

| 대상 | 비용 절감 | 커버리지 유지 | 실행별 분포 | E2 |
|---|---|---|---|---|
| MuJS | [PNG](artifacts/C1-07.png) | [PNG](artifacts/C1-08.png) | [PNG](artifacts/C1-12.png) | [PNG](artifacts/C1-14.png) |
| jq | [PNG](artifacts/C2-07.png) | [PNG](artifacts/C2-08.png) | [PNG](artifacts/C2-12.png) | [PNG](artifacts/C2-14.png) |
| calc | — | — | [PNG](artifacts/C3-12.png) | — |

파일명 앞 C1·C2·C3은 이 출력의 집단 ID다. 전체 PNG 33장 중 비교에 필요한 9장을 수록했다.
최종값만 측정한 P1에서 시간별 분기 곡선을 만들지 않았다.

## 비교 근거와 한계

[12월 15일 결정](https://github.com/toz-210/P_project/blob/f220fd926025fa806a63f67eb95f7d0e9a372a33/project_docs/decisions.md)은 MuJS·jq에서 비활성 방법의 코드 변경과 동일 빌드를 검토한 결과다.
실행 시기가 다르고 동일 커밋으로 기준선을 재실행하지 않았다. calc의 두 SHA는 최종 비교 요청 3절에 따라 사례용으로만 승인했다. 실제 calc 세 건은 모두 750b861이다.

| 대상 | AFL | HyLLfuzz | Smart Fuzzer |
|---|---|---|---|
| MuJS | 01–03 4a91fb7, 04–05 2ad51b2 | 3e539c4 | 01 f1f5e0a, 02–05 750b861 |
| jq | 4a91fb7 | 9c8e3e8 | 750b861 |
| calc | 750b861 | 750b861 | 750b861 |

[승인 파일](../../final_reviewed_commits.json)은 40자리 SHA를 명시한다. 옵션을 생략하면 커밋 일치가 필요하다.
[기존 재시작 승인](../../mujs_restart.json)은 MuJS M5 재현 전용이다.
승인된 집단에는 `reviewed commits`를 표시한다. B5 기록이 없는 인계 사본의 출처 표기 `experimental_archive_unverified`는 그대로 남는다.
비교 승인은 원본 인증을 대신하지 않는다. 실행별 커밋과 경고는 로컬 statistics.json에 보존된다.

## 재현

저장소 루트에서 종료 실행 사본과 기존 B4 결과가 있는 ROOT를 지정한다. 출력 두 곳은 새 경로로 지정한다.
PNG에는 Matplotlib이 필요하다. 공개용 추출기는 33개 고유 실행, 세 승인 집단과 지표별 표본 수를 검사하고 B6가 계산한 값을 내보낸다.

```bash
ROOT=/path/to/closed
OUT=final-study-33
python3 -m eval.stats "$ROOT" --final-study --submission --png \
  --reviewed-commits eval/final_reviewed_commits.json \
  --duration-tolerance-sec 2 --output-dir "$OUT"
python3 eval/reports/final_b6/publish.py "$OUT" final-study-public
python3 -m unittest eval.tests.test_submission eval.tests.test_stats eval.tests.test_final eval.tests.test_final_checkpoints
```

[이전 제출 자료](https://github.com/toz-210/P_project/tree/e4632b501701d7937092f5e901b88d3bfff06a89/eval/reports/submission)와 실행별 커밋·시간, C1, 토큰 네 종류와 합계, 호출 수, P1을 대조했다.
33 × 8개 값, 9개 그룹의 주요 평균, MuJS·jq의 비용·토큰·분기 수 검정 U·p·Â12와 목표 판정이 일치했다.

**E2는 MuJS의 AFL 기준 표본이 달라졌다.** 04회차는 14,400초, 나머지는 14,401초였다.
명시한 2초 종료 지연 허용으로 5회 모두 같은 그룹에 들어갔다. 조기 종료는 허용하지 않으며 기본값은 바꾸지 않았다.
AFL 대비 평균 추가 분기 수/USD는 HyLLfuzz 159.73 → 158.44, Smart 688.73 → 685.14다.
jq는 1.64와 3.54로 유지됐다. 이전 결과는 위 제출 커밋에 보존했다.

핵심 72건을 포함해 오프라인 회귀 203건이 통과했다. 입력 재실행 및 실측을 피하려고 ReplayTest와 NativeTest 13건은 제외했다.
합성 데이터로 Chromium 3개 화면·4개 너비를 검증했다. 실제 퍼징, LLM 호출, 커버리지 재측정은 수행하지 않았다.
