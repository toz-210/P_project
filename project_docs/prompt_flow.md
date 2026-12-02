# HyLLfuzz 원본의 프롬프트 생성 흐름

이 문서는 원본 HyLLfuzz(`baseline-original` 태그)가 roadblock을 고르고, 코드를 슬라이싱해 프롬프트를 만들고, LLM 응답을 AFL 시드로 넣기까지의 과정을 정리한 것입니다.
줄 번호는 `feat/claude-sonnet` 브랜치의 현재 파일 기준입니다. Python 파일에는 `--save_llm_io` 기능이 추가되어 있어서 원본과 줄 번호가 조금 다릅니다.

## 0. 전체 흐름

```
afl-fuzz -M master ──(새 queue 항목)──▶ seed_monitor 스레드 (Cond_Tracker)
     ▲                                   AutoTrace 바이너리 실행 → autobug get-branch
     │                                   → 조건별 커버리지 표 (globals.cond_status)
     │
     │ AFL sync                          plateau_monitor 스레드 (Cond_Solver)
     │ (<out>/agent/queue)               정체 감지 → 조건·시드 선택
     │                                   → autobug flip-branch (슬라이싱, SLICED_CODE.c)
     └──────────── 새 시드 ◀───────────── → prompt.generate_input_to_cond (LLM 호출)
```

에이전트와 AFL은 파일로만 통신합니다. AFL 코드에는 에이전트를 위한 수정이 없고, AFL의 표준 병렬 동기화(`-M`) 기능을 그대로 씁니다.

## 1. roadblock(목표 조건)을 정하는 과정

### 1-1. 조건 커버리지 수집: `agent/task.py` `Cond_Tracker`

`agent/main.py` `Agent.monitor_seed_queue`가 180초마다 `Cond_Tracker.run` → `analyze_seed_queue`를 호출합니다.

1. 마지막으로 확인한 이후 AFL `master/queue`에 새로 생긴 시드마다 `Cond_Tracker.dump_cond`를 실행합니다.
   - `utils.dump_execution_trace`: `-O0 -g`로 빌드한 뒤 AutoTrace로 계측한 바이너리(`*.autotrace`)를 `TRACE_DUMP=<파일>` 환경변수와 함께 실행합니다. 결과는 줄 단위 실행 트레이스(`EXE`/`CLL`/`RET` 이벤트, `파일:줄`)입니다.
   - `autobug get-branch <src_dir> <trace> --output /dev/null`: 트레이스에서 실행된 모든 `if`/`switch`의 분기 커버리지를 현재 디렉터리의 `BRANCH.dump`에 씁니다. 형식은 `/abs/path/file.c:123 [1]/2`입니다(`if`는 1=then, 2=else, `switch`는 case 번호).
2. `Cond_Tracker.track_cond`가 `BRANCH.dump`를 읽어 다음 두 함수를 호출합니다.
   - `globals.add_cond_value`: 모든 분기를 커버한 조건은 `never_interesting_conds`로 보냅니다. 일부만 커버한 조건은 `cond_status[cond][branch] = {seed_id, ...}`에 기록하고, `interesting_conds[cond] = 0`(점수)으로 등록합니다.
   - `globals.shrink_cond_status`: 여러 시드의 기록을 합쳐 모든 분기가 커버되면 대상에서 뺍니다.
3. 시드 이름에 `sync:agent`가 있으면 에이전트가 만든 시드를 AFL이 "흥미롭다"고 받아들인 것입니다. 이때는 원래 에이전트 시드의 파일명에서 목표 조건을 복원해 `update_cond_interestingness(cond, +1)`로 점수를 올립니다.

**요약:** roadblock 후보는 "어떤 시드도 모든 분기를 커버하지 못한 `if`/`switch` 조건"입니다. 기준은 AFL의 엣지 커버리지가 아니라 AutoBug가 소스 수준에서 판단한 분기 커버리지입니다.

### 1-2. 정체 감지와 선택: `agent/main.py`, `agent/task.py` `Cond_Solver`

