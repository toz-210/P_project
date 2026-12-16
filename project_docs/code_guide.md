# 코드 안내서: agent가 어떻게 돌아가는가

이 문서는 `hyllfuzz/agent/`의 코드를 **처음 읽는 사람**이 전체를 이해할 수 있게 설명합니다. 원본 HyLLfuzz 코드와 우리가 바꾸거나 새로 만든 코드를 구분해서 적었습니다. 각 방법의 "왜"는 설계 문서(`design_*.md`)에, 결정의 근거는 `decisions.md`에 있고, 이 문서는 "코드가 실제로 무엇을 하는가"에 집중합니다.

- 기준: 2026-12-03, main의 `9e51f58` 이후 (방법 1~5 구현 완료, 실제 퍼저로는 아직 실행 전)
- 코드가 바뀌면 이 문서도 함께 고칩니다.

목차

1. 큰 그림
2. 꼭 알아야 할 용어
3. 실행하면 일어나는 일 (처음부터 끝까지)
4. 정체 한 번을 처리하는 과정 (방법 1~5가 끼어드는 곳)
5. 파일별 설명
6. 방법별 요약: 어디에 있고, 어떻게 켜고, 무엇이 기록되나
7. 남는 파일 (결과 폴더)
8. 설정값 모음 (`globals.py`)
9. 테스트
10. 도구 (따로 실행하는 스크립트)
11. 원본에서 알고 있어야 할 동작
12. "이걸 바꾸려면 어디를 보나"

---

## 1. 큰 그림

HyLLfuzz는 **AFL(퍼저)** 과 **agent(파이썬 프로그램)** 두 개가 나란히 도는 구조입니다.

- **AFL 2.57b**: 입력을 무작위로 바꿔 가며 프로그램을 실행하고, 새 경로를 찾은 입력을 `master/queue/`에 모읍니다. 우리는 AFL 코드를 고치지 않았습니다.
- **agent**: AFL이 더 이상 새 경로를 못 찾으면(정체), 아직 못 뚫은 분기(roadblock)를 골라 LLM에게 "이 분기를 통과하는 입력을 만들어 달라"고 묻고, 받은 입력을 AFL에게 넘깁니다.

둘은 **파일로만** 대화합니다. 서로의 코드를 부르지 않습니다.

```mermaid
flowchart LR
    subgraph AFL["AFL 2.57b (afl-fuzz -M master)"]
        Q[master/queue/<br/>새 경로를 찾은 입력]
        S[master/fuzzer_stats<br/>last_path = 마지막 발견 시각]
    end
    subgraph Agent["agent (hyllfuzz/agent/main.py)"]
        T[시드 감시 스레드<br/>Cond_Tracker, 180초마다]
        P[정체 감시 스레드<br/>Cond_Solver]
    end
    LLM[(claude -p<br/>Sonnet)]
    AQ[agent/queue/<br/>agent가 만든 입력]
    LOG[agent/llm_calls.jsonl<br/>호출 기록]

    Q -->|새 입력을 읽어 분기 정보 갱신| T
    S -->|정체인지 확인| P
    P -->|프롬프트| LLM
    LLM -->|답| P
    P -->|입력 저장| AQ
    AQ -->|AFL의 sync가 가져감<br/>sync:agent,src:N| Q
    P --> LOG
    T -->|가져갔으면 solved| LOG
```

---

## 2. 꼭 알아야 할 용어

| 용어 | 뜻 | 코드에서 |
|---|---|---|
| 조건, roadblock | 소스의 분기 하나(`if`, `switch` 등). 일부 분기만 덮였고 나머지를 못 뚫은 것이 roadblock | `cond_key` = `/절대경로/파일.c:줄번호` |
| 분기 번호 | 한 조건의 갈래 번호(예: `if`의 참·거짓). `autobug`가 붙임 | `branch` = `[1, 2]` 같은 리스트 |
| 시드(seed) | 프로그램에 넣는 입력 파일 하나 | AFL 큐의 `id:000123,...` 파일 |
| trace | AutoTrace 빌드로 시드를 실행해 얻은 "어느 줄·분기를 지났는지" 기록 | `TRACE_<스레드>.dump` |
| slice | trace를 거슬러 올라가며 목표 분기와 관련된 코드만 모은 것. LLM에게 보여 주는 코드 | `SLICED_CODE.c` |
| 정체(plateau) | AFL이 `STUCK_THRESHOLD`(90초) 동안 새 경로를 못 찾은 상태 | `fuzzer_stats`의 `last_path` |
| agent queue | agent가 만든 입력을 두는 폴더. AFL이 주기적으로 가져감 | `<out>/agent/queue/` |
| solved / unsolved | agent 입력을 AFL이 600초 안에 새 경로로 받아들이면 solved, 아니면 unsolved | `llm_calls.jsonl`의 `result` |
| AutoTrace 빌드(`-ori`) | `-O0 -g`로 빌드하고 e9patch로 추적 코드를 넣은 프로그램. agent만 씀 | `subject`, `-b` 인자 |
| `autobug` | trace를 소스에 맞춰 분석하는 C++ 도구. 분기 목록(`get-branch`)과 slice(`flip-branch`)를 만듦 | `analyzer` |

