# measure/ — 사후 분석 드라이버 (2026-12-16)

본 실험이 끝난 뒤(2026-12-16) 노트북에서 돌린 분석 스크립트 모음입니다. 모두
**실험 장비 경로가 하드코딩**되어 있고(`/subjects/...`, `/home/wonyo/...`,
`results/...`), 원자료(TSV·로그)는 저장소에 넣지 않고 `fuzzer_data/measure/`에
공유합니다. 여기에는 **스크립트와 결과 요약만** 둡니다. 공식 판정 지표가 아니라
참고 분석입니다(roadblock 단위 지표는 12/14 결정으로 보고하지 않음).

## 1. 정확한 성공 / 우연한 성공 (`llm_input_outcome.py` 래퍼)

- `run_outcome_mujs.sh` — MuJS 기준선·`smart` 각 3회에 `hyllfuzz/agent/tools/llm_input_outcome.py`를 돌려 TSV를 씀(초기 부분 측정).
- `outcome_full.sh` — MuJS·jq 기준선·`smart` 5회씩으로 확장한 판. 최종 수치는 `agent_seed_ids` 버그 수정(커밋 `e79cf3a`) 후 전체를 다시 돌린 `outcome_fixed/` 기준입니다.
- `agg_outcome.py` — TSV의 `group` 열(exact / incidental / failed)을 비교군별로 합산.
  - 실행: `python3 agg_outcome.py <TSV_DIR>` (기본 `fuzzer_data/measure/outcome`).
  - 분류 뜻: **exact** = 시드 파일 이름의 조건 분기를 실제로 뒤집음, **incidental** = 그 분기는 아니지만 AFL이 `+cov`로 반입, **failed** = 둘 다 아님.

**결과(정본):** 비교군별 전체 집계(MuJS·jq 각 기준선 5회 + `smart` 5회)와 분류별
수치·해석은 `project_docs/incidents.md` 5-12절의 표를 정본으로 합니다. 값이 어긋나지
않도록 여기서 숫자를 중복 기재하지 않습니다.

- 요지: MuJS는 `smart`와 기준선의 정확률이 비슷하고(방법 5가 목표 분기를 뚫는
  능력은 기준선과 동급) 우연한 성공은 `smart`가 더 적음. jq는 둘 다 정확률 ~1%.
- 과거 `run_outcome_mujs.sh`(MuJS 3회)의 부분값(기준선 878·`smart` 306 등)은
  `agent_seed_ids` 버그 수정 전 데이터라 쓰지 않습니다.

## 2. ASan 재실행 (`asan_run.sh` → `asan_replay.py`)

sanitizer 빌드(MuJS `make sanitize`, calc `-fsanitize=address`)로 끝난 실행의 큐
표본·hang·agent 입력을 다시 실행해, 죽지 않고 지나간 메모리 오류를 찾습니다.

- `asan_replay.py` — 입력을 재실행하고 `AddressSanitizer`/`runtime error:` 출력을 셈.
- `asan_classify.py` / `asan_class2.py` — `asan.log`의 hit를 오류 유형 × calc 소스 스택 프레임으로 분류.
- `asan_examples.py` — 스택 프레임별 예시 입력 하나씩.

결과(로그 `fuzzer_data/measure/asan.log`): calc queue 표본 1,500개 중 32 hit, hang
985개 중 3 hit. 크래시의 도구별×버그별 분류는 아직 아님.

## 3. 계보 역추적 (별도 위치)

calc 1회 비교의 커버리지 차이를 AFL 큐 이름의 `src:`로 역추적한 스크립트는
`hyllfuzz/agent/tools/analyze.py`입니다. 데이터 경로는 `ANALYZE_BASE`로 지정
(기본 `fuzzer_data/calc_analysis`). 결과·결론은 `project_docs/incidents.md` 5-11절.
