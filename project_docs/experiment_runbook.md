# 실험 노트북 운영 안내

- 상태: 갱신 (2026-12-04). 예비 실행 일곱 건까지 확인. 실행 기록과 사고는 `incidents.md`
- 관련 문서: `experiment_machine.md`(사양과 환경), `incidents.md`(실행 기록과 사고), `evaluation_metrics.md`(지표, 실험 규모), `scripts/run_one.sh`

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

## 5. 실행 중·실행 후 확인

### 실행 중

```bash
pgrep -af run_one.sh      # 실행 스크립트
pgrep -a afl-fuzz         # 퍼저
```

- **둘 다** 있어야 정상입니다. `afl-fuzz`만 있고 `run_one.sh`가 없으면 시간 제한이 사라진 상태입니다(`incidents.md` 사고 1). 8절의 첫 줄대로 정리합니다.
- 실험이 도는 `tmux` 세션에서는 `Ctrl+C`를 누르지 않습니다. 빠져나올 때는 `Ctrl+b`를 눌렀다 뗀 뒤 `d`. 키 조작이 불안하면 빠져나오지 않고 창을 최소화합니다.
- `pkill`은 먼저 `pgrep`으로 무엇이 돌고 있는지 확인한 뒤 한 번만 실행합니다. 예약해 둔 다음 실행이 막 시작되었을 수 있습니다(사고 2).
- `run_one.sh`가 중단 신호를 처리하기 전까지는(`incidents.md` 6절 1번), LLM을 쓰는 긴 실행에 다른 창에서 안전장치를 겁니다: `sleep <계획 시간+900>; pkill -f "hyllfuzz/run.py"; pkill afl-fuzz`
- 실행 중의 `llm_calls.jsonl`은 일부입니다. 판정을 기다리는 호출은 판정 뒤나 종료 때 한꺼번에 기록됩니다(`incidents.md` 발견 4). 결과는 `run_meta.json`이 생긴 뒤에 봅니다.
- 예약은 다음 실행 하나까지만 겁니다. Ubuntu 창은 하나 이상 열어 둡니다.

### 실행 후

```bash
R=~/results/jq/hyllfuzz/00
cat $R/run_meta.json
grep -E "execs_done|execs_per_sec|paths_total|paths_imported" $R/master/fuzzer_stats
ls $R/master/queue | grep -c sync:agent  # 퍼저가 가져간 agent 입력 수
wc -l $R/agent/llm_calls.jsonl        # 호출·판단 기록 줄 수
grep -o '"decision": "[a-z]*"' $R/agent/llm_calls.jsonl | sort | uniq -c
tail -15 $R/run_one.log
```