### agent 입력 파일 이름

agent가 만든 입력은 `id:000007,<cond_key의 /를 +로 바꾼 것>,<분기 번호를 -로 이은 것>` 이름으로 저장됩니다. 예: `id:000007,+home+src+jv_parse.c:412,1-2`. AFL이 가져가면 `master/queue/`에 `id:000150,sync:agent,src:000007`로 들어오고, agent는 이 `src` 번호로 "어느 호출이 해결됐는지"를 알아냅니다. **이 형식은 바꾸면 안 됩니다.**

---

## 3. 실행하면 일어나는 일 (처음부터 끝까지)

```
scripts/run_one.sh smart jq results/jq/smart/01 21600 --methods m1,m2
```

1. **`scripts/run_one.sh`** (우리가 만듦)
   - `scripts/targets/jq.env`에서 경로를 읽고, 입력이 다 있는지 확인합니다.
   - 환경 변수 `SMART_METHODS=m1,m2`를 설정합니다. agent는 이것으로 어떤 방법을 켤지 정합니다.
   - `hyllfuzz/run.py`를 실행하고, 정한 시간이 지나면 SIGTERM으로 멈춘 뒤 `run_meta.json`을 씁니다.
2. **`hyllfuzz/run.py`** (원본 + `--no_agent`, `--run_id` 추가)
   - `afl-fuzz -M master`를 띄우고, 10초 뒤 `agent/main.py`를 띄웁니다. `afl` 비교군은 `--no_agent`로 agent를 띄우지 않습니다.
3. **`agent/main.py`** (원본 + 로그 초기화, `--run_id`, SIGTERM 처리)
   - `globals`에 경로를 설정하고 `llm_log.init`으로 `llm_calls.jsonl`을 준비합니다.
   - 스레드 두 개를 띄웁니다.
     - **시드 감시** `monitor_seed_queue`: 180초마다 `task.Cond_Tracker.run()`
     - **정체 감시** `monitor_coverage_plateau`: 계속 돌면서, 마지막 시도 후 6초가 지났고 정체 상태면 `task.Cond_Solver.run()`
   - 종료 신호를 받으면 결과를 기다리던 호출을 모두 unsolved로 기록합니다(`llm_log.flush_pending`).

### 시드 감시 스레드: `Cond_Tracker` (원본 + 결과 판정)

AFL 큐에 새로 생긴 입력마다:

1. 이름에 `sync:agent`가 있으면(agent 입력을 AFL이 받아들임)
   - `llm_log.resolve_imported(src)`: 그 호출을 solved로 기록합니다(600초 넘게 걸렸으면 unsolved).
   - 원본 보상: 그 입력이 노린 조건의 점수를 +1.
2. 입력을 AutoTrace 빌드로 실행해 trace를 만들고, `autobug get-branch`로 `BRANCH.dump`(조건마다 "덮인 분기/전체 분기")를 얻습니다.
3. `globals.add_cond_value`로 조건 표를 갱신합니다.
   - 모든 분기가 덮인 조건은 목록에서 빠집니다(`never_interesting_conds`).
   - 일부만 덮인 조건은 `interesting_conds`(점수)와 `cond_status`(분기별로 그 분기를 탄 시드들)에 들어갑니다.

마지막으로 `llm_log.expire_pending`이 600초 넘게 결과가 없는 호출을 unsolved로 기록합니다.

---

## 4. 정체 한 번을 처리하는 과정

`Cond_Solver.run()`이 불리면 아래 순서로 진행합니다. 방법이 꺼져 있으면 해당 단계는 아무것도 하지 않고 지나갑니다.

