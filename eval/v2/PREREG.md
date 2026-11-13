# agent-eval-v2 사전 등록

동결 전 독립 감사(11/13, Opus)에서 나온 수정: 모델 오류를 재실행하지 않고 오답으로, B3 군집을 원본 표로, B3 파일 이름 중립화(라벨 단서 제거)와 ADP 캐시 키에 데이터셋 이름 포함, B2 엑셀 시트 지정, 보이지 않는 열 이름의 B2a 4과제 제외, NaN 원소 정답 채점, 원시 조건 행 수 상한(airt와 같은 10,000), 실행 기록에 최종 텍스트 끝과 전체 메시지 저장, 동결 목록 확장(`eval_baselines.py`, ADP 빌드 목록, 패키지 해시).

설계: `docs/research/25-dryrun-design.md` v1.3(§13 강한 모델 단계, 사용자 승인 11/13). 이 문서는 본 실행 전에 커밋하고 태그 `agent-eval-v2-frozen`으로 고정한다. 고정 뒤 바꿀 수 있는 것은 버그 수정뿐이며 `eval/v2/DEVIATIONS.md`에 적는다. 입력 해시는 `eval/v2/FREEZE.json`이 담는다(`scripts/eval_v2/freeze.py --verify`로 확인).

## 1. 질문
같은 모델, 같은 과제에서 airt 산출물(Parquet + SKILL.md 카드 + airt 도구)을 받은 에이전트가 원시 파일을 받은 에이전트보다 더 정확한가. airt 범위 밖 결함과 범위 밖 표에서 해가 없는가.

## 2. 과제 (고정)
| 묶음 | 파일 | 과제 | 1차 분석 포함 |
|---|---|---|---|
| B1-A (airt 범위 안 결함: 결측 대체 숫자 K1, 파일 분할 K6, 천 단위 쉼표 K3) | `data/eval-v2/b1/tasks.audited.jsonl` | 360 | 누출 감사 통과 283(K1 141, K6 133, K3 9), 데이터셋 55 |
| B1-S (답이 바뀌지 않는 대조) | 같은 파일 | 150 | 126 |
| B1-O (airt 범위 밖: 중복 행 K7, ×10 오류 K8) | 같은 파일 | 100 | 89 |
| B1-U (정답 모호: 머리글 단위 K4, "(est.)" 주석 K3) | 같은 파일 | 100 | 88, 탐색 |
| B2 (자연 결함: Zenodo 문서화 코드 36, census holdout 9) | `data/eval-v2/b2/tasks.audited.jsonl` | 45 | 25, 부차 |
| B3 (AnTBench, 범위 밖 표) | `data/eval-v2/b3/tasks.jsonl` | 400 (Wrong 200 + 짝 Correct 200), 군집 = 원본 표 142 | 400 |

- 정답: B1은 DataBench 정답을 재현해 검증된 오라클 코드를 결함을 고친 표에 돌린 값. B2는 저자 문서·사용자 판정대로 코드를 결측으로 뺀 값. B3는 AnTBench 라벨.
- 누출 감사(§2.5 v1.1): 어느 조건의 맥락에라도 숫자 정답이 보이면 그 과제는 모든 조건에서 1차 분석에서 뺀다. 범주 정답이 데이터 값으로 보이는 경우는 1차에 남기고 민감도 분석(`--strict-leak`)에서 뺀다. 감사에서 빠진 과제도 실행은 한다(포함 민감도 분석용).

## 3. 조건, 모델, 반복
- 조건: C0 원시, C0i 원시 + 한 줄 점검 지시, C1 프로파일, C2 airt, (부차) C1′ 무관 카드, C3 airt 표만. B3는 C0, C2만.
- 1차 모델: `openai:gpt-6-luna`, `openrouter:anthropic/claude-haiku-5.5`. 1차 조건 × 2회. C1′, C3은 × 1회.
- 부차 모델: `openrouter:deepseek/deepseek-v4.1-flash` B1 1차 조건 × 1회(시범 도구 오류 0/240, 유지 기준 통과). 강한 모델 `openai:gpt-6.1-sol`, `openrouter:anthropic/claude-sonnet-5.5`: B1-A 전체 283과제(`data/eval-v2/b1/sol_task_ids.txt`) × C0, C0i, C2 × 1회, B3 400 × C0, C2 × 1회. Sonnet은 시범 도구 오류 0/120으로 유지 기준 통과.
- 기본 시스템 프롬프트는 모든 조건에서 바이트 단위로 같다. 턴 상한 10, 도구 호출 상한 40, 300초.