- `Agent.if_fuzzer_stuck`은 `master/fuzzer_stats`의 `last_path`(마지막 새 경로 발견 시각)를 봅니다. 그 시각이 `globals.STUCK_THRESHOLD`(90초)보다 오래되면 정체로 판단합니다.
- 정체 상태이고 직전 해결 시도 후 6초가 지났으면 `Agent.monitor_coverage_plateau`가 `Cond_Solver.run`을 호출합니다.
- **조건 선택:** `Cond_Solver.select_cond` → `globals.select_interesting_cond(FAVOR)`가 `interesting_conds`에서 점수가 가장 높은 조건 하나를 고르고, 동점이면 무작위로 고릅니다.
  - 점수는 처음에 0입니다.
  - LLM이 시드를 만들어 내면(`solve_cond` 성공) -1입니다.
  - AFL이 그 시드를 받아들이면 +1입니다.
- **시드 선택:** `Cond_Solver.select_seed` → `globals.select_seed_to_cond(RANDOM)`가 시드를 고릅니다.
  - 그 조건에서 이미 커버된 분기 중 하나를 무작위로 고르고, 그 분기를 지난 시드 중 하나를 무작위로 고릅니다.
  - 반환값 `branch`는 고른 분기 하나가 아니라 **이미 커버된 분기 번호 전체 목록**입니다(예: `[1]`). 이 값은 슬라이서에 "이 분기들은 이미 커버됨"이라는 정보로 전달됩니다.
- 한 조건에 대해 서로 다른 시드로 최대 `MAX_SELECTION_TRIES`(2)번 시도합니다. 모두 실패하면 `shrink_interesting_conds`로 그 조건을 **영구히** 제외합니다. 한 번 성공하면 그 회차는 바로 끝납니다(한 번에 한 조건).
- 전체 LLM 호출이 `MAX_PROMPT_TRIES`(2000)회를 넘으면 에이전트가 멈춥니다.

## 2. 코드 슬라이싱: 범위를 누가 어떻게 정하는가

### 2-1. 에이전트가 넘기는 값: `agent/task.py` `Cond_Solver.slice_code`

```
autobug flip-branch <source_code_dir> <trace>
        --target <cond_key>          # 예: /home/.../gas/as.c:1259  (목표 조건 위치)
        --coverage "[1]"             # 이미 커버된 분기 번호
        --output SLICED_CODE.c       # 현재 디렉터리에 씀 (매 호출마다 덮어씀)
        --comments                   # 소스의 주석도 함께 출력
        --window 10                  # 목표 줄 주변 문맥
```

트레이스는 `Cond_Solver.collect_trace`가 선택한 시드로 AutoTrace 바이너리를 다시 실행해 얻습니다.
에이전트가 정하는 것은 **목표 위치, 커버된 분기, 문맥 창 크기(10), 주석 포함 여부**입니다. 나머지 범위는 AutoBug가 정합니다.
특히 `--tokens`는 넘기지 않으므로 기본값 1000을 씁니다. `--end`와 `--context`도 기본값(트레이스 전체, 문맥 포함)입니다.

### 2-2. AutoBug가 정하는 범위: `agent/AutoBug/AutoBug.cpp`

1. **트레이스 읽기**: `parseTrace` (3325행)
   - 트레이스를 `push_front`로 쌓으므로 `T`는 **시간의 역순**(마지막 실행 줄이 맨 앞)이 됩니다.
   - `--target`과 문자열이 정확히 같은 위치가 **처음 실행된 지점** 하나에 `target` 표시를 합니다. 끝까지 찾지 못하면 트레이스의 첫 이벤트(`T.back()`)에 표시합니다(3372행).
2. **역방향 데이터 흐름 슬라이싱**: `summarizeTrace` (3434행)
   - `T`를 앞에서부터, 즉 실행의 끝에서 시작으로 거슬러 올라가며 처리합니다.
   - 살아 있는 변수 집합 `Ls`가 비어 있으므로 목표 지점 이전(시간상 이후)의 줄은 출력되지 않습니다. 목표 줄에서 `isLive(..., live_0 = E.target)`가 참이 되면서 목표 조건식의 변수들이 `Ls`에 들어갑니다.
   - 그 뒤로 거슬러 올라가며 `isLive`(2625행)로 각 줄이 관련 있는지 판단합니다. 관련 있는 줄의 조건은 다음과 같습니다.
     - `Ls`의 변수에 **값을 쓰는** 식 (lvalue)
     - 조건식 안에서 `Ls`의 변수를 **읽는** 식
     - 관련 있는 줄에 나온 변수는 다시 `Ls`에 추가됩니다(전이적 의존).
   - 함수 경계는 `CLL`/`RET` 이벤트로 넘습니다. 살아 있는 인자와 매개변수, 반환값을 `setLive`(2920행)로 이어 주어 호출자와 피호출자 코드까지 따라갑니다.
   - 관련 있는 줄은 `slice`(2555행)와 `print`(2370행)로 출력에 추가됩니다. 이때 그 줄이 속한 함수의 시그니처와 블록 괄호도 함께 출력되고, 식에 나온 이름·타입·필드는 `Ns`/`Ts`/`Fs`에 모입니다.
