"use client";

import { useEffect, useState } from "react";

const base = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000")
  .replace(/\/+$/, "");

const labels = {
  checking: "Checking API",
  online: "API online",
  offline: "API unavailable",
};

export default function Health() {
  const [attempt, setAttempt] = useState(0);
  const [status, setStatus] = useState<keyof typeof labels>("checking");

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => controller.abort(), 5000);

    async function check() {
      try {
        const response = await fetch(`${base}/api/v1/health`, {
          cache: "no-store",
          signal: controller.signal,
        });
        const ok = response.status === 200 && (await response.json())?.status === "ok";
        if (active) setStatus(ok ? "online" : "offline");
      } catch {
        if (active) setStatus("offline");
      } finally {
        window.clearTimeout(timeout);
      }
    }

    void check();
    return () => {
      active = false;
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [attempt]);

  return (
    <div className="flex flex-wrap items-center gap-3 text-sm font-medium">
      <span role="status" className="inline-flex items-center gap-2">
        <span aria-hidden="true" className={`size-2 rounded-full ${
          status === "online" ? "bg-emerald-600" :
          status === "offline" ? "bg-red-600" : "bg-amber-500"
        }`} />
        {labels[status]}
      </span>
      <button
        type="button"
        disabled={status === "checking"}
        className="cursor-pointer underline underline-offset-4 disabled:cursor-wait disabled:opacity-50"
        onClick={() => {
          setStatus("checking");
          setAttempt((current) => current + 1);
        }}
      >
        {status === "offline" ? "Retry" : "Recheck"}
      </button>
    </div>
  );
}