## 4. 가설과 판정
- H1(고정 순서): B1-A에서 C2 − C0 > 0 (H1a), 그다음 C2 − C0i > 0 (H1b), 그다음 C2 − C1 > 0 (H1c). 앞 단계가 기각될 때만 다음을 검정한다.
- 추정량: 과제별로 두 1차 모델·반복의 성공률을 평균한 뒤 조건 차이를 구하고, 과제 평균을 낸다.
- 추론: 데이터셋 군집 BCa 부트스트랩 10,000회(시드 20261119)와 군집 부호 뒤집기 순열 검정. 추정치 > 0, 순열 p < 0.05(양측), 95% CI가 0을 넘지 않을 때만 기각. 둘이 다르면 보수적인 쪽.
- H2 비열등: B1-S에서 C2 − C0의 95% CI 하한 > −0.05.
- H3 등가: B1-O와 B3에서 C2 − C0의 90% CI가 ±0.05 안. B3는 AnTBench label 모드(macro F1, Wrong 재현율, Correct F1)도 보고한다.
- 오류·시간 초과·형식 실패·모델 오류(`model_error`)는 오답이다. 조건별 오류율을 보고한다. 재실행은 공급자 쪽 일시 오류(HTTP 408/409/429/5xx, 연결 오류, `infra`)만 한다.
- airt 빌드 실패(B2 2과제, B3 1과제)는 C2·C3에서 오답으로 센다(보수적, airt 불리). 수를 따로 보고한다.
- 결함 종류별, 모델별, 결과 범주(CA/CR/FR/MR/WBC/WF/FMT), 비용·토큰, C2 자동 수리 횟수는 기술 통계로 보고한다.
- 강한 모델(sol, Sonnet)은 모델별로, 그리고 둘을 묶은 강한 등급(B1-A C2−C0, C2−C0i, B3 C2−C0)으로 탐색 보고한다. 1차 판정에 쓰지 않는다.
- 모든 수치는 `scripts/eval_v2/report.py` 한 번 실행으로 만든다. 민감도: 형식 실패 제외, 자동 수리 실행·과제 제외, 누출 엄격, 누출 포함.

## 5. 시범에서 이미 본 것 (공개)
시범은 본 과제와 겹치지 않는 데이터셋 5개, 60과제(B1)와 표가 겹치지 않는 AnTBench 20건(B3)으로 했다. 본 실행의 판정에는 쓰지 않는다. 시범 결과로 바꾼 것은 v1.2(§2.4a): K3 "(est.)" 주석을 U로, A를 360개 추출, 범주 비교기 수정.
- B1-A(시범, K3 주석 포함, 1차 모델): C2 − C0 −0.03 [−0.16, +0.07]. K1 +0.05, K6 0.00, K3 −0.21.
- C0i(한 줄 지시)가 K1에서 가장 높았다(0.91 대 C2 0.82).
- B3(시범 20건): C2 − C0 −0.18 [−0.34, −0.03]. airt가 보고서형 표의 머리글 줄을 데이터로 읽고 숫자 열의 글자 값을 결측으로 바꾼 탓이다.
- 강한 모델 호환성 시범(v1.3): Sonnet B1 시범 60과제 C0 0.78, C2 0.70(오류 0/120). B3 시범 20건 sol C0 1.00, C2 1.00, Sonnet 0.95, 0.90(오류 0/80).

## 6. 실행 순서와 비용 게이트
게이트: 단계 시작 전 누적 실측 + 그 단계 추정 ≤ 한도의 80%(OpenAI $80, OpenRouter $120). `run.py`가 강제한다. 결과를 보고 재실행하지 않는다. `infra` 오류만 같은 시드로 다시 돌린다.

| 단계 | 내용 | 추정 (OpenAI / OpenRouter) |
|---|---|---|
| S6a | B1 710과제 × C0, C0i, C1, C2 × 2회 × luna, Haiku | $6.4 / $9.2 |
| S6b | B3 400 × C0, C2 × 1회 × luna, Haiku | $1.5 / $2.5 |
| S6c | B2 45 × C0, C0i, C1, C2 × 2회 × luna, Haiku | $0.5 / $0.7 |
| S7a | B1 710 × C1′, C3 × 1회 × luna, Haiku | $1.0 / $2.3 |
| S7b | DeepSeek B1 710 × 1차 조건 × 1회 | — / $10.7 |
| S7c | sol B1-A 283 × C0, C0i, C2 × 1회 | $15 / — |
| S7d | Sonnet B1-A 283 × C0, C0i, C2 × 1회 | — / $19 |
| S7e | sol, Sonnet B3 400 × C0, C2 × 1회 | $27 / $25 |
| 합계 | (지금까지 실측 OpenAI 약 $3.6, OpenRouter 약 $5.9) | ≈ $55 / ≈ $75 |

