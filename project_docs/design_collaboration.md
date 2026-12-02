# 설계: 계정과 도구가 달라도 규칙과 문서를 공유하는 방식

- 상태: 구현 완료 (2026-12-02)
- 2026-12-02: 프로젝트를 혼자 진행하기로 바뀌었습니다. 장치는 그대로 두며, 혼자 쓸 때도 결정 기록과 push 확인은 동작합니다.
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
    S[scripts/<br/>check_decision_log.sh<br/>new_decisions.sh<br/>shared_changes.sh<br/>setup.sh]
    H[.githooks/<br/>pre-push, post-merge, post-rewrite]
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
2. **작업 시작**: `scripts/new_decisions.sh`가 `origin/main`을 가져와, 내 브랜치에 없는 결정 기록 줄과 바뀐 공유 파일(`AGENTS.md`, `CLAUDE.md`, `project_docs/`) 목록을 보여 줍니다. 규칙 파일이 바뀌었으면 새 규칙을 읽고 따르라고 AI에게 지시합니다. 공용 훅이 꺼져 있으면 경고합니다.
3. **작업 중**: 결정을 정하거나 바꾸면 `decisions.md` 표에 한 줄(작성자는 `git config user.name`). 설계가 바뀌면 설계 문서도 고칩니다.
4. **push**: `.githooks/pre-push`가 push하는 범위에 `decisions.md` 변경이나 `No-Decision-Change:` 트레일러가 있는지 확인합니다. 없으면 push가 막힙니다.
5. **PR**: GitHub Actions `decision-log`가 PR 범위(base..head)를 같은 스크립트로 확인합니다.
6. **pull**: merge 방식이면 `.githooks/post-merge`, 내 커밋이 있는 상태의 rebase 방식이면 `.githooks/post-rewrite`가 새로 들어온 결정과 바뀐 공유 파일을 보여 줍니다(두 훅 모두 `scripts/shared_changes.sh` 사용).

**동시 수정**: `decisions.md`는 줄을 추가만 하는 표라서 `.gitattributes`에 `merge=union`을 지정했습니다. 둘이 같은 자리에 줄을 추가해도 로컬 merge, rebase, pull에서 양쪽 줄이 자동으로 남습니다. 설계 문서처럼 문장을 고치는 파일은 지정하지 않았습니다. 충돌이 나면 사람이 보고 골라야 합니다.

## 5. 이전 방식과 달라진 점

| 이전 | 지금 | 이유 |
|---|---|---|
| 규칙 원본이 `CLAUDE.md` | `AGENTS.md` (`CLAUDE.md`는 불러오기) | Codex는 `AGENTS.md`를 읽음 |
| push 확인: Claude Code PreToolUse 훅 (jq 필요) | git `pre-push` 훅 + GitHub Actions (jq 불필요) | 어떤 도구로 push해도 적용 |
| 새 결정 알림: Claude Code 세션 시작 훅 | `scripts/new_decisions.sh` (Claude는 세션 시작 때 자동, Codex는 지시) + `post-merge` 훅 | 도구 무관 |
| Docs 사본도 함께 갱신 | 갱신 중단, 저장소만 기준 | Docs는 Max 계정 소유라 다른 계정·도구에서 못 고침 |
| 결정 기록에 작성자 없음 | 작성자 열 | 누가 정했는지 남기기 위해 |
| 알림은 결정 기록 줄만 | 결정 줄 + 바뀐 공유 문서 목록 | 설계 문서나 규칙만 바뀐 경우도 AI가 알아차리게 |
| 동시에 결정을 추가하면 충돌 | `decisions.md`만 union merge | 추가만 하는 표라 양쪽을 다 남기면 됨 |

## 6. 한계

- git 훅은 각자 `scripts/setup.sh`를 실행해야 켜집니다. 빠뜨리면 push 때는 확인이 안 되지만, PR에서 GitHub Actions가 잡고 `new_decisions.sh`가 경고합니다.
- Codex가 작업 시작 때 `new_decisions.sh`를 실행하는지는 `AGENTS.md` 지시에 달려 있습니다(강제 장치 없음). `post-merge` 훅이 pull 시점에 보완합니다.
- 실시간 동시 편집은 없습니다. 공유 시점은 push(브랜치)와 머지(main)입니다.
- `git push --no-verify`로 훅을 건너뛸 수 있습니다. 이 경우에도 PR 검사가 남습니다.
- GitHub 웹의 PR 화면은 `merge=union`을 쓰지 않습니다. 두 PR이 같은 자리에 결정 줄을 추가하면 나중 PR에 충돌 표시가 납니다. 그때는 그 브랜치에서 `git pull origin main`을 하면 양쪽 줄이 자동으로 합쳐지고, 다시 push하면 됩니다.
- 알림은 "바뀐 파일 목록"까지만 줍니다. 무엇이 어떻게 바뀌었는지는 AI가 그 파일을 읽고 판단합니다.

## 7. 확인한 것

- `pre-push`: 결정 기록이 없는 커밋 push는 막히고, `decisions.md` 변경이나 트레일러가 있으면 통과. 새 브랜치는 `origin/main` 기준. 태그 push는 통과.
- `new_decisions.sh`: 가짜 원격에서 팀원이 main에 결정을 추가한 상황을 재현해, 그 줄이 표시되는 것을 확인. 훅이 꺼져 있으면 경고.
- `post-merge`: pull로 들어온 결정 줄과 바뀐 공유 파일이 표시되는 것을 확인.
- `post-rewrite`: 내 커밋이 있는 상태에서 `pull --rebase`할 때도 표시되고, 내 변경은 들어온 것으로 잡히지 않는 것을 확인.
- `new_decisions.sh`: 팀원이 `AGENTS.md`와 설계 문서를 고친 경우 파일 목록과 "규칙이 바뀜" 안내가 나오는 것을 확인.
- union merge: 둘이 같은 자리에 결정 줄을 추가하고 merge 방식, rebase 방식으로 pull했을 때 모두 양쪽 줄이 남는 것을 확인.
- GitHub Actions는 PR을 올린 뒤 실제 결과로 확인합니다.
