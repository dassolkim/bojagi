export const ARL_MEANING = [
  "읽을 수 있음 (원본 파싱만 됨)",
  "타입 지정 + 사전 + 출처 기록",
  "불변식 통과, 공통 스키마에 연결",
  "의미 확정, 라이선스·접근 등급 확인, 예시 질의 실행됨",
  "에이전트 인수 시나리오 통과",
];
export const arlMeaning = (n: number) => ARL_MEANING[n] ?? "";

export const pct = (x: number) => `${(x * 100).toFixed(x > 0 && x < 0.01 ? 2 : 1)}%`;

export const datasetHref = (id: string) => `dataset.html?id=${encodeURIComponent(id)}`;
export const sqlHref = (sql: string) => `sql.html?sql=${encodeURIComponent(sql)}`;
export const provenanceHref = (dataset: string, record: string) =>
  `provenance.html?dataset=${encodeURIComponent(dataset)}&record=${encodeURIComponent(record)}`;