3. **목표 줄 변환**: 3680~3720행
   - 목표 `if`는 그 자리에 `assert(...)`로 바꿔 출력합니다.
   - 커버된 분기 마스크 = 이 트레이스에서 관찰된 분기 | `--coverage`.
   - then만 커버됐으면 `assert(!(cond));`, else만 커버됐으면 `assert(cond);`를 씁니다. 관찰된 것이 없으면 else가 커버된 것으로 봅니다(3688행).
   - 출력에는 `/* BRANCH LOCATION */` 주석이 붙습니다.
   - `switch`는 `getSwitchAssert`(2904행)가 아직 커버되지 않은 `case` 값들에 대한 assert를 만듭니다.
   - 양쪽이 이미 다 커버됐으면 오류로 끝나고, 에이전트는 이를 슬라이싱 실패로 처리합니다.
4. **문맥 창**: 목표 줄 기준 `-window`부터 `+window-1`까지, 즉 위로 10줄·아래로 9줄을 출력합니다. 같은 함수 안의 줄만 포함합니다(3731행).
5. **길이 제한**: 한 줄을 처리할 때마다 `Printer::getTokenCount`를 확인합니다. AutoBug 자체 기준(식별자 하나 = 1토큰, 기호 하나 = 1토큰)으로 출력 토큰이 `--tokens`(기본 1000) 이상이 되면 거슬러 올라가기를 멈춥니다(3755행). **제한 단위는 줄 수가 아니라 이 토큰 수**입니다.
6. **선언 문맥 추가**: `printContext` (3096행)
   - 모인 이름·타입·필드에 해당하는 매크로(`#define`), 구조체(관련 필드만), enum, typedef, 전역변수 선언을 덧붙입니다.
   - 이 부분은 토큰 제한이 적용된 **뒤에** 추가되므로, 최종 출력은 1000토큰을 넘을 수 있습니다.

**요약:** 슬라이스는 "선택된 시드의 실제 실행 경로 위에서, 목표 조건식의 변수에 영향을 준 줄들"을 실행 역순으로 약 1000토큰까지 모은 것입니다. 여기에 목표 줄 주변 ±10줄과 관련 선언이 붙습니다.

## 3. 프롬프트 구성: `agent/prompt.py`

`Cond_Solver.solve_cond` → `prompt.generate_input_to_cond` → `prepare_prompt` 순서로 호출되며, 메시지는 두 개입니다.

- **system** (`SYSTEM_PROMPT`)
  - LLM에 concolic testing 전문가 역할을 줍니다.
  - "슬라이스 코드의 assertion은 주어진 입력으로 도달했지만 만족되지 않았다. assertion을 만족하는 새 입력을 만들어라. 입력 형식을 고치는 게 목적이 아니다"라고 지시하고, 단계별 지침을 덧붙입니다.
- **user** (`prepare_prompt`)
  - 테스트 대상 이름(`--subject_name`)을 넣습니다.
  - "같은 형식을 유지하고, 답을 `` ```my_answer: <답>``` `` 형식으로 써라"라고 지시합니다.
  - `SLICED_CODE.c`의 전체 내용을 넣습니다.
  - 선택된 시드를 넣습니다. 시드를 `rb`로 읽은 `bytes`를 f-string에 그대로 넣으므로, 프롬프트에는 **Python bytes 표현**(`b'...\x00...'`)으로 들어갑니다.
- 모델 설정은 `globals.py`에 있습니다: `gpt-4o`, temperature 0.5, top_p 1.0, max_tokens 4095.
- 한 조건당 호출 횟수는 `globals.prompting_times`(1)입니다.
- `globals.agent_mode`가 `running`이 아니면 마지막 메시지를 `<out>/agent/messages.json`에, 슬라이스를 `<out>/agent/message/`에 복사해 둡니다(디버깅용).

