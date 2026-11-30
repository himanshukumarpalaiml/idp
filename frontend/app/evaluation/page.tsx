"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ApiError, clearToken, getBlueprintPilotReport } from "@/lib/api";
import type { EvaluationReport } from "@/lib/types";

const STRATEGIES: Record<string, { label: string; description: string }> = {
  bm25: { label: "BM25", description: "Keyword and sparse retrieval" },
  dense: { label: "Dense", description: "Semantic vector retrieval" },
  hybrid_reranker: { label: "Hybrid + reranker", description: "Sparse + dense fusion, then cross-encoder ranking" },
};

function metric(value: number) {
  return value.toFixed(3);
}

function latency(value: number) {
  return value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${Math.round(value)} ms`;
}

function MetricBar({ label, value }: { label: string; value: number }) {
  const percent = Math.max(0, Math.min(100, value * 100));
  return (
    <div className="mt-2">
      <div className="flex items-center justify-between text-xs text-muted">
        <span>{label}</span>
        <span className="font-medium tabular-nums text-foreground">{metric(value)}</span>
      </div>
      <div
        className="mt-1 h-2 overflow-hidden rounded-full bg-background"
        role="progressbar"
        aria-label={`${label} ${metric(value)}`}
        aria-valuemin={0}
        aria-valuemax={1}
        aria-valuenow={value}
      >
        <div className="h-full rounded-full bg-pine" style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

function StatCard({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <article className="rounded-2xl border border-line bg-panel p-5">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-3 text-2xl font-semibold tracking-tight tabular-nums">{value}</p>
      <p className="mt-1 text-xs text-muted">{note}</p>
    </article>
  );
}

export default function EvaluationPage() {
  const [report, setReport] = useState<EvaluationReport | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [signedOut, setSignedOut] = useState(false);
  const [querySearch, setQuerySearch] = useState("");
  const [queryFilter, setQueryFilter] = useState<"all" | "missed">("all");
  const [selectedQueryIndex, setSelectedQueryIndex] = useState(0);

  useEffect(() => {
    let cancelled = false;
    getBlueprintPilotReport()
      .then((result) => {
        if (!cancelled) setReport(result);
      })
      .catch((cause: unknown) => {
        if (cancelled) return;
        if (cause instanceof ApiError && cause.status === 401) {
          clearToken();
          setSignedOut(true);
        }
        setError(cause instanceof ApiError ? cause.message : "Could not load evaluation results.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const rankedStrategies = useMemo(() => {
    if (!report) return [];
    return Object.entries(report.strategies)
      .map(([key, values]) => ({
        key,
        label: STRATEGIES[key]?.label ?? key,
        description: STRATEGIES[key]?.description ?? "Retrieval strategy",
        ...values,
      }))
      .sort((left, right) => left.avg_latency_ms - right.avg_latency_ms);
  }, [report]);

  const highlights = useMemo(() => {
    if (!rankedStrategies.length) return null;
    const highestRecall = rankedStrategies.reduce((best, item) =>
      item.recall_at_5 > best.recall_at_5 ? item : best,
    );
    const highestMrr = rankedStrategies.reduce((best, item) => (item.mrr > best.mrr ? item : best));
    const fastest = rankedStrategies[0];
    return { highestRecall, highestMrr, fastest };
  }, [rankedStrategies]);

  const visibleQueries = useMemo(() => {
    if (!report) return [];
    const search = querySearch.trim().toLocaleLowerCase();
    return report.queries
      .map((query, index) => ({ query, index }))
      .filter(({ query }) => {
        const matchesSearch = !search || query.question.toLocaleLowerCase().includes(search);
        const missedByStrategy = Object.values(query.strategies).some(
          (strategy) => strategy.relevant_retrieved === 0,
        );
        return matchesSearch && (queryFilter === "all" || missedByStrategy);
      });
  }, [queryFilter, querySearch, report]);

  const activeQueryIndex = visibleQueries.some((item) => item.index === selectedQueryIndex)
    ? selectedQueryIndex
    : visibleQueries[0]?.index ?? -1;
  const selectedQuery = report?.queries[activeQueryIndex] ?? null;
  const selectedVisiblePosition = visibleQueries.findIndex((item) => item.index === activeQueryIndex);

  function moveQuery(direction: -1 | 1) {
    if (!visibleQueries.length) return;
    const currentPosition = selectedVisiblePosition < 0 ? 0 : selectedVisiblePosition;
    const nextPosition = (currentPosition + direction + visibleQueries.length) % visibleQueries.length;
    setSelectedQueryIndex(visibleQueries[nextPosition].index);
  }

  if (loading) {
    return (
      <main className="mx-auto min-h-screen max-w-6xl px-6 py-10" aria-live="polite">
        <p className="text-sm text-muted">Loading evaluation results…</p>
      </main>
    );
  }

  if (!report) {
    return (
      <main className="mx-auto min-h-screen max-w-xl px-6 py-16">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-pine">Evaluation</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">
          {signedOut ? "Sign in to view this report" : "Evaluation report unavailable"}
        </h1>
        <p className="mt-2 text-sm text-muted">
          {error || "Run the blueprint pilot evaluation to generate its report."}
        </p>
        <Link
          href={signedOut ? "/login" : "/documents"}
          className="mt-6 inline-flex rounded-full bg-pine px-5 py-2.5 text-sm font-medium text-white"
        >
          {signedOut ? "Sign in" : "Back to documents"}
        </Link>
      </main>
    );
  }

  const bestRecall = highlights?.highestRecall;
  const bestMrr = highlights?.highestMrr;
  const fastest = highlights?.fastest;

  return (
    <main className="mx-auto min-h-screen max-w-6xl px-6 py-8 sm:py-10">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <Link href="/documents" className="text-sm font-medium text-pine underline underline-offset-4">
          ← Document library
        </Link>
        <span className="rounded-full border border-line bg-panel px-3 py-1 text-xs font-medium uppercase tracking-wider text-muted">
          Local research · pilot
        </span>
      </header>

      <section className="mt-10 max-w-3xl">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-pine">Phase 5 · Research evaluation</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">Retrieval benchmark</h1>
        <p className="mt-3 text-sm leading-6 text-muted sm:text-base">
          A side-by-side look at keyword, semantic, and hybrid retrieval on the indexed project blueprint.
          This is a manually labeled pilot—not the final university-handbook study.
        </p>
      </section>

      <section aria-label="Pilot highlights" className="mt-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Pilot questions" value={String(report.query_count)} note="Verified relevance labels" />
        <StatCard
          label="Highest Recall@5"
          value={bestRecall ? metric(bestRecall.recall_at_5) : "—"}
          note={bestRecall?.label ?? "No strategy results"}
        />
        <StatCard label="Highest MRR" value={bestMrr ? metric(bestMrr.mrr) : "—"} note={bestMrr?.label ?? "—"} />
        <StatCard
          label="Fastest retrieval"
          value={fastest ? latency(fastest.avg_latency_ms) : "—"}
          note={fastest?.label ?? "—"}
        />
      </section>

      <section className="mt-8 rounded-2xl border border-line bg-panel p-5 sm:p-7">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">Strategy comparison</h2>
            <p className="mt-1 text-sm text-muted">
              Higher is better for retrieval quality; lower is better for latency.
            </p>
          </div>
          <p className="text-xs text-muted">Ranking metrics at k = 5</p>
        </div>

        <div className="mt-5 grid gap-4 lg:grid-cols-3">
          {rankedStrategies.map((strategy) => (
            <article key={strategy.key} className="rounded-xl border border-line bg-background/60 p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="font-semibold">{strategy.label}</h3>
                  <p className="mt-1 min-h-8 text-xs leading-5 text-muted">{strategy.description}</p>
                </div>
                <span className="shrink-0 rounded-full bg-panel px-2.5 py-1 text-xs font-medium tabular-nums">
                  {latency(strategy.avg_latency_ms)}
                </span>
              </div>
              <MetricBar label="Precision@5" value={strategy.precision_at_5} />
              <MetricBar label="Recall@5" value={strategy.recall_at_5} />
              <MetricBar label="MRR" value={strategy.mrr} />
            </article>
          ))}
        </div>
      </section>

      <section id="query-explorer" className="mt-5 scroll-mt-6 rounded-2xl border border-line bg-panel p-5 sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-medium uppercase tracking-[0.16em] text-pine">Interactive explorer</p>
            <h2 className="mt-1 text-xl font-semibold tracking-tight">Inspect each question</h2>
            <p className="mt-1 text-sm text-muted">
              See whether each strategy found the verified relevant passage, and where it ranked.
            </p>
          </div>
          <div className="flex items-center gap-2 rounded-full bg-background px-3 py-1.5 text-xs text-muted">
            <span className="h-2 w-2 rounded-full bg-pine" />
            {report.queries.length} labeled queries
          </div>
        </div>

        <div className="mt-5 grid gap-5 lg:grid-cols-[minmax(240px,0.8fr)_minmax(0,1.8fr)]">
          <aside className="space-y-3">
            <label className="block">
              <span className="sr-only">Search benchmark questions</span>
              <input
                type="search"
                value={querySearch}
                onChange={(event) => setQuerySearch(event.target.value)}
                placeholder="Find a question…"
                className="w-full rounded-xl border border-line bg-background px-3 py-2.5 text-sm outline-none transition focus:border-pine focus:ring-2 focus:ring-pine/10"
              />
            </label>
            <div className="flex rounded-xl bg-background p-1" aria-label="Filter questions">
              {(["all", "missed"] as const).map((filter) => (
                <button
                  key={filter}
                  type="button"
                  aria-pressed={queryFilter === filter}
                  onClick={() => setQueryFilter(filter)}
                  className={`flex-1 rounded-lg px-2 py-2 text-xs font-medium transition ${
                    queryFilter === filter ? "bg-panel text-foreground shadow-sm" : "text-muted hover:text-foreground"
                  }`}
                >
                  {filter === "all" ? "All questions" : "Missed by a strategy"}
                </button>
              ))}
            </div>
            <div className="max-h-[420px] space-y-2 overflow-y-auto pr-1">
              {visibleQueries.map(({ query, index }) => {
                const foundCount = Object.values(query.strategies).filter(
                  (strategy) => strategy.relevant_retrieved > 0,
                ).length;
                return (
                  <button
                    key={`${query.question}-${index}`}
                    type="button"
                    aria-current={activeQueryIndex === index ? "true" : undefined}
                    onClick={() => setSelectedQueryIndex(index)}
                    className={`w-full rounded-xl border p-3 text-left transition ${
                      selectedQueryIndex === index
                        ? "border-pine/30 bg-pine/[0.06] shadow-sm"
                        : "border-transparent bg-background hover:border-line"
                    }`}
                  >
                    <span className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                        Query {String(index + 1).padStart(2, "0")}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          foundCount === Object.keys(query.strategies).length
                            ? "bg-pine/10 text-pine"
                            : "bg-amber-100 text-amber-900"
                        }`}
                      >
                        {foundCount}/{Object.keys(query.strategies).length} found
                      </span>
                    </span>
                    <span className="mt-2 block text-sm leading-5 text-foreground">{query.question}</span>
                  </button>
                );
              })}
              {visibleQueries.length === 0 ? (
                <p className="rounded-xl border border-dashed border-line px-3 py-6 text-center text-sm text-muted">
                  No questions match this filter.
                </p>
              ) : null}
            </div>
          </aside>

          <div className="min-w-0">
            {selectedQuery ? (
              <>
                <div className="rounded-xl bg-background p-4 sm:p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="text-xs font-semibold uppercase tracking-wider text-pine">
                      Question {String(activeQueryIndex + 1).padStart(2, "0")}
                    </p>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => moveQuery(-1)}
                        disabled={visibleQueries.length < 2}
                        aria-label="Previous question"
                        className="grid h-8 w-8 place-items-center rounded-full border border-line bg-panel text-sm transition hover:border-pine disabled:opacity-40"
                      >
                        ←
                      </button>
                      <span className="min-w-12 text-center text-xs tabular-nums text-muted">
                        {selectedVisiblePosition + 1}/{visibleQueries.length}
                      </span>
                      <button
                        type="button"
                        onClick={() => moveQuery(1)}
                        disabled={visibleQueries.length < 2}
                        aria-label="Next question"
                        className="grid h-8 w-8 place-items-center rounded-full border border-line bg-panel text-sm transition hover:border-pine disabled:opacity-40"
                      >
                        →
                      </button>
                    </div>
                  </div>
                  <h3 className="mt-3 text-lg font-semibold leading-7">{selectedQuery.question}</h3>
                  {selectedQuery.answer ? (
                    <p className="mt-3 border-l-2 border-pine/30 pl-3 text-sm leading-6 text-muted">
                      <span className="font-medium text-foreground">Reference answer</span>
                      <br />
                      {selectedQuery.answer}
                    </p>
                  ) : null}
                  <details className="mt-3 text-xs text-muted">
                    <summary className="cursor-pointer font-medium text-pine">
                      {selectedQuery.relevant_chunk_ids.length} verified relevant passage
                      {selectedQuery.relevant_chunk_ids.length === 1 ? "" : "s"}
                    </summary>
                    <ul className="mt-2 space-y-1">
                      {selectedQuery.relevant_chunk_ids.map((chunkId) => (
                        <li key={chunkId} className="break-all font-mono">{chunkId}</li>
                      ))}
                    </ul>
                  </details>
                </div>

                <div className="mt-3 grid gap-3 xl:grid-cols-3">
                  {rankedStrategies.map((strategy) => {
                    const result = selectedQuery.strategies[strategy.key];
                    if (!result) return null;
                    const found = result.relevant_retrieved > 0;
                    return (
                      <article key={strategy.key} className="rounded-xl border border-line bg-panel p-3">
                        <div className="flex items-center justify-between gap-2">
                          <h4 className="text-sm font-semibold">{strategy.label}</h4>
                          <span
                            className={`rounded-full px-2 py-1 text-[10px] font-semibold ${
                              found ? "bg-pine/10 text-pine" : "bg-amber-100 text-amber-900"
                            }`}
                          >
                            {found ? `${result.relevant_retrieved} hit` : "Miss"}
                          </span>
                        </div>
                        <p className="mt-1 text-[11px] tabular-nums text-muted">
                          {latency(result.latency_ms)} · RR {metric(result.reciprocal_rank)}
                        </p>
                        <ol className="mt-3 space-y-1.5">
                          {result.retrieved.map((chunk) => (
                            <li
                              key={chunk.chunk_id}
                              className={`flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-[11px] ${
                                chunk.is_relevant ? "bg-pine/[0.07] text-pine" : "bg-background text-muted"
                              }`}
                            >
                              <span className="min-w-0 truncate">
                                <span className="mr-1.5 font-semibold">#{chunk.rank}</span>
                                <span className="font-mono">{chunk.chunk_id.slice(0, 8)}</span>
                              </span>
                              <span className="shrink-0">{chunk.is_relevant ? "Relevant" : "Other"}</span>
                            </li>
                          ))}
                          {result.retrieved.length === 0 ? (
                            <li className="rounded-lg bg-background px-2 py-3 text-center text-[11px] text-muted">
                              No passages retrieved
                            </li>
                          ) : null}
                        </ol>
                      </article>
                    );
                  })}
                </div>
              </>
            ) : (
              <div className="grid min-h-64 place-items-center rounded-xl border border-dashed border-line bg-background p-6 text-center text-sm text-muted">
                Choose a question to inspect its retrieval results.
              </div>
            )}
          </div>
        </div>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-[1.1fr_0.9fr]">
        <article className="rounded-2xl border border-line bg-panel p-5 sm:p-6">
          <h2 className="text-lg font-semibold">What this pilot suggests</h2>
          {bestRecall && bestMrr && fastest ? (
            <ul className="mt-4 space-y-3 text-sm leading-6 text-muted">
              <li>
                <strong className="text-foreground">{bestRecall.label}</strong> retrieved the most relevant chunks in
                its top five ({metric(bestRecall.recall_at_5)} Recall@5).
              </li>
              <li>
                <strong className="text-foreground">{bestMrr.label}</strong> ranked relevant chunks earliest on average
                ({metric(bestMrr.mrr)} MRR).
              </li>
              <li>
                <strong className="text-foreground">{fastest.label}</strong> had the lowest measured steady-state
                retrieval latency ({latency(fastest.avg_latency_ms)} per query).
              </li>
            </ul>
          ) : (
            <p className="mt-4 text-sm text-muted">No strategy results are available.</p>
          )}
          <p className="mt-4 border-t border-line pt-4 text-xs leading-5 text-muted">
            These values describe this small pilot only. They are not a production performance guarantee or a
            statistically representative benchmark.
          </p>
        </article>

        <article className="rounded-2xl border border-line bg-panel p-5 sm:p-6">
          <p className="text-xs font-medium uppercase tracking-[0.16em] text-pine">Research readiness</p>
          <h2 className="mt-2 text-lg font-semibold">Next evidence to collect</h2>
          <ul className="mt-4 space-y-3 text-sm leading-6 text-muted">
            <li><strong className="text-foreground">50 handbook questions</strong> with independently checked relevant chunks and answers.</li>
            <li><strong className="text-foreground">OCR references</strong> pairing clean text with extracted text for CER/WER.</li>
            <li><strong className="text-foreground">Answer evaluation</strong> including faithfulness checks against citations.</li>
          </ul>
          <p className="mt-4 rounded-xl bg-background px-3 py-2 text-xs leading-5 text-muted">
            The blueprint smoke test does not contain these datasets. No missing benchmark results are estimated or
            filled in.
          </p>
        </article>
      </section>

      <footer className="mt-5 rounded-xl border border-line px-4 py-3 text-xs leading-5 text-muted">
        Latency method: {report.latency_method || "measurement method not recorded"}. The evaluator warms each
        strategy before timing queries; model startup is excluded.
      </footer>
    </main>
  );
}
