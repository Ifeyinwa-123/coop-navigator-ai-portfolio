"use client";

import { useEffect, useState, type FormEvent } from "react";

type Auth = { base: string; token: string };
type Resume = { id: string; filename: string; chunk_count: number; created_at: string };
type Page = { items: Resume[]; next_cursor: string | null };
type Report = {
  matches: {
    qualification: string;
    citation: { document_id: string; filename: string; page: number; chunk_index: number; quote: string };
  }[];
  unverified: string[];
  recommendations: string[];
};

const button = "rounded-full bg-[#123733] px-5 py-3 font-semibold text-white hover:bg-teal-800 disabled:opacity-50";
const link = "font-semibold text-teal-800 underline underline-offset-4 disabled:opacity-50";

async function api({ base, token }: Auth, path: string, options: RequestInit = {}) {
  const response = await fetch(`${base}/api/v1/${path}`, {
    ...options, cache: "no-store",
    headers: {
      Authorization: `Bearer ${token}`,
      ...(typeof options.body === "string" ? { "Content-Type": "application/json" } : {}),
    },
  });
  if (!response.ok) {
    const messages: Record<number, string> = {
      401: "Please sign in again.",
      403: "Uploads are disabled while privacy checks are pending.",
      404: "This item is unavailable. Refresh your list.",
      409: path === "documents"
        ? "You can keep up to 10 résumés. Delete one before uploading another."
        : "This posting changed. Refresh and try again.",
      413: "Use a PDF within the file, page and text limits.",
      415: "Choose a PDF file.",
      422: "Check your selection and use an unlocked PDF with selectable text.",
      429: "Too many attempts. Please wait one minute.",
      503: "The résumé service is unavailable. Refresh before retrying.",
      504: "Processing timed out. Refresh before retrying.",
    };
    throw new Error(messages[response.status] || "Request failed. Please try again.");
  }
  return response;
}

function failure(error: unknown) {
  return error instanceof Error && !(error instanceof TypeError)
    ? error.message : "Unable to reach the API. Refresh before retrying.";
}

type ResumeProps = Auth & { selected: string; onSelect: (id: string) => void };

export function Resumes({ base, token, selected, onSelect }: ResumeProps) {
  const [docs, setDocs] = useState<Resume[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [busy, setBusy] = useState("Loading résumés…");
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await api({ base, token }, "documents", { signal: controller.signal });
        const page: Page = await response.json();
        if (!controller.signal.aborted) {
          setDocs(page.items);
          setCursor(page.next_cursor);
          setError("");
          onSelect("");
        }
      } catch (err) {
        if (!controller.signal.aborted) setError(failure(err));
      } finally {
        if (!controller.signal.aborted) setBusy("");
      }
    }
    void load();
    return () => controller.abort();
  }, [base, token, reload, onSelect]);

  function refresh() {
    onSelect("");
    setBusy("Loading résumés…");
    setError("");
    setReload((v) => v + 1);
  }

  async function run(label: string, task: () => Promise<void>) {
    setBusy(label);
    setError("");
    try { await task(); }
    catch (err) { setError(failure(err)); }
    finally { setBusy(""); }
  }

  function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const body = new FormData(form);
    const file = body.get("file");
    if (!(file instanceof File) || !file.size || !/\.pdf$/i.test(file.name)) {
      setError("Choose a nonempty PDF.");
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setError("Choose a file no larger than 5 MiB.");
      return;
    }
    void run("Uploading and indexing your résumé…", async () => {
      const response = await api({ base, token }, "documents", { method: "POST", body });
      const doc: Resume = await response.json();
      setDocs((items) => [doc, ...items.filter((item) => item.id !== doc.id)]);
      onSelect(doc.id);
      form.reset();
    });
  }

  return (
    <section className="my-8 rounded-3xl border border-black/10 bg-white p-6">
      <h2 className="text-2xl font-semibold">Your résumés</h2>
      <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
        Use synthetic résumés only during testing. OpenAI processes extracted text
        and selected job descriptions. Supabase stores text and embeddings.
        Keep up to 10 résumés. Each PDF needs selectable text and can contain up to 5 MiB, 20 pages and 40,000 characters.
      </p>
      <form onSubmit={upload} className="mt-5 flex flex-wrap items-center gap-4">
        <input aria-label="Résumé PDF" type="file" name="file" required
          accept=".pdf,application/pdf" disabled={!!busy}
          className="min-w-0 max-w-full file:mr-3 file:rounded-xl file:bg-teal-50 file:p-3" />
        <button className={button} disabled={!!busy}>Upload résumé</button>
        <button type="button" className={link} disabled={!!busy} onClick={refresh}>Refresh résumés</button>
      </form>
      {busy && <div role="status" className="mt-4">
        <p>{busy}</p><progress className="w-full accent-teal-700" aria-label={busy} />
      </div>}
      {error && <p role="alert" className="mt-4 text-red-800">{error}</p>}
      {!busy && !error && !docs.length && <p className="mt-4">No résumés yet.</p>}
      {docs.length > 0 && <fieldset className="mt-6 min-w-0" disabled={!!busy}>
        <legend className="font-medium">Choose one résumé for job matching</legend>
        {docs.map((doc) => (
          <div key={doc.id} className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <label className="min-w-0 cursor-pointer wrap-anywhere">
              <input type="radio" name="resume" className="mr-3 accent-teal-800"
                checked={selected === doc.id} onChange={() => onSelect(doc.id)} />
              {doc.filename} · {new Date(doc.created_at).toLocaleDateString()}
            </label>
            <button className="font-semibold text-red-800 underline underline-offset-4"
              onClick={() => {
                if (!window.confirm(`Delete ${doc.filename} and its indexed text?`)) return;
                void run("Deleting résumé…", async () => {
                  await api({ base, token }, `documents/${doc.id}`, { method: "DELETE" });
                  setDocs((items) => items.filter((item) => item.id !== doc.id));
                  if (selected === doc.id) onSelect("");
                });
              }}>Delete résumé</button>
          </div>
        ))}
      </fieldset>}
      {cursor && <button className={link} disabled={!!busy} onClick={() => {
        void run("Loading more résumés…", async () => {
          const response = await api({ base, token }, `documents?cursor=${encodeURIComponent(cursor)}`);
          const page: Page = await response.json();
          setDocs((items) => [...items, ...page.items]);
          setCursor(page.next_cursor);
        });
      }}>Load more résumés</button>}
    </section>
  );
}

