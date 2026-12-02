# AGENTS.md

Shared instructions for every coding agent working in this repository (Claude Code, OpenAI Codex, or any other). Team members use different tools and accounts, so everything the team must share lives in this repository: rules here, documents in `project_docs/`, checks in `scripts/` and `.githooks/`. Claude Code reads this file through `CLAUDE.md`.

## Language

Explain things to the user in Korean. Write everything that goes into the code in English (identifiers, comments, log strings, commit messages) to match the existing HyLLfuzz sources.

## Licensing and attribution

This is a modified copy of HyLLfuzz (Meng et al.). Never delete or alter `LICENSE` (GPL-3.0, at the repository root), `hyllfuzz/LICENSE` (Apache-2.0, AFL), `hyllfuzz/docs/COPYING`, or the copyright and license headers in original files: Apache-2.0 headers in the AFL sources, GPL-3.0 in `hyllfuzz/agent/AutoBug/build.sh`, and the bundled tree-sitter/ICU notices under `hyllfuzz/agent/AutoBug/parsers/`. Keep the team's own changes in separate, clearly described commits so the commit history records what was changed from the original.

## Repository layout

Paths in this file are relative to the repository root.

- `hyllfuzz/`: the fuzzer itself: the Python agent in `hyllfuzz/agent/`, the launcher `hyllfuzz/run.py`, the AFL++ build script in `hyllfuzz/aflpp/`, and the original AFL 2.57b sources (kept for the auxiliary experiment).
- `scripts/`: shared tooling, including `scripts/run_one.sh` (one experiment run) and `scripts/targets/<target>.env` (per-target paths).
- `benchmark/`: Dockerfiles and scripts for the paper's benchmark subjects (`build_all.sh`, `run_all.sh`, `shared/`).
- `project_docs/`: the team's own documents.
- `README.md`, `LICENSE`: the artifact's top-level README and GPL-3.0 license.

## What this is

HyLLfuzz is a hybrid fuzzer: a greybox fuzzer running next to a Python "agent" in `hyllfuzz/agent/`. When the fuzzer hits a coverage plateau, the agent asks an LLM to write inputs that flip uncovered branches. Linux/x86-64 only: AutoTrace relies on e9patch and `readelf`, and the build scripts assume Linux paths.

The base fuzzer of this project is **AFL++** (pinned release, built by `hyllfuzz/aflpp/build.sh`; see "기반 퍼저" below). The original HyLLfuzz ran on stock Google AFL 2.57b, whose C sources are still directly under `hyllfuzz/` (`hyllfuzz/llvm_mode/`, `hyllfuzz/qemu_mode/`, `hyllfuzz/README.md`, `hyllfuzz/docs/`); they are kept unchanged for the auxiliary AFL-vs-AFL++ experiment and as the reference for the original behaviour. The agent reads both fuzzers' output (`hyllfuzz/agent/afl_stats.py`).

## Build

Run these from `hyllfuzz/`:

```bash
cd hyllfuzz
cd aflpp && ./build.sh               # AFL++ (pinned tag/commit) -> aflpp/AFLplusplus/{afl-fuzz,afl-clang-fast,...}; needs LLVM >= 14
cd agent/AutoBug && ./build.sh       # downloads/builds e9patch, compiles autotrace.c, then `make` -> ./autobug
cd agent/AutoBug && make debug       # -O0 -g build of autobug
make && make -C llvm_mode            # original AFL 2.57b, only for the auxiliary experiment
```

`benchmark/jq/Dockerfile` builds all of this for jq (AFL++ with LLVM 14, AFL 2.57b with LLVM 12).

`hyllfuzz/agent/AutoBug/Makefile` builds the bundled tree-sitter C parser (`parsers/`) and links it into `autobug`. The README in that directory gives a small smoke test: `./autobug test/ test.c:18`.

