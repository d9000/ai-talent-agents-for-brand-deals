import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'

import { ButtonLink, EmptyState, ErrorState, SectionLabel, Skeleton, Stat } from '../components/ui'
import { api } from '../lib/api'
import { formatDate, formatMoney, formatUplift } from '../lib/format'

export function DealsPage() {
  const { creatorId } = useParams()
  const creatorQuery = useQuery({
    queryKey: ['creator', creatorId],
    queryFn: () => api.getCreator(creatorId ?? ''),
    enabled: Boolean(creatorId),
  })
  const agreementsQuery = useQuery({
    queryKey: ['agreements', creatorId],
    queryFn: () => api.listAgreements(creatorId ?? ''),
    enabled: Boolean(creatorId),
  })

  if (!creatorId) {
    return <ErrorState error={new Error('Missing creator')} />
  }

  if (creatorQuery.isPending || agreementsQuery.isPending) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }

  if (creatorQuery.isError || agreementsQuery.isError) {
    return (
      <ErrorState
        error={creatorQuery.error ?? agreementsQuery.error ?? new Error('Closed deals unavailable')}
        retry={() => {
          void creatorQuery.refetch()
          void agreementsQuery.refetch()
        }}
      />
    )
  }

  const agreements = (agreementsQuery.data?.items ?? []).filter(
    (agreement) => agreement.status === 'active',
  )
  const totalClosed = agreements.reduce((sum, agreement) => sum + Number(agreement.total), 0)
  const averageUplift =
    agreements.length > 0
      ? agreements.reduce((sum, agreement) => sum + agreement.uplift_ratio, 0) / agreements.length
      : null

  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-5 border-b border-line pb-8">
        <div>
          <SectionLabel>Creator view</SectionLabel>
          <h1 className="mt-4 font-display text-5xl tracking-tight">Closed deals.</h1>
          <p className="mt-3 max-w-xl text-base leading-7 text-muted">
            {creatorQuery.data?.display_name ?? 'The creator'} sees the final terms and the uplift
            over each brand's first offer.
          </p>
        </div>
        <ButtonLink to={`/creators/${creatorId}/inbox`} variant="secondary">
          Back to inbox
        </ButtonLink>
      </header>

      <section className="grid gap-6 sm:grid-cols-3">
        <Stat
          label="Closed value"
          value={formatMoney(totalClosed.toFixed(2))}
          detail="Across recorded agreements"
        />
        <Stat
          label="Average uplift"
          value={formatUplift(averageUplift)}
          detail="Closed total / first offer"
        />
        <Stat label="Agreements" value={String(agreements.length)} detail="Active and superseded" />
      </section>

      {agreements.length ? (
        <section className="border border-line bg-surface">
          <ul className="divide-y divide-line">
            {agreements.map((agreement) => (
              <li key={agreement.id}>
                <Link
                  to={`/creators/${creatorId}/conversations/${agreement.conversation_id}`}
                  className="grid gap-4 px-5 py-5 transition-colors hover:bg-paper sm:grid-cols-[1fr_auto] sm:items-center"
                >
                  <div>
                    <p className="text-base font-semibold text-ink">{agreement.brand_name}</p>
                    <p className="mt-1 text-xs text-muted">
                      First offer {formatMoney(agreement.first_offer_total, agreement.currency)} ·{' '}
                      {formatDate(agreement.created_at)} · v{agreement.version}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-5 sm:justify-end">
                    <div className="text-right">
                      <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">
                        Closed
                      </p>
                      <p className="font-mono text-sm text-ink">
                        {formatMoney(agreement.total, agreement.currency)}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">
                        Uplift
                      </p>
                      <p className="font-mono text-sm text-ok">
                        {formatUplift(agreement.uplift_ratio)}
                      </p>
                    </div>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : (
        <EmptyState
          eyebrow="No agreements"
          title="Nothing closed yet."
          body="The agent records an agreement only when the close gate passes. Closed terms will appear here."
        />
      )}
    </div>
  )
}