type MatchProps = Auth & { documentId: string; applicationId: string };

export function Match({ base, token, documentId, applicationId }: MatchProps) {
  const [report, setReport] = useState<Report | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function analyze() {
    setBusy(true);
    setReport(null);
    setError("");
    try {
      const response = await api({ base, token }, `applications/${applicationId}/match`, {
        method: "POST", body: JSON.stringify({ document_id: documentId }),
      });
      const result: Report = await response.json();
      if (result.matches.some((item) => item.citation.document_id !== documentId))
        throw new Error("Unable to verify these sources. Please try again.");
      setReport(result);
    } catch (err) {
      setError(failure(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-5 border-t border-black/10 pt-5">
      <button className={button} disabled={!documentId || busy} onClick={analyze}>
        {busy ? "Analyzing…" : "Analyze Job Match"}
      </button>
      {!documentId && <p className="mt-2 text-sm text-slate-600">Select a résumé above first.</p>}
      {busy && <p role="status" className="mt-3">Checking résumé evidence against the posting…</p>}
      {error && <p role="alert" className="mt-3 text-red-800">{error}</p>}
      {report && <section aria-live="polite" className="mt-5 space-y-4 rounded-2xl bg-teal-50 p-5 wrap-anywhere">
        <h3 className="text-xl font-semibold">Supported qualifications</h3>
        {!report.matches.length && <p>No verified matches found in the retrieved text.</p>}
        {report.matches.map(({ qualification, citation }, index) => (
          <div key={index}>
            <h4 className="font-semibold">{qualification}</h4>
            <blockquote className="my-2 border-l-2 border-teal-700 pl-4 whitespace-pre-wrap">
              “{citation.quote}”
            </blockquote>
            <p className="text-sm text-teal-900">{citation.filename} · page {citation.page}</p>
          </div>
        ))}
        <h3 className="text-xl font-semibold">Missing or unverified evidence</h3>
        <p className="text-sm">These requirements could not be confirmed from the retrieved text.</p>
        {!report.unverified.length && <p>No additional requirements identified.</p>}
        <ul className="list-disc space-y-2 pl-5">
          {report.unverified.map((item, index) => <li key={index}>{item}</li>)}
        </ul>
        <h3 className="text-xl font-semibold">Résumé recommendations</h3>
        <ul className="list-disc space-y-2 pl-5">
          {report.recommendations.map((item, index) => <li key={index}>{item}</li>)}
        </ul>
      </section>}
    </div>
  );
}
