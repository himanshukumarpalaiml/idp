import Link from "next/link";

export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-7xl flex-col px-5 py-5 sm:px-8 sm:py-7">
      <header className="flex items-center justify-between">
        <Link href="/" className="flex items-center gap-2.5" aria-label="IDP home">
          <span className="grid h-10 w-10 place-items-center rounded-2xl bg-pine text-xs font-bold tracking-tight text-white shadow-lg shadow-pine/15">
            IDP
          </span>
          <span className="text-lg font-semibold tracking-tight">IDP<span className="text-pine">.</span></span>
        </Link>
        <nav className="flex items-center gap-2 sm:gap-3" aria-label="Main navigation">
          <Link href="/login" className="rounded-full px-4 py-2.5 text-sm font-medium text-muted hover:text-foreground">
            Sign in
          </Link>
          <Link
            href="/register"
            className="rounded-full bg-pine px-4 py-2.5 text-sm font-medium text-white shadow-lg shadow-pine/15 hover:-translate-y-0.5 hover:bg-[#103d36]"
          >
            Get started <span aria-hidden="true">↗</span>
          </Link>
        </nav>
      </header>

      <section className="grid flex-1 items-center gap-12 py-14 lg:grid-cols-[1fr_0.95fr] lg:gap-16 lg:py-20">
        <div className="max-w-2xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-pine/10 bg-white/70 px-3 py-1.5 text-xs font-medium text-pine shadow-sm shadow-pine/5">
            <span className="h-1.5 w-1.5 rounded-full bg-[#39a477]" />
            Your documents, ready to answer
          </div>
          <h1 className="mt-6 text-5xl font-semibold leading-[1.05] tracking-[-0.055em] sm:text-6xl lg:text-7xl">
            Find the detail.
            <br />
            <span className="text-pine">Keep the source.</span>
          </h1>
          <p className="mt-6 max-w-xl text-base leading-7 text-muted sm:text-lg sm:leading-8">
            Turn long PDFs into a private, searchable workspace. Ask in plain language and get answers that point back
            to the page they came from.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <Link
              href="/register"
              className="rounded-full bg-pine px-6 py-3 text-sm font-semibold text-white shadow-xl shadow-pine/15 hover:-translate-y-0.5 hover:bg-[#103d36]"
            >
              Create your workspace <span className="ml-1" aria-hidden="true">→</span>
            </Link>
            <Link
              href="/login"
              className="rounded-full border border-line bg-panel/80 px-6 py-3 text-sm font-semibold hover:border-pine/30 hover:bg-panel"
            >
              I already have an account
            </Link>
          </div>
          <div className="mt-10 flex flex-wrap gap-x-6 gap-y-3 text-xs font-medium text-muted">
            <span className="inline-flex items-center gap-2"><span className="text-pine">✓</span> Private document library</span>
            <span className="inline-flex items-center gap-2"><span className="text-pine">✓</span> Page-linked answers</span>
            <span className="inline-flex items-center gap-2"><span className="text-pine">✓</span> Local AI processing</span>
          </div>
        </div>

        <div className="relative mx-auto w-full max-w-xl">
          <div className="absolute -inset-5 rounded-[2.5rem] bg-gradient-to-br from-[#dceee7] via-[#f2eadc] to-[#e6ede8] blur-2xl" />
          <div className="relative overflow-hidden rounded-[1.8rem] border border-white/80 bg-white/80 p-3 shadow-2xl shadow-[#27483d]/10 backdrop-blur">
            <div className="overflow-hidden rounded-[1.25rem] border border-line bg-[#f7f8f4]">
              <div className="flex items-center justify-between border-b border-line bg-white/80 px-4 py-3">
                <div className="flex items-center gap-2">
                  <span className="grid h-8 w-8 place-items-center rounded-xl bg-pine text-[9px] font-bold text-white">IDP</span>
                  <div>
                    <p className="text-xs font-semibold">Your workspace</p>
                    <p className="text-[10px] text-muted">Documents · 04</p>
                  </div>
                </div>
                <span className="rounded-full bg-[#e6f4eb] px-2.5 py-1 text-[10px] font-medium text-[#28704c]">
                  All systems ready
                </span>
              </div>
              <div className="grid gap-3 p-4 sm:grid-cols-[0.9fr_1.1fr]">
                <div className="space-y-2">
                  <p className="px-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">Recent files</p>
                  {[
                    ["Academic handbook", "42 pages", "AH"],
                    ["Project blueprint", "4 pages", "PB"],
                    ["Research notes", "18 pages", "RN"],
                  ].map(([title, pages, initials], index) => (
                    <div
                      key={title}
                      className={`flex items-center gap-2.5 rounded-xl border p-2.5 ${
                        index === 1 ? "border-pine/15 bg-white shadow-sm" : "border-transparent bg-white/60"
                      }`}
                    >
                      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-[#edf2e9] text-[10px] font-semibold text-pine">
                        {initials}
                      </span>
                      <span className="min-w-0">
                        <span className="block truncate text-[11px] font-medium">{title}</span>
                        <span className="block text-[10px] text-muted">{pages} · Indexed</span>
                      </span>
                    </div>
                  ))}
                </div>
                <div className="flex min-h-52 flex-col rounded-xl border border-line bg-white p-3">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-pine">Document Q&amp;A</p>
                  <div className="mt-3 ml-auto max-w-[90%] rounded-2xl rounded-br-md bg-pine px-3 py-2 text-[10px] leading-4 text-white">
                    What are the main evaluation metrics?
                  </div>
                  <div className="mt-2 max-w-[95%] rounded-2xl rounded-bl-md bg-[#f2f5ef] px-3 py-2.5 text-[10px] leading-4 text-foreground">
                    The benchmark compares Precision@5, Recall@5, and MRR, alongside retrieval latency.
                    <div className="mt-2 inline-flex items-center gap-1 rounded-full border border-pine/10 bg-white px-2 py-1 text-[9px] font-medium text-pine">
                      ◈ Project blueprint · Page 4
                    </div>
                  </div>
                  <div className="mt-auto flex items-center gap-2 pt-3">
                    <div className="h-8 flex-1 rounded-full border border-line bg-[#fbfcfa] px-3 py-2 text-[9px] text-muted">
                      Ask about this document…
                    </div>
                    <span className="grid h-8 w-8 place-items-center rounded-full bg-pine text-xs text-white">↑</span>
                  </div>
                </div>
              </div>
              <div className="grid grid-cols-3 gap-px border-t border-line bg-line">
                {[
                  ["01", "Upload"],
                  ["02", "Search"],
                  ["03", "Cite"],
                ].map(([number, label]) => (
                  <div key={label} className="bg-white/80 px-3 py-2.5 text-center">
                    <span className="mr-1.5 text-[9px] font-semibold text-pine">{number}</span>
                    <span className="text-[10px] text-muted">{label}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
          <div className="absolute -bottom-5 -left-4 hidden items-center gap-2 rounded-2xl border border-white bg-white px-4 py-3 shadow-xl shadow-[#27483d]/10 sm:flex">
            <span className="grid h-8 w-8 place-items-center rounded-full bg-[#e6f4eb] text-sm text-pine">✓</span>
            <span>
              <span className="block text-xs font-semibold">Source verified</span>
              <span className="block text-[10px] text-muted">Answers stay grounded</span>
            </span>
          </div>
        </div>
      </section>

      <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line/80 py-5 text-xs text-muted">
        <span>IDP · A calmer way to work with documents</span>
        <span>Built for careful reading, not guesswork.</span>
      </footer>
    </main>
  );
}
