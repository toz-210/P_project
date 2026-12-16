# 자체 취약점 점검

- 상태: 12/13 자체 점검 후 조치 A1~A3을 구현했습니다. [PR #42](https://github.com/toz-210/P_project/pull/42)로 `main`에 반영했고, Linux 검증과 생성 입력 비교 결과는 [조치 확인](#조치-확인)에 정리했습니다. A4는 공개용 사본 처리 지침입니다.
- 범위: 우리가 바꾸거나 새로 만든 부분(agent의 LLM 호출·답 처리·방법 5 생성 프로그램 실행·기록, `scripts/run_one.sh`). 원본 AFL과 AutoBug는 범위 밖입니다.
- 관련 문서: `design_generator.md` 3절(방법 5의 안전), `design_llm_client.md`(LLM 호출), `log_format.md`(기록), `experiment_machine.md`(실험 장비), `install.md`(설치)

## 커밋 구분

| 구분 | 커밋 | 설명 |
|---|---|---|
| 본 실험 M5 | `f1f5e0a` / `750b861` | MuJS 01은 전자, MuJS 02~05·jq 5회·calc 1회는 후자입니다. 모두 격리 도입 전입니다. |
| 조치 이력 | `15d8b6e` / `9ee0e63` | `fix/generator-sandbox`에서 개발한 조치 A1~A3과 비교 도구, 이후 생성 입력 동일성 기록입니다. |
| 제출 코드 | `main` · `31bc2de` | PR #42 병합본입니다. M5에는 [bubblewrap 동작 확인](install.md#1-패키지)이 필요합니다. |

AFL·HyLLfuzz는 생성 프로그램을 실행하지 않습니다. 33건의 실제 SHA는 [실행 명세](../eval/reports/submission/tables/final_run_manifest.csv)를 따릅니다.

## 위협 모델

- **믿지 않는 것**: LLM의 답 전체(입력, 생성 프로그램). 대상 프로그램의 소스와 시드도 프롬프트에 들어가므로, 소스 안의 글이 LLM에게 지시하는 경우(프롬프트 주입)를 가정합니다.
- **믿는 것**: 실험을 돌리는 사람과 그가 넣는 명령 인자, 실험 노트북의 사용자 계정.
- **지킬 것**: 실험 계정의 로그인 정보(노트북 `~/.claude/.credentials.json`, 권한 600, 실행 사용자 소유. 12/13 확인), 실험 결과 폴더, 퍼저가 멈추지 않는 것.

## 본 실험 기간의 잔여 위험 (격리 도입 전)

12/13~12/15의 `smart` 실행 11회(MuJS 5, jq 5, calc 1)에서 생성 프로그램은 다음 조건으로 실행됐습니다.

- 네트워크를 막지 않았습니다(프롬프트로 "네트워크를 쓰지 말라"고만 요청).
- agent와 같은 사용자로 돌아, 홈 폴더의 로그인 정보 파일과 결과 폴더를 읽고 쓸 수 있었습니다. 기본 경로(`HOME`)만 임시 폴더로 바꿨을 뿐입니다.
- 시간 초과 때 생성 프로그램이 띄운 손자 프로세스는 끝내지 못할 수 있었고, 프로세스 수 제한이 없었습니다.

따라서 대상 소스나 시드에 든 글이 LLM을 속여 악성 생성 프로그램을 쓰게 하면, 실험 계정의 로그인 정보가 밖으로 나갈 수 있는 경로가 있었습니다.

**감수한 이유**

- 프롬프트에 들어가는 것은 공개 소스(jq, MuJS, calc의 공개 저장소)와 저장소의 공개 시드뿐이고, 우리가 고른 고정 버전입니다. 실행 중에 외부에서 새 글이 들어오는 경로가 없습니다.
- LLM 호출 자체는 도구를 모두 끈 상태라(점검 3번), 영향이 생기려면 LLM이 직접 악성 코드를 생성 프로그램에 써야 합니다.
- 12/13 MuJS `smart` 1회차 1시간 확인에서 생성 프로그램 실행 9건 모두 오류·시간 초과 0, 남은 임시 폴더(`/tmp/gen_*`) 0, 남은 프로세스 0, 실행 뒤 새로 생긴 파일은 agent의 원래 임시 파일과 `claude` 파일뿐이었습니다.
- 당시에는 제출 일정과 반복 실험의 조건을 유지하기 위해 격리 조치를 실험 종료 후에 적용하기로 했습니다.

당시 계획한 파일·네트워크 접근 시도 전수 검토의 결과는 이 기록에서 확인할 수 없습니다. 아래의 출력 동일성 검증과 구분합니다.

## 점검 결과

"조치 후"는 `main`에 반영된 격리 기본 설정을 기준으로 합니다.

| # | 항목 | 근거 코드 | 테스트 | 실측 근거 | 점검 판정 | 조치 후 |
|---|---|---|---|---|---|---|
| 1 | LLM 답 파싱(원본 경로) | `hyllfuzz/agent/prompt.py:223-245`. `` ```my_answer: `` 블록이 없으면 `error`로 기록하고 다음으로. 값은 `ast.literal_eval`로만 읽음(코드를 실행하지 않음). 읽기에 실패하면 블록 원문을 그대로 입력으로 씀(원본 동작) | `test_llm_client.py`: `test_each_failure_is_recorded_as_error_and_does_not_raise`(빈 답, JSON 아님, 답 블록 없음 포함). `test_roadblock_state.py`: `test_bad_answer_is_counted` | 기준선 실행에서 답 형식 오류로 퍼저가 멈춘 적 없음 | 문제 없음 | 그대로 |
| 2 | LLM 답 파싱(방법 5) | `generator.py` `extract_program`: `generate(`를 정의한 첫 코드 블록만 씀. 없으면 `error`, 입력을 넣지 않음 | `test_generator.py`: `test_extract_takes_the_block_that_defines_generate`, `test_missing_or_broken_program_is_a_counted_bad_answer`, `test_missing_program_queues_nothing_and_logs_an_error` | 12/13 1시간: 9건 모두 프로그램을 찾음 | 문제 없음 | 그대로 |
| 3 | LLM 호출 자체(프롬프트 주입 시 모델이 할 수 있는 것) | `llm_client.py` `build_command`: `--tools ""`, `--safe-mode`, `--strict-mcp-config`, `--disable-slash-commands`, `--no-session-persistence`. 빈 임시 폴더에서 실행 | `test_llm_client.py`: `test_command_uses_no_tools_and_an_empty_temp_dir` | | 문제 없음. 주입의 영향은 답(입력, 생성 프로그램)으로만 나옴 → 4번 | 그대로 |
| 4 | 생성 프로그램의 격리 실행 | `generator.py` `run_program`. 조치 전에 있던 것: 별도 프로세스(`python3 -I`), 빈 임시 폴더를 작업 폴더와 `HOME`으로, 환경 변수는 `PATH`만, 표준 입력 없음, CPU·벽시계 20초, 메모리 1GB, 파일 크기 64MB, 입력 1MB·32개, 끝나면 임시 폴더 삭제 | `test_generator.py`: `test_bad_programs_never_raise`, `test_infinite_loop_is_stopped_and_keeps_earlier_inputs`, `test_program_runs_in_its_own_directory_without_the_agent_env` | 12/13 MuJS 1시간: 실행 9건 중 오류·시간 초과 0, `/tmp/gen_*` 0, 남은 프로세스 0. 12/12 오프라인 확인의 프로그램 58개를 노트북에서 실행해 맥과 같은 결과 | 조치 필요 | 조치함(4a~4c) |
| 4a | └ 네트워크 | 조치 전: 막지 않음 | 조치 후: `BwrapTest.test_no_network` | | 조치 필요 | **A1**: bubblewrap `--unshare-all`로 네트워크 namespace 분리 |
| 4b | └ 파일 시스템 | 조치 전: 같은 사용자라 로그인 정보 파일을 읽고 결과 폴더를 지울 수 있음 | 조치 후: `BwrapTest.test_home_and_tmp_files_are_not_visible`, `BwrapTest.test_writes_outside_the_work_dir_do_not_reach_the_disk`, `SandboxTest.test_bwrap_command_hides_home_and_tmp_and_unshares_everything`, `SandboxTest.test_without_bubblewrap_nothing_runs_and_an_error_is_logged`, `SandboxTest.test_unknown_mode_runs_nothing`, `SandboxTest.test_default_is_bwrap` | | 조치 필요(가장 중요) | **A1**: 루트 읽기 전용, 홈·`/tmp`·`/var/tmp`·`/run`을 빈 tmpfs로, 쓸 수 있는 곳은 작업 폴더뿐. bubblewrap이 없으면 실행하지 않음 |
| 4c | └ 자식 프로세스 | 조치 전: 시간 초과 때 직접 띄운 프로세스만 끝냄, 프로세스 수 제한 없음 | 조치 후: `SandboxTest.test_a_grandchild_is_killed_when_the_time_is_up`, `SandboxTest.test_a_background_child_is_killed_after_a_normal_exit` | 12/13 1시간에는 남은 프로세스 0 | 조치 필요 | **A2**: 새 프로세스 그룹에서 실행하고 끝날 때 그룹 전체 `SIGKILL`, `RLIMIT_NPROC`(사용자 프로세스 수 + 64), bubblewrap의 PID namespace·`--die-with-parent` |
| 5 | 비밀값 | `.gitignore`가 `.env`, `*.key`, `*.pem`, `credentials.json`, `.netrc`, `.claude/settings.local.json`을 제외. `git grep`으로 API 키·비밀번호 없음 확인(12/13). `benchmark/run_all.sh`의 `OPENAI_API_KEY` 자리 표시자는 원본 그대로이고 우리는 쓰지 않음. LLM 로그인은 `claude` CLI가 저장소 밖(`~/.claude/`)에 둠. 실험 계정과 개인 계정 분리(`AGENTS.md` "계정과 실험") | 없음(저장소 검색으로 확인) | | 문제 없음. 다만 4b 때문에 실행 중 노출 경로가 있음 | 그대로. 4b 조치로 실행 중 노출 경로가 막힘 |
| 6 | 로그에 남는 내용 | `llm_calls.jsonl`: 토큰, 판정, 조건 위치, 시간(프롬프트 원문 없음, `log_format.md`). `SAVE_LLM_IO=1`이면 `agent/llm_io/`에 프롬프트·응답·meta 전체, `agent/generators/`에 생성 프로그램. 실패 때 meta에 CLI 오류 메시지 최대 500자. `run_one.log`는 agent의 표준 출력 | `test_llm_client.py`: `test_record_has_every_field_with_defaults` | 12/13 1시간 기록에 로그인 정보·토큰 문자열 없음 | 문제 없음. 참고: 절대 경로에 사용자 이름이 남음 | **A4**(문서만): 결과 폴더나 압축본을 팀 밖에 공개할 때는 `grep -rl "/home/$USER" <폴더>`로 사용자 이름이 든 경로를 확인하고, 필요하면 `sed -i "s#/home/$USER#/home/user#g"`로 바꾼 사본을 공개합니다(원본 결과는 고치지 않음) |
| 7 | `run_one.sh` 인자 검증 | `scripts/run_one.sh`: 비교군·실행 시간·방법·옵션 검사, 시작 전에 모든 입력 파일 존재 확인, 비어 있지 않은 출력 폴더 거부. 조치 전 빈틈: 대상 이름에 `../`를 넣으면 `scripts/targets` 밖의 `.env` 파일을 셸 코드로 읽음 | `scripts/tests/test_run_one.py`: `test_bad_arguments_are_rejected_before_starting`(조치 후 `../targets/fake`, `Fake`, 빈 이름 추가), `test_non_empty_out_dir_is_rejected`, `test_missing_build_is_reported`, `test_calc_target_reads_stdin` | | 문제 없음(작은 빈틈) | **A3**: 대상 이름은 영문 소문자·숫자·`_`·`-`만(로케일에 따라 `a-z`가 대문자를 포함하는 문제가 있어 글자를 하나씩 나열) |
| 8 | 네트워크 장애와 한도 초과 | `llm_client.py` `call_llm`은 예외를 내지 않음. 응답 없음 300초, 한도 초과 문구(`429`, `usage limit` 등)를 찾으면 60초 동안 새 호출을 보내지 않고 기다린 시간을 `wait_sec`에 기록. 모든 실패는 `error` 한 줄로 기록 | `test_llm_client.py`: `test_timeout`, `test_rate_limit_reported_in_json`, `test_usage_limit_message_without_status`, `test_rate_limit_in_stderr_only`, `test_other_cli_error`, `test_cli_not_installed`, `test_rate_limit_starts_a_cooldown_reported_as_wait_sec`. `test_roadblock_state.py`: `test_environment_errors_are_not_counted` | 12/4 와이파이 끊김(`incidents.md` 사고 3)에도 퍼저가 멈추지 않음. 12/13 1시간 오류 0 | 문제 없음. 알려진 한계: 방법 2가 꺼진 실행은 연결이 끊긴 동안 원본 루프가 조건을 지울 수 있음(사고 3, 원본 동작이라 두 비교군에 같게 둠) | 그대로 |

## 조치 전후에 달라진 동작

| 상황 | 조치 전(본 실험) | 조치 후(`main`) |
|---|---|---|
| 생성 프로그램이 네트워크에 연결 | 연결됨 | 실패(`OSError`). 네트워크 namespace에 인터페이스가 없음 |
| 홈 폴더의 파일(로그인 정보 등)을 읽음 | 읽힘 | 보이지 않음(빈 tmpfs) |
| `/tmp`의 다른 파일을 읽음 | 읽힘 | 보이지 않음(빈 tmpfs, 작업 폴더만 다시 붙임) |
| 작업 폴더 밖에 씀 | 실행 사용자가 쓸 수 있는 곳이면 써짐 | 루트는 읽기 전용이라 실패, 가린 폴더에 쓴 것은 끝나면 사라짐 |
| 시간 초과(20초) | 직접 띄운 프로세스만 끝냄 | 프로세스 그룹 전체를 끝냄. bubblewrap 안에서는 PID namespace가 통째로 끝남 |
| 정상 종료 뒤 뒤에 남은 자식 | 계속 돌 수 있음 | 그룹 전체를 끝냄 |
| 프로세스를 많이 띄움 | 제한 없음 | 사용자 프로세스 수 + 64에서 실패 |
| bubblewrap이 없거나 동작하지 않음(맥 포함) | 해당 없음 | 실행하지 않고 그 호출을 `error`로 기록. agent 시작 때 로그에 한 줄 |
| agent 시작 로그 | 없음 | `Generator programs run with sandbox: bwrap` 또는 `Method 5 generator programs will not run: ...` |
| 생성되는 입력(같은 프로그램, 같은 seed) | 기준 | 저장 프로그램 566개에서 일치(아래 범위 참조) |
| `run_one.sh`의 대상 이름 `../x`, `Jq`, 빈 이름 | 앞의 둘은 해당 경로의 `.env`를 읽음 | 종료 코드 2로 시작 전에 거부 |
| 설정 | 없음 | `GEN_SANDBOX`(`bwrap` 기본, `none`은 조치 전 방식이며 비교에만 씀), `GEN_MAX_PROCS`(64) |

## 조치 확인

**도구**: `hyllfuzz/agent/tools/sandbox_equivalence.py`. 저장된 생성 프로그램을 agent와 같은 방식(32번, seed 0부터)으로 조치 전 방식(`none`) 두 번과 조치 후 방식(`bwrap`) 한 번 실행해 만들어진 입력을 바이트 단위로 비교합니다. `--queue`를 주면 조치 전 방식의 결과가 실험에서 실제로 큐에 들어간 입력(`agent/queue/`, `llm_io`의 `agent_seed_ids`)과 같은지도 봅니다. 판정은 `same`(같음), `not_repeatable`(조치 전 방식끼리도 다름, 시각·난수 사용), `differs`(반복 가능한데 조치 후만 다름), `queue_mismatch`(조치 전 방식이 실험의 큐와 다름)입니다. `differs`가 하나라도 있으면 종료 코드 1입니다.

**맥 확인(12/13)**: 맥에는 bubblewrap이 없어, 명령 뒤의 프로그램을 그대로 실행하는 가짜 `bwrap`으로 비교와 보고만 시험했습니다(격리 자체는 시험하지 못함). `test_sandbox_equivalence.py` 5개 통과: 반복 가능한 프로그램은 `same`이고 큐와도 일치, `os.urandom` 프로그램은 `not_repeatable`, 큐와 다른 기록은 `queue_mismatch`, 격리 안에서 다르게 동작하는 프로그램은 `differs`(종료 코드 1), bubblewrap이 없으면 종료 코드 2. 실제 bubblewrap에서 도는 테스트 4개(`BwrapTest`)는 맥에서 건너뛰었습니다.

**Linux 동적 검증** · [12월 16일 결정 기록](decisions.md)과 [PR #42](https://github.com/toz-210/P_project/pull/42)(제출 전 HEAD `51ad7d7`)에 따르면 실제 bubblewrap 격리 테스트를 포함한 에이전트 194건이 통과했습니다(건너뜀 0건). LLM 호출 없이 생성기 실행과 입력 생성, 네트워크 차단, `admit()`의 2,048바이트 초과 입력 거부와 로그 기록을 확인했고 고아 프로세스는 0개였습니다. [이전 통합 검사](../docs/RELEASE.md)의 395건과는 검증 시점과 범위가 다릅니다.

## 2026-12-16 생성 프로그램 격리 동일성 검증 결과 (노트북 실측)

[`9ee0e63`](https://github.com/toz-210/P_project/commit/9ee0e63)의 노트북 기록은 `fix/generator-sandbox`에서 `sandbox_equivalence.py --queue`로 비교한 결과입니다. MuJS Smart 5회와 calc Smart 1회에 저장된 프로그램 **566/566개**에서 `before_sha == after_sha`, `first_diff=None`으로 생성 입력 바이트가 일치했습니다. jq는 포함되지 않았습니다.

`queue_mismatch` 18건은 실험 당시 중복 제거·크기 제한을 거친 큐와의 차이로 기록됐습니다. 이 18건도 격리 전후 출력은 같았습니다. 이 비교는 본 실험 재실행이나 비용·커버리지 재측정이 아닙니다. 원자료는 실험 노트북의 `~/measure/sandbox_equivalence.tsv`에 보관한 것으로 기록돼 있습니다.