```mermaid
flowchart TD
    A[정체 감지] --> M2{방법 2 켜짐?}
    M2 -->|예| E[run_escalating<br/>쉬는 중이면 종료]
    M2 -->|아니오| O[run 원본 루프]
    E --> SEL
    O --> SEL[조건 고르기 select_cond<br/>점수가 가장 높은 것<br/>- 결과 대기 중·skip된 것 제외 방법 2<br/>- 사전 단계 결과 대기 중 제외 방법 1<br/>- 미룬 것은 마지막에 방법 3]
    SEL --> SEED[그 조건에 닿는 시드 고르기<br/>최대 2개까지 차례로]
    SEED --> M3{방법 3: 입력과 무관?<br/>defer_if_input_independent}
    M3 -->|무관| D1[defer 기록, 이번 회차 끝]
    M3 -->|아님/꺼짐| M1{방법 1: 상수로 뚫림?<br/>try_dictionary}
    M1 -->|뚫림| D2[입력 저장, LLM 안 부름<br/>dict 기록은 AFL 판정 후]
    M1 -->|안 뚫림/꺼짐| SC[solve_cond]
    SC --> SL[slice 만들기<br/>방법 2: 레벨별 크기]
    SL --> M4[방법 4: 조건 뒤 코드 붙이기]
    M4 --> PR[프롬프트 만들기<br/>방법 5: 답 형식을 생성 프로그램으로]
    PR --> CALL[claude -p 호출]
    CALL --> ANS{답 처리}
    ANS -->|입력 생성| SAVE[agent queue에 저장<br/>결과 대기 등록]
    ANS -->|형식 오류| BAD[error 기록<br/>방법 2: 실패로 셈]
    ANS -->|환경 오류| ENV[error 기록<br/>방법 2: 세지 않고 60초 쉼]
```

### 원본 루프와 방법 2 루프의 차이

| | 원본 `run` | 방법 2 `run_escalating` |
|---|---|---|
| 한 번에 시도하는 조건 | 입력을 만들 때까지 조건을 바꿔 가며 계속 | 조건 하나만 시도하고 끝 |
| 시드 2개 모두 실패하면 | 조건을 목록에서 지움 | 지우지 않음(5회 상한이 정리). 단, slice를 하나도 못 만들면 지움 |
| slice 크기 | 항상 `--window 10`(선언 포함, 1000토큰) | 레벨 0/1/2 |
| 결과 대기 중인 조건 | 다시 고를 수 있음 | 고르지 않음 |

---

## 5. 파일별 설명

표시: **원본** = HyLLfuzz 그대로, **수정** = 원본에 우리가 손댐, **새** = 우리가 만듦

### 실행과 설정

| 파일 | 구분 | 하는 일 |
|---|---|---|
| `scripts/run_one.sh` | 새 | 실험 1회 실행. 비교군(`afl`/`hyllfuzz`/`smart`)과 방법(`--methods`)에 맞춰 `run.py`를 띄우고, 시간이 되면 멈추고, `run_meta.json`을 씀. `SAVE_LLM_IO=1`이면 프롬프트·응답 저장 |
| `scripts/targets/jq.env` | 새 | 대상 jq의 빌드·소스·시드 경로 |
| `hyllfuzz/run.py` | 수정 | AFL과 agent를 띄움. `--no_agent`(AFL만), `--run_id` 추가 |
| `agent/main.py` | 수정 | 두 스레드를 띄우는 진입점. 로그 초기화, 종료 처리, 켜진 방법을 로그에 출력 |
| `agent/globals.py` | 수정 | **모든 설정값과 공유 상태**. 조건 표(`interesting_conds`, `cond_status`)와 고르는 함수(`select_interesting_cond`, `select_seed_to_cond`). 방법별 켜짐 여부는 `SMART_METHODS`에서 읽음. 8절 참고 |

### 원본의 핵심 흐름

| 파일 | 구분 | 하는 일 |
|---|---|---|
| `agent/task.py` | 수정 | `Cond_Tracker`(3절)와 `Cond_Solver`(4절). 방법 1~5가 끼어드는 곳이 모두 여기 있음 |
| `agent/prompt.py` | 수정 | 프롬프트를 만들고(`prepare_prompt`, **문구는 원본 그대로**), LLM을 부르고, 답에서 입력을 꺼내 agent queue에 저장(`save_input_to_agent_queue`). 호출마다 `llm_calls.jsonl`에 기록 |
| `agent/utils.py` | 원본 | 시드 찾기(`retrive_seed`), trace 만들기(`dump_execution_trace`), 줄 수 세기 |

`task.py`의 `Cond_Solver` 주요 함수:

