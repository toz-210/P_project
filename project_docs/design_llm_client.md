# 설계: LLM 호출을 `claude -p`로 교체

- 상태: 구현 완료, 실험 전 (2026-12-02)
- 작업 브랜치: `feat/llm-client`
- 관련 문서: `decisions.md`(결정 이력), `log_format.md`(기록 형식), `prompt_flow.md`(원본 흐름)

## 한 줄 요약

`agent/prompt.py`의 OpenAI 호출을 `claude -p`(Sonnet 고정) 호출로 바꾸고, 호출 함수를 `agent/llm_client.py`로 분리합니다. 호출마다 `llm_calls.jsonl`에 한 줄을 남기는데, `solved`/`unsolved`는 원본과 같은 기준으로 판정합니다. AFL이 생성 입력을 큐로 가져오면 `solved`, 일정 시간 안에 가져오지 않으면 `unsolved`입니다(결정 A3). 프롬프트 내용은 바꾸지 않습니다.

## 1. 전체 흐름

```mermaid
flowchart TD
    A[정체 감지<br/>plateau_monitor] --> B[조건·시드 선택<br/>슬라이스 생성]
    B --> C["llm_client.call_llm()<br/>claude -p, 빈 임시 폴더"]
    C -->|빈 응답·JSON 오류·타임아웃·한도 초과| E1["jsonl 기록<br/>result = error"]
    C -->|응답 받음| D{my_answer 형식?}
    D -->|없음| E1
    D -->|있음| F["시드 저장<br/>agent/queue/id:N,..."]
    F --> P[("대기 목록<br/>pending[N]")]
    F -.->|AFL sync| G{AFL이 새 커버리지로<br/>가져갔나?}
    G -->|예: master/queue에<br/>sync:agent,src:N| H["Cond_Tracker가 발견<br/>(180초마다)"]
    H --> E2["jsonl 기록<br/>result = solved"]
    G -->|아니오| T["결과 대기 시간(600초) 초과"]
    T --> E3["jsonl 기록<br/>result = unsolved"]
    P -.-> H
    P -.-> T
```

호출이 실패하면 바로 기록합니다. 시드를 저장한 경우에는 AFL의 판단을 기다렸다가 기록합니다. 그래서 `solved`/`unsolved` 줄은 호출 후 몇 분이 지나서 쓰입니다.

## 2. 구성 요소

| 파일 | 역할 | 비고 |
|---|---|---|
| `agent/llm_client.py` (새 파일) | `call_llm(system_prompt, user_prompt) -> LLMResult` | 퍼저 없이 단독 실행·테스트 가능 (`python3 llm_client.py "질문"`) |
| `agent/llm_log.py` (새 파일) | `llm_calls.jsonl` 기록, 결과 대기 목록 관리 | 스레드 락, 줄마다 flush |
| `agent/prompt.py` | OpenAI 호출을 `call_llm`으로 교체, 호출 정보를 대기 목록에 등록 | `SYSTEM_PROMPT`, `prepare_prompt`, 응답 파싱, 시드 저장, `save_llm_io`는 그대로 |
| `agent/task.py` | `Cond_Tracker`가 `sync:agent`를 발견하면 `solved`로 확정하고, 매 실행마다 시간 초과 항목을 `unsolved`로 확정 | 기존 보상(+1) 로직은 그대로 |
| `agent/main.py` | SIGTERM을 받으면 대기 중인 항목을 기록하고 종료 | |
| `agent/globals.py` | 설정값 | 아래 4절 |
| `agent/tests/test_llm_client.py` (새 파일) | 가짜 출력으로 실패 상황을 재현하는 단위 테스트 | `python3 -m unittest discover hyllfuzz/agent/tests` |

## 3. `claude -p` 호출 방식

```
claude -p --output-format json --model sonnet \
  --system-prompt "<원본 SYSTEM_PROMPT 그대로>" \
  --tools "" --safe-mode --strict-mcp-config --disable-slash-commands \
  --no-session-persistence
```

- user 프롬프트(원본 `prepare_prompt` 결과)는 stdin으로 넘깁니다. 시드 바이트가 들어 있어 명령줄 인자로 넘기기에는 길고 위험합니다.
- 호출마다 새 빈 임시 폴더를 만들어 그 안에서 실행하고, 끝나면 지웁니다.

