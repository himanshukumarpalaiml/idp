"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import {
  ApiError,
  askChatQuestion,
  clearToken,
  createChatSession,
  listChatMessages,
  listChatSessions,
  listDocuments,
} from "@/lib/api";
import type { ChatMessage, DocumentItem } from "@/lib/types";

export default function DocumentChatPage() {
  const params = useParams<{ id: string }>();
  const documentId = Number(params.id);
  const [document, setDocument] = useState<DocumentItem | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [question, setQuestion] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [copiedMessageId, setCopiedMessageId] = useState<number | null>(null);

  const suggestedQuestions = [
    "Summarize the key ideas",
    "What are the main requirements?",
    "List important numbers or dates",
  ];

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const docs = await listDocuments();
        const selected = docs.find((item) => item.id === documentId);
        if (!selected) throw new ApiError(404, "Document not found");
        setDocument(selected);
        const sessions = await listChatSessions(documentId);
        const session = sessions[0] ?? (await createChatSession(documentId));
        if (cancelled) return;
        setSessionId(session.id);
        setMessages(await listChatMessages(session.id));
      } catch (err) {
        if (!cancelled) {
          if (err instanceof ApiError && err.status === 401) clearToken();
          setError(err instanceof ApiError ? err.message : "Could not open document chat");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    if (Number.isInteger(documentId) && documentId > 0) void load();
    else {
      setError("Invalid document");
      setLoading(false);
    }
    return () => {
      cancelled = true;
    };
  }, [documentId]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!sessionId || !question.trim() || sending) return;
    setError("");
    setSending(true);
    try {
      const message = await askChatQuestion(sessionId, question.trim());
      setMessages((current) => [...current, message]);
      setQuestion("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not get an answer");
    } finally {
      setSending(false);
    }
  }

  async function copyAnswer(message: ChatMessage) {
    try {
      await navigator.clipboard.writeText(message.answer);
      setCopiedMessageId(message.id);
      window.setTimeout(() => setCopiedMessageId((current) => current === message.id ? null : current), 1800);
    } catch {
      setError("Could not copy the answer. Check your browser clipboard permissions.");
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col px-4 py-4 sm:px-6 sm:py-7">
      <header className="flex items-center justify-between gap-4 border-b border-line/80 pb-4">
        <Link href="/documents" className="flex items-center gap-2.5 text-sm font-medium text-pine">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-pine text-[9px] font-bold text-white">IDP</span>
          <span className="hidden sm:inline">Back to library</span>
          <span className="sm:hidden" aria-label="Back to library">← Back</span>
        </Link>
        <span className="rounded-full border border-line bg-panel px-3 py-1.5 text-[11px] font-medium text-muted">
          Private document chat
        </span>
      </header>
      <section className="mt-5 rounded-2xl border border-line bg-panel px-4 py-4 shadow-sm shadow-[#203b32]/[0.025] sm:px-5">
        <div className="flex items-start gap-3">
          <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-[#f0f3eb] text-xs font-bold tracking-wide text-pine">PDF</span>
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-pine">Document Q&amp;A</p>
            <h1 className="mt-1 break-words text-base font-semibold leading-6 sm:text-lg">
              {document?.filename ?? "Loading document…"}
            </h1>
            <p className="mt-1 text-xs text-muted">
              {document?.page_count ? `${document.page_count} pages` : "Answers grounded in this document"}
              <span className="mx-1.5" aria-hidden="true">·</span>
              Citations link back to source pages
            </p>
          </div>
        </div>
      </section>

      <section aria-live="polite" className="flex-1 space-y-5 py-5 sm:py-7">
        {loading ? (
          <div className="flex items-center gap-3 rounded-xl border border-line bg-panel px-4 py-3 text-sm text-muted">
            <span className="h-2 w-2 animate-pulse rounded-full bg-pine" />
            Opening your conversation…
          </div>
        ) : null}
        {!loading && messages.length === 0 ? (
          <div className="rounded-[1.5rem] border border-line bg-panel p-5 sm:p-7">
            <div className="grid h-11 w-11 place-items-center rounded-2xl bg-[#e6f4eb] text-lg text-pine">✳</div>
            <h2 className="mt-4 text-xl font-semibold tracking-tight">What would you like to find?</h2>
            <p className="mt-1 max-w-lg text-sm leading-6 text-muted">
              Ask a question in your own words. IDP searches this document and includes the pages behind its answer.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              {suggestedQuestions.map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  onClick={() => setQuestion(suggestion)}
                  disabled={sending || loading}
                  className="rounded-full border border-line bg-background px-3.5 py-2 text-xs font-medium text-foreground hover:border-pine/30 hover:bg-[#f4f8f4] disabled:opacity-50"
                >
                  {suggestion} <span className="ml-1 text-muted" aria-hidden="true">↗</span>
                </button>
              ))}
            </div>
          </div>
        ) : null}
        {messages.map((message) => (
          <article key={message.id} className="space-y-2.5">
            <div className="ml-auto max-w-[88%] rounded-2xl rounded-br-md bg-pine px-4 py-3 text-sm leading-6 text-white shadow-sm shadow-pine/10">
              {message.question}
            </div>
            <div className="max-w-[94%] rounded-2xl rounded-bl-md border border-line bg-panel px-4 py-4 text-sm leading-6 shadow-sm shadow-[#203b32]/[0.025] sm:px-5">
              <div className="flex items-center justify-between gap-3">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-pine">
                  <span className="grid h-5 w-5 place-items-center rounded-md bg-[#e6f4eb] text-[10px]">F</span>
                  IDP
                </span>
                <button
                  type="button"
                  onClick={() => void copyAnswer(message)}
                  className="rounded-full px-2.5 py-1 text-[11px] font-medium text-muted hover:bg-background hover:text-pine"
                  aria-label="Copy answer"
                >
                  {copiedMessageId === message.id ? "Copied" : "Copy"}
                </button>
              </div>
              <p className="mt-2 whitespace-pre-wrap">{message.answer}</p>
              {message.sources_json?.length ? (
                <details className="mt-4 border-t border-line pt-3">
                  <summary className="inline-flex cursor-pointer list-none items-center gap-2 rounded-full bg-[#f0f5f0] px-3 py-1.5 text-xs font-semibold text-pine">
                    <span aria-hidden="true">◈</span>
                    {message.sources_json.length} source {message.sources_json.length === 1 ? "page" : "pages"}
                  </summary>
                  <ul className="mt-2 space-y-2 text-xs text-muted">
                    {message.sources_json.map((source) => (
                      <li key={source.chunk_id} className="rounded-xl border border-line bg-background/70 p-3">
                        <strong className="text-foreground">{source.file_name}</strong>
                        <span className="ml-2 rounded-full bg-white px-2 py-0.5 font-medium text-pine">
                          Page {source.page_number}
                        </span>
                        <p className="mt-2 whitespace-pre-wrap leading-5">{source.text}</p>
                      </li>
                    ))}
                  </ul>
                </details>
              ) : null}
            </div>
          </article>
        ))}
        {sending ? (
          <div className="flex max-w-fit items-center gap-3 rounded-full border border-line bg-panel px-4 py-2.5 text-xs text-muted">
            <span className="flex gap-1" aria-hidden="true">
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-pine [animation-delay:-0.2s]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-pine [animation-delay:-0.1s]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-pine" />
            </span>
            Searching pages and preparing a cited answer…
          </div>
        ) : null}
        {error ? <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</p> : null}
      </section>

      <form onSubmit={onSubmit} className="sticky bottom-0 border-t border-line/80 bg-background/90 py-3 backdrop-blur-xl sm:py-4">
        <div className="flex items-center gap-2 rounded-2xl border border-line bg-panel p-2 shadow-lg shadow-[#203b32]/[0.05] focus-within:border-pine/40">
          <input
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            maxLength={4000}
            placeholder="Ask a question about this document…"
            aria-label="Question"
            disabled={loading || sending || !sessionId}
            className="min-w-0 flex-1 bg-transparent px-3 py-2 text-sm outline-none placeholder:text-muted/70"
          />
          <button
            type="submit"
            disabled={loading || sending || !sessionId || !question.trim()}
            className="rounded-xl bg-pine px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#103d36] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <span className="sm:hidden" aria-hidden="true">↑</span>
            <span className="hidden sm:inline">Ask IDP <span aria-hidden="true">↗</span></span>
          </button>
        </div>
        <p className="mt-2 text-center text-[10px] text-muted">
          Answers are generated from this document. Check the cited pages for context.
        </p>
      </form>
    </main>
  );
}
