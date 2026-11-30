"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import {
  ApiError,
  clearToken,
  currentUser,
  deleteDocument,
  listDocuments,
  retryDocument,
  retryVectorIndex,
  uploadDocument,
} from "@/lib/api";
import type { DocumentItem, User } from "@/lib/types";

function formatWhen(value: string) {
  return new Date(value).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function documentState(document: DocumentItem) {
  if (document.status === "failed" || document.vector_index_status === "failed") {
    return { label: "Needs attention", className: "bg-red-50 text-red-800" };
  }
  if (
    document.status === "processing" ||
    document.vector_index_status === "queued" ||
    document.vector_index_status === "running"
  ) {
    return { label: "Processing", className: "bg-amber-50 text-amber-900" };
  }
  return { label: "Ready to chat", className: "bg-[#e6f4eb] text-[#28704c]" };
}

export default function DocumentsPage() {
  const [user, setUser] = useState<User | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [selectedFilename, setSelectedFilename] = useState("");

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [me, docs] = await Promise.all([currentUser(), listDocuments()]);
        if (!cancelled) {
          setUser(me);
          setDocuments(docs);
        }
      } catch (err) {
        if (!cancelled) {
          clearToken();
          setError(err instanceof ApiError ? err.message : "Sign in to view documents");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  const hasProcessingDocuments = documents.some(
    (document) =>
      document.status === "processing" ||
      document.vector_index_status === "queued" ||
      document.vector_index_status === "running",
  );
  useEffect(() => {
    if (!hasProcessingDocuments) return;
    const interval = window.setInterval(() => {
      void listDocuments()
        .then(setDocuments)
        .catch((err) => setError(err instanceof ApiError ? err.message : "Could not refresh document status"));
    }, 2000);
    return () => window.clearInterval(interval);
  }, [hasProcessingDocuments]);

  async function sendFile(file: File) {
    setError("");
    setNotice("");
    setUploading(true);
    try {
      const uploaded = await uploadDocument(file);
      setDocuments(await listDocuments());
      setNotice(
        uploaded.status === "failed"
          ? `${uploaded.filename} was stored, but processing could not start.`
          : `${uploaded.filename} was uploaded and is processing.`,
      );
      if (uploaded.error) setError(uploaded.error);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const input = form.elements.namedItem("file") as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    await sendFile(file);
    form.reset();
    setSelectedFilename("");
  }

  async function onDelete(document: DocumentItem) {
    setError("");
    setNotice("");
    try {
      await deleteDocument(document.id);
      setDocuments(await listDocuments());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete the document");
    }
  }

  async function onRetry(document: DocumentItem) {
    setError("");
    setNotice("");
    try {
      const result = await retryDocument(document.id);
      setDocuments(await listDocuments());
      if (result.error) setError(result.error);
      else setNotice(`${document.filename} is processing again.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not retry document processing");
    }
  }

  async function onRetryIndex(document: DocumentItem) {
    setError("");
    setNotice("");
    try {
      await retryVectorIndex(document.id);
      setDocuments(await listDocuments());
      setNotice(`Vector indexing for ${document.filename} has been queued.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not retry vector indexing");
    }
  }

  function signOut() {
    clearToken();
    window.location.href = "/login";
  }

  if (loading) {
    return <main className="px-6 py-16 text-sm text-muted">Loading library…</main>;
  }

  if (!user) {
    return (
      <main className="mx-auto max-w-md px-6 py-16">
        <h1 className="text-2xl font-semibold">Sign in required</h1>
        <p className="mt-2 text-sm text-muted">{error || "Your session is missing or expired."}</p>
        <Link href="/login" className="mt-6 inline-block rounded-full bg-pine px-5 py-2.5 text-sm text-white">
          Sign in
        </Link>
      </main>
    );
  }

  return (
    <main className="mx-auto min-h-screen max-w-5xl px-6 py-8">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-line/80 pb-5">
        <div className="flex items-center gap-3">
          <Link href="/" className="grid h-11 w-11 place-items-center rounded-2xl bg-pine text-xs font-bold text-white shadow-lg shadow-pine/15" aria-label="IDP home">
            IDP
          </Link>
          <div>
            <p className="text-xs font-medium uppercase tracking-[0.18em] text-pine">Your workspace</p>
            <h1 className="text-xl font-semibold tracking-tight">{user.name}</h1>
          </div>
        </div>
        <nav className="flex items-center gap-2" aria-label="Workspace navigation">
          <Link href="/evaluation" className="rounded-full border border-line bg-panel px-4 py-2 text-sm font-medium hover:border-pine/30">
            Research
          </Link>
          <button type="button" onClick={signOut} className="rounded-full border border-line bg-panel px-4 py-2 text-sm font-medium hover:border-pine/30">
            Sign out
          </button>
        </nav>
      </header>

      <form
        onSubmit={onSubmit}
        onDragOver={(event) => {
          event.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragOver(false);
          const file = event.dataTransfer.files?.[0];
          if (file) void sendFile(file);
        }}
        className={`relative mt-7 overflow-hidden rounded-[1.6rem] border bg-panel p-5 shadow-sm transition sm:p-7 ${
          dragOver ? "border-pine bg-[#f7fbf8] ring-4 ring-pine/10" : "border-line"
        }`}
      >
        <div className="pointer-events-none absolute -right-10 -top-20 h-56 w-56 rounded-full bg-[#e6f4eb] blur-3xl" />
        <div className="relative flex flex-col gap-5 md:flex-row md:items-center md:justify-between">
          <div className="max-w-lg">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-pine">Build your library</p>
            <h2 className="mt-2 text-2xl font-semibold tracking-tight">Bring your next PDF into focus.</h2>
            <p className="mt-2 text-sm leading-6 text-muted">
              Drop a document here or choose a file. We’ll extract and index it in the background so it’s ready to ask.
            </p>
          </div>
          <label className="flex min-h-32 flex-1 cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed border-pine/25 bg-white/70 px-4 py-4 text-center transition hover:border-pine/50 hover:bg-white md:max-w-sm">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-[#e6f4eb] text-lg text-pine" aria-hidden="true">↑</span>
            <span className="mt-2 max-w-full truncate text-sm font-semibold">
              {selectedFilename || "Choose a PDF to upload"}
            </span>
            <span className="mt-1 text-xs text-muted">PDF · up to 25 MB</span>
            <input
              name="file"
              type="file"
              accept="application/pdf,.pdf"
              required
              aria-label="Choose a PDF to upload"
              onChange={(event) => setSelectedFilename(event.target.files?.[0]?.name ?? "")}
              className="sr-only"
            />
          </label>
          <button
            type="submit"
            disabled={uploading}
            className="relative rounded-full bg-pine px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-pine/15 hover:-translate-y-0.5 hover:bg-[#103d36] disabled:cursor-wait disabled:opacity-60 md:self-end"
          >
            {uploading ? "Uploading…" : "Upload document"}
          </button>
        </div>
        {notice ? <p role="status" className="relative mt-4 rounded-xl bg-[#e6f4eb] px-3 py-2 text-sm text-[#28704c]">{notice}</p> : null}
        {error ? <p role="alert" className="relative mt-3 rounded-xl bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p> : null}
      </form>

      <section className="mt-9">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-xs font-medium uppercase tracking-[0.16em] text-pine">Your collection</p>
            <h2 className="mt-1 text-xl font-semibold tracking-tight">Documents</h2>
          </div>
          <p className="text-sm text-muted">{documents.length} {documents.length === 1 ? "file" : "files"}</p>
        </div>
        {documents.length === 0 ? (
          <div className="mt-4 rounded-[1.5rem] border border-dashed border-line bg-panel/70 px-5 py-12 text-center">
            <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-[#e6f4eb] text-xl text-pine">▤</span>
            <h3 className="mt-4 font-semibold">Your reading room is ready.</h3>
            <p className="mx-auto mt-1 max-w-sm text-sm leading-6 text-muted">
              Add a handbook, report, or set of notes. Your files stay in your private library.
            </p>
          </div>
        ) : (
          <ul className="mt-4 grid gap-3 md:grid-cols-2">
            {documents.map((document) => {
              const state = documentState(document);
              return (
                <li key={document.id} className="group rounded-2xl border border-line bg-panel p-4 shadow-sm shadow-[#203b32]/[0.025] transition hover:-translate-y-0.5 hover:border-pine/20 hover:shadow-lg hover:shadow-[#203b32]/[0.06] sm:p-5">
                  <div className="flex items-start gap-3">
                    <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-[#f0f3eb] text-xs font-bold tracking-wide text-pine">PDF</span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="truncate text-sm font-semibold" title={document.filename}>{document.filename}</h3>
                        <span className={`rounded-full px-2.5 py-1 text-[10px] font-semibold ${state.className}`}>
                          {state.label}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-muted">
                        {document.page_count ?? "—"} pages <span aria-hidden="true">·</span> Added {formatWhen(document.created_at)}
                      </p>
                    </div>
                  </div>
                  {(document.processing_error || document.vector_index_error) ? (
                    <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs leading-5 text-red-800">
                      {document.processing_error || document.vector_index_error}
                    </p>
                  ) : documentState(document).label === "Processing" ? (
                    <div className="mt-4">
                      <div className="h-1 overflow-hidden rounded-full bg-background">
                        <div className="h-full w-2/3 animate-pulse rounded-full bg-pine/50" />
                      </div>
                      <p className="mt-2 text-[11px] text-muted">
                        {document.vector_index_status === "running" ? "Building search index…" : "Extracting and preparing pages…"}
                      </p>
                    </div>
                  ) : (
                    <p className="mt-3 text-xs text-muted">Searchable pages are ready for questions.</p>
                  )}
                  <div className="mt-4 flex items-center justify-between gap-3 border-t border-line/80 pt-3">
                    <button
                      type="button"
                      onClick={() => void onDelete(document)}
                      className="rounded-full px-3 py-2 text-xs font-medium text-muted hover:bg-red-50 hover:text-red-800"
                    >
                      Delete
                    </button>
                    <div className="flex items-center gap-2">
                      {document.vector_index_status === "failed" ? (
                        <button type="button" onClick={() => void onRetryIndex(document)} className="rounded-full border border-line px-3 py-2 text-xs font-medium text-pine hover:border-pine/30">
                          Retry index
                        </button>
                      ) : null}
                      {document.status === "failed" ? (
                        <button type="button" onClick={() => void onRetry(document)} className="rounded-full border border-line px-3 py-2 text-xs font-medium text-pine hover:border-pine/30">
                          Retry
                        </button>
                      ) : null}
                      {document.status === "ready" && document.vector_index_status === "ready" ? (
                        <Link href={`/documents/${document.id}/chat`} className="rounded-full bg-pine px-4 py-2 text-xs font-semibold text-white hover:bg-[#103d36]">
                          Ask this document <span aria-hidden="true">→</span>
                        </Link>
                      ) : null}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </main>
  );
}