LLM: the agent calls the Claude Code CLI (`claude -p --output-format json`, Sonnet) through `hyllfuzz/agent/llm_client.py`, so `claude` must be installed and logged in on the machine that runs the agent. No Python packages beyond the standard library are needed. Model, timeouts and the rate-limit cooldown are in `hyllfuzz/agent/globals.py`. `python3 hyllfuzz/agent/llm_client.py "<prompt>"` sends one prompt without the fuzzer. Every call is recorded in `<out>/agent/llm_calls.jsonl` (`project_docs/log_format.md`) by `hyllfuzz/agent/llm_log.py`.

Tests: `python3 -m unittest discover hyllfuzz/agent/tests` (the CLI is faked; no real calls) and `python3 -m unittest discover scripts/tests` (`run_one.sh` with a fake `afl-fuzz`). There is no linter config.

## Preparing a subject (three builds per target)

Each program under test is built three times. `benchmark/jq/Dockerfile` is the worked example for AFL++; `hyllfuzz/build-subject.sh` has the original AFL 2.57b examples, with hard-coded paths you will need to change:
1. An **AFL++ build** compiled with AFL++'s `afl-clang-fast`, which `afl-fuzz` runs.
2. A **CmpLog build**: the same, compiled with `AFL_LLVM_CMPLOG=1`. `afl-fuzz -c <it>` uses it when CmpLog is on (`afl` group, and `smart` with method 1).
3. An **"-ori" build** compiled with `-O0 -g` (it needs `.debug_line`), then rewritten by `hyllfuzz/agent/AutoBug/AutoTrace instrument <binary>`, which writes `<basename>.autotrace` into `hyllfuzz/agent/AutoBug/`. The agent runs this binary to get line-level traces.

Write the paths into `scripts/targets/<target>.env` (see `jq.env`).

## Running

For experiments, use the one-run command that the evaluation tools call (`project_docs/evaluation_metrics.md` 10.4):

```bash
scripts/run_one.sh <afl|hyllfuzz|smart> <target> <out_dir> <duration_sec> [--methods m1,m2,...]
```

It reads `scripts/targets/<target>.env`, picks CmpLog and the agent per group, stops everything after `<duration_sec>`, and writes `<out_dir>/run_meta.json`. Underneath it calls the launcher, which can also be run by hand from `hyllfuzz/`:

```bash
cd hyllfuzz
python3 run.py -i <seeds> -o <out> -n <name> -s <aflpp_binary> -b <autotrace_binary> \
  -c <ori_source_dir> [-r="<args, @@ for file input>"] -f ./aflpp/AFLplusplus/afl-fuzz -a ./agent/ \
  [--cmplog_binary <cmplog_binary>] [--run_id <id>] [--no_agent]
```

`hyllfuzz/run.py` starts `afl-fuzz -M master -m none [-c <cmplog>]` and, 10 seconds later, `hyllfuzz/agent/main.py` (not with `--no_agent`). It sets `AFL_SYNC_TIME=1` unless already set: AFL++ otherwise imports other instances' seeds only every 10 minutes, longer than the agent's 600-second result timeout. `hyllfuzz/run-subject.sh` shows the original AFL 2.57b invocations.

## Architecture: how the agent and the fuzzer interact