## 4. LLM 출력 처리와 시드 투입

1. `generate_input_to_cond`가 응답 텍스트에서 `` ```my_answer: `` 다음부터 다음 `` ``` `` 앞까지를 잘라냅니다. 이 표시가 없으면 실패입니다.
2. 잘라낸 문자열에 `ast.literal_eval`을 적용합니다.
   - 결과가 `bytes` 리터럴(`b'...'`)이면 그대로 씁니다.
   - `str`이면 UTF-8로 인코딩합니다.
   - `literal_eval`이 실패하면 경고만 남기고 **잘라낸 원문 문자열을 그대로** 시드로 씁니다.
3. `save_input_to_agent_queue`가 `<out>/agent/queue/`에 시드 파일을 씁니다.
   - 파일명은 `id:<6자리 번호>,<cond_key의 '/'를 '+'로 바꾼 것>,<커버된 분기를 '-'로 이은 것>`입니다.
   - 예: `id:000008,+home+...+as.c:1259,1`
   - 이 파일명은 1-1의 3번에서 보상을 줄 때 다시 파싱되므로 형식을 바꾸면 안 됩니다.
4. 시드를 하나라도 저장했으면 `solve_cond`는 `True`를 반환하고, 조건 점수가 -1 됩니다. 결과는 `<out>/agent/agent_solver_stats`에 한 줄로 기록됩니다.
5. **AFL 쪽**: `afl-fuzz.c` `sync_fuzzers`(6678행)가 출력 디렉터리의 다른 하위 폴더들(`agent` 포함)의 `queue/`를 주기적으로 훑습니다. 이름이 `id:NNNNNN`으로 시작하는 새 파일을 대상 프로그램으로 실행해 보고, **새 커버리지를 내는 경우에만** `master/queue/`에 `id:...,sync:agent,src:NNNNNN`으로 저장합니다. 즉 LLM이 만든 입력이 모두 퍼저 큐에 들어가는 것은 아닙니다.

## 5. 원본 동작에서 알아 둘 점

- `agent_solver_stats`의 `target` 값 안에 쉼표가 있습니다. 그래서 CSV로 읽으면 열이 하나 밀립니다.
- `SLICED_CODE.c`, `BRANCH.dump`, `TRACE_<thread>.dump`는 모두 에이전트를 실행한 **현재 디렉터리**에 쓰이고, 매번 덮어써집니다.
- `monitor_seed_queue`와 `monitor_coverage_plateau`의 `while` 루프에는 `sleep`이 없습니다. 그래서 두 스레드가 CPU를 계속 사용합니다.
- 슬라이싱이나 프롬프트가 실패한 경우에도 시도 횟수(`selected_seed_counter`)가 늘어납니다. 2번 실패하면 그 조건은 다시 시도하지 않습니다.

## 6. 이 브랜치에서 추가한 기록 기능

- **`--save_llm_io`** (`run.py`), 또는 에이전트를 직접 실행할 때 `--llm_io_dir <dir>` (`agent/main.py`)
  - `<out>/agent/llm_io/`(또는 지정한 폴더)에 LLM 호출마다 다음 파일을 저장합니다.
    - `call_NNNNNN_prompt.txt`: system/user 메시지 전문
    - `call_NNNNNN_response.txt`: 모델 응답 전문(가공 전)
    - `call_NNNNNN_meta.json`: 목표 조건, 시드 경로, 슬라이스 줄 수, 모델 설정, 시작/종료 시각, `finish_reason`, 토큰 사용량, 오류
  - API 오류가 나면 response 파일 없이 meta에 `error`가 기록됩니다.
  - 구현은 `prompt.save_llm_io`, `globals.set_llm_io_dir`, `globals.next_llm_call_id`입니다.
- **슬라이스 줄 수 기록**
  - `Cond_Solver.solve_cond`가 `utils.count_lines(SLICED_CODE.c)`로 프롬프트에 들어간 슬라이스 코드의 줄 수를 셉니다(빈 줄 포함).
  - 이 값은 세 곳에 기록됩니다.
    - INFO 로그
    - `agent_solver_stats`의 마지막 열 `sliced_code_lines`
    - meta 파일
