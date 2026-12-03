# 실험 노트북 운영 안내

- 상태: 작성 (2026-12-03). `afl` 5분 실행까지 확인, `claude` 설치와 agent 실행은 진행 중
- 관련 문서: `experiment_machine.md`(사양과 환경), `evaluation_metrics.md`(지표, 실험 규모), `scripts/run_one.sh`

## 한 줄 요약

실험 노트북에서 무엇을 어떤 명령으로 돌리는지, 결과가 어디에 남는지, 막혔을 때 무엇을 확인하는지를 적은 문서입니다. 어떤 계정이나 도구로 질문하든 이 문서와 `STATUS.md`를 읽으면 같은 상황에서 이어 갈 수 있게 하려고 만들었습니다.

## 1. 계정을 나눠 쓰는 방식

| 계정 | 쓰는 곳 | 실험이 도는 동안 |
|---|---|---|
| 팀 Max 계정 | 실험 노트북의 `claude`(퍼저 agent의 `claude -p` 호출) | 다른 용도로 쓰지 않음(채팅, Claude Code 모두) |
| 개인 Pro 계정 | 맥의 Claude Code, 채팅(개발, 질문, 오류 조사) | 계속 사용 가능 |

구독 한도는 계정마다 하나이고 그 계정의 모든 사용이 함께 씁니다. 실험 중에 Max 계정으로 다른 작업을 하면 한도 소모율 측정이 섞이고 `rate_limit`이 일찍 납니다. 그래서 맥에서는 개인 계정으로 로그인해 작업합니다.

채팅의 기억(Projects, memory)은 계정을 넘어가지 않습니다. 넘겨야 할 내용은 이 저장소 문서에 적습니다.

## 2. 노트북에서 지키는 것

- 노트북은 실행 전용입니다. `~/P_project`에서 코드나 문서를 고치지 않습니다. 수정은 맥에서 하고 노트북은 `git pull`만 합니다(고치면 `run_meta.json`의 `commit`에 `-dirty`가 붙음).
- 실험은 하나씩만 돌립니다. LLM을 쓰는 실행 둘을 동시에 돌리지 않습니다.
- 실험이 도는 동안 노트북에서 다른 작업을 하지 않습니다.
- 전원 어댑터 연결, 절전 안 함, Windows 로그아웃 금지(화면 잠금은 가능).
- **발열(빌린 장비):** 바닥이 막히지 않게 단단한 곳에 두고 덮개는 열어 둡니다. 쿨링 패드나 뒤쪽 받침이 있으면 씁니다. 팬·성능 모드(ASUS Armoury Crate)는 모든 실행에서 같은 모드로 둡니다. 긴 실행 사이에는 10~15분 쉬어 식힙니다. WSL 안에서는 CPU 온도를 읽을 수 없으므로 온도는 Armoury Crate에서 보고, `execs_per_sec`가 기준(670.92)보다 크게 떨어지면 과열로 속도가 내려간 것으로 의심합니다. 원본 agent의 정체 감시 루프가 쉬지 않고 CPU 한 코어를 쓰는 점도 열의 원인입니다(고칠지는 `STATUS.md`의 "아직 정하지 않은 것").
- 결과 폴더(`~/results/`)는 지우거나 고치지 않습니다. 옮길 때는 `tar czf`로 묶어 `queue/` 파일의 수정 시각을 보존합니다.
- 빌린 노트북입니다. 사용 계정은 표준 사용자 `wonyo`이고, 관리자 계정은 주인의 것입니다.

## 3. 위치

| 무엇 | 어디 |
|---|---|
| Ubuntu 열기 | Windows 키 → `ubuntu` 입력, 또는 PowerShell에서 `wsl ~` |
| 저장소 | `~/P_project` |
| 대상 빌드 | `/subjects/bins/afl/jq`, `/subjects/jq-ori/`, `~/P_project/hyllfuzz/agent/AutoBug/jq.autotrace` |
| 결과 | `~/results/<target>/<fuzzer>/<rep>/` |
| WSL 자원 설정 | Windows의 `C:\Users\wonyo\.wslconfig` (프로세서 8, 메모리 16GB) |
| `claude` 설정 | `~/.claude/settings.json` (자동 업데이트 끔) |

