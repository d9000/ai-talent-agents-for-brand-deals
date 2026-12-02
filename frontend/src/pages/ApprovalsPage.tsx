import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'

import { useAuth } from '../auth/AuthProvider'
import {
  Button,
  ButtonLink,
  Disclosure,
  EmptyState,
  ErrorState,
  Notice,
  SectionLabel,
  Skeleton,
  Textarea,
} from '../components/ui'
import { api, type Approval, type ApprovalList } from '../lib/api'
import { formatDate, formatMoney, formatNumber, reasonLabel } from '../lib/format'

export function ApprovalsPage() {
  const { creatorId } = useParams()
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [notice, setNotice] = useState<string | null>(null)
  const [decisionError, setDecisionError] = useState<string | null>(null)
  const headingRef = useRef<HTMLHeadingElement | null>(null)
  const previousApprovalCount = useRef(0)
  const approvalsKey = ['approvals', creatorId, 'pending']

  const creatorQuery = useQuery({
    queryKey: ['creator', creatorId],
    queryFn: () => api.getCreator(creatorId ?? ''),
    enabled: Boolean(creatorId),
  })
  const approvalsQuery = useQuery({
    queryKey: approvalsKey,
    queryFn: () => api.listApprovals(creatorId ?? '', 'pending'),
    enabled: Boolean(creatorId),
  })
  const approvals = useMemo(() => approvalsQuery.data?.items ?? [], [approvalsQuery.data])

  useEffect(() => {
    if (previousApprovalCount.current > approvals.length && previousApprovalCount.current > 0) {
      const next = approvals[0]
      if (next) {
        document.getElementById(`approval-${next.id}`)?.focus()
      } else {
        headingRef.current?.focus()
      }
    }
    previousApprovalCount.current = approvals.length
  }, [approvals])

  if (!creatorId) {
    return <ErrorState error={new Error('Missing creator')} />
  }

  if (approvalsQuery.isPending || creatorQuery.isPending) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-80 w-full" />
      </div>
    )
  }

  if (approvalsQuery.isError || creatorQuery.isError) {
    return (
      <ErrorState
        error={approvalsQuery.error ?? creatorQuery.error ?? new Error('Approvals unavailable')}
        retry={() => {
          void approvalsQuery.refetch()
          void creatorQuery.refetch()
        }}
      />
    )
  }

  const creator = creatorQuery.data

  async function decide(
    approval: Approval,
    decision: 'approve' | 'reject' | 'instruct',
    freeText: string,
  ) {
    if (!user) return
    setNotice(null)
    setDecisionError(null)
    const previous = queryClient.getQueryData<ApprovalList>(approvalsKey)
    if (previous) {
      queryClient.setQueryData<ApprovalList>(approvalsKey, {
        ...previous,
        items: previous.items.filter((item) => item.id !== approval.id),
      })
    }

    try {
      const result = await api.decideApproval(
        user.csrf_token,
        approval.id,
        decision,
        freeText.trim() || undefined,
      )
      setNotice(
        `${approval.brand_name} is ${result.approval.status}. The conversation is ${result.conversation_status.replaceAll('_', ' ')}.`,
      )
      await queryClient.invalidateQueries({ queryKey: ['approvals', creatorId] })
      await queryClient.invalidateQueries({ queryKey: ['conversation', approval.conversation_id] })
      await queryClient.invalidateQueries({ queryKey: ['messages', approval.conversation_id] })
      await queryClient.invalidateQueries({ queryKey: ['deal-sheet', approval.conversation_id] })
    } catch (caught) {
      if (previous) {
        queryClient.setQueryData<ApprovalList>(approvalsKey, previous)
      }
      setDecisionError(
        caught instanceof Error ? caught.message : 'The decision could not be saved.',
      )
    }
  }

  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-line pb-8">
        <div>
          <SectionLabel>Creator view</SectionLabel>
          <h1
            ref={headingRef}
            tabIndex={-1}
            className="mt-4 font-display text-5xl tracking-tight focus:outline-none"
          >
            Decisions, not messages.
          </h1>
          <p className="mt-3 max-w-xl text-base leading-7 text-muted">
            {creator?.display_name ?? 'The creator'} only sees the moments that need a decision.
            Every card names the rule that stopped the agent.
          </p>
        </div>
        <ButtonLink to={`/creators/${creatorId}/inbox`} variant="secondary">
          Back to inbox
        </ButtonLink>
      </header>

      {notice ? <Notice tone="ok">{notice}</Notice> : null}
      {decisionError ? <Notice tone="warn">{decisionError}</Notice> : null}

      {approvals.length ? (
        <div className="space-y-5">
          {approvals.map((approval) => (
            <ApprovalCard
              key={approval.id}
              approval={approval}
              creatorId={creatorId}
              onDecide={(decision, freeText) => decide(approval, decision, freeText)}
            />
          ))}
        </div>
      ) : (
        <EmptyState
          eyebrow="Clear queue"
          title="No decisions waiting."
          body="When a brand pushes past a rule, the agent parks the exact terms here before it commits anything."
        />
      )}
    </div>
  )
}