| 함수 | 하는 일 |
|---|---|
| `select_cond(excluded)` | 조건 고르기. 방법 1·2의 제외 목록, 방법 3의 미룬 목록 반영 |
| `select_seed` | 그 조건에 닿는 시드를 무작위로 하나 |
| `collect_trace` | 시드로 trace 만들기 |
| `slice_code(..., context_level)` | `autobug flip-branch`로 slice 만들기. `context_level`이 없으면 원본 옵션(`--window 10`) |
| `solve_cond(..., attempt)` | slice → (방법 4) → LLM 호출 → 결과 |
| `defer_if_input_independent` | 방법 3 |
| `try_dictionary` | 방법 1 |
| `run` / `run_escalating` | 원본 루프 / 방법 2 루프 |

### LLM 호출과 기록 (원본 OpenAI 호출을 대체)

| 파일 | 구분 | 하는 일 |
|---|---|---|
| `agent/llm_client.py` | 새 | `claude -p --output-format json`을 실행해 답과 토큰 수를 받음. **어떤 실패에도 예외를 던지지 않고** `LLMResult`(성공 여부, 오류 종류)를 돌려줌. 한도 초과면 60초 쉼. 기준선과 Smart Fuzzer가 같은 함수를 씀 |
| `agent/llm_log.py` | 새 | `llm_calls.jsonl`에 한 줄씩 기록(형식: `log_format.md`). 입력을 만든 호출은 "결과 대기"로 들고 있다가 AFL이 가져가면 solved, 600초가 지나면 unsolved로 씀. 결과가 나오면 방법 1·2에 알려 주는 콜백도 여기서 부름 |

### 방법별 모듈 (모두 새 파일)

| 파일 | 방법 | 하는 일 |
|---|---|---|
| `agent/dict_stage.py` | 1 | slice에서 상수 뽑기 → 시드에 넣어 후보 만들기 → 직접 실행해 확인. 혼자 실행하는 명령 포함 |
| `agent/roadblock_state.py` | 2 | roadblock마다 시도 수, 레벨, 결과 대기, skip 상태. `Attempt`가 호출 한 번의 결과를 받아 반영 |
| `agent/input_probe.py` | 3 (1·5도 사용) | **후보 입력을 AutoTrace 빌드로 실행해 그 조건에서 어느 분기를 탔는지 읽는 공용 도구**(`run_input`), 방법 1·3이 쓰는 빠른 분기 확인(`Prober`), 방법 3의 판별 |
| `agent/lookahead.py` | 4 | 조건 줄 다음부터 함수 끝까지 소스를 잘라 slice에 붙임 |
| `agent/generator.py` | 5 | 프롬프트의 답 형식 교체, LLM이 쓴 생성 프로그램을 bubblewrap 안에서 격리 실행, 만든 입력 전부 돌려주기(처음 방식: 하나 고르기) |

`input_probe.run_input`이 하는 일을 알아 두면 방법 1·3·5가 모두 이해됩니다.

1. 입력을 임시 파일로 쓰고 AutoTrace 빌드로 실행해 trace를 만듭니다.
2. 임시 폴더에서 `autobug get-branch`를 돌려 `BRANCH.dump`를 읽습니다. 시드 감시 스레드도 작업 폴더에 같은 이름의 파일을 쓰므로, 겹치지 않게 임시 폴더를 씁니다.
3. `{조건: 탄 분기 집합}`을 돌려줍니다. 호출하는 쪽은 "목표 조건에서 아직 안 덮인 분기를 탔나"를 봅니다.

방법 1·3은 `run_input` 대신 **빠른 분기 확인**(`input_probe.Prober`, `incidents.md` 5-4절)을 씁니다. 2단계의 `get-branch`가 시간의 약 90%를 쓰기 때문입니다.

