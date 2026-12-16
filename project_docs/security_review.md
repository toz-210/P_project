# 자체 취약점 점검

- 상태: 점검 완료, 조치 대기 (2026-12-13, Claude Code). 코드는 고치지 않았습니다. 조치는 원영이 아래 "조치 후보"에서 고른 뒤 별도 브랜치에서 합니다.
- 범위: 우리가 바꾸거나 새로 만든 부분(agent의 LLM 호출·답 처리·방법 5 생성 프로그램 실행·기록, `scripts/run_one.sh`). 원본 AFL과 AutoBug는 범위 밖입니다.
- 관련 문서: `design_generator.md`(방법 5), `design_llm_client.md`(LLM 호출), `log_format.md`(기록), `experiment_machine.md`(실험 장비)

## 커밋 구분

| 구분 | 커밋 | 설명 |
|---|---|---|
| 실험에 쓴 커밋 | `f1f5e0a` | 12/13 09:42부터의 본 실험(MuJS `smart` 5회, jq `smart` 5회, calc 3회) 전부. 실험이 끝날 때까지(12/15 오후) 노트북에서는 `git pull`을 하지 않습니다 |
| 제출 커밋 | 미정 | 아래 조치를 별도 브랜치에서 한 뒤 정합니다. 실험 결과는 `f1f5e0a`로 얻은 것이고, 조치는 결과에 영향을 주지 않는 실행 환경의 변경이라는 점을 제출 문서에 함께 적습니다 |

기준선(`hyllfuzz`)과 `afl` 단독 실행은 그 전 커밋으로 돌았습니다. 각 실행에 쓴 커밋은 그 실행의 `run_meta.json`의 `commit`에 남습니다.

## 위협 모델

- **믿지 않는 것**: LLM의 답 전체(입력, 생성 프로그램). 대상 프로그램의 소스와 시드도 프롬프트에 들어가므로, 소스 안의 글이 LLM에게 지시하는 경우(프롬프트 주입)를 가정합니다.
- **믿는 것**: 실험을 돌리는 사람과 그가 넣는 명령 인자, 실험 노트북의 사용자 계정.
- **지킬 것**: 실험 계정의 로그인 정보(노트북 `~/.claude/.credentials.json`, 권한 600, 실행 사용자 소유. 12/13 확인), 실험 결과 폴더, 퍼저가 멈추지 않는 것.

## 점검 결과

