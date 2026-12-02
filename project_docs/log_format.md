# llm_calls.jsonl 형식

기준선(HyLLfuzz)과 Smart Fuzzer는 LLM 호출과 skip/defer 판단을 모두 같은 형식으로 `llm_calls.jsonl`에 기록한다. 두 퍼저의 LLM 비용과 효과를 이 파일로 비교한다.

## 기본 규칙

- 한 줄에 JSON 객체 하나를 쓴다(JSON Lines). 줄 사이에 빈 줄을 두지 않는다.
- 레코드의 결과가 확정된 직후 한 줄을 쓰고 바로 flush 한다. 퍼저가 비정상 종료되더라도 그때까지의 기록은 남아야 한다.
  - `error`, `skip`, `defer`는 판단한 즉시 쓴다.
  - `solved`/`unsolved`는 AFL이 생성 입력을 가져가거나(`solved`) 결과 대기 시간이 지난 뒤(`unsolved`) 쓴다. 그래서 파일 안의 줄 순서와 `ts` 순서가 다를 수 있으니, 분석할 때는 `ts`로 정렬한다.
- 모든 레코드에 모든 필드를 넣는다. 값이 없는 필드는 생략하지 않고 `null` 또는 `0`으로 채운다(아래 표의 "값이 없을 때" 열 참고).
- 실패한 호출도 `result: "error"`로 기록한다. 실패한 호출도 토큰을 쓰므로 비용 합계에 포함한다.
- 금액(달러 등)은 저장하지 않는다. 비용은 토큰 필드(`input_tokens`의 내역인 `cache_write_tokens`, `cache_read_tokens`와 `output_tokens`)로 나중에 계산한다.
- 필드 순서는 아래 표의 순서와 같다. 새 필드는 표 끝에 추가하고, 기존 필드의 이름과 뜻은 바꾸지 않는다.

## 필드

| 필드 | 타입 | 설명 | 값이 없을 때 |
|---|---|---|---|
| `ts` | string | 호출이 끝난 시각(skip/defer는 판단한 시각), ISO-8601 (예: `2026-12-02T15:04:05.123+09:00`). 줄을 쓴 시각이 아님 | 항상 있음 |
| `elapsed_sec` | number | 퍼저를 시작한 뒤 `ts`까지 지난 시간(초) | 항상 있음 |
| `run_id` | string | 실행 하나를 구분하는 ID. 한 실행 안의 모든 줄이 같은 값을 갖는다 | 항상 있음 |
| `roadblock` | string | 대상 분기, `file:line` 형식 (예: `src/parser.c:412`) | 항상 있음 |
| `decision` | string | `call` / `dict` / `skip` / `defer` | 항상 있음 |
| `reason` | string \| null | 결정한 이유: `stalled` / `input_independent` / `repeated_fail` | `null` |
| `model` | string \| null | 호출한 모델 이름 | `call`이 아니면 `null` |
| `input_tokens` | integer | 입력 토큰 수. `input_tokens + cache_creation_input_tokens + cache_read_input_tokens`의 합 | `0` |
| `output_tokens` | integer | 출력 토큰 수 | `0` |
| `prompt_lines` | integer | 프롬프트에 실제로 포함된 슬라이스 코드의 줄 수. 현재는 `sliced_code_lines`와 같은 값 | `0` |
| `latency_sec` | number | 요청을 보낸 뒤 응답을 받을(또는 실패할) 때까지 걸린 시간(초) | `0` |
| `wait_sec` | number | 호출 전에 기다린 시간(초). 한도 초과 뒤 대기하거나 재시도 전에 기다린 시간 | `0` |
| `result` | string \| null | `solved` / `unsolved` / `error` | `call`이 아니면 `null` |
| `new_edges` | integer | 이 호출로 만든 입력이 새로 찾은 edge 수 | `0` |
| `cache_write_tokens` | integer | `input_tokens` 중 프롬프트 캐시에 쓴 토큰 수(usage의 `cache_creation_input_tokens`) | `0` |
| `cache_read_tokens` | integer | `input_tokens` 중 프롬프트 캐시에서 읽은 토큰 수(usage의 `cache_read_input_tokens`) | `0` |
| `context_level` | integer \| null | 방법 2의 문맥 레벨(`design_context_escalation.md`). 방법 2가 꺼져 있거나 `call`이 아니면 `null` | `null` |

캐시를 쓰지 않은 순수 입력 토큰은 `input_tokens - cache_write_tokens - cache_read_tokens`로 구한다. 비용 계산식은 `evaluation_metrics.md`를 따른다.

## decision과 reason

| decision | 뜻 | 보통 함께 쓰는 reason |
|---|---|---|
| `call` | LLM을 실제로 호출했다 | `stalled` (커버리지 정체 때문에 호출) |
| `skip` | 이 roadblock에서 재시도 상한(5회)에 도달해 더 이상 호출하지 않는다 | `repeated_fail` |
| `defer` | 입력과 무관한 분기라서 뒤로 미룬다. 제외하는 것이 아니라 순서만 늦춘다 | `input_independent` |
| `dict` | 방법 1의 사전 단계를 시도했다. LLM을 부르지 않고 slice의 상수로 만든 입력을 실행해 봤다(roadblock당 한 번, 한 줄) | `stalled` |