| 옵션 | 이유 |
|---|---|
| `--system-prompt` | Claude Code 기본 시스템 프롬프트를 원본 `SYSTEM_PROMPT`로 **대체**합니다(덧붙이지 않음) |
| `--tools ""` | 도구를 하나도 쓰지 않습니다 |
| `--safe-mode` | 사용자 CLAUDE.md, 스킬, 플러그인, 훅, MCP 서버를 끕니다. 로그인과 모델 선택은 그대로 동작합니다 |
| `--strict-mcp-config`, `--disable-slash-commands` | MCP 설정과 슬래시 명령이 끼어들지 않게 합니다 |
| `--no-session-persistence` | 호출 기록을 세션으로 저장하지 않습니다 |
| `--bare`를 쓰지 않는 이유 | API 키 인증만 받아서 구독 로그인(OAuth)이 막힙니다 |

**지원되지 않는 원본 설정:** `claude -p`에는 temperature, top_p, max_tokens 옵션이 없습니다. 원본은 각각 0.5, 1.0, 4095였는데, 교체하면 Claude Code 기본값을 씁니다. meta 파일에는 이 세 값을 `null`로 기록합니다.

**실제 호출로 확인한 것 (2026-12-02):**
- 위 옵션 조합으로 정상 응답합니다. `--safe-mode`도 `-p`와 함께 동작합니다.
- 짧은 질문의 입력 토큰이 약 630개입니다. Claude Code 기본 시스템 프롬프트가 원본 `SYSTEM_PROMPT`로 대체됐다는 뜻입니다(기본 프롬프트였다면 수만 개).
- JSON 출력 필드: `result`, `is_error`, `subtype`, `stop_reason`, `api_error_status`, `usage`(`input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`, `output_tokens` 외), `modelUsage`(키가 실제 모델 ID, 예: `claude-sonnet-5-5`), `duration_ms`, `total_cost_usd`(저장하지 않음).
- 한도 초과 출력은 실제로 재현하지 못했습니다. `api_error_status == 429`이거나 메시지에 rate limit, usage limit, 429, overloaded 등이 있으면 한도 초과로 봅니다. 실험 중 실제 형식을 보면 이 규칙을 다시 확인해야 합니다.

## 4. 설정값 (`globals.py`)

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `llm_cli` | `"claude"` | 실행할 CLI |
| `llm_model` | `"sonnet"` | 모델(고정) |
| `llm_timeout_sec` | `300` | 호출 하나의 타임아웃 |
| `llm_rate_limit_cooldown_sec` | `60` | 한도 초과 뒤 새 호출을 보내지 않는 시간. 실제로 기다린 시간은 다음 호출의 `wait_sec`에 기록 |
| `llm_result_timeout_sec` | `600` | 시드 저장 뒤 AFL이 가져가기를 기다리는 시간. 넘으면 `unsolved` |

기존 `openai_model`, `openai_temperature`, `openai_top_p`, `openai_max_tokens`는 삭제합니다.

## 5. 실패 처리

어떤 실패에도 퍼저와 agent는 멈추지 않습니다. `call_llm`은 예외를 밖으로 던지지 않고 `error_kind`로 알립니다.