- **The two talk only through files, using the fuzzer's standard sync mechanism.** The agent writes seeds to `<out>/agent/queue/` using AFL's naming (`id:NNNNNN,...`, consecutive ids). The fuzzer's `-M` sync then imports them as `sync:agent,src:NNNNNN` entries in `<out>/master/queue/` (AFL++ may append `,+cov`; AFL++ numbers `src` by counting the agent's files in order, so the ids must stay consecutive). The agent learns about plateaus from `last_find` (AFL++; `last_path` in AFL 2.57b) in `<out>/master/fuzzer_stats`. `hyllfuzz/agent/afl_stats.py` reads both formats.
- **`hyllfuzz/agent/main.py`** runs two threads:
  - `seed_monitor` (every 180s) runs `task.Cond_Tracker`. For each new AFL queue entry, it runs the AutoTrace binary with `TRACE_DUMP=<file>`, calls `autobug get-branch <src_dir> <trace>`, which writes `BRANCH.dump` to the CWD with lines `cond_key covered/total`, and updates the global condition tables. If the entry came from the agent (`sync:agent`), the condition named in the original agent seed's filename gets a reward.
  - `plateau_monitor` runs `task.Cond_Solver` once no new path has appeared for `STUCK_THRESHOLD` seconds. It picks a partially covered condition and a seed that reaches it, then runs `autobug flip-branch <src_dir> <trace> --target <file:line> --coverage [..] --output SLICED_CODE.c --comments --window 10` to produce a code slice. `prompt.generate_input_to_cond` sends the slice plus the seed to the LLM and parses a `` ```my_answer: ...``` `` block (via `ast.literal_eval`) into a new seed.
- **`hyllfuzz/agent/globals.py`** holds all shared state and tunables: thresholds, model name and temperature, `agent_mode` (`running` / `debugging` / `testing`; any mode other than `running` dumps prompts and slices to `<out>/agent/message/`), plus the condition tables guarded by locks. It also holds the condition and seed selection strategies (`COND_SELECTION_ALGO`, `SEED_SELECTION_ALGO`).
- **Agent seed filenames carry metadata.** The format is `id:N,<cond_key with '/' replaced by '+'>,<branch ids joined by '-'>`. `Cond_Tracker` parses this back out, so keep the format stable.
- **`hyllfuzz/agent/AutoBug/`** (C++, from NUS). `AutoBug.cpp` is the `autobug` CLI, with subcommands `trace`, `flip-branch` and `get-branch`. It maps traces back to source using tree-sitter (`c-parser.cpp`) and an interval tree (`itree.cpp`). `autotrace.c` is the e9patch payload that records function entries, line/basic-block hits and returns.
- The agent writes temporary files (`TRACE_<thread>.dump`, `BRANCH.dump`, `SLICED_CODE.c`) into the **current working directory**, so the CWD needs to be writable. `autobug` also writes its outputs relative to the CWD.

## 프로젝트 목적
HyLLfuzz를 기준선으로, LLM 호출 비용(1순위)을 줄이고 분기 커버리지(2순위)를 유지하는 Smart Fuzzer를 개발한다.

## 기반 퍼저
- 기반 퍼저는 AFL++다(2026-12-02 확정). 버전은 `hyllfuzz/aflpp/build.sh`가 고정한 **v4.40c**이고, 비교군 셋(`afl`, `hyllfuzz`, `smart`)을 모두 이 빌드 위에서 돌린다. `afl`은 CmpLog를 켜고 agent 없이, `hyllfuzz`는 CmpLog를 끄고 원본 agent로, `smart`는 방법 1이 켜지면 CmpLog를 켠다. 실행은 `scripts/run_one.sh`로 한다.
- 담당 간 인터페이스의 `fuzzer_stats`, `plot_data`, queue 파일 이름은 AFL++ 형식을 기준으로 한다(`project_docs/eval_tasks.md`, `eval/fixtures/README.md`).
- 원본 AFL 2.57b 소스(`hyllfuzz/` 바로 아래)는 지우지 않고 보조 실험(HyLLfuzz+AFL 대 HyLLfuzz+AFL++)과 원본 동작 확인에만 쓴다. agent는 두 퍼저의 출력을 모두 읽는다.
- AFL++ 버전을 바꾸면 출력 형식이 달라질 수 있으므로 `decisions.md`에 기록하고 상대 담당의 승인을 받는다.
- 코드는 AFL++에 맞췄지만 Linux에서 실제로 돌려 확인하는 일이 남아 있다(`STATUS.md`).

