# AutoTrace 실행 측정 도구

- 상태: 작성 (2026-12-05). 측정 도구 1개. 방법 3 대조 시험 명령은 이 문서의 다음 절에 추가 예정
- 관련 문서: `incidents.md`(발견 3 "시드 분석이 느림", 5절 "판별 1회에 약 2분"), `design_input_independent.md`(방법 3), `experiment_runbook.md`(노트북 운영)

## 한 줄 요약

agent는 입력 하나를 확인할 때마다 AutoTrace 빌드를 실행하고(`TRACE_DUMP`에 실행 기록을 씀) 그 기록을 `autobug get-branch`로 읽습니다. 시드 분석(시드당 약 14초), 방법 3(판별 1회 약 2분), 방법 1(후보 최대 32개)이 모두 이 두 단계를 반복하므로, 어느 단계가 느린지 재는 도구를 만들었습니다. LLM은 쓰지 않습니다.

## 1. 단계별 시간 재기: `probe_timing.py`

### 실행

노트북의 Ubuntu에서, 실험이 **돌고 있지 않을 때** 실행합니다(CPU를 써서 실험의 퍼저 속도에 섞입니다).

```bash
cd ~/P_project
python3 hyllfuzz/agent/tools/probe_timing.py --target jq \
    --seeds ~/results/jq/hyllfuzz/pre01/master/queue
```

- 경로(AutoTrace 빌드, 소스 폴더, 인자)는 `scripts/run_one.sh`와 같은 `scripts/targets/jq.env`에서 읽습니다. `autobug`는 `run.py`처럼 `hyllfuzz/agent/AutoBug/autobug`를 씁니다.
- `--seeds`에 폴더를 주면 그 안에서 `--limit`개(기본 10)를 이름 순서에 고르게 퍼지도록 고릅니다. AFL 큐의 뒤쪽 항목이 더 크고 깊은 경로를 타므로 앞쪽만 재면 대표성이 없습니다. 파일 하나를 줘도 됩니다. 생략하면 대상의 시드 폴더를 씁니다.
- 10개면 몇 분 걸립니다(시드당 약 14초 + 비교 실행).

| 옵션 | 뜻 |
|---|---|
| `--limit N` | 폴더에서 고를 시드 수. `0`이면 전부 |
| `--repeat N` | 시드마다 반복 횟수(편차 확인) |
| `--plain-binary PATH` | AutoTrace로 바꾸기 전의 `-O0 -g` 빌드. 주면 계측 없는 실행 시간도 잼 |
| `--json FILE` | 측정값 전부를 JSON으로 저장 |
| `--subject`, `--source-dir`, `--analyzer`, `--args` | `jq.env`의 경로 대신 쓸 값 |

### 출력 읽기

시드마다 한 줄, 끝에 요약이 나옵니다.

| 열 | 뜻 |
|---|---|
| `exec` | AutoTrace 빌드 실행 시간(기록을 파일에 씀). `input_probe.run_input`의 1단계 |
| `get-br` | `autobug get-branch` 시간. 2단계 |
| `total` | `run_input` 전체 |
| `devnull` | 같은 실행을 `TRACE_DUMP=/dev/null`로 한 시간. 기록을 만들고 쓰기는 하지만 저장하지 않음 |
| `plain` | `--plain-binary`를 줬을 때 계측 없는 실행 시간 |
| `trace MB`, `lines` | 기록 파일 크기와 줄 수(실행된 소스 줄 하나가 한 줄) |
| `conds` | `get-branch`가 출력한 조건 수 |

해석:

- `get-br`가 `exec`보다 훨씬 크면: 기록을 읽어 소스와 대조하는 쪽이 느림
- `exec`가 크고 `devnull`도 비슷하면: 줄마다 기록을 만들고 쓰는 계측 자체가 느림
- `exec`가 `devnull`보다 크게 크면: 파일 저장(디스크)이 느림
- `plain`과 `exec`의 차이: AutoTrace 계측 전체의 부담
- `lines`가 클수록 두 단계가 모두 길어지는지 보면, 줄 수에 비례하는 비용인지 알 수 있음

결과는 `incidents.md` 5절(또는 새 절)에 요약표와 함께 붙여 주세요. 원인과 줄이는 방안은 `proposal_trace_speed.md`(별도 PR)에 있습니다.

### 바뀐 코드

- `input_probe.run_input`에 측정용 선택 인자 `timings`를 추가했습니다. 주지 않으면(agent의 모든 호출) 동작이 그대로입니다.
- `tools/target_paths.py`: 대상 파일을 `run_one.sh`와 같은 방식(bash로 읽기)으로 읽는 도우미. 다음 측정 도구들도 같이 씁니다.
- 테스트: `hyllfuzz/agent/tests/test_probe_timing.py`(가짜 AutoTrace 빌드와 가짜 `autobug`)
