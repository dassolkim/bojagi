"use client";

import { useState } from "react";
import { api, type Schemas } from "@/api/client";
import { Badge, ErrorBox } from "@/components/ui";
import { datasetHref } from "@/lib";

type Out =
  | { state: "idle" }
  | { state: "running"; ref: string }
  | { state: "error"; message: string }
  | { state: "done"; r: Schemas["IntakeResponse"] };

const EXAMPLES = [
  "doi:10.5281/zenodo.5807719",
  "https://zenodo.org/records/5807719",
  "https://explore.openaire.eu/search/dataset?pid=10.5281/zenodo.5807719",
];

function Record({ r }: { r: Schemas["IntakeRecordResult"] }) {
  return (
    <div className="card" data-record={`${r.repository}/${r.record_id}`}>
      <h3>{r.title ?? r.record_id}</h3>
      <div className="mono muted">
        {r.repository}/{r.record_id}
        {r.landing_page && (
          <>
            {" "}
            <a href={r.landing_page} target="_blank" rel="noreferrer">
              원본
            </a>
          </>
        )}
      </div>
      <dl>
        <dt>라이선스</dt>
        <dd>{r.license ?? "미확인"}</dd>
        <dt>내려받음</dt>
        <dd>{r.downloaded.length > 0 ? r.downloaded.join(", ") : "없음 (이미 받은 파일이거나 대상 없음)"}</dd>
      </dl>
      {r.onboarded.map((o) => (
        <div key={o.dataset_id} className="row gap-top" data-onboarded={o.dataset_id}>
          <Badge arl={o.arl} />
          <a href={datasetHref(o.dataset_id)}>{o.dataset_id}</a>
          <span className="muted">{o.outcome === "built" ? "새로 빌드" : "기존 빌드 재사용"}</span>
          {o.attention.map((a) => (
            <div key={a} className="decide">
              {a}
            </div>
          ))}
        </div>
      ))}
      {r.skipped.length > 0 && (
        <>
          <h2>건너뜀</h2>
          {r.skipped.map((s) => (
            <div key={s.item} className="caveat">
              <span className="mono">{s.item}</span>: {s.why}
            </div>
          ))}
        </>
      )}
    </div>
  );
}

export function IntakeView() {
  const [ref, setRef] = useState("");
  const [out, setOut] = useState<Out>({ state: "idle" });

  async function submit(value: string) {
    const v = value.trim();
    if (!v) return;
    setOut({ state: "running", ref: v });
    try {
      setOut({ state: "done", r: await api.intake(v) });
    } catch (e) {
      setOut({ state: "error", message: e instanceof Error ? e.message : String(e) });
    }
  }

  const running = out.state === "running";
  const built = out.state === "done" ? out.r.records.flatMap((r) => r.onboarded) : [];
  return (
    <>
      <h1>URL로 추가</h1>
      <p className="muted">
        DOI, Zenodo·figshare 레코드나 컬렉션, OpenAIRE 링크, 표 파일 URL을 넣으면 공개(open) 파일만 내려받아 체크섬을
        확인하고 데이터셋으로 등록합니다. 같은 입력을 다시 넣으면 아무것도 내려받지 않습니다.
      </p>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          void submit(ref);
        }}
      >
        <input
          type="text"
          id="ref"
          aria-label="DOI 또는 URL"
          placeholder="doi:10.5281/zenodo.5807719"
          value={ref}
          onChange={(e) => setRef(e.target.value)}
        />
        <button id="intake" type="submit" disabled={running}>
          {running ? "가져오는 중..." : "가져오기"}
        </button>
      </form>
      <div className="row gap-top muted">
        예시:
        {EXAMPLES.map((x) => (
          <button key={x} type="button" className="ghost small" disabled={running} onClick={() => setRef(x)}>
            {x.length > 48 ? `${x.slice(0, 45)}...` : x}
          </button>
        ))}
      </div>
      {running && <div className="notice">{out.ref} 를 해석하고 내려받는 중입니다. 파일 크기에 따라 몇 분 걸릴 수 있습니다.</div>}
      {out.state === "error" && <ErrorBox message={out.message} />}
      {out.state === "done" && (
        <>
          <h2 data-testid="intake-summary">
            레코드 {out.r.records.length}개, 데이터셋 {built.length}개 등록
          </h2>
          <div className="cards">
            {out.r.records.map((r) => (
              <Record key={`${r.repository}/${r.record_id}`} r={r} />
            ))}
          </div>
        </>
      )}
    </>
  );
}
