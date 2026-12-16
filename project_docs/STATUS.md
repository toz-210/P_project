# 현재 상황 (작업 인계 파일)

이 파일은 **어떤 도구로 작업하든(Claude Code, Claude for Mac의 Cowork, 일반 채팅) 같은 상황을 이어 가기 위한 인계 파일**입니다.

- 작업을 시작할 때: 이 파일과 `AGENTS.md`를 먼저 읽습니다.
- 작업을 마칠 때: 아래 "지금 하고 있는 일", "다음 할 일", "최근 작업 기록"을 갱신합니다. 결정은 `project_docs/decisions.md`에 따로 기록합니다.
- 이 파일은 "지금 어디까지 왔나"를 적는 곳이고, 결정의 근거는 `decisions.md`, 규칙은 `AGENTS.md`에 있습니다.

마지막 갱신: 2026-12-16, Codex (B) — PR #42 병합 후 main 제출 문서 정리

이전 갱신: 2026-12-16, Codex (B) — integration/submission 제출본 일원화

이전 갱신: 2026-12-16, Codex (B) — 제출 브랜치 통합 및 33건 재현

이전 갱신: 2026-12-16, Codex (B) — B6 최종 비교 33건 검증

이전 갱신: 2026-12-15, Codex (B) — 33건 검증 및 제출 자료 정리

이전 갱신: 2026-12-15, Codex (B) — P1 인계 검증 및 jq 잠정 결과

이전 갱신: 2026-12-14, Codex (B) — 최종 시연 화면과 공개용 MuJS 자료 정리

이전 갱신: 2026-12-14, Codex (B) — MuJS 인계 사본과 시연 화면 검증

이전 갱신: 2026-12-14, Codex (B) — Smart Fuzzer 명칭 정리와 배포 전 회귀 검증

이전 갱신: 2026-12-14, Codex (B) — 최종 사전 점검과 제출용 표 검증

이전 갱신: 2026-12-13, Codex (B) — 대시보드 한·영 전환 및 화면 검증

이전 갱신: 2026-12-13, Codex (B) — 최종 P1 입력 검증과 실시간 대시보드 모의 회귀 검증

이전 갱신: 2026-12-13, Codex (B) — 종료 실험 사본 검증. A의 최신 진행 상황은 PR #39의 STATUS.md 참고

이전 갱신: 2026-12-05, Claude Code — 기준선 6시간 실행(`hyllfuzz/pre02`) 기록, 코드 수정은 12/8 시험 이후 재개

이전 갱신: 2026-12-15 22:45, Claude Code — jq `smart` 5회와 P1 완료, 빠른 확인 값 기록

## 한 줄 요약

