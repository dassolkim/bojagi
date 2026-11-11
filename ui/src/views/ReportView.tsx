"use client";

import { api } from "@/api/client";
import { DataTable, ErrorBox, Loading } from "@/components/ui";
import { useLoad } from "@/components/useLoad";
import { pct } from "@/lib";

const Metric = ({ label, value }: { label: string; value: string }) => (
  <div className="metric">
    <span className="muted">{label}</span>
    <b data-testid={label}>{value}</b>
  </div>
);

export function ReportView() {
  const r = useLoad(async () => {
    const [report, evals] = await Promise.all([api.report(), api.evaluations()]);
    return { report, evals };
  }, []);

  if (r.state === "loading") return <Loading />;
  if (r.state === "error")
    return (
      <>
        <h1>운영 리포트</h1>
        <ErrorBox message={r.message} />
      </>
    );
  const { report: rep, evals } = r.data;
  const l3 = evals.l3;
  const levels: [string, number][] = [0, 1, 2, 3, 4].map((l) => [`L${l}`, rep.arl_histogram[l] ?? 0]);
  const max = Math.max(...levels.map(([, n]) => n)) || 1;
  return (
    <>
      <h1>운영 리포트</h1>
      <div className="metrics">
        <Metric label="데이터셋" value={String(rep.datasets)} />
        <Metric label="plan 재사용률" value={rep.plan_reuse_ratio === null ? "-" : pct(rep.plan_reuse_ratio)} />
        <Metric label="고유 plan" value={String(rep.distinct_plans)} />
        <Metric label="LLM 호출" value={String(rep.llm_calls_total)} />
      </div>
      <p className="muted">
        plan 새로 만듦 {rep.plans_new}, 캐시 적중 {rep.plan_hits}
      </p>
      <h2>데이터셋별 LLM 호출</h2>
      <DataTable columns={["dataset_id", "호출 수"]} rows={Object.entries(rep.llm_calls_per_dataset)} />
      <h2>ARL 분포</h2>
      <div className="bars">
        {levels.map(([label, n]) => (
          <div key={label} style={{ display: "contents" }}>
            <span className="mono">{label}</span>
            <div>
              <div className="bar" style={{ width: `${(n / max) * 100}%` }} />
            </div>
            <span>{n}</span>
          </div>
        ))}
      </div>
      <h2>L3 오라클 평가 (eval/v0)</h2>
      {l3 ? (
        <>
          <p>
            {l3.passed} / {l3.total} 통과
          </p>
          <DataTable
            columns={["id", "시나리오", "상태", "precision", "recall"]}
            rows={l3.items.map((i) => [i.id, i.scenario, i.status, i.precision, i.recall])}
          />
        </>
      ) : (
        <div className="muted">결과 파일이 없습니다.</div>
      )}
      <h2>L5 에이전트 평가 (최신순)</h2>
      {evals.l5.length ? (
        evals.l5.map((run) => (
          <div key={run.file} style={{ marginBottom: 12 }}>
            <div>
              <b>{run.model}</b> {run.ran_at.slice(0, 16)}{" "}
              <span className="badge">
                {run.passed} / {run.total} 통과
              </span>
            </div>
            <DataTable columns={Object.keys(run.items)} rows={[Object.values(run.items)]} />
          </div>
        ))
      ) : (
        <div className="muted">eval/runs 결과가 없습니다.</div>
      )}
    </>
  );
}
