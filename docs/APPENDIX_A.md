# 부록 A · 설치와 검증

제출 기록의 `release/final-submission` SHA를 사용한다. 실험을 수행한 각 커밋은 부록 B에 따로 있다. 이 절은 제출본을 확인하는 순서다.

## A.1 설치

Linux x86-64, Git, Python 3.12와 venv, 웹 브라우저를 준비한다. 새로운 작업 경로에서 아래 명령을 한 번만 실행한다. GitHub 접근 권한이 필요한 저장소라면 제출팀에서 읽기 권한을 받아야 한다.

```bash
git clone --branch release/final-submission --single-branch https://github.com/toz-210/P_project.git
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

## A.4 실험 환경 확인 범위

A의 [설치 초안](../project_docs/install.md) 0–1절과 3–8절, [장비 기록](../project_docs/experiment_machine.md)이 시스템 패키지, 퍼저·대상별 빌드, 계정 및 실행 조건의 근거다. 설치 초안의 clone 절차는 반복하지 않는다. 실제 실행이 필요한 절차는 제출 검산에서 제외한다. Ubuntu 22.04 새 장비에서의 전체 빌드와 인증은 담당 A의 확인이 남아 있다.
