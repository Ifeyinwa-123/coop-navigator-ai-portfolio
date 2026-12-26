"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { createClient, type Session, type SupabaseClient } from "@supabase/supabase-js";
import Tracker from "./tracker";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
const base = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
let browserClient: SupabaseClient | undefined;

function getClient() {
  if (!url || !key?.startsWith("sb_publishable_") || key.includes("REPLACE_ME"))
    throw new Error("Missing Supabase settings");
  browserClient ??= createClient(url, key);
  return browserClient;
}

const button = "rounded-full bg-royal shadow-sm px-6 py-3 font-semibold text-white hover:bg-navy disabled:opacity-50";
const input = "mt-2 w-full rounded-xl border border-field bg-white px-4 py-3";
type Identity = { id: string; email: string };

export default function Dashboard() {
  const [session, setSession] = useState<Session | null>();
  const [register, setRegister] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setNotice] = useState({ text: "", success: false });
  function setMessage(text: string, success = false) {
    setNotice({ text, success });
  }
  const [configured, setConfigured] = useState(true);

  useEffect(() => {
    let active = true;
    let unsubscribe: (() => void) | undefined;
    async function initialize() {
      try {
        const hash = new URLSearchParams(window.location.hash.slice(1));
        const query = new URLSearchParams(window.location.search);
        const failed = hash.has("error") || query.has("error");
        const client = getClient();
        const { data } = client.auth.onAuthStateChange((_event, next) => {
          if (active) setSession(next);
        });
        unsubscribe = () => data.subscription.unsubscribe();
        const result = await client.auth.getSession();
        if (!active) return;
        if (failed || result.error) {
          setMessage("The confirmation link is invalid or expired. Sign in or request a new link.");
          window.history.replaceState(null, "", "/dashboard");
        }
        setSession(result.data.session);
      } catch {
        if (active) setConfigured(false);
      }
    }
    void initialize();
    return () => { active = false; unsubscribe?.(); };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const email = String(form.get("email")).trim();
    const password = String(form.get("password"));
    const options = { emailRedirectTo: window.location.origin + "/dashboard" };
    const resend = (event.nativeEvent as SubmitEvent).submitter?.id === "resend";
    setBusy(true);
    setMessage("");
    try {
      const { auth } = getClient();
      if (resend) {
        const { error } = await auth.resend({ type: "signup", email, options });
        setMessage(error ? "Unable to resend. Try again later." : "If confirmation is pending, check your inbox.", !error);
      } else if (register) {
        const { data, error } = await auth.signUp({ email, password, options });
        if (error) setMessage("Registration failed. Check your details or try again later.");
        else if (!data.session) {
          setRegister(false);
          setMessage("Check your inbox for a confirmation link, then return here to sign in.", true);
        }
      } else {
        const { error } = await auth.signInWithPassword({ email, password });
        if (error) setMessage("Check your credentials and confirm your email before signing in.");
      }
    } catch {
      setMessage("Unable to reach the authentication service.");
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    setBusy(true);
    setMessage("");
    try {
      const { error } = await getClient().auth.signOut({ scope: "local" });
      if (error) throw error;
      setSession(null);
    } catch {
      setMessage("Sign-out failed. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-10">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-line py-6">
        <Link href="/" className="flex items-center gap-3 text-lg font-bold tracking-tight">
          <svg aria-hidden="true" viewBox="0 0 40 40" className="size-9">
            <rect width="40" height="40" rx="11" fill="var(--navy)" />
            <path d="M8 31 16 15 32 8 24 24Z" fill="var(--sky)" />
            <circle cx="20" cy="20" r="3" fill="var(--ink)" />
          </svg>
          Co-op Navigator AI
        </Link>
        {session && <button className="rounded-full border border-line bg-white px-4 py-2 text-sm font-semibold hover:bg-wash" disabled={busy} onClick={logout}>Sign out</button>}
      </header>
      <main className="py-7">
        {message.text && <p role="status" className={`mx-auto mb-6 max-w-xl rounded-xl p-4 ${message.success ? "bg-positive-bg text-positive" : "bg-danger-bg text-danger"}`}>{message.text}</p>}
        {!configured ? (
          <p role="alert" className="text-danger">Configure the public Supabase URL and publishable key, then restart Next.js.</p>
        ) : session === undefined ? (
          <p role="status">Checking your session…</p>
        ) : session ? (
          <VerifiedDashboard key={session.user.id} session={session} />
        ) : (
          <section className="mx-auto max-w-md rounded-3xl border border-line bg-white shadow-panel p-7 sm:p-10">
            <p className="text-xs font-bold uppercase tracking-[0.15em] text-royal">Your application workspace</p>
            <h1 className="mt-4 text-4xl font-bold tracking-tight">{register ? "Create an account" : "Welcome back"}</h1>
            <form className="mt-7 grid gap-5" onSubmit={submit}>
              <label>Email<input required className={input} name="email" type="email" autoComplete="email" /></label>
              <label>Password<input required className={input} type="password" name="password"
                minLength={register ? 8 : undefined} autoComplete={register ? "new-password" : "current-password"} /></label>
              {register && <p className="text-sm text-muted">Use at least eight characters.</p>}
              <button disabled={busy} className={button}>{busy ? "Please wait…" : register ? "Create account" : "Sign in"}</button>
              {!register && <button id="resend" formNoValidate disabled={busy}
                onClick={(event) => {
                  const email = event.currentTarget.form?.querySelector<HTMLInputElement>('input[name="email"]');
                  if (!email?.reportValidity()) event.preventDefault();
                }} className="text-sm text-navy underline underline-offset-4">Resend confirmation email</button>}
            </form>
            <button type="button" disabled={busy} className="mt-6 w-full font-semibold text-royal underline underline-offset-4"
              onClick={() => { setRegister(!register); setMessage(""); }}>
              {register ? "Already registered? Sign in" : "New here? Create an account"}
            </button>
          </section>
        )}
      </main>
    </div>
  );
}

function VerifiedDashboard({ session }: { session: Session }) {
  const [identity, setIdentity] = useState<Identity | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function verify() {
      try {
        const response = await fetch(base + "/api/v1/me", {
          headers: { Authorization: "Bearer " + session.access_token },
          cache: "no-store", signal: controller.signal,
        });
        if (!response.ok) throw new Error();
        const user: Identity = await response.json();
        if (user.id !== session.user.id) throw new Error();
        if (!controller.signal.aborted) { setIdentity(user); setError(""); }
      } catch {
        if (!controller.signal.aborted) {
          setIdentity(null);
          setError("Unable to verify your session. Retry or sign out and sign in again.");
        }
      }
    }
    void verify();
    return () => controller.abort();
  }, [session.access_token, session.user.id, attempt]);

  if (error) return <div role="alert" className="text-danger">
    <p>{error}</p>
    <button className={button} onClick={() => { setError(""); setAttempt((value) => value + 1); }}>Retry</button>
  </div>;
  if (!identity) return <p role="status">Verifying your workspace…</p>;
  return <>
    <p className="break-all text-sm text-navy">{identity.email}</p>
    <h1 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">Application workspace</h1>
    <Tracker base={base} token={session.access_token} />
  </>;
}
