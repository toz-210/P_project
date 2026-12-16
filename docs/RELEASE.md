# 최종 제출 통합 검증 · 2026-12-16

## 구성과 근거

| 역할 | 브랜치 | 입력 SHA |
|---|---|---|
| 공통 조상 | main | `6160b75ed05c6f8992a2b30688158466913b7c2e` |
| B6 승인 정책 | fix/eval-final-demo | `ca44f27167b31cb5d5dd54487fb645bf3f4b64fc` |
| 제출 표와 화면 | verify/final-p1 | `e4632b501701d7937092f5e901b88d3bfff06a89` |
| A 시스템 및 결정 | feat/m5-size-cap | `954cf7b5db33f7ad5da7ad4f286c5d9d271f3586` |

두 B 브랜치의 공통 조상은 `a78874b`다. ca44f27에서 시작해 e4632b5를 병합한 `1024d22`에서 먼저 정책과 자료를 맞췄다. 이후 A의 변경을 병합한 `e6fc6b5`에서 실행 코드 검증을 진행했다. 제출 SHA는 최종 문서 커밋을 포함해 인계 기록에서 확인한다.

| 충돌 | 처리와 근거 |
|---|---|
| eval/stats.py | 두 버전의 MuJS·jq 승인 집합과 검정식을 대조했다. calc 01과 기존 재시작 쌍을 구분하는 ca44f27 구현을 유지했다. |
| eval/tests/test_submission.py | jq 3→5회 인계 검사는 기존 두 대상 파일을 사용한다. 전체 승인·가드·calc 검사는 세 대상 파일을 사용한다. |
| eval/FINAL_STUDY.md | 두 대상 자료와 세 대상 최종 분석의 재현 절차를 구분하고 이전 재시작 제한을 명시했다. |
| project_docs/STATUS.md | 양쪽 병합에서 팀별 기록을 함께 남겼다. 변경된 표본 수와 이전 계획은 날짜로 구분한다. |

[승인 파일](../eval/final_reviewed_commits.json)은 대상별 40자리 SHA, [기존 파일](../eval/final_commits.json)은 두 반복 대상, [재시작 파일](../eval/mujs_restart.json)은 MuJS M5 두 커밋에 한정된다. 실행 ID 중복·장비·시드·측정 서명·종료 조건 검사는 그대로다. 비교 승인과 원본 인증 상태는 별개다.

## 결과 대조

1. [검산기](../eval/reports/submission/reproduce/verify.py)는 게시 표·JSON·본문·그림, 비교군 9개, 검정 6건, 별도 보조 평가 60쌍을 확인했다.
2. 이미 분리해 둔 종료 사본을 읽고 기존 B4 결과로 [최종 비교](../eval/reports/final_b6/README.md)를 재실행했다. 33개 ID, 커밋과 시간, 실행별 8항목 총 264개 값, 9개 그룹 평균과 여섯 검정의 U·p·Â12가 일치했다. PNG 33장 형식을 확인했고 공개 파일 12개(CSV 2개, JSON 1개, PNG 9개)가 바이트 단위로 일치했다.
3. 같은 사본으로 [기존 인계 절차](../eval/reports/submission/verification.md)의 refresh.sh, offline.py, pack.py를 실행했다. C1–C5, P1, P6, E2, 비용 민감도와 호출·입력 보조 통계를 포함한 CSV 15개와 JSON 2개가 동일했다. [제외 원장](../eval/reports/submission/tables/final_excluded_runs.csv)은 별도 수동 검토 자료로 보존했다.
4. B1 로그와 B2 비용, B3 화면 데이터, B4 기존 서명과 입력 해시, B5 실행 기록을 대조했다. 호출 메타데이터 5,118건의 모델 및 토큰 불일치 0건, 큐 83,132건의 해시 불일치 0건이었다. 원자료나 B4 입력을 실행하지 않았다.

