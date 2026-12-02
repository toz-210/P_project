# 논의 및 결정 기록

AI 코딩 도구(Claude Code, Codex 등)와 논의하거나 팀에서 정한 내용을 공유하기 위해 정리한 문서입니다. 확정된 결정과 아직 정하지 않은 질문을 구분해 적습니다.

결정이 바뀌면 지우지 않고 아래 변경 이력에 한 줄을 추가합니다. 이전 내용은 `git log -p project_docs/decisions.md`로 볼 수 있습니다.

## 변경 이력

| 날짜 | 작성자 | 항목 | 변경 내용 | 이유 |
|---|---|---|---|---|
| 2026-12-02 | toz-210 | A. `result` 판정 | 미결 → **A3 확정**(원본 방식: AFL이 가져가면 `solved`, 600초 안에 안 가져가면 `unsolved`). 처음에는 A1(호출 직후 직접 검증)을 추천했음 | 원본과 판정 기준이 같고 추가 실행이 없음 |
| 2026-12-02 | toz-210 | B. `input_tokens` 정의 | 미결 → **B1 확정**(세 입력 토큰 값의 합) | 모델이 실제로 읽은 입력량을 비용으로 보기 위해. 원본 항목은 meta에 보관 |
| 2026-12-02 | toz-210 | `log_format.md` | "기록 직후 flush" → "결과 확정 직후 flush", `ts`는 호출이 끝난 시각 | A3 때문에 `solved`/`unsolved`가 몇 분 뒤에 정해짐 |
| 2026-12-02 | toz-210 | `claude -p` 교체 | 계획 → 설계 확정(`design_llm_client.md`), 구현 전 | A3, B1 반영 |
| 2026-12-02 | toz-210 | 기록·공유 방식 | 결정이 바뀌면 이 표에 추가하고, push 전에 Claude Code 훅이 이 파일 갱신 여부를 확인(바뀐 결정이 없으면 `No-Decision-Change:` 트레일러). PR 템플릿에 "바뀐 결정" 칸 추가 | 대화 기록은 사라지므로, 생각의 흐름을 저장소와 PR에 남기고 팀원이 PR 알림으로 바뀐 결정을 받아 보게 하려고 |
| 2026-12-02 | toz-210 | `claude -p` 교체 | 설계 확정 → **구현 완료**(실험 전). 단위 테스트 22개 통과, 단독 실제 호출 확인 | `design_llm_client.md` 9절 |
| 2026-12-02 | toz-210 | 늦은 수용 판정 | AFL이 결과 대기 시간(600초)을 넘겨 가져간 시드는 `unsolved`로 기록. 기준은 `master/queue` 파일의 수정 시각 | `Cond_Tracker`가 180초마다 돌아서, 파일 시각을 보지 않으면 600~780초 사이의 수용이 `solved`로 잘못 잡힘 |
| 2026-12-02 | toz-210 | 한도 초과 판별 | `api_error_status == 429`이거나 메시지에 rate limit, usage limit, 429, overloaded 등이 있으면 한도 초과 | 실제 한도 초과 출력은 재현하지 못함. 실험 중 실제 형식을 보고 다시 확인 |
| 2026-12-02 | toz-210 | 원본 `signal_handler` 버그 | 이번에는 고치지 않음(SIGINT 처리는 원본 그대로). SIGTERM 처리만 새로 추가 | 원본 동작 변경은 따로 논의하기로 함 |
| 2026-12-02 | toz-210 | 팀원 Claude Code 설정 공유 | 세션 시작 훅 추가(origin/main의 새 결정 알림), push 전 훅에 jq 확인 추가(없으면 push 차단), CLAUDE.md에 저장소 문서 ↔ Docs 사본 링크 표 추가 | 팀원도 Claude Code를 쓰므로, 같은 규칙으로 동작하고 서로의 최신 결정을 놓치지 않게 하기 위해. 팀원의 Claude가 Docs 위치를 알아야 함께 갱신할 수 있음 |
| 2026-12-02 | toz-210 | 계정 구성 | 퍼저 실험은 팀 Max 계정으로만 돌림(기준선과 Smart Fuzzer는 하나씩). 코딩은 각자 개인 계정(Claude Pro, OpenAI 등) | 실험 중 같은 계정을 코딩에 쓰면 사용 한도를 나눠 써서 `rate_limit`, `wait_sec` 측정이 섞임. 한도가 큰 Max를 실험에 씀. 계정 공유는 하지 않음 |
| 2026-12-02 | toz-210 | 공유 방식 (도구 무관) | 규칙을 `CLAUDE.md`에서 `AGENTS.md`로 옮김(`CLAUDE.md`는 불러오기만). push 확인을 Claude Code 훅에서 git 훅(`.githooks/pre-push`)과 GitHub Actions로 바꿈. 새 결정 알림은 `scripts/new_decisions.sh`와 `post-merge` 훅. 결정 기록에 작성자 열 추가 | 팀원이 OpenAI(Codex)로 코딩하므로, Claude Code 전용 장치로는 규칙과 확인이 적용되지 않음. git과 저장소 파일은 어떤 도구에서도 같음 |
| 2026-12-02 | toz-210 | Docs 사본 | 갱신 중단(A안). 기준 문서는 저장소 `project_docs/`만. Docs 사본에는 "최신은 GitHub" 안내만 남김 | Docs는 실험용 Max 계정 소유라, 개인 계정의 Claude나 팀원의 Codex가 고칠 수 없음. 두 곳을 맞추는 부담 없이 한 곳만 관리 |
| 2026-12-02 | toz-210 | 공유 알림 범위, 동시 수정 | 알림에 결정 줄과 함께 바뀐 공유 파일(`AGENTS.md`, `CLAUDE.md`, `project_docs/`) 목록 추가. rebase 방식 pull용 `post-rewrite` 훅 추가. `decisions.md`는 union merge(동시에 줄을 추가해도 양쪽 보존) | 설계 문서나 규칙만 바뀌면 AI가 몰랐음. `pull --rebase`는 post-merge를 부르지 않음. 결정 기록은 추가만 하는 표라 충돌 대신 양쪽을 남기면 됨 |
| 2026-12-02 | toz-210 | C. CmpLog 마련 | 미결 → **AFL++로 전환**. 기준선도 AFL++ 위에서 다시 측정(CmpLog 끔). 원본 HyLLfuzz(AFL 2.57b)는 참고용으로만 유지 | AFL 2.57b에는 CmpLog가 없음. 기준선만 AFL로 두면 차이가 우리 방법 때문인지 AFL++ 때문인지 구분 불가. 방법 1이 "CmpLog 켜기/끄기" 스위치가 됨 |
| 2026-12-02 | toz-210 | 방법 1의 단계 구성 | AFL++ CmpLog → (정체 시) 남은 roadblock만 slice해서 LLM. 중간에 slice 상수를 사전처럼 넣어 보는 단계는 **넣지 않음** | slice의 상수는 CmpLog가 실행 중 실제 비교 값으로 이미 잡음. CmpLog가 못 푸는 것(계산된 값, 체크섬, 여러 조건의 관계)은 사전으로도 못 풂. 같은 일을 두 번 하게 됨 |
| 2026-12-02 | toz-210 | 방법 3의 판별 방식 | **미결**. 후보: CmpLog 기록 사용(AFL++가 기록을 밖으로 내주지 않아 수정 필요) 또는 입력 바이트를 바꿔 실행해 분기 결과가 변하는지 보기 | 두 방식의 구현 부담과 정확도를 더 따져 보기로 함 |
| 2026-12-02 | toz-210 | 역할 분담 | toz-210: 퍼저 구현(방법 1~4, AFL++ 전환), 평가 지표 조사와 정의, 실험 실행. 정우: Team Atlanta(Atlantis) 자료와 AI 비용 절감 논문 조사, 실시간 웹 대시보드. 함께: 단계 인터페이스, 공유 파일 리뷰, 결과 해석 | 서로 다른 파일을 맡아 충돌 없이 병행. 대시보드는 퍼저 산출물을 읽기만 하므로 독립적 |
| 2026-12-02 | toz-210 | 대시보드 데이터 약속 | 대시보드는 `llm_calls.jsonl`(`log_format.md`)과 AFL++ `fuzzer_stats`, `plot_data`를 읽기만 함. 필드 추가는 결정으로 기록 후 구현 쪽에서 반영. 지표 정의는 `evaluation_metrics.md` 하나를 실험 분석과 대시보드가 같이 씀 | 화면과 실험 결과의 숫자가 어긋나지 않게 |
| 2026-12-02 | toz-210 | 조사 결과물 형식 | `project_docs/research/<주제>.md`에 출처 / 한 줄 요약 / 차용할 점 / 우리 프로젝트 적용 방법 / 그 자료가 쓴 평가 지표 | 양쪽 AI가 읽고 구현과 지표 정의에 바로 쓸 수 있게 |
| 2026-12-02 | toz-210 | C. CmpLog 마련 | AFL++ 전환 → **단계적 전환**으로 변경. AFL 2.57b로 시작해 퍼저와 무관한 방법 2, 4, 3을 먼저 구현. AFL++는 대상 하나로 agent 연결이 되는지 반나절 정도 확인한 뒤 전환 여부 결정. 전환하지 않으면 기준선은 원본 HyLLfuzz 그대로 | 처음부터 빌드·벤치마크·기준선 재측정을 다 하는 부담을 피하고 결과를 일찍 보기 위해. 방법 2~4의 코드는 퍼저와 무관해서 나중에 전환해도 버리는 작업이 없음 |
| 2026-12-02 | toz-210 | 방법 1의 단계 구성 | AFL 2.57b에서는 slice 상수를 사전처럼 넣어 보는 단계를 1단계로 **씀**(앞 결정에서 뺐던 것). AFL++로 전환하면 CmpLog로 대체 | 앞서 뺀 이유는 CmpLog와 같은 일을 두 번 하기 때문이었음. CmpLog가 없으면 중복이 아니고, LLM 전에 비용 없이 시도할 수 있는 단계가 됨 |
| 2026-12-02 | toz-210 | `AGENTS.md` 구현 방법 1, 3 문구 | 방법 1: "CmpLog로 먼저" → "비용이 없는 방법으로 먼저(AFL 2.57b는 slice 사전, AFL++는 CmpLog)". 방법 3: "CmpLog 기록으로 판별" → "판별 방법 미정" | 목표(싼 방법 먼저, 무관 분기 defer)는 그대로 두고 도구만 열어 두어, 전환 여부와 상관없이 규칙을 다시 고치지 않게. 팀 결정이라 정우 리뷰 후 머지 |
| 2026-12-02 | toz-210 | 역할 분담 | 2인 분담 → **toz-210 혼자 진행**(구현, 평가 지표, 실험, 조사, 대시보드 모두). 공유 장치(`AGENTS.md`, git 훅, 알림, GitHub Actions)는 그대로 유지 | 계정과 AI 도구가 달라 조율 부담이 컸음. 장치는 혼자일 때도 방해되지 않고, 결정 기록은 보고서·발표 때 근거가 되며, 나중에 누가 합류해도 바로 쓸 수 있음 |
| 2026-12-02 | toz-210 | 작업 인계 파일 | `project_docs/STATUS.md`를 두고, 어떤 도구든 작업 시작 때 읽고 끝날 때 갱신. `CLAUDE.md`가 불러와서 Claude Code는 자동으로 읽음. Cowork에는 폴더 지침으로 같은 규칙을 줌 | Claude Code와 Claude for Mac(Cowork)은 대화와 memory가 공유되지 않음. 둘 다 접근하는 건 로컬 프로젝트 폴더뿐이라, 상황을 파일로 두어야 이어서 작업할 수 있음 |
| 2026-12-02 | toz-210 | 역할 분담 | toz-210 혼자 진행 → **2인 분담(퍼저 안 / 퍼저 밖)**. A(원영): `hyllfuzz/`(방법 1~4, 기반 퍼저, Linux 실행). B(정우): `eval/`, `dashboard/`(로그 검증, 비용 계산, 커버리지 측정, 통계·그래프, 실험 실행기, 대시보드). 상대 폴더는 수정하지 않음. 정우 합의 전이며, 정우 리뷰 후 머지 | 효율과 책임 분담. 이전 분담(방법별로 나눔)은 `task.py`의 같은 함수를 둘이 고쳐야 해서 조율 부담이 컸음. 안과 밖은 파일로만 연결되어 계정과 AI 도구가 달라도 충돌이 없고, 한쪽이 늦어도 다른 쪽이 멈추지 않음 |
| 2026-12-02 | toz-210 | 담당 간 인터페이스 | `llm_calls.jsonl`(`log_format.md`), AFL의 `queue/`·`fuzzer_stats`·`plot_data`, 예시 데이터 `eval/fixtures/`로 고정. 인터페이스 변경은 이 표에 기록하고 상대 담당의 PR 승인 후 머지. 작업 목록·완료 기준·기한은 `eval_tasks.md` | 인터페이스만 고정하면 각자 따로 개발하고 테스트할 수 있음. B는 예시 데이터로 A의 구현을 기다리지 않고 시작 |
| 2026-12-02 | toz-210 | 중간 평가(12/7) 전 범위 | 평가에서 보여 줄 것만 먼저: A는 방법 2 구현과 Linux 실행 1회(장비 확보 시), B는 발표 PPT와 대시보드 1차 화면. B1(로그 검증), B2(비용 계산)는 12/8로 미룸 | 남은 기간이 4일이라 분담을 정착시키는 일보다 평가 준비가 우선 |
| 2026-12-02 | toz-210 | 평가 지표와 인터페이스 | 미결 → **제안**(`evaluation_metrics.md`, 정우 합의 전). 중심 지표는 API 환산 비용(1순위)과 gcovr 분기 커버리지(2순위), 핵심 그래프는 비용-커버리지 곡선. 사전 판정 기준은 비용 30% 이상 절감과 커버리지 95% 이상 유지. roadblock 해결 판정은 A3 유지, gcovr는 최종 커버리지 측정에만 사용. 로그에 `cache_write_tokens`, `cache_read_tokens`, `context_level` 추가 예정. 출력 폴더 구조, `run_meta.json`, `scripts/run_one.sh` 인자 정의. 본 실험 규모는 대상 1개 × 6시간 × 5회 | 대시보드와 실험 분석이 같은 정의를 쓰게 하고, 결과를 보고 기준을 고르는 일을 막기 위해. 평가 설계 보고서 초안을 저장소의 기존 결정과 맞춤. A3은 HyLLfuzz 논문의 판정 방식(퍼저가 새 커버리지로 받아들이면 해결)과 같음. 비용 계산식이 입력 종류마다 단가가 달라 내역 필드가 필요 |
| 2026-12-02 | toz-210 | 분담·지표·인터페이스의 확정 방식 | 위 네 줄(역할 분담, 담당 간 인터페이스, 중간 평가 전 범위, 평가 지표와 인터페이스)을 제안 → **확정**. 정우의 사전 동의 없이 toz-210이 확정함. **이 이후의 변경**(`AGENTS.md`의 역할 분담, `eval_tasks.md`, `evaluation_metrics.md`, `log_format.md`, `eval/fixtures/`)은 상대 담당의 동의(PR 승인)를 받아야 함 | 처음 정하는 기준이고 중간 평가(12/7)까지 4일이라, 합의를 기다리면 B가 시작할 수 없음. 기준이 한 번 정해진 뒤에는 한쪽이 혼자 바꾸면 다른 쪽의 코드가 깨지므로 동의가 필요 |
| 2026-12-02 | toz-210 | 로그 필드 추가 | `evaluation_metrics.md` 10.1절의 예정 → **구현**. `llm_calls.jsonl` 끝에 `cache_write_tokens`, `cache_read_tokens`(usage의 캐시 쓰기·읽기 토큰), `context_level`(방법 2의 문맥 레벨, 꺼져 있으면 `null`) 추가. 기존 필드는 그대로. 새 필드는 항상 표 끝에 추가 | C1 계산식이 입력 종류마다 단가가 달라 합계(`input_tokens`)만으로는 계산할 수 없음. 끝에만 추가하면 기존 필드를 읽는 코드가 깨지지 않음. 인터페이스 변경이지만 확정된 기준(10.1절)을 구현한 것이라 정우의 승인 없이 머지 |
| 2026-12-02 | toz-210 | 예시 데이터 | `eval/fixtures/results/jq/smart/01/` 제공(10.2절 구조, `llm_calls.jsonl` 12줄에 solved·unsolved·error·skip·defer 포함, AFL 2.57b 형식의 `fuzzer_stats`·`plot_data`, queue 10개, `run_meta.json`, `queue_times.tsv`). `queue_times.tsv`는 탭 구분에 머리글 `name`, `mtime`. 기대 비용 0.027426달러를 README에 적음 | B가 A의 실행을 기다리지 않고 B1~B3를 개발·검증하게 하기 위해. `queue_times.tsv`의 열 이름은 10.2절에 없어서 여기서 정함(B5가 만들 파일이므로 B가 바꾸려면 PR로 제안). `eval_tasks.md`의 "A가 처음 한 번 제공"에 해당해 정우의 승인 없이 머지 |
| 2026-12-02 | toz-210 | C. CmpLog 마련 | 단계적 전환(AFL 2.57b로 시작, AFL++는 확인 후 결정) → **AFL++로 전환 확정**. 비교군 셋을 모두 같은 AFL++ 빌드 위에서 돌림. `hyllfuzz`는 CmpLog 끔, `smart`는 CmpLog 켬, `afl`은 AFL++ CmpLog 단독. 원본 HyLLfuzz(AFL 2.57b)는 보조 실험과 참고용. 방법 2, 3, 4는 퍼저와 무관하므로 전환 전에 먼저 구현 | 평가 설계(비교군 통일, 방법 1 = CmpLog)의 전제. 기준선만 AFL로 두면 차이의 원인을 구분할 수 없고, 제안서도 기반 퍼저를 AFL++로 적었음 |
| 2026-12-02 | toz-210 | 방법 1의 단계 구성 | AFL 2.57b에서 slice 상수 사전 단계를 씀 → **쓰지 않음**. 방법 1은 AFL++ CmpLog | AFL++로 확정되어 사전 단계는 CmpLog와 같은 일을 두 번 하게 됨(앞선 결정의 이유와 같음) |
| 2026-12-02 | toz-210 | `evaluation_metrics.md`, `eval_tasks.md`의 기반 퍼저 | "세 비교군이 같으면 됨(현재 AFL 2.57b)" → **AFL++ 고정**. `fuzzer_stats`, `plot_data`의 형식 기준도 AFL++. `eval/fixtures/`의 두 파일은 AFL++ 형식으로 교체 예정. 보조 실험(HyLLfuzz+AFL 대 HyLLfuzz+AFL++) 추가 | 위 결정을 평가 문서에 반영. 이 문서를 처음 쓸 때 이전의 단계적 전환 결정을 따랐던 것을 바로잡음. B가 아직 작업을 시작하기 전이라 사전 동의 없이 반영하고 B에게 알림 |
| 2026-12-02 | toz-210 | C. CmpLog 마련 / 기반 퍼저 | AFL++ 확정(PR #10) → **AFL 2.57b로 고정(최종)**. 비교군 셋 모두 이 저장소의 AFL 2.57b, CmpLog 쓰지 않음. AFL++ 전환 구현(PR #11)은 머지하지 않고 닫음(브랜치 `feat/aflpp-base-fuzzer`는 참고용으로 남김). 근거는 `design_base_fuzzer.md` | 기준선을 원본 HyLLfuzz 그대로 두어 "같은 퍼저에서 LLM 호출만 줄였다"는 비교가 가장 깔끔함. AFL++에서는 CmpLog가 정체를 줄여 비용 절감과 커버리지 차이에 CmpLog 효과가 섞임(`afl`이 `hyllfuzz`보다 높게 나올 수도 있음). CmpLog는 roadblock별 단계가 아니라 항상 도는 기능이라 방법 1의 정의와도 덜 맞음. AFL++ 실제 동작이 미확인이고 이식에서 확인할 항목이 많아(`last_find`, 10분 sync, `src` 번호 방식 등) 중간 평가 일정에 부담 |
| 2026-12-02 | toz-210 | 방법 1의 단계 구성 | CmpLog → **slice 상수 사전 단계를 씀**(AFL++ 결정 이전의 방식으로 돌아감) | 기반 퍼저가 AFL 2.57b라 CmpLog가 없음. 사전 단계는 LLM에 보낼 그 roadblock의 slice에서 상수를 뽑아 먼저 넣어 보므로 roadblock별 단계로 구현됨 |
| 2026-12-02 | toz-210 | `AGENTS.md`, `evaluation_metrics.md`, `eval_tasks.md`의 기반 퍼저 | PR #10의 AFL++ 문구를 되돌리고 AFL 2.57b로 고정. `AGENTS.md`에 "기반 퍼저" 절(AFL 2.57b 고정, 다시 바꿀 때의 절차)을 둠. `evaluation_metrics.md`의 `run_meta.json`에서 `cmplog` 필드와 보조 실험(AFL 대 AFL++)을 뺌. 기준 문서 변경이라 정우의 PR 승인 후 머지 | 위 결정을 기준 문서에 반영. 근거를 한 문서에 모아, 기반 퍼저를 다시 논의할 때 같은 검토를 반복하지 않게 하기 위해 |
| 2026-12-02 | toz-210 | 실행 명령 구현 | `scripts/run_one.sh`와 `scripts/targets/jq.env` 추가. `afl`은 `run.py --no_agent`, `hyllfuzz`는 원본 agent, `smart`는 `--methods`(기본 전부). `run_id`는 `<target>-<fuzzer>-<out_dir 마지막 이름>`이며 agent에 `--run_id`로 넘겨 로그와 `run_meta.json`이 같은 값을 씀. 방법은 `SMART_METHODS` 환경변수로 agent에 전달(방법 구현 전까지는 읽지 않음). 종료 코드는 인자 오류 2, 시간 전 중단 1 | `evaluation_metrics.md` 10.4절. 기존 agent는 출력 폴더 이름(`01`)을 `run_id`로 써서 10.3절의 `jq-smart-01`과 맞지 않았음. 세 비교군을 같은 launcher로 띄워야 종료 방식과 조건이 같아짐 |
| 2026-12-03 | toz-210 | 역할 분담 | 퍼저 안(A, 원영: 방법 1~4, 기반 퍼저, Linux 실행)과 퍼저 밖(B, 정우: 평가 도구, 대시보드) 분담을 **정우와 합의**. 평가 설계 보고서 7절의 방법별 분담(B가 ②, ④) 대신 저장소의 분담을 씀 | 2026-12-02에 원영이 먼저 정한 분담을 정우가 확인함. 방법별로 나누면 같은 `task.py` 흐름을 둘이 고쳐야 해서 충돌이 잦음 |
| 2026-12-03 | toz-210 | 사전 판정 기준 | "비용(C1) 30% 이상 절감, 커버리지(P1) 95% 이상 유지"를 **정우와 합의해 확정**(`evaluation_metrics.md` 6절 그대로) | 보고서에서 95%는 예시, 30%는 없던 숫자였음. 실험 전에 확정해야 결과를 보고 기준을 고르지 않게 됨 |
| 2026-12-03 | toz-210 | 승인 없이 머지한 PR | PR #7~#10, #12를 정우의 승인 없이 머지한 것을 정우가 사후에 받아들임. 이후 기준 문서·인터페이스 변경은 원래 규칙대로 상대 승인 후 머지 | 처음 정하는 기준과 되돌림이었음 |
| 2026-12-03 | toz-210 | 방법 2 설계 결정 4개 | 모두 추천안으로 확정: (1) 레벨 표 0 = window 3·선언 없음·300토큰, 1 = 원본, 2 = window 20·3000토큰. (2) 결과를 기다리는 roadblock은 다시 고르지 않음. (3) 문구는 그대로 두고 slice 크기만 바꾸는 것은 "원본 프롬프트 변경 금지"에 해당하지 않음. (4) 방법 2가 켜지면 원본의 조건 제거 규칙 대신 roadblock당 5회 상한(단, slice를 하나도 못 만든 회차는 원본대로 제거) | `design_context_escalation.md` 3~8절. 원본 제거 규칙을 두면 형식 오류 두 번에 roadblock이 사라져 확장이 의미 없음. 결과는 수 분 뒤에 나오므로 그 사이 재선택은 결과를 보기 전에 비용을 씀 |
| 2026-12-03 | toz-210 | 방법 2 구현 | `agent/roadblock_state.py` 추가. `SMART_METHODS`에 `m2`가 있으면 켜짐. 환경 오류(타임아웃, 한도 초과, CLI 오류, 빈 응답)는 세지 않고 60초 동안 새 호출을 쉼. 실행 종료 때 `unsolved`가 된 호출은 세지 않음. 로그 형식 변경 없음 | 환경 오류를 세면 한도 초과가 몰릴 때 멀쩡한 roadblock이 skip됨. 꺼졌을 때 원본과 같게 해 기준선이 바뀌지 않게 함 |
| 2026-12-03 | toz-210 | 방법 3 판별 방식 | 미정 → **시드의 무작위 바이트 1~8개를 바꾼 변형 최대 8개를 AutoTrace 빌드로 실행**. 조건에 닿은 변형이 2개 이상이고 모두 시드와 같은 분기를 타면 입력과 무관으로 보고 `defer`(roadblock당 한 번 판별, 한 줄 기록). 판단 보류(시드가 조건에 닿지 않음, 닿은 변형이 2개 미만)는 그대로 호출. 미룬 roadblock은 다른 후보가 없을 때만 고름 | AFL 2.57b라 CmpLog 기록은 쓸 수 없음. 잘못 미루면 커버리지를 잃고 잘못 부르면 원본과 같은 비용이라, 애매하면 부르는 쪽을 택함. 판별 비용은 CPU라 LLM 비용에 들어가지 않음 |
| 2026-12-03 | toz-210 | 방법 구현 순서 | 3 → 1 → 4. 중간 평가 전에 실험을 앞당기기 위해 구현을 당김 | 3은 로그 형식 변경이 없음, 1은 `decision` 값 추가로 정우 승인 필요, 4는 프롬프트 문구 변경 허락과 로그·호출 수 정의 합의가 필요 |
| 2026-12-03 | toz-210 | 방법 1 설계 | roadblock당 한 번, 첫 LLM 호출 전에 원본 slice에서 상수(문자열·문자·정수, 분기 줄 먼저, 0·1 제외) 최대 16개를 뽑아 후보 최대 32개를 만들고 AutoTrace 빌드로 실행. 덮이지 않은 분기를 타는 후보가 있으면 agent queue에 넣고 LLM을 부르지 않음, 없으면 같은 회차에 LLM 호출. 텍스트 시드는 같은 종류의 토큰을 바꾸고, 바이너리 시드는 첫 바이트가 맞는 곳에 덮어씀 | CmpLog가 없어 상수의 위치를 모르므로 시드의 구조로 추측함. 후보를 직접 실행해 확인하므로 효과 없는 후보는 AFL 큐에 넣지 않고, 결과를 600초 기다리지 않음. 효과는 불확실하나 실패 비용이 CPU뿐이라 가볍게 구현하고 상한 측정(`dict_upper_bound.py`)으로 비중을 정함 |
| 2026-12-03 | toz-210 | `llm_calls.jsonl`의 `decision` | `dict` 추가(필드는 그대로). 토큰·시간 0, `model`·`context_level` null, `result`는 `call`과 같은 기준. **인터페이스 변경이라 정우 승인 후 머지** | 방법 1이 LLM 없이 푼 roadblock을 세기 위해. C1~C4는 `call`만 세므로 그대로이고, P3는 `solved` 줄 기준이라 `dict`도 자동으로 들어감 |
| 2026-12-03 | toz-210 | `scripts/run_one.sh`의 `SAVE_LLM_IO` | `SAVE_LLM_IO=1`이면 `run.py --save_llm_io`로 프롬프트와 응답을 `<out>/agent/llm_io/`에 저장. 인자와 기본 동작은 그대로 | 방법 1의 효과 상한을 기준선 실행에서 재기 위해 |

## 2026-12-02

### 저장소 구성 (완료)

- 팀 저장소: `toz-210/P_project`
  - 태그 `baseline-original`: 원본 HyLLfuzz 커밋(`2f78457`)입니다. 기준선 실험은 이 태그로 재현합니다.
  - `main`: 기본 브랜치입니다. 원본에서 시작해 PR이 머지된 결과가 쌓입니다.
  - PR #1 (`feat/claude-sonnet` → `main`, 머지됨): 문서, LLM 입출력 저장 옵션, `.gitignore`
  - `feat/llm-client`: `claude -p` 교체 작업 브랜치입니다(`main`에서 분기).
- 원본 대비 변경은 커밋을 나눠서 기록합니다(라이선스 고지는 원본 그대로 유지).
- `.gitignore`: 실험 출력(`out/`, `llm_io/`, `llm_calls.jsonl`), agent 임시 파일, 인증 파일(`.env`, `*.key` 등), Python 캐시를 제외합니다.

### 조사 결과

- **퍼저는 Google AFL 2.57b입니다(AFL++ 아님).**
  - 근거: `hyllfuzz/config.h`의 `#define VERSION "2.57b"`, `docs/ChangeLog` 첫 항목, `README.md`의 google/AFL 표기
  - **CmpLog는 AFL++에만 있는 기능이고, 이 저장소에는 없습니다.** 따라서 구현 방법 1(CmpLog 우선 시도)과 3(CmpLog 기록으로 입력 무관 분기 판별)은 지금 퍼저로는 할 수 없습니다. 아래 미결 질문 C를 참고하세요.
- **agent와 퍼저는 파일로만 연결됩니다. 퍼저 소스는 수정하지 않았습니다.**
  - agent → AFL: `<out>/agent/queue/id:NNNNNN,<조건>,<분기>`에 입력을 씁니다. AFL의 `-M` 병렬 동기화(`sync_fuzzers`)가 이 폴더를 훑어, 새 커버리지를 내는 입력만 `master/queue/`에 `sync:agent,src:NNNNNN`으로 가져옵니다.
  - AFL → agent: agent는 `master/queue/`의 새 시드와 `master/fuzzer_stats`의 `last_path`(정체 판단)만 읽습니다.
- 원본 프롬프트 흐름의 자세한 내용은 `prompt_flow.md`에 있습니다.

### 확정된 결정

- 프로젝트 목적, 구현할 방법 4가지, 지켜야 할 규칙은 루트의 `CLAUDE.md`에 적었습니다.
- LLM 호출 기록 형식은 `log_format.md`를 따릅니다.
  - `prompt_lines`는 프롬프트에 실제로 포함된 슬라이스 코드의 줄 수입니다. 현재는 `sliced_code_lines`와 같은 값입니다.
- `--save_llm_io` 옵션(기본값 꺼짐)으로 호출마다 프롬프트, 응답, 메타데이터를 저장합니다. 원본 동작에 주는 영향은 solver stats CSV의 열 하나와 info 로그 한 줄뿐입니다.

- **A3:** `llm_calls.jsonl`의 `result`는 원본 방식으로 판정합니다. 시드 저장 뒤 AFL이 `master/queue`로 가져가면 `solved`, 600초 안에 가져가지 않으면 `unsolved`, 호출 실패는 `error`입니다.
- **B1:** `input_tokens`는 `input_tokens + cache_creation_input_tokens + cache_read_input_tokens`입니다.

### 완료: OpenAI 호출을 `claude -p`로 교체 (구현 완료, 실험 전)

자세한 설계는 `design_llm_client.md`에 있습니다. 요약:

- 호출 함수를 `agent/llm_client.py`로 분리합니다. 퍼저 없이 단독으로 실행하고 테스트할 수 있게 합니다.
- 실행 옵션은 `claude -p --output-format json --model sonnet --system-prompt <원본 SYSTEM_PROMPT> --tools "" --safe-mode --strict-mcp-config --disable-slash-commands --no-session-persistence`입니다.
  - 호출마다 빈 임시 폴더에서 실행하고, user 프롬프트는 stdin으로 넘깁니다.
  - `--bare`는 API 키 인증만 받으므로 쓰지 않습니다.
- 반환값은 응답 본문, usage 항목 전체, 소요 시간입니다. 실패는 empty / json_parse / timeout / rate_limit / cli_error로 분류하고, 어떤 경우에도 퍼저를 멈추지 않습니다.
- 모델명(`sonnet`), 타임아웃(300초), 한도 초과 뒤 쿨다운(60초)은 `globals.py`에서 관리합니다.
- 기존 `save_llm_io`와 메타데이터 수집 코드를 그대로 쓰고, `llm_calls.jsonl`에도 한 줄씩 기록합니다. 금액은 저장하지 않습니다.
- 프롬프트 내용(`SYSTEM_PROMPT`, `prepare_prompt`)과 응답 파싱 및 시드 저장 코드는 바꾸지 않습니다.
- 실패 상황(빈 응답, JSON 파싱 실패, 타임아웃, 한도 초과, 비정상 종료)을 가짜 출력으로 재현하는 단위 테스트를 추가합니다.

확인된 제약:

- **`claude -p`에는 temperature, top_p, max_tokens 옵션이 없습니다.** 원본은 temperature 0.5, top_p 1.0, max_tokens 4095였는데, 교체하면 이 설정들을 맞출 수 없습니다. 기준선과 Smart Fuzzer가 같은 호출 함수를 쓰므로 두 퍼저 사이의 비교는 공정하지만, 원본 논문 수치와 직접 비교할 때는 이 차이를 밝혀야 합니다.

## 미결 질문

A(`result` 판정)와 B(`input_tokens` 정의)는 2026-12-02에 확정되어 위 "확정된 결정"과 변경 이력으로 옮겼습니다.

C(CmpLog 마련)는 2026-12-02에 AFL++ 전환으로 정했다가, 같은 날 **단계적 전환**(AFL 2.57b로 시작, AFL++는 가능성 확인 후 결정)으로 바꿨습니다(변경 이력 참고).

이후 AFL++ 확정(PR #10)을 거쳐, 최종적으로 **AFL 2.57b로 고정하고 CmpLog를 쓰지 않기로** 했습니다(2026-12-02). 근거는 `design_base_fuzzer.md`에 있습니다.

### D. 방법 3: 입력과 무관한 분기를 어떻게 판별할까

- 후보 1, CmpLog 기록: `AGENTS.md`의 원래 계획입니다. AFL++의 CmpLog 기록은 퍼저 내부에서만 쓰여서, 꺼내려면 AFL++를 고쳐야 합니다.
- 후보 2, 입력 바꿔 보기: roadblock에 닿는 입력 몇 개의 바이트를 바꿔 실행하고, 분기 결과가 한 번도 바뀌지 않으면 입력과 무관하다고 봅니다. 지금의 추적 도구로 할 수 있고 LLM 비용이 없습니다. 이 방식을 고르면 `AGENTS.md`의 방법 3 설명도 바꿔야 합니다.

### E. 대시보드 비용 표시

토큰과 호출 횟수만 보여 줄지, API 공개 단가로 계산한 추정 비용도 함께 보여 줄지 정해야 합니다(구독 계정이라 호출당 실제 요금은 없음).
