import { useQuery } from '@tanstack/react-query'

import { api } from './lib/api'

const contextCards = [
  {
    label: 'Actors',
    body: 'Brand and creator views share one session and switch roles server-side.',
  },
  {
    label: 'Rules',
    body: 'Money, escalation, and the close gate stay deterministic and testable.',
  },
  {
    label: 'Gateway',
    body: 'Every model call goes through one gateway with a configured fallback.',
  },
  {
    label: 'Persistence',
    body: 'PostgreSQL is the source of truth for deals, messages, and approvals.',
  },
]

const nextSteps = [
  'Data model and migrations for creators, conversations, and deals',
  'Demo authentication, sessions, and CSRF',
  'Model gateway and streaming contracts',
  'LangGraph negotiation flow and the close gate',
  'Brand and creator workspaces',
]

function App() {
  const health = useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    refetchInterval: 30_000,
  })
  const ready = useQuery({
    queryKey: ['ready'],
    queryFn: api.ready,
    retry: false,
    refetchInterval: 30_000,
  })
  const systemInfo = useQuery({
    queryKey: ['system-info'],
    queryFn: api.systemInfo,
  })

  const apiOnline = health.isSuccess
  const databaseReady = ready.isSuccess
  const environment = systemInfo.data?.environment ?? 'unknown'
  const version = systemInfo.data?.version ?? '0.1.0'

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-baseline justify-between gap-3 px-6 py-5">
          <div className="flex flex-wrap items-baseline gap-3">
            <span className="font-display text-2xl tracking-tight">AI Talent Agent</span>
            <span className="text-[11px] uppercase tracking-[0.22em] text-muted">
              System context
            </span>
          </div>
          <span className="rounded-full border border-line px-3 py-1 text-[11px] uppercase tracking-[0.16em] text-muted">
            {environment}
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-12 sm:py-16">
        <section className="grid gap-10 lg:grid-cols-[1.45fr_1fr] lg:items-start">
          <div>
            <p className="text-[11px] uppercase tracking-[0.24em] text-accent">Scaffold 01</p>
            <h1 className="mt-4 max-w-2xl font-display text-5xl leading-[1.02] tracking-tight sm:text-6xl">
              The system context is in place.
            </h1>
            <p className="mt-6 max-w-xl text-lg leading-8 text-muted">
              FastAPI, PostgreSQL, and a React shell are wired. The next layers add the creator
              rules, negotiation graph, and live deal sheet.
            </p>
            <div className="mt-8 flex flex-wrap gap-2">
              <StatusPill label="API" ok={apiOnline} pending={health.isPending} />
              <StatusPill label="Database" ok={databaseReady} pending={ready.isPending} />
              <span className="rounded-full border border-line px-3 py-1.5 text-xs text-muted">
                v{version}
              </span>
            </div>
          </div>

          <aside className="border border-line bg-surface p-6">
            <div className="flex items-baseline justify-between gap-4">
              <h2 className="font-display text-2xl tracking-tight">Runtime</h2>
              <span className="text-[11px] uppercase tracking-[0.18em] text-muted">Live</span>
            </div>
            <dl className="mt-5 divide-y divide-line text-sm">
              <RuntimeRow label="App" value={systemInfo.data?.name ?? 'AI Talent Agent'} />
              <RuntimeRow label="Environment" value={environment} />
              <RuntimeRow label="Version" value={version} />
              <RuntimeRow
                label="API"
                value={health.isPending ? 'checking' : apiOnline ? 'online' : 'offline'}
              />
              <RuntimeRow
                label="Database"
                value={ready.isPending ? 'checking' : databaseReady ? 'ready' : 'not ready'}
              />
            </dl>
            <p className="mt-6 border-t border-line pt-4 text-xs leading-6 text-muted">
              If the database is not ready, start it with{' '}
              <code className="rounded bg-accent-soft px-1.5 py-0.5 text-ink">
                docker compose up -d db
              </code>{' '}
              and reload.
            </p>
          </aside>
        </section>

        <section className="mt-14 grid gap-px border border-line bg-line md:grid-cols-2 lg:grid-cols-4">
          {contextCards.map((card) => (
            <article key={card.label} className="bg-surface p-5">
              <p className="text-[11px] uppercase tracking-[0.2em] text-muted">{card.label}</p>
              <p className="mt-3 text-sm leading-6 text-ink">{card.body}</p>
            </article>
          ))}
        </section>

        <section className="mt-14 grid gap-8 lg:grid-cols-[0.9fr_1.4fr]">
          <div>
            <p className="text-[11px] uppercase tracking-[0.24em] text-accent">Next</p>
            <h2 className="mt-3 font-display text-3xl tracking-tight">What gets built next</h2>
            <p className="mt-4 max-w-md text-sm leading-7 text-muted">
              This page is deliberately small. It proves the runtime, contracts, and shared origin
              before the negotiation surface exists.
            </p>
          </div>
          <ol className="divide-y divide-line border-y border-line">
            {nextSteps.map((step, index) => (
              <li key={step} className="flex gap-5 py-4">
                <span className="w-6 shrink-0 font-mono text-xs text-accent">
                  {String(index + 1).padStart(2, '0')}
                </span>
                <span className="text-sm leading-6 text-ink">{step}</span>
              </li>
            ))}
          </ol>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-6 py-6 text-xs text-muted">
          <span>One origin. One deployable unit.</span>
          <a className="underline decoration-line underline-offset-4 hover:text-ink" href="/docs">
            API docs
          </a>
        </div>
      </footer>
    </div>
  )
}

function StatusPill({ label, ok, pending }: { label: string; ok: boolean; pending: boolean }) {
  const state = pending ? 'checking' : ok ? 'online' : 'offline'
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-1.5 text-xs text-ink">
      <span
        className={`h-2 w-2 rounded-full ${ok ? 'bg-ok' : pending ? 'bg-muted' : 'bg-warn'}`}
        aria-hidden="true"
      />
      {label} {state}
    </span>
  )
}

function RuntimeRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-3">
      <dt className="text-muted">{label}</dt>
      <dd className="text-right font-mono text-xs text-ink">{value}</dd>
    </div>
  )
}

export default App
