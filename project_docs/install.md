# 설치와 실행 (빈 Ubuntu 22.04에서 5분 시험 실행까지)

- 제출 기준은 `main`의 [PR #42 병합본](https://github.com/toz-210/P_project/commit/31bc2de68fb3a5067efc1fca77e7dea9c21ed553)(`31bc2de`)입니다. [본 실험 33건](../eval/reports/submission/tables/final_run_manifest.csv)은 격리 도입 전의 여러 커밋에서 수행했습니다.
- 대표 대상은 jq입니다. [재현 확인](#재현-확인)은 패키지가 설치된 WSL2 환경의 과거 기록입니다. 새 OS의 apt 단계와 제출본 전체 설치는 미검증입니다. 게시 자료 검산과 대시보드 시연은 [부록 A](../docs/APPENDIX_A.md)를 따릅니다.

## 자동 설치

Linux x86-64(검증 환경은 WSL2 Ubuntu 22.04)에서 2절대로 한 번만 내려받고 저장소 루트에서 옵션을 확인합니다. 기본 명령은 `scripts/install.sh`입니다. 패키지, AFL·AutoBug와 jq 빌드, 단위 테스트, 300초 AFL 스모크까지 진행합니다. MuJS·calc는 8절의 수동 설치가 필요합니다.

> 전용 환경에서만 실행하세요. 기본 apt 단계는 전역 clang·clang++ 링크를 바꾸며, 스모크는 `results/jq/afl/install_smoke`를 삭제하고 다시 만듭니다. 패키지가 이미 있으면 `--skip-apt`, 스모크 생략은 `--no-smoke`를 사용합니다.

```bash
scripts/install.sh --help
scripts/install.sh
```

LLM(`smart`, `hyllfuzz`)까지 쓰려면 5절의 `claude` 로그인을 따로 합니다. 아래는 스크립트가 하는 일을 단계별로 설명한 수동 안내이며, 문제가 생기면 참고합니다.

## 0. 필요한 것

| 항목 | 내용 |
|---|---|
| 운영체제 | Ubuntu 22.04 x86_64. Windows는 WSL2의 Ubuntu 22.04(우리 실험 노트북과 같음). macOS와 ARM은 안 됨(AutoTrace가 x86-64 Linux 전용) |
| 권한 | `sudo`(패키지 설치와 `/subjects` 폴더 만들기) |
| 디스크 | 약 10GB(jq 하나 기준) |
| 인터넷 | 패키지, e9patch, jq 소스를 받고, `smart`·`hyllfuzz` 실행 중에는 LLM을 부름 |
| LLM | Claude Code CLI(`claude`)에 로그인된 계정. `afl` 비교군만 돌릴 때는 필요 없음 |

WSL2에서는 저장소를 반드시 Linux 파일 시스템(`~/` 아래)에 둡니다. `/mnt/c/` 아래에 두면 AFL이 매우 느려집니다.

## 1. 패키지

```bash
sudo apt-get update && sudo apt-get install -y \
  build-essential wget curl git autoconf automake libtool pkg-config cmake \
  zlib1g-dev libssl-dev libreadline-dev python3 python3-pip ca-certificates \
  liblzma-dev libicu-dev bison flex texinfo libedit-dev gcovr \
  clang-12 llvm-12 llvm-12-dev xxd unzip bubblewrap
sudo ln -sf /usr/bin/clang-12 /usr/bin/clang
sudo ln -sf /usr/bin/clang++-12 /usr/bin/clang++
echo 'export LLVM_CONFIG=/usr/bin/llvm-config-12' >> ~/.bashrc && export LLVM_CONFIG=/usr/bin/llvm-config-12
```

퍼저 자체는 Python 표준 라이브러리만 씁니다. 게시 그림 검산에는 별도로 Pillow가 필요합니다.

**M5는 동작하는 `bubblewrap`이 필수입니다.** 기본 apt 단계에 포함됩니다. `smart`의 방법 5는 LLM이 쓴 생성 프로그램을 bubblewrap 안에서만 실행합니다(`security_review.md`). 기본 설정(`GEN_SANDBOX=bwrap`)에서 격리 실패 시 프로그램을 실행하지 않고 해당 호출을 `error`로 기록합니다. P1 측정 도구(`eval/coverage.py`)도 씁니다. 설치 뒤 동작을 확인합니다.

```bash
bwrap --ro-bind / / --dev /dev --proc /proc --unshare-all --die-with-parent true && echo bwrap-ok
```

`bwrap-ok`가 나오지 않으면(사용자 namespace가 꺼진 환경 등) `smart`를 돌리지 않습니다. 실행 중에는 `run_one.log`의 agent 시작 부분에 `Generator programs run with sandbox: bwrap`이 있어야 합니다.

## 2. 저장소

```bash
cd ~
git clone --branch main --single-branch https://github.com/toz-210/P_project.git
cd P_project
git rev-parse HEAD
```

수동 예시의 저장소 위치는 `~/P_project`입니다. 이미 내려받았으면 이 절을 건너뛰고 경로를 맞춥니다. 코드를 수정하는 사람만 `scripts/setup.sh`로 공용 Git 훅을 켭니다. 저장소가 비공개면 소유자(`toz-210`)에게 접근 권한을 받습니다.

## 3. 퍼저와 AutoBug 빌드

```bash
cd ~/P_project/hyllfuzz
make                       # afl-fuzz, afl-showmap 등 (AFL 2.57b)
make -C llvm_mode          # afl-clang-fast, afl-clang-fast++
cd agent/AutoBug && ./build.sh   # e9patch를 받아 빌드하고 autobug를 만듦(몇 분)
ls autobug AutoTrace       # 둘 다 있어야 함
```

## 4. 대상 jq 빌드 (두 벌, 필요하면 세 벌)

AFL이 돌리는 빌드와, agent가 줄 단위 기록을 얻는 `-O0 -g` 빌드가 필요합니다. 경로는 `scripts/targets/jq.env`의 기본값과 같습니다.

```bash
sudo mkdir -p /subjects && sudo chown "$USER" /subjects && cd /subjects
git clone https://github.com/jqlang/jq.git && cd jq && git checkout a8f27cc \
  && git submodule update --init && cd .. && cp -r jq jq-ori

# (1) AFL 빌드
cd /subjects/jq && autoreconf -fi \
  && CC=~/P_project/hyllfuzz/afl-clang-fast CXX=~/P_project/hyllfuzz/afl-clang-fast++ \
     ./configure --disable-shared --disable-maintainer-mode \
  && make -j"$(nproc)" && mkdir -p /subjects/bins/afl && cp jq /subjects/bins/afl/

# (2) -O0 -g 빌드와 AutoTrace 계측(실행한 폴더에 jq.autotrace가 생김)
cd /subjects/jq-ori && autoreconf -fi \
  && CFLAGS="-O0 -g" CXXFLAGS="-O0 -g" ./configure --disable-shared --disable-maintainer-mode \
  && make -j"$(nproc)"
cd ~/P_project/hyllfuzz/agent/AutoBug && ./AutoTrace instrument /subjects/jq-ori/jq
ls jq.autotrace
```

`AutoTrace instrument`가 끝에 계측한 비율을 출력합니다(우리 노트북은 100%). 경고 몇 개(`tactic B0 was used`, `_Exit`를 찾지 못함)는 원본과 같아 무시합니다.

(3) P1(분기 커버리지)을 잴 때만 gcov 빌드를 합니다. `/subjects/jq`를 복사해 만들면 `vendor/oniguruma`의 이전 빌드 결과물 때문에 링크 오류(PIE)가 나므로 그 폴더를 먼저 비웁니다.

```bash
cp -r /subjects/jq /subjects/jq-gcovr && cd /subjects/jq-gcovr && autoreconf -fi \
  && CC="gcc -fprofile-arcs -ftest-coverage" CXX="g++ -fprofile-arcs -ftest-coverage" \
     ./configure --disable-shared --disable-maintainer-mode \
  && make -C vendor/oniguruma clean && make -j"$(nproc)" \
  && mkdir -p /subjects/bins/gcovr && cp jq /subjects/bins/gcovr/ \
  && find . -name '*.gcda' -delete
```

## 5. LLM 연결 (`smart`, `hyllfuzz`를 돌릴 때)

```bash
curl -fsSL https://claude.ai/install.sh | bash     # ~/.local/bin/claude
mkdir -p ~/scratch && cd ~/scratch && claude        # 처음 한 번 로그인하고 /exit
cd ~/P_project && python3 hyllfuzz/agent/llm_client.py "Reply with the word ok"
```

마지막 명령이 응답과 토큰 수를 출력하면 됩니다. 우리 실험은 팀 실험 계정으로만 돌립니다(`AGENTS.md` "계정과 실험"). 모델과 시간 제한은 `hyllfuzz/agent/globals.py`에 있습니다.

## 6. 테스트

```bash
cd ~/P_project
python3 -m unittest discover hyllfuzz/agent/tests 2>&1 | tail -3   # OK (LLM은 가짜, 실제 호출 없음)
python3 -m unittest discover scripts/tests 2>&1 | tail -3          # OK (가짜 afl-fuzz, 약 2분)
```

## 7. 5분 시험 실행

```bash
cd ~/P_project
scripts/run_one.sh afl jq results/jq/afl/t00 300
cat results/jq/afl/t00/run_meta.json
grep -E "execs_per_sec|paths_total|unique_crashes" results/jq/afl/t00/master/fuzzer_stats
```

우리 노트북의 같은 실행(12/3, `afl`, jq, 300초)은 `execs_per_sec` 670.92, `paths_total` 263이었습니다. 장비가 다르면 값도 다르지만 자릿수가 비슷해야 합니다. 종료 코드는 0(정상), 2(인자나 파일 문제, 시작 전에 멈춤), 3(시간이 지나 강제 종료했거나 퍼저가 오류로 끝남)입니다.

LLM까지 확인하려면(5분에는 정체가 거의 없어 호출이 0~몇 건일 수 있음):

```bash
SAVE_LLM_IO=1 scripts/run_one.sh smart jq results/jq/smart/t00 300 --methods m5
cat results/jq/smart/t00/agent/llm_calls.jsonl     # 호출 기록(없으면 정체가 오지 않은 것)
ls results/jq/smart/t00/agent/generators/          # 방법 5의 생성 프로그램
```

본 실험의 예정 시간은 회차당 14,400초(4시간)였습니다. 위 300초 실습은 공식 실험과 구분합니다. 비교군 셋(`afl`, `hyllfuzz`, `smart --methods m5`)은 한 번에 하나씩 돌립니다.

## 8. 다른 대상

| 대상 | 빌드 방법 | 경로 | 입력 |
|---|---|---|---|
| MuJS 1.3.5 | `benchmark/mujs/Dockerfile` | `scripts/targets/mujs.env` | `@@` |
| calc v2.16.0.0 | `benchmark/calc/Dockerfile`(패치 `benchmark/calc/calc.patch`) | `scripts/targets/calc.env` | 표준 입력 |

빌드 명령과 부딪힌 문제는 `experiment_machine.md` 2-1절과 `STATUS.md`의 "실행 명령" 2-1, 2-2에 있습니다. calc를 터미널에서 직접 실행하면 계산 뒤에도 입력을 기다리므로 확인할 때는 `timeout 5`를 붙입니다.

## 9. 문제 해결

| 증상 | 확인할 것 |
|---|---|
| AFL이 `core_pattern`이나 CPU 주파수 때문에 시작하지 않음 | `run_one.sh`가 `AFL_I_DONT_CARE_ABOUT_MISSING_CRASHES=1`, `AFL_SKIP_CPUFREQ=1`을 기본으로 켬. `run.py`를 직접 쓸 때는 직접 설정 |
| `run_one.sh`가 종료 코드 2로 바로 끝남 | 출력의 `missing ...` 줄. 빌드 경로가 `scripts/targets/<대상>.env`와 같은지 |
| `llm_calls.jsonl`에 `error`만 쌓임 | `claude` 로그인(`cd ~/scratch && claude`), 인터넷 연결 |
| `smart`(방법 5)에서 호출이 모두 `error` | `run_one.log`에 `Method 5 generator programs will not run`이 있는지. 있으면 1절의 `bwrap-ok` 확인 |
| 실행이 매우 느림 | WSL2에서 저장소나 `/subjects`가 `/mnt/c/` 아래에 있는지 |
| jq gcov 빌드에서 PIE 링크 오류 | `make -C vendor/oniguruma clean` 후 다시 `make` |

## 재현 확인

아래 두 기록은 M5 격리 반영 전의 설치 검증입니다. 이후 [Linux 에이전트 194건 및 생성 프로그램 566개 검증](security_review.md#조치-확인)은 격리 동작과 출력 비교를 다룹니다.

| 날짜 | 환경 | 커밋 | 결과 |
|---|---|---|---|
| 2026-12-16 | WSL2 Ubuntu 22.04 (실험 노트북), 수동 1~7절(`afl`만) | `954cf7b` | 새 폴더에 clone → AFL·llvm_mode·AutoBug(e9patch) 빌드 → 단위 테스트 OK → jq 새 빌드(`/subjects/jq_repro`) → `afl` 5분: `execs_per_sec` 672.48, `paths_total` 262 (기존 참고값 670.92/263과 유사). apt는 이미 설치돼 있어 그 단계만 미검증 |
| 2026-12-16 | WSL2 Ubuntu 22.04 (실험 노트북), `scripts/install.sh --skip-apt --subjects-dir /tmp/subjects_verify --smoke-seconds 120` | `8fdf4bd` (`integration/submission`) | 맨바닥 clone → AFL·AutoBug 빌드 → jq 대상 새 빌드 → 단위 테스트(agent 179, scripts 13) 모두 OK → `afl` 120초 스모크 `execs_per_sec` 739.86, `paths_total` 235, `unique_crashes` 0, 종료 코드 0. apt는 패키지가 이미 있어 `--skip-apt`로 생략(그 외 전 과정 자동 검증) |
