import { useEffect, useRef, useState } from "react";
import { api, failure, type Report } from "./resumes";

const agents = { coordinator: "Coordinator", career: "Career", interview: "Interview", application: "Application" };
type Result = {
  career: Report | null;
  interview: { technical: string; behavioural: string; objectives: string[] } | null;
  application: { steps: string[]; deadline: string | null; interview_date: string | null } | null;
  trace: { agent: keyof typeof agents; status: "ok" | "insufficient_evidence"; duration_ms: number }[];
};

const card = "min-w-0 rounded-3xl border border-line bg-white shadow-panel p-5 sm:p-6";
const heading = "text-xl font-semibold tracking-tight";
const label = "mt-5 text-xs font-bold uppercase tracking-widest text-royal";

function Results({ result }: { result: Result }) {
  const { career, interview, application, trace } = result;
  return (
    <section aria-label="Preparation results" className="mt-5 grid min-w-0 gap-4 wrap-anywhere text-sm leading-6 xl:grid-cols-2">
      {career && (
        <section className={card + (!interview ? " xl:col-span-2" : "")}>
          <h3 className={heading}>Career review</h3>
          <h4 className={label}>Verified qualifications</h4>
          {!career.matches.length && <p>No supporting passages were found.</p>}
          {career.matches.map(({ qualification, citation }, i) => (
            <details key={i} className="mt-3 rounded-2xl bg-positive-bg text-positive border border-green-200 p-4">
              <summary className="cursor-pointer font-semibold">
                {qualification}
                <span className="mt-1 block text-xs font-medium text-positive">
                  View source · {citation.filename} · page {citation.page}
                </span>
              </summary>
              <blockquote className="mt-3 border-l-2 border-positive pl-3 whitespace-pre-wrap">
                “{citation.quote}”
              </blockquote>
            </details>
          ))}
          <div className="mt-5 rounded-2xl bg-warning-bg border border-amber-200 p-4 text-warning">
            <h4 className="font-semibold">Unverified qualifications &amp; skill gaps</h4>
            {career.unverified.length ? <>
              <p className="mt-1">The retrieved evidence didn’t confirm these requirements.</p>
              <ul className="mt-2 list-disc pl-5">{career.unverified.map((gap, i) => <li key={i}>{gap}</li>)}</ul>
            </> : <p>No additional gaps identified.</p>}
          </div>
          <h4 className={label}>AI recommendations</h4>
          <ul className="mt-2 list-disc space-y-2 pl-5">
            {career.recommendations.map((text, i) => <li key={i}>{text}</li>)}
          </ul>
        </section>
      )}
      {interview && (
        <section className={card + (!career ? " xl:col-span-2" : "")}>
          <h3 className={heading}>Interview preparation</h3>
          {(["technical", "behavioural"] as const).map((kind) => (
            <div key={kind}>
              <h4 className={label}>{kind} question</h4>
              <p className="mt-2 text-lg leading-7">{interview[kind]}</p>
            </div>
          ))}
          <h4 className={label}>Practice objectives</h4>
          <ul className="mt-2 list-disc space-y-2 pl-5">
            {interview.objectives.map((text, i) => <li key={i}>{text}</li>)}
          </ul>
        </section>
      )}
      {application && (
        <section className={card + " xl:col-span-2"}>
          <h3 className={heading}>Preparation checklist</h3>
          <p className="mt-1 text-muted">In priority order · Checks reset when you leave this result.</p>
          <ol className="mt-4 divide-y divide-line">
            {application.steps.map((step, i) => (
              <li key={i}>
                <label className="flex cursor-pointer items-start gap-3 py-3">
                  <input type="checkbox" className="peer mt-1 size-5 shrink-0 accent-royal" />
                  <span className="rounded-full bg-wash text-navy px-2 text-xs leading-6 font-bold">{i + 1}</span>
                  <span className="min-w-0 peer-checked:text-muted peer-checked:line-through">{step}</span>
                </label>
              </li>
            ))}
          </ol>
        </section>
      )}
      <details className={card + " xl:col-span-2"}>
        <summary className="cursor-pointer font-semibold">Agent activity · {trace.length} steps</summary>
        <ol className="mt-3 divide-y divide-line">
          {trace.map(({ agent, status, duration_ms }, i) => (
            <li key={i} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2">
              <span className="font-semibold">{agents[agent]}</span>
              <span className={status === "ok" ? "text-positive" : "text-warning"}>{status === "ok" ? "Complete" : "Insufficient evidence"}</span>
              <span className="ml-auto tabular-nums">{duration_ms} ms</span>
            </li>
          ))}
        </ol>
      </details>
    </section>
  );
}

