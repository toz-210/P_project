# 부록 A · 설치와 검증

제출 기록의 `integration/submission` SHA를 사용한다. 실험을 수행한 각 커밋은 부록 B에 따로 있다. 이 절은 제출본을 확인하는 순서다.

## A.1 설치

검산 예시에서는 Linux, Git, Python 3.12와 venv, 브라우저를 사용한다. 퍼저 설치와 Claude 인증은 A.2–A.3에 필요하지 않다. 새로운 작업 경로에서 아래 명령을 한 번만 실행한다. GitHub 접근 권한이 필요한 저장소라면 제출팀에서 읽기 권한을 받아야 한다.

```bash
git clone --branch integration/submission --single-branch https://github.com/toz-210/P_project.git
cd P_project
git rev-parse HEAD
python3 -m venv ../smart-eval-venv
source ../smart-eval-venv/bin/activate
python3 -m pip install --only-binary=:all: Pillow==13.0.0
```

출력 SHA가 제출 기록과 일치해야 한다. 이후 모든 명령은 이 루트와 가상환경을 사용한다. 그림 검산에 Pillow가 필요하다. 대시보드와 B1·B2에는 별도 Python 패키지가 필요 없다.

## A.2 제출 자료와 시연 확인

```bash
python3 eval/reports/submission/reproduce/verify.py
LOG=eval/fixtures/results/jq/smart/01/agent/llm_calls.jsonl
python3 -m eval.validate_log "$LOG"
python3 -m eval.cost "$LOG"
python3 dashboard/server.py --results-root eval/fixtures/results --host 127.0.0.1 --port 3000
```

첫 명령의 PASS 두 줄은 [제5장](../eval/reports/submission/chapter05.md) 게시 자료의 일관성을 나타낸다. 뒤의 합성 예시는 호출 10회, 총 24,566토큰과 0.027426 USD를 확인한다. http://127.0.0.1:3000 에서 개요, 분석, 비교 화면과 언어 전환을 확인한 뒤 Ctrl+C로 종료한다. 포트가 사용 중이면 다른 포트로 실행한다. 이 과정에는 Claude 계정과 대상 빌드가 필요 없다.

## A.3 종료 사본을 받은 경우

[부록 B](../eval/reports/submission/appendix_B.md)의 실행 명세와 제외 기록대로 별도 폴더에 종료 실행 33건과 인접한 B4 측정 결과를 준비한다. [최종 B6 명령](../eval/reports/final_b6/README.md#재현)을 실행한다. PNG에는 Matplotlib이 필요하다. 대상별 표본 수와 원본 SHA를 먼저 확인한다. 조기 종료는 제외하고 승인된 커밋과 종료 지연 2초 옵션만 사용한다. 원자료가 없으면 A.2까지 확인했다고 기록한다.

## A.4 대표 대상 jq 설치와 실행 범위

Linux x86-64 전용이다. Windows에서는 WSL2 Ubuntu 22.04의 Linux 파일시스템을 사용한다. macOS·ARM에서 퍼저를 네이티브로 실행할 수 없다. 저장소는 A.1에서 받은 한 벌을 사용한다.

> **기존 데이터가 있는 환경에서 실행하지 않는다.** 기본 설치는 시스템 clang·clang++ 링크를 12 버전으로 변경하며, 스모크 직전에 `results/jq/afl/install_smoke`를 삭제한다. `--skip-apt`와 `--no-smoke`는 각각 패키지·링크 변경과 스모크 단계를 생략한다. 빌드와 기존 결과는 경로를 분리한다. 사용자 지정 빌드 경로는 하위 스모크 실행까지 같은지 담당 A와 확인한다.

1. 전용 환경에서 [설치 안내](../project_docs/install.md)의 시스템 요구사항과 `scripts/install.sh --help`를 확인한다. 전역 변경을 허용한 경우 기본 명령 `scripts/install.sh`로 패키지, AFL·AutoBug 및 jq 빌드, 테스트와 300초 AFL 스모크를 진행한다. 기존 도구가 갖춰진 경우에만 apt를 생략한다.
2. 테스트의 OK, 스모크 종료 코드 0과 run_meta.json·master/fuzzer_stats가 실제 생성됐는지 확인한다. [A의 WSL2 기록](../project_docs/install.md#재현-확인)은 `8fdf4bd`에서 패키지가 설치된 상태로 자동 빌드와 120초 스모크를 확인했다. 이번 제출 검증에서 신규 OS 전체 설치나 실제 실행은 하지 않았다.
3. [README의 jq 실습 명령](../README.md#jq-실습) 중 한 그룹만 선택한다. AFL은 계정이 필요 없다. HyLLfuzz와 M5 단독 Smart Fuzzer는 설치 문서 5절의 승인된 Claude 계정이 필요하다. 빈 실습 경로를 사용하고 본 실험 자료와 분리한다.
4. MuJS·calc는 자동 빌드가 없으므로 [설치 문서 8절](../project_docs/install.md#8-다른-대상)을 따른다. 실제 실험 커밋은 [회차별 실행 명세](../eval/reports/submission/tables/final_run_manifest.csv)로 확인한다.