## 4. 실행 명령

모두 Ubuntu 터미널에서 `cd ~/P_project` 후 실행합니다. 실행 중에는 화면에 아무것도 나오지 않고(출력은 `<out_dir>/run_one.log`), 지정한 시간이 지나면 스스로 끝납니다.

```bash
# LLM 없이 퍼저만
scripts/run_one.sh afl jq ~/results/jq/afl/00 300

# 기준선(원본 agent)
scripts/run_one.sh hyllfuzz jq ~/results/jq/hyllfuzz/00 600

# 1시간 예비 실행: 프롬프트와 응답도 저장
SAVE_LLM_IO=1 scripts/run_one.sh hyllfuzz jq ~/results/jq/hyllfuzz/pre01 3600

# Smart Fuzzer, 방법 선택
scripts/run_one.sh smart jq ~/results/jq/smart/00 3600 --methods m1,m2,m3
```

`<out_dir>`은 비어 있거나 없어야 합니다. 마지막 폴더 이름이 반복 번호가 됩니다.

긴 실행은 `tmux` 안에서 돌립니다. 창을 닫아도 계속 돌아갑니다.

```bash
tmux new -s exp          # 새 세션. 안에서 위 명령 실행
# Ctrl+b 를 누른 뒤 d : 세션에서 빠져나옴(실행은 계속됨)
tmux attach -t exp       # 다시 들어가기
```

## 5. 실행 후 확인

```bash
R=~/results/jq/hyllfuzz/00
cat $R/run_meta.json
grep -E "execs_done|execs_per_sec|paths_total" $R/master/fuzzer_stats
wc -l $R/agent/llm_calls.jsonl        # 호출·판단 기록 줄 수
tail -3 $R/agent/llm_calls.jsonl
tail -15 $R/run_one.log
```

| 확인 | 정상 |
|---|---|
| `run_meta.json`의 `start_ts`~`end_ts` | 지정한 시간과 거의 같음 |
| `exit_code`, `stop_reason` | `0`, `completed`. 아니면 정상 표본으로 쓰지 않음(3은 시간은 채웠지만 깨끗하게 끝나지 않음). 실행 직후 `echo $?`와 같음 |
| `commit` | `-dirty`가 없음 |
| `execs_per_sec` | 기준 속도(670.92, `experiment_machine.md`)와 크게 다르지 않음 |
| `llm_calls.jsonl` | `afl`에는 없음. `hyllfuzz`·`smart`는 정체가 생긴 뒤부터 줄이 늘어남 |

## 6. 지금까지 확인한 것 (2026-12-03)

- WSL2 Ubuntu 22.04.5 설치, AFL 2.57b·AutoBug(e9patch)·jq 두 벌 빌드. `AutoTrace instrument` 100%
- `afl` 5분 실행 성공(run_id `jq-afl-00`, 커밋 `d3ba1f0`): 301초에 종료, `execs_done` 204144, `execs_per_sec` 670.92, `paths_total` 263
- `claude` 설치와 팀 Max 계정 로그인. 모델 ID는 `claude-sonnet-5-5`, `claude -p`의 호출당 고정 부담은 약 580토큰
- `hyllfuzz` 10분 실행(run_id `jq-hyllfuzz-00`, 커밋 `4a91fb7`):
  - 호출 3건, 모두 시작 후 29~67초. 이후 533초 동안 호출 없음(경로가 계속 늘어 정체 없음)
  - 시작 직후 3건은 잘못된 정체 판정: AFL 2.57b는 첫 새 경로 전까지 `last_path`가 0이라(`afl-fuzz.c:1512`) agent가 바로 정체로 봄(원본 버그)
  - `agent/queue`에 입력 3개, `paths_imported` 0, `cycles_done` 0. AFL은 시드 5개를 처리할 때마다 가져오는데(`SYNC_INTERVAL`), 첫 바퀴의 결정적 단계가 길어 10분 안에 가져오지 않음. 600초 판정(`unsolved`)과 겹치는지 1시간 예비 실행에서 확인
  - 응답 3건 중 2건에서 `Unsupported input type`, `Failed to evaluate the answer`. 앞의 것은 JSON 답이 `ast.literal_eval`로 dict가 되어 `{'a': 1}`처럼 깨진 입력으로 저장되는 원본 버그
  - `Analyzing the seed queue`가 600초 동안 1회: 첫 분석이 쌓인 시드 수백 개를 하나씩 추적하느라 오래 걸린 것으로 추정(`agent/agent_tracker_stats`로 확인 예정)
  - `execs_per_sec` 605.45(`afl` 단독 670.92보다 약 10% 낮음): agent 감시 루프의 코어 사용, 큐 분석의 AutoTrace 실행, 터보 클럭 저하로 추정
