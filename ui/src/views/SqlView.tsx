"use client";

import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, type Schemas } from "@/api/client";
import { DataTable, ErrorBox, fmtCell } from "@/components/ui";
import { provenanceHref } from "@/lib";

const DEFAULT_SQL = "SELECT dataset_id, count(*) AS n FROM measurement GROUP BY 1 ORDER BY 1";

type Out = { state: "idle" } | { state: "running" } | { state: "error"; message: string } | { state: "done"; r: Schemas["QueryResult"] };

export function SqlView() {
  const initial = useSearchParams().get("sql");
  const [sql, setSql] = useState(initial ?? DEFAULT_SQL);
  const [maxRows, setMaxRows] = useState("200");
  const [out, setOut] = useState<Out>({ state: "idle" });
  const latest = useRef(0);

  async function execute() {
    const ticket = ++latest.current;
    setOut({ state: "running" });
    try {
      const r = await api.querySql(sql, Number(maxRows) || 200);
      if (ticket === latest.current) setOut({ state: "done", r });
    } catch (e) {
      if (ticket === latest.current) setOut({ state: "error", message: e instanceof Error ? e.message : String(e) });
    }
  }

  useEffect(() => {
    if (initial !== null) void execute();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const running = out.state === "running";
  return (
    <>
      <h1>SQL 놀이터</h1>
      <p className="muted">
        읽기 전용 SELECT 한 문장. 공통 뷰 measurement, compound 또는 &quot;&lt;dataset_id&gt;&quot;.table 을 조회합니다.
        Ctrl/Cmd+Enter 로 실행.
      </p>
      <textarea
        id="sql"
        aria-label="SQL"
        spellCheck={false}
        value={sql}
        onChange={(e) => setSql(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
            e.preventDefault();
            void execute();
          }
        }}
      />
      <div className="row gap-top">
        <button id="run" type="button" disabled={running} onClick={() => void execute()}>
          실행
        </button>
        <label>
          max_rows{" "}
          <input
            type="number"
            id="max_rows"
            min={1}
            max={10000}
            value={maxRows}
            onChange={(e) => setMaxRows(e.target.value)}
          />
        </label>
      </div>
      <div data-testid="result">
        {out.state === "running" && <div className="muted">실행 중...</div>}
        {out.state === "error" && <ErrorBox message={out.message} />}
        {out.state === "done" && <Result r={out.r} />}
      </div>
    </>
  );
}

function Result({ r }: { r: Schemas["QueryResult"] }) {
  const di = r.columns.indexOf("dataset_id");
  const ri = r.columns.indexOf("record_id");
  return (
    <>
      <div className="muted" data-testid="rowcount">
        {r.rows.length}행
      </div>
      {r.note && (
        <div className="notice" data-testid="note">
          {r.note}
        </div>
      )}
      {r.truncated && (
        <div className="notice" data-testid="truncated">
          max_rows 도달: {r.rows.length}행까지만 표시했습니다. 더 보려면 max_rows 를 올리거나 조건을 좁히세요.
        </div>
      )}
      <DataTable
        columns={r.columns}
        rows={r.rows}
        cell={(v, i, row) =>
          i === ri && di >= 0 && v !== null && row[di] !== null ? (
            <a href={provenanceHref(String(row[di]), String(v))} data-testid="record-link">
              {String(v)}
            </a>
          ) : (
            fmtCell(v)
          )
        }
      />
    </>
  );
}
