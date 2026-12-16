# Smart Fuzzer

Smart Fuzzer는 HyLLfuzz를 바탕으로 LLM 호출의 API 환산 비용과 최종 분기 커버리지를 함께 평가하는 연구 프로젝트다. 최종 실험의 Smart Fuzzer는 M5만 사용했다. 한 번의 호출에서 여러 입력이 생길 수 있으므로 호출 수와 AFL 반입 수를 따로 기록한다.

[제5장 결과](eval/reports/submission/chapter05.md) · [최종 B6 비교표](eval/reports/final_b6/README.md) · [제출 검증 기록](docs/RELEASE.md) · [부록 A 요약](docs/APPENDIX_A.md) · [발표 그림](docs/figures/README.md)

![MuJS와 jq의 비용 절감 및 최종 분기 커버리지 유지율](docs/figures/chapter05/01_goals.png)

## 한 번 내려받기

Git, Python 3.10 이상과 최신 브라우저를 준비한다. 아래 명령은 새 폴더에서 한 번만 실행한다. 이후 명령의 기준은 저장소 루트다. 제출 시 전달한 40자리 SHA와 출력이 같은지 확인한다. 실험에 사용된 과거 커밋은 [실행별 명세](eval/reports/submission/tables/final_run_manifest.csv)에 있다.

```bash
git clone --branch release/final-submission --single-branch https://github.com/toz-210/P_project.git
cd P_project
git rev-parse HEAD
```

## 계정 없이 확인하기

### 1. 제5장 검산

Linux의 Python 3.12와 venv를 기준으로 한다. Pillow는 그림 파일을 확인할 때 쓴다. 검산기는 Python의 assert를 사용하므로 최적화 옵션을 켜지 않는다.

```bash
python3 -m venv ../smart-eval-venv
source ../smart-eval-venv/bin/activate
python3 -m pip install --only-binary=:all: Pillow==13.0.0
python3 eval/reports/submission/reproduce/verify.py
```

마지막 두 줄에서 `PASS`를 확인한다. 이 검사는 게시 CSV·JSON과 본문·그림의 수치, 실행 33건, 비교군 9개, 검정 6건과 오프라인 보조 자료 60쌍을 대조한다. 원자료 재분석은 아래의 별도 절차를 사용한다.

### 2. 합성 예시와 대시보드

B1·B2와 대시보드는 Python 표준 라이브러리만 쓴다. 아래 jq 예시는 합성 데이터다. 로그 12줄, 호출 10회, 총 24,566토큰, C1 0.027426 USD가 기대값이다.

```bash
LOG=eval/fixtures/results/jq/smart/01/agent/llm_calls.jsonl
python3 -m eval.validate_log "$LOG"
python3 -m eval.cost "$LOG"
python3 dashboard/server.py --results-root eval/fixtures/results --host 127.0.0.1 --port 3000
```