function ApprovalCard({
  approval,
  creatorId,
  onDecide,
}: {
  approval: Approval
  creatorId: string
  onDecide: (decision: 'approve' | 'reject' | 'instruct', freeText: string) => Promise<void>
}) {
  const [freeText, setFreeText] = useState('')
  const [pending, setPending] = useState<'approve' | 'reject' | 'instruct' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const terms = approval.proposed_terms
  const total = stringValue(terms.total)
  const deliverables = deliverablesFromTerms(terms)

  async function submit(decision: 'approve' | 'reject' | 'instruct') {
    if (decision === 'instruct' && !freeText.trim()) {
      setError('Add an instruction before sending it to the agent.')
      return
    }
    setPending(decision)
    setError(null)
    try {
      await onDecide(decision, freeText)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'The decision could not be saved.')
    } finally {
      setPending(null)
    }
  }

  return (
    <article
      id={`approval-${approval.id}`}
      tabIndex={-1}
      className="border border-line bg-surface p-6 focus:outline-none"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">
              {approval.brand_name}
            </p>
            <span className="text-[10px] font-bold uppercase tracking-[0.14em] text-accent">
              {reasonLabel(approval.reason_code)}
            </span>
          </div>
          <h2 className="mt-2 font-display text-3xl tracking-tight">
            {total ? formatMoney(total) : 'Terms need a decision'}
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            {approval.agent_recommendation}
          </p>
        </div>
        <Link
          to={`/creators/${creatorId}/conversations/${approval.conversation_id}`}
          className="text-xs font-semibold text-muted underline decoration-line underline-offset-4 hover:text-ink"
        >
          Open conversation
        </Link>
      </div>

      <div className="mt-5 grid gap-4 border-y border-line py-4 sm:grid-cols-3">
        <Term
          label="Deliverables"
          value={deliverables.length ? deliverables.join(' · ') : 'See terms'}
        />
        <Term label="Usage" value={`${numberValue(terms.usage_days)} days`} />
        <Term label="Payment terms" value={`net ${numberValue(terms.payment_terms_days)} days`} />
      </div>

      <Disclosure summary="Proposed terms and hash">
        <pre className="overflow-x-auto whitespace-pre-wrap font-mono text-[11px] leading-5">
          {JSON.stringify(terms, null, 2)}
        </pre>
        <p className="mt-3 break-all font-mono text-[10px]">Hash {approval.terms_hash}</p>
        <p className="mt-1">Created {formatDate(approval.created_at)}</p>
      </Disclosure>

      <div className="mt-5">
        <label
          htmlFor={`instruction-${approval.id}`}
          className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted"
        >
          Instruction or note
        </label>
        <Textarea
          id={`instruction-${approval.id}`}
          value={freeText}
          onChange={(event) => setFreeText(event.target.value)}
          placeholder="e.g. Offer 1,000 if they add a story. No exclusivity."
          className="mt-2"
        />
        {error ? (
          <p className="mt-2 text-sm leading-6 text-warn" role="alert">
            {error}
          </p>
        ) : null}
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <Button onClick={() => void submit('approve')} disabled={pending !== null}>
          {pending === 'approve' ? 'Approving…' : 'Approve'}
        </Button>
        <Button
          variant="secondary"
          onClick={() => void submit('instruct')}
          disabled={pending !== null}
        >
          {pending === 'instruct' ? 'Sending…' : 'Instruct the agent'}
        </Button>
        <Button variant="danger" onClick={() => void submit('reject')} disabled={pending !== null}>
          {pending === 'reject' ? 'Rejecting…' : 'Reject'}
        </Button>
      </div>
    </article>
  )
}

function Term({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">{label}</p>
      <p className="mt-1 text-sm leading-6 text-ink">{value}</p>
    </div>
  )
}

function deliverablesFromTerms(terms: Record<string, unknown>): string[] {
  const value = terms.deliverables
  if (!Array.isArray(value)) return []
  return value.flatMap((item) => {
    if (!item || typeof item !== 'object') return []
    const record = item as Record<string, unknown>
    const kind = typeof record.kind === 'string' ? record.kind.replaceAll('_', ' ') : ''
    const quantity = typeof record.quantity === 'number' ? record.quantity : 1
    return kind ? [`${quantity}× ${kind}`] : []
  })
}

function stringValue(value: unknown): string | null {
  if (typeof value === 'string') return value
  if (typeof value === 'number') return String(value)
  return null
}

function numberValue(value: unknown): string {
  if (typeof value === 'number') return formatNumber(value)
  if (typeof value === 'string') return value
  return '—'
}
