# 최종 검증 기록 및 재현

## 검증 범위

작업 브랜치 verify/final-p1, 시작 시 깨끗한 9d4d58e64868e107e7d50504878fb64be1b52277. 평가 코드 기준 6e879ff, 기존 게시 브랜치 fix/eval-final-demo의 a78874b 이후 이력이다. 원격 main 6160b75와 [A의 954cf7b](https://github.com/toz-210/P_project/blob/954cf7b5db33f7ad5da7ad4f286c5d9d271f3586/project_docs/STATUS.md)를 읽었다. A의 60f7b9f 이후 변경은 STATUS.md에 한정됐다. [평가 지표](https://github.com/toz-210/P_project/blob/954cf7b5db33f7ad5da7ad4f286c5d9d271f3586/project_docs/evaluation_metrics.md), [사고 기록](https://github.com/toz-210/P_project/blob/954cf7b5db33f7ad5da7ad4f286c5d9d271f3586/project_docs/incidents.md), [공식 모드](../../FINAL_STUDY.md) 및 부록의 승인 근거를 사용했다.

이번 변경은 제출용 문서, 표, 그림, 정해진 인계분 전용 집계·대조 스크립트다. 기존 평가 모듈 및 서버, 지표·단가, 퍼저와 실험 스크립트는 수정하지 않았다. 과거 31건을 다시 분석한 결과는 줄바꿈을 제외하면 이전 15개 표와 일치했다. 33건 분석을 새 디렉터리에서 두 번 실행해 기계 판독 결과가 바이트 단위로 같았다.

## 원자료 처리

- 1215 tar.gz의 135,618개 항목, 파일 내용 합계 99,129,575바이트를 순차 검사했다. 절대 경로·상위 이동·중복 경로·링크·특수 파일을 거부했다. 일반 파일과 디렉터리만 있었다. 선택한 파일은 새 위치에만 기록하고 원본 수정 시각을 보존했다. 기존 jq Smart 01~03 및 calc 공식 3건에서 분석 대상 파일 41,927개의 바이트가 일치했다. 구버전에서 시각이 유지된 사본을 사용했다.
- jq 오전 중단본과 오후 완료본은 이름이 유사해 시작 시각, 종료 및 커밋을 대조했다. 04는 14:33:15~18:33:16, 05는 18:33:16~22:33:17(KST)이다. 10:28의 종료 코드 143은 중단본에 속한다. demo_01은 별도 보관했다. 인계 스크립트, 입력, 생성기 및 대상은 실행하지 않았다.
- 중간 분석 사본을 구성할 때 하드링크된 메타데이터가 B3의 안전 검사에서 거부됐다. 일반 파일 사본으로 다시 구성해 일치 여부를 확인했다. 안전 검사와 원본은 그대로 유지했다. 인계 README의 종료 진술을 확인하는 별도 검사도 실문구에 맞춰 수정했다. 개별 종료 로그를 만들어 넣지 않았다.

## 모듈별 검증

| 단계 | 실행 및 대조 | 결과와 한계 |
|---|---|---|
| B1 | read_log 및 검증 CLI 진입점, JSONL 22개 | 5,118건. 거부·동일 레코드 중복 0건. 시간 순서 역전 121곳이라 파일 순서로 호출을 대응시키지 않았다. AFL 11건은 로그가 없어도 정상이다. |
| B2 | cost.analyze와 호출 메타데이터 정수 단가 검산 | 모델·토큰 불일치 0건, 오류 136건 중 9건은 0토큰 시간 초과다. 전체 대조 합계 75.1377955 USD는 집단 간 성과 비교에 사용하지 않는다. |
| B3 | read_run, 로컬 서버와 Chromium | 33개 완료 상태와 P1, 각 실행 비용과 토큰, 양 대상의 목표 비율, calc 단일 화면을 확인했다. 대상에 따라 실시간 Edge 수와 최종 분기는 다르다. |
| B4 | 기존 측정 33건을 읽어 CSV, measurement, gcovr-summary, 이름과 SHA-256을 독립 검산 | 입력 83,132건, 불일치·시간 초과·거부 각 0. 원래 요약표에 있는 31건은 모두 일치했다. 추가 2건은 별도 요약 행이 없어 측정 원문으로 검산했다. |
| B5 | 시작·종료, 장비, CPU, 커밋, 초기 시드 해시, 방법, 모델을 읽어 대조 | 모두 AFL 2.57b, 같은 장비 표기, 코어 1개. 대상별 초기 시드 일치. 호출 한도 대기 0초. 32건 14,401초, 1건 14,400초. 실행기 미가동. |
| B6 | 승인된 비교 모드에서 30건, calc는 별도 3건 | 원래 구현의 C1·P1·총 토큰 6개 검정을 독립 순열 열거와 대조했다. 33개 ID 고유. 목표 판정, 표와 그림은 verify.py에서 추가 대조했다. |

**로그 해석.** 모델은 claude-sonnet-5-5이며 예외는 부록의 시간 초과뿐이다. 전체 쓰기 16,151,727토큰이 1시간 TTL로 기록됐고 5분과 분류 불가는 0이었다. 프로젝트 단가가 5분 기준이어서 실제 청구액은 미확인이다. 정규화 금액은 쓰기 단가만 2달러로 둔 보조치다. 내부 분석에서 실행별 상위 10% Roadblock(올림)의 토큰 비중은 15.64~33.45%였다. 기록상 미해결 그룹 비용은 internal_usage에 분리했다. 오류 비용은 그 분할과 겹치므로 다시 더하지 않는다.

**반입 시점.** 내부 진단에서 로그상 해결은 151회, 저장 시각 기준 600초 이내 반입이 확인된 호출은 616회, 호출 종료 기준은 609회였다. 시간 관계 미확인 58건 중 57건은 jq 04·05다. 큐 수정 시각이 22:57대로 종료 시각 이후여서 두 회차의 기한 내 반입은 N/A로 표시했다. 나머지 1건은 MuJS HyLLfuzz 03이다. 다른 회차에도 초 단위 경계 10건이 있다. 지연 판정 가능성이 있으며, 정확한 목표 해결 및 우연한 발견은 구분할 수 없다. 로그를 사후 변경하지 않았다.

**P1.** 최종 측정은 3개 대상별 소스·빌드 서명 각 1종이다. MuJS 0df0707(파일, 6,090분기), jq a8f27cc(필터와 파일, 7,934), calc v2.16.0.0(표준 입력, 26,794). 측정 기록은 gcov 11.4.0, gcovr 5.0, 입력 제한 10초다. 54,738건의 대상 반환값이 0이 아니었으나 B4가 계측 자료 갱신을 확인해 수용했다. 큐 시각 문제는 최종 분기 수와 저장된 파일 해시를 바꾸지 않는다. 시간별 P1은 없다.

**종료 근거.** B5 sidecar는 없다. main.log 21건은 종료 시각 오차 2초 이내에서 exit 0을 확인했다. MuJS·jq AFL 10건은 개별 종료 코드가 없고 jq 04·05는 A의 README 및 STATUS에 묶음 성공으로 기록돼 있다. 12건의 개별 종료 코드는 N/A다. 기존 B6가 종료 메타데이터로 완주를 인정하는 기준을 유지했다. 원래 셸 명령 전체는 실험별로 기록되지 않았다. 명세의 실행 경로, 14,400초, M5 단독 설정과 승인 문서의 조건으로 대조했다. 이 자료로 외부에서의 원본 생성 경위까지 인증하지는 않는다.

## 분석 재현

분리된 분석 환경에서 Python 3.12.14 표준 라이브러리와 기존 프로젝트 코드를 사용했다. 그래프는 Matplotlib 3.10.8, Noto Sans CJK, 그림 확인은 Pillow 13.0.0, 화면은 Playwright와 Chromium 156이다. 저장소 최상위에서 Bash로 실행한다. 검증 스크립트는 assert를 사용하므로 최적화 모드를 사용하지 않는다.

OLD는 [기존 인계](../20261215/verification.md)의 검증된 31건 사본이며 각 실행 폴더와 같은 위치에 -coverage 폴더가 있어야 한다. REF는 기존 인계의 p1_summary.txt와 logs/main.log가 있는 폴더다. TAR와 PAIRS는 각각 1215 압축본과 m5_offline_eval.tar.gz의 경로다. WORK는 비어 있는 새 분석 위치다. 새 파일 사본을 만들 공간을 먼저 확인한다. ROOT에 실험 장비의 경로를 지정하지 않는다.

```bash
set -eu
D=eval/reports/submission/reproduce
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export MPLCONFIGDIR="$WORK/mpl"
sha256sum "$TAR" "$PAIRS"
python3 "$D/receive.py" "$TAR" "$OLD" "$WORK/incoming"
ROOT="$WORK/closed"
mkdir "$ROOT"
cp -a "$OLD/." "$ROOT/"
cp -an "$WORK/incoming/add/jq/smart/." "$ROOT/jq/smart/"
bash "$D/refresh.sh" "$ROOT" "$WORK/analysis" "$REF/p1_summary.txt" "$REF/logs/main.log" "$WORK/incoming/README.txt"
python3 "$D/offline.py" "$PAIRS" "$ROOT" "$WORK/analysis/tables/final_m5_offline.csv"
python3 "$D/pack.py" "$ROOT" "$WORK/analysis/tables" "$WORK/incoming" "$WORK/tables"
python3 "$D/figures.py" "$WORK/tables" "$WORK/figures"
python3 "$D/tests.py"
python3 dashboard/tests/browser_smoke.py --browser /usr/bin/chromium
python3 "$D/capture.py" "$ROOT" "$WORK/screens"
python3 "$D/verify.py"
```

실제 검증에서는 독립 분석 사본끼리만 링크를 사용해 디스크 사용량을 줄이고 B3의 개별 파일 검사 대상은 일반 복사했다. 위 인계 명령은 일반 복사를 사용한다. refresh.sh가 eval.stats에 --final-study --submission --reviewed-commits eval/final_commits.json을 전달한다. pack.py 출력은 게시 표와 비교한다. 제외 원장은 수동 검토 파일이다. verify.py는 저장소의 확정 표와 본문, 그림을 검증한다. 임시 B6 폴더에는 로컬 경로가 있으므로 공개 대상에서 제외한다.

## 검사 기록과 인계 요청

[실제 출력 발췌](../../../docs/figures/appendix/verification.txt). 오프라인 단위·회귀 검사 200건 통과. B4 ReplayTest 12건, NativeTest 1건은 입력 실행과 실측을 피하려고 제외했다. B5는 임시 모의 실행기만 사용했다. 브라우저 기본 검사는 3페이지, 4화면 폭, 5초 갱신, 선택과 불완전 로그를 확인했다. 실제 종료 사본도 콘솔 오류 없이 표시했다. 현재 진행 중인 실험에는 접속하지 않았다.

담당 A에게 jq 04·05의 원래 큐 시간 자료와 개별 종료 기록, 결정문의 시간 초과 11건 집계 범위, calc 기타 분류의 검토 상태를 요청한다. calc는 전달된 두 TSV의 606개 키를 대응해 신호 기록만 집계했다. 이번 검증에서는 입력 재실행, 결함별 원인 확인, 미보고 여부 판정은 하지 않았다. 원본, 프롬프트, 개별 오류 재현 절차는 배포하지 않는다.