| # | 항목 | 근거 코드 | 테스트 | 실측 근거 | 판정 |
|---|---|---|---|---|---|
| 1 | LLM 답 파싱(원본 경로) | `hyllfuzz/agent/prompt.py:223-245`. `` ```my_answer: `` 블록이 없으면 `error`로 기록하고 다음으로. 값은 `ast.literal_eval`로만 읽음(코드를 실행하지 않음). 읽기에 실패하면 블록 원문을 그대로 입력으로 씀(원본 동작) | `test_llm_client.py`: `test_each_failure_is_recorded_as_error_and_does_not_raise`(빈 답, JSON 아님, 답 블록 없음 포함). `test_roadblock_state.py`: `test_bad_answer_is_counted` | 기준선 실행에서 답 형식 오류로 퍼저가 멈춘 적 없음 | 문제 없음 |
| 2 | LLM 답 파싱(방법 5) | `hyllfuzz/agent/generator.py:89` `extract_program`: `generate(`를 정의한 첫 코드 블록만 씀. 없으면 `error`, 입력을 넣지 않음 | `test_generator.py`: `test_extract_takes_the_block_that_defines_generate`, `test_missing_or_broken_program_is_a_counted_bad_answer`, `test_missing_program_queues_nothing_and_logs_an_error` | 12/13 1시간: 9건 모두 프로그램을 찾음 | 문제 없음 |
| 3 | LLM 호출 자체(프롬프트 주입 시 모델이 할 수 있는 것) | `hyllfuzz/agent/llm_client.py:69` `build_command`: `--tools ""`, `--safe-mode`, `--strict-mcp-config`, `--disable-slash-commands`, `--no-session-persistence`. 빈 임시 폴더에서 실행 | `test_llm_client.py`: `test_command_uses_no_tools_and_an_empty_temp_dir` | | 문제 없음. 모델은 도구를 쓸 수 없어, 주입의 영향은 답(입력, 생성 프로그램)으로만 나옴 → 4번 |
| 4 | 생성 프로그램의 격리 실행 | `hyllfuzz/agent/generator.py:97-151`. 있는 것: 별도 프로세스(`python3 -I`), 빈 임시 폴더를 작업 폴더와 `HOME`으로, 환경 변수는 `PATH`만, 표준 입력 없음, CPU 20초(`RLIMIT_CPU`)와 벽시계 20초, 메모리 1GB(`RLIMIT_AS`), 파일 크기 64MB(`RLIMIT_FSIZE`), 입력 1MB·32개, 끝나면 임시 폴더 삭제 | `test_generator.py`: `test_bad_programs_never_raise`, `test_infinite_loop_is_stopped_and_keeps_earlier_inputs`, `test_program_runs_in_its_own_directory_without_the_agent_env` | 12/13 MuJS 1시간: 실행 9건 중 오류·시간 초과 0, `/tmp/gen_*` 0, 남은 프로세스 0, 실행 뒤 새 파일은 agent의 원래 임시 파일과 `claude` 파일뿐. 12/12 오프라인 확인의 프로그램 58개를 노트북에서 실행해 맥과 같은 결과 | **조치 필요**(4a~4c) |
| 4a | └ 네트워크 | 막지 않음. 프롬프트로 "네트워크를 쓰지 말라"고만 함 | 없음 | 위 실측에서 네트워크 사용은 확인하지 않음 | 조치 필요 |
| 4b | └ 파일 시스템 | agent와 같은 사용자로 실행되어, 그 사용자가 읽고 쓸 수 있는 곳은 모두 접근 가능. 로그인 정보 파일을 읽을 수 있고, 4a와 합치면 밖으로 보낼 수 있음. 결과 폴더를 지울 수도 있음 | 없음 | | 조치 필요(가장 중요) |
| 4c | └ 자식 프로세스 | 시간 초과 때 직접 띄운 프로세스만 끝냄. 생성 프로그램이 다시 띄운 프로세스는 남을 수 있음. 프로세스 수 제한(`RLIMIT_NPROC`) 없음 | 없음 | 12/13 1시간에는 남은 프로세스 0 | 조치 필요 |
| 5 | 비밀값 | 저장소: `.gitignore`가 `.env`, `*.key`, `*.pem`, `credentials.json`, `.netrc`, `.claude/settings.local.json`을 제외. `git grep`으로 API 키·비밀번호 없음 확인(12/13). `benchmark/run_all.sh`의 `OPENAI_API_KEY` 자리 표시자는 원본 그대로이고 우리는 쓰지 않음. LLM 로그인은 `claude` CLI가 저장소 밖(`~/.claude/`)에 둠. 실험 계정과 개인 계정 분리(`AGENTS.md` "계정과 실험") | 없음(저장소 검색으로 확인) | | 문제 없음. 다만 4b 때문에 실행 중 노출 경로가 있음 |
| 6 | 로그에 남는 내용 | `llm_calls.jsonl`: 토큰, 판정, 조건 위치, 시간(프롬프트 원문 없음, `log_format.md`). `SAVE_LLM_IO=1`이면 `agent/llm_io/`에 프롬프트·응답·meta 전체, `agent/generators/`에 생성 프로그램. 실패 때 meta에 CLI 오류 메시지 최대 500자(`llm_client.py:138`). `run_one.log`는 agent의 표준 출력 | `test_llm_client.py`: `test_record_has_every_field_with_defaults` | 12/13 1시간 기록에 로그인 정보·토큰 문자열 없음 | 문제 없음. 참고: meta와 로그에 절대 경로(`/home/<사용자>/...`)가 남아, 결과 압축본을 밖에 공유하면 사용자 이름이 보임 |
| 7 | `run_one.sh` 인자 검증 | `scripts/run_one.sh:39-100`: 비교군은 `afl`·`hyllfuzz`·`smart`만, 실행 시간은 양의 정수, 방법은 `m1`~`m5`만, 알 수 없는 옵션 거부, 시작 전에 모든 입력 파일 존재 확인, 비어 있지 않은 출력 폴더 거부. 빈틈: 대상 이름을 검사하지 않아 `../`를 넣으면 `scripts/targets` 밖의 `.env` 파일을 셸 코드로 읽음(`. "$TARGET_FILE"`) | `scripts/tests/test_run_one.py`: `test_bad_arguments_are_rejected_before_starting`, `test_non_empty_out_dir_is_rejected`, `test_missing_build_is_reported`, `test_calc_target_reads_stdin` | | 문제 없음(대상 이름은 실행하는 사람이 넣는 값). 이름 제한은 작은 조치 후보 |
| 8 | 네트워크 장애와 한도 초과 | `llm_client.py:192` `call_llm`은 예외를 내지 않음. 응답 없음 300초, 한도 초과 문구(`429`, `usage limit` 등)를 찾으면 60초 동안 새 호출을 보내지 않고 기다린 시간을 `wait_sec`에 기록. 모든 실패는 `error` 한 줄로 기록(`prompt.py:191`) | `test_llm_client.py`: `test_timeout`, `test_rate_limit_reported_in_json`, `test_usage_limit_message_without_status`, `test_rate_limit_in_stderr_only`, `test_other_cli_error`, `test_cli_not_installed`, `test_rate_limit_starts_a_cooldown_reported_as_wait_sec`. `test_roadblock_state.py`: `test_environment_errors_are_not_counted` | 12/4 와이파이 끊김(`incidents.md` 사고 3)에도 퍼저가 멈추지 않음. 12/13 1시간 오류 0 | 문제 없음. 알려진 한계: 방법 2가 꺼진 실행(기준선, `smart` 방법 5)은 연결이 끊긴 동안 원본 루프가 조건을 지울 수 있음(사고 3). 원본 동작이라 두 비교군에 같게 두었고, 실행 중 끊기면 그 실행을 표시 |

## 조치 후보

원영이 고른 것만 합니다. 모두 별도 브랜치에서 하고, 실험에 쓴 커밋 `f1f5e0a`는 바꾸지 않습니다.

| 번호 | 대상 | 내용 | 크기 | 실험 결과에 미치는 영향 |
|---|---|---|---|---|
| A1 | 4a, 4b | 생성 프로그램을 bubblewrap 안에서 실행: 루트 파일 시스템 읽기 전용, `HOME`과 `/tmp`는 빈 임시 공간, 작업 폴더만 쓰기 가능, 네트워크 끊음(`--unshare-net`). bubblewrap이 없으면 실행하지 않고 `error`로 기록(조용히 격리 없이 돌지 않게). 노트북에는 이미 설치됨(0.6.1) | `generator.py` `run_program` 수정, 테스트 추가(네트워크 연결 실패, 홈 폴더 파일 읽기 실패, 작업 폴더 밖 쓰기 실패) | 없음. 입력을 만드는 방식은 같고, 막는 것은 프로그램이 원래 하면 안 되는 일 |
| A2 | 4c | 프로세스 그룹으로 실행하고 시간 초과 때 그룹 전체를 끝냄, 프로세스 수 제한. A1을 하면 bubblewrap의 `--unshare-pid`, `--die-with-parent`로 대부분 해결 | `generator.py` 몇 줄, 테스트 1개(손자 프로세스가 남지 않음) | 없음 |
| A3 | 7 | `run_one.sh`에서 대상 이름을 영문 소문자·숫자·`_`·`-`로 제한 | 몇 줄, 테스트 1개 | 없음 |
| A4 | 6(선택) | 결과를 밖에 공유할 때 절대 경로의 사용자 이름을 지우는 안내 또는 도구 | 문서 한 줄 또는 작은 도구 | 없음 |
