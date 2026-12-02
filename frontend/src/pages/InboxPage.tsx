import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router-dom'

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
  EmptyState,
  ErrorState,
  SectionLabel,
  Skeleton,
  StatusBadge,
  cn,
} from '../components/ui'

type Tab = 'attention' | 'active' | 'closed' | 'filtered' | 'all'

const tabs: Array<{ id: Tab; label: string }> = [
  { id: 'attention', label: 'Needs attention' },
  { id: 'active', label: 'Active' },
  { id: 'closed', label: 'Closed' },
  { id: 'filtered', label: 'Filtered' },
  { id: 'all', label: 'All' },
]

export function InboxPage() {
  const { creatorId } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const [tab, setTab] = useState<Tab>('attention')

  const creatorQuery = useQuery({
    queryKey: ['creator', creatorId],
    queryFn: () => api.getCreator(creatorId ?? ''),
    enabled: Boolean(creatorId),
  })
  const inboxQuery = useQuery({
    queryKey: ['inbox', creatorId, 'all'],
    queryFn: () => api.listInbox(creatorId ?? '', 'all'),
    enabled: Boolean(creatorId),
  })

  const items = useMemo(() => inboxQuery.data?.items ?? [], [inboxQuery.data])
  const filtered = useMemo(() => items.filter((item) => item.status === 'filtered'), [items])
  const attention = useMemo(
    () => items.filter((item) => item.needs_attention || item.status === 'awaiting_creator'),
    [items],
  )
  const active = useMemo(
    () =>
      items.filter(
        (item) =>
          !item.needs_attention && !['closed', 'declined', 'filtered'].includes(item.status),
      ),
    [items],
  )
  const closed = useMemo(
    () => items.filter((item) => ['closed', 'declined'].includes(item.status)),
    [items],
  )

  const visible =
    tab === 'attention'
      ? attention
      : tab === 'active'
        ? active
        : tab === 'closed'
          ? closed
          : tab === 'filtered'
            ? filtered
            : items
  const creator = creatorQuery.data

  if (!creatorId) {
    return <ErrorState error={new Error('Missing creator')} />
  }

  if (creatorQuery.isPending || inboxQuery.isPending) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-14 w-full" />
        <Skeleton className="h-80 w-full" />
      </div>
    )
  }

  if (creatorQuery.isError || inboxQuery.isError || !creator) {
    return (
      <ErrorState
        error={creatorQuery.error ?? inboxQuery.error ?? new Error('Creator not found')}
        retry={() => {
          void creatorQuery.refetch()
          void inboxQuery.refetch()
        }}
      />
    )
  }

  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-start justify-between gap-6 border-b border-line pb-8">
        <div className="flex items-center gap-4">
          <span
            className={cn(
              'flex h-14 w-14 items-center justify-center rounded-full text-sm font-bold text-paper',
              creatorAccentBg(creator.slug),
            )}
            aria-hidden="true"
          >
            {initials(creator.display_name)}
          </span>
          <div>
            <SectionLabel>Creator inbox</SectionLabel>
            <h1 className="mt-2 font-display text-4xl tracking-tight">{creator.display_name}</h1>
            <p
              className={cn(
                'mt-1 text-xs font-semibold uppercase tracking-[0.16em]',
                creatorAccent(creator.slug),
              )}
            >
              {creator.vertical} · {creator.languages.join(' / ')}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {user?.acting_role === 'brand' ? (
            <Button variant="secondary" onClick={() => navigate('/brand')}>
              Brand desk
            </Button>
          ) : (
            <Button variant="secondary" onClick={() => navigate(`/creators/${creatorId}/settings`)}>
              Rate card & rules
            </Button>
          )}
        </div>
      </header>

      <div className="flex flex-wrap items-center justify-between gap-4">
        <div
          className="inline-flex flex-wrap gap-1 border border-line bg-surface p-1"
          role="tablist"
          aria-label="Inbox filters"
        >
          {tabs.map((item) => {
            const count =
              item.id === 'attention'
                ? attention.length
                : item.id === 'active'
                  ? active.length
                  : item.id === 'closed'
                    ? closed.length
                    : item.id === 'filtered'
                      ? filtered.length
                      : items.length
            return (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={tab === item.id}
                onClick={() => setTab(item.id)}
                className={cn(
                  'min-h-11 rounded-[2px] px-3 text-xs font-semibold transition-colors',
                  tab === item.id
                    ? 'bg-ink text-paper'
                    : 'text-muted hover:bg-paper hover:text-ink',
                )}
              >
                {item.label} <span className="ml-1 font-mono opacity-70">{count}</span>
              </button>
            )
          })}
        </div>
        <p className="text-xs text-muted">Sorted by the agent's priority, not by recency.</p>
      </div>

      {tab === 'filtered' ? (
        <p className="border border-warn/30 bg-paper px-4 py-3 text-sm leading-6 text-warn">
          Spam and blocked categories stay separate from the working inbox. The agent does not
          negotiate them.
        </p>
      ) : null}

      {visible.length ? (
        <div className="border border-line bg-surface">
          <ul className="divide-y divide-line">
            {visible.map((item) => (
              <InboxRow key={item.conversation_id} item={item} creatorId={creatorId} />
            ))}
          </ul>
        </div>
      ) : (
        <EmptyState
          eyebrow={tab === 'attention' ? 'Clear desk' : 'Nothing here'}
          title={emptyTitle(tab)}
          body={emptyBody(tab)}
          action={
            user?.acting_role === 'brand' ? (
              <Button onClick={() => navigate('/brand')}>Start a conversation</Button>
            ) : undefined
          }
        />
      )}
    </div>
  )
}

