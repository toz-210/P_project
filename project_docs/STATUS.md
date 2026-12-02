# 현재 상황 (작업 인계 파일)

이 파일은 **어떤 도구로 작업하든(Claude Code, Claude for Mac의 Cowork, 일반 채팅) 같은 상황을 이어 가기 위한 인계 파일**입니다.

- 작업을 시작할 때: 이 파일과 `AGENTS.md`를 먼저 읽습니다.
- 작업을 마칠 때: 아래 "지금 하고 있는 일", "다음 할 일", "최근 작업 기록"을 갱신합니다. 결정은 `project_docs/decisions.md`에 따로 기록합니다.
- 이 파일은 "지금 어디까지 왔나"를 적는 곳이고, 결정의 근거는 `decisions.md`, 규칙은 `AGENTS.md`에 있습니다.

마지막 갱신: 2026-12-02, Claude Code (toz-210) — 코드·문서·인터페이스를 AFL++ 기준으로 전환, `scripts/run_one.sh` 작성

## 한 줄 요약

HyLLfuzz를 기준선으로, LLM 호출 비용(1순위)을 줄이고 분기 커버리지(2순위)를 유지하는 Smart Fuzzer를 개발 중입니다. LLM 호출을 `claude -p`(Sonnet)로 바꾸고 모든 호출을 기록하는 작업까지 끝났고, 다음은 비용 절감 방법 2입니다. **기반 퍼저는 AFL++ v4.40c**이고(비교군 셋 모두), 코드와 문서를 AFL++ 기준으로 바꿨습니다. Linux에서 실제로 돌려 확인하는 일이 남아 있습니다. **2026-12-07(월)이 중간 평가**이며, 그 전까지는 평가에서 보여 줄 것을 우선합니다.

담당은 둘로 나눕니다(2026-12-02 확정, 이후 변경은 상대 담당의 동의 필요). A(원영)는 퍼저 안(`hyllfuzz/`), B(정우)는 퍼저 밖(`eval/`, `dashboard/`)이고, 규칙은 `AGENTS.md`의 "역할 분담과 담당 폴더", 작업 목록은 `project_docs/eval_tasks.md`에 있습니다.

## 지금 하고 있는 일

- **A: 방법 2 구현 계획 수립 완료, 사용자 결정 대기.** 계획은 `project_docs/design_context_escalation.md`(초안)에 있음. 그 문서 맨 아래 "정해야 할 것" 중 남은 3개(레벨 표, 결과 대기 중 재선택 금지, slice 크기 변경이 프롬프트 규칙에 걸리는지)에 답을 받으면 구현 시작. `context_level` 필드는 이번에 추가됨

## 다음 할 일

중간 평가(12/7) 전:

1. A: AFL++ 전환 PR을 정우가 승인하면 머지. 정우에게 `eval_tasks.md`, `evaluation_metrics.md`, `eval/fixtures/README.md`(AFL++ 형식, 기대값 포함) 전달
2. A, B: 분담을 정우와 직접 맞추기(보고서 7절은 방법별 분담, 저장소는 퍼저 안/밖 분담)
3. A: 방법 2 구현(결정 4개를 받은 뒤), 테스트, 설계 문서 확정 (12/4)
4. A: Linux에서 퍼저 전체 실행 1회, 실제 한도 초과 출력 형식 확인 (장비 확보 시, 12/5)
5. B: 발표 PPT 초안 (12/4), 대시보드 1차 화면 (12/6)
6. A, B: PPT 완성, 발표 연습 (12/6)

중간 평가 후:

