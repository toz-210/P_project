# 프로젝트 문서 안내

팀이 공유하는 규칙과 문서는 모두 이 저장소에 있습니다. 어떤 계정, 어떤 AI 도구(Claude Code, Codex 등)를 쓰든 같은 파일을 봅니다. main에 머지된 내용이 팀의 공식 기준입니다.

## 처음 시작할 때

1. 저장소를 clone합니다: `git clone https://github.com/toz-210/P_project.git`
2. 공용 git 훅을 켭니다(한 번만): `scripts/setup.sh`
3. GitHub에서 저장소 **Watch → All Activity**를 켜면 push와 PR 알림을 받습니다.
4. 작업을 시작하기 전에 `scripts/new_decisions.sh`로 팀원의 새 결정을 확인합니다. Claude Code는 세션을 시작할 때 자동으로 실행하고, Codex는 `AGENTS.md`의 지시에 따라 실행합니다.

## 규칙 파일

| 파일 | 내용 | 누가 읽나 |
|---|---|---|
| `AGENTS.md` | 프로젝트 목적, 구현 방법, 규칙, 결정 기록 방식, 계정 사용 원칙 | 모든 AI 도구(Codex는 직접, Claude Code는 `CLAUDE.md`를 거쳐) |
| `CLAUDE.md` | `AGENTS.md`를 불러오고 Claude Code 전용 내용만 추가 | Claude Code |
| `.github/pull_request_template.md` | PR 본문 양식("바뀐 결정" 칸 포함) | 사람, AI 모두 |

규칙을 바꿀 때는 `AGENTS.md`를 고칩니다.

## 문서

