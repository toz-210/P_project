# Smart Fuzzer

Smart Fuzzer는 HyLLfuzz를 바탕으로 LLM 호출의 API 환산 비용과 최종 분기 커버리지를 함께 평가하는 연구 프로젝트다. 최종 실험의 Smart Fuzzer는 M5만 사용했다. 한 번의 호출에서 여러 입력이 생길 수 있으므로 호출 수와 AFL 반입 수를 따로 기록한다.

[제5장 결과](eval/reports/submission/chapter05.md) · [최종 B6 비교표](eval/reports/final_b6/README.md) · [제출 검증 기록](docs/RELEASE.md) · [부록 A 요약](docs/APPENDIX_A.md) · [발표 그림](docs/figures/README.md)

이 저장소의 `hyllfuzz/`와 `scripts/`는 실험 시스템, `eval/`과 `dashboard/`는 평가 및 시각화 도구다. **보고서 검산과 시연만 할 때는 설치 스크립트를 실행할 필요가 없다.**

![MuJS와 jq의 비용 절감 및 최종 분기 커버리지 유지율](docs/figures/chapter05/01_goals.png)

## 한 번 내려받기

Git, Python 3.10 이상과 최신 브라우저를 준비한다. 아래 명령은 새 폴더에서 한 번만 실행한다. 이후 명령의 기준은 저장소 루트다. 최종 제출 브랜치는 `main`이다. [PR #42](https://github.com/toz-210/P_project/pull/42) 병합 시점의 코드 기준은 `31bc2de68fb3a5067efc1fca77e7dea9c21ed553`이다. 아래 출력으로 내려받은 버전을 확인한다. 실험에 사용된 과거 커밋은 [실행별 명세](eval/reports/submission/tables/final_run_manifest.csv)에 있다.

```bash
git clone --branch main --single-branch https://github.com/toz-210/P_project.git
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

## 실험 시스템 설치 범위

| 구성 요소 | 지원 범위 |
|---|---|
| AFL 2.57b, AutoBug·AutoTrace, jq | Linux x86-64. 담당 A의 검증 환경은 WSL2 Ubuntu 22.04다. WSL에서는 Linux 파일시스템을 사용한다. |
| Windows, macOS, ARM | Windows x86-64의 퍼저는 WSL2를 사용한다. macOS·ARM 네이티브 퍼저는 지원하지 않는다. |
| 평가와 시연 | 합성 로그 분석과 대시보드는 Python 3.10 이상과 브라우저로 확인한다. 아래 셸 예시는 Bash 기준이다. B4 실측은 별도의 Linux 격리 환경이 필요하다. |

### 설치 전에 확인할 사항

> [설치 스크립트](scripts/install.sh)는 **기존 결과가 없는 별도 실습 환경**에서만 사용한다. 기본 jq 스모크 단계는 `results/jq/afl/install_smoke`를 확인 없이 삭제한 뒤 다시 만든다. `--no-smoke`로 이 단계를 생략한다. 기본 패키지 설치는 sudo로 전역 `/usr/bin/clang`과 `/usr/bin/clang++` 링크를 12 버전으로 바꾼다. 다른 빌드에 영향을 줄 수 있다.

저장소 루트에서 `scripts/install.sh --help`로 옵션을 확인한다. 시스템 변경이 승인된 전용 환경의 기본 명령은 `scripts/install.sh`다. 플랫폼 검사, apt 패키지, AFL·llvm_mode·AutoBug, jq 빌드, 모의 단위 테스트와 300초 AFL 스모크 실행 순서로 진행한다. [담당 A의 설치 문서](project_docs/install.md)에서 2절의 clone은 반복하지 않는다.

- 필요한 패키지가 이미 있으면 `--skip-apt`로 전역 링크 변경을 건너뛴다. LLVM 도구는 여전히 필요하다. 대상 폴더 생성에는 별도로 sudo가 필요할 수 있다.
- 경로를 바꿀 때 주의한다. `--subjects-dir`만 지정하면 빌드 경로가 자식 프로세스에 전달된다고 보장할 수 없다. 스크립트가 `SUBJECTS_DIR`를 명시적으로 export하지 않으므로 스모크가 기본 경로를 참조할 수 있다. 별도 경로 사용 전 담당 A에게 실제 사용된 빌드 경로를 확인한다.
- 기존 빌드는 주로 실행 파일 또는 추적 파일의 존재로 판단한다. 소스 리비전과 일치하는지 자동 검증하지 않는다. 선택적 `--gcovr` 빌드는 해당 빌드 트리의 gcda를 정리하므로 측정 자료와 경로를 공유하지 않는다.
- **자동 빌드는 jq만 지원한다.** `--target mujs`와 `--target calc`는 안내를 출력하고 스모크를 생략한다. 도움말의 MuJS 빌드 예시와 달리 이 두 대상은 [수동 설치 안내 8절](project_docs/install.md#8-다른-대상)을 따른다. `subject ready`만으로 설치를 판정하지 않는다.
- 알 수 없는 옵션은 종료 코드 2, 스크립트의 명시적 환경 검사 실패는 1이다. 하위 명령 실패 시 해당 종료 코드가 전달될 수 있다. 마지막 성공 메시지와 함께 테스트 결과, 스모크를 수행했다면 종료 코드와 run_meta.json, master/fuzzer_stats를 확인한다.

### M5 격리 확인

M5에는 Linux에서 동작하는 **bubblewrap**이 필수다. 기본 설치의 apt 단계에 포함된다. 실습 전에 실행 계정으로 확인한다.

```bash
bwrap --ro-bind / / --dev /dev --proc /proc --unshare-all --die-with-parent true && echo bwrap-ok
```

`bwrap-ok`가 없으면 M5 실행을 중단한다. 기본 설정(`GEN_SANDBOX=bwrap`)에서 격리가 불가능하면 생성 프로그램을 실행하지 않고 해당 호출을 `error`로 기록한다. 실행 시 출력 폴더의 `run_one.log`에서 `Generator programs run with sandbox: bwrap`을 확인한다.

### jq 실습

AFL은 Claude 계정이 필요 없다. HyLLfuzz와 Smart Fuzzer는 [설치 문서](project_docs/install.md) 5절에서 승인된 팀 계정으로 Claude Code CLI에 로그인해야 한다. 두 그룹은 실제 호출과 비용이 발생할 수 있다. 아래는 기존 단일 실행 예시다. 전용 실습 환경에서 한 번에 한 그룹만 선택하고 회차별로 비어 있는 출력 경로를 쓴다.

```bash
scripts/run_one.sh afl      jq results/jq/afl/t00      300
scripts/run_one.sh hyllfuzz jq results/jq/hyllfuzz/t00 300
SAVE_LLM_IO=1 scripts/run_one.sh smart jq results/jq/smart/t00 300 --methods m5
```

이 예시는 300초 실습용이다. 공식 결과는 14,400초 종료 사본으로 검산한다. `t00`과 설치 스모크는 공식 통계에서 제외한다.

**검증 범위** · [WSL2 설치 기록](project_docs/install.md#재현-확인)의 `8fdf4bd`는 apt를 생략한 빌드와 jq AFL 120초 스모크를 확인했다. [통합 검사 395건](docs/RELEASE.md)은 격리 반영 전 기록이다. [Linux 검증](project_docs/security_review.md#조치-확인)에서는 에이전트 194건이 건너뜀 없이 통과했고, 별도 비교에서 MuJS·calc 생성 프로그램 566개의 격리 전후 출력이 모두 일치했다. 제출 코드로 본 실험을 다시 수행하지 않았다.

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
