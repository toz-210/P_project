# 2~4장 설명 그림 제작 근거

아래 연결은 기록을 해석하기 위한 재구성이다. 논문 도판을 복제하지 않았다. 분석 기준은 9d4d58e, 실험 설정 인계는 [A 문서 스냅샷](https://github.com/toz-210/P_project/tree/954cf7b5db33f7ad5da7ad4f286c5d9d271f3586/project_docs)이다. 개별 입력 생성 및 검증 알고리즘과 오류 재현 단계는 공개 자료 범위에서 제외했다.

| 그림 후보 · 위치 | 목적과 구성요소 · 자료 흐름 | 근거와 주의점 |
|---|---|---|
| 2-1 AFL 관측치 | 실행 결과 → 큐·집계 파일 → 경로, Bitmap, 저장 크래시 | [AFL 문서](../../hyllfuzz/docs/), eval/run_data.py의 read_run. 분기 커버리지와 구분 |
| 2-2 HyLLfuzz 구성 | AFL 측 기록과 LLM 측 기록 → 같은 실행 ID → 별도 집계 | [저장소 설명](../../README.md), [프로젝트 개요](../../AGENTS.md). 연결선은 자료 관계 |
| 2-3 기존 단일 입력 기록 | 호출 메타데이터 → 단일 저장 ID → 반입 집계 | eval/imports.py의 seed_ids. 저장한 ID가 없는 오류도 호출 수에 포함 |
| 3-1 비교군 차이 | 공통 4시간 실험 → AFL·HyLLfuzz·Smart → C1과 P1 | [최종 설계](../../eval/FINAL_STUDY.md). M1~M4 비활성 |
| 3-2 단일·복수 기록 | 호출 1건 → 입력 ID 한 개 또는 목록 → 호출 수와 입력 수 분리 | [설계 기록](https://github.com/toz-210/P_project/blob/954cf7b5db33f7ad5da7ad4f286c5d9d271f3586/project_docs/design_generator.md), eval/imports.py의 linked_queue |
| 3-3 M5 적용 범위 | M5 구성 표시 → 다중 입력 집계. 호출 간격 제한은 별도 조건으로 병기 | [결정 기록](https://github.com/toz-210/P_project/blob/954cf7b5db33f7ad5da7ad4f286c5d9d271f3586/project_docs/decisions.md). 독립적 인과 효과 미확인 |
| 3-4 저장·반입 구분 | 저장된 입력 수 → 직접 반입 수 → +cov 입력 수와 해당 호출 수 | eval/submission.py의 queue_check. 크기 초과 기록은 별도이며 P1과 합산하지 않음 |
| 4-1 시스템 구성 | 종료 사본 → 대시보드 및 제출 분석 → 화면·보고서 | dashboard/server.py, eval/run_data.py, eval/stats.py. 화면에 표시되는 누계와 평균 구분 |
| 4-2 데이터 흐름 | run_meta.json과 로그 → ID 대조 → 같은 조건의 독립 실행 묶음 | eval/stats.py의 load_run 및 analyze, eval/final_commits.json |
| 4-3 M5 기록 검증 | 호출별 저장 목록과 큐 → 반입 횟수 대조 → 시각 확인 가능·미확인 분리 | eval/imports.py 및 eval/submission.py. 호출 종료와 저장 시점은 별개 |
| 4-4 B1~B6 | B1 로그 → B2 비용, 기존 B4 측정과 B5 실행 정보 → B6 비교. B3는 동일 자료를 읽는 표시 계층 | eval/validate_log.py의 main, cost.py의 analyze, coverage.py의 final_inventory, run_data.py의 read_run, stats.py의 analyze. B4·B5는 이번 분석에서 실행하지 않음 |

필수 자료를 먼저 게시하고, [평가 구조·측정 단위·분석 과정](diagrams/) 3종을 제작했다. 나머지 후보는 배경 설명(2장), 중복되는 비교군 설명(3장), 개별 입력 처리 세부 단계(4장)로 구분했다. 본문과 같은 내용을 반복하지 않도록 표의 참고 자료로 남겼다.
