# 실험 장비

- 상태: 환경 구성 완료, `afl` 5분 실행 확인 (2026-12-03). `claude` 설치와 agent 실행은 아직
- 관련 문서: `evaluation_metrics.md`의 통제 조건("장비, 코어 수, 실행 시간은 모두 같게 고정"), `scripts/run_one.sh`

## 한 줄 요약

본 실험과 예비 실행은 아래 노트북 한 대에서만 돌립니다. 비교군 셋(`afl`, `hyllfuzz`, `smart`)이 같은 장비를 쓰므로, 결과의 차이를 컴퓨팅 자원이 아니라 LLM 사용 방식의 차이로 해석할 수 있습니다.

## 1. 사양

Windows 설정의 "시스템 > 정보" 화면에서 확인한 값입니다(2026-12-03).

| 항목 | 값 |
|---|---|
| 기종 | ASUS TUF Dash F15 FX517ZM |
| 프로세서 | 12th Gen Intel Core i7-12650H (2.30 GHz), x64 |
| RAM | 32.0GB (31.6GB 사용 가능), 4800 MT/s |
| 저장소 | 477GB 중 280GB 사용 (여유 약 197GB) |
| 그래픽 | 6GB (GPU 여러 개 설치). 실험에는 쓰지 않음 |
| 운영체제 | 64비트 Windows |

빌린 장비입니다. 관리자 계정은 주인의 것이고, 실험은 따로 만든 표준 사용자 계정에서 돌립니다.

## 2. 실행 환경 (2026-12-03 확인)

| 항목 | 값 |
|---|---|
| 가상화 | WSL2 (Docker는 쓰지 않음) |
| 배포판 | Ubuntu 22.04.5 LTS, x86_64 |
| 커널 | 6.6.87.1-microsoft-standard-WSL2 |
| WSL에 배정한 자원 | 프로세서 8개, 메모리 16GB (`.wslconfig`) |
| 저장소 위치 | `~/P_project` (Linux 파일 시스템. `/mnt/c/` 아래에 두지 않음) |
| 대상 빌드 | `/subjects/jq`(AFL용), `/subjects/jq-ori`(`-O0 -g`, AutoTrace용). jq 커밋 `a8f27cc`, `benchmark/jq/Dockerfile`과 같은 순서 |
| `run_meta.json`의 `machine` | `12th Gen Intel(R) Core(TM) i7-12650H, 15 GiB, Linux 6.6.87.1-microsoft-standard-WSL2 x86_64` |

Docker 대신 WSL2에 직접 설치한 이유: `benchmark/jq/Dockerfile`의 이미지에는 `claude`가 없고, 빌드할 때 `hyllfuzz/`를 복사해 넣어서 코드를 고칠 때마다 이미지를 다시 만들어야 합니다.

`AutoTrace instrument`는 39879곳 전부(100%)에 추적 코드를 넣었습니다. 경고 세 개(`tactic B0 was used`, `_Exit`·`_exit`를 찾지 못함)가 나왔고, 원본과 같은 빌드 절차라 그대로 둡니다.

### 기준 속도 (`afl`, jq, 300초, run_id `jq-afl-00`, 커밋 `d3ba1f0`)

| 값 | 결과 |
|---|---|
| `execs_done` | 204144 |
| `execs_per_sec` | 670.92 |
| `paths_total` | 263 |

1회 실행이라 속도의 흔들림 폭은 아직 모릅니다. 이후 실행의 `execs_per_sec`가 이 값과 크게 다르면 조건이 달랐는지 확인합니다.

### 아직 확인하지 않은 것

- Windows 버전과 빌드 번호
- `claude` 설치와 로그인, agent를 포함한 실행(`hyllfuzz`, `smart`)
- gcovr용 jq 빌드(`jq-gcovr`). 커버리지 측정(B4) 전에 필요

## 3. 실험에서 통제할 것

아직 정하지 않았습니다. 정하면 `decisions.md`에 기록하고, `evaluation_metrics.md`를 바꿔야 하면 상대 담당의 승인을 받습니다.

- **코어 고정**: 이 프로세서는 성능 코어와 효율 코어가 섞여 있어, 퍼저가 어느 코어에서 도느냐에 따라 실행 속도가 달라질 수 있습니다. WSL2 안에서 코어를 고정해도 실제 물리 코어 배정은 Windows가 정하므로 고정으로는 통제하기 어렵습니다. 대신 실행마다 `execs_per_sec`를 확인하고 비교군을 번갈아 실행하는 방법을 검토합니다.
- **전원**: 어댑터 연결 여부와 전원 모드를 모든 실행에서 같게 둡니다. 절전과 덮개 닫힘 동작은 꺼 둡니다.
- **다른 작업**: 실험이 도는 동안 이 노트북에서 다른 작업을 하지 않습니다(`AGENTS.md`의 "계정과 실험").
- **네트워크**: LLM을 쓰는 실행은 집의 네트워크에 유선으로 연결해서만 돌립니다(2026-12-04, `incidents.md` 사고 3). 네트워크가 바뀌면 호출 지연과 오류율이 달라져 비교에 섞입니다. 카페 와이파이와 휴대폰 핫스팟에서 돌린 12/4 오후의 실행은 동작 확인용입니다.

## 4. 실행마다 남는 기록

`scripts/run_one.sh`가 실행마다 `<out_dir>/run_meta.json`의 `machine`에 CPU, 메모리, 운영체제를 적습니다. 보고서의 실험 환경은 그 값을 기준으로 쓰고, 이 문서는 장비를 고른 사실과 통제 조건을 설명하는 용도입니다.
