# 예시 데이터 (fixtures)

B의 스크립트와 대시보드를 실제 실행 없이 개발하고 테스트하기 위한 손으로 만든 예시입니다. A가 처음 한 번 제공했습니다(`project_docs/eval_tasks.md`). 실제 실행 결과가 아닙니다.

- 폴더 구조: `project_docs/evaluation_metrics.md` 10.2절 (`results/<target>/<fuzzer>/<rep>/`)
- 로그 형식: `project_docs/log_format.md` (필드 17개, 2026-12-02 기준)
- `fuzzer_stats`, `plot_data`, queue 파일 이름: 기반 퍼저 **AFL++ 4.40c**(`hyllfuzz/aflpp/build.sh`가 고정한 버전)가 쓰는 형식 그대로. AFL++ 소스(`src/afl-fuzz-stats.c`, `src/afl-fuzz-bitmap.c`)에서 확인함. 실제 실행 출력으로 다시 확인할 예정

## `results/jq/smart/01/`

`smart` 퍼저로 jq를 2시간(7200초) 돌렸다고 가정한 실행입니다. 시작 시각은 `2026-12-02T12:00:00+09:00`(epoch `1796180400`)입니다. `run_meta.json`의 `methods`는 방법 2(문맥 확장)와 3(defer)이 켜진 구성이고, 방법 1이 꺼져 있으므로 `cmplog`는 `false`입니다.

| 파일 | 내용 |
|---|---|
| `run_meta.json` | 10.3절 형식(`base_fuzzer: "AFL++ 4.40c"`, `cmplog` 포함) |
| `queue_times.tsv` | `master/queue/` 파일 이름과 수정 시각(epoch 초). 탭 구분, 첫 줄은 머리글 `name`, `mtime` |
| `master/queue/` | 10개: 시드 2(`id:N,time:0,execs:0,orig:<이름>`), AFL++가 찾은 것 6(`id:N,src:M,time:<ms>,execs:<n>,op:...`), agent에서 가져온 것 2(`id:N,sync:agent,src:<agent 시드 번호>,+cov`, `time:` 없음) |
| `master/fuzzer_stats` | 실행이 끝난 시점의 값. AFL++ 항목 이름(`last_find`, `corpus_count`, `corpus_found`, `corpus_imported`, `saved_crashes`, `edges_found` 등). `afl_version`은 `++4.40c` |
| `master/plot_data` | 10줄, 15열. **첫 열 `relative_time`은 시작 후 지난 초**(epoch가 아님. 시각은 `fuzzer_stats`의 `start_time`을 더해 구함). 머리글의 `map_size` 열에는 AFL++ 그대로 비트맵 커버리지(`1.45%`처럼 `%` 포함)가 들어 있음 |
| `agent/llm_calls.jsonl` | 12줄: 호출 10(solved 2, unsolved 4, error 4), defer 1, skip 1 |

git은 파일 수정 시각을 보존하지 않으므로, queue 파일의 시각은 `queue_times.tsv`에서 읽어야 합니다(10.2절이 이 파일을 두는 이유와 같음). AFL++ 이름의 `time:`은 agent에서 가져온 항목에는 없으므로 시각 계산에 쓰지 않습니다.

### 시나리오 (roadblock별)

| roadblock | 일어난 일 |
|---|---|
| `src/jv_parse.c:412` | 레벨 0에서 한 번에 해결. agent 시드 0이 1985초에 `id:000006,sync:agent,src:000000`으로 들어옴 |
| `src/jv_print.c:201` | 레벨 0 unsolved → 레벨 1에서 해결. agent 시드 3이 3010초에 `id:000008,sync:agent,src:000003`으로 들어옴 |
| `src/jv_parse.c:530` | 레벨 0 unsolved → 타임아웃(세지 않음) → 레벨 1 형식 오류 → 한도 초과(세지 않음) → 레벨 2에서 60초 대기 후 unsolved → 형식 오류 → unsolved. 센 시도 5회에 해결이 없어 4501.6초에 `skip`(`repeated_fail`) |
| `src/main.c:88` | 입력과 무관한 분기로 판단해 `defer`(`input_independent`) |

일부러 넣은 경우:

- 줄 순서와 `ts` 순서가 다름. `solved`/`unsolved`는 결과가 정해진 뒤(최대 600초 + 감시 주기 180초 뒤)에 쓰이기 때문입니다. 분석할 때는 `ts`로 정렬합니다.
- 토큰이 0인 `error`(타임아웃, 한도 초과)와 토큰이 있는 `error`(응답은 왔지만 형식 오류)가 모두 있음. 둘 다 호출 수와 비용에 포함합니다.
- `wait_sec`가 0이 아닌 호출 1개(한도 초과 뒤 60초 대기).
- `new_edges`는 모두 `0`. 현재 구현은 이 값을 채우지 않으므로 실제 로그와 같게 두었습니다.

### 손으로 계산한 기대값 (B2 `cost.py` 확인용)

`decision: call`인 10줄의 합계입니다. 계산식과 단가는 `evaluation_metrics.md` 3절(Sonnet 5.5, 2026-12-02 기준)을 따릅니다.

| 항목 | 값 |
|---|---|
| 호출 수 (C3) | 10 |
| `input_tokens` 합계 | 23,270 |
| 캐시 미적용 입력 | 1,210 |
| 캐시 쓰기 | 4,100 |
| 캐시 읽기 | 17,960 |
| 출력 | 1,296 |
| API 환산 비용 (C1) | (2.00 × 1,210 + 2.50 × 4,100 + 0.10 × 17,960 + 10.00 × 1,296) ÷ 1,000,000 = **0.027426달러** |
| 해결한 roadblock 수 (P3) | 2 (`src/jv_parse.c:412`, `src/jv_print.c:201`) |
| 해결한 roadblock 1개당 비용 (C6) | 0.013713달러 |

`eval/fixtures/`는 담당 간 인터페이스입니다. 내용을 바꾸거나 경우를 추가할 때는 `AGENTS.md`의 "역할 분담과 담당 폴더" 규칙대로 `decisions.md`에 기록하고 상대 담당의 PR 승인을 받습니다.