[로컬 화면](http://127.0.0.1:3000)에서 실험 개요, LLM 호출 분석, 실험 비교를 선택한다. 기본 언어는 한국어다. English 버튼으로 언어를 바꿀 수 있고 5초마다 갱신된다. 합성 예시에 공식 P1이 없어도 정상이다. 터미널에서 Ctrl+C로 종료한다. [시연 화면과 사용 설명서](dashboard/README.md)

## 종료 실험 사본으로 다시 계산하기

원자료는 Git에 포함하지 않는다. 제출팀의 자료 관리 담당자에게 [인계 목록과 SHA-256](eval/reports/submission/inputs.sha256)에 해당하는 종료 사본과 B4 결과를 요청한다. [실행 명세](eval/reports/submission/tables/final_run_manifest.csv)와 [제외 목록](eval/reports/submission/tables/final_excluded_runs.csv)을 대조한다. 중단본, 중복본, 예비 실행, 데모와 오프라인 자료를 분리한다. 원래 수정 시각을 보존하고 일반 파일로 복사한다.

`ROOT`는 33건을 선별한 별도 폴더다. 예를 들어 `mujs/smart/m5_05/`와 `mujs/smart/m5_05-coverage/`가 나란히 있어야 한다. 후자에는 기존 측정의 measurement.json, coverage.csv, gcovr-summary.json이 필요하다. 출력은 기존 데이터 밖의 새 경로로 지정한다. PNG 재생성에는 Matplotlib 3.10.8을 사용했다. 설치하지 않은 환경에서는 `--png`를 생략하고 CSV와 JSON을 확인할 수 있다.

```bash
ROOT=/path/to/closed
python3 -m eval.stats "$ROOT" --final-study --submission --png \
  --reviewed-commits eval/final_reviewed_commits.json \
  --duration-tolerance-sec 2 --output-dir ../final-study-33
python3 dashboard/server.py --results-root "$ROOT" --host 127.0.0.1 --port 3000 \
  --reviewed-commits eval/final_reviewed_commits.json
```

[최종 집계](eval/reports/final_b6/README.md)는 2초 이내 종료 지연을 명시적으로 허용한다. 대시보드의 실행 시간 비교는 엄격하므로 MuJS AFL 04가 별도로 표시될 수 있다. E2는 최종 B6 표의 AFL 5회 기준을 사용한다. [이전 제출표 재현](eval/reports/submission/verification.md)은 이력 대조용이다. 완료된 실행의 비용·토큰과 기존 gcovr 분기 수를 확인하고 Bitmap과 P1을 구분한다.

## 실험 시스템과 빌드 범위

분석 도구는 Python 기반이며 대시보드는 로컬 HTTP 서버, HTML, CSS, JavaScript와 SVG를 사용한다. 실험 시스템은 Linux x86-64, AFL 2.57b, LLVM, AutoBug와 Python으로 구성된다. [A의 설치·빌드 초안](project_docs/install.md)과 [실험 환경 기록](project_docs/experiment_machine.md)을 함께 본다. 설치 초안 2절의 별도 clone은 이미 위에서 완료했다.

| 확인할 항목 | 기존 문서와 제출 기준 |
|---|---|
| 시스템 의존성 | 설치 초안 0–1절의 Ubuntu 22.04와 LLVM 12 환경. 시스템 링크 및 전역 환경 설정 변경은 담당자 확인 필요 |
| 빌드 | 3–4절과 8절에서 퍼저·AutoBug, 대상별 AFL용·추적용 빌드, B4용 gcov 빌드를 구분한다. 실제 실험 버전은 실행 명세와 측정 서명을 따른다. |
| 계정 | 5절은 Claude Code CLI 설치 및 승인된 팀 계정의 로그인 절차다. 마지막 통신 확인은 실제 호출을 발생시킨다. 오프라인 검증에서는 건너뛴다. |
| 기본 실행 | 7절은 A의 단일 실행 예시다. AFL은 LLM 없이, HyLLfuzz는 기준선, Smart Fuzzer는 M5 단독 조건이다. [B5 사용 설명서](eval/RUNNER_README.md)의 다중 방법 예시는 최종 조건과 다르다. |
| 확인 대기 | 새 Ubuntu 전체 빌드, 인증과 실험 실행, [안전성 검토](project_docs/security_review.md)의 조치 상태를 A와 확인한다. 제출 검증은 기존 결과와 모의 실행을 사용했다. |

## 문제가 생긴 경우

| 증상 | 확인할 내용 |
|---|---|
| PIL을 찾지 못함 | 가상환경을 활성화하고 같은 Python에서 Pillow를 설치한다. |
| 서버 포트 사용 중 | 사용 가능한 다른 포트를 지정하고 터미널에 출력된 주소로 접속한다. |
| 실험이 없거나 P1 누락 | 결과 루트, 실행 ID, 인접한 B4 폴더와 측정 완료 상태를 확인한다. |
| 목표 판정이나 표본 수가 다름 | warnings.txt, 승인 파일, 시간 허용 옵션과 제외 목록을 점검한다. calc는 그룹별 1회라 판정 보류가 정상이다. |
| 출력 폴더가 이미 존재함 | 이전 결과를 보존하고 새 경로를 지정한다. |

[평가 도구 B1–B6](eval/README.md) · [평가 지표](project_docs/evaluation_metrics.md) · [결정 이력](project_docs/decisions.md) · [실험 기록](project_docs/incidents.md) · [기술 문서 목록](project_docs/README.md)

## 출처와 라이선스

Meng, Duck, Roychoudhury의 [HyLLfuzz 연구](https://arxiv.org/abs/2412.15931)를 바탕으로 수정했다. [원본 아티팩트 안내](https://github.com/toz-210/P_project/blob/6160b75ed05c6f8992a2b30688158466913b7c2e/README.md)는 원 논문 재현용이다. [저장소 GPL-3.0](LICENSE), [AFL Apache-2.0](hyllfuzz/LICENSE), [배포 고지](hyllfuzz/docs/COPYING)와 번들 구성 요소의 개별 고지를 유지한다.

```
@article{hyllfuzz,
  title={Large language model assisted hybrid fuzzing},
  author={Meng, Ruijie and Duck, Gregory J and Roychoudhury, Abhik},
  journal={arXiv preprint arXiv:2412.15931},
  year={2024}
}
```