| 실패 | 감지 방법 | agent 동작 | jsonl 기록 |
|---|---|---|---|
| 빈 응답 | `result` 필드가 비어 있음 | 이번 시도 실패, 다음 정체 때 계속 | `result: error` |
| JSON 파싱 실패 | stdout이 JSON이 아님 | 위와 같음 | `result: error` |
| 타임아웃 | `llm_timeout_sec` 초과, 프로세스 종료 | 위와 같음 | `result: error`, `latency_sec` = 타임아웃 시간 |
| 한도 초과 | `is_error`이고 메시지가 rate/usage limit, 429 | 쿨다운 동안 새 호출 보류 | `result: error`, 다음 호출의 `wait_sec`에 대기 시간 |
| CLI 오류 | 종료 코드가 0이 아님 | 이번 시도 실패 | `result: error` |
| 형식 오류 | 응답에 `` ```my_answer: `` 없음 | 원본과 같이 실패 처리 | `result: error` |

실패한 호출도 토큰을 썼다면 그 값을 그대로 기록해 비용에 포함합니다.

## 6. `llm_calls.jsonl` 기록 규칙

`log_format.md`의 필드를 모두 채웁니다. 이 설계에서 정한 값은 다음과 같습니다.

| 필드 | 값 |
|---|---|
| `ts`, `elapsed_sec` | **호출이 끝난 시각** 기준(줄을 쓰는 시각이 아님). `elapsed_sec`는 `fuzzer_stats`의 `start_time` 기준, 읽지 못하면 agent 시작 시각 |
| `run_id` | `<out>` 폴더 이름 |
| `roadblock` | `cond_key`를 `source_code_dir` 기준 상대 경로 `file:line`으로 |
| `decision`, `reason` | 기준선은 항상 `call`, `stalled` |
| `input_tokens` | `input_tokens + cache_creation_input_tokens + cache_read_input_tokens` (결정 B1). 원본 항목은 meta 파일의 `usage`에 모두 보관 |
| `output_tokens` | usage의 `output_tokens` |
| `prompt_lines` | `sliced_code_lines`와 같은 값 |
| `wait_sec` | 쿨다운으로 기다린 시간, 없으면 0 |
| `result` | 실패 → `error`(즉시 기록), AFL이 가져감 → `solved`, 대기 시간 초과 → `unsolved` |
| `new_edges` | 당분간 `0` (아래 8절) |

**쓰는 시점(A3로 바뀐 부분):** `error`는 호출 직후, `solved`/`unsolved`는 결과가 확정된 직후에 쓰고 바로 flush합니다. 그래서 파일 안의 줄 순서와 `ts` 순서가 다를 수 있습니다. 분석할 때는 `ts`로 정렬합니다.

**대응 관계:** 시드 파일명의 번호 `id:N`이 대기 목록의 키입니다. 퍼저가 가져간 항목 이름 `sync:agent,src:N`의 `N`이 같은 번호이므로, 이 번호로 호출을 찾습니다. AFL++는 `N`을 파일 이름에서 읽지 않고 agent queue의 파일을 순서대로 세어 매기므로, agent 시드 번호는 빠짐없이 연속이어야 합니다(지금 구현은 연속). AFL++는 이름 끝에 `,+cov`를 붙이기도 해서 `agent/afl_stats.py`가 두 형식을 모두 읽습니다. 원본은 조건당 호출 1회, 호출당 시드 1개(`prompting_times = 1`)라서 한 호출에 번호가 하나씩 대응합니다.

## 7. 원본과 달라지는 점

- 모델이 GPT-4o에서 Claude Sonnet으로 바뀌고, temperature, top_p, max_tokens를 지정할 수 없습니다. 기준선과 Smart Fuzzer는 같은 호출 함수를 쓰므로 둘 사이의 비교는 공정합니다. 원본 논문 수치와 비교할 때는 이 차이를 밝혀야 합니다.
- 한도 초과 뒤 쿨다운은 원본에 없던 동작입니다. 한도에 걸렸을 때 실패하는 호출을 계속 보내지 않으려고 넣었습니다.
- SIGTERM 처리를 추가합니다. 종료할 때 대기 중인 항목은 `unsolved`로 기록합니다.
- 프롬프트 내용, 조건·시드 선택, 슬라이싱, 응답 파싱, 시드 저장, AFL 연동은 바뀌지 않습니다.

## 8. 남은 문제와 주의점

- **`new_edges`:** AFL++도 항목별 새 edge 수를 남기지 않습니다(이름의 `+cov`는 새 edge가 있었다는 표시뿐). AFL++의 `afl-showmap`을 AFL++ 빌드에 돌려 `fuzz_bitmap`과 비교하는 방법을 별도 작업으로 검토합니다.
- **판정 기준:** `solved`는 "AFL이 새 커버리지로 받아들임"입니다. 목표 분기가 아닌 다른 곳에서 새 커버리지가 나와도 `solved`가 됩니다. 원본의 보상 기준과 같습니다.
- **판정 지연:** 퍼저의 sync 주기에 `Cond_Tracker` 주기(180초)가 더해집니다. `llm_result_timeout_sec`(600초)는 이보다 충분히 길어야 합니다. AFL++의 main 노드는 기본 10분마다만 sync하므로, `run.py`가 `AFL_SYNC_TIME=1`(30초)을 기본으로 설정합니다.
- **종료 시점:** 실험이 끝날 때 아직 대기 중인 항목은 `unsolved`로 기록됩니다. 실제로는 "판정 전 종료"이므로, 분석할 때 마지막 10분의 `unsolved`는 따로 볼 필요가 있습니다.
- **원본 버그(이번 작업 범위 밖):** `Agent.signal_handler`는 인자를 `self` 하나만 받아서, SIGINT가 오면 `TypeError`가 납니다. SIGTERM 처리를 추가할 때 같은 방식으로 함께 고칠지 정해야 합니다.
- **CmpLog(미결 질문 C):** 이 작업과 별개로 남아 있습니다.

## 9. 구현 결과 (2026-12-02)

**동작 방식**
1. 정체 때 `prompt.generate_input_to_cond`가 원본과 같은 system/user 프롬프트를 만들고 `llm_client.call_llm`에 넘깁니다. `call_llm`은 빈 임시 폴더에서 `claude -p`를 실행하고, 응답 본문, usage 전체, 소요 시간을 돌려줍니다. 실패하면 예외 대신 `error_kind`를 채워 돌려줍니다.
2. 호출이 실패하거나 응답에 `my_answer` 블록이 없으면, `llm_calls.jsonl`에 `result: error` 줄을 바로 씁니다. 실패한 호출의 토큰도 기록합니다.
3. 입력을 만들면 `agent/queue/id:N,...`에 저장하고, 그 호출을 대기 목록에 `N`으로 올립니다. `Cond_Tracker`가 `master/queue`에서 `sync:agent,src:N`을 발견하면 `solved`, 600초 안에 발견하지 못하면 `unsolved`로 한 줄을 씁니다.
4. 한도 초과가 나면 60초 동안 다음 호출을 미루고, 그동안 기다린 시간을 다음 줄의 `wait_sec`에 남깁니다. agent가 끝나면(SIGTERM 또는 정상 종료) 대기 중인 호출을 `unsolved`로 기록합니다.

**바뀐 파일:** `agent/llm_client.py`(새 파일), `agent/llm_log.py`(새 파일), `agent/tests/test_llm_client.py`(새 파일), `agent/prompt.py`, `agent/task.py`, `agent/main.py`, `agent/globals.py`

**테스트:** `python3 -m unittest discover hyllfuzz/agent/tests`로 22개를 실행했고, 모두 통과했습니다. CLI 출력은 가짜로 바꿔 넣습니다.
- `call_llm`: 정상 응답, 빈 응답(본문 공백, stdout 없음), JSON 파싱 실패(깨진 JSON, 객체가 아닌 JSON), 타임아웃, 한도 초과(JSON의 429, usage limit 문구, stderr의 429), 기타 CLI 오류, CLI 미설치, 한도 초과 뒤 쿨다운과 `wait_sec`, 명령줄 옵션과 빈 임시 폴더
- `generate_input_to_cond`부터 jsonl까지: 실패 5종이 각각 예외 없이 `error` 한 줄로 기록되는지, 실패한 호출의 토큰 기록, 성공 후 AFL 수용 → `solved`, 시간 초과 → `unsolved`, 늦은 수용 → `unsolved`, 종료 시 → `unsolved`
- 기록 형식: 14개 필드가 모두 있는지, `roadblock` 상대 경로, `fuzzer_stats` 기준 `elapsed_sec`

**실제 확인:** `python3 hyllfuzz/agent/llm_client.py "<질문>"`으로 단독 실행해, 응답과 토큰 수를 정상적으로 받았습니다. 가짜 출력 폴더로 agent를 띄워 SIGTERM을 보내면, 처리기가 오류 없이 돌고 원래처럼 종료 코드 143으로 끝납니다. 퍼저 전체를 돌리는 실험은 아직 하지 않았습니다(Linux 환경 필요).

**아직 확인하지 못한 것:** 실제 한도 초과 출력 형식, 퍼저와 함께 돌렸을 때 `solved` 판정
