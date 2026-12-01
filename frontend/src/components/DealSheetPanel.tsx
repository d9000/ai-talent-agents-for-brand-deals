import type { Agreement, DealSheet } from '../lib/api'
import { formatDate, formatMoney, formatNumber, formatUplift } from '../lib/format'
import {
  ButtonLink,
  Disclosure,
  EmptyState,
  ErrorState,
  SectionLabel,
  Skeleton,
  StatusBadge,
} from './ui'

export function DealSheetPanel({
  dealSheet,
  agreement,
  loading,
  error,
  isCreatorView,
  creatorId,
}: {
  dealSheet: DealSheet | undefined
  agreement?: Agreement | null
  loading: boolean
  error: unknown
  isCreatorView: boolean
  creatorId: string
}) {
  return (
    <aside className="space-y-4 lg:sticky lg:top-24" aria-label="Deal sheet">
      <div className="flex items-end justify-between gap-3 border-b border-line pb-3">
        <div>
          <SectionLabel>Deal sheet</SectionLabel>
          <h2 className="mt-1 font-display text-2xl tracking-tight">The terms on the table</h2>
        </div>
        {dealSheet ? <StatusBadge status={dealSheet.status} /> : null}
      </div>

      {loading ? <Skeleton className="h-80 w-full" /> : null}

      {error && !loading ? <ErrorState error={error} /> : null}

      {dealSheet && !loading ? (
        <div className="border border-line bg-surface">
          <div className="flex items-baseline justify-between gap-3 border-b border-line px-5 py-4">
            <span className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">
              Version {dealSheet.current_version}
            </span>
            <span className="font-mono text-xs text-muted">
              Rate card v{dealSheet.current.rate_card_version}
            </span>
          </div>

          {dealSheet.lines.length ? (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-sm">
                <thead>
                  <tr className="border-b border-line text-left text-[10px] uppercase tracking-[0.14em] text-muted">
                    <th className="px-4 py-3 font-semibold">Deliverable</th>
                    <th className="px-2 py-3 text-right font-semibold">Qty</th>
                    <th className="px-2 py-3 text-right font-semibold">List</th>
                    {isCreatorView ? (
                      <th className="px-2 py-3 text-right font-semibold">Floor</th>
                    ) : null}
                    <th className="px-4 py-3 text-right font-semibold">Line</th>
                  </tr>
                </thead>
                <tbody>
                  {dealSheet.lines.map((line) => (
                    <tr
                      key={`${line.kind}-${line.position}`}
                      className="border-b border-line/70 last:border-0"
                    >
                      <td className="px-4 py-3 text-ink">{humanKind(line.kind)}</td>
                      <td className="px-2 py-3 text-right font-mono text-xs">{line.quantity}</td>
                      <td className="px-2 py-3 text-right font-mono text-xs">
                        {formatMoney(line.list_price, dealSheet.current.currency)}
                      </td>
                      {isCreatorView ? (
                        <td className="px-2 py-3 text-right font-mono text-xs text-muted">
                          {formatMoney(line.floor_price, dealSheet.current.currency)}
                        </td>
                      ) : null}
                      <td className="px-4 py-3 text-right font-mono text-xs">
                        {formatMoney(line.line_total, dealSheet.current.currency)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="px-5 py-8">
              <p className="text-sm leading-6 text-muted">
                No quote lines yet. The agent adds them after qualifying the ask.
              </p>
            </div>
          )}

          <div className="space-y-3 border-t border-line px-5 py-4 text-sm">
            <Row
              label="Deliverable subtotal"
              value={formatMoney(dealSheet.current.subtotal, dealSheet.current.currency)}
            />
            {Number.parseFloat(dealSheet.current.discount) > 0 ? (
              <Row
                label="Bundle discount"
                value={`− ${formatMoney(dealSheet.current.discount, dealSheet.current.currency)}`}
                tone="ok"
              />
            ) : null}
            <Row
              label={`Usage · ${dealSheet.current.usage_days} days`}
              value={formatMoney(dealSheet.current.usage_fee, dealSheet.current.currency)}
            />
            <Row
              label={`Exclusivity · ${dealSheet.current.exclusivity_days} days`}
              value={formatMoney(dealSheet.current.exclusivity_fee, dealSheet.current.currency)}
            />
            <div className="flex items-baseline justify-between gap-4 border-t border-line pt-3">
              <span className="font-semibold text-ink">Total</span>
              <span className="font-mono text-lg font-semibold text-ink">
                {formatMoney(dealSheet.current.total, dealSheet.current.currency)}
              </span>
            </div>
            <p className="text-xs text-muted">
              Payment terms · net {paymentTerms(dealSheet.current.terms)} days
            </p>
          </div>

          {agreement ? (
            <div className="border-t border-line bg-ok/5 px-5 py-4">
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-ok">
                Closed
              </p>
              <div className="mt-2 grid grid-cols-2 gap-3 text-sm">
                <div>
                  <p className="text-xs text-muted">First offer</p>
                  <p className="font-mono text-ink">
                    {formatMoney(agreement.first_offer_total, agreement.currency)}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-muted">Uplift</p>
                  <p className="font-mono text-ink">{formatUplift(agreement.uplift_ratio)}</p>
                </div>
              </div>
              <p className="mt-3 text-xs text-muted">
                Agreement recorded {formatDate(agreement.created_at)}.
              </p>
            </div>
          ) : null}

          <div className="border-t border-line px-5 py-3">
            <Disclosure summary={`Version history · ${dealSheet.history.length}`}>
              <ul className="space-y-2">
                {dealSheet.history.map((version) => (
                  <li
                    key={version.version}
                    className="flex flex-wrap items-baseline justify-between gap-2"
                  >
                    <span>
                      v{version.version} · {version.created_by}
                    </span>
                    <span className="font-mono">
                      {formatMoney(version.total, version.currency)}
                    </span>
                  </li>
                ))}
              </ul>
            </Disclosure>
          </div>
        </div>
      ) : null}

      {!dealSheet && !loading && !error ? (
        <EmptyState
          eyebrow="Deal sheet"
          title="Nothing quoted yet"
          body="The live deal sheet will appear here once the agent puts terms on the table."
          action={
            <ButtonLink to={`/creators/${creatorId}/inbox`} variant="secondary">
              Back to inbox
            </ButtonLink>
          }
        />
      ) : null}
    </aside>
  )
}

function Row({ label, value, tone }: { label: string; value: string; tone?: 'ok' }) {
  return (
    <div className="flex items-baseline justify-between gap-4">
      <span className="text-muted">{label}</span>
      <span className={tone === 'ok' ? 'font-mono text-ok' : 'font-mono text-ink'}>{value}</span>
    </div>
  )
}

function humanKind(kind: string): string {
  return kind.replaceAll('_', ' ').replace(/\b\w/g, (character) => character.toUpperCase())
}

function paymentTerms(terms: Record<string, unknown>): string {
  const value = terms.payment_terms_days
  if (typeof value === 'number') return formatNumber(value)
  if (typeof value === 'string') return value
  return '—'
}
