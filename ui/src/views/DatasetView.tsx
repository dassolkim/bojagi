"use client";

import { useSearchParams } from "next/navigation";
import { api, type Schemas } from "@/api/client";
import { Badge, Crumbs, DataTable, ErrorBox, Loading } from "@/components/ui";
import { useLoad } from "@/components/useLoad";
import { arlMeaning, pct, sqlHref } from "@/lib";

type TableDoc = Awaited<ReturnType<typeof api.dataset>>["dictionary"]["tables"][number];

function TableSection({ t, meta }: { t: TableDoc; meta: Record<string, Schemas["ColumnMeta"]> }) {
  const rows = t.columns.map((c) => {
    const m = meta[c.name];
    return [
      c.name + (c.evidence ? " (근거 id)" : ""),
      c.dtype,
      c.unit ?? "",
      m?.concept ?? "",
      pct(c.null_rate),
      c.description,
      (m?.lineage ?? []).join("; "),
    ];
  });
  return (
    <section data-table={t.name}>
      <h2>
        테이블 {t.name}{" "}
        <span className="muted">
          {t.rows.toLocaleString()}행 (원본 {t.source_rows.toLocaleString()}행, 필터 제외 {t.dropped_by_filter}, 중복 제외{" "}
          {t.dropped_by_dedupe})
        </span>
      </h2>
      {t.doc && <p className="muted">{t.doc}</p>}
      {t.caveats.map((c) => (
        <div className="caveat" data-testid="caveat" key={c}>
          <b>주의 </b>
          {c}
        </div>
      ))}
      <h2>데이터 사전</h2>
      <div data-testid="dictionary">
        <DataTable
          columns={["column", "dtype", "unit", "concept", "null rate", "description", "lineage"]}
          rows={rows}
          cell={(v, i) => (i === 5 ? <span className="wrapcell">{String(v)}</span> : String(v))}
        />
      </div>
      {t.examples.length > 0 && <h2>예시 질의</h2>}
      {t.examples.map((e) => (
        <div className="example" data-testid="example" key={e.sql}>
          <div>{e.question}</div>
          <pre>{e.sql}</pre>
          <a className="btn small ghost" href={sqlHref(e.sql)}>
            SQL 놀이터에서 열기
          </a>
        </div>
      ))}
    </section>
  );
}

export function DatasetView() {
  const id = useSearchParams().get("id");
  const r = useLoad(async () => {
    if (!id) throw new Error("id 파라미터가 없습니다");
    return api.dataset(id);
  }, [id]);

  if (r.state === "loading") return <Loading />;
  if (r.state === "error")
    return (
      <>
        <h1>데이터셋 상세</h1>
        <ErrorBox message={r.message} />
      </>
    );
  const d = r.data;
  const s = d.summary;
  const arl = d.arl;
  const tables = d.dictionary.tables;
  return (
    <>
      <Crumbs>
        <a href="index.html">카탈로그</a> / {s.dataset_id}
      </Crumbs>
      <h1>{s.title}</h1>
      <div className="row">
        <Badge arl={s.arl} />
        <span>{arlMeaning(s.arl)}</span>
        <span className="muted">build {s.build_id}</span>
      </div>
      {d.dictionary.description && (
        <p className="mt" data-testid="description">
          {d.dictionary.description}
        </p>
      )}
      <dl className="kv mt">
        <dt>dataset_id</dt>
        <dd className="mono">{s.dataset_id}</dd>
        {d.dictionary.identifiers.length > 0 && (
          <>
            <dt>식별자</dt>
            <dd className="mono" data-testid="identifiers">
              {d.dictionary.identifiers.map((x, i) => (
                <span key={x}>
                  {i > 0 && ", "}
                  {x.startsWith("doi:") ? <a href={`https://doi.org/${x.slice(4)}`}>{x}</a> : x}
                </span>
              ))}
            </dd>
          </>
        )}
        {d.dictionary.landing_page && (
          <>
            <dt>소개 페이지</dt>
            <dd>
              <a href={d.dictionary.landing_page}>{d.dictionary.landing_page}</a>
            </dd>
          </>
        )}
        {d.dictionary.keywords.length > 0 && (
          <>
            <dt>키워드</dt>
            <dd>{d.dictionary.keywords.join(", ")}</dd>
          </>
        )}
        <dt>출처</dt>
        <dd>{s.source_id}</dd>
        <dt>라이선스 / AI 사용</dt>
        <dd>
          {s.license ?? "미확인"} / {s.ai_use}
        </dd>
        <dt>접근 등급</dt>
        <dd>
          {s.access_class} (학습용 반출 {s.training_export_allowed ? "허용" : "불가"})
        </dd>
        <dt>공통 뷰</dt>
        <dd className="mono">{d.dictionary.conformed_views.join(", ") || "-"}</dd>
      </dl>
      <h2>사람이 결정할 것</h2>
      {d.attention.length ? (
        d.attention.map((a) => (
          <div className="decide" data-testid="attention" key={a}>
            {a}
          </div>
        ))
      ) : (
        <div className="muted">없음</div>
      )}
      {arl.open_items.length > 0 && (
        <>
          <h2>ARL 미충족 항목</h2>
          <ul>
            {arl.open_items.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        </>
      )}
      {tables.map((t) => (
        <TableSection key={t.name} t={t} meta={d.column_meta[t.name] ?? {}} />
      ))}
    </>
  );
}