| 대상 | 그룹별 n | C1 절감 | P1 유지 | 양측 p (C1 / P1) | Â12 (C1 / P1) |
|---|---:|---:|---:|---|---|
| MuJS | 5 | 64.18% | 110.95% | 0.00794 / 0.03175 | 0 / 0.92 |
| jq | 5 | 46.02% | 100.09% | 0.00794 / 0.03968 | 0 / 0.84 |
| calc | 1 | 판정 보류 | 판정 보류 | 해당 없음 | 해당 없음 |

Smart Fuzzer를 첫 집단으로 두고 독립 실행별 양측 순열 검정을 적용했다. 다중 비교 보정은 없다. 비용 30% 이상 절감과 최종 분기 95% 이상 유지는 MuJS와 jq 모두 충족했다. calc의 AFL 기준 고유 크래시는 AFL 229, HyLLfuzz 167, Smart 118이다. 사례 1건씩이며 서로 다른 취약점 개수를 뜻하지 않는다.

**E2는 실행 시간 조건을 함께 적는다.** MuJS AFL 04의 실제 시간은 14,400초, 다른 네 건은 14,401초다. 2초 허용 최종 B6는 AFL 5회 기준 HyLLfuzz 158.44, Smart 685.14분기/USD다. 기존 엄격 일치 인계표는 4회 기준 159.73, 688.73이다. jq는 양쪽 모두 1.64, 3.54다. 재현 시 두 조건의 원래 값을 각각 확인했다. C1과 P1 판정은 동일하다.

## 검사 범위

Debian 13, Python 3.12.14, Pillow 13.0.0, Matplotlib 3.10.8과 Chromium을 사용했다. 아래 명령은 저장소 루트에서 실행했다.

```bash
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -f -v hyllfuzz/agent/tests
python3 -m unittest discover -f -v scripts/tests
python3 eval/reports/submission/reproduce/tests.py
python3 dashboard/tests/browser_smoke.py --browser /usr/bin/chromium
python3 eval/reports/submission/reproduce/verify.py
```

- 모의 에이전트 179건, 가짜 실행기를 사용한 스크립트 13건, 평가 및 대시보드 203건이 통과했다. B4 모의 재생 12건은 별도 확인 시 bubblewrap 격리 불가로 건너뛰었다. 실제 계측 테스트 1건은 제외했다.
- 합성 로그로 Chromium 세 화면·네 너비, 한영 전환, 불완전 로그, 수동·자동 갱신을 확인했다. [종료 자료 화면 검사](../eval/reports/submission/reproduce/capture.py)에서 33건 모두 완료와 P1을 확인했다. 두 대상의 목표 비율, calc 경로·크래시, 콘솔 오류 0건을 확인했다. 화면의 시간 비교는 엄격하므로 E2 제출 수치는 B6를 따른다.
- 새 Python 가상환경과 Git 추출본에서 게시 검산, 합성 로그·비용·B6 처리 및 로컬 API를 확인했다. 새 Linux 컨테이너는 파일 개수 한도로 시작되지 않았다. Ubuntu 전체 빌드, 실계정 인증, 신규 실험과 gcovr 재측정은 미검증이다.

## 제출 전 확인

- 담당 A가 설치 초안의 경로, 의존성, 대상 버전, 보안 검토 조치 상태를 확인한다. 초기 문서에 적힌 단일 실험 커밋으로 모든 실행을 설명하지 않는다.
- 개별 종료 코드가 없는 12건, jq 04·05 큐 시각, 시간 초과 집계 범위는 [인계 한계](../eval/reports/submission/verification.md)를 함께 제시한다. P1은 최종값만 있어 P2와 E1은 산출하지 않는다.
- [부록 A](APPENDIX_A.md)는 단일 다운로드와 공통 환경을 한 번만 명시한다. 수동·반복 실행 예시는 담당 문서로 연결하고, 시스템 구성도는 4장, 결과 해석은 5장, 원자료 명세·통계 상세는 부록 B에 둔다.
