"use client";

import { useEffect, useRef, useState } from "react";
import { api, chatStream, type ChatEvent, type ChatTurn, type Schemas } from "@/api/client";
import { DataTable, ErrorBox } from "@/components/ui";
import { datasetHref, provenanceHref, sqlHref } from "@/lib";

type Call = { call: Schemas["ToolCall"]; result?: Schemas["ToolResult"] };
type Step = { kind: "text"; text: string } | { kind: "tool"; id: string };
type Answer = { steps: Step[]; calls: Record<string, Call>; done?: Schemas["Done"]; error?: string };
type Exchange = { question: string; answer: Answer };

const SAMPLES = [
  "hERG IC50 데이터가 있는 데이터셋은? 측정값 수도 알려줘",
  "hERG에서 IC50이 10 nM 미만인 화합물은 몇 개야?",
  "Caco-2 투과도 데이터의 단위와 주의사항은?",
];

function apply(a: Answer, ev: ChatEvent): Answer {
  switch (ev.type) {
    case "text": {
      const last = a.steps.at(-1);
      const steps =
        last?.kind === "text"
          ? [...a.steps.slice(0, -1), { kind: "text" as const, text: last.text + ev.delta }]
          : [...a.steps, { kind: "text" as const, text: ev.delta }];
      return { ...a, steps };
    }
    case "tool_call":
      return {
        ...a,
        steps: [...a.steps, { kind: "tool", id: ev.call_id }],
        calls: { ...a.calls, [ev.call_id]: { call: ev } },
      };
    case "tool_result": {
      const c = a.calls[ev.call_id];
      return c ? { ...a, calls: { ...a.calls, [ev.call_id]: { ...c, result: ev } } } : a;
    }
    case "done":
      return { ...a, done: ev };
    case "error":
      return { ...a, error: ev.message };
    default:
      return a;
  }
}

function Evidence({ c: { call, result } }: { c: Call }) {
  const args = call.args as Record<string, unknown>;
  const sql = typeof args.sql === "string" ? args.sql : null;
  const ds = typeof args.dataset_id === "string" ? args.dataset_id : null;
  const content = result?.content as { columns?: string[]; rows?: unknown[][] } | null | undefined;
  return (
    <div className={`toolcall ${result ? (result.ok ? "ok" : "bad") : "pending"}`} data-testid="tool-call">
      <div className="row">
        <span className="mono">{call.tool}</span>
        <span className="muted">{result ? result.summary : "실행 중..."}</span>
        {sql && (
          <a className="btn ghost small" href={sqlHref(sql)}>
            SQL 놀이터에서 열기
          </a>
        )}
        {ds && call.tool === "describe_dataset" && <a href={datasetHref(ds)}>{ds}</a>}
        {ds && call.tool === "get_provenance" && typeof args.record_id === "string" && (
          <a href={provenanceHref(ds, args.record_id)}>출처 보기</a>
        )}
      </div>
      <details>
        <summary className="muted">인자{content ? "와 결과" : ""}</summary>
        <pre>{sql ?? JSON.stringify(call.args, null, 1)}</pre>
        {content?.columns && content.rows && <DataTable columns={content.columns} rows={content.rows} />}
        {content && !content.columns && <pre>{JSON.stringify(content, null, 1).slice(0, 4000)}</pre>}
      </details>
    </div>
  );
}

const ToolStep = ({ c }: { c: Call | undefined }) => (c ? <Evidence c={c} /> : null);

function AnswerView({ a }: { a: Answer }) {
  return (
    <div className="answer" data-testid="answer">
      {a.steps.map((s, i) =>
        s.kind === "text" ? (
          <p key={i} className="said">
            {s.text}
          </p>
        ) : (
          <ToolStep key={s.id} c={a.calls[s.id]} />
        ),
      )}
      {a.error && <ErrorBox message={a.error} />}
      {a.done && (
        <div className="muted small" data-testid="done">
          도구 호출 {a.done.tool_calls}회
          {a.done.input_tokens != null && ` · 토큰 ${a.done.input_tokens.toLocaleString()} / ${a.done.output_tokens ?? 0}`}
        </div>
      )}
    </div>
  );
}

const textOf = (a: Answer) =>
  a.steps.flatMap((s) => (s.kind === "text" ? [s.text] : [])).join("\n").trim();

function ModelLine({ info }: { info: Schemas["ChatInfo"] }) {
  const hidden = info.hidden_datasets;
  return (
    <p className="small" data-testid="chat-model">
      모델 <span className="mono">{info.model}</span> ({info.locality === "external" ? "외부 API" : "이 컴퓨터"})
      {info.locality === "external" &&
        (hidden.length > 0
          ? ` · 제한 데이터셋 ${hidden.length}개는 이 모델에 보이지 않습니다: ${hidden.join(", ")}`
          : " · 제한 데이터셋 없음")}
    </p>
  );
}

export function ChatView() {
  const [info, setInfo] = useState<Schemas["ChatInfo"] | null>(null);
  useEffect(() => {
    api.chatInfo().then(setInfo, () => setInfo(null));
  }, []);
  const [log, setLog] = useState<Exchange[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);

  async function ask(question: string) {
    const text = question.trim();
    if (!text || busy) return;
    const history: ChatTurn[] = log.flatMap((x) => [
      { role: "user", content: x.question },
      { role: "assistant", content: textOf(x.answer) },
    ]);
    const idx = log.length;
    setLog((l) => [...l, { question: text, answer: { steps: [], calls: {} } }]);
    setQ("");
    setBusy(true);
    const ctl = new AbortController();
    abort.current = ctl;
    const update = (f: (a: Answer) => Answer) =>
      setLog((l) => l.map((x, i) => (i === idx ? { ...x, answer: f(x.answer) } : x)));
    try {
      for await (const ev of chatStream([...history, { role: "user", content: text }], ctl.signal)) {
        update((a) => apply(a, ev));
      }
    } catch (e) {
      if (!ctl.signal.aborted) update((a) => ({ ...a, error: e instanceof Error ? e.message : String(e) }));
    } finally {
      setBusy(false);
      abort.current = null;
    }
  }

  return (
    <>
      <h1>에이전트 채팅</h1>
      <p className="muted">
        모델이 MCP와 같은 도구(search_datasets, describe_dataset, query_sql, get_provenance)로 답합니다. 도구 호출과
        결과가 근거로 함께 표시됩니다.
      </p>
      {info && <ModelLine info={info} />}
      {log.map((x, i) => (
        <div key={i} className="exchange">
          <div className="asked">{x.question}</div>
          <AnswerView a={x.answer} />
        </div>
      ))}
      <form
        className="row gap-top"
        onSubmit={(e) => {
          e.preventDefault();
          void ask(q);
        }}
      >
        <input type="text" aria-label="질문" placeholder="데이터에 대해 물어보세요" value={q} onChange={(e) => setQ(e.target.value)} />
        {busy ? (
          <button type="button" className="ghost" onClick={() => abort.current?.abort()}>
            중지
          </button>
        ) : (
          <button type="submit">보내기</button>
        )}
      </form>
      {log.length === 0 && (
        <div className="row gap-top muted">
          예시:
          {SAMPLES.map((s) => (
            <button key={s} type="button" className="ghost small" onClick={() => void ask(s)}>
              {s}
            </button>
          ))}
        </div>
      )}
    </>
  );
}
