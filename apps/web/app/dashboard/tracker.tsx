"use client";

import { useEffect, useState, type FormEvent } from "react";

const statuses = ["saved", "applied", "interviewing", "offered", "rejected", "withdrawn", "accepted"] as const;
import { Resumes } from "./resumes";
import { Preparation } from "./preparation";

type Application = {
  id: string;
  updated_at: string;
  company: string;
  position: string;
  job_description: string;
  source_url: string | null;
  application_deadline: string | null;
  status: (typeof statuses)[number];
  interview_date: string | null;
  notes: string | null;
};
type Page = { items: Application[]; next_cursor: string | null };
type Props = { token: string; base: string };

const field = "mt-2 w-full rounded-xl border border-field bg-white p-3";
const button = "rounded-full bg-royal shadow-sm px-5 py-3 font-semibold text-white hover:bg-navy disabled:opacity-50";
const link = "font-semibold text-navy underline underline-offset-4 disabled:opacity-50";

function localTime(value?: string | null) {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

async function request({ base, token }: Props, path: string, options: RequestInit = {}) {
  const response = await fetch(base + "/api/v1/applications" + path, {
    ...options, cache: "no-store",
    headers: {
      Authorization: "Bearer " + token,
      ...(options.body ? { "Content-Type": "application/json" } : {}),
    },
  });
  if (!response.ok) {
    const messages: Record<number, string> = {
      401: "Your session expired. Please sign out and sign in again.",
      404: "This application is unavailable. Refresh your list.",
      422: "Check the required fields, dates and HTTPS source URL.",
    };
    throw new Error(messages[response.status] || "The request failed. Please try again.");
  }
  return response;
}

function errorText(value: unknown) {
  return value instanceof Error && !(value instanceof TypeError)
    ? value.message : "Unable to reach the API. Please try again.";
}

export default function Tracker({ token, base }: Props) {
  const [activeId, setActiveId] = useState("");
  const [selected, setSelected] = useState("");
  const [page, setPage] = useState<Page | null>(null);
  const [cursors, setCursors] = useState<string[]>([""]);
  const [reload, setReload] = useState(0);
  const [editing, setEditing] = useState<Application | null>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const cursor = cursors[cursors.length - 1];

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const query = new URLSearchParams({ limit: "20" });
        if (cursor) query.set("cursor", cursor);
        const response = await request({ base, token }, "?" + query, { signal: controller.signal });
        const result: Page = await response.json();
        if (!controller.signal.aborted) { setPage(result); setError(""); }
      } catch (failure) {
        if (!controller.signal.aborted) { setPage(null); setError(errorText(failure)); }
      }
    }
    void load();
    return () => controller.abort();
  }, [base, token, cursor, reload]);

  function refresh() {
    setPage(null);
    setError("");
    setCursors([""]);
    setReload((value) => value + 1);
  }

  async function change(method: "POST" | "PATCH" | "DELETE", id?: string, body?: string) {
    setBusy(true);
    setError("");
    try {
      await request({ token, base }, id ? "/" + encodeURIComponent(id) : "", { method, body });
      if (method === "POST") setActiveId("");
      setEditing(undefined);
      refresh();
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    const interview = text("interview_date");
    const body = {
      company: text("company"), position: text("position"),
      job_description: text("job_description"),
      source_url: text("source_url") || null,
      application_deadline: text("application_deadline") || null,
      status: text("status"),
      interview_date: interview ? new Date(interview).toISOString() : null,
      notes: text("notes") || null,
    };
    void change(editing ? "PATCH" : "POST", editing?.id, JSON.stringify(body));
  }

  const item = page?.items.find(entry => entry.id === activeId) ?? page?.items[0];
  const locked = busy || editing !== undefined;
  return (
    <section className="mt-6 grid items-start gap-6 lg:grid-cols-[19rem_minmax(0,1fr)]">
      <aside className="grid min-w-0 gap-4">
        <nav aria-label="Applications" className="rounded-3xl border border-line bg-white shadow-panel p-5">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">Applications</h2>
            <button className={link + " text-sm"} disabled={locked} onClick={refresh}>Refresh</button>
          </div>
          <button className={button + " mt-4 w-full text-sm"} disabled={locked} onClick={() => { setEditing(null); setError(""); }}>
            <span aria-hidden="true">＋ </span>Add application
          </button>
          {page && <ul className="mt-4 grid max-h-64 gap-2 overflow-y-auto p-1">
            {page.items.map(entry => (
              <li key={entry.id} className="min-w-0">
                <button className="w-full rounded-xl border border-transparent p-3 text-left text-sm wrap-anywhere hover:bg-wash aria-current:border-royal aria-current:bg-wash aria-current:text-navy"
                  aria-current={entry.id === item?.id ? "true" : undefined} disabled={locked}
                  onClick={() => setActiveId(entry.id)}>
                  <strong className="block">{entry.position}</strong>
                  <span className="text-muted">{entry.company} · <span className="capitalize">{entry.status}</span></span>
                </button>
              </li>
            ))}
          </ul>}
          <div className="mt-2 flex justify-between gap-3 text-sm">
            {cursors.length > 1 && <button className={link} disabled={locked} onClick={() => {
              setPage(null); setCursors(values => values.slice(0,-1));
            }}>Previous</button>}
            {page?.next_cursor && <button className={link} disabled={locked} onClick={() => {
              const next = page.next_cursor;
              if (next) { setPage(null); setCursors(values => [...values, next]); }
            }}>Next</button>}
          </div>
        </nav>
        <Resumes base={base} token={token} selected={selected} onSelect={setSelected} />
      </aside>
      <div className="min-w-0">
      {error && <p role="alert" className="mt-5 text-danger">{error}</p>}
      {editing !== undefined && (
        <form key={editing?.id ?? "new"} onSubmit={save}
          className="mt-7 grid gap-5 rounded-3xl border border-line bg-white shadow-panel p-6 sm:grid-cols-2">
          <h2 className="text-2xl font-semibold sm:col-span-2">{editing ? "Edit application" : "New application"}</h2>
          <label>Company<input name="company" className={field} required maxLength={150} defaultValue={editing?.company} /></label>
          <label>Position<input name="position" className={field} required maxLength={150} defaultValue={editing?.position} /></label>
          <label className="sm:col-span-2">Job description
            <textarea name="job_description" className={field} rows={5} required maxLength={8000} defaultValue={editing?.job_description} />
          </label>
          <label>Source URL (HTTPS)
            <input type="url" name="source_url" className={field} maxLength={2048} pattern="https://.+" defaultValue={editing?.source_url ?? ""} />
          </label>
          <label>Status
            <select name="status" className={field} defaultValue={editing?.status ?? "saved"}>
              {statuses.map((status) => <option key={status} value={status}>{status[0].toUpperCase() + status.slice(1)}</option>)}
            </select>
          </label>
          <label>Application deadline (New York)
            <input name="application_deadline" type="date" className={field} defaultValue={editing?.application_deadline ?? ""} />
          </label>
          <label>Interview (local time)
            <input name="interview_date" type="datetime-local" className={field} defaultValue={localTime(editing?.interview_date)} />
          </label>
          <label className="sm:col-span-2">Notes
            <textarea name="notes" className={field} rows={3} maxLength={4000} defaultValue={editing?.notes ?? ""} />
          </label>
          <div className="flex gap-5 sm:col-span-2">
            <button className={button} disabled={busy}>{busy ? "Saving…" : "Save application"}</button>
            <button type="button" className={link} disabled={busy} onClick={() => { setEditing(undefined); setError(""); }}>Cancel</button>
          </div>
        </form>
      )}
      {!page && !error && <p className="mt-6" role="status">Loading applications…</p>}
      {page && editing === undefined && !item && <div className="rounded-3xl bg-white p-8">
        <h2 className="text-2xl font-semibold">No applications here yet</h2>
        <p className="mt-2 text-muted">Add a co-op or internship posting to start preparing.</p>
      </div>}
      {item && editing === undefined && <>
        <article key={item.id} className="relative isolate overflow-hidden rounded-3xl banner p-6 text-white sm:p-8">
          <svg aria-hidden="true" viewBox="0 0 240 240" className="absolute -top-4 right-0 -z-10 hidden w-56 sm:block">
            <g stroke="var(--sky)" opacity=".32" fill="none">
              {[48,75,104].map(r => <circle key={r} cx="120" cy="120" r={r} />)}
              <path d="M120 0v240M0 120h240" />
            </g>
            <path d="M10 212Q80 136 120 120T220 24" stroke="var(--sky)" strokeDasharray="4 6" fill="none"/>
            <path d="M66 174l35-73 73-35-35 73Z" fill="var(--surface)"/>
            <path d="M101 101l73-35-35 73Z" fill="var(--sky)"/>
            <circle cx="120" cy="120" r="9" fill="var(--ink)"/>
          </svg>
          <div className="wrap-anywhere sm:pr-44">
            <span className="rounded-full bg-accent px-3 py-1 text-xs font-bold text-ink capitalize">{item.status}</span>
            <h2 className="mt-4 text-3xl font-bold tracking-tight sm:text-4xl">{item.position}</h2>
            <p className="mt-1 text-lg font-medium text-blue-100">{item.company}</p>
            <p className="mt-5 text-sm">Deadline · {item.application_deadline ?? "Not set"}</p>
            {item.interview_date && <p className="text-sm">Interview · {new Date(item.interview_date).toLocaleString()}</p>}
          </div>
          <div className="mt-6 flex flex-wrap items-start gap-4 border-t border-white/20 pt-4 text-sm">
            <details className="min-w-0 flex-1">
              <summary className="cursor-pointer font-semibold">Application details</summary>
              {[item.job_description, item.source_url, item.notes].map((text,i) => text &&
                <p key={i} className="mt-3 wrap-anywhere whitespace-pre-wrap">{text}</p>)}
            </details>
            <button className="underline underline-offset-4" disabled={locked} onClick={() => { setEditing(item); setError(""); }}>Edit</button>
            <button className="text-red-100 underline underline-offset-4" disabled={locked} onClick={() => {
              if (window.confirm("Delete " + item.position + " at " + item.company + "?")) void change("DELETE", item.id);
            }}>Delete</button>
          </div>
        </article>
        <Preparation key={item.id + selected + item.updated_at} token={token} base={base} documentId={selected} applicationId={item.id} />
        <p className="mt-4 text-xs leading-5 text-muted">Use synthetic data only. OpenAI processes selected job descriptions and relevant résumé evidence. Review AI suggestions before using them. Your tracker stays unchanged.</p>
      </>}
      </div>
    </section>
  );
}