7. A: `new_edges`를 실제로 채우기(현재 구현은 항상 `0`). 인터페이스 의미는 그대로라 형식 변경은 아님
8. B: B1 로그 검증, B2 비용 계산 (12/8), B4 커버리지 측정, B5 실험 실행기 (12/9), B6 통계와 그래프 (12/10)
9. `evaluation_metrics.md` 초안이 인용한 HLPFuzz, G²Fuzz, Locus의 수치를 원문과 대조
10. A: **AFL++ 실제 실행 확인**(Linux/x86-64 필요). `benchmark/jq/Dockerfile`로 빌드 → `scripts/run_one.sh afl|hyllfuzz|smart jq ...`를 짧게 실행 → agent 시드가 30초 안에 `sync:agent`로 들어오는지, `last_find`로 정체를 판단하는지 확인 → 실제 `fuzzer_stats`, `plot_data`, queue 이름이 fixtures와 다르면 고치고 B에게 알림
11. A: 나머지 13개 대상의 Dockerfile을 AFL++ 빌드 3개로 바꾸기(실험 대상이 정해진 뒤 필요한 것만). `benchmark/shared/run_fuzzer.sh`와 `run_all.sh`는 아직 원본(AFL 2.57b, OpenAI) 그대로

## 완료된 것

- HyLLfuzz를 팀 저장소(`toz-210/P_project`)에 올림. 원본은 태그 `baseline-original`(`2f78457`)
- OpenAI 호출 → `claude -p`(Sonnet): `hyllfuzz/agent/llm_client.py`. 어떤 실패에도 퍼저가 멈추지 않음
- 모든 호출 기록: `hyllfuzz/agent/llm_log.py` → `<out>/agent/llm_calls.jsonl`(`project_docs/log_format.md`)
- 단위 테스트 22개(`python3 -m unittest discover hyllfuzz/agent/tests`), 실제 호출 1회, SIGTERM 종료 확인
- 규칙은 `AGENTS.md`, push 전 결정 기록 확인(git 훅 + GitHub Actions), pull·세션 시작 때 새 결정 알림
- PR #5로 전부 `main`에 머지(`a8b4021`)
- 2인 분담·지표 확정(PR #7), 팀원 계정 추가(PR #8)
- 로그 필드 3개(`cache_write_tokens`, `cache_read_tokens`, `context_level`) 구현. `eval/fixtures/results/jq/smart/01/` 예시 데이터 제공
- 기반 퍼저 AFL++ 확정(PR #10). AFL++ v4.40c 빌드 스크립트, agent의 AFL++ 출력 읽기, `run.py`의 CmpLog·`--no_agent`·`--run_id`·sync 주기, `scripts/run_one.sh`, jq Dockerfile, fixtures AFL++ 형식. 테스트: agent 32개, `run_one.sh` 7개(가짜 퍼저)

## 아직 정하지 않은 것

- 방법 3 판별 방식: CmpLog 기록(AFL++ 수정 필요) 또는 입력 바이트를 바꿔 실행해 분기 결과가 변하는지 보기
- 방법 2와 4를 함께 쓸 때 재시도 5회를 roadblock 단위로 셀지, 묶음 단위로 셀지
- 본 실험의 최종 규모: 예비 실행에서 한도 소모율을 본 뒤 `evaluation_metrics.md` 11절의 순서로 조정할지
- 정우가 `eval_tasks.md`의 기한에 무리가 없다고 보는지(무리가 있으면 PR로 변경 제안)
- 대시보드 비용 표시: 토큰만, 또는 API 단가로 계산한 추정 비용도 함께
- 원본 `signal_handler` 버그(SIGINT 때 TypeError)를 고칠지

## 최근 작업 기록

새 기록을 맨 위에 추가합니다. 한 번의 작업마다 3~5줄로 적습니다.

### 2026-12-02 · Claude Code (AFL++ 전환)
- PR #10(기반 퍼저 AFL++ 확정) 머지, 빠졌던 fixtures `llm_calls.jsonl` 추가
- AFL++ v4.40c 소스에서 형식 확인: `last_find`, `plot_data` 첫 열이 상대 시간, queue 이름에 `time:`, main 노드 sync가 기본 10분 → `AFL_SYNC_TIME=1`
- 코드: `aflpp/build.sh`, `agent/afl_stats.py`(두 형식 읽기), `run.py`(CmpLog, `--no_agent`, `--run_id`), `scripts/run_one.sh`, `scripts/targets/jq.env`, jq Dockerfile
- 문서: `AGENTS.md`, `log_format.md`, `design_llm_client.md`, `evaluation_metrics.md`, `eval_tasks.md`, fixtures. 인터페이스 변경이라 정우 승인 후 머지하기로 함

### 2026-12-02 · Claude (Cowork 채팅, 기반 퍼저 정정)
- 기반 퍼저를 **AFL++로 확정**(단계적 전환에서 변경). `AGENTS.md`에 "기반 퍼저" 절 추가, 방법 1은 CmpLog로 고정하고 slice 사전 단계는 쓰지 않음
- `evaluation_metrics.md`(비교군, 통제 조건, `run_meta.json`, 보조 실험)와 `eval_tasks.md`(`fuzzer_stats`, `plot_data`의 형식 기준)를 AFL++로 고침. `decisions.md`에 3줄 기록
- 남은 일: AFL++ 전환 작업("다음 할 일" 10번)과 fixtures의 두 파일 교체. 파일만 고쳤고 커밋·push는 하지 않음

### 2026-12-02 · Claude Code (로그 필드, fixtures)
- PR #7(분담·지표), #8(정우 계정 `HelloWorld978`) 머지. #8은 계정 이름만이라 승인 없이 예외로 머지
- `evaluation_metrics.md` 10.1절의 필드 3개를 `llm_client.py`, `llm_log.py`, `prompt.py`, `log_format.md`, 테스트에 반영. `context_level`은 방법 2 전까지 항상 `null`
- `eval/fixtures/results/jq/smart/01/` 작성: 12줄 로그(solved·unsolved·error·skip·defer), AFL 2.57b 형식 stats·plot_data, queue 10개, `run_meta.json`, `queue_times.tsv`. 기대 비용 0.027426달러를 README에 기록
- 사용자 결정으로 정우의 승인 없이 머지(확정 기준의 구현과 첫 제공이라는 이유로 `decisions.md`에 기록)

### 2026-12-02 · Claude (Cowork 채팅)
- 혼자 진행에서 2인 분담으로 다시 변경: 경계는 퍼저 안(A, `hyllfuzz/`)과 밖(B, `eval/`, `dashboard/`). `AGENTS.md`에 "역할 분담과 담당 폴더" 규칙 추가, `decisions.md`에 3줄 기록
- `project_docs/eval_tasks.md` 작성: 담당 간 인터페이스, B의 작업 6개(실행 방법, 완료 기준, 기한), 중간 평가 전 계획
- `project_docs/evaluation_metrics.md` 작성: 평가 설계 보고서 초안을 저장소 결정과 맞추고 근거를 붙임. 지표 정의, 사전 판정 기준, 인터페이스(로그 필드 3개, 출력 폴더, `run_meta.json`, `run_one.sh`), 실험 규모
- 파일만 고쳤고 커밋·push는 하지 않음. 방법 2의 결정 4개는 아직 대기 중

### 2026-12-02 · Claude Code (방법 2 계획)
- 원본의 slice 방식(`--window 10`, 선언 포함, 1000토큰 고정)과 조건·시드 선택 루프를 확인
- 방법 2 계획 수립: 문맥 레벨 0→1(원본)→2, roadblock별 횟수·레벨·대기 상태, 환경 오류는 세지 않음, 결과 대기 중 재선택 금지, 5회 후 skip 기록
- 계획은 `project_docs/design_context_escalation.md`(초안), 결정 4개 대기 중

### 2026-12-02 · Claude Code
- `claude -p` 교체와 호출 기록 구현, 테스트, PR #5로 머지
- 팀 공유 체계(AGENTS.md, git 훅, 알림)를 만들었다가, 계정·도구 차이로 조율 부담이 커서 혼자 진행하기로 결정. 장치는 유지
- 퍼저는 AFL 2.57b로 시작(AFL++는 나중에 가능성 확인), 방법 1은 AFL에서는 slice 상수 사전, AFL++에서는 CmpLog
- 이 세션의 프롬프트는 `project_docs/sessions/2026-12-02_prompts.md`에 로컬로만 저장(저장소에는 안 올라감)
- Claude Code와 Cowork가 같은 상황을 보도록 이 인계 파일을 만듦