## 구현할 방법 (각각 설정으로 켜고 끌 수 있어야 함)
1. 단계적 호출: 비용이 없는 방법으로 먼저 시도하고, 통과하지 못한 roadblock만 LLM에 전달. 기반 퍼저를 AFL++로 전환하고 CmpLog를 1단계로 쓴다(2026-12-02 확정). slice의 상수를 사전처럼 넣어 보는 단계는 쓰지 않는다.
2. 최소 문맥으로 호출, 실패 시 문맥 확장, roadblock당 재시도 5회 상한, 상한 도달 시 skip
3. 입력과 무관한 분기는 LLM 호출 전에 판별하여 후순위 처리(defer, 제외하지 않음). 판별 방법은 미정(후보: 입력 바이트를 바꿔 실행해 분기 결과가 변하는지 확인, CmpLog 기록).
4. 같은 함수 안의 인접 roadblock을 묶어서 한 번에 호출

## 지켜야 할 규칙
- 원본 프롬프트의 내용은 변경하지 않는다. 변경이 필요하면 먼저 물어본다.
- LLM은 claude -p (Sonnet 고정)로 호출하며, 기준선과 Smart Fuzzer가 같은 호출 함수를 사용한다.
- 빈 응답, 형식 오류, 타임아웃, 한도 초과가 발생해도 퍼저가 중단되지 않아야 한다.
- 모든 호출과 skip/defer 판단을 llm_calls.jsonl에 한 줄씩 기록한다. 실패한 호출도 기록한다.
- 코드, 주석, 로그 문자열은 영어로 작성하고, 설명은 한국어로 한다.
- 수정 전에 계획을 먼저 제시하고, 수정 후에는 동작 방식을 3~5줄로 설명한다.
- 자세한 정의는 project_docs/ 폴더의 문서를 참고한다. 문서 목록은 project_docs/README.md에 있다.

## 역할 분담과 담당 폴더
- 경계는 퍼저의 안과 밖이다. 두 담당은 서로의 코드를 호출하지 않고 파일로만 연결된다. 자세한 작업 목록과 기한은 `project_docs/eval_tasks.md`에 있다.

  | 담당 | 범위 | 담당 폴더 |
  |---|---|---|
  | A (원영, `toz-210`): 퍼저 안 | agent 코드 전체(구현할 방법 1~4), 기반 퍼저, Linux 실행 | `hyllfuzz/` |
  | B (정우, `HelloWorld978`): 퍼저 밖 | 로그 검증, 비용 계산, 커버리지 측정, 통계와 그래프, 실험 실행기, 대시보드 | `eval/`, `dashboard/` |

- 작업을 시작할 때 지금 사용자가 어느 담당인지 확인한다. `git config user.name`이나 GitHub 계정이 `toz-210`이면 A, `HelloWorld978`이면 B다. 둘 중 어느 쪽인지 알 수 없으면 사용자에게 묻는다.
- 상대 담당의 폴더에 있는 파일은 수정하지 않는다. 고칠 곳을 발견하면 수정하지 말고, 무엇을 왜 바꿔야 하는지 사용자에게 알려서 상대 담당에게 전달하게 한다.
- 두 담당을 연결하는 인터페이스는 다음 파일이다: `<out>/agent/llm_calls.jsonl`(형식은 `project_docs/log_format.md`), `<out>/master/queue/`, `<out>/master/fuzzer_stats`, `<out>/master/plot_data`, 예시 데이터 `eval/fixtures/`.
- 분담과 인터페이스는 2026-12-02에 확정되었다. 이후 인터페이스(위 파일의 형식, `log_format.md`, `eval/fixtures/`)나 기준 문서(`project_docs/eval_tasks.md`, `project_docs/evaluation_metrics.md`, 이 절)를 바꿀 때는 `decisions.md`에 기록하고 상대 담당이 PR을 승인한 뒤에 머지한다. 담당 폴더 안의 변경은 상대의 승인 없이 진행해도 된다.
- 지표의 정의와 판정 기준은 `project_docs/evaluation_metrics.md`만 사용한다. 같은 지표를 다른 방식으로 계산하지 않는다.
- B의 스크립트는 `hyllfuzz/`의 코드를 import하지 않고 위 파일만 읽는다. 입력 파일이 없거나 줄이 잘려 있어도 종료하지 않고 경고를 낸 뒤 계속 진행한다.
- 공유 문서(`AGENTS.md`, `project_docs/`)는 두 담당 모두 고칠 수 있다. `decisions.md`는 줄을 추가만 한다.

