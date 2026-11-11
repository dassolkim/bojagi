import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];

const client = createClient<paths>({ baseUrl: process.env.NEXT_PUBLIC_API_BASE ?? "" });

type Result<T> = { data?: T; error?: unknown; response: Response };

/** Server errors are `{error}` (AgentError, HTTP 400) or FastAPI's `{detail}`; surface the text as an Error. */
async function unwrap<T>(call: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await call;
  if (error === undefined && data !== undefined) return data;
  const e = error as { error?: string; detail?: unknown } | undefined;
  throw new Error(e?.error ?? (typeof e?.detail === "string" ? e.detail : `HTTP ${response.status}`));
}

export const api = {
  datasets: () => unwrap(client.GET("/datasets")),
  dataset: (id: string) => unwrap(client.GET("/datasets/{dataset_id}", { params: { path: { dataset_id: id } } })),
  report: () => unwrap(client.GET("/report")),
  evaluations: () => unwrap(client.GET("/eval")),
  invariants: (dataset_id: string) => unwrap(client.GET("/invariants", { params: { query: { dataset_id } } })),
  resolve: (dataset_id: string, record_id: string) =>
    unwrap(client.GET("/resolve", { params: { query: { dataset_id, record_id } } })),
  search: (query: string) => unwrap(client.POST("/tools/search_datasets", { body: { query } })),
  querySql: (sql: string, max_rows: number) => unwrap(client.POST("/tools/query_sql", { body: { sql, max_rows } })),
  intake: (ref: string) => unwrap(client.POST("/intake", { body: { ref } })),
  chatInfo: () => unwrap(client.GET("/chat/info")),
  provenance: (dataset_id: string, table: string, record_id: string) =>
    unwrap(client.POST("/tools/get_provenance", { body: { dataset_id, table, record_id } })),
};

export type ChatEvent = Schemas["ChatEventSchema"];
export type ChatTurn = Schemas["ChatTurn"];

/** POST /chat answers with server-sent events; openapi-fetch reads whole bodies, so this reads the stream itself. */
export async function* chatStream(messages: ChatTurn[], signal?: AbortSignal): AsyncGenerator<ChatEvent> {
  const body: Schemas["ChatRequest"] = { messages };
  const res = await fetch(`${process.env.NEXT_PUBLIC_API_BASE ?? ""}/chat`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) {
    const e = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(e.error ?? `HTTP ${res.status}`);
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buf += value;
    let end;
    while ((end = buf.indexOf("\n\n")) >= 0) {
      const frame = buf.slice(0, end);
      buf = buf.slice(end + 2);
      if (frame.startsWith("data: ")) yield JSON.parse(frame.slice(6)) as ChatEvent;
    }
  }
}