1. 시드를 한 번 실행해, 기록에서 목표 조건의 줄이 나올 때마다 그 뒤에 같은 함수 안에서 실행된 줄 3개(`FAST_CHECK_LINES`)를 모아 둡니다(`successor_signatures`). `CLL`~`RET` 사이(호출된 함수의 줄)는 건너뜁니다. 어느 분기를 탔는지는 조건 바로 뒤에 어느 줄이 실행됐는지로 드러납니다.
2. 후보를 실행해 같은 방법으로 줄을 모읍니다. 모은 묶음의 집합이 시드와 **완전히 같을 때만** "시드와 같은 분기"로 보고 `get-branch`를 건너뜁니다. 조건 줄이 아예 없으면 "도달하지 못함"입니다. 2026-12-09 전에는 "시드 묶음의 부분집합"이면 같다고 봤는데, 반복문 안의 조건에서 틀렸습니다(시드는 두 분기를 다 지나고 후보는 한쪽만 지나도 "같음"이 됨, `incidents.md` 5-5절).
3. 그 밖의 후보는 `get-branch`로 확정합니다(정밀 확인). 이때 기록에서 **목표 조건이 있는 파일의 줄만 남겨**(`trim_trace`, `TRIM_TRACE=0`으로 끔) 넘깁니다. `get-branch`는 기록의 줄 하나하나가 어느 `if`/`switch`의 어느 가지 안에 있는지 보고 그 조건의 분기 결과에 더하는데, 한 조건 안의 줄은 모두 그 조건의 파일에 있으므로 다른 파일의 줄을 빼도 그 조건의 결과는 같습니다. 대신 읽는 줄과 분석하는 소스 파일이 크게 줄어듭니다. 조건과 본문이 한 줄에 있으면 줄로는 구분되지 않는데, `get-branch`도 줄 단위로 판정하므로 마찬가지입니다.
4. 시드의 기록에 조건 줄이 보이지 않으면(조건이 여러 줄에 걸친 경우 등) 그 roadblock은 모든 후보를 정밀 확인합니다. `FAST_BRANCH_CHECK=0` 환경 변수로 끌 수 있습니다. 원본의 시드 분석(`Cond_Tracker`)과 방법 5는 이것을 쓰지 않습니다.

---

## 6. 방법별 요약

켜는 법은 모두 같습니다: `scripts/run_one.sh smart <대상> <폴더> <초> --methods m1,m2,...` (`SMART_METHODS` 환경 변수로 agent에 전달). 꺼져 있으면 원본과 똑같이 동작하고, 테스트로 확인합니다.

| 방법 | 한 줄 요약 | 언제 | 코드 | 기록 | 설계 문서 |
|---|---|---|---|---|---|
| 1 사전 단계 | slice의 상수를 시드에 넣은 후보를 직접 실행해 보고, 뚫리면 LLM을 안 부름 | roadblock당 첫 호출 전 한 번 | `dict_stage.py`, `task.try_dictionary` | `decision: "dict"` | `design_dictionary_stage.md` |
| 2 문맥 확장 | 작은 slice로 시작해 실패할 때마다 키움, 5번 실패하면 skip | 매 호출 | `roadblock_state.py`, `task.run_escalating` | `context_level`, `decision: "skip"` | `design_context_escalation.md` |
| 3 미루기 | AFL 큐의 다른 시드 8개를 실행해도 조건 줄의 실행 횟수와 바로 뒤 줄이 시드와 모두 같으면 입력과 무관으로 보고 뒤로 미룸(2026-12-10까지는 바이트 변형으로 분기가 바뀌는지 봄) | roadblock당 첫 호출 전 한 번 | `input_probe.py`, `task.defer_if_input_independent` | `decision: "defer"` | `design_input_independent.md` |
| 4 뒤쪽 검사 | 조건 뒤 함수 끝까지의 코드를 보여 주고 뒤쪽 검사까지 만족하게 함 | 매 호출 | `lookahead.py`, `task.solve_cond` | (그대로) | `design_lookahead.md` |
| 5 생성 프로그램 | 입력 대신 `generate(rng)` 프로그램을 받아 여러 입력을 만들고 전부 넣음. 정체 중 호출 사이 최소 간격(기본 30초, `main.may_solve`) | 매 호출 | `generator.py`, `prompt.generate_input_to_cond`, `main.py`, `llm_log.add_pending`, `globals.claim_group_reward` | (그대로) | `design_generator.md` |

### 방법 2의 실패 세기 (가장 헷갈리는 부분)

| 호출 결과 | 시도 수 | 레벨 | 그 밖에 |
|---|---|---|---|
| 형식 오류(답이 없음, 방법 5에서 프로그램 없음·전부 예외) | +1 | +1 | |
| 즉시 판정: 안 뒤집힘(2026-12-10부터 기본) | +1 | +1 | 같은 회차에서 같은 시드로 바로 다시 호출 |
| 즉시 판정: 뒤집힘 | 0으로 | 0으로 | 회차 끝 |
| unsolved(600초 안에 AFL이 안 가져감, `M2_IMMEDIATE_VERDICT=0`일 때) | +1 | +1 | 결과가 나올 때까지 그 roadblock은 안 고름 |
| solved(`M2_IMMEDIATE_VERDICT=0`일 때) | 0으로 | 0으로 | |
| 환경 오류(타임아웃, 한도 초과, 빈 응답, CLI 오류) | 그대로 | 그대로 | 60초 동안 새 호출 안 함 |
| 시도 수가 5가 됨 | | | `skip` 한 줄 기록, 다시 안 고름 |

