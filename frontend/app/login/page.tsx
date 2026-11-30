"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { ApiError, login } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setPending(true);
    try {
      await login(email, password);
      router.push("/documents");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not sign in");
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-5 py-12">
      <Link href="/" className="mb-9 flex items-center gap-2.5 self-start" aria-label="IDP home">
        <span className="grid h-10 w-10 place-items-center rounded-2xl bg-pine text-xs font-bold text-white shadow-lg shadow-pine/15">IDP</span>
        <span className="text-lg font-semibold tracking-tight">IDP<span className="text-pine">.</span></span>
      </Link>
      <p className="text-xs font-semibold uppercase tracking-[0.18em] text-pine">Welcome back</p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight">Sign in to your library</h1>
      <p className="mt-2 text-sm leading-6 text-muted">Pick up where you left off with your private document workspace.</p>
      <form onSubmit={onSubmit} className="mt-7 space-y-4 rounded-[1.5rem] border border-line bg-panel p-5 shadow-xl shadow-[#203b32]/[0.04] sm:p-6">
        <label className="block text-sm font-medium">
          Email address
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="you@example.com"
            className="mt-1.5 w-full rounded-xl border border-line bg-background px-3.5 py-3 text-sm font-normal outline-none transition focus:border-pine focus:ring-4 focus:ring-pine/10"
          />
        </label>
        <label className="block text-sm font-medium">
          Password
          <input
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder="Enter your password"
            className="mt-1.5 w-full rounded-xl border border-line bg-background px-3.5 py-3 text-sm font-normal outline-none transition focus:border-pine focus:ring-4 focus:ring-pine/10"
          />
        </label>
        {error ? <p role="alert" className="rounded-xl bg-red-50 px-3 py-2.5 text-sm text-red-800">{error}</p> : null}
        <button
          type="submit"
          disabled={pending}
          className="w-full rounded-full bg-pine px-4 py-3 text-sm font-semibold text-white shadow-lg shadow-pine/15 hover:bg-[#103d36] disabled:cursor-wait disabled:opacity-60"
        >
          {pending ? "Signing in…" : "Sign in"}
        </button>
      </form>
      <p className="mt-5 text-center text-sm text-muted">
        No account yet?{" "}
        <Link href="/register" className="text-pine underline">
          Create one
        </Link>
      </p>
    </main>
  );
}
