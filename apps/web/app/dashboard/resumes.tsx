"use client";

import { useEffect, useState, type FormEvent } from "react";

type Auth = { base: string; token: string };
type Resume = { id: string; filename: string; chunk_count: number; created_at: string };
type Page = { items: Resume[]; next_cursor: string | null };
export type Report = {
  matches: {
    qualification: string;
    citation: { document_id: string; filename: string; page: number; chunk_index: number; quote: string };
  }[];
  unverified: string[];
  recommendations: string[];
};

const button = "rounded-full bg-[#123733] px-5 py-3 font-semibold text-white hover:bg-teal-800 disabled:opacity-50";
const link = "font-semibold text-teal-800 underline underline-offset-4 disabled:opacity-50";

export async function api({ base, token }: Auth, path: string, options: RequestInit = {}) {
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
      422: path === "agents/run" ? "Check your application and résumé selection." : "Check your selection and use an unlocked PDF with selectable text.",
      429: "Too many attempts. Please wait one minute.",
      503: "The service is unavailable. Refresh before retrying.",
      504: "Processing timed out. Refresh before retrying.",
    };
    throw new Error(messages[response.status] || "Request failed. Please try again.");
  }
  return response;
}

export function failure(error: unknown) {
  return error instanceof Error && error.constructor === Error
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
    <section className="min-w-0 rounded-3xl border border-black/10 bg-white p-5">
      <h2 className="text-lg font-semibold">Your résumés</h2>
      {busy && <div role="status" className="mt-4">
        <p>{busy}</p><progress className="w-full accent-teal-700" aria-label={busy} />
      </div>}
      {error && <p role="alert" className="mt-4 text-red-800">{error}</p>}
      {!busy && !error && !docs.length && <p className="mt-4">No résumés yet.</p>}
      {docs.length > 0 && <fieldset className="mt-3 min-w-0 text-sm" disabled={!!busy}>
        <legend className="font-medium">Choose a résumé for review</legend>
        {docs.map((doc) => (
          <div key={doc.id} className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <label className="min-w-0 cursor-pointer wrap-anywhere">
              <input type="radio" name="resume" className="mr-3 accent-teal-800"
                checked={selected === doc.id} onChange={() => onSelect(doc.id)} />
              {doc.filename} · {new Date(doc.created_at).toLocaleDateString()}
            </label>
            <button className="text-xs font-semibold text-red-800 underline underline-offset-4"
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
      <details className="mt-4 border-t border-black/10 pt-3">
        <summary className="cursor-pointer text-sm font-semibold text-teal-800">Manage résumés</summary>
      <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
        Use synthetic résumés only during testing. OpenAI processes extracted text
        and selected job descriptions. Supabase stores text and embeddings.
        Keep up to 10 résumés. Each PDF needs selectable text and can contain up to 5 MiB, 20 pages and 40,000 characters.
      </p>
      <form onSubmit={upload} className="mt-5 grid min-w-0 gap-4">
        <input aria-label="Résumé PDF" type="file" name="file" required
          accept=".pdf,application/pdf" disabled={!!busy}
          className="min-w-0 w-full text-sm file:mr-3 file:rounded-xl file:bg-teal-50 file:p-3" />
        <button className={button} disabled={!!busy}>Upload résumé</button>
        <button type="button" className={link} disabled={!!busy} onClick={refresh}>Refresh résumés</button>
      </form>
      </details>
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