---

## 7. 남는 파일 (결과 폴더 `<out>/`)

| 경로 | 만드는 곳 | 내용 |
|---|---|---|
| `master/queue/`, `master/fuzzer_stats`, `master/plot_data` | AFL | AFL 원래 출력 |
| `agent/queue/` | agent | agent가 만든 입력 |
| `agent/llm_calls.jsonl` | `llm_log.py` | **호출·판단 기록. 비용과 효과 계산의 근거.** 형식은 `log_format.md` |
| `agent/generators/call_NNNNNN.py` | 방법 5 | LLM이 쓴 생성 프로그램 |
| `agent/llm_io/` | `--save_llm_io` 또는 `SAVE_LLM_IO=1` | 호출마다 프롬프트, 응답, 메타 |
| `agent/agent_solver_stats`, `agent/agent_tracker_stats` | 원본 | 원본 HyLLfuzz의 통계(호출마다 한 줄, 큐 분석마다 한 줄) |
| `run_meta.json`, `run_one.log` | `run_one.sh` | 실행 조건(커밋, 방법, 시간, 장비)과 실행 로그 |

`llm_calls.jsonl`의 `decision` 값: `call`(LLM 호출), `dict`(방법 1), `skip`(방법 2 상한), `defer`(방법 3).

---

## 8. 설정값 모음 (`agent/globals.py`)

| 이름 | 값 | 뜻 |
|---|---|---|
| `STUCK_THRESHOLD` | 90 | 이만큼(초) 새 경로가 없으면 정체 |
| `MAX_SELECTION_TRIES` | 2 | 한 조건에 시도하는 시드 수 |
| `MAX_PROMPT_TRIES` | 2000 | 전체 호출 상한(넘으면 agent 종료) |
| `llm_model` | `sonnet` | `claude -p`의 모델 |
| `llm_timeout_sec` | 300 | 호출 1번의 시간 제한 |
| `llm_rate_limit_cooldown_sec` | 60 | 한도 초과(방법 2에서는 모든 환경 오류) 뒤 쉬는 시간 |
| `llm_result_timeout_sec` | 600 | AFL이 가져가기를 기다리는 시간(넘으면 unsolved) |
| `smart_methods` | `SMART_METHODS`에서 | 켜진 방법 목록 |
| `CONTEXT_LEVELS` | 3/끔/300, 10/켬/1000, 20/켬/3000 | 방법 2 레벨별 앞뒤 줄 수/선언/토큰 |
| `MAX_ROADBLOCK_ATTEMPTS` | 5 | 방법 2 상한 |
| `M2_IMMEDIATE_VERDICT` | 켬 | 방법 2 즉시 판정(환경 변수 `M2_IMMEDIATE_VERDICT=0`으로 끔) |
| `PROBE_RULE`, `PROBE_QUEUE_SEEDS` | `queue`, 8 | 방법 3 판별 규칙(`mutants`는 처음 규칙), 실행할 큐 시드 수 |
| `PROBE_MUTANTS`, `PROBE_MAX_BYTES`, `PROBE_MIN_REACHED` | 8, 8, 2 | 방법 3 처음 규칙의 변형 수, 바꿀 바이트 최대, 판정에 필요한 최소 실행 수(두 규칙 공통) |
| `PROBE_EXEC_TIMEOUT_SEC` | 10 | 후보 실행 1번의 시간 제한 |
| `DICT_MAX_CONSTANTS`, `DICT_MAX_CANDIDATES` | 16, 32 | 방법 1 상수·후보 수 |
| `LOOKAHEAD_LINES` | 30, 60, 120 | 방법 4가 붙이는 최대 줄 수(방법 2 레벨별, 꺼져 있으면 60) |
| `GEN_INPUTS`, `GEN_CHECK_MAX` | 32, 16 | 방법 5 생성 입력 수, 처음 방식에서 직접 확인하는 수 |
| `GEN_QUEUE_ALL` | 켬 | 방법 5에서 생성 입력 전부 넣기(`GEN_QUEUE_ALL=0`이면 하나만) |
| `GEN_SANDBOX` | `bwrap` | 방법 5 생성 프로그램을 bubblewrap 안에서 실행(네트워크 없음, 홈·`/tmp` 가림). 없으면 실행하지 않고 `error`. `none`은 조치 전 방식으로 비교에만 씀(`security_review.md`) |
| `MIN_CALL_INTERVAL_SEC` | 방법 5면 30, 아니면 0 | 정체 중 한 회차가 끝난 뒤 다음 회차까지 최소 간격(초) |
| `GEN_TIMEOUT_SEC`, `MAX_GEN_INPUT_BYTES` | 20, 2,048바이트 | 방법 5 프로그램 시간 제한, 큐에 넣는 입력 크기 상한(넘으면 `generator.admit()`이 버리고 `oversize_dropped.jsonl`에 기록) |

