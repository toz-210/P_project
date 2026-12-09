# 설계: 방법 3, 입력과 무관한 분기를 LLM 호출 전에 판별해 미루기

- 상태: **구현됨** (2026-12-03). 숫자(변형 8개 등)는 예비 실행 뒤 조정할 수 있습니다.
- 관련: `AGENTS.md` 구현할 방법 3, `log_format.md`(`defer`/`input_independent`), `design_base_fuzzer.md`(AFL 2.57b라 CmpLog 기록은 쓸 수 없음), `design_context_escalation.md`(방법 2와 함께 쓰는 경우)

## 1. 목표

입력을 어떻게 바꿔도 결과가 바뀌지 않는 분기(예: 환경 변수, 빌드 설정, 내부 상태에만 달린 분기)는 LLM이 입력을 만들어도 뒤집을 수 없습니다. 이런 분기에 쓰는 호출을 줄이는 것이 목표입니다. 판별이 틀릴 수 있으므로 **제외하지 않고 뒤로 미룹니다(defer)**.

## 2. 판별 방법

LLM을 부르기 전에, 그 roadblock을 처음 고른 시드로 다음을 합니다(roadblock당 한 번).

1. 시드를 AutoTrace 빌드로 실행하고 `autobug get-branch`로 그 조건에서 탄 분기 집합을 읽습니다.
2. 시드의 무작위 바이트 1~8개를 무작위 값으로 바꾼 변형을 최대 8개 만들어 같은 방법으로 실행합니다.
3. 판정:

| 경우 | 판정 | 처리 |
|---|---|---|
| 조건에 닿은 변형 중 하나라도 다른 분기 집합을 탐 | 입력과 관련 있음 | 그대로 LLM 호출. 이 변형이 나오면 나머지는 실행하지 않음 |
| 조건에 닿은 변형이 2개 이상이고 모두 시드와 같은 분기 | **입력과 무관** | `defer` |
| 시드가 조건에 닿지 않음, 시드가 비어 있음, 닿은 변형이 2개 미만 | 판단 보류 | 그대로 LLM 호출(입력과 관련 있다고 봄) |

- 판단 보류를 "관련 있음"으로 처리하는 이유: 잘못 미루면 커버리지(2순위)를 잃을 수 있고, 잘못 부르면 원본과 같은 비용이 들 뿐입니다.
- 조건에 닿지 않은 변형을 "바뀜"으로 세지 않는 이유: 입력이 앞쪽 경로를 바꾼 것이지, 이 조건의 결과를 바꾼 것은 아닙니다.
- 비용은 실행 최대 9번과 `autobug get-branch` 최대 9번(CPU)입니다. LLM 비용(C1)에는 들어가지 않습니다.

## 3. 미루기(defer)

- 입력과 무관하다고 판정하면 `llm_calls.jsonl`에 `decision: "defer"`, `reason: "input_independent"` 한 줄을 씁니다(roadblock당 한 번). 그 회차는 LLM을 부르지 않고 끝납니다.
- 조건을 고를 때 미룬 roadblock을 뺀 목록에서 먼저 고르고, 고를 것이 없을 때만 미룬 roadblock을 고릅니다. 이때는 다시 판별하지 않고 바로 LLM을 부릅니다.
- 원본의 점수(`interesting_conds`)와 조건 목록은 건드리지 않습니다.

## 4. 구현

| 파일 | 내용 |
|---|---|
| `agent/input_probe.py`(새 파일) | 후보 입력 실행(`run_input`), 판정(`judge`), roadblock별 결과, `defer` 기록. 방법 1(사전 단계)도 `run_input`을 씀 |
| `agent/task.py` | `select_cond`가 미룬 roadblock을 뒤로 보냄, 두 루프(원본, 방법 2) 모두 첫 호출 전에 판별 |
| `agent/globals.py` | `input_independence_check`(`SMART_METHODS`에 `m3`), `PROBE_MUTANTS` = 8, `PROBE_MAX_BYTES` = 8, `PROBE_MIN_REACHED` = 2, `PROBE_EXEC_TIMEOUT_SEC` = 10 |

- 프로그램은 agent의 작업 폴더에서 실행합니다(원본 `utils.dump_execution_trace`와 같음). `autobug get-branch`는 작업 폴더에 `BRANCH.dump`를 쓰는데, 시드 추적 스레드도 같은 파일을 쓰므로 임시 폴더에서 따로 돌립니다. 그래서 경로를 절대 경로로 바꾸고, 조건 키는 정규화해서 비교합니다.
- 꺼져 있으면 실행도, 기록도, 선택 변화도 없습니다(테스트 `test_off_runs_no_probe`).
- 로그 형식은 바뀌지 않습니다(`defer`와 `input_independent`는 이미 정의됨).
- 2026-12-08부터 변형의 분기 확인은 빠른 분기 확인(`input_probe.Prober`)을 거칩니다. 시드와 같은 줄을 탄 변형은 `get-branch` 없이 시드와 같은 분기로 보고, 달라진 변형만 `get-branch`로 확정합니다. 판정 규칙은 그대로입니다(`code_guide.md` 5절, `incidents.md` 5-4절).
- 2026-12-09: "같은 줄"의 기준을 부분집합에서 완전히 같음으로 바꾸고, `get-branch`에는 목표 조건의 파일 줄만 남긴 기록을 넘깁니다(`incidents.md` 5-5절). 노트북 확인(`incidents.md` 5-6절): 줄인 기록의 결과가 전체 기록과 3,181 / 3,181 일치, 빠른 확인과 정밀 경로가 64 / 64 일치, 후보 1개 평균 2.13초. 12/9 이전 판정은 근거로 쓰지 않습니다.

## 5. 평가에서 볼 것

- `defer` 수, 그리고 미룬 roadblock이 나중에 호출되어 `solved`된 비율(판별이 틀린 정도)
- 방법 3을 켰을 때 C1(총비용)과 P1(커버리지) 변화(ablation)
- 판별에 쓴 CPU 시간이 퍼저 속도에 주는 영향(같은 코어에서 돌기 때문)
