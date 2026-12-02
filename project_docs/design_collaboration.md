# 설계: 계정과 도구가 달라도 규칙과 문서를 공유하는 방식

- 상태: 구현 완료 (2026-12-02)
- 관련 결정: `decisions.md`의 "계정 구성", "공유 방식 (도구 무관)", "Docs 사본"

## 한 줄 요약

팀원마다 계정과 AI 도구가 다르므로, 공유할 것은 모두 **git 저장소 파일**로 두고, 확인은 **git 훅과 GitHub Actions**가 합니다. AI 도구별 설정은 저장소 파일을 가리키기만 합니다.

## 1. 배경

- 코딩: 각자 개인 계정(Claude Pro + Claude Code, OpenAI + Codex)
- 실험: 팀 Max 계정 (`claude -p` 호출 전용)
- 처음 만든 장치는 Claude Code 전용이었습니다. `CLAUDE.md`의 규칙, Claude Code 훅의 push 확인, Claude Docs 사본은 Codex에서 동작하지 않습니다.
- 개인 계정끼리는 Claude Docs와 Projects를 함께 편집할 수 없고, Codex는 Claude 문서에 접근하지 못합니다.

## 2. 원칙

1. **공유 장소는 저장소 하나**: 규칙, 문서, 결정 기록이 모두 git에 있습니다. main에 머지된 내용이 공식 기준입니다.
2. **확인은 도구가 아니라 git이**: Claude, Codex, 터미널 어디서 push하든 같은 git 훅이 돕니다. PR에서는 GitHub Actions가 한 번 더 확인합니다.
3. **도구별 파일은 얇게**: 규칙 원본은 `AGENTS.md` 하나입니다. `CLAUDE.md`는 `@AGENTS.md`로 불러오고 Claude 전용 내용만 더합니다.

## 3. 구성

```mermaid
flowchart LR
  subgraph Repo[GitHub 저장소]
    A[AGENTS.md<br/>공통 규칙]
    C[CLAUDE.md<br/>@AGENTS.md]
    D[project_docs/<br/>decisions.md, 설계 문서]
    S[scripts/<br/>check_decision_log.sh<br/>new_decisions.sh<br/>setup.sh]
    H[.githooks/<br/>pre-push, post-merge]
    W[GitHub Actions<br/>decision-log]
  end
  CC[Claude Code] -->|읽음| C --> A
  CX[Codex] -->|읽음| A
  CC -->|세션 시작| S
  CX -->|AGENTS.md 지시| S
  H --> S
  W --> S
```

## 4. 작업 흐름

1. **처음 한 번**: clone 후 `scripts/setup.sh` → `core.hooksPath = .githooks`
2. **작업 시작**: `scripts/new_decisions.sh`가 `origin/main`을 가져와, 내 브랜치에 없는 결정 기록 줄을 보여 줍니다. 공용 훅이 꺼져 있으면 경고합니다.
3. **작업 중**: 결정을 정하거나 바꾸면 `decisions.md` 표에 한 줄(작성자는 `git config user.name`). 설계가 바뀌면 설계 문서도 고칩니다.
4. **push**: `.githooks/pre-push`가 push하는 범위에 `decisions.md` 변경이나 `No-Decision-Change:` 트레일러가 있는지 확인합니다. 없으면 push가 막힙니다.
5. **PR**: GitHub Actions `decision-log`가 PR 범위(base..head)를 같은 스크립트로 확인합니다.
6. **pull**: `.githooks/post-merge`가 새로 들어온 결정 줄을 보여 줍니다.

## 5. 이전 방식과 달라진 점

| 이전 | 지금 | 이유 |
|---|---|---|
| 규칙 원본이 `CLAUDE.md` | `AGENTS.md` (`CLAUDE.md`는 불러오기) | Codex는 `AGENTS.md`를 읽음 |
| push 확인: Claude Code PreToolUse 훅 (jq 필요) | git `pre-push` 훅 + GitHub Actions (jq 불필요) | 어떤 도구로 push해도 적용 |
| 새 결정 알림: Claude Code 세션 시작 훅 | `scripts/new_decisions.sh` (Claude는 세션 시작 때 자동, Codex는 지시) + `post-merge` 훅 | 도구 무관 |
| Docs 사본도 함께 갱신 | 갱신 중단, 저장소만 기준 | Docs는 Max 계정 소유라 다른 계정·도구에서 못 고침 |
| 결정 기록에 작성자 없음 | 작성자 열 | 누가 정했는지 남기기 위해 |

## 6. 한계

- git 훅은 각자 `scripts/setup.sh`를 실행해야 켜집니다. 빠뜨리면 push 때는 확인이 안 되지만, PR에서 GitHub Actions가 잡고 `new_decisions.sh`가 경고합니다.
- Codex가 작업 시작 때 `new_decisions.sh`를 실행하는지는 `AGENTS.md` 지시에 달려 있습니다(강제 장치 없음). `post-merge` 훅이 pull 시점에 보완합니다.
- 실시간 동시 편집은 없습니다. 공유 시점은 push(브랜치)와 머지(main)입니다.
- `git push --no-verify`로 훅을 건너뛸 수 있습니다. 이 경우에도 PR 검사가 남습니다.

## 7. 확인한 것

- `pre-push`: 결정 기록이 없는 커밋 push는 막히고, `decisions.md` 변경이나 트레일러가 있으면 통과. 새 브랜치는 `origin/main` 기준. 태그 push는 통과.
- `new_decisions.sh`: 가짜 원격에서 팀원이 main에 결정을 추가한 상황을 재현해, 그 줄이 표시되는 것을 확인. 훅이 꺼져 있으면 경고.
- `post-merge`: pull로 들어온 결정 줄이 표시되는 것을 확인.
- GitHub Actions는 PR을 올린 뒤 실제 결과로 확인합니다.