| 확인 | 정상 |
|---|---|
| `run_one.sh`의 종료 코드와 마지막 출력 | 0. 1은 시간 전에 멈춤(예: `stopped after 129 s of 3600 s`), 3은 시간은 채웠으나 깨끗하게 끝나지 않음(PR #29부터). 0이 아니면 본 표본으로 쓰지 않음 |
| `run_meta.json` | 있음. 없으면 `run_one.sh`가 중간에 중단된 것(사고 1) |
| `run_meta.json`의 `start_ts`~`end_ts` | 지정한 시간과 거의 같음 |
| `commit` | `-dirty`가 없음. 노트북이 `main`의 최신 커밋인지도 확인(`git log -1`) |
| `execs_per_sec` | `afl`은 기준 속도 670.92(`experiment_machine.md`) 근처. agent가 도는 `hyllfuzz`·`smart`는 10~15% 낮은 것이 지금까지의 값(570~622) |
| `llm_calls.jsonl` | `afl`에는 없음. `hyllfuzz`·`smart`는 정체가 생긴 뒤부터 줄이 늘어남 |
| `decision`별 줄 수 | `smart`는 켠 방법에 맞는 값이 나오는지(`defer`는 방법 3, `dict`는 방법 1, `skip`은 방법 2). `defer`만 있고 `call`이 0이면 `incidents.md` 5절과 같은 상태 |
| `result` | 지금은 `unsolved`가 실패를 뜻하지 않음. `sync:agent` 수와 함께 봄(`incidents.md` 발견 5) |

## 6. 지금까지 확인한 것 (2026-12-04)

실행 일곱 건의 목록, 수치, 사고, 발견, 고칠 것은 `incidents.md`에 있습니다. 여기에는 운영에 필요한 요점만 적습니다.

- 환경: WSL2 Ubuntu 22.04.5, AFL 2.57b·AutoBug(e9patch)·jq 두 벌 빌드, `AutoTrace instrument` 100%. `claude` 설치와 팀 Max 계정 로그인, 모델 ID `claude-sonnet-5-5`, 호출당 고정 부담 약 580토큰
- 노트북의 커밋은 `4a91fb7`(PR #29 이전)입니다. 다음 실행 전에 `git pull`로 `main`을 받습니다.
- 정상 실행: `afl/00`(300초), `hyllfuzz/00`(600초, 호출 3건), `hyllfuzz/pre01`(3600초, 호출 16건, 입력 46,330 / 출력 10,453 토큰), `smart/pre02`(3600초, m1·m2·m3, 호출 0건, `defer` 10건)
- 비교에 쓰지 않는 실행: `afl/pre01`(사고 1, 약 10.9시간. 정체 시점 참고용), `smart/pre01`(사고 2, 129초에 중단)
- `afl` 단독의 경로 수는 약 2시간까지 빠르게 늘고 2시간~5시간 30분은 정체(852 → 878)입니다. 1시간 실행으로는 방법의 동작 여부만 보고, 한도 소모율은 정체 구간에서 다시 잽니다(`incidents.md` 2절).
- 기준선(원본) 동작: 시작 직후와 실제 정체보다 잦은 정체 판정, 시드당 약 14초의 느린 시드 분석, 판정 뒤에 쓰이는 호출 기록, 실패를 뜻하지 않는 `unsolved`, 응답 형식 오류(`incidents.md` 4절). 원본 버그 3개(잘못된 정체 판정, 감시 루프의 코어 사용, JSON 답 깨짐)는 두 비교군에 똑같이 고치기로 함
- `smart/pre02`: 방법 3이 11개 중 10개를 `independent`로 판정하고 `dependent`는 0건. 판별 1회에 약 2분. 방법 1·2는 실행되지 않음(`incidents.md` 5절)
- 아직 안 한 것: `incidents.md` 6절의 수정(본 실험 전 필수), 정체 구간에서의 한도 소모율 측정, gcovr용 jq 빌드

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
| `afl-fuzz`는 도는데 `run_one.sh`가 없음 | 시간 제한이 사라진 상태(사고 1). `pgrep -af "hyllfuzz/run.py"`, `pgrep -a afl-fuzz`로 확인한 뒤 `pkill -TERM afl-fuzz`, `pkill -f hyllfuzz/run.py`를 한 번만 실행. `run_meta.json`은 남지 않으므로 그 실행은 비교에 쓰지 않음 |
| 시간 전에 끝나고 `run_one.log` 마지막 줄이 `Signal received, stopping the fuzzer and the agent` | 누군가 퍼저나 `run.py`에 신호를 보냄(사고 2). 직전에 실행한 `pkill`, 예약 명령 확인. 새 폴더 이름으로 다시 실행 |
| `run_one.sh`가 종료 코드 3 | 시간은 채웠지만 SIGTERM 뒤 30초 안에 멈추지 않았거나 `run.py`가 0이 아닌 코드로 끝남. 판정 대기 중인 호출이 기록되지 않았을 수 있음. `run_one.log` 확인, 본 표본으로 쓰지 않음 |
| 몇 초 만에 끝나고 `no master/fuzzer_stats` | `tail -30 <out_dir>/run_one.log`. 퍼저가 시작하지 못함 |
| `missing ...`으로 시작도 안 함 | 그 경로의 파일이 있는지. 대상 경로는 `scripts/targets/jq.env` |
| `out_dir is not empty` | 다른 폴더 이름(반복 번호)을 씀. 기존 결과는 지우지 않음 |
| `claude: command not found` | 터미널을 새로 열었는지, `~/.local/bin`이 PATH에 있는지 |
| 실행 중 `llm_calls.jsonl`의 줄이 호출 수보다 적음 | 정상(발견 4). 판정을 기다리는 호출은 시드 분석이 한 바퀴 끝나거나 종료할 때 기록됨. 실제 호출 수는 `agent/` 로그의 호출 줄이나 `SAVE_LLM_IO=1`의 `llm_io/` 파일 수로 봄 |
| 모든 호출이 `unsolved`인데 `paths_imported`가 0보다 큼 | 지금의 판정 방식 문제(발견 5). 해결 여부는 `sync:agent` 항목으로 따로 셈 |
| `smart`에서 `defer`만 쌓이고 `call`이 0 | 방법 3의 판별 문제일 수 있음(`incidents.md` 5절, 6절 5번). 실행을 멈출 필요는 없지만 방법 1·2·4·5의 결과는 이 실행에서 얻을 수 없음 |
| 응답 오류 `Unsupported input type`, `Failed to evaluate the answer` | 원본의 답 해석 문제(발견 6). 퍼저는 멈추지 않음. 건수만 기록 |
| 실행 중 와이파이가 끊김 | 실행은 끄지 않음. 다시 연결하고(불안하면 휴대폰 핫스팟) 끊긴 시각과 다시 연결된 시각을 적음. `curl -sI https://api.anthropic.com \| head -1`로 연결 확인(LLM을 부르지 않음). 방법 2를 끈 실행(`hyllfuzz`, m1만)은 끊긴 동안 조건이 영구히 지워질 수 있어 비교에 쓰지 않음(`incidents.md` 사고 3) |
| `llm_calls.jsonl`에 `error`만 쌓임 | `claude`가 로그인되어 있는지(`cd ~/scratch && claude`), 인터넷 연결 |
| `rate_limit`이 반복됨 | Max 계정을 다른 곳에서 쓰고 있지 않은지. 한도 소모율과 함께 기록 |
| `execs_per_sec`가 크게 낮음 | 어댑터 연결, 전원 모드, 다른 프로그램, 발열. agent가 도는 실행은 10~15% 낮은 것이 정상 |
| Ubuntu가 사라지거나 실행이 끊김 | Windows 로그아웃·재부팅·절전 여부. `tmux attach -t exp`로 세션이 남았는지 |

질문할 때는 실행한 명령, `run_meta.json`, `run_one.log`의 마지막 30줄을 그대로 붙입니다.

## 9. 반납 전에 할 일

- 결과 폴더를 묶어 다른 곳에 보관
- `gh auth logout`, `claude`에서 `/logout`
- WSL 배포판 삭제: PowerShell에서 `wsl --unregister Ubuntu-22.04`
- `C:\Users\wonyo\.wslconfig` 삭제, 전원 설정을 원래 값(전원 연결 시 절전 15분)으로 되돌림
- 표준 사용자 계정 삭제 여부는 주인과 정함
