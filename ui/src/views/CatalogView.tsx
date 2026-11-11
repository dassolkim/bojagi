"use client";

import { useEffect, useState } from "react";
import { api, type Schemas } from "@/api/client";
import { ErrorBox, Badge, Loading } from "@/components/ui";
import { arlMeaning, datasetHref } from "@/lib";

type Summary = Schemas["DatasetSummary"];
type Hit = Schemas["DatasetHit"];

function Card({ s, hit }: { s: Summary; hit?: Hit }) {
  return (
    <div className="card" data-dataset={s.dataset_id}>
      <h3>
        <a href={datasetHref(s.dataset_id)}>{s.title}</a>
      </h3>
      <div className="mono muted">{s.dataset_id}</div>
      <div className="row mt">
        <Badge arl={s.arl} />
        <span className="muted">{arlMeaning(s.arl)}</span>
        {s.attention > 0 && (
          <span className="badge attn" title="사람이 결정할 것">
            결정 {s.attention}건
          </span>
        )}
      </div>
      <dl>
        <dt>출처</dt>
        <dd>{s.source_id}</dd>
        <dt>라이선스</dt>
        <dd>
          {s.license ?? "미확인"} / AI 사용: {s.ai_use}
        </dd>
        <dt>테이블</dt>
        <dd>
          {Object.entries(s.tables)
            .map(([t, n]) => `${t} ${n.toLocaleString()}행`)
            .join(", ")}
        </dd>
        {hit && hit.matched.length > 0 && (
          <>
            <dt>일치</dt>
            <dd>{hit.matched.join(", ")}</dd>
          </>
        )}
      </dl>
    </div>
  );
}

export function CatalogView() {
  const [all, setAll] = useState<Summary[] | null>(null);
  const [query, setQuery] = useState("");
  const [shown, setShown] = useState<{ label: string; items: Summary[]; hits?: Map<string, Hit> } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const showAll = (list: Summary[]) => setShown({ label: `${list.length}개 데이터셋`, items: list });

  useEffect(() => {
    api.datasets().then(
      (list) => {
        setAll(list);
        showAll(list);
      },
      (e: Error) => setError(e.message),
    );
  }, []);

  async function search() {
    const q = query.trim();
    if (!q) {
      setError(null);
      if (all) showAll(all);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const [hits, list] = await Promise.all([api.search(q), all ?? api.datasets()]);
      const byId = new Map(list.map((s) => [s.dataset_id, s]));
      const items = hits.map((h) => byId.get(h.dataset_id)).filter((s): s is Summary => s !== undefined);
      setShown({ label: `"${q}" 검색 결과 ${hits.length}건`, items, hits: new Map(hits.map((h) => [h.dataset_id, h])) });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h1>카탈로그</h1>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          void search();
        }}
      >
        <input
          type="search"
          id="q"
          placeholder="예: hERG IC50"
          aria-label="검색어"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button type="submit" disabled={busy}>
          검색
        </button>
        <button
          type="button"
          className="ghost"
          onClick={() => {
            setQuery("");
            setError(null);
            if (all) showAll(all);
          }}
        >
          전체
        </button>
      </form>
      <div className="muted" data-testid="status">
        {shown?.label}
      </div>
      {error && <ErrorBox message={error} />}
      {!shown && !error && <Loading />}
      <div className="cards" data-testid="cards">
        {shown?.items.map((s) => <Card key={s.dataset_id} s={s} hit={shown.hits?.get(s.dataset_id)} />)}
      </div>
    </>
  );
}