명령(모두 `PYTHONPATH=. .venv/bin/python scripts/eval_v2/run.py`, OpenRouter 키는 실행 시에만 환경 변수로 읽는다):
```
--tasks data/eval-v2/b1/tasks.audited.jsonl --conditions C0,C0i,C1,C2 --models openai:gpt-6-luna,openrouter:anthropic/claude-haiku-5.5 --reps 2 --run-id v2-b1-primary --max-usd 25
--tasks data/eval-v2/b3/tasks.jsonl --conditions C0,C2 --models openai:gpt-6-luna,openrouter:anthropic/claude-haiku-5.5 --reps 1 --run-id v2-b3 --max-usd 8
--tasks data/eval-v2/b2/tasks.audited.jsonl --conditions C0,C0i,C1,C2 --models openai:gpt-6-luna,openrouter:anthropic/claude-haiku-5.5 --reps 2 --run-id v2-b2 --max-usd 3
--tasks data/eval-v2/b1/tasks.audited.jsonl --conditions C1p,C3 --models openai:gpt-6-luna,openrouter:anthropic/claude-haiku-5.5 --reps 1 --run-id v2-b1-secondary --max-usd 6
--tasks data/eval-v2/b1/tasks.audited.jsonl --conditions C0,C0i,C1,C2 --models openrouter:deepseek/deepseek-v4.1-flash --reps 1 --run-id v2-b1-deepseek --max-usd 15
--tasks data/eval-v2/b1/tasks.audited.jsonl --conditions C0,C0i,C2 --models openai:gpt-6.1-sol --reps 1 --run-id v2-b1-sol --task-ids "$(paste -sd, data/eval-v2/b1/sol_task_ids.txt)" --max-usd 25
--tasks data/eval-v2/b1/tasks.audited.jsonl --conditions C0,C0i,C2 --models openrouter:anthropic/claude-sonnet-5.5 --reps 1 --run-id v2-b1-sonnet --task-ids "$(paste -sd, data/eval-v2/b1/sol_task_ids.txt)" --max-usd 30
--tasks data/eval-v2/b3/tasks.jsonl --conditions C0,C2 --models openai:gpt-6.1-sol,openrouter:anthropic/claude-sonnet-5.5 --reps 1 --run-id v2-b3-strong --max-usd 70
```
분석: `report.py --runs data/eval-v2/runs/v2-*.jsonl --tasks <세 과제 파일> --regrade --out-md eval/v2/report.md --out-json eval/v2/report.json`. `--regrade`로 채점은 늘 동결된 `compare.py`를 따른다.

## 7. 알려진 한계
- 주입 결함은 반합성이다. 외부 질문과 외부 정답을 쓰지만 결함 종류와 비율은 우리가 정했다.
- 누출 감사는 보수적이다(미끼 정답 노출률 number 25%). 숫자 문항이 많이 빠진다. S의 깨끗한 숫자 문항은 대부분 빠져 H2는 범주·목록 문항 위주다.
- B2a의 결측 코드 문장은 모두 데이터셋 전체에 대한 진술이다(열을 지정한 문장 없음).
- B2b 3과제는 CC-BY-NC 자료다. 내부 평가에만 쓰고 재배포하지 않는다.
- 동점이 있는 상위 k 질문은 정답이 동점 처리에 달려 있다(모든 조건에 같은 잡음).
- airt 빌드 실패: B2 2과제(공백 구분 파일), B3 1과제(여러 줄 제목). C2·C3에서 오답으로 센다.
- 기본 프롬프트의 "answer에 단위·id를 넣지 말라"는 문장은 id를 묻는 질문(예: Delicatessen-q010)과 어긋난다. 모든 조건에 같다.
- C2 도구 설명에는 airt 바이오 팩의 문구(측정·화합물, get_provenance 인용)가 들어 있다. airt를 있는 그대로 쓴 결과다.
- 정답이 해석에 따라 갈리는 과제가 있다(예: 011_SF-q007 연도 미상 사건을 분모에 넣는지). 모든 조건에 같은 잡음이다.
- Sonnet 5.5는 오라클 코드의 2차 작성자였다(채택 766개 중 25개, 나머지 luna). 오라클 코드는 어느 조건에도 보이지 않는다.
- 정답 문자열이 원소 안 쉼표로 깨져 아무 답도 맞을 수 없는 과제 3개는 `winnable_check.py`로 찾아 모든 조건에서 뺐다.