`dict` 레코드는 LLM을 호출하지 않았으므로 `model`, `context_level`은 `null`이고, 토큰·시간·`new_edges` 필드는 `0`이다. `result`는 `call`과 같은 기준이다. 분기를 뒤집는 입력을 찾으면 agent queue에 넣고, AFL이 결과 대기 시간 안에 가져가면 `solved`, 아니면 `unsolved`다. 찾지 못하면 바로 `unsolved`로 쓰고, 이어서 같은 roadblock에 `call` 줄이 나올 수 있다. 비용과 호출 수는 `call` 줄만 세고, 해결한 roadblock은 `call`과 `dict`의 `solved`를 모두 센다.

`skip`과 `defer` 레코드는 LLM을 호출하지 않았으므로 `model`, `result`, `context_level`은 `null`이고, 토큰·시간·`new_edges` 필드는 `0`이다.

## result

- `solved`: 생성한 입력을 AFL이 새 커버리지로 받아들였다(`master/queue`에 `sync:agent,src:<번호>`로 들어옴). 원본 HyLLfuzz의 보상 기준과 같다.
- `unsolved`: 응답을 정상적으로 받아 입력을 만들었지만, 결과 대기 시간(기본 600초) 안에 AFL이 받아들이지 않았다. 퍼저가 그 전에 종료돼도 `unsolved`로 기록한다.
- `error`: 빈 응답, 형식 오류, 타임아웃, 한도 초과 등으로 호출이 실패했다. 이때도 퍼저는 멈추지 않고 계속 실행되어야 한다.

## 예시

```json
{"ts": "2026-12-02T15:04:05.123+09:00", "elapsed_sec": 3725.4, "run_id": "jq-smart-01", "roadblock": "src/jv_parse.c:412", "decision": "call", "reason": "stalled", "model": "sonnet", "input_tokens": 2310, "output_tokens": 184, "prompt_lines": 20, "latency_sec": 11.8, "wait_sec": 0, "result": "solved", "new_edges": 7, "cache_write_tokens": 2010, "cache_read_tokens": 0, "context_level": null}
{"ts": "2026-12-02T15:06:40.002+09:00", "elapsed_sec": 3880.3, "run_id": "jq-smart-01", "roadblock": "src/jv_parse.c:530", "decision": "call", "reason": "stalled", "model": "sonnet", "input_tokens": 2410, "output_tokens": 0, "prompt_lines": 20, "latency_sec": 120.0, "wait_sec": 0, "result": "error", "new_edges": 0, "cache_write_tokens": 0, "cache_read_tokens": 2400, "context_level": null}
{"ts": "2026-12-02T15:06:52.010+09:00", "elapsed_sec": 3892.3, "run_id": "jq-smart-01", "roadblock": "src/jv_parse.c:610", "decision": "dict", "reason": "stalled", "model": null, "input_tokens": 0, "output_tokens": 0, "prompt_lines": 0, "latency_sec": 0, "wait_sec": 0, "result": "solved", "new_edges": 0, "cache_write_tokens": 0, "cache_read_tokens": 0, "context_level": null}
{"ts": "2026-12-02T15:07:01.551+09:00", "elapsed_sec": 3901.8, "run_id": "jq-smart-01", "roadblock": "src/main.c:88", "decision": "defer", "reason": "input_independent", "model": null, "input_tokens": 0, "output_tokens": 0, "prompt_lines": 0, "latency_sec": 0, "wait_sec": 0, "result": null, "new_edges": 0, "cache_write_tokens": 0, "cache_read_tokens": 0, "context_level": null}
{"ts": "2026-12-02T15:20:13.900+09:00", "elapsed_sec": 4694.2, "run_id": "jq-smart-01", "roadblock": "src/jv_parse.c:530", "decision": "skip", "reason": "repeated_fail", "model": null, "input_tokens": 0, "output_tokens": 0, "prompt_lines": 0, "latency_sec": 0, "wait_sec": 0, "result": null, "new_edges": 0, "cache_write_tokens": 0, "cache_read_tokens": 0, "context_level": null}
```

## 변경 이력

| 날짜 | 변경 내용 | 이유 |
|---|---|---|
| 2026-12-02 | flush 시점을 "결과 확정 직후"로, `ts`를 "호출이 끝난 시각"으로 바꿈. `solved`/`unsolved` 판정 기준을 AFL 수용 여부로 정함 | 결정 A3 (`decisions.md`) |
| 2026-12-02 | `input_tokens`를 세 입력 토큰 값의 합으로 정함 | 결정 B1 (`decisions.md`) |
| 2026-12-02 | `cache_write_tokens`, `cache_read_tokens`, `context_level`을 표 끝에 추가. 기존 필드는 그대로 | `evaluation_metrics.md` 10.1절. 비용 계산식이 입력 종류마다 단가가 달라 내역이 필요하고, 방법 2의 부작용을 레벨별로 보기 위해 |
| 2026-12-03 | `decision`에 `dict` 추가. 필드는 그대로 | 방법 1(사전 단계)이 LLM 없이 푼 roadblock을 세기 위해(`design_dictionary_stage.md`) |