- 원본 버그 3개(잘못된 정체 판정, 감시 루프의 코어 사용, JSON 답 깨짐)는 두 비교군에 똑같이 고치기로 하고 정우 승인 PR로 올림
- 아직 안 한 것: 1시간 예비 실행 결과 확인(진행 중), `smart` 실행, gcovr용 jq 빌드

진행하면서 이 절과 `STATUS.md`를 갱신합니다.

## 7. 계획

`evaluation_metrics.md` 11절의 규모는 예비 1시간, 본 실험 60시간, ablation 27시간(합계 약 88시간)입니다. 검토 중인 순서는 다음과 같고, 아직 결정으로 기록하지 않았습니다.

1. `hyllfuzz` 10분 → 1시간 예비 실행으로 시간당 호출 수와 한도 소모율 측정
2. `hyllfuzz` 기준선 본 실험(6시간 × 5회)을 먼저 시작. 기준선은 방법이 모두 꺼진 원본 동작이라 방법 1~5의 수정에 영향을 받지 않음
3. 그 사이에 `smart` 1시간 시험 실행으로 버그를 고치고, 방법 4의 줄 수와 방법 5의 포함 여부를 정함
4. 코드를 고정한 뒤 `smart` 본 실험과 ablation

기준선과 `smart`를 다른 날에 돌리게 되므로 실행마다 `execs_per_sec`를 확인하고, 보고서에 이 점을 밝힙니다.

## 8. 막혔을 때

| 증상 | 확인할 것 |
|---|---|
| 몇 초 만에 끝나고 `no master/fuzzer_stats` | `tail -30 <out_dir>/run_one.log`. 퍼저가 시작하지 못함 |
| `missing ...`으로 시작도 안 함 | 그 경로의 파일이 있는지. 대상 경로는 `scripts/targets/jq.env` |
| `out_dir is not empty` | 다른 폴더 이름(반복 번호)을 씀. 기존 결과는 지우지 않음 |
| `claude: command not found` | 터미널을 새로 열었는지, `~/.local/bin`이 PATH에 있는지 |
| `llm_calls.jsonl`에 `error`만 쌓임 | `claude`가 로그인되어 있는지(`cd ~/scratch && claude`), 인터넷 연결 |
| `rate_limit`이 반복됨 | Max 계정을 다른 곳에서 쓰고 있지 않은지. 한도 소모율과 함께 기록 |
| `execs_per_sec`가 크게 낮음 | 어댑터 연결, 전원 모드, 다른 프로그램, 발열 |
| Ubuntu가 사라지거나 실행이 끊김 | Windows 로그아웃·재부팅·절전 여부. `tmux attach -t exp`로 세션이 남았는지 |

질문할 때는 실행한 명령, `run_meta.json`, `run_one.log`의 마지막 30줄을 그대로 붙입니다.

## 9. 반납 전에 할 일

- 결과 폴더를 묶어 다른 곳에 보관
- `gh auth logout`, `claude`에서 `/logout`
- WSL 배포판 삭제: PowerShell에서 `wsl --unregister Ubuntu-22.04`
- `C:\Users\wonyo\.wslconfig` 삭제, 전원 설정을 원래 값(전원 연결 시 절전 15분)으로 되돌림
- 표준 사용자 계정 삭제 여부는 주인과 정함