숫자는 예비 실행 뒤 조정할 수 있습니다. 바꾸면 `decisions.md`에 기록합니다.

---

## 9. 테스트

```bash
python3 -m unittest discover hyllfuzz/agent/tests   # agent (LLM은 가짜, 실제 호출 없음)
python3 -m unittest discover scripts/tests          # run_one.sh (가짜 afl-fuzz)
```

| 테스트 파일 | 확인하는 것 |
|---|---|
| `test_llm_client.py` | `claude -p` 출력 해석, 모든 실패 종류, 기록 형식, solved/unsolved 판정 |
| `test_roadblock_state.py` | 방법 2: 레벨, 실패 세기, skip, 재선택 금지, 쉬기, 꺼졌을 때 원본과 같음, 스레드 |
| `test_immediate_verdict.py` | 방법 2 즉시 판정: 같은 회차의 재호출과 레벨, 뒤집힘 뒤 초기화, skip, 확인 실패 시 대기, 꺼졌을 때 |
| `test_input_probe.py` | 방법 3: 판정 규칙, 실제 하위 프로세스 실행, 상대 경로, 루프 연동 |
| `test_queue_rule.py` | 방법 3 규칙 `queue`: 실행 횟수와 줄 묶음, 큐 시드 고르기, 판정, `get-branch`를 부르지 않음 |
| `test_fast_check.py` | 빠른 분기 확인: 기록에서 조건 뒤 줄 뽑기(호출된 함수 건너뛰기, 반복 줄, 반환·종료, 경로), `get-branch` 생략·확정·대체 경로, 부분집합은 "같음"이 아님(반복문), 기록 줄이기(목표 파일 줄만, 결과 같음), 방법 1·3에서 결과가 꺼졌을 때와 같음 |
| `test_dict_stage.py` | 방법 1: 상수 뽑기, 후보, 뒤집힘 확인, 기록, 루프 연동, 측정 도구 |
| `test_lookahead.py` | 방법 4: 함수 끝 찾기(문자열·주석 안 중괄호 무시), 프롬프트 반영 |
| `test_generator.py` | 방법 5: 프로그램 꺼내기, 격리 실행(무한 루프·예외·잘못된 반환), 선택, 프롬프트 교체, 전부 넣기(한 번만 판정·보상), 호출 간격 |
| `test_roadblock_neighbors.py` | 방법 4 측정 도구 |
| `test_llm_input_outcome.py` | LLM 입력 결과 측정 도구: 파일 이름 읽기, 세 갈래 분류, 토큰, `llm_io`로 방법 1 입력 빼기, 폴더가 없어도 계속 |
| `test_run_summary.py` | 실행 요약 도구: 비용 계산식, 정확한 Mann-Whitney p와 Â12, 예시 데이터, 두 묶음 비교, 깨진 줄과 없는 폴더 |
| `test_sandbox_equivalence.py` | 격리 전후 비교 도구: 판정 네 가지, 큐와 대조, bubblewrap이 없을 때 종료 코드 2(맥에서는 가짜 `bwrap`) |
| `scripts/tests/test_run_one.py` | 비교군별 실행, 방법 전달, 종료 처리, `run_meta.json`, 오류 코드 |

테스트에서는 AutoTrace 빌드와 `autobug` 대신 같은 방식으로 동작하는 작은 가짜 스크립트를 실제로 실행합니다. **실제 퍼저와 실제 LLM으로는 아직 한 번도 돌려 보지 않았습니다**(Linux 필요).

---

## 10. 도구 (따로 실행하는 스크립트)