function InboxRow({ item, creatorId }: { item: ConversationSummary; creatorId: string }) {
  return (
    <li>
      <Link
        to={`/creators/${creatorId}/conversations/${item.conversation_id}`}
        className="grid gap-4 px-5 py-5 transition-colors hover:bg-paper sm:grid-cols-[1fr_auto] sm:items-center"
      >
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <p className="truncate text-base font-semibold text-ink">{item.brand_name}</p>
            {item.needs_attention ? (
              <span className="text-[10px] font-bold uppercase tracking-[0.16em] text-accent">
                Needs you
              </span>
            ) : null}
          </div>
          <p className="mt-1 truncate text-sm text-muted">
            {item.last_message_preview ?? 'No messages yet'}
          </p>
          <p className="mt-1 text-xs text-muted">
            {formatRelativeTime(item.last_message_at)} · {waitingLabel(item.last_message_author)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-4 sm:justify-end">
          <StatusBadge status={item.status} />
          <span className="font-mono text-sm text-ink">
            {formatMoney(item.current_offer, item.currency)}
          </span>
        </div>
      </Link>
    </li>
  )
}

function waitingLabel(author: string | null): string {
  if (author === 'brand') return 'Agent replying'
  if (author === 'agent') return 'Waiting on brand'
  if (author === 'creator') return 'Creator replied'
  return 'No reply yet'
}

function emptyTitle(tab: Tab): string {
  if (tab === 'attention') return 'Nothing needs the creator.'
  if (tab === 'filtered') return 'No filtered items.'
  if (tab === 'closed') return 'No closed deals yet.'
  return 'No conversations in this view.'
}

function emptyBody(tab: Tab): string {
  if (tab === 'attention')
    return 'When a brand pushes outside the rules, the agent parks the request here for a decision.'
  if (tab === 'filtered')
    return 'Spam and blocked categories will appear here, separate from the working inbox.'
  if (tab === 'closed')
    return 'Closed agreements and their uplift will appear here once the agent records them.'
  return 'Start a conversation from the brand desk, or choose another inbox tab.'
}
