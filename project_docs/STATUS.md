# 현재 상황 (작업 인계 파일)

이 파일은 **어떤 도구로 작업하든(Claude Code, Claude for Mac의 Cowork, 일반 채팅) 같은 상황을 이어 가기 위한 인계 파일**입니다.

- 작업을 시작할 때: 이 파일과 `AGENTS.md`를 먼저 읽습니다.
- 작업을 마칠 때: 아래 "지금 하고 있는 일", "다음 할 일", "최근 작업 기록"을 갱신합니다. 결정은 `project_docs/decisions.md`에 따로 기록합니다.
- 이 파일은 "지금 어디까지 왔나"를 적는 곳이고, 결정의 근거는 `decisions.md`, 규칙은 `AGENTS.md`에 있습니다.

마지막 갱신: 2026-12-02, Claude Code (toz-210)

## 한 줄 요약

HyLLfuzz(AFL 2.57b + LLM agent)를 기준선으로, LLM 호출 비용(1순위)을 줄이고 분기 커버리지(2순위)를 유지하는 Smart Fuzzer를 혼자 개발 중입니다. LLM 호출을 `claude -p`(Sonnet)로 바꾸고 모든 호출을 기록하는 작업까지 끝났고, 다음은 비용 절감 방법 2입니다.

## 지금 하고 있는 일

- 없음 (방법 2 구현 계획을 세우기 전)

## 다음 할 일

1. 방법 2 구현 계획 세우기: 최소 문맥으로 호출, 실패하면 문맥 확장, roadblock당 재시도 5회 상한, 상한에 닿으면 skip. 규칙상 계획을 먼저 보여 주고 승인 후 수정
2. 평가 지표 조사와 정의(`project_docs/evaluation_metrics.md`)
3. AFL++ 연결 가능성 짧게 확인(대상 하나로 agent sync가 되는지)
4. Linux에서 퍼저 전체 실행, 실제 한도 초과 출력 형식 확인

## 완료된 것

- HyLLfuzz를 팀 저장소(`toz-210/P_project`)에 올림. 원본은 태그 `baseline-original`(`2f78457`)
- OpenAI 호출 → `claude -p`(Sonnet): `hyllfuzz/agent/llm_client.py`. 어떤 실패에도 퍼저가 멈추지 않음
- 모든 호출 기록: `hyllfuzz/agent/llm_log.py` → `<out>/agent/llm_calls.jsonl`(`project_docs/log_format.md`)
- 단위 테스트 22개(`python3 -m unittest discover hyllfuzz/agent/tests`), 실제 호출 1회, SIGTERM 종료 확인
- 규칙은 `AGENTS.md`, push 전 결정 기록 확인(git 훅 + GitHub Actions), pull·세션 시작 때 새 결정 알림
- PR #5로 전부 `main`에 머지(`a8b4021`)

## 아직 정하지 않은 것

- 방법 3 판별 방식: CmpLog 기록(AFL++ 수정 필요) 또는 입력 바이트를 바꿔 실행해 분기 결과가 변하는지 보기
- 방법 2와 4를 함께 쓸 때 재시도 5회를 roadblock 단위로 셀지, 묶음 단위로 셀지
- 평가 지표 정의
- 대시보드 비용 표시: 토큰만, 또는 API 단가로 계산한 추정 비용도 함께
- 원본 `signal_handler` 버그(SIGINT 때 TypeError)를 고칠지

## 최근 작업 기록

새 기록을 맨 위에 추가합니다. 한 번의 작업마다 3~5줄로 적습니다.

### 2026-12-02 · Claude Code
- `claude -p` 교체와 호출 기록 구현, 테스트, PR #5로 머지
- 팀 공유 체계(AGENTS.md, git 훅, 알림)를 만들었다가, 계정·도구 차이로 조율 부담이 커서 혼자 진행하기로 결정. 장치는 유지
- 퍼저는 AFL 2.57b로 시작(AFL++는 나중에 가능성 확인), 방법 1은 AFL에서는 slice 상수 사전, AFL++에서는 CmpLog
- 이 세션의 프롬프트는 `project_docs/sessions/2026-12-02_prompts.md`에 로컬로만 저장(저장소에는 안 올라감)
- Claude Code와 Cowork가 같은 상황을 보도록 이 인계 파일을 만듦