| 명령 | 하는 일 |
|---|---|
| `python3 hyllfuzz/agent/llm_client.py "<프롬프트>"` | 퍼저 없이 LLM에 한 번 물어보기 |
| `python3 hyllfuzz/agent/dict_stage.py --slice S.c --seed SEED --show` | 방법 1이 뽑는 상수와 후보 보기(Mac에서도 됨). `--cond` 등을 더 주면 실제 실행 |
| `python3 hyllfuzz/agent/tools/dict_upper_bound.py <out>` | 기준선 실행에서 방법 1이 대신할 수 있는 몫의 상한 |
| `python3 hyllfuzz/agent/tools/roadblock_neighbors.py <out>` | 기준선 로그에서 줄줄이·나란히 막힘의 호출 비율(방법 4의 효과 상한) |
| `python3 hyllfuzz/agent/tools/llm_input_outcome.py <out> --subject .. --source-dir .. --analyzer ..` | agent 큐의 LLM 입력을 `Prober`의 정밀 경로로 다시 실행해, 파일 이름의 목표 조건에서 덮이지 않은 분기를 탔는지로 정확한 성공 / 우연한 성공(`+cov` 반입) / 실패로 셈. 호출 수, 토큰, 정확한 성공 1건당 토큰. 기준선과 `smart`에 똑같이 씀. 실행 결과 폴더에는 쓰지 않음 |
| `python3 hyllfuzz/agent/tools/run_summary.py <기준 실행들> <비교 실행들>` | 끝난 실행들을 부모 폴더별로 묶어 경로, bitmap(최종과 지정 분), 호출, 오류, 토큰, C1(두 가지 캐시 단가), `sync:agent`/`+cov`, 크래시를 표로. 두 묶음이면 평균 변화율, 정확한 Mann-Whitney p, Â12. A의 빠른 확인용이고 공식 값은 정우의 B2·B4·B6 |
| `python3 hyllfuzz/agent/tools/sandbox_equivalence.py --queue <out>...` | 저장된 생성 프로그램을 조치 전 방식과 bubblewrap 방식으로 실행해 입력이 바이트 단위로 같은지 비교(`security_review.md` "조치 확인"). 실행 결과 폴더에는 쓰지 않음 |

두 측정 도구는 `SAVE_LLM_IO=1 scripts/run_one.sh hyllfuzz jq <out> 3600`으로 기준선을 한 번 돌린 결과에 씁니다.

---

## 11. 원본에서 알고 있어야 할 동작

기준선을 원본 그대로 두려고 고치지 않은 것들입니다.

- **정체 감시 루프에 쉬는 시간이 없음:** `monitor_coverage_plateau`는 `sleep` 없이 돌며 `fuzzer_stats`를 계속 읽어 CPU 한 코어를 씁니다. `afl` 비교군(agent 없음)만 이 부담이 없습니다.
- **시드가 하나뿐인 조건의 반복 호출:** 원본 루프는 시드가 하나뿐인 조건에서 입력을 못 만들면 조건을 지우지 못하고 같은 조건을 다시 골라, 입력을 만들 때까지 쉬지 않고 LLM을 부릅니다. 방법 2가 켜지면 이 반복이 없습니다.
- **SIGINT 처리 버그:** 원본 `signal_handler`는 Ctrl+C 때 오류가 납니다. 실험은 SIGTERM으로 멈추므로 영향이 없습니다.
- **작업 폴더 사용:** 원본은 `TRACE_*.dump`, `BRANCH.dump`, `SLICED_CODE.c`를 작업 폴더에 씁니다. 우리가 만든 후보 실행(`input_probe`, `generator`)은 임시 폴더를 씁니다.

---

## 12. "이걸 바꾸려면 어디를 보나"

| 하고 싶은 것 | 볼 곳 |
|---|---|
| 숫자(레벨, 상한, 후보 수 등) 조정 | `agent/globals.py` (8절), 바꾸면 `decisions.md` |
| 조건 고르는 규칙 | `task.Cond_Solver.select_cond`, `globals.select_interesting_cond` |
| 한 회차의 순서(방법 3 → 1 → 호출) | `task.Cond_Solver.run_escalating`, `run` |
| LLM 호출 방식(모델, 시간 제한, 실패 분류) | `agent/llm_client.py`. 기준선과 같이 쓰므로 바꾸면 두 비교군 모두 영향 |
| 기록 형식 | `agent/llm_log.py`. **인터페이스라 정우 승인 필요**(`log_format.md`) |
| 프롬프트 문구 | `agent/prompt.py`의 `SYSTEM_PROMPT`, `prepare_prompt`. **원본 문구 변경은 사용자 허락 필요.** 방법 4·5의 추가 문구는 `lookahead.PROMPT_SENTENCE`, `generator.INSTRUCTION` |
| 실험 실행 방법 | `scripts/run_one.sh`. **인터페이스라 정우 승인 필요**(`evaluation_metrics.md` 10.4) |
| 새 방법 추가 | 모듈을 새로 만들고 `globals`에 켜짐 여부(`"m6" in smart_methods`), `task.py`에서 부름, 꺼졌을 때 원본과 같다는 테스트, 설계 문서, `decisions.md` |