const actions = [
  ["career", "Career Review", "Check résumé evidence", "M5 3h14v18H5z M9 8h6 M9 12h6 M9 16h3"],
  ["interview", "Interview Preparation", "Practice role-specific questions", "M3 4h18v13H9l-6 4z M7 9h10 M7 12h6"],
  ["application", "Application Planning", "Prioritize next steps", "M3 6l2 2 4-4 M12 6h9 M3 16l2 2 4-4 M12 16h9"],
] as const;

type Props = { token: string; base: string; applicationId: string; documentId: string };
export function Preparation({ token, base, applicationId, documentId }: Props) {
  const [result, setResult] = useState<Result | null>(null);
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);

  async function run(mode: "review" | typeof actions[number][0], name: string) {
    if (active.current) return;
    const controller = new AbortController();
    active.current = controller;
    const timeout = AbortSignal.timeout(40000);
    setPending(name);
    setError("");
    setResult(null);
    try {
      const response = await api({ base, token }, "agents/run", {
        method: "POST", signal: AbortSignal.any([controller.signal, timeout]),
        body: JSON.stringify({ mode, application_id: applicationId,
          document_id: mode === "career" || mode === "review" ? documentId : undefined }),
      });
      const data: Result = await response.json();
      const expected = mode === "review" ? ["career","interview","application"] : [mode];
      if (data.trace.map(t => t.agent).join() !== ["coordinator", ...expected].join()
          || actions.some(([key]) => expected.includes(key) !== Boolean(data[key]))
          || data.career?.matches.some(m => m.citation.document_id !== documentId))
        throw new Error("Unable to verify these results. Refresh and try again.");
      if (!controller.signal.aborted) setResult(data);
    } catch (err) {
      if (!controller.signal.aborted) setError(timeout.aborted ? "Preparation timed out. Try again." : failure(err));
    } finally {
      active.current = null;
      if (!controller.signal.aborted) setPending("");
    }
  }

  return <section aria-label="Application preparation" className="mt-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h3 className={heading}>Preparation tools</h3>
      <button disabled={!documentId || !!pending} onClick={() => run("review","Complete Application Preparation")}
        className="rounded-full bg-royal text-white shadow-sm px-5 py-3 text-sm font-bold enabled:hover:bg-navy disabled:bg-slate-200 disabled:text-muted">
        Complete Application Preparation <span aria-hidden="true">↗</span>
      </button>
    </div>
    <p className="my-3 text-sm text-muted">{documentId ? "Run all three tools together or choose one below." :
      "Select a résumé to unlock Career Review and complete preparation."}</p>
    <div className="grid gap-3 sm:grid-cols-3" aria-busy={!!pending}>
      {actions.map(([mode, title, hint, path]) => (
        <div key={mode} className="relative flex items-center gap-3 rounded-2xl border border-line bg-white shadow-panel p-4 text-left transition has-enabled:hover:border-royal has-disabled:opacity-60 sm:flex-col sm:items-start">
          <svg aria-hidden="true" viewBox="0 0 24 24" className="size-9 shrink-0 rounded-xl bg-wash p-2 text-navy" fill="none" stroke="currentColor" strokeWidth="1.8"><path d={path}/></svg>
          <div>
            <button aria-describedby={`hint-${mode}`} disabled={!!pending || (mode === "career" && !documentId)}
              onClick={() => run(mode,title)}
              className="block text-left text-[15px] font-bold after:absolute after:inset-0 after:rounded-2xl">
              {title}
            </button>
            <p id={`hint-${mode}`} className="text-sm text-muted">{hint}</p>
          </div>
        </div>
      ))}
    </div>
    <p role="status" className={result ? "mt-4 text-sm font-semibold text-positive" : "mt-4 text-sm font-semibold text-navy"}>{pending ? pending+" in progress…" : result ? "Preparation ready" : ""}</p>
    {error && <p role="alert" className="mt-4 rounded-xl bg-danger-bg p-4 text-danger">{error}</p>}
    {result && <Results result={result} />}
  </section>;
}