| 문서 | 내용 | 언제 고치나 |
|---|---|---|
| [STATUS.md](STATUS.md) | 현재 상황 인계 파일. 지금 하는 일, 다음 할 일, 최근 작업 기록 | 작업을 마칠 때마다(Claude Code, Cowork 등 어떤 도구든) |
| [decisions.md](decisions.md) | 결정 기록. 맨 위 변경 이력 표에 날짜·작성자·항목·변경 내용·이유 | 무언가를 정하거나 바꿀 때마다 |
| [design_llm_client.md](design_llm_client.md) | OpenAI 호출을 `claude -p`로 바꾼 설계와 구현 결과 | LLM 호출이나 기록 방식이 바뀔 때 |
| [design_base_fuzzer.md](design_base_fuzzer.md) | 기반 퍼저를 AFL 2.57b로 두는 이유(AFL++·CmpLog를 쓰지 않은 근거, 검토한 대안, AFL++ 이식에서 확인한 사실, 다시 검토할 조건) | 기반 퍼저 결정을 다시 검토할 때 |
| [design_context_escalation.md](design_context_escalation.md) | 방법 2(최소 문맥으로 시작해 실패하면 확장) 설계와 구현 | 방법 2 설계가 바뀔 때 |
| [design_input_independent.md](design_input_independent.md) | 방법 3(입력과 무관한 분기를 판별해 미루기) 설계와 구현 | 방법 3 설계가 바뀔 때 |
| [design_dictionary_stage.md](design_dictionary_stage.md) | 방법 1(slice 상수로 먼저 시도하는 사전 단계) 설계, 구현, 따로 실험하는 방법, 효과 상한 측정 | 방법 1 설계가 바뀔 때 |
| [design_lookahead.md](design_lookahead.md) | 방법 4(근처에서 이어질 검사까지 한 번에 넘기기)의 의도, 설계 초안, 효과 측정 방법 | 방법 4 설계가 바뀔 때 |
| [design_generator.md](design_generator.md) | 방법 5(입력 대신 입력 생성 프로그램 받기) 설계, 안전 장치, 2단계 계획 | 방법 5 설계가 바뀔 때 |
| [design_collaboration.md](design_collaboration.md) | 계정과 도구가 달라도 규칙과 문서를 공유하는 방식 | 공유 방식이 바뀔 때 |
| [code_guide.md](code_guide.md) | agent 코드 안내서: 전체 흐름, 용어, 파일별 역할, 방법 1~5가 끼어드는 곳, 설정값, 테스트, 도구 | 코드 구조나 방법이 바뀔 때 |
| [log_format.md](log_format.md) | `llm_calls.jsonl` 기록 형식 | 기록 필드가 바뀔 때 |
| [prompt_flow.md](prompt_flow.md) | 원본 HyLLfuzz의 프롬프트 흐름 | 원본 분석 내용이 늘어날 때 |
| [eval_tasks.md](eval_tasks.md) | 역할 분담(퍼저 안 / 퍼저 밖), 담당 간 인터페이스, 평가 도구 작업 목록과 기한 | 분담·인터페이스·기한이 바뀔 때 |
| [evaluation_metrics.md](evaluation_metrics.md) | 평가 지표의 정의와 근거(1순위 비용, 2순위 커버리지), 사전 판정 기준, 담당 간 인터페이스(로그 필드, 출력 폴더, 실행 명령), 실험 규모 | 지표·기준·인터페이스가 바뀔 때. 실험을 시작한 뒤에는 바꾸지 않음 |
| [experiment_machine.md](experiment_machine.md) | 실험 장비의 사양, 아직 확인하지 않은 것, 실험에서 통제할 것(코어 고정, 전원) | 장비나 실행 환경이 바뀔 때, 환경을 구성해 값을 확인했을 때 |
| [install.md](install.md) | 빈 Ubuntu 22.04에서 퍼저·대상 빌드, LLM 연결, 테스트, 5분 시험 실행까지 따라 하는 설치·실행 문서와 재현 확인 기록 | 빌드 절차나 실행 명령이 바뀔 때, 깨끗한 환경에서 따라 해 봤을 때 |
| [security_review.md](security_review.md) | 자체 취약점 점검: LLM 답 처리, 생성 프로그램 격리, 비밀값, 로그, 인자 검증, 장애 대응의 근거 코드·테스트·판정, 조치 후보, 실험 커밋과 제출 커밋의 구분 | 조치를 했을 때, LLM 답이나 외부 코드를 실행하는 부분이 바뀔 때 |
| [report_material.md](report_material.md) | 최종 보고서·발표의 재료(결과와 무관한 부분): 배점 항목별 사실·숫자·출처, 실패 결과 표, 결과가 들어갈 자리. 발표 자료나 대본이 아님 | 보고서·PPT를 직접 쓸 때, 결과가 나와 `[결과]` 자리를 채울 때 |
| [experiment_runbook.md](experiment_runbook.md) | 실험 노트북 운영 안내: 계정을 나눠 쓰는 방식, 실행 명령, 실행 후 확인, 지금까지 확인한 것, 막혔을 때, 반납 전에 할 일 | 실행 방법이나 진행 상황이 바뀔 때 |
| [incidents.md](incidents.md) | 실험 운영 기록과 사고: 실행 목록, `afl` 단독 실행의 정체 시점, 사고 2건, 원본 동작과 방법 3에서 발견한 것, 고쳐야 할 것, 운영 절차 | 실행을 돌렸을 때, 사고나 새 발견이 있을 때 |
| [ideas_wonyoung.md](ideas_wonyoung.md) | 원영이 기억해 두라고 한 아이디어와 그 뒤의 경과: 캐싱, 버퍼, taint, 목표 위치만 계측, 성공을 둘로 나눠 세기, 중간 발표에서 받은 질문 | 원영과 설계를 상의할 때. 구현 요청이 아님 |
| [related_work_coin_ctxfuzz.md](related_work_coin_ctxfuzz.md) | COIN(EMNLP 2026)과 CtxFuzz(ASE 2026)의 신빙성 검토, 결과 해석과 지표의 근거로 쓸 수 있는 점, 향후 과제로 언급할 점 | 지표나 결과의 근거를 댈 때. 구현 요청이 아님 |

새 문서를 만들면 이 표에 한 줄을 추가합니다.

## 확인 장치

| 장치 | 하는 일 |
|---|---|
| `.githooks/pre-push` | push 전에 결정 기록 갱신 여부를 확인. 바뀐 결정이 없으면 커밋 메시지에 `No-Decision-Change: <이유>`가 있어야 통과 |
| `.githooks/post-merge`, `.githooks/post-rewrite` | pull한 뒤(merge 방식, rebase 방식 모두) 새로 들어온 결정과 바뀐 공유 문서 목록을 터미널에 보여 줌 |
| `scripts/new_decisions.sh` | main에 있지만 내 브랜치에는 없는 결정과 바뀐 공유 문서(`AGENTS.md`, `CLAUDE.md`, `project_docs/`)를 보여 줌 |
| `.gitattributes` | 둘이 동시에 `decisions.md`에 줄을 추가해도 충돌 없이 양쪽 줄을 남김(로컬 merge, rebase, pull) |
| GitHub Actions `decision-log` | PR마다 pre-push와 같은 확인(훅을 안 켠 경우의 안전망) |
