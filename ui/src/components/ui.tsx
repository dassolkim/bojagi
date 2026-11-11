import type { ReactNode } from "react";
import { arlMeaning } from "@/lib";

export function ErrorBox({ message }: { message: string }) {
  return (
    <div className="error" role="alert" data-testid="error">
      {message}
    </div>
  );
}

export const Loading = () => <div className="muted">불러오는 중...</div>;

export const Badge = ({ arl }: { arl: number }) => (
  <span className={`badge arl${arl}`} title={arlMeaning(arl)} data-testid="arl">
    ARL L{arl}
  </span>
);

export function fmtCell(v: unknown): ReactNode {
  if (v === undefined) return "-";
  if (v === null) return <span className="muted">NULL</span>;
  return typeof v === "object" ? JSON.stringify(v) : String(v);
}

export function DataTable({
  columns,
  rows,
  cell = (v) => fmtCell(v),
}: {
  columns: string[];
  rows: unknown[][];
  cell?: (value: unknown, col: number, row: unknown[]) => ReactNode;
}) {
  return (
    <div className="tablewrap">
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((v, j) => (
                <td key={j}>{cell(v, j, r)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const Crumbs = ({ children }: { children: ReactNode }) => <div className="muted">{children}</div>;
