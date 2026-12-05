import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { useQueries, useQuery } from '@tanstack/react-query'
import { Link, Navigate, useNavigate } from 'react-router-dom'

import { useAuth } from '../auth/AuthProvider'
import { api, type ConversationSummary } from '../lib/api'
import {
  creatorAccent,
  creatorAccentBg,
  formatMoney,
  formatRelativeTime,
  initials,
} from '../lib/format'
import {
  Button,
  ButtonLink,
  EmptyState,
  ErrorState,
  Field,
  Input,
  SectionLabel,
  Select,
  Skeleton,
  StatusBadge,
  Textarea,
  cn,
} from '../components/ui'

export function BrandWorkspacePage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const creatorsQuery = useQuery({
    queryKey: ['creators'],
    queryFn: api.listCreators,
    enabled: user?.acting_role === 'brand',
  })
  const creators = useMemo(() => creatorsQuery.data?.items ?? [], [creatorsQuery.data])

  const detailQueries = useQueries({
    queries: creators.map((creator) => ({
      queryKey: ['creator', creator.id],
      queryFn: () => api.getCreator(creator.id),
      enabled: Boolean(creator.id) && user?.acting_role === 'brand',
    })),
  })

  const inboxQueries = useQueries({
    queries: creators.map((creator) => ({
      queryKey: ['inbox', creator.id, 'all'],
      queryFn: () => api.listInbox(creator.id, 'all'),
      enabled: Boolean(creator.id) && user?.acting_role === 'brand',
    })),
  })

  const [creatorId, setCreatorId] = useState('')
  const [brandName, setBrandName] = useState('')
  const [message, setMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!creatorId && creators[0]) {
      setCreatorId(creators[0].id)
    }
  }, [creatorId, creators])

  if (user && user.acting_role !== 'brand') {
    return (
      <Navigate
        to={user.acting_creator_id ? `/creators/${user.acting_creator_id}/inbox` : '/login'}
        replace
      />
    )
  }

  if (creatorsQuery.isPending) {
    return <WorkspaceSkeleton />
  }

  if (creatorsQuery.isError) {
    return <ErrorState error={creatorsQuery.error} retry={() => void creatorsQuery.refetch()} />
  }

  const recent = inboxQueries
    .flatMap((query, index) =>
      (query.data?.items ?? []).map((item) => ({
        ...item,
        creator: creators[index],
      })),
    )
    .sort((a, b) => {
      const left = a.last_message_at ? new Date(a.last_message_at).getTime() : 0
      const right = b.last_message_at ? new Date(b.last_message_at).getTime() : 0
      return right - left
    })
    .slice(0, 6)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!user) return
    setSubmitting(true)
    setError(null)
    try {
      const created = await api.startConversation(user.csrf_token, {
        creator_id: creatorId,
        brand_name: brandName.trim(),
        message: message.trim(),
        client_message_id: crypto.randomUUID(),
      })
      navigate(`/creators/${created.creator_id}/conversations/${created.conversation_id}`)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'The conversation could not be started.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-10">
      <section className="grid gap-8 border-b border-line pb-10 lg:grid-cols-[1.2fr_0.8fr] lg:items-end">
        <div>
          <SectionLabel>Brand side</SectionLabel>
          <h1 className="mt-4 max-w-2xl font-display text-5xl leading-[1.02] tracking-tight sm:text-6xl">
            Bring a brand to the table.
          </h1>
          <p className="mt-5 max-w-xl text-base leading-7 text-muted">
            Pick a creator, open with the real ask, and let the manager protect the rate. You can
            watch every negotiation from the brand side without seeing the creator's floor.
          </p>
        </div>
        <div className="border border-line bg-surface p-5">
          <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-muted">
            How it works
          </p>
          <ol className="mt-3 space-y-2 text-sm leading-6 text-ink">
            <li>1. Choose the creator and write the first message.</li>
            <li>2. Counter, change terms, or accept in the thread.</li>
            <li>3. The agent closes only inside the creator's rules.</li>
          </ol>
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        {creators.map((creator, index) => {
          const detail = detailQueries[index]?.data
          const inbox = inboxQueries[index]?.data?.items ?? []
          const attention = inbox.filter((item) => item.needs_attention).length
          return (
            <article
              key={creator.id}
              className="flex flex-col justify-between border border-line bg-surface p-6"
            >
              <div>
                <div className="flex items-start justify-between gap-4">
                  <div className="flex items-center gap-3">
                    <span
                      className={cn(
                        'flex h-12 w-12 items-center justify-center rounded-full text-sm font-bold text-paper',
                        creatorAccentBg(creator.slug),
                      )}
                      aria-hidden="true"
                    >
                      {initials(creator.display_name)}
                    </span>
                    <div>
                      <h2 className="font-display text-3xl tracking-tight">
                        {creator.display_name}
                      </h2>
                      <p
                        className={cn(
                          'text-xs font-semibold uppercase tracking-[0.16em]',
                          creatorAccent(creator.slug),
                        )}
                      >
                        {creator.vertical}
                      </p>
                    </div>
                  </div>
                  <span className="font-mono text-xs text-muted">
                    {inbox.length} {inbox.length === 1 ? 'thread' : 'threads'}
                  </span>
                </div>

                <div className="mt-5 grid gap-2 text-sm text-muted sm:grid-cols-2">
                  <p>{creator.languages.join(' · ')}</p>
                  <p>{detail?.timezone ?? '—'}</p>
                </div>

                {detail?.active_deals.length ? (
                  <p className="mt-4 border-t border-line pt-4 text-sm leading-6 text-ink">
                    Active: {detail.active_deals.map((deal) => deal.brand_name).join(', ')}
                  </p>
                ) : (
                  <p className="mt-4 border-t border-line pt-4 text-sm leading-6 text-muted">
                    No active exclusivity.
                  </p>
                )}

                {attention > 0 ? (
                  <p className="mt-3 text-sm font-semibold text-accent">
                    {attention} {attention === 1 ? 'thread needs' : 'threads need'} the creator.
                  </p>
                ) : null}
              </div>

              <div className="mt-6 flex flex-wrap gap-2">
                <ButtonLink to={`/creators/${creator.id}/inbox`} variant="secondary">
                  Open inbox
                </ButtonLink>
                <ButtonLink to={`/creators/${creator.id}/inbox`} variant="ghost">
                  See conversations
                </ButtonLink>
              </div>
            </article>
          )
        })}
      </section>

      <section className="grid gap-8 lg:grid-cols-[0.9fr_1.1fr]">
        <form onSubmit={handleSubmit} className="border border-line bg-surface p-6">
          <SectionLabel>New conversation</SectionLabel>
          <h2 className="mt-3 font-display text-3xl tracking-tight">Start with the ask.</h2>
          <p className="mt-2 text-sm leading-6 text-muted">
            The first message is the outreach. Keep it concrete: deliverables, timing, and budget.
          </p>

          <div className="mt-5 space-y-4">
            <Field label="Creator">
              <Select
                value={creatorId}
                onChange={(event) => setCreatorId(event.target.value)}
                required
              >
                {creators.map((creator) => (
                  <option key={creator.id} value={creator.id}>
                    {creator.display_name} · {creator.vertical}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Brand">
              <Input
                value={brandName}
                onChange={(event) => setBrandName(event.target.value)}
                placeholder="e.g. Hidra"
                maxLength={200}
                required
              />
            </Field>
            <Field label="First message">
              <Textarea
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                placeholder="Hi Lucía, we have $800 for a Reel plus 3 Stories…"
                maxLength={4000}
                required
              />
            </Field>

            {error ? (
              <p
                className="border border-warn/40 bg-paper px-3 py-2 text-sm leading-6 text-warn"
                role="alert"
              >
                {error}
              </p>
            ) : null}

            <Button type="submit" disabled={submitting || !creatorId}>
              {submitting ? 'Sending outreach…' : 'Send outreach'}
            </Button>
          </div>
        </form>

        <div>
          <div className="flex items-baseline justify-between gap-4 border-b border-line pb-3">
            <SectionLabel>Recent activity</SectionLabel>
            <span className="text-xs text-muted">Both creators</span>
          </div>
          {recent.length ? (
            <ul className="divide-y divide-line">
              {recent.map((item) => (
                <RecentRow key={item.conversation_id} item={item} creator={item.creator} />
              ))}
            </ul>
          ) : (
            <div className="mt-4">
              <EmptyState
                eyebrow="Quiet desk"
                title="No conversations yet"
                body="Start with the outreach form. The first conversation will appear here."
              />
            </div>
          )}
        </div>
      </section>
    </div>
  )
}

function RecentRow({
  item,
  creator,
}: {
  item: ConversationSummary
  creator?: { id: string; display_name: string; slug: string }
}) {
  return (
    <li>
      <Link
        to={`/creators/${creator?.id}/conversations/${item.conversation_id}`}
        className="flex flex-wrap items-center justify-between gap-3 py-4 transition-colors hover:bg-surface"
      >
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-ink">{item.brand_name}</p>
          <p className="mt-1 truncate text-xs text-muted">
            {item.last_message_preview ?? 'No messages yet'}
          </p>
          <p className="mt-1 text-[11px] text-muted">
            {creator?.display_name ?? 'Creator'} · {formatRelativeTime(item.last_message_at)}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span className="font-mono text-xs text-ink">
            {formatMoney(item.current_offer, item.currency)}
          </span>
          <StatusBadge status={item.status} />
        </div>
      </Link>
    </li>
  )
}

function WorkspaceSkeleton() {
  return (
    <div className="space-y-8">
      <Skeleton className="h-40 w-full" />
      <div className="grid gap-6 lg:grid-cols-2">
        <Skeleton className="h-64 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
      <Skeleton className="h-96 w-full" />
    </div>
  )
}
