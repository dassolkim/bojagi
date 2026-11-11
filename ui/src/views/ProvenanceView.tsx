"use client";

import { useSearchParams } from "next/navigation";
import { api } from "@/api/client";
import { Crumbs, DataTable, ErrorBox, Loading, fmtCell } from "@/components/ui";
import { useLoad } from "@/components/useLoad";
import { datasetHref } from "@/lib";

const EBI = "https://www.ebi.ac.uk/chembl/explore";

function EvidenceValue({ k, v }: { k: string; v: unknown }) {
  const kind = /document/i.test(k) ? "document" : /assay/i.test(k) ? "assay" : null;
  if (!kind || !v) return <>{fmtCell(v)}</>;
  return (
    <a href={`${EBI}/${kind}/${encodeURIComponent(String(v))}`} target="_blank" rel="noopener" data-testid={`evidence-${kind}`}>
      {String(v)}
    </a>
  );
}

export function ProvenanceView() {
  const p = useSearchParams();
  const dataset = p.get("dataset");
  const record = p.get("record");
  const tableParam = p.get("table");
  const r = useLoad(async () => {
    if (!dataset || !record) throw new Error("dataset, record 파라미터가 필요합니다");
    let table = tableParam;
    let note: string | null = null;
    if (!table) {
      const found = await api.resolve(dataset, record);
      const first = found.tables[0];
      if (first === undefined) throw new Error(`${dataset} 에서 record_id ${record} 를 찾지 못했습니다`);
      table = first;
      if (found.tables.length > 1) note = `이 record_id 는 ${found.tables.join(", ")} 에 모두 있어 첫 테이블을 열었습니다.`;
    }
    const [trace, invariants] = await Promise.all([api.provenance(dataset, table, record), api.invariants(dataset)]);
    return { trace, invariants, table, note };
  }, [dataset, record, tableParam]);

  if (r.state === "loading") return <Loading />;
  if (r.state === "error")
    return (
      <>
        <h1>출처 추적</h1>
        <ErrorBox message={r.message} />
      </>
    );
  const { trace: t, invariants, table, note } = r.data;
  const evidence = Object.entries(t.evidence);
  return (
    <>
      <Crumbs>
        <a href="index.html">카탈로그</a> / <a href={datasetHref(t.dataset_id)}>{t.dataset_id}</a> / {table}
      </Crumbs>
      <h1>출처 추적 {t.record_id}</h1>
      {note && <div className="notice">{note}</div>}
      <h2>원본</h2>
      <dl className="kv">
        <dt>위치</dt>
        <dd className="mono" data-testid="location">
          {t.location}
        </dd>
        <dt>원본 자원</dt>
        <dd className="mono">{t.resource_uri}</dd>
        <dt>내용 해시</dt>
        <dd className="mono">{t.content_hash}</dd>
        <dt>원본 행(0부터)</dt>
        <dd>{t.source_row}</dd>
        <dt>라이선스</dt>
        <dd>{t.license ?? "미확인"}</dd>
      </dl>
      <h2>근거 id</h2>
      {evidence.length ? (
        <dl className="kv" data-testid="evidence">
          {evidence.map(([k, v]) => (
            <div key={k} style={{ display: "contents" }}>
              <dt className="mono">{k}</dt>
              <dd>
                <EvidenceValue k={k} v={v} />
              </dd>
            </div>
          ))}
        </dl>
      ) : (
        <div className="muted">이 데이터셋은 근거 id 컬럼이 없습니다.</div>
      )}
      <h2>출력 행</h2>
      <DataTable columns={Object.keys(t.row)} rows={[Object.values(t.row)]} />
      <h2>계획</h2>
      <dl className="kv">
        <dt>plan_hash</dt>
        <dd className="mono">{t.plan_hash}</dd>
        <dt>plan 출처</dt>
        <dd>{t.plan_origin}</dd>
        <dt>불변식</dt>
        <dd>
          <span className={`badge ${t.verification_ok ? "ok" : "bad"}`} data-testid="verification">
            {t.verification_ok ? "모두 통과" : "위반 있음"}
          </span>
        </dd>
      </dl>
      <h2>불변식 결과</h2>
      <DataTable
        columns={["table", "invariant", "violations"]}
        rows={invariants.map((i) => [i.table, JSON.stringify(i.invariant), i.violations])}
      />
      <details>
        <summary>binding (JSON)</summary>
        <pre>{JSON.stringify(t.binding, null, 2)}</pre>
      </details>
      <details>
        <summary>plan (JSON)</summary>
        <pre>{JSON.stringify(t.plan, null, 2)}</pre>
      </details>
    </>
  );
}