## 작업 인계 (도구가 달라도 같은 상황으로)
- `project_docs/STATUS.md`가 현재 상황 인계 파일이다. Claude Code, Cowork, 일반 채팅 등 어떤 도구로 작업하든 시작할 때 이 파일을 먼저 읽는다.
- 작업을 마칠 때(또는 사용자가 작업을 끝내려 할 때) `STATUS.md`의 "지금 하고 있는 일", "다음 할 일", "아직 정하지 않은 것"을 갱신하고, "최근 작업 기록" 맨 위에 날짜·도구 이름과 함께 3~5줄을 추가한다. "마지막 갱신" 줄도 고친다.
- 결정은 `STATUS.md`가 아니라 `decisions.md`에 기록한다. `STATUS.md`는 진행 상황만 적는다.

## 작업 시작 전에
- 처음 clone했으면 `scripts/setup.sh`를 한 번 실행한다(공용 git 훅 켜기).
- 작업을 시작하기 전에 `scripts/new_decisions.sh`를 실행한다. 팀원이 main에 새로 기록한 결정이 나오면 그 결정을 따르고, 사용자에게 알린다. 공용 git 훅이 꺼져 있다는 경고가 나오면 사용자에게 `scripts/setup.sh` 실행을 권한다.

## 결정 기록과 공유
- 저장소가 유일한 공유 장소다. 규칙은 이 파일, 문서는 `project_docs/`에 둔다. 팀 규칙을 개인 memory나 도구별 설정에만 두지 않는다(팀원에게 공유되지 않는다).
- 작업 중 무언가를 정하거나 바꾸면 `project_docs/decisions.md` 맨 위 변경 이력 표에 날짜·작성자·항목·변경 내용·이유를 한 줄 추가한다. 작성자는 `git config user.name` 값이다. 이전 결정은 지우지 않고, 바뀌었다는 사실을 남긴다.
- 설계가 바뀌면 관련 설계 문서(예: `project_docs/design_llm_client.md`)도 함께 고친다. 문서를 새로 만들면 `project_docs/README.md` 목록에 추가한다.
- push하기 전에 위 기록을 같은 커밋 묶음에 포함한다. 바뀐 결정이 없는 작업이면 커밋 메시지에 `No-Decision-Change: <이유>` 트레일러를 단다. `.githooks/pre-push`가 push 직전에, GitHub Actions(`decision-log`)가 PR마다 이를 확인한다.
- 커밋 본문에는 무엇을 바꿨는지보다 왜 그렇게 했는지를 적는다.
- PR 본문은 `.github/pull_request_template.md`의 "바뀐 결정" 칸을 채운다.
- 결정은 main에 머지되어야 팀 전체에 공유된 것으로 본다. `scripts/new_decisions.sh`와 `.githooks/post-merge`가 main 기준으로 새 결정을 알려 준다.

## 계정과 실험
- 퍼저 실험(`claude -p` 호출)은 실험 전용 계정(팀 Max 계정)으로만 돌린다. 실험 컴퓨터의 `claude`는 이 계정으로 로그인한다.
- 실험이 도는 동안 실험 계정으로 긴 코딩 작업을 하지 않는다. 사용 한도를 나눠 써서 `rate_limit`과 `wait_sec` 측정이 섞인다.
- 기준선과 Smart Fuzzer 실험은 동시에 돌리지 않고 하나씩 돌린다.
- 코딩은 각자의 개인 계정과 도구(Claude Code, Codex 등)로 한다.
