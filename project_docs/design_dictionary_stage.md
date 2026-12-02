# 설계: 방법 1, LLM 전에 slice의 상수로 먼저 시도하기 (사전 단계)

- 상태: **구현됨, 로그 형식 변경(`decision: "dict"`)은 정우 승인 대기** (2026-12-03). 숫자(상수 16개, 후보 32개)는 예비 실행 뒤 조정할 수 있습니다.
- 관련: `AGENTS.md` 구현할 방법 1, `design_base_fuzzer.md`(AFL 2.57b라 CmpLog 없음), `design_input_independent.md`(같은 후보 실행 도구 `input_probe.run_input`), `log_format.md`(`dict`)

## 1. 목표와 기대 효과

특정 숫자나 문자열과 비교하는 분기(매직 값, 키워드)는 AFL의 무작위 변이로 넘기 어렵지만, 그 값이 slice에 그대로 보이는 경우가 많습니다. 이런 roadblock은 LLM 없이 상수를 넣어 보는 것만으로 풀 수 있어서, 그만큼 호출(C1, C3)을 줄입니다.

효과는 불확실합니다. CmpLog와 달리 **상수를 입력의 어디에 넣어야 하는지 모르므로** 위치를 추측해야 하고, 형식·여러 조건·계산된 값이 필요한 roadblock에는 효과가 없습니다. 실패해도 LLM 비용은 0이고 CPU만 조금 쓰므로, 가볍게 구현하고 데이터로 비중을 정합니다(5절).

## 2. 동작

roadblock마다 첫 LLM 호출 전에 한 번만 합니다(방법 3의 판별 다음, 방법 2의 호출 전).

1. **slice:** 원본과 같은 slice(window 10, 선언 포함)를 만듭니다. 방법 2의 레벨과 상관없이, 선언에 들어 있는 상수까지 보기 위해서입니다.
2. **상수 뽑기:** 주석을 지우고 문자열, 문자, 정수(10진·16진) 상수를 최대 16개 뽑습니다. `/* BRANCH LOCATION */` 줄(목표 분기의 조건)의 상수를 먼저 둡니다. 0과 1은 뺍니다.
3. **후보 만들기**(최대 32개, 상수를 돌아가며 가장 그럴듯한 위치부터):

| 시드 | 위치 |
|---|---|
| 텍스트(인쇄 가능한 문자 90% 이상) | 같은 종류의 기존 토큰을 바꿈(숫자 자리에 정수의 10진 표기, 단어나 따옴표 문자열 자리에 문자열), 토큰 경계에 끼워 넣기, 앞·뒤에 붙이기, 상수만 |
| 바이너리 | 시드에서 상수의 첫 바이트가 나오는 곳에 덮어쓰기, 맨 앞에 덮어쓰기·끼워 넣기, 뒤에 붙이기, 상수만 |

   정수는 10진 텍스트와 1·2·4·8바이트 little/big-endian 표현을 씁니다.

4. **확인:** 후보를 AutoTrace 빌드로 실행해, 그 조건에서 **지금까지 덮이지 않은 분기**를 타는지 봅니다. 처음 찾은 후보에서 멈춥니다.
5. **결과:**
   - 찾음: 그 입력을 agent queue에 넣고(원본과 같은 파일 이름 형식이라 보상도 같음), 이번 회차는 LLM을 부르지 않고 끝냅니다. AFL의 판정이 나올 때까지 그 roadblock은 다시 고르지 않습니다.
   - 못 찾음: 바로 `unsolved`로 기록하고, 같은 회차에 원래대로 LLM을 부릅니다.

## 3. 기록

`llm_calls.jsonl`에 roadblock당 한 줄, `decision: "dict"`, `reason: "stalled"`를 씁니다. 토큰·시간은 0, `model`·`context_level`은 `null`입니다. `result`는 `call`과 같은 기준(A3)입니다. 비용과 호출 수(C1~C4)는 `call` 줄만 세므로 바뀌지 않고, P3(해결한 roadblock 수)는 `dict`의 `solved`도 셉니다(`log_format.md`).

## 4. 구현과 따로 해 보는 방법

| 파일 | 내용 |
|---|---|
| `agent/dict_stage.py`(새 파일) | 상수 뽑기, 후보 만들기, 확인, `dict` 기록. 혼자 실행할 수 있는 명령 포함 |
| `agent/task.py` | `try_dictionary`: 두 루프(원본, 방법 2) 모두 첫 호출 전에 실행. 판정 대기 중인 roadblock은 선택에서 뺌 |
| `agent/globals.py` | `dictionary_stage`(`SMART_METHODS`에 `m1`), `DICT_MAX_CONSTANTS` = 16, `DICT_MAX_CANDIDATES` = 32 |
| `agent/prompt.py` | `--save_llm_io`일 때 저장하는 메타에 agent 시드 번호 추가(아래 도구용). 프롬프트는 그대로 |
| `agent/tools/dict_upper_bound.py`(새 파일) | 효과 상한 측정(5절) |
| `scripts/run_one.sh` | `SAVE_LLM_IO=1`이면 프롬프트와 응답을 저장 |

따로 실험하는 방법:

- **방법 1만 켜서 실행:** `scripts/run_one.sh smart jq <out> <sec> --methods m1`. 다른 방법과의 조합도 `--methods m1,m2`처럼 줍니다.
- **퍼저 없이 한 roadblock에 시도:** `python3 hyllfuzz/agent/dict_stage.py --slice SLICED_CODE.c --seed <시드> --show`는 뽑은 상수와 후보만 보여 줍니다(Mac에서도 됨). `--cond <파일:줄> --analyzer ... --source-dir ... --subject <autotrace 빌드> --args "@@"`를 더 주면 실제로 실행해 분기가 뒤집히는지 봅니다(Linux).

꺼져 있으면 실행도, 기록도, 선택 변화도 없습니다(테스트 `test_off_runs_no_stage`).

## 5. 효과를 미리 재는 방법 (상한)

기준선을 한 번 프롬프트 저장과 함께 돌립니다.

```bash
SAVE_LLM_IO=1 scripts/run_one.sh hyllfuzz jq results/pilot/hyllfuzz/01 3600
python3 hyllfuzz/agent/tools/dict_upper_bound.py results/pilot/hyllfuzz/01
```

해결된 호출 중 **LLM의 답에 시드에는 없던 slice 상수가 들어간 비율**을 셉니다. 사전 단계가 대신할 수 있는 몫의 상한입니다(LLM이 다른 바이트도 바꿨을 수 있고, 사전 단계는 위치를 추측해야 하므로). 이 비율이 5% 미만이면 방법 1은 보고서에서 작게 다루고 시간을 방법 4에 씁니다.

## 6. 평가에서 볼 것

- `dict` 줄의 `solved` 수와 비율, 방법 1만 켠 ablation의 C1·C3 변화
- 5절의 상한과 실제 해결 비율의 차이(위치 추측이 얼마나 놓치는지)
- 사전 단계에 쓴 시간(CPU, 같은 코어에서 퍼저 속도에 영향)

## 참고: 원본 루프에서 확인한 동작

원본 `Cond_Solver.run`은 시드가 하나뿐인 조건에서 입력을 못 만들면 조건을 지우지 않고 같은 조건을 다시 골라, 입력을 만들 때까지 쉬지 않고 LLM을 부릅니다(시드 2개를 다 써야 지우는데 두 번째 시드가 없음). 기준선을 바꾸지 않기 위해 고치지 않았습니다. 방법 2가 켜지면 한 회차에 한 번만 시도하므로 이 반복이 없습니다.