Smart Fuzzer 최종 제출 브랜치는 **`main`**입니다. [PR #42](https://github.com/toz-210/P_project/pull/42) 병합본 `31bc2de`에 M5 격리, 평가 도구와 대시보드가 포함됐습니다. [공식 비교 33건](../eval/reports/final_b6/README.md)은 [실험 당시 커밋](../eval/reports/submission/tables/final_run_manifest.csv)에서 얻은 결과입니다.

담당은 둘로 나눕니다(2026-12-02 확정, 2026-12-03 정우 합의. 이후 변경은 상대 담당의 동의 필요). A(원영)는 퍼저 안(`hyllfuzz/`), B(정우)는 퍼저 밖(`eval/`, `dashboard/`)이고, 규칙은 `AGENTS.md`의 "역할 분담과 담당 폴더", 작업 목록은 `project_docs/eval_tasks.md`에 있습니다.

## 지금 하고 있는 일

- [설치·시연](../docs/APPENDIX_A.md)과 [검증 범위](../docs/RELEASE.md)를 제출 코드 기준으로 정리했습니다. M5는 실행 전에 bubblewrap 동작을 확인합니다.
- B6는 [세 대상 승인 파일](../eval/final_reviewed_commits.json)과 종료 지연 허용 2초를 적용합니다. calc는 그룹당 1회 사례입니다.

### 이전 진행 상황 (당시 기준)

HyLLfuzz를 기준선으로, LLM 호출 비용(1순위)을 줄이고 분기 커버리지(2순위)를 유지하는 Smart Fuzzer를 개발 중입니다. LLM 호출을 `claude -p`(Sonnet)로 바꾸고 모든 호출을 기록하는 작업, 방법 2(최소 문맥에서 확장, 5회 상한), 방법 3(입력과 무관한 분기 미루기)까지 끝났고, 방법 1(사전 단계)도 머지했습니다. 방법 4는 "근처에서 이어질 검사까지 한 번에 넘기기"로 다시 정의해 구현했습니다. **방법 1~4가 모두 구현**되었고, 원영의 제안으로 방법 5(입력 대신 생성 프로그램 받기)를 추가했습니다. 다음은 Linux 실제 실행(측정 포함)입니다. **기반 퍼저는 원본과 같은 AFL 2.57b로 고정**했고 CmpLog는 쓰지 않습니다(근거: `project_docs/design_base_fuzzer.md`). **2026-12-07(월)이 중간 평가**이며, 그 전까지는 평가에서 보여 줄 것을 우선합니다.

- PR #42 병합 전에는 `integration/submission`을 제출 기준으로, `release/final-submission`을 백업과 비교용으로 사용했습니다.

- 제출용 release/final-submission을 별도 작업트리에서 통합했습니다. [최종 검증](../docs/RELEASE.md)과 [부록 A](../docs/APPENDIX_A.md)를 우선 확인합니다. 아래 팀별 기록은 작성 시점의 상황입니다.

- B6 최종 비교 33건을 검증했습니다. [결과와 재현 명령](../eval/reports/final_b6/README.md)을 사용합니다.

- **B** 최신 [제출 결과](../eval/reports/submission/README.md)는 33건입니다. 아래 31건과 jq 잠정치는 이전 기록입니다.
- **B** 종료 사본 31건과 최종 P1을 대조했습니다. [보고서](../eval/reports/20261215/README.md)에서 MuJS 공식 비교, jq 잠정 비교, calc 단일 사례를 구분합니다.
- **B** `dashboard/docs/20261214/`에 시연 화면과 공개용 집계 자료를 정리했습니다.
- **B** `fix/eval-final-demo`에서 시간 초과와 단일 입력을 처리하고, 종료 사본 25건의 비용 및 대시보드 표시를 검증했습니다.

- **B (12/14 화면 검증)** `fix/eval-submission-check`에서 B1~B6 통합본과 Smart Fuzzer 대시보드의 한·영 표시를 확인했습니다.

- **B (12/14)** `6be3d85`의 별도 작업트리에서 PR #39~#41, 종료 사본 24건, 합성 회차와 제출용 산출물을 점검했습니다. 사용 순서는 `eval/README.md`에 있습니다.

- **B (12/13 화면 정비)** `f617313`에서 분리한 `feat/dashboard-ko`에 한국어 기본 화면과 영어 전환을 적용했습니다. 평가 지표와 실험 파일은 유지했습니다.

- **B (12/13 후속)** 별도 `fix/eval-final-readiness`에서 종료 사본 24건의 최종 큐 목록을 확인했습니다. 실제 P1 측정은 하지 않았으며 시간별 P1·P2·E1과 최종 판정은 보류합니다.

- **B (12/13)** 종료 실행 24건을 별도 로컬 worktree에서 확인했습니다. 본 실험 21건과 후보 3건을 구분하고 오프라인 60개 표본은 분리했습니다. 아래 A 기록은 이 브랜치의 이전 인계 내용입니다.

- **12/15 오전 기준 노트북**: calc `hyllfuzz` 01(02:27)·`smart` 01(06:27) 모두 `exit=0`. 지금 calc `afl` 01(10:27 종료). 실험에는 문제 없음
- **결정(12/15 오전, `decisions.md`): jq `smart`를 다시 5회로**. 오전에 3회로 줄였다가(10:27 tmux 정지, 시작됐던 두 실행은 `m5_04_aborted`·`m5_05_aborted`로 보관) P1이 12분 만에 끝나 되돌림. calc `smart` 데모가 끝난 뒤(14:32) `m5_04` → `m5_05`(22:35쯤 끝), 그 뒤 두 실행의 P1. 정우에게 다시 알릴 것
- **P1 측정 완료**(10:31~10:43, 노트북 tmux `p1`, `~/p1_run.sh`, 정우 `fix/eval-final-demo` `a78874b`를 `~/eval_final`에 꺼내 씀, `--final-only`, 시간 초과 10초): 31개 모두 `complete`, 시간 초과 0. 결과는 각 실행 옆 `-coverage` 폴더. 빠른 확인: MuJS `smart` 평균 3,597 / 기준선 3,242 / `afl` 2,595(분모 6,090, 기준선 대비 111.0%), jq 1,755.7 / 1,753.8 / 1,744.2(분모 7,934, 100.1%, `smart` 3회 기준), calc 6,487 / 6,681 / 5,956(분모 26,794, 97.1%, 1회). 공식 값은 정우 B6
- **데모 녹화 완료**: calc `smart` `demo_01`(10:32:40~14:32:41, 공식 결과 아님, 사전에 지정). 영상 `~/Desktop/fuzzer_data/demo_recording/demo_01/demo_01_timelapse_120x.mp4`(2분, 120배속, 앞 40초 빈 화면 잘라 냄), 원본 `.mkv` 4시간 1분. 최종: 경로 6,374, bitmap 19.94%, 호출 127, C1 1.92달러, 크래시 92(SIGSEGV 60, SIGABRT 32). 약 100~180분 정체 동안 호출이 쌓였고 180분에 LLM 입력으로 정체를 뚫음. 맥 쪽 데모 설정(OBS WebSocket·프로필, 데모 Chrome, 서버, 복사, `caffeinate`)은 모두 원래대로, `fuzz_demo` 프로필은 휴지통
- **jq `smart` 5회와 P1 끝(12/15 22:33, 모두 `exit=0`, 노트북 비어 있음)**. 빠른 확인(`run_summary.py`, 공식 값은 정우 B6): C1 평균 3.17달러 / 기준선 5.87달러(−46.0%, p = 0.008), 호출 185 / 406.6, 경로 1,010.6 / 955, bitmap 5.65% 같음. P1 평균 1,755.4 / 기준선 1,753.8 / `afl` 1,744.2(분모 7,934, 기준선 대비 100.09%). 크래시 0. 크기 상한으로 버린 입력 114~217개(입력 단위)
- **노트북 지금(12/15 14:33~)**: tmux `jq45`가 jq `smart` `m5_04`(14:33~18:33) → `m5_05`(~22:35) → 두 실행의 P1을 자동 실행. 진행은 `~/main.log`. 노트북은 유선 이더넷이라 맥 핫스팟과 무관
  - **17:25 확인(172분, 읽기만)**: 모두 정상. 프로세스 셋(`run_one.sh`, `afl-fuzz`, agent) 살아 있음. 경로 956 / bitmap 5.65%(01~03회차 같은 시점 901~1,029 / 5.63~5.65%). 호출 114건 모두 `success`, `wait_sec` 0(01~03회차 같은 시점 110~129). `sync:agent` 43 / `+cov` 6, 크기 상한 버림 71, 오류·`/tmp/gen_*` 0, 크래시·hang 0
  - `main.log`의 `jq_smart_m5_04 exit=143`(10:28)은 오전에 멈춘 실행(지금 `m5_04_aborted`). 지금 `m5_04`는 14:33에 같은 이름으로 새로 시작한 것이라 혼동하지 말 것
  - `llm_calls.jsonl`이 49줄뿐인 것은 판정 뒤에 쓰는 원래 동작. 호출 수는 `agent/llm_io/call_*_meta.json`(114개)으로 볼 것
- **오늘 밤(22:35 이후) 할 일**: (1) jq 5회 최종 C1·P1 (2) calc 크래시 분류: 공식 3개(기준선 167, `smart` 118, `afl` **229**, 앞서 적은 113은 잘못)와 데모 92를 `/subjects/calc-ori`에서 gdb로 실행해 스택 위치로 묶고 논문 버그 #174(`value.c`)·#175(재귀 스택 넘침)·#176(`zmath.c` memset)과 대조. 다른 위치가 나오면 최신 calc에서 재현 확인(우리 calc는 논문 실험과 같은 v2.16.0.0) (3) 데모 P1(회차 간 차이를 공식 지표로 보이려고, 참고값) (4) calc 전체 판단 정리. 공식 실험 중에는 노트북에서 돌리지 않기로 해서 미룸
- ~~데모 녹화 실패~~ → 해결: 새벽 무인 녹화는 실패(`incidents.md` 사고 4)했고, 대신 노트북 calc `smart` `demo_01`(10:32~14:32)을 맥에서 실시간 녹화해 완료(위 "데모 녹화 완료"). 맥 데모 설정은 모두 정리됨
- **calc 1회 비교 분석**(`incidents.md` 5-11절, `report_material.md`): `smart` C1 −2%, 경로 −2.5%. 비용은 calc 기준선 호출이 86번뿐이라 줄일 것이 없었음. 커버리지 차이는 기준선이 207분에 고른 분기 하나(`qmath.c:1434`)를 60바이트 LLM 입력으로 넘은 계보(자손 433개)에서 나옴. `smart`는 그 분기를 고르지 않음(분기 선택은 같은 코드, 시도 수만 적음). 210분까지는 `smart`가 경로·비용 모두 앞섬. 같은 분기를 방법 5 형식으로 다시 물으면 5/5 넘을 만한 입력(개인 계정 20회 예비 확인)
  - 확인 완료(11:34): 1434줄을 방법 5 형식으로 물은 답의 입력 320/320이 실제로 두 번째 블록 할당(`qmath.c` 1438줄)을 지남(`incidents.md` 5-11절)
- **크기 상한(2,048바이트)의 실제 손해**: 입력이 전부 버려진 호출이 MuJS 4회 11번(비용 2.7%), jq 3회 5번(1.1%). 노린 분기는 대부분 기준선도 못 넘은 극단적 크기 한계라 판정에 영향 없다고 봄
- **jq `smart` 빠른 확인(01~03)**: C1 평균 3.12달러(기준선 5회 평균 5.87, 약 −47%), 경로 평균 1,015(기준선 955), bitmap 5.65% 같음. 공식 값은 정우 도구
- **정우 대시보드 최신(`origin/fix/eval-final-demo`, `a78874b`, 12/14 저녁) 평가**: 원영 요청 목록은 사실상 모두 반영. 실시간 호출·비용(`llm_io` meta, "잠정값"), 가로축 선택(자동/30분/1·2·4시간/사용자 지정), 폴더 경로로 실행 이름, edge 추정치(bitmap × 65,536), `+cov` 호출·입력과 입력 1개당 비용, 크래시 개수·시각·미리보기, 발표용 `presentation.csv`와 내부용 `report.csv` 분리, B6 그림 13~15, P1 옵션 문서화, 토큰 0 시간 초과(300초 확인 시에만 인정)와 단일 입력 호출 연결. roadblock 지표는 개요에서 빠지고 분석 탭의 접힌 "고급 분석"에만 남음. 정우 값: MuJS C1 평균 기준선 4.08달러, M5 1.46달러, 절감 64.18%(시간 초과 보정 64.23%)
  - 남은 것: (1) 아래 커밋 결정을 정우에게 알림(한 문장 전달함) (2) MuJS 05회차 종료 증빙은 묶음 `logs/main.log`의 `exit=0` (3) 실시간 화면은 합성 데이터로만 확인됨, 실제 진행 중 실행으로 한 번 확인 필요 (4) 정우 브랜치 둘 다 main 머지 전 (5) 보고서 캡처 중 calc 2장은 합성 시연
- **결정(12/15, `decisions.md`)**: 비교군 사이 실험 커밋 차이(`afl` `4a91fb7`·`2ad51b2`, jq 기준선 `9c8e3e8`, MuJS 기준선 `3e539c4`, `smart` `f1f5e0a`·`750b861`)를 비교 가능으로 봄. AFL·`llm_client.py`·빌드는 그대로이고 바뀐 agent 코드는 모두 방법이 켜졌을 때만 동작(코드 대조, 재실행 확인은 아님). 정우 B6의 "조건부" 표시를 공식 비교로 바꾸게 함
- **방법 1~4 코드는 남김**(원영 판단 요청에 대한 의견, 결정 기록 없음): 실패 결과 재현용이고 꺼지면 원본 경로. 제출 전 삭제는 실험 코드와 제출 코드를 달라지게 함. 필요하면 README·`code_guide.md`에 "본 실험은 방법 5만" 한 줄
- **기록 추가(`report_material.md`)**: "오프라인 확인의 자격"(60문제 비교는 설계 선택용 예비 실험, 호출 1번의 성과만 말할 수 있음), "맥에서만 한 확인"(팀 Max 채팅에 없는 확인 목록), "12/12 방향 전환의 경위"(호출 보류 검토 → 1,436건 분석 → 방법 5). Max 쪽에는 `origin/feat/m5-size-cap`의 이 절들을 읽게 하면 됨

- **12/14 기준 진행(노트북, tmux `main`, `750b861`)**: MuJS `smart` m5 02~05 완료(모두 `exit=0`, 10:27), jq `smart` 01 완료(14:27). 지금 jq 02 → 03 → calc `hyllfuzz`(22:27~) → calc `smart`(**12/15 02:27~06:27**) → calc `afl` → jq 04 → 05(**12/15 18:27쯤 끝**). 재시작 tmux는 Max 쪽에서 띄운 것으로 순서가 처음 계획과 다름(`main.log`에 `--- restart with 750b861` 두 줄, 18:08 것은 PATH 실수로 실패한 `m5_02_noclaude`)
  - MuJS `smart` 5회 빠른 확인(`run_summary.py`, 공식 값은 정우 도구): 경로 평균 3,840(기준선 3,473), bitmap 9.37%(기준선 7.79~9.09%), 호출 98(기준선 302), C1 1.46달러(기준선 4.08). P1은 아직
  - 크기 상한으로 버린 생성 입력: 02~05회차 101 / 66 / 124 / 61개(입력 단위). 64MiB(파일 크기 제한) 출력도 있음
  - 정우에게 보낸 묶음: 다운로드 폴더 `to_jeongwoo_mujs_m5.zip`(원본은 `~/Desktop/fuzzer_data/to_jeongwoo_mujs_m5/`). 5회 원본, 제외 실행 2개(`m5_02_noclaude`, `m5_03_aborted`), `main.log`, tmux 명령, 커밋 차이, `solved_check.py`·`run_summary.py`·`llm_input_outcome.py`, 문서, README
- **정우 대시보드 점검(12/14, 브랜치 `fix/eval-submission-check` `d99de1b`, 맥에서만 띄움)**: `afl`·`hyllfuzz`·`smart` 모두 불러옴. 문제 두 가지를 정우에게 전달할 것
  - 기준선 비용이 통째로 빠짐: 토큰 0인 시간 초과 호출(모델 `sonnet`, 기준선 전체 11건)을 "모델 섞임"으로 보고 실행 전체 C1을 무효 처리. 결정(12/14, 원영): 호출 수에는 넣고 비용은 기록된 0, 실행은 유효, 중앙값 대입 민감도 병기(`decisions.md`). 정우에게 알리고 도구 수정 요청
  - MuJS 05회차 반입 집계가 빔: 입력을 하나만 만든 호출은 meta에 `agent_seed_id`만 있고 `agent_seed_ids`가 없음(`prompt.py`의 의도된 동작). 정우 도구가 목록이 없으면 실행 전체 집계를 포기함
  - 실시간성: 커버리지(`plot_data`)는 5초 안에 반영되지만 호출 수·토큰·비용은 `llm_calls.jsonl`이 판정 뒤에 쓰여 10~30분 늦음(jq 02회차 61분: 실제 호출 13, 기록 2). 호출 직후 생기는 `llm_io/call_*_meta.json`으로 표시해 달라고 요청
- **정우에게 보낼 요청 목록(원영이 보냄)**: 실시간 호출·비용(`llm_io`), 가로축을 실행 시간으로 지정, 진행 중 실행의 이름을 폴더 경로에서, 실시간 edge 수(bitmap % × 65,536)와 `+cov` 반입 수, 크래시 수·시각·입력 표시, 보여 줄 지표와 뺄 지표(아래 결정), 비교 결과는 B6 표·그래프로, P1 측정 옵션, `afl` P1, 위 두 문제. 기한: 화면 수정은 calc `smart` 녹화(12/15 02:27) 전, 두 문제는 MuJS 분석 전
- **결정(12/14, `decisions.md` 3줄)**: 대시보드에는 C1~C5, edge 수, `+cov` 반입 수, 반입 1개당 비용, 크래시만. roadblock 단위 지표(P3·P4·P5·C6, roadblock당 호출 수, 로그 기준 해결/미해결)는 대시보드·발표·보고서 모두에서 빼되 측정과 원자료는 그대로. 기준선 비교는 발표 자료(B6 결과)로. P3 큐 재계산 제안은 거둠
  - 이유: 로그의 `solved`는 목표를 뚫었는지가 아니라 AFL이 새 커버리지로 받아들였는지를 셈(원본 HyLLfuzz와 논문도 같음, 논문은 "해결"을 정의하지 않음). 이 지표들은 12/2에 방법 1~4를 roadblock 단위로 보고 논문과 맞추려고 둔 것인데, 방법 5만 남은 12/12 이후에 다시 따지지 않았음
- **데모 계획**: 4시간 타임랩스는 공식 calc `smart` 실행(12/15 02:27~06:27)을 맥에서 녹화(대시보드는 맥, 노트북은 읽기 전용 복사만). 준비물은 `~/Desktop/fuzzer_data/dashboard_live/`(`sync_live.sh`는 돌고 있는 실행을 따라 10초마다 복사, calc 전용 화면은 결과 폴더 하나만 보는 서버). 지금은 모두 꺼져 있고 원영이 말하면 켬. 실험이 끝난 뒤 노트북에서 calc `smart` 30분 데모를 따로 찍음(`demo_01`, 공식 결과 아님)
- **P1 측정 계획**: 12/15 18:30 이후 노트북에서 원영이 직접 시작. MuJS 1회를 먼저 재서 시간 확인 → 나머지(기준선·`smart`·`afl`, 약 33개)를 tmux에서 차례로. 옵션 `--interval-sec 600`, 시간 초과 10초(기본값 0은 입력마다 `gcovr`이라 1회 몇 시간). 추정 1회 10~20분, 전체 6~8시간(재 본 적 없음)

- **A: 본 실험 다시 시작**(노트북, **12/13 18:08:42**, tmux `main`, 커밋 **`750b861`**(`feat/m5-size-cap`)): MuJS `smart` m5 **02~05** → jq `smart` m5 5회 → calc `hyllfuzz`·`smart`·`afl` 각 1회(12개, 48시간). 끝나는 시각: MuJS 12/14 10:09쯤, jq 12/15 06:09쯤, calc **12/15 18:09쯤**. 진행은 `~/main.log`(재시작 줄 `--- restart with 750b861`)
  - **사고(`incidents.md` 5-10절)**: 2회차(`m5_02`)에서 65,645바이트 생성 입력 하나에 AFL이 결정적 변형 단계로 갇혀 끝까지 142분간 새 경로 0, 그동안 호출 216건. 경로 2,594 / bitmap 7.96%(1회차 3,814 / 9.64%). 원영이 17:46에 tmux를 멈춤(3회차는 5분)
  - 조치: 생성 입력 상한 `MAX_GEN_INPUT_BYTES` = 2,048바이트, 넘으면 버리고 `agent/oversize_dropped.jsonl`에 기록(PR #41, `decisions.md`). 노트북을 이 브랜치로 바꾸고 테스트 179개 통과 확인 뒤 2회차부터 다시 실행
  - 1회차(`m5_01`, `f1f5e0a`)는 생성 입력 최대 662바이트라 상한에 걸리는 입력이 없어 그대로 씀. 다른 커밋이라는 점은 밝힘. 사고 실행은 `m5_02_oversize`, 중단 실행은 `m5_03_aborted`로 보관(공식 비교 제외). 정우에게는 다운로드 폴더 `to_jeongwoo_m5_02.zip`으로 보냄(사고 설명 포함)
  - 다시 시작한 2회차의 1시간 확인(19:10쯤): `oversize_dropped.jsonl` 줄 수, agent 입력 최대 크기 ≤ 2,048, 새 경로가 계속 나오는지
  - 아래는 1회차 첫 1시간 확인(커밋 `f1f5e0a`)
  - **1회차 1시간 확인(10:50, 실행 69분)**: 모두 정상, 계속 진행

    | 항목 | 결과 |
    |---|---|
    | 생성 프로그램 저장 | `agent/generators/` 9개(호출 9건과 같음) |
    | 호출당 입력 수 | 9건에 agent 큐 241개(17~32개, 평균 26.8). 32개보다 적은 것은 중복 제거 |
    | 호출 간격 | 앞 호출이 끝난 뒤 다음 시작까지 최소 31.9초, 30초 미만 0건 |
    | 호출당 토큰 | 입력 평균 2,910(1,494~4,223), 출력 평균 696(257~1,279). 오프라인 확인(약 3,300 / 1,600)보다 적음. 생각 과정 0~812, 0인 호출 3건. 호출 1번 C1 약 0.014달러(오프라인 0.0235, 기준선 0.0109) |
    | 경로·bitmap(69분) | 경로 2,150, bitmap **7.79%**. 기준선 5회의 같은 시점: 경로 2,041~2,381(평균 2,209), bitmap 6.51~7.00%. 경로는 범위 안, bitmap은 5회 모두보다 높음(기준선이 4시간에 닿은 최솟값) |
    | LLM 호출 오류·한도 초과 | 0건(`finish_reason` 9건 모두 `success`, `wait_sec` 0) |
    | 생성 프로그램 실행 오류 | 0건(시간 초과, 비정상 종료, 프로그램 없음 모두 0, `run_one.log` 기준) |
    | 남은 파일·프로세스 | `/tmp/gen_*` 0개, 생성 프로그램 프로세스 없음. 실행 뒤 새로 생긴 파일은 agent의 원래 임시 파일(`SLICED_CODE.c`, `TRACE_*.dump`)과 `claude` CLI 파일뿐 |
    | `sync:agent` / `+cov` | 48 / 24. 판정 기록 8건 모두 `solved` |
  - 한계: 1회차 첫 1시간이라 호출 9건뿐. 오프라인보다 출력이 적은 이유는 확인하지 않음(오프라인은 시스템 프롬프트가 두 번 들어간 형식이었고, 문제가 다름)
- **jq 기준선 본 실험 5회 완료**(`results/jq/hyllfuzz/01`~`05`, 12/12 12:42 ~ 12/13 08:42, 모두 `exit=0`)

  | 회 | 경로 | bitmap | `sync:agent` | `+cov` | 크래시 |
  |---|---|---|---|---|---|
  | 01 | 964 | 5.65% | 7 | 3 | 0 |
  | 02 | 987 | 5.65% | 6 | 2 | 0 |
  | 03 | 887 | 5.64% | 14 | 4 | 0 |
  | 04 | 975 | 5.65% | 9 | 4 | 0 |
  | 05 | 962 | 5.65% | 12 | 4 | 0 |

  `afl` 단독 5회(경로 882~998 평균 950, bitmap 5.62~5.63%)와 경로는 겹치고(평균 955), bitmap만 0.02~0.03%p 높음. jq에서는 여전히 LLM 효과가 작음
- **오늘 준비(12/13 오전)**: 노트북 `git pull`(`f1f5e0a`), bubblewrap 0.6.1, gcov 빌드(MuJS `branch_covered` 0일 때 분모 6,090, jq), calc 세 벌과 `calc.autotrace`(50661/50661), calc 크래시 입력 seed-1·2·4 모두 `exit=139`, calc AFL 5분(`results/calc/afl/t00`: 초당 2,921회, 경로 1,176, hang 10, 크래시 0). jq gcov의 링크 오류와 calc 확인 명령의 `timeout`은 `experiment_machine.md` 2-1절. calc 대상 추가는 `decisions.md`에 기록할 것(재현 확인 통과)
- **커밋 구분**: MuJS `smart` 1회차는 `f1f5e0a`, 12/13 18:08부터의 나머지 본 실험 전부는 `750b861`(`feat/m5-size-cap`, `f1f5e0a` + 크기 상한). 실험이 끝날 때까지(12/15 18시쯤) 노트북에서는 `git pull`·브랜치 변경을 하지 않음. 격리 조치(PR #40)는 실험 뒤(`security_review.md` 첫 절)
- **자체 취약점 점검 조치 구현, 노트북 확인 대기**(`security_review.md`, PR #40, 브랜치 `fix/generator-sandbox`): A1 bubblewrap 격리, A2 프로세스 그룹 종료·수 제한, A3 대상 이름 제한, A4 문서. 맥 테스트 통과. 실험이 끝난 뒤(12/15 14시 이후) 노트북에서 브랜치를 바꿔 테스트와 `sandbox_equivalence.py --queue`를 돌리고 결과를 `security_review.md`에 적음
- **설치·실행 문서 초안**(`project_docs/install.md`): 빈 Ubuntu 22.04에서 jq `afl`·`smart` 5분까지. 깨끗한 환경에서 따라 해 보는 것은 실험이 끝난 뒤
- **평가 기준: 정우와 확정(12/13, 정우 동의, `decisions.md`)**. `evaluation_metrics.md`의 정의와 판정 기준은 바꾸지 않음. calc는 크래시 사례 연구로 별도 정리. 정우는 `m5_01`을 받으면 평가 도구 호환성, 비용 계산, 다중 입력 반입 집계를 먼저 확인
  - **최종 판정**은 사전에 정한 두 기준만: C1 30% 이상 절감, P1(gcovr 분기 커버리지) 기준선의 95% 이상(`evaluation_metrics.md` 6절)
  - **캐시 쓰기 토큰**: 문서의 계산식 그대로 포함(캐시 쓰기 2.50달러). 기준선과 `smart` 모두 캐시를 켠 같은 상태로 실행했으므로 그대로 비교. `run_summary.py`의 C1'(일반 입력 단가)은 참고용
  - **P3(해결한 roadblock 수), C6(해결 1개당 비용)**: 정의 유지. 표에 주석: "`smart`(방법 5)는 호출 1번이 입력을 여러 개(최대 32) 넣고, 그중 하나라도 600초 안에 새 커버리지로 반입되면 해결로 판정"
  - **`+cov`**: 호출 단위(반입된 입력이 하나라도 있는 호출 수)와 입력 단위(`sync:agent,...,+cov` 큐 항목 수)를 구분해 적음
  - **보조 자료로만**: `bitmap_cvg`, "특정 bitmap 도달까지의 토큰"(`incidents.md` 5-8절 표 형식). 판정에 쓰지 않음
  - **한계로 밝힐 것**: `solved`에는 목표 분기를 뚫지 않은 우연한 성공(다른 곳의 새 커버리지)이 섞여 있음. 기준선 논문도 구분하지 않음(12/12 논문 확인). 정확한 성공의 비율은 `llm_input_outcome.py`로 따로 잴 수 있음
- **정우에게 보낼 원자료 묶음**(맥 `~/Desktop/fuzzer_data/to_jeongwoo/to_jeongwoo.zip`, 약 22MB, 원영이 보냄. 원본 폴더는 같은 곳의 `bundle_src/`): `results_1212.tar.gz`(MuJS 기준선·`afl` 5회씩, jq `afl` 5회와 기준선 01회, `smart` 후보 3개), `jq_hyllfuzz_01-05.tar.gz`(jq 기준선 5회 전부), `m5_offline_eval.tar.gz`(방법 5 오프라인 확인 원자료), `mujs_smart_m5_01.tar.gz`(MuJS `smart` 1회차), `logs/`(노트북 `main.log`, `afl_main.log`, `afl_mujs.log`), `tools/solved_check.py`, `README.txt`
  - **12/13 15:41 전에 만든 묶음의 jq 기준선 01회차는 큐 파일 시각이 틀림**(다시 묶을 때 `cp -R`이 시각을 보존하지 않아 965개가 실험 시간 밖). 지금 파일은 원래 시각. 예전 zip을 보냈다면 새 zip으로 다시 보내야 함
  - 맥의 실험 파일은 `~/Desktop/fuzzer_data/`에만 둠(`results_1212.tar.gz`, `m5_offline_eval/`, `mujs_export/`, `to_jeongwoo/`)
- **정우의 인터페이스 점검 9개(12/13 저녁), 답장 초안 전달, 정우 답 대기**. 실험과 원본 데이터는 그대로
  - **2번 `solved` 기록 지연(실제 문제)**: agent가 큐를 한 바퀴 분석하는 데 8~17분 걸리고, 바퀴가 끝날 때마다 600초 지난 호출을 `unsolved`로 마감(`task.Cond_Tracker.run`의 `expire_pending`)해서, 600초 안에 반입됐어도 agent가 읽기 전에 실패로 기록됨. `m5_01`은 139분에 시작한 마지막 바퀴가 끝나지 않음. 600초 안 반입 대 로그 `solved`: MuJS 기준선 50/2, 51/2, 68/46, 50/8, 61/18, jq 기준선 4/2, 5/0, 6/1, 9/1, 4/0, `m5_01` 61/9. 퍼저 동작(반입, 조건 보상)은 정상이고 로그의 `result`만 틀림. 영향은 P3·C6뿐, C1·P1은 무관
  - 제안: P3 정의는 유지하고 해결 여부를 큐에서 계산(호출의 `agent_seed_id(s)`가 호출 `end_time` 뒤 600초 안에 `sync:agent`로 들어왔으면 해결, 두 비교군 같게). 계산 방법 변경이라 정우가 동의하면 `decisions.md`에 기록. 코드 수정은 실험 뒤 별도 브랜치
  - 나머지 제안: (1) 모델 `sonnet` 11건은 모두 300초 시간 초과(응답 없음). 실행을 빼지 않고 기록 토큰 그대로, 중앙값 대입 민감도 병기 (3) `orig:`은 t=0, 큐 mtime 사용 (4) t = mtime − `start_ts`, t ≤ `duration_sec` + 1 포함, 해당 항목 없음 (5) 종료 기록은 묶음 `logs/`, 모두 `exit=0`, 실제 14400~14401초 (6) 실행 커밋이 달라도 AFL·대상 빌드·시드·대상 설정 동일(노트북 해시와 빌드 시각 확인, 재빌드 없음), [0, 14400] 고정 창 (7) gcov 11.4.0, gcovr 5.0, MuJS 1.3.5 `0df0707`, jq `a8f27cc`, calc v2.16.0.0, 타임아웃은 정우가 하나로 정함 (8) `install.md`는 이미 `--methods m5` (9) 캐시는 사전 고정 환산 비용으로 한계에 명시
- **결과가 나오면 바로 볼 것**(`tools/run_summary.py`, A의 빠른 확인용. 공식 값은 정우의 도구). MuJS는 12/14 06시 이후 맥에서:
  ```bash
  mkdir -p ~/Desktop/fuzzer_data/results_1212 && tar -xzf ~/Desktop/fuzzer_data/results_1212.tar.gz -C ~/Desktop/fuzzer_data/results_1212   # 기준선(한 번만)
  rsync -a wonyo@100.79.183.103:P_project/results/mujs/smart/ ~/Desktop/fuzzer_data/results_main/mujs/smart/
  python3 hyllfuzz/agent/tools/run_summary.py --at 60,120,240 ~/Desktop/fuzzer_data/results_1212/mujs/hyllfuzz/0? ~/Desktop/fuzzer_data/results_main/mujs/smart/m5_0?
  ```
  맥에서 확인한 값이 `incidents.md` 5-8절과 같음(경로, 호출, 토큰, `+cov`, p = 0.008)
- **PR**: #39(`feat/fast-branch-check` → main, 본 실험 코드와 기록 전부, 설명을 12/13에 갱신, 정우 리뷰 대기), #40(격리 조치, #39 위, Draft, 노트북 확인 뒤 해제)
- **보고서·발표 재료**(`project_docs/report_material.md`): 배점 항목별 사실·숫자·출처, 실패 결과 표, `[결과]` 자리. 발표 자료나 대본이 아님(중간 평가 감점 사유)
- **최종 평가(12/17 발표, 제출 12/16)** 배점: 문제 정의·보완 15, 설계·구현 35, 검증·분석 30, 발표·수행 20. 새로 챙길 것
  - 설계·구현의 "자체 취약점 점검(입력 검증, 비밀값 관리 등) 수행과 조치": 우리 쪽 후보는 LLM이 쓴 생성 프로그램의 격리 실행(시간·메모리 제한, 네트워크는 안 막음), LLM 답 파싱(`ast.literal_eval`), 비밀값(실험 계정 로그인 정보가 저장소에 없는지), 로그에 남는 내용. 점검 결과와 조치를 문서로 남겨야 함
  - 설계·구현의 "클린 환경에서 설치·실행 재현, 설계·사용 문서": `experiment_machine.md` 2-1절과 `STATUS.md` 실행 명령을 바탕으로 처음부터 따라 할 수 있는 설치·실행 문서 필요
  - 실패 결과도 반드시 제시(방법 1~4의 결과가 여기에 해당)
  - 시연 영상 5분 내외가 제출물에 포함

- **A ↔ B: 정우에게 보낼 것 정리**(12/12 밤, 메시지는 원영이 보냄)
  - 결과 압축본: 맥 `~/Desktop/fuzzer_data/results_1212.tar.gz`(8.6MB). 끝난 실행 19개: jq `afl` 01~05, jq `hyllfuzz` 01, MuJS `afl` 01~05, MuJS `hyllfuzz` 01~05, MuJS `smart` `c_m2`·`c_m2old`·`c_m3`. jq 기준선 02~05는 12/13 오전에 따로 묶음
  - 정우가 지금 병행할 것: 이 데이터로 B2(비용)·B6(통계·그래프)·B3(대시보드) 미리 돌리기. 정우의 도구는 원격 브랜치 `feat/eval-dashboard`, `feat/eval-coverage`, `feat/eval-runner`, `feat/eval-stats`에 있고 main 머지 전
  - **gcov 빌드는 원영이 함**: 노트북에 MuJS·jq gcov 빌드와 정우의 `coverage.py`에 필요한 `bwrap`이 모두 없음(12/12 확인). P1(gcovr 분기 커버리지) 없이는 95% 기준을 판정 못 함. 실험에 영향이 없도록 12/13 jq 기준선과 `smart` 사이에 빌드(아래 실행 명령 2-1). 경로는 `/subjects/mujs-gcovr`, `/subjects/jq-gcovr`라고 정우에게 알림
  - `smart` 결과 전에 정할 것: 캐시 쓰기 단가와 방법 5의 반입 수 세는 법은 위 "평가 기준: 정우와 확정"으로 정함. 방법 5의 호출 간격 30초는 `run_meta.json`에 없고 `methods.m5: true`로 알 수 있음
  - **데모 화면 요청**: 정우의 대시보드(HyLL Observatory)에 일반인용 화면 추가. 기준선과 `smart`를 나란히 60배속 재생, 비용·경로 수·호출 수, 호출마다 "막힌 코드 → 생성 프로그램 → 새로 열린 경로" 카드. 보기 전용. 일정: 월요일 밤 대략 동작, 화요일 `smart` 결과 넣기, 수요일 녹화
  - 카드에는 인터페이스에 없는 `agent/llm_io/`, `agent/generators/`가 필요. 정우가 동의하면 **데모용 선택 입력**으로 `decisions.md`에 기록하고 정우 승인 후 머지(없으면 카드만 안 뜸)
- **A: 방법 5 개정 구현 완료, 노트북 1시간 시험 대기**(브랜치 `feat/fast-branch-check`, push됨). 생성 입력을 전부 넣고 정체 중 호출 사이 최소 30초(`design_generator.md` 7절). 테스트 165개 통과. **본 실험 `smart` 구성은 방법 5만**으로 제안(`decisions.md`). 근거는 아래 오프라인 비교(`incidents.md` 5-9절, 원본은 맥 `~/Desktop/fuzzer_data/m5_offline_eval/`)

  기준선 호출 60개를 무작위로 골라 같은 프롬프트로 다시 풀게 함. 성공 = 호출 시점까지의 AFL 큐에 없던 edge를 만듦(실제 `+cov`와 94.5% 일치). C1은 캐시 쓰기를 일반 입력 단가로 계산

  | 조건 | 성공 | 새 edge | 4시간 내내 못 닿은 edge | 호출 1번 C1 | 성공 1건당 | edge 1,000개당 | 짝지은 검정 |
  |---|---|---|---|---|---|---|---|
  | 원래 답(기준선) | 35% | 148 | 10 | 0.0109달러 | 0.031 | 4.43 | |
  | 방법 1(LLM 없음) | 8% | 15 | 2 | 0 | - | - | 목표를 실제로 뒤집은 것 1/60 |
  | **방법 5** | **90%** | **2,722** | **1,310** | 0.0235달러 | 0.026 | **0.52** | 원래 답 대비 33 / 0, p = 2×10⁻¹⁰ |
  | 방법 4 + 5 | 75% | 1,352 | 661 | 0.0157달러 | 0.021 | 0.70 | 방법 5 대비 0 / 9, p = 0.004 |
  | 방법 1 → 5 | 90% | 2,710 | 1,312 | (LLM 55회) | 0.024 | 0.49 | 방법 5와 차이 없음 |

  예상: 호출 간격 30초로 4시간 호출 약 70회 × 0.0235 ≈ 1.6달러, 기준선 약 302회 × 0.0109 ≈ 3.3달러 → **C1 약 50% 감소**, 커버리지는 기준선 이상일 가능성. 한계: 문제당 응답 1개, 실제 실행이 아닌 재풀이, 방법 4·5 확인은 시스템 프롬프트가 두 번 들어간 형식(토큰 약간 과대)
- **A: 비용 분석 완료**(12/12 밤, `incidents.md` 5-9절). 호출은 앞 결과와 거의 무관한 약 25% 확률의 시행이라 호출만 줄이는 규칙은 `+cov`를 같은 비율로 잃음. 입력의 99.9%가 다시 읽히지 않는 1시간 캐시 쓰기, 출력의 약 61%가 보이지 않는 생각 과정. 원영 판단으로 LLM 설정은 바꾸지 않음. 캐시 쓰기를 C1에서 양쪽 모두 일반 입력 단가로 셀지는 정우와 정할 일
- **A: jq 기준선 본 실험 실행 중**(노트북, `hyllfuzz` 4시간 × 5회, 약 20시간). 5-8절에서 없다고 적은 `results/jq/hyllfuzz/01`~`05`. 실행 중에는 노트북에서 측정 도구를 돌리지 않음(AFL 속도에 영향)
- **A: LLM 입력 결과 측정 도구, 노트북 실행 대기**(`hyllfuzz/agent/tools/llm_input_outcome.py`, push됨). agent 큐의 입력을 다시 실행해 정확한 성공 / 우연한 성공(`+cov`) / 실패와 정확한 성공 1건당 토큰을 셈. jq 기준선 5회가 끝난 뒤 jq 5회, MuJS 기준선 5회, `smart` 후보 3개에 한 번에 실행. 방법 3을 고칠지 뺄지는 이 결과를 보고 정함
- **A: 방법 2 즉시 판정 구현, 노트북 시험 대기**(`design_context_escalation.md` 3.9절, 브랜치 `feat/fast-branch-check`). MuJS `smart --methods m2` 1시간으로 레벨별 해결률, `skip` 수, 호출당 입력 토큰을 기준선 1시간(`mujs/hyllfuzz/pre01`)과 비교
- **A: 방법 3 새 규칙 구현, 노트북 확인 대기**(`incidents.md` 5-7절 1번, 브랜치 `feat/fast-branch-check`). AFL 큐의 다른 시드 8개로 조건 줄의 실행 횟수와 바로 뒤 줄이 모두 같을 때만 무관. `probe_control.py --queue`로 jq·MuJS의 파일별 판정을 확인한 뒤, 통과하면 MuJS `smart` m3 1시간 재실행, 아니면 5-7절 5번(방법 3 빼고 본 실험)
- **A: 본 실험 전 수정 검토 중**(`incidents.md` 6절). 승인 대기: 방법 3 대조 시험 명령, `run_one.sh` 중단 신호 처리, 로그 형식 변경안(정우 승인 필요, 정체 판정 시각 필드 포함), 방법 2의 즉시 판정과 재선택
- **A: 예비 실행 진행**: 기준선 6시간(`hyllfuzz/pre02`, 12/5) 완료. 호출 628건, 입력 약 213만 / 출력 약 42만 토큰, 주간 한도의 약 10%로 추정(`incidents.md` 2-2절). `smart`는 방법별 1시간 실행으로 동작만 확인(5절, 5-2절, 5-3절)
- **A: 빠른 분기 확인 수정 확인 완료, 병합 전**(`incidents.md` 5-6절, 브랜치 `feat/fast-branch-check`). 줄인 기록 3,181/3,181 일치, 빠른 확인 64/64 일치, 후보 1개 평균 2.13초(처음 12.4초). 다음은 이 브랜치로 `smart` m3·m1 짧은 실행과 PR
- **A: Draft PR #37**(AutoTrace 실행 단계별 시간 측정 도구). 병합 전, 노트북 측정 대기
- **A: 방법 5 1단계 구현**(`agent/generator.py`, 테스트 11개). `run_one.sh`·`run_meta.json`에 `m5`를 넣는 것은 인터페이스 변경이라 정우 승인 대기(별도 PR). 2단계(생성기 재사용)는 새 로그 값이 필요해 정우와 논의 필요

## 다음 할 일

- 제출 시 `main`의 실제 SHA를 기록하고 실험별 SHA와 구분합니다. 아래 병합 대기, 설치 초안, 추가 자료 요청은 당시 인계 기록입니다.

### 이전 할 일 (당시 기준)

- 정우와 원영이 [통합 검증](../docs/RELEASE.md)과 [부록 A](../docs/APPENDIX_A.md)를 검토합니다. 이 기록 당시에는 main 병합과 백업 삭제 전이었습니다.

- 담당 A가 Ubuntu 설치 초안과 안전성 점검의 조치 상태를 확인합니다. 제출 기록에는 최종 SHA를 첨부합니다.

- 최종 제출 시 MuJS E2는 AFL 5회 기준으로 맞추고 calc는 각 1회 사례로 표시합니다.

- **B** [그림 목록](../docs/figures/README.md)에서 본문·발표용 자료를 선택합니다. 아래 jq 인계 대기와 최종 P1 확인은 완료됐습니다.
- **B** jq m5_04·05 종료 사본, 종료 코드와 최종 측정을 받으면 [재현 절차](../eval/reports/20261215/verification.md)에 따라 새 경로에서 갱신합니다.
- **B** 발표 시 MuJS 커밋 차이와 합성 시연 표시를 유지하고 B4 측정 자료 수신 후 P1과 E1·E2를 확인합니다.
- **B** jq Smart와 calc, B4 측정 결과를 수신한 뒤 `eval/FINAL_STUDY.md`의 인계 절차로 대조합니다.

- **B** 격리 실행을 지원하는 별도 환경에서 이번에 건너뛴 B4 테스트 13건을 재확인합니다.

- **B** 재시작 후 원본, 종료 증빙, `solved_check.py`를 받아 대조합니다. 동일 빌드와 격리가 검증된 별도 환경에서 승인 후 P1 측정을 진행합니다.

- **B (시연)** `dashboard/README.md`의 화면 예시와 발표 장비의 한글 글꼴을 확인합니다. M5 단일 실행은 예비 결과이며 Bitmap과 P1을 구분합니다.

- **B** 추가 자료와 종료 증빙, 대상별 소스·컴파일러·계측 빌드 일치를 확인한 뒤 별도 승인 시에만 최종 P1을 측정합니다. 초기 시드 시각, 모델 별칭 및 비교 조건은 기존 기준을 유지합니다. 절차는 `eval/FINAL_STUDY.md`에 있습니다.

- **B** 나머지 M5 반복과 종료 증빙을 받은 뒤 비교 조건을 재검토합니다. 12/15 오후 이후 별도 승인과 자료가 있을 때 초기 시드 시각 처리부터 확인하고 P1을 측정합니다.

**12/12 밤(2차) 기준 먼저 할 일**:

1. **목표: 12/16 새벽까지 모든 수치(보고서·PPT는 12/16 제출)**. jq 기준선 5회는 12/13 08:42에 모두 `exit=0`으로 끝남
   | 시각 | 노트북 | 사람 |
   |---|---|---|
   | 12/13 오전(약 1시간 15분) | 아래 실행 명령 1~2-2: 코드 받기·테스트, bwrap, gcov 빌드(MuJS, jq), calc 빌드와 크래시 재현 확인 | |
   | 그 직후 | 아래 3번 명령으로 MuJS `smart` 5회 → jq `smart` 5회 → calc `hyllfuzz`·`smart`·`afl` 각 1회가 자동으로 이어짐(52시간) | 1회차 첫 1시간 확인, 데모 녹화. PPT 중 결과와 무관한 부분 |
   | 12/14 06:00쯤 | MuJS 끝 | MuJS 결과를 정우에게 |
   | 12/15 02:00쯤 | jq 끝 | 아침에 jq 결과 전달 |
   | 12/15 14:00쯤 | calc 끝 → P1 측정(gcov, 정우 `coverage.py`) | calc 수치 추가 |
   | 12/15 밤 ~ 12/16 새벽 | P1 측정 끝 | 정우 최종 그래프, 12/16 제출 |
   - 위험: P1 측정 시간을 모름(실험 중에는 못 돌림). 방법 5 개정판이 실제로 처음 도는 것이라 1회차 첫 1시간 확인이 중요(문제면 tmux를 멈추고 고침). 한도는 12/14(월) 10:00 초기화
2. 정우와: 평가 기준 확정(12/13, `decisions.md`). 정우에게 보낼 것: 원자료 묶음 `~/Desktop/fuzzer_data/to_jeongwoo/`(아래), 그다음 `m5_01`(12/13 13:41 종료)부터 본 실험 결과
3. 실행 중 LLM 생성 코드를 노트북에서 돌림(네트워크는 막지 않음, `design_generator.md` 3절). 원영이 괜찮은지 판단
4. **calc 사례 연구(크래시)**: 지금까지 38개 실행 모두 `unique_crashes` 0(MuJS의 hang은 무한 루프 JavaScript라 버그 아님). 논문은 jq·MuJS에서 버그를 보고하지 않았고, 버그 7개는 cxxfilt 2·php 2·calc 3(24시간 × 10회). calc의 3개는 GitHub `lcn2/calc` 이슈 #174·#175·#176으로 보임(보고자 `mengrj`, 2025-12-23, 2.16.0.2 기준, 2.16.0.3에서 수정. 논문에 이슈 번호는 없어 추정)
   - #174 `4i ^ 3i ^ 3635.61`(`value.c` null 역참조), #176 `a=53I ^21 ; a--+ a ^a`(`zmath.c` memset 음수 크기), #175 여는 괄호 수천 개(스택 넘침, 개발자는 자원 문제로 봄). 셋 다 sanitizer 없는 일반 빌드에서 SIGSEGV
   - 저장소의 `benchmark/calc`는 v2.16.0.0. 0.0 → 0.2 사이에 `value.c`·`zmath.c`·`comfunc.c`·`qmath.c`는 그대로라 #174·#176은 남아 있을 것. `codegen.c`는 바뀌어 #175는 확인 필요
   - 순서: (1) 12/13 오전 준비 시간에 calc를 Dockerfile대로 세 벌(AFL용, AutoTrace용 `-O0 -g`, gcov용) 빌드(아래 2-2, 실험 중 빌드 금지). 입력은 표준 입력(`calc < seed`), agent도 지원. `scripts/targets/calc.env`(인자 없음) 추가됨 (2) 공개된 크래시 입력(`github.com/mengrj/calc-crash-seeds`의 seed-1, 2, 4)으로 AFL 빌드가 죽는지 확인. **확인용으로만 쓰고 시작 시드로 넣지 않음**(시드는 `benchmark/shared/seeds/calc` 하나) (3) AFL만 5분으로 속도 확인 (4) 통과하면 자동 연결의 마지막에 calc `hyllfuzz`·`smart --methods m5`·`afl` 각 4시간 1회(12시간). 통과하지 못하면 calc 빌드가 없어 `run_one.sh`가 바로 끝나므로(종료 코드 2) 자동 연결은 그대로 둬도 됨
   - 비교군별 1회라 통계가 아닌 사례 연구(논문 RQ.5처럼). 볼 것: 버그별 처음 크래시 시각과 그때까지의 LLM 비용, 크래시 입력이 어느 이슈인지(스택 위치로 분류). 4시간 안에 0일 수 있으므로 발표 이야기를 크래시에 걸지 않음. 알려진 버그를 다시 찾은 것이라고 밝힘
   - calc를 대상으로 추가하는 것은 평가 구성 변경이라, 빌드 확인이 통과하면 `decisions.md`에 기록하고 정우에게 알림
5. **ASan 재실행**: 끝난 실행의 큐와 hang 입력을 sanitizer 빌드(MuJS `make sanitize` → `build/sanitize/mujs`, calc는 같은 방식으로)로 다시 실행해, 죽지 않고 지나간 메모리 오류를 찾음. LLM 비용 없음, 실험 사이 틈이나 실험이 모두 끝난 뒤에. 0이어도 "sanitizer로 확인해도 0"이라는 근거가 됨

**실행 명령(노트북에서, jq 기준선이 끝난 뒤)**. 노트북은 12/13 오전 기준 `9c8e3e8`이라 방법 5 개정(`64f66f3`)과 `calc.env`가 없음. 반드시 `git pull` 후에 시작.

MuJS 기준선은 처음 1시간의 호출이 1회당 약 6건뿐이라 1시간 시험만으로는 볼 것이 적음. **전체를 바로 시작하고 1회차의 첫 1시간을 시험으로 봄**(이상하면 `tmux kill-session -t main` 후 고침).

1. jq가 끝났는지 확인
   ```bash
   tail -3 ~/main.log      # 마지막 줄이 jq_hyllfuzz_05 exit=0
   pgrep -af run_one.sh    # 아무것도 안 나와야 함
   tmux ls                 # jqbase 세션이 없어야 함
   ```
2. 코드 받기와 테스트(약 30초). 커밋은 이 브랜치의 최신, 테스트 마지막 줄은 `OK`
   ```bash
   cd ~/P_project && git pull --ff-only && git log --oneline -1
   python3 -m unittest discover hyllfuzz/agent/tests 2>&1 | tail -3
   ```
2-1. gcov 빌드(약 10분, 실험이 없는 이 틈에만. 실험 중에는 빌드가 노트북 클럭과 디스크를 나눠 씀). 실험 폴더(`/subjects/mujs`, `/subjects/jq`)는 건드리지 않고 복사본에서만 빌드
   ```bash
   # bubblewrap (sudo 필요, CPU를 거의 안 써서 미리 해 둬도 됨)
   sudo apt install -y bubblewrap
   bwrap --ro-bind / / --dev /dev --proc /proc --unshare-pid --unshare-net true && echo bwrap-ok

   # MuJS (benchmark/mujs/Dockerfile과 같은 플래그, debug 타깃이라 -O0)
   cp -r /subjects/mujs /subjects/mujs-gcovr && cd /subjects/mujs-gcovr && rm -rf build build_afl
   make CC="gcc -fprofile-arcs -ftest-coverage"
   find . -name '*.gcno'                                   # 2개 이상
   echo 'print(1+1)' > /tmp/gc.js && ./build/debug/mujs /tmp/gc.js   # 2
   gcovr -r . --json-summary-pretty -o /tmp/gc.json && grep -m4 '"branch' /tmp/gc.json   # branch_covered > 0
   find . -name '*.gcda' -delete && rm /tmp/gc.js /tmp/gc.json      # 시험 기록 지우기(꼭)

   # jq (benchmark/jq/Dockerfile과 같은 방법, 정우 도구의 기본 경로)
   cp -r /subjects/jq /subjects/jq-gcovr && cd /subjects/jq-gcovr && git clean -fdxq 2>/dev/null
   autoreconf -fi && CC="gcc -fprofile-arcs -ftest-coverage" CXX="g++ -fprofile-arcs -ftest-coverage" ./configure --disable-shared --disable-maintainer-mode
   make -C vendor/oniguruma clean && make -j8   # 복사해 온 oniguruma 결과물이 남아 있으면 PIE 링크 오류(12/13)
   mkdir -p /subjects/bins/gcovr && cp jq /subjects/bins/gcovr/
   echo '{"a":1}' > /tmp/j.json && ./jq . /tmp/j.json && rm /tmp/j.json
   find . -name '*.gcda' -delete
   cd ~/P_project
   ```
   P1 측정(`eval/coverage.py`, 정우 브랜치 `feat/eval-coverage`)은 큐 전체를 다시 실행하므로 실험이 모두 끝난 뒤에. MuJS는 `--binary /subjects/mujs-gcovr/build/debug/mujs --args '@@'`, calc는 `/subjects/calc-gcovr`(입력은 표준 입력)
2-2. calc 빌드와 크래시 재현 확인(약 40분, `benchmark/calc/Dockerfile`과 같은 방법)
   ```bash
   cd /subjects && git clone https://github.com/lcn2/calc.git && cd calc && git checkout v2.16.0.0 \
     && patch -p1 < ~/P_project/benchmark/calc/calc.patch && cd .. \
     && cp -r calc calc-ori && cp -r calc calc-afl && cp -r calc calc-gcovr
   cd /subjects/calc-afl && CCC="$HOME/P_project/hyllfuzz/afl-clang-fast" make target=Linux BLD_TYPE=calc-static-only
   cd /subjects/calc-gcovr && CCC="gcc -fprofile-arcs -ftest-coverage" make target=Linux BLD_TYPE=calc-static-only
   cd /subjects/calc-ori && CCC="gcc -O0 -g" make target=Linux BLD_TYPE=calc-static-only
   cd ~/P_project/hyllfuzz/agent/AutoBug && ./AutoTrace instrument /subjects/calc-ori/calc   # calc.autotrace 생김
   echo '435 / 4 + 6 - 3421' | timeout 5 /subjects/calc-afl/calc   # 정상 계산 결과. 터미널에서는 끝나지 않고 입력을 기다려서 timeout 필요(12/13)

   # 크래시 재현(확인용, 시작 시드로 쓰지 않음). 139 = SIGSEGV
   mkdir -p /tmp/cs && cd /tmp/cs && for n in 1 2 4; do curl -sLO https://raw.githubusercontent.com/mengrj/calc-crash-seeds/master/seed-$n; done
   for n in 1 2 4; do /subjects/calc-afl/calc < seed-$n > /dev/null 2>&1; echo "seed-$n exit=$?"; done
   find /subjects/calc-gcovr -name '*.gcda' -delete; cd ~/P_project
   ```
   셋 중 하나라도 139면 통과. 모두 0이면 결과를 기록하고 calc는 빼도 됨(자동 연결은 그대로)
3. 실행: 전체를 tmux 하나로 자동 연결(MuJS 20시간 → jq 20시간 → calc 12시간)
   ```bash
   tmux new -d -s main 'cd ~/P_project && for i in 01 02 03 04 05; do SAVE_LLM_IO=1 scripts/run_one.sh smart mujs results/mujs/smart/m5_$i 14400 --methods m5; echo "mujs_smart_m5_$i exit=$? $(date)" >> ~/main.log; done; for i in 01 02 03 04 05; do SAVE_LLM_IO=1 scripts/run_one.sh smart jq results/jq/smart/m5_$i 14400 --methods m5; echo "jq_smart_m5_$i exit=$? $(date)" >> ~/main.log; done; for g in hyllfuzz smart afl; do m=""; [ $g = smart ] && m="--methods m5"; SAVE_LLM_IO=1 scripts/run_one.sh $g calc results/calc/$g/01 14400 $m; echo "calc_${g}_01 exit=$? $(date)" >> ~/main.log; done'
   ```
4. 시작 확인: `pgrep -af run_one.sh; pgrep -a afl-fuzz`(둘 다 보여야 함)
5. 1시간 뒤 확인(맥에서 SSH로 Claude Code가 볼 수 있음): `agent/generators/`에 프로그램이 저장되는지, agent 큐에 호출당 입력이 여러 개 들어가는지, 호출 사이가 30초 이상인지, 호출당 토큰이 오프라인 확인과 비슷한지(입력 약 3,300 / 출력 약 1,600), 1시간 경로·bitmap이 기준선 1시간(경로 약 2,000, bitmap 약 6.5%)보다 낮지 않은지, 생성 프로그램이 남긴 파일·프로세스가 없는지

**12/12 밤(1차) 기준 할 일(일부는 위로 대체)**:

1. 노트북(SSH, 읽기만): MuJS 기준선의 응답 글자 수, 답 앞 설명의 비율, `output_tokens`의 관계를 확인. 출력에 줄일 여지(생각 과정 등)가 있는지 판단. 결과 폴더는 `~/P_project/results`
2. 맥: `claude -p`의 캐시를 끄는 방법(`DISABLE_PROMPT_CACHING=1` 등)이 실제로 `cache_creation_input_tokens`를 0으로 만드는지 짧은 호출로 확인(개인 계정, 실험 아님)
3. 노트북: 호출별 기록(`llm_calls.jsonl`, `plot_data`, 큐 목록)을 맥으로 가져와 호출 빈도 규칙(헛된 호출 뒤 대기 시간 2배, 새 경로면 90초로 복귀)이 줄일 호출과 잃을 `+cov`를 추정. 근거: MuJS 기준선은 호출 수 순서와 bitmap 순서가 같아(197→7.79% … 389→9.09%), 고르게 30% 줄이면 약 7.88%로 95% 경계(7.88%)에 걸림
4. 1~3 결과로 `smart` 구성을 정하고(원영 판단), 맥에서 구현 → 노트북 30분 확인 → MuJS 5회. 방법 2·3은 끄는 쪽

**12/12 오후 기준 할 일**:

1. jq 기준선 5회가 끝나면 `llm_input_outcome.py`를 jq 5회, MuJS 기준선 5회, `smart` 후보 3개(`c_m3`, `c_m2`, `c_m2old`)에 실행. 볼 것: `independent` 조건에 쓴 토큰 비율과 그 조건의 정확한·우연한 성공 수, `c_m2`의 우연한 성공 수
2. 결과로 방법 3을 정함: 본 실험에서 빼기, 또는 "입력을 읽기 전에만 실행된 조건은 제외" 규칙(아래 미결). 규칙을 택하면 먼저 노트북에서 jq·MuJS 시드 하나씩 기록을 떠서 입력을 읽는 함수와 그 앞의 조건이 기준선 호출의 몇 %인지 확인
3. 1번 결과에 따라서만 측정을 더함(퍼저는 고치지 않음): 우연한 성공이 많으면 (가) 분류별 자손 수(AFL 큐 이름의 `src:`로 LLM 입력이 낳은 항목 수)로 "목표를 뚫는 것이 더 가치 있는가"를 보고, (나) 부분 성공을 네 번째 분류로 추가. (나)는 먼저 노트북 기록 하나로 AutoTrace가 `&&` 조건 줄에서 basic block마다 `EXE`를 찍는지 확인(`AutoTrace`의 계측 규칙 `line.entry or BB.entry or I[-1].call`로 추론, 미확인)
4. 발표 이야기 후보(원영 판단 필요): "호출 방식보다 언제 부르느냐가 비용을 정한다"와 "원본의 해결에는 목표를 뚫지 않은 성공이 X% 섞여 있다(논문이 재지 않은 값)"

이전 목록(일부는 지난 일정):

**코드 수정은 12/8(화) 시험 이후에 재개합니다.** 그 전에는 실행 기록과 발표 준비만 합니다. 재개하면 `incidents.md` 6절(고쳐야 할 것)과 Draft PR #37부터 진행합니다.

중간 평가(12/7) 전:

2. A: 정우에게 `eval_tasks.md`, `evaluation_metrics.md`, `eval/fixtures/README.md`(기대값 포함), `scripts/run_one.sh` 전달
3. A: 측정 결과로 방법 4의 줄 수와 나란히 묶음 여부 조정
4. A: Linux에서 퍼저 전체 실행 1회(`SAVE_LLM_IO=1 run_one.sh hyllfuzz`, `smart --methods m1,m2,m3`), 실제 한도 초과 출력 형식, 방법 2의 레벨별 해결률, 방법 3의 `defer` 수와 판별 시간, 방법 1의 효과 상한(`dict_upper_bound.py`), 방법 4의 줄줄이 막힘 비율(`roadblock_neighbors.py`) 확인 (장비 확보 시, 12/5)
5. B: 발표 PPT 초안 (12/4), 대시보드 1차 화면 (12/6)
6. A, B: PPT 완성, 발표 연습 (12/6)

중간 평가 후:

7. A: `new_edges`를 실제로 채우기(현재 구현은 항상 `0`). 인터페이스 의미는 그대로라 형식 변경은 아님
8. B: B1 로그 검증, B2 비용 계산 (12/8), B4 커버리지 측정, B5 실험 실행기 (12/9), B6 통계와 그래프 (12/10)
9. `evaluation_metrics.md` 초안이 인용한 HLPFuzz, G²Fuzz, Locus의 수치와, 방법 4의 근거로 쓰는 Driller(compartment) 설명을 원문과 대조
10. A: 방법 1(slice 상수 사전 단계) 설계
11. A: Linux에서 `scripts/run_one.sh`로 jq를 짧게 실제 실행(`afl`, `hyllfuzz`)해 `run_meta.json`, 로그 `run_id`, 종료 처리 확인

## 완료된 것

- HyLLfuzz를 팀 저장소(`toz-210/P_project`)에 올림. 원본은 태그 `baseline-original`(`2f78457`)
- OpenAI 호출 → `claude -p`(Sonnet): `hyllfuzz/agent/llm_client.py`. 어떤 실패에도 퍼저가 멈추지 않음
- 모든 호출 기록: `hyllfuzz/agent/llm_log.py` → `<out>/agent/llm_calls.jsonl`(`project_docs/log_format.md`)
- 단위 테스트 22개(`python3 -m unittest discover hyllfuzz/agent/tests`), 실제 호출 1회, SIGTERM 종료 확인
- 규칙은 `AGENTS.md`, push 전 결정 기록 확인(git 훅 + GitHub Actions), pull·세션 시작 때 새 결정 알림
- PR #5로 전부 `main`에 머지(`a8b4021`)
- 2인 분담·지표 확정(PR #7), 팀원 계정 추가(PR #8)
- 로그 필드 3개(`cache_write_tokens`, `cache_read_tokens`, `context_level`) 구현, 단위 테스트 24개. `eval/fixtures/results/jq/smart/01/` 예시 데이터 제공
- 기반 퍼저 검토: AFL++ 확정(PR #10) 후 전환 구현(PR #11)까지 했으나, 결과 해석·기준선·일정 문제로 AFL 2.57b로 고정. PR #11은 닫음. 근거는 `design_base_fuzzer.md`
- `scripts/run_one.sh`, `scripts/targets/jq.env`, `run.py --no_agent`/`--run_id`, agent `--run_id`. 테스트 7개(가짜 퍼저)
- 방법 2: `agent/roadblock_state.py`(레벨 0→1→2, roadblock당 5회 상한과 `skip` 기록, 결과 대기 중 재선택 금지, 환경 오류 60초 대기). 꺼지면 원본과 같음
- 방법 3: `agent/input_probe.py`(바이트 변형 8개 실행으로 판별, `defer` 기록, 미룬 roadblock은 마지막에 선택). 꺼지면 원본과 같음
- 방법 5(1단계): `agent/generator.py`(생성기를 격리 실행해 입력 32개, 16개를 직접 확인해 하나만 넣음). 꺼지면 원본과 같음
- 방법 4: `agent/lookahead.py`(조건 뒤 함수 끝까지의 코드를 slice에 붙이고 프롬프트 한 문장). 꺼지면 원본과 같음
- 방법 1(PR #16, 정우 승인): `agent/dict_stage.py`(slice 상수 16개로 후보 32개를 직접 실행, 뒤집히면 LLM 생략, `dict` 기록). 혼자 실행하는 명령과 효과 상한 측정 도구 포함

## 아직 정하지 않은 것

- 제출 브랜치와 비교 승인은 확정됐습니다. 새 OS의 전체 설치와 [인계 증빙의 한계](../eval/reports/submission/verification.md)는 별도 확인 사항입니다.

### 이전 논의 (당시 기준)

- 설치 스크립트의 사용자 지정 대상 경로 전달, 기존 스모크 폴더 삭제와 시스템 링크 변경에 대한 후속 처리는 A 확인이 필요합니다.

- 실험 조건과 판정 기준 변경은 없습니다. 새 장비의 전체 빌드와 개별 종료 증빙 누락은 별도 확인 사항입니다.

- B6에서 추가로 변경한 결정은 없습니다. 커밋 비교 승인과 인계 자료의 원본 인증 여부는 별개입니다.

- **B** 지정 커밋 비교 승인을 적용했습니다. jq 04·05 원래 큐 시각과 개별 종료 로그, 결정문의 시간 초과 건수 차이, calc 기타 분류는 추가 확인 대상입니다.
- **B** 12월 15일자 A의 decisions.md에서 지정 커밋 비교가 승인됐습니다. jq 최종 통계와 추가 2회 종료 증거는 아직 없습니다.
- **B** 기준선과 M5 간 커밋 차이에 대한 공식 비교 승인은 보류 상태입니다. 이번 문서 작업의 결정 변경은 없습니다.
- **B (12/14 갱신)** A의 286cfd5에서 시간 초과 처리와 발표 지표 범위를 확인했습니다. 아래 이전 기록 중 P3 대체 제안은 철회됐습니다. 기준선과 M5 간 커밋 비교 및 AFL 시간 오차의 공식 허용 범위는 별도 확인이 필요합니다.

- 이번 화면 명칭 정리로 추가된 결정은 없습니다. 아래 평가 관련 논의는 그대로 유지합니다.

- **B** 큐 시각 판정으로 P3·C6 대체 여부, 별칭 시간 초과 처리, 기준선 커밋과 시간 오차의 비교 가능 범위는 추가 합의가 필요합니다.

- **B 확인 요청** 토큰이 0인 sonnet 오류의 모델·사용량 근거, 서로 다른 커밋의 비교 가능성, 시작 이전 초기 시드 시각의 처리, 최종 큐와 기록 판정 차이에 대한 생산자 확인이 필요합니다.

- **호출 기록과 판정 기록 분리**(실험 뒤, 향후 과제 후보): 호출 직후 비용 줄을 쓰고 판정은 따로 쓰면 실시간 비용이 가능. 공식 로그는 두고 별도 파일(예: `llm_calls_live.jsonl`)을 더하는 방식이 안전
- ~~P3를 로그 `result` 대신 큐에서 계산할지~~ → 12/14 P3를 보고하지 않기로 해서 거둠(`decisions.md`)
- **캐시 끄기를 `smart`의 방법으로 넣을지**: 웃돈은 원본(OpenAI)에는 없고 `claude -p`로 옮기며 생긴 것. 넣는다면 발표에서 "호출 방식 개선"으로 따로 떼어 밝히고 대기 규칙의 효과와 섞지 않음. 정하면 `decisions.md`에 기록
- **호출 빈도 규칙(헛된 호출 뒤 대기 늘리기)을 구현할지**와 대기 시간 상한(예: 720초). 원영 승인 전에는 구현하지 않음
- **퍼저 기능을 더 늘리지 않을지**(Claude Code 제안, 원영 판단 대기): MuJS에서 비용을 줄인 기능이 없고, 기능이 늘수록 원인 구분·설명이 어려워짐. 제안은 퍼저를 지금 상태에서 멈추고, 효과 없던 기능은 본 실험에서 끄고, 고친다면 "정체 중 호출 빈도" 규칙 하나만. 측정 도구는 결정에 필요한 만큼만 추가
- 퍼저의 성공 판정 기준: 운영(보상·재시도)은 원본처럼 "새 커버리지"가 맞다고 봄. 방법 2 즉시 판정만 "목표를 뒤집었는가"를 써서 벗어나 있음. 정확한 판정은 측정 도구에서만(아래 방법 2 항목과 같은 문제)
- **방법 3을 어떻게 할지**: 미루기는 호출 순서만 바꾸고 수는 못 줄임(정체 중 6초마다 solver가 돌아 빈 자리를 다른 조건이 채움, MuJS는 후보가 바닥나지 않음). 선택지: (가) 본 실험에서 빼기, (나) 확실한 경우만 제외: 입력을 읽기 전에만 실행된 조건(jq의 필터 번역 쪽, MuJS는 거의 없음). (나)는 `AGENTS.md`의 "제외하지 않음"을 바꾸므로 `decisions.md` 기록과 로그 값을 정우와 맞춰야 함. 5-8절의 "호출 보류"(무작위 판정으로 제외, 조건당 2회)는 오판을 영구화하고 MuJS에서 효과가 없어 추천하지 않음
- 판별 규칙 `queue`의 남은 문제: 닿지 않은 시드를 "다름"으로 셈(닿는 시드만 쓰는 안), 한 번만 실행되는 조건은 구분 못 함(매직 값)
- 방법 2 즉시 판정이 우연한 성공(목표는 못 뒤집었지만 새 edge)을 실패로 세서 재호출함. `fuzz_bitmap`과 `afl-showmap`으로 새 edge를 바로 확인해 성공으로 볼지. `c_m2`의 우연한 성공 수를 본 뒤 정함. 측정 도구에 성공 합계(정확+우연)와 그 1건당 토큰 출력도 추가할지
- 방법 4에 나란히 막힌 roadblock 묶음을 넣을지(측정 후). 넣으면 로그·C3 정의를 정우와 정하고, 재시도 5회를 어느 단위로 셀지도 정함
- 본 실험의 최종 규모: 예비 실행에서 한도 소모율을 본 뒤 `evaluation_metrics.md` 11절의 순서로 조정할지
- 정우가 `eval_tasks.md`의 기한에 무리가 없다고 보는지(무리가 있으면 PR로 변경 제안)
- 방법 4 묶음 호출의 로그 형식·호출 수(C3) 정의, 방법 1 사전 단계의 `decision` 값: 해당 방법 설계 때 정우와 정함
- 원본 정체 감시 루프에 `sleep`이 없어 agent가 CPU 한 코어를 씀(`afl` 비교군만 이 부담이 없음). 고칠지
- 원본 조건 루프는 시드가 하나뿐인 조건에서 입력을 못 만들면 같은 조건에 쉬지 않고 다시 호출함(방법 2를 켜면 없음). 기준선이라 고치지 않았는데, 보고서에 밝힐지
- 대시보드 비용 표시: 토큰만, 또는 API 단가로 계산한 추정 비용도 함께
- 원본 `signal_handler` 버그(SIGINT 때 TypeError)를 고칠지
- 실험 장비에서 비교군 셋을 같은 코어에 고정할지(`experiment_machine.md` 3절)

## 최근 작업 기록

새 기록을 맨 위에 추가합니다. 한 번의 작업마다 3~5줄로 적습니다.

### 2026-12-16 · Codex (B, PR #42 병합 후 제출 문서)
- `integration/submission`의 `51ad7d7`이 `main`에 병합된 기록(`31bc2de`)을 확인하고 README와 부록 A의 절차를 맞췄습니다.
- `7ab1352`의 통합 검사 395건과 [Linux 에이전트 194건, MuJS·calc 생성 프로그램 566개 동일성 확인](security_review.md#조치-확인)을 구분했습니다.
- 부록 B의 비교 승인 파일과 회차별 실험 커밋을 대조했습니다. 본 실험과 보안 검사를 재실행하지 않았습니다.

### 2026-12-16 · Codex (B, 제출 브랜치 일원화)
- 515ff7d를 기준으로 ecae19b의 평가·보고 자료와 대시보드를 통합했습니다. 두 공통 조상 ca44f27과 954cf7b의 코드는 중복 적용하지 않았습니다.
- README와 부록 A에 설치 범위, 전역 링크 변경과 스모크 결과 삭제 주의를 반영했습니다. A의 설치 파일은 변경하거나 실행하지 않았습니다.
- 모의·오프라인 395건과 Chromium 검사를 통과했습니다. 격리 모의 12건은 건너뛰고 실제 계측 1건은 제외했습니다.
- 종료 33건을 재집계해 공개 파일 12개와 인계 파일 17개의 일치를 확인했습니다. [상세 기록](../docs/RELEASE.md)을 참고합니다.

### 2026-12-16 · Codex (B, 제출 통합)
- ca44f27, e4632b5, 954cf7b를 순서대로 통합하고 양측 인계 기록을 보존했습니다.
- 종료 33건의 최종 공개 파일 12개와 기존 인계 표·JSON 17개가 각각 재현됐습니다.
- 395건 통과, B4 격리 모의 12건 건너뜀, 실제 측정 1건 제외. 합성·종료 자료의 Chromium 검증을 마쳤습니다.
- README와 부록 A를 한 저장소 기준으로 정리했습니다. main은 변경하지 않았습니다.

### 2026-12-16 · Codex (B, B6 최종 비교)
- 12/15 비교 결정과 calc 사례 승인 목록을 별도 파일로 적용하고 MuJS 재시작 승인 파일을 보존했습니다.
- 승인 목록과 종료 지연 2초 옵션으로 33건을 검증했습니다. MuJS·jq의 C1과 P1은 모두 met, calc는 undetermined입니다.
- 기존 제출 자료와 핵심 값 264개가 일치했습니다. MuJS E2의 AFL 기준이 4회에서 5회로 바뀌었습니다.
- 오프라인 테스트 203건과 Chromium 모의 화면 검증을 통과했습니다. 실제 입력 재실행과 측정은 하지 않았습니다.

### 2026-12-15 · Codex (B) · 최종 실험 33건

- 1215 인계분에서 jq 오후 두 건을 추가하고 최종 P1과 5,118건의 호출을 대조했습니다.
- MuJS 비용 절감 64.18%, 분기 유지 110.95%, jq 비용 절감 46.02%, 분기 유지 100.09%입니다.
- calc 사례와 데모를 분리했습니다. [제출 자료](../eval/reports/submission/README.md)와 그림, 실행 증빙을 정리했습니다. 필수 자료 게시 후 측정 단위와 평가 구조를 설명하는 그림 3종을 추가했습니다.
- 오프라인 200건 및 Chromium 검사를 통과했습니다. 새 실험이나 계측은 수행하지 않았습니다.

### 2026-12-15 · Codex (B, 최종 P1 인계)
- verify/final-p1의 6e879ff에서 지정 커밋 검토 파일과 B3 표시를 보완했습니다. 기존 브랜치는 변경하지 않았습니다.
- 종료 사본 31건, 큐 입력 해시 81,123개, 호출 메타데이터 4,742건을 대조했습니다. B4 입력을 실행하지 않았습니다.
- MuJS C1 절감 64.18%, P1 유지 110.95%입니다. jq는 46.74%, 100.11%로 Smart 3회 잠정치입니다.
- 오프라인 테스트 200건 및 Chromium 통과. 최종 시점만 있어 P2와 E1은 미산출입니다.

### 2026-12-14 · Codex (B, 시연 자료 공개 준비)
- 4e90796 기준으로 실제 MuJS 화면과 이전 화면 등 11장, 합성 calc 시연 2장을 정리했습니다.
- 실행별 비용·반입, 시간 초과 민감도, 절감률 그림을 [검증 보고서](../dashboard/docs/20261214/REPORT.md)에 연결했습니다.
- 대시보드 관련 44건 및 Chromium 검증 통과. 10개 실행의 B6와 대시보드 비용이 일치합니다. P1·E1·E2는 미측정입니다.

### 2026-12-14 · Codex (B, 최종 실험 자료)
- 기준 d99de1b에서 ec1d63b에 0토큰 시간 초과와 단일 입력을, e548a2d에 시연 화면을 분리했습니다.
- 기준선 시간 초과는 jq 7건과 MuJS 2건입니다. 후보 실험의 2건은 분리했습니다. MuJS 05의 +cov는 26호출, 75입력입니다.
- MuJS 기록 비용 평균은 기준선 $4.082222, M5 $1.462187입니다. 서로 다른 기준선 커밋을 포함한 64.18% 절감은 조건부 비교입니다. P1은 미측정입니다.
- 211건 중 198건 통과, 격리 및 계측 환경이 필요한 13건 건너뜀. Chromium 시연과 합성 파일 갱신을 확인했습니다. 발표에는 presentation.csv를 사용합니다.

### 2026-12-14 · Codex (B, Smart Fuzzer 대시보드)
- 한·영 탭 제목, 사이드바, 하단과 문서용 화면을 Smart Fuzzer로 통일하고 표시 회귀 검사를 추가했습니다.
- 단위 테스트 205건 중 192건 통과, 실패 0건, 격리 및 계측 환경이 필요한 B4 13건은 건너뛰었습니다.
- Chromium에서 세 화면, 언어 전환, 5초 갱신과 재연결을 확인했습니다. 종료 사본과 합성 자료만 사용했습니다.

### 2026-12-14 · Codex (B, 제출 전 사전 점검)
- `--submission`의 report.csv와 audit.json에 통계, 제외 근거, 선택적 폐기 로그 및 큐 시각·비용 민감도를 분리했습니다. 공식 판정은 유지합니다.
- 종료 사본 24건, 큐 54,570개를 확인했습니다. MuJS M5 01 로그상 해결 9회와 큐 시각 기준 61회를 구분합니다. 03 기준선 호출 240은 시각 불일치로 보류합니다.
- 합성 PNG와 SVG, 한국어 화면, 5초 갱신 및 연결 복구를 검증했습니다. 본 실험과 실제 커버리지 측정은 실행하지 않았습니다.

### 2026-12-13 · Codex (B, 대시보드 현지화)
- 화면 3종과 필터, 그래프, 경고 및 제외 사유를 현지화했습니다. 문맥 레벨별 로그상 해결 비율은 API 비율을 백분율로 표시합니다.
- 종료 사본 24건의 실행·비교 API 응답과 MuJS M5 그래프 좌표를 기준 커밋과 대조했습니다. 두 언어와 모의 실시간 갱신을 Chromium에서 확인했습니다.
- 실제 본 실험, 모델 호출, gcovr 측정은 수행하지 않았습니다. 판정 및 계산 기준의 변경은 없습니다.

### 2026-12-13 · Codex (B, 최종 평가 준비)
- 03f79cd에서 분리했습니다. 종료 사본의 AFL 큐 54,570개를 확인했습니다. 24건 전부 시간표가 없어 최종 목록만 검증했습니다.
- 최종 P1 한 점은 시간·비용 곡선에서 제외합니다. calc 표준 입력과 B4 결과 연결은 모의 자료로만 확인했습니다.
- 기존 138건과 신규 10건 통과. Chromium에서 실시간 로그 교체, 지연 응답 및 종료 상태를 모의 검증했습니다. 기준선과 M5의 사후 반입은 P3·C6에 반영하지 않았습니다.
- 실제 계측·퍼징·모델 호출 없이 검증했습니다. 본 실험 결과 추가 수령과 빌드 대조 및 통계 판정은 후속 작업입니다.

### 2026-12-13 · Codex (B, 종료 실험 사본 검증)
- 410af93에서 분리했습니다. 로그 14개 5,151행이 검증을 통과했습니다. jq 기준선 01은 내용이 같은 두 사본 중 12/12본만 사용했습니다.
- MuJS M5 Preliminary n=1, C1 $1.325320, P3 9개입니다. 최종 반입 326개(62호출)와 +cov 103개(42호출)는 판정과 분리했습니다.
- 명명된 M5와 후보를 대시보드에서 확인했습니다. 별칭 오류가 있는 실행의 기록 토큰 소계는 공식 통계에서 제외했습니다.
- 선별 테스트 138건 통과. 실험 실행과 gcovr 측정은 하지 않았습니다. P1 및 최종 목표 판정은 보류합니다.

### 2026-12-15 17:30 · Claude Code (jq 4회차 상태 확인)
- 노트북 SSH로 읽기만: jq `smart` `m5_04` 172분 시점 정상(경로·bitmap·호출 수가 01~03회차 같은 시점 범위 안, 호출 오류 0). 18:33 끝, `m5_05`와 P1은 tmux `jq45`가 자동으로 이어감
- 팀 Max 쪽이 맥 세션의 상황을 모른다고 해서 "지금 하고 있는 일"을 정리: 확인 결과, `exit=143` 줄의 의미, 끝난 데모 실패 항목 정리

### 2026-12-15 오전 · Claude Code (녹화 실패, calc 원인 분석, 크기 상한)
- 새벽 무인 녹화가 실패함: Tailscale SSH 재승인 요구로 복사가 안 됨, 시작 전 SSH를 다시 확인하지 않은 것이 원인(`incidents.md` 사고 4). 남은 프로세스 정리, 실험은 정상
- calc `hyllfuzz`·`smart` 01을 맥으로 복사해 계보·호출·비용을 분석: 차이는 기준선이 고른 분기 하나의 계보, `smart`는 그 분기를 고르지 않음. 설명이 두 번 바뀌어(AFL 운 → 방법 5 구조 → 분기 선택 운) 최종만 5-11절에 기록
- 원영 개인 계정 20회로 예비 확인(같은 프롬프트 재질문): 크기 상한에 걸린 풀어 쓰기 답은 재현 안 됨(20/20 2KB 이하, 반복문 사용)
- MuJS·jq의 크기 상한 손해 측정(비용 1~3%, 기준선도 못 넘은 분기). `report_material.md`에 calc 절, 한계, 향후 과제(분기 선택, 버려진 뒤 다시 묻기), 사고 4 추가

### 2026-12-15 새벽 · Claude Code (정우 대시보드 평가, 커밋 차이 결정, 경위 기록)
- 정우 `fix/eval-final-demo`(`a78874b`)를 `d99de1b`와 비교: 요청한 화면 수정과 문제 두 가지가 반영됨. B6가 비교군 커밋 차이로 64% 절감을 "조건부"로 표시하는 것을 확인
- 각 실행 커밋에서 `750b861`까지의 차이를 대조: AFL·LLM 호출·빌드 그대로, 바뀐 agent 파일 8개는 모두 방법이 켜졌을 때만 동작. 원영 결정으로 `decisions.md`에 "비교 가능" 기록(`f220fd9`), 정우에게 보낼 문장 전달
- `report_material.md`에 오프라인 확인의 자격, 맥에서만 한 확인, 12/12 방향 전환의 경위를 추가(`1773697`, `1473d8e`). 팀 Max 채팅이 이 흐름을 모르기 때문
- 원영 질문에 답만 함(코드 변경 없음): 방법 4+5는 오프라인 60문제로만 확인, 방법 1~4 코드는 남기는 것이 맞음

### 2026-12-14 오후 · Claude Code (MuJS 결과 묶음, 대시보드 점검, 보여 줄 지표)
- MuJS `smart` 5회 완료를 확인하고 노트북에서 가장 낮은 우선순위로 복사해 정우용 `to_jeongwoo_mujs_m5.zip`(다운로드 폴더) 작성. 빠른 확인: C1 평균 1.46달러(기준선 4.08), 경로 3,840, 호출 98
- 정우 대시보드를 맥에서 띄워 점검: 호출·비용 표시가 판정 대기로 10~30분 늦음, 기준선 비용이 토큰 0 시간 초과 호출 때문에 무효 처리됨, MuJS 05회차는 단일 입력 호출 때문에 반입 집계가 빔. 정우에게 보낼 요청 목록을 원영에게 전달
- 원영 결정: roadblock 단위 지표(P3·P4·P5·C6 등)는 대시보드·발표·보고서에서 빼고 측정만 유지, 데모는 Smart Fuzzer 하나만, 기준선 비교는 발표 자료로(`decisions.md` 3줄, `report_material.md` 한계 절)
- 데모는 12/15 새벽 공식 calc `smart`를 맥에서 타임랩스 녹화 + 실험 뒤 노트북 30분 데모. P1은 12/15 18:30 이후 원영이 시작(`--interval-sec 600`, `afl` 포함)

### 2026-12-13 저녁(2) · Claude Code (방법 5 큰 입력 사고와 크기 상한)
- 원영이 `m5_02`에서 AFL이 65,645바이트 생성 입력 하나에 갇힌 것을 발견(142분간 새 경로 0, 호출 216건). 끝난 결과로 숫자를 확인해 `incidents.md` 5-10절에 기록. 정우용 `to_jeongwoo_m5_02.zip`(다운로드 폴더)
- 원영 승인으로 `feat/m5-size-cap`(PR #41): `MAX_GEN_INPUT_BYTES` = 2,048, 큐에 쓰기 직전 `generator.admit()`이 넘는 입력을 버리고 `oversize_dropped.jsonl`에 기록. 기준선 경로와 `llm_calls.jsonl`은 그대로. 테스트 9개 추가(179개 통과, 맥·노트북)
- 원영 결정(선택지 A): 노트북을 이 브랜치로 바꿔 MuJS `smart` 2회차부터 다시 실행(18:08). 1회차는 그대로, 사고·중단 실행은 이름을 바꿔 보관
- 보고만 한 것: 생성 입력 수(32)·시간(20초)·오류 처리는 상한 있음. agent는 퍼저가 이전 입력을 가져갔는지 보지 않고 호출함(원본 구조, 고치지 않음)

### 2026-12-13 저녁 · Claude Code (정우 점검 확인, 묶음 정리)
- MuJS `smart` 1회차(`m5_01`, 13:41 `exit=0`)를 노트북에서 가장 낮은 우선순위로 복사해 묶음에 추가. 빠른 확인: 호출 90, C1 1.33달러(기준선 평균 4.08), 경로 3,814, bitmap 9.64%, 크래시 0
- 정우의 인터페이스 점검 9개를 코드·데이터로 확인. 2번은 실제 문제로, agent의 큐 분석 지연 때문에 600초 안 반입이 `unsolved`로 기록됨(기준선도 같음, P3·C6에만 영향). 큐에서 계산하자는 답장 초안 전달
- 오전에 다시 묶은 jq 기준선 01회차의 큐 시각이 틀어진 것을 발견해 고침. 묶음에 실행 종료 기록과 `solved_check.py`를 넣고 `to_jeongwoo.zip` 하나로
- 맥 바탕화면의 실험 파일을 `~/Desktop/fuzzer_data/`로 모으고 문서 경로를 고침(`0202be9`)

### 2026-12-13 오후(2) · Claude Code (평가 기준 확정, 원자료 묶음)
- 정우가 평가 기준에 동의: `decisions.md` 1줄(판정은 C1·P1만, 캐시 쓰기는 계산식 그대로, P3·C6 주석, `+cov` 두 단위, bitmap 보조, 우연한 성공은 한계, calc는 별도)
- 정우에게 보낼 원자료를 `~/Desktop/fuzzer_data/to_jeongwoo/`에 묶음(jq 기준선 02~05회는 노트북에서 가장 낮은 우선순위로 복사). `report_material.md` 한계 절의 캐시 문구를 확정 내용으로 고침

### 2026-12-13 밤 · Claude Code (평가 기준 정리)
- 원영이 정우와 맞춘 평가 기준을 "지금 하고 있는 일"에 기록: 판정은 C1 30%·P1 95%만, 캐시 쓰기는 문서 계산식 그대로, P3·C6에 방법 5 판정 주석, `+cov`는 호출·입력 단위 구분, bitmap은 보조, 우연한 성공은 한계로
- `evaluation_metrics.md`는 바꾸지 않음. 정우 답이 오면 달라진 부분을 반영하고 `decisions.md`에 기록

### 2026-12-13 오후 · Claude Code (자체 점검 조치, 보고서 재료, PR 정리)
- `security_review.md`(8개 항목)와 `install.md` 작성. 원영이 고른 조치 A1~A3을 `fix/generator-sandbox`(PR #40, Draft)에 구현, 비교 도구 `sandbox_equivalence.py`. 노트북 반영은 실험 뒤
- `report_material.md`: 배점 항목별 사실·숫자·출처, 실패 결과 표, `[결과]` 자리(발표 자료나 대본이 아님)
- PR #39 설명을 브랜치 전체에 맞게 갱신. 결과 요약 도구 `run_summary.py`(MuJS 기존 기록과 일치 확인)
- 정우에게 보낼 메시지 초안 전달(calc 추가, 캐시 단가와 방법 5 반입 수, PR 리뷰). 다음: 12/14 06시 MuJS 결과 요약

### 2026-12-13 오전 · Claude Code (본 실험 시작과 1시간 확인)
- 원영이 노트북에서 준비(코드 받기, bubblewrap, gcov·calc 빌드, calc 크래시 재현)를 마치고 09:42에 자동 연결 시작. 남은 실행 13개(52시간)가 tmux 하나로 이어짐
- MuJS `smart` 1회차 69분 시점 확인(읽기만): 호출 9건, 큐 입력 241개, 간격 최소 31.9초, 오류 0, bitmap 7.79%(기준선 같은 시점 6.51~7.00%). 계속 진행
- jq 기준선 5회 결과, jq gcov 링크 오류와 calc 확인 명령의 `timeout`, 최종 평가 배점을 기록(`experiment_machine.md` 2-1절 새로 작성)
- 다음: 자체 취약점 점검 문서, 클린 환경 설치·실행 문서, calc 대상 추가의 `decisions.md` 기록

### 2026-12-12 밤(4차) · Claude Code (정우와의 병행 준비)
- 노트북에서 끝난 실행 19개를 `results_1212.tar.gz`로 묶어 맥 바탕화면에 둠(jq 실행에는 `nice 19`)
- 정우에게 보낼 메시지 초안 두 개(진행 상황과 정할 것, 데모 화면 요청)를 원영에게 전달. 인터페이스는 방법 5 이후에도 그대로이고, 반입 수와 데모용 선택 입력만 정우와 정함
- MuJS gcov 빌드가 없어 P1을 잴 수 없다는 점을 확인(누가 할지 미정)
- jq 기준선 종료 시각을 12/13 08:42쯤으로 바로잡음(앞서 12/14로 잘못 적음)

### 2026-12-12 밤(3차) · Claude Code (방법 1, 4 오프라인 확인)
- 같은 60문제로 방법 1(LLM 없음)과 방법 4+5(개인 계정 60회)를 같은 지표로 비교(`incidents.md` 5-9절 표)
- 방법 1: 목표를 실제로 뒤집어 LLM을 건너뛰는 경우 1/60. 방법 4+5: 성공 75%(방법 5 90%, p = 0.004), 새 edge 절반, 호출은 1.5배 싸짐
- 결론: `smart`는 방법 5만(`decisions.md` 근거 갱신). 코드는 그대로

### 2026-12-12 밤(2차) · Claude Code (방법 5 오프라인 확인과 개정)
- 맥에서 노트북에 SSH로 직접 접속해 MuJS 기준선 5회와 후보 3개의 기록을 가져와 분석(`incidents.md` 5-9절). 호출은 약 25% 확률의 시행이고 앞의 결과와 거의 무관해, 호출을 줄이는 규칙은 `+cov`를 같은 비율로 잃음. 원영 판단: LLM 설정(생각 과정, 캐시)은 바꾸지 않음
- 기준선 호출 60개를 방법 5 형식으로 다시 풀림(원영 개인 계정 60회). AFL 큐 대비 새 edge 기준(실제 `+cov`와 94.5% 일치)으로 성공 35% → 90%, 호출 비용 약 2.15배
- 방법 5를 전부 넣기 + 호출 간격 30초로 고침(`generator.py`, `prompt.py`, `llm_log.py`, `task.py`, `main.py`, `globals.py`). 테스트 12개 추가(전체 165개), 생성 프로그램 58개를 노트북 Linux에서도 같은 결과로 실행 확인
- `decisions.md` 3줄(넣는 방식, 호출 간격, `smart` 구성 제안), `design_generator.md` 7절, `AGENTS.md` 방법 5 문구, `code_guide.md`. 분석 데이터는 맥 `~/Desktop/fuzzer_data/m5_offline_eval/`

### 2026-12-12 밤 · Claude Code (비용 30% 절감 방안)
- 판정 기준(C1 30% 감소, P1 95% 유지)에 맞춰 분석. 비용은 4시간 동안의 호출 수가 정하고, 호출을 가볍게 하면 호출이 늘어남(`c_m2old`). 방법 1~5는 호출 수를 바꾸지 못함
- 원영이 노트북에서 MuJS 기준선 5회의 토큰 내역을 뽑음: 입력의 99.9%가 캐시 쓰기, 읽기 거의 0 → 캐시를 끄면 C1 약 12% 감소(위험 없음, 방법 1~5와 무관). 출력은 C1의 약 41%
- 호출 수와 bitmap이 같은 순서여서 고르게 줄이면 95% 경계. 성과 없는 호출만 줄이는 대기 규칙을 제안(미구현)
- `project_docs/ideas_wonyoung.md`(원영 아이디어 목록) 커밋·push(`0870489`). 3절 "호출마다 컨텍스트 비우기"의 답: 컨텍스트는 쌓이지 않고, 대신 매번 쓰고 버리는 캐시 비용이 있음

### 2026-12-12 저녁 · Claude Code (논문 확인과 "성공"의 의미)
- 논문(Meng et al., IEEE TSE 2026, PDF는 저장소 밖)을 확인: 생성 입력은 추가 검증 없이 퍼저에 맡김(2372쪽), 우선순위 보상도 커버리지 기준. 표 III(해결 수)·그림 7(94%가 5회 미만)의 "해결"은 정의가 없고 목표를 뚫었는지 재지 않음. 표 VI(HF0)는 slice로 겨냥하는 것이 평균 +24%(jq +2.6%)라는 간접 근거. jq는 논문에서도 효과가 작음(CoFuzz 대비 +2.46%)
- 우연한 성공은 이상한 일이 아님: 프롬프트가 havoc 허용, `&&` 일부만 맞혀도 새 edge(부분 성공), 풀 수 없는 roadblock. 정확한 판정은 측정에만 쓰고 퍼저 운영은 커버리지 기준이 맞다고 봄
- Driller와의 차이: solver가 목표 분기를 타도록 계산해 정확함이 보장되고 바이트를 최소로 바꿈. HyLLfuzz는 뚫으라고 요청하고 커버리지로만 판정. "목표를 뚫는 가치"는 Driller가 보였고 LLM이 실제로 얼마나 뚫는지는 아무도 안 잼(Driller 설명은 원문 대조 전, 다음 할 일 9번)
- 원영 지적으로 퍼저 기능을 더 늘리지 않는 쪽을 제안(미결에 추가). 코드는 고치지 않음

### 2026-12-12 오후 · Claude Code (방법 3 검토)
- 5-8절 문서를 커밋(`8d69b45`, push 전). "호출 보류" 제안을 코드로 검토: 정체 중 6초마다 solver가 돌고 `FAVOR`는 점수 0인 조건부터 고르므로, 후보가 바닥나야만 호출이 줄어듦. MuJS는 4시간에 조건 289개 중 274개를 한 번씩 불러 바닥나지 않음 → MuJS에서는 효과 없음, jq는 가능성 있음
- 제외의 위험: 무작위·큐 시드 판정은 "의존"만 확실하고 "무관"은 증명 못 함. 확실한 경우는 입력을 읽기 전에만 실행된 조건뿐이라는 안을 냄(미구현)
- 측정 도구는 정확한/우연한 성공을 구별하지만, 방법 2 즉시 판정은 우연한 성공을 실패로 세는 것을 확인(미결에 추가)
- 노트북: jq 기준선 4시간 × 5회 실행 중. 코드는 고치지 않음

### 2026-12-12 낮 · Claude (Cowork 채팅, MuJS 본 실험과 후보 결과)
- **MuJS 기준선 본 실험 5회 완료**: 경로 3,294~3,795(평균 3,473), bitmap 7.79~9.09%, 호출 197~389, 전체 토큰 71만~147만. `afl` 단독 5회(2,565~2,707)와 겹치지 않음(Â12 = 1.0, p ≈ 0.008). `incidents.md` 5-8절
- **`smart` 후보 3개(각 4시간 1회)는 MuJS에서 비용을 줄이지 못함**: bitmap 7.79%까지 기준선 65만~82만 토큰, `c_m3` 94만, `c_m2`(즉시 판정) 171만, `c_m2old` 198만. 커버리지는 유지. 방법 2는 두 구성 모두 비용이 늘어 본 실험에서 빼는 쪽으로 봄. 방법 3 새 규칙의 대조(`probe_control.py --queue`)는 jq·MuJS 모두 통과
- 관찰: 전체 비용은 정체 중의 호출 빈도로 정해지는 것으로 보임. 호출을 가볍게 하거나(m2) 대상을 바꿔도(m3) 호출 수가 그대로이거나 늘어남
- **제안만 있고 결정은 없음**: 방법 3에 "호출 보류"(independent는 부르지 않고 대기, 조건당 최대 2회). **원영이 직접 더 검증하기로 했으므로, 원영이 요청하기 전에는 구현하지 말 것.** 원영과 상의할 때 5-8절의 표를 근거로 쓸 것
- 노트북: 12/12 12:35 기준 실행 중인 것 없음. jq 기준선 4시간 × 5회(`results/jq/hyllfuzz/01`~`05`)는 아직 없음(있는 5회는 `jq/afl`). `llm_input_outcome.py`도 아직 노트북에서 실행하지 않음
- 파일만 고쳤고 커밋·push는 하지 않음

### 2026-12-11 · Claude Code (LLM 입력 결과 측정 도구)
- 원영 요청으로 `tools/llm_input_outcome.py` 추가: agent 큐의 입력을 `Prober`의 정밀 경로(`get-branch`, 목표 파일로 줄인 기록)로 다시 실행해, 파일 이름에 적힌 조건에서 그때 덮이지 않았던 분기를 탔으면 정확한 성공, 아니고 AFL이 `+cov`로 반입했으면 우연한 성공, 둘 다 아니면 실패
- 호출 수와 토큰은 `llm_calls.jsonl`의 `call` 줄만 셈. `llm_io`가 있으면 방법 1 입력을 빼고, 방법 2 즉시 판정과 다시 실행한 결과가 같은지도 출력. `--tsv`로 입력별 표
- 퍼저 코드는 그대로. 테스트 `test_llm_input_outcome.py` 9개(전체 153개 통과). 공식 지표가 아니라 A의 진단 도구라서 결정 기록은 하지 않음
- 다음: 노트북에서 MuJS 기준선과 `smart` 결과 폴더에 실행

### 2026-12-10 저녁 · Claude Code (방법 2 즉시 판정)
- 원영 요청으로 6절 7번 구현: LLM 입력을 저장 직후 `Prober`로 실행해 덮이지 않은 분기를 탔는지 판정. 안 뒤집히면 같은 회차·같은 시드로 레벨 +1 재호출, 5회째 `skip`. 근거: MuJS 기준선의 입력 토큰이 전체의 85%, 프롬프트 코드 중앙값 274줄
- 로그 형식은 그대로(`result`는 AFL 기준). 방법 2가 꺼지면 원본과 같음, `M2_IMMEDIATE_VERDICT=0`이면 이전 방법 2
- `task.make_verifier`, `Attempt.verify`/`on_verified`, `prompt.save_input_to_agent_queue`가 경로를 돌려줌. 테스트 `test_immediate_verdict.py` 12개(전체 144개), `scripts/tests` 통과
- 다음: 노트북에서 MuJS `smart` m2 1시간

### 2026-12-10 오후 · Claude Code (방법 3 판별 규칙 변경)
- 원영 결정으로 5-7절 1번 구현: 규칙 `queue`(기본). 큐 시드 8개를 실행해 조건 줄의 실행 횟수와 줄 묶음이 시드와 모두 같을 때만 `independent`, 닿지 않은 시드도 "다름". `get-branch` 없음. 처음 규칙은 `PROBE_RULE=mutants`로 남김. 기준선 경로(`run_input`, `Cond_Tracker`, `task.py`)는 그대로
- `input_probe.condition_profiles`(기록 한 번 읽기로 여러 조건), `queue_seeds`, `judge_profiles`. 테스트 `test_queue_rule.py` 15개 추가, 전체 132개·`scripts/tests` 통과
- `probe_control.py --queue`: 파일별 판정과 다름의 이유(횟수/줄/미도달), 처음 규칙과의 비교, 같은 시드 두 번 실행의 차이(`unstb`), `--cond`로 조건별 상세, `--skip-mutants`로 빠르게
- `decisions.md` 1줄, `design_input_independent.md` 2절, `code_guide.md` 갱신. 다음: 노트북에서 jq·MuJS 확인

### 2026-12-10 오후 · Claude (Cowork 채팅, MuJS에서 방법 3의 문제)
- `mujs/afl/04`~`05` 완료(경로 2,684·2,672, bitmap 6.63%). MuJS `afl` 단독 5회: 경로 2,565~2,707(평균 2,658), bitmap 6.47~6.63%
- **방법 3의 기준에 문제**: `mujs/smart/m3_01`(m3, 1시간)에서 판별 14건 중 12건 `independent`(대부분 `jsparse.c`), `call` 1건, `defer` 12건, `paths_imported` 0. 무작위 변형으로 안 뒤집히는 것을 "입력과 무관"으로 보는데, roadblock은 원래 그런 분기임. `incidents.md` 5-7절에 수정 방향 5개. **본 실험 전에 고치거나 방법 3을 빼야 함, 다음 작업은 이것**
- 12/10 13:00 면담을 다녀옴. 내용은 원영에게 확인
- 파일만 고쳤고 커밋·push는 하지 않음

### 2026-12-09 밤 · Claude (Cowork 채팅, MuJS 기준선 기록)
- `mujs/hyllfuzz/pre02`(4시간): 경로 3,652, bitmap 8.69%, 호출 304건, `sync:agent` 106건 중 `+cov` 97건. `afl` 단독 4시간(경로 2,565~2,707, bitmap 6.47~6.59%)을 뚜렷하게 넘음. `incidents.md` 새 2-4절
- jq와 성격이 반대: MuJS는 호출의 약 32%가 `+cov` 반입, jq는 약 1.3%. **MuJS를 주 대상, jq를 보조 대상으로 하는 구성을 제안(정우 동의 필요, 미결)**
- 팀 Max 계정의 주간 한도는 월요일 10:00 초기화. 본 실험 기간 안에 12/14(월) 초기화가 있어, 그 전후로 실행을 나누면 한도 여유가 생김
- 노트북 실행 중: `mujs/afl/04`~`05`(12/9 21:20 시작, 12/10 05:20쯤 종료, `~/afl_mujs.log`). 끝나면 `afl` 단독이 5회
- 12/10 할 일: MuJS에서 `smart`(m3) 1시간, 방법 2 즉시 판정과 호출 즉시 기록, 13:00 면담(추가 지표·두 대상 구성·최종 평가 기준), 정우와 본 실험 구성 확정, 밤에 본 실험 시작

### 2026-12-09 밤 · Claude Code (빠른 확인 수정의 노트북 확인 기록)
- 원영이 노트북에서 `probe_control.py`를 5-5절과 같은 조건으로 실행. 줄인 기록의 `get-branch` 결과가 전체 기록과 3,181/3,181 일치(평균 10.64초 → 0.75초)
- 빠른 확인 64/64 일치. 예전 규칙이면 57/64로, 5-5절의 7건이 모두 부분집합 때문이었음을 확인. 후보 1개 평균 2.13초, 최대 5.35초(`jv_parse.c:785`, 원인 미확인)
- `incidents.md` 5-6절에 표, `decisions.md`에 확정 한 줄, `design_input_independent.md` 갱신
- 다음: 이 브랜치로 `smart` m3(필요하면 m1) 30분 실행해 판별 시간과 `defer` 수 확인, `feat/fast-branch-check` PR

### 2026-12-09 밤 · Claude Code (빠른 확인 수정)
- `incidents.md` 5-5절 1~3번 구현: "시드와 같음"을 부분집합 → 완전히 같음으로(`Prober.taken`), 정밀 확인의 `get-branch`에 목표 조건의 파일 줄만 남긴 기록을 넘김(`input_probe.trim_trace`, `TRIM_TRACE=0`으로 끔). 기준선 경로는 그대로
- 근거: `autobug`의 `summarizeTrace`는 조건의 분기를 그 조건 안의 줄로만 정하고, 소스 파일은 기록에 나온 것만 읽음. 그래서 결과는 같고 시간만 줄어야 하는데, 실제로 같은지는 노트북에서만 확인 가능
- `probe_control.py`: 불일치마다 결정 방식·새 답·옛 규칙 답·정밀 답·줄 묶음 차이 출력, 전체 기록과 줄인 기록의 결과 비교·시간 출력(2단계). 가짜 프로그램에서 옛 규칙의 반복문 오류를 재현함
- 테스트 117개 통과(새 5개), `scripts/tests` 12개 통과. 문서 커밋 `ec18e20`, 코드·문서 커밋 후 브랜치 push
- 다음: 노트북에서 `probe_control.py` 재실행 → 64/64와 후보당 3초 이하면 `smart` m3·m1 짧은 실행, 아니면 결과를 `incidents.md` 5-5절에 기록하고 다음 단계(5-4절 4번)

### 2026-12-09 오후 · Claude (Cowork 채팅, 노트북 검증 결과)
- **빠른 확인에 결함**: `probe_control.py` 대조에서 64건 중 7건이 정밀 경로와 불일치(`jv_parse.c:157` 5/8, `:669` 2/8, 모두 `get-branch` 없이 낸 답). 입력을 읽는 반복문의 조건은 7/8이 `get-branch`로 넘어가 93~126초로 효과 없음. `incidents.md` 5-5절에 표와 수정 방향 3개. **본 실험 전 수정 필수, 다음 작업은 이것**
- 방법 3 양성 대조는 통과: 조건 374개 중 `dependent` 15(그중 `jv_parse.c` 10), `independent` 321(`compile.c`, `lexer.c`, `linker.c` 등)
- `smart/fc_m3_01`(jq, m3, 30분): 판별 2건, 27.6초·28.9초(12/4에는 약 2분). 위 결함 때문에 판정 자체는 근거로 쓰지 않음
- MuJS: `afl` 4시간 × 3회 완료(경로 2,565~2,707, bitmap 6.47~6.59%, 1시간 값 2,119~2,276 / 6.47~6.54%). `hyllfuzz/pre01` 1시간: 호출 5건(`solved` 2, `unsolved` 2, `error` 1), `sync:agent` 2건 모두 `+cov`, 경로 2,045, bitmap 6.53%. jq(628건 중 `+cov` 8)와 성격이 반대
- 노트북: 브랜치 `feat/fast-branch-check`(`b99bf5c`), WSL에 Tailscale 설치(맥에서 `ssh wonyo@...`로 원격 접속), `~/.curlrc`와 apt에 IPv4 강제 설정
- 파일만 고쳤고 커밋·push는 하지 않음

### 2026-12-08 밤 · Claude Code (빠른 분기 확인 구현)
- `incidents.md` 5-4절 1~3번 구현: `input_probe.Prober`가 시드와 후보의 기록에서 조건 줄 뒤 같은 함수 안의 줄 3개를 비교하고, 달라진 후보만 `get-branch`로 확정. 조건 줄에 도달하지 않은 후보는 `get-branch` 없이 "도달 못함"
- 방법 3(`check`)과 방법 1(`find_flip`)에 적용. `run_input`, `Cond_Tracker`(기준선), 방법 5는 그대로. `FAST_BRANCH_CHECK=0`으로 끔. 방법 2의 즉시 판정은 코드가 아직 없어 구현 때 `Prober`를 쓰면 됨
- 테스트 `test_fast_check.py` 22개(전체 112개 통과, `scripts/tests` 12개 통과). 맥에서 가짜 기록 210만 줄의 줄 뽑기 0.32초
- 커밋·push 전. 다음: 노트북에서 방법 1·3의 후보 시간을 다시 재기(예상 후보 1개 약 1.5초)

### 2026-12-08 저녁 · Claude (Cowork 채팅, 14초 측정과 MuJS 준비)
- `probe_timing.py` 측정(노트북, 입력 10개): `get-branch` 11.15초 / 실행 1.19초 / 합계 12.41초. 병목은 분석 단계. `incidents.md` 5-4절에 수치와 수정 방향
- **다음 작업(원영 승인, 미구현)**: 빠른 분기 확인. 기록에서 목표 조건의 줄만 찾아 비교하고, 달라진 후보만 `get-branch`로 확정. 방법 1·2·3의 후보 확인에만 적용, 기준선 경로는 그대로. 원영이 직접 설명할 수 있어야 하므로 동작 설명을 함께 남길 것
- 두 번째 대상 후보 MuJS(논문 향상 폭 +49%): 노트북의 `/subjects/mujs`(AFL용), `/subjects/mujs-ori`(추적용), `AutoBug/mujs.autotrace` 빌드 완료. `scripts/targets/mujs.env` 추가(노트북에는 같은 내용을 손으로 만들어 둠, gcovr 빌드는 아직). `afl` 5분 시험 정상(초당 약 2,200회, 경로 631개)
- 노트북 실행 중: `results/mujs/afl/01~03`(4시간 × 3회, 12/8 18:50 시작, 12/9 06:50쯤 종료, 로그 `~/afl_mujs.log`). 노트북은 `4a91fb7` 상태
- 12/9 할 일: MuJS에서 `hyllfuzz` 1시간을 돌려 `afl` 단독과 비교(대상 추가 판단), 빠른 확인 구현·재측정, 방법 2 즉시 판정, 방법 3 양성 대조. 중간 발표에서 받은 질문 9개는 팀 Max 계정 채팅의 기억에 있음(모델 차이의 신빙성, 기준선 비교의 증명력, 지표의 근거, 프롬프트 엔지니어링 이상일 것, 데모 영상 등)
- 파일만 고쳤고 커밋·push는 하지 않음

### 2026-12-08 · Claude (Cowork 채팅, `afl` 단독 본 실험 기록)
- `afl/01`~`05`(jq, 4시간 × 5회, 12/7 16:41~12/8 12:40) 5회 모두 `exit=0`. 경로 882~998개(평균 950), bitmap 5.62~5.63%. `incidents.md` 1절 표와 새 2-3절
- 기준선(`hyllfuzz/pre02`)의 4시간 값(955개, 5.63%)이 `afl` 단독의 범위 안에 있음. jq에서는 전체 커버리지로 LLM의 효과가 구분되지 않음. 기준선의 LLM 입력 16개 중 `+cov` 8개
- 12/7 중간 평가 뒤 전체 피드백: AI로 만든 발표 자료와 대본 낭독 금지(감점), 데모 시연 필요, 시간 엄수, 결과물의 난이도·실용성 평가. 최종 발표는 12/17
- 미결(정우 동의 필요): 본 실험 규모 4시간 × 5회 확정, LLM 기여를 직접 세는 지표 추가, 두 번째 대상 MuJS 추가
- 파일만 고쳤고 커밋·push는 하지 않음. 다음: 노트북에서 `probe_timing.py`로 14초의 구성 측정(Draft PR #37), MuJS 빌드

### 2026-12-05 · Claude Code (기준선 6시간 실행 기록)
- `hyllfuzz/pre02`(12/5 01:57~07:57, 집 유선, netlog `FAIL` 0건)를 `incidents.md` 1절과 새 2-2절에 기록. 결과 원본은 `results_1205.tar.gz`로 정우에게 전달
- 호출 628건(처음 1시간 18건, 정체 구간 30분당 46~82건), `solved` 2건인데 `sync:agent` 16건 → 판정 지연 문제가 6시간에서도 재현
- 필터·명령행 쪽 파일(`compile.c`, `main.c` 등)이 호출의 약 37%(파일 이름으로 본 추정): 방법 3이 줄이려는 몫의 근거
- 한도: 6시간 1회가 주간 한도의 약 10%로 추정. 본 실험 규모 조정을 정우와 정할 항목에 추가. 코드 수정은 12/8 시험 이후 재개

### 2026-12-04 · Claude (Cowork 채팅, 방법 1 단독 실행 기록)
- `smart/m1_02`(m1만, 1시간, 핫스팟): `dict` 3건 모두 no flip(후보 12·32·20개에 167·439·278초), `call` 4건 중 2건은 네트워크 오류. `incidents.md` 5-3절
- 방법 1·2·3의 문제가 "입력 하나의 실행 확인에 약 14초"라는 같은 시간에서 나옴. 원인 측정을 6절에 추가(가장 먼저 할 일)
- 핫스팟에서 16:00~16:24 사이에 인터넷이 통하지 않음. 무선 연결 해제 기록은 없음, 원인 미확인. LLM을 쓰는 실행은 집의 네트워크에 유선으로만 돌리기로 함(`experiment_machine.md` 3절)
- 파일만 고쳤고 커밋·push는 하지 않음. 다음: 집에서 기준선 6시간(`hyllfuzz/pre02`), 맥에서 14초의 원인 측정 명령

### 2026-12-04 · Claude Code (방법 2 단독 실행 분석, 사고 3)
- `smart/m2_01`(m2만, 1시간): 호출 27건 모두 레벨 0, 확장·`skip` 0건. 원인은 판정 지연(600초 + 시드 분석 한 바퀴)과, 입력을 만든 조건이 점수 -1이 되어 `FAVOR` 선택에서 다시 뽑히지 않는 것. `incidents.md` 5-2절, 6절 7번
- 사고 3: 카페 와이파이 끊김. 방법 2를 끈 실행(m1만, 기준선)은 끊긴 동안 조건이 영구히 지워질 수 있음을 코드로 확인
- `experiment_runbook.md` 5·6·8절을 `incidents.md`에 맞춰 갱신, `incidents.md` 6절 6번(PR #24) 완료 표시
- 정우와 합의: 원본 정체 판정은 고치지 않고 분석에서 초기 호출을 분리(B2 `--exclude-first-sec`). 로그에 정체 판정 시각을 넣는 안을 제안함. 결정 기록은 아직

### 2026-12-04 · Claude (Cowork 채팅, 실행·사고 기록)
- 12/3~12/4 오전의 실행 6건과 사고 2건을 `project_docs/incidents.md`에 기록하고 문서 목록에 추가. 노트북의 커밋은 `4a91fb7`(PR #29 이전)
- 기준선 1시간(`hyllfuzz/pre01`): 호출 16건, 입력 46,330 / 출력 10,453 토큰. 기록이 판정 뒤에 쓰여 종료 직전에는 3건만 있었고, 16건 모두 `unsolved`인데 `paths_imported`는 2
- `afl` 6시간 실행이 `run_one.sh`만 중단되어 약 10.9시간 돌았음(사고 1). 경로 수는 약 2시간 이후 정체(852 → 878, 3시간 30분간)
- `smart` 1시간(`smart/pre02`, m1,m2,m3): 호출 0건, `defer` 10건. 방법 3이 11개 중 10개를 independent로 판정, dependent 0건. 판별 1회에 약 2분. 방법 1·2는 실행되지 않음
- 파일만 고쳤고 커밋·push는 하지 않음. 다음: `incidents.md` 6절의 5번(방법 3 양성 대조), 1번(`run_one.sh` 중단 신호 처리)부터

### 2026-12-03 · Claude Code (`hyllfuzz` 10분 실행 분석)
- 첫 agent 실행(`jq-hyllfuzz-00`) 결과를 코드와 대조해 `experiment_runbook.md` 6절에 기록. 호출 3건 모두 시작 직후의 잘못된 정체 판정
- 원본 버그 3개 확인: 첫 경로 전 `last_path` 0, 감시 루프가 코어 하나를 계속 씀, JSON 답이 dict로 읽혀 깨짐. 두 비교군에 똑같이 고치기로 원영 결정
- 측정 위험: AFL이 agent 입력을 늦게 가져가면 600초 판정에서 `unsolved`가 됨. 1시간 예비 실행에서 가져오기 지연을 확인한 뒤 정우와 판정 기준 논의

### 2026-12-03 · Claude Code (정우 리뷰 반영: 종료 코드, 모델 ID)
- 정우의 `eval/REVIEW_REPORT.md` 중 A 담당 항목 처리. PR #24(`m5`)는 정우 승인 상태로 머지(충돌 없었음)
- `run_one.sh`: 시간 뒤 강제 종료하거나 `run.py`가 0이 아닌 코드로 끝나면 종료 코드 3. 테스트 3개 추가(12개 통과). 인터페이스 변경이라 정우 승인 대기 PR
- 모델 이름 혼용: A안(정확한 모델 ID로 고정)으로 결정. 노트북의 실제 실행 로그에서 ID, `modelUsage` 키 수, 실패 출력을 확인한 뒤 구현
- 남은 리뷰 항목(A): `end_ts` 초 단위와 queue 수정 시각 정밀도 불일치. B6의 실제 시간 묶음 기준은 정우와 정할 일

### 2026-12-03 · Claude (Cowork 채팅, 운영 안내 문서)
- 실험 중에는 팀 Max 계정을 실험에만 쓰고, 맥의 개발과 질문은 개인 Pro 계정으로 하기로 함. 채팅의 기억은 계정을 넘어가지 않으므로 넘길 내용을 `project_docs/experiment_runbook.md`에 정리
- 본 실험을 앞당기는 순서(기준선 먼저)를 검토 중. 아직 결정으로 기록하지 않았고, `eval_tasks.md`의 기한을 바꾸려면 정우 승인 필요
- 다음: 노트북에 `claude` 설치·로그인 → `llm_client.py` 단독 호출 → `hyllfuzz` 10분 → 1시간 예비 실행

### 2026-12-03 · Claude (Cowork 채팅, 실험 환경 구성)
- 실험 노트북에 WSL2(Ubuntu 22.04.5, 프로세서 8개·메모리 16GB)를 설치하고 AFL, AutoBug(e9patch), jq 두 벌을 빌드. `AutoTrace instrument` 100% 통과
- 첫 실제 실행: `run_one.sh afl jq ~/results/jq/afl/00 300` 성공. 301초에 종료, `run_meta.json` 정상, `execs_per_sec` 670.92, `paths_total` 263
- 환경과 기준 속도를 `experiment_machine.md` 2절에 기록. 파일만 고쳤고 커밋·push는 하지 않음
- 다음: 노트북에 `claude` 설치와 실험 계정 로그인 → `hyllfuzz` 10분 → 1시간 예비 실행(12/4)

### 2026-12-03 · Claude (Cowork 채팅, 실험 장비 기록)
- 실험용 노트북 확보(ASUS TUF Dash F15, i7-12650H, RAM 32GB, x64). 사양과 통제할 것을 `project_docs/experiment_machine.md`에 기록하고 문서 목록에 추가
- 환경 구성 방향: Docker 대신 WSL2의 Ubuntu 22.04에 `benchmark/jq/Dockerfile`과 같은 순서로 직접 설치(Dockerfile에는 `claude`가 없고 `hyllfuzz/`를 복사해 넣는 구조라서). 아직 결정으로 기록하지 않음
- 정하지 않은 것: 비교군을 같은 코어에 고정할지(성능·효율 코어 혼합)
- 파일만 고쳤고 커밋·push는 하지 않음(이 도구에서는 GitHub에 접근할 수 없음)

### 2026-12-03 · Claude Code (코드 안내서)
- 원영 요청으로 `project_docs/code_guide.md` 작성: 전체 구조, 용어, 실행 흐름, 정체 한 번의 처리 과정과 방법 1~5가 끼어드는 곳, 파일별 역할(원본/수정/새), 설정값, 테스트, 도구, 원본의 알려진 동작
- `AGENTS.md`와 문서 목록에 안내서를 연결. 코드 구조가 바뀌면 함께 고치기로 함

### 2026-12-03 · Claude Code (방법 5 1단계)
- 원영이 프롬프트 변경을 허락해 방법 5 추가: 답 형식 두 문장만 "`generate(rng)` 프로그램을 써라"로 바꿈
- `generator.py`: 프로그램을 격리 프로세스에서 32번 실행, 16개를 직접 확인해 새 분기를 타는 입력 하나만 넣음. 로그 형식 그대로
- 설계 문서 `design_generator.md`(안전 장치, 2단계 재사용 계획). 테스트 11개. `run_one.sh`의 `m5`는 정우 승인 PR로 분리

### 2026-12-03 · Claude Code (방법 4 구현)
- `lookahead.py`: 조건 줄 다음부터 함수 끝까지(중괄호 깊이로 찾음, 최대 30/60/120줄)를 slice 뒤에 붙이고, 켜졌을 때만 프롬프트에 한 문장 추가
- 테스트 7개 추가(전체 79개). 측정 전에 구현했으므로 Linux 기준선 측정 뒤 줄 수 조정
- 원영 제안: LLM이 입력 생성 프로그램을 쓰게 하는 방식 검토 시작

### 2026-12-03 · Claude Code (방법 4 재정의, 측정 도구)
- PR #16(방법 1)을 정우 승인 후 머지
- 방법 4의 원래 의도(막힌 곳 근처에 막힌 곳이 더 있음, Driller)를 확인하고 "근처에서 이어질 검사까지 한 번에 넘기기"로 재정의. 방법 4가 켜졌을 때만 프롬프트 한 문장 추가를 허락받음
- `tools/roadblock_neighbors.py`: 기준선 로그에서 줄줄이·나란히 막힘의 호출 비율을 셈. 설계 초안 `design_lookahead.md`

### 2026-12-03 · Claude Code (방법 1 구현)
- `dict_stage.py`: 원본 slice에서 상수를 뽑아(분기 줄 먼저) 시드 구조에 맞춰 후보를 만들고 `input_probe.run_input`으로 직접 확인. 뒤집히면 agent queue에 넣고 LLM 생략
- 따로 실험: `--methods m1`, 퍼저 없이 `dict_stage.py --slice --seed`, 기준선 기록으로 효과 상한을 재는 `tools/dict_upper_bound.py`와 `run_one.sh`의 `SAVE_LLM_IO=1`
- `log_format.md`에 `decision: "dict"` 추가(인터페이스 변경, 정우 승인 후 머지). `eval/fixtures/`는 B 폴더라 손대지 않음
- 원본 루프가 시드 하나뿐인 조건에서 쉬지 않고 재호출하는 동작을 테스트 중 발견. 기준선이라 고치지 않음

### 2026-12-03 · Claude Code (방법 3 구현)
- 실험을 앞당기려고 구현 순서를 3 → 1 → 4로 정하고 방법 3부터 구현
- `input_probe.py`: 후보 입력을 AutoTrace 빌드로 실행해 분기 결과를 읽는 공용 도구(방법 1도 사용)와 방법 3 판별. `autobug`는 `BRANCH.dump` 충돌을 피하려고 임시 폴더에서 실행
- 설계 문서 `design_input_independent.md`, `AGENTS.md` 방법 3 문구, `decisions.md` 2줄. 테스트 14개(가짜 프로그램·가짜 `autobug`로 실제 하위 프로세스 실행)
- 정우에게 방법 1의 `decision: "dict"` 추가 승인 요청 메시지 초안 작성

### 2026-12-03 · Claude Code (방법 2 구현)
- 결정 4개를 추천안으로 확정하고 `decisions.md`에 기록
- `roadblock_state.py` 추가, `task.py`(레벨별 slice, `run_escalating`), `prompt.py`(`context_level` 기록, 결과 알림), `llm_log.py`(판정 콜백), `globals.py`(설정, 선택 제외) 수정. 프롬프트 문구는 그대로
- 단위 테스트 16개 추가(레벨, 세는 실패, skip, 재선택 금지, 환경 오류 대기, 꺼졌을 때 원본과 같음, 스레드). 전체 40개 통과
- 남은 것: Linux 실제 실행에서 레벨별 해결률 확인 후 레벨 표 조정

### 2026-12-03 · Claude Code (정우 합의 기록, 방법 2 설계안)
- PR #12(AFL 2.57b 고정, `run_one.sh`)를 사후 승인 조건으로 머지
- 정우와 합의: 퍼저 안/밖 분담, 판정 기준(비용 30%, 커버리지 95%), 승인 없이 머지한 PR의 사후 수용. `decisions.md`에 3줄
- 방법 2 설계안 2차(`design_context_escalation.md`): 원본의 조건 제거 규칙과 충돌, 결과 대기 중 재선택, 환경 오류 반복, 해결 뒤 초기화를 반영. 결정 4개 대기

### 2026-12-02 · Claude Code (기반 퍼저 AFL 2.57b 고정)
- PR #10(AFL++ 확정) 머지 후 AFL++ 전환을 PR #11로 구현했으나, CmpLog가 비교에 섞이는 문제·기준선 변경·미확인 위험·일정 때문에 AFL 2.57b 유지로 결정. PR #11은 닫고 브랜치는 남김
- 근거 문서 `project_docs/design_base_fuzzer.md` 작성(대안 비교, 결정 이유, AFL++ 이식에서 확인한 사실, 약점과 대응, 다시 검토할 조건)
- PR #10의 문서 변경을 되돌리고 `AGENTS.md`에 "기반 퍼저" 절(AFL 2.57b 고정) 추가, `decisions.md`에 4줄 기록
- PR #11에서 퍼저와 무관한 부분만 가져옴: `scripts/run_one.sh`, `run.py --no_agent`/`--run_id`. 기준 문서 변경이라 정우 승인 후 머지

### 2026-12-02 · Claude (Cowork 채팅, 기반 퍼저 정정)
- 기반 퍼저를 **AFL++로 확정**(단계적 전환에서 변경). `AGENTS.md`에 "기반 퍼저" 절 추가, 방법 1은 CmpLog로 고정하고 slice 사전 단계는 쓰지 않음
- `evaluation_metrics.md`(비교군, 통제 조건, `run_meta.json`, 보조 실험)와 `eval_tasks.md`(`fuzzer_stats`, `plot_data`의 형식 기준)를 AFL++로 고침. `decisions.md`에 3줄 기록
- 남은 일: AFL++ 전환 작업("다음 할 일" 10번)과 fixtures의 두 파일 교체. 파일만 고쳤고 커밋·push는 하지 않음

### 2026-12-02 · Claude Code (로그 필드, fixtures)
- PR #7(분담·지표), #8(정우 계정 `HelloWorld978`) 머지. #8은 계정 이름만이라 승인 없이 예외로 머지
- `evaluation_metrics.md` 10.1절의 필드 3개를 `llm_client.py`, `llm_log.py`, `prompt.py`, `log_format.md`, 테스트에 반영. `context_level`은 방법 2 전까지 항상 `null`
- `eval/fixtures/results/jq/smart/01/` 작성: 12줄 로그(solved·unsolved·error·skip·defer), AFL 2.57b 형식 stats·plot_data, queue 10개, `run_meta.json`, `queue_times.tsv`. 기대 비용 0.027426달러를 README에 기록
- 사용자 결정으로 정우의 승인 없이 머지(확정 기준의 구현과 첫 제공이라는 이유로 `decisions.md`에 기록)

### 2026-12-02 · Claude (Cowork 채팅)
- 혼자 진행에서 2인 분담으로 다시 변경: 경계는 퍼저 안(A, `hyllfuzz/`)과 밖(B, `eval/`, `dashboard/`). `AGENTS.md`에 "역할 분담과 담당 폴더" 규칙 추가, `decisions.md`에 3줄 기록
- `project_docs/eval_tasks.md` 작성: 담당 간 인터페이스, B의 작업 6개(실행 방법, 완료 기준, 기한), 중간 평가 전 계획
- `project_docs/evaluation_metrics.md` 작성: 평가 설계 보고서 초안을 저장소 결정과 맞추고 근거를 붙임. 지표 정의, 사전 판정 기준, 인터페이스(로그 필드 3개, 출력 폴더, `run_meta.json`, `run_one.sh`), 실험 규모
- 파일만 고쳤고 커밋·push는 하지 않음. 방법 2의 결정 4개는 아직 대기 중

### 2026-12-02 · Claude Code (방법 2 계획)
- 원본의 slice 방식(`--window 10`, 선언 포함, 1000토큰 고정)과 조건·시드 선택 루프를 확인
- 방법 2 계획 수립: 문맥 레벨 0→1(원본)→2, roadblock별 횟수·레벨·대기 상태, 환경 오류는 세지 않음, 결과 대기 중 재선택 금지, 5회 후 skip 기록
- 계획은 `project_docs/design_context_escalation.md`(초안), 결정 4개 대기 중

### 2026-12-02 · Claude Code
- `claude -p` 교체와 호출 기록 구현, 테스트, PR #5로 머지
- 팀 공유 체계(AGENTS.md, git 훅, 알림)를 만들었다가, 계정·도구 차이로 조율 부담이 커서 혼자 진행하기로 결정. 장치는 유지
- 퍼저는 AFL 2.57b로 시작(AFL++는 나중에 가능성 확인), 방법 1은 AFL에서는 slice 상수 사전, AFL++에서는 CmpLog
- 이 세션의 프롬프트는 `project_docs/sessions/2026-12-02_prompts.md`에 로컬로만 저장(저장소에는 안 올라감)
- Claude Code와 Cowork가 같은 상황을 보도록 이 인계 파일을 만듦
