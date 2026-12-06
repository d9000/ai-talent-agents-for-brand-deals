import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'

import { useAuth } from '../auth/AuthProvider'
import { DealSheetPanel } from '../components/DealSheetPanel'
import {
  Button,
  ButtonLink,
  EmptyState,
  ErrorState,
  Notice,
  SectionLabel,
  Skeleton,
  StatusBadge,
  Textarea,
  cn,
} from '../components/ui'
import { api, type Message } from '../lib/api'
import { authorLabel, formatMoney, formatRelativeTime } from '../lib/format'

export function ConversationPage() {
  const { creatorId, conversationId } = useParams()
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [body, setBody] = useState('')
  const [sending, setSending] = useState(false)
  const [sendError, setSendError] = useState<string | null>(null)
  const [agentError, setAgentError] = useState<string | null>(null)
  const [streamingText, setStreamingText] = useState('')
  const [queued, setQueued] = useState(false)
  const transcriptRef = useRef<HTMLDivElement | null>(null)
  const composerRef = useRef<HTMLTextAreaElement | null>(null)
  const sentThisSessionRef = useRef(false)
  const streamBufferRef = useRef('')
  const streamFlushTimerRef = useRef<number | null>(null)

  const conversationQuery = useQuery({
    queryKey: ['conversation', conversationId],
    queryFn: () => api.getConversation(conversationId ?? ''),
    enabled: Boolean(conversationId),
  })
  const messagesQuery = useQuery({
    queryKey: ['messages', conversationId],
    queryFn: () => api.listMessages(conversationId ?? ''),
    enabled: Boolean(conversationId),
  })
  const dealSheetQuery = useQuery({
    queryKey: ['deal-sheet', conversationId],
    queryFn: () => api.getDealSheet(conversationId ?? ''),
    enabled: Boolean(conversationId),
    retry: false,
  })
  const creatorQuery = useQuery({
    queryKey: ['creator', creatorId],
    queryFn: () => api.getCreator(creatorId ?? ''),
    enabled: Boolean(creatorId),
  })
  const agreementsQuery = useQuery({
    queryKey: ['agreements', creatorId],
    queryFn: () => api.listAgreements(creatorId ?? ''),
    enabled: Boolean(creatorId) && user?.acting_role === 'creator',
  })

  const messages = messagesQuery.data?.items ?? []
  const conversation = conversationQuery.data
  const agreement =
    agreementsQuery.data?.items.find(
      (item) => item.conversation_id === conversationId && item.status === 'active',
    ) ?? null
  const lastMessage = messages[messages.length - 1]
  const agentBusy = queued
  const awaitingAgent = lastMessage?.author === 'brand' && !agentError

  useEffect(() => {
    if (!conversationId) return
    const source = new EventSource(api.eventsUrl(conversationId))
    const invalidate = () => {
      void queryClient.invalidateQueries({ queryKey: ['conversation', conversationId] })
      void queryClient.invalidateQueries({ queryKey: ['messages', conversationId] })
      void queryClient.invalidateQueries({ queryKey: ['deal-sheet', conversationId] })
    }
    const clearStream = () => {
      streamBufferRef.current = ''
      if (streamFlushTimerRef.current !== null) {
        window.clearTimeout(streamFlushTimerRef.current)
        streamFlushTimerRef.current = null
      }
      setStreamingText('')
    }
    const flushStream = () => {
      streamFlushTimerRef.current = null
      if (streamBufferRef.current) {
        setStreamingText(streamBufferRef.current)
      }
    }
    const onOpen = () => {
      clearStream()
      invalidate()
    }
    const onDelta = (event: Event) => {
      if (!(event instanceof MessageEvent) || !event.data) return
      try {
        const data = JSON.parse(event.data) as { delta?: string }
        if (typeof data.delta === 'string' && data.delta) {
          setQueued(true)
          setAgentError(null)
          streamBufferRef.current += data.delta
          if (streamFlushTimerRef.current === null) {
            streamFlushTimerRef.current = window.setTimeout(flushStream, 60)
          }
        }
      } catch {
        // Ignore malformed stream events; completion will refetch the persisted message.
      }
    }
    const onReset = () => {
      clearStream()
      setQueued(true)
    }
    const onCompleted = () => {
      setQueued(false)
      setAgentError(null)
      clearStream()
      invalidate()
    }
    const onApproval = () => {
      invalidate()
      void queryClient.invalidateQueries({ queryKey: ['approvals', creatorId] })
    }
    const onError = (event: Event) => {
      if (!(event instanceof MessageEvent) || !event.data) return
      try {
        const data = JSON.parse(event.data) as { detail?: string }
        setAgentError(data.detail ?? 'The agent could not finish this turn.')
        setQueued(false)
        clearStream()
      } catch {
        setAgentError('The agent could not finish this turn.')
        setQueued(false)
        clearStream()
      }
    }
    source.addEventListener('open', onOpen)
    source.addEventListener('message.delta', onDelta)
    source.addEventListener('conversation.updated', invalidate)
    source.addEventListener('message.reset', onReset)
    source.addEventListener('message.completed', onCompleted)
    source.addEventListener('deal_sheet.updated', invalidate)
    source.addEventListener('approval.requested', onApproval)
    source.addEventListener('error', onError)
    return () => {
      clearStream()
      source.close()
    }
  }, [conversationId, creatorId, queryClient])

  useEffect(() => {
    if (transcriptRef.current) {
      transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight
    }
  }, [messages.length, queued])

  useEffect(() => {
    if (lastMessage?.author === 'agent') {
      setQueued(false)
      setAgentError(null)
      setStreamingText('')
      streamBufferRef.current = ''
    }
  }, [lastMessage])

  useEffect(() => {
    if (!queued && !agentError && sentThisSessionRef.current) {
      sentThisSessionRef.current = false
      composerRef.current?.focus()
    }
  }, [agentError, queued])

  if (!conversationId || !creatorId) {
    return <ErrorState error={new Error('Missing conversation')} />
  }

  if (conversationQuery.isPending || messagesQuery.isPending) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-24 w-full" />
        <div className="grid gap-6 lg:grid-cols-[1.3fr_0.7fr]">
          <Skeleton className="h-[520px] w-full" />
          <Skeleton className="h-[420px] w-full" />
        </div>
      </div>
    )
  }

  if (conversationQuery.isError || messagesQuery.isError || !conversation) {
    return (
      <ErrorState
        error={
          conversationQuery.error ?? messagesQuery.error ?? new Error('Conversation not found')
        }
        retry={() => {
          void conversationQuery.refetch()
          void messagesQuery.refetch()
        }}
      />
    )
  }

  async function handleSend(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!user || !body.trim() || !conversationId) return
    setSending(true)
    setSendError(null)
    setAgentError(null)
    setStreamingText('')
    streamBufferRef.current = ''
    if (streamFlushTimerRef.current !== null) {
      window.clearTimeout(streamFlushTimerRef.current)
      streamFlushTimerRef.current = null
    }
    try {
      await api.sendMessage(user.csrf_token, conversationId, body.trim())
      setBody('')
      setQueued(true)
      sentThisSessionRef.current = true
      await queryClient.invalidateQueries({ queryKey: ['messages', conversationId] })
      await queryClient.invalidateQueries({ queryKey: ['conversation', conversationId] })
      await queryClient.invalidateQueries({ queryKey: ['deal-sheet', conversationId] })
    } catch (caught) {
      setQueued(false)
      setStreamingText('')
      setSendError(caught instanceof Error ? caught.message : 'The message could not be sent.')
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-5 border-b border-line pb-6">
        <div className="min-w-0">
          <Link
            to={`/creators/${creatorId}/inbox`}
            className="text-xs font-semibold uppercase tracking-[0.16em] text-muted hover:text-ink"
          >
            ← {creatorQuery.data?.display_name ?? 'Creator'} inbox
          </Link>
          <div className="mt-3 flex flex-wrap items-baseline gap-3">
            <h1 className="font-display text-4xl tracking-tight">{conversation.brand.name}</h1>
            <StatusBadge status={conversation.status} />
            {conversation.needs_attention ? (
              <span className="text-[10px] font-bold uppercase tracking-[0.16em] text-accent">
                Needs creator
              </span>
            ) : null}
          </div>
          <p className="mt-2 text-sm text-muted">
            {creatorQuery.data?.display_name ?? 'Creator'} ·{' '}
            {conversation.current_offer
              ? `Current offer ${formatMoney(conversation.current_offer, conversation.currency)}`
              : 'No offer yet'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {user?.acting_role === 'creator' && creatorId ? (
            <ButtonLink to={`/creators/${creatorId}/approvals`} variant="secondary">
              Approvals
            </ButtonLink>
          ) : null}
        </div>
      </header>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.3fr)_minmax(360px,0.7fr)] lg:items-start">
        <section className="border border-line bg-surface" aria-label="Conversation">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
            <SectionLabel>Conversation</SectionLabel>
            {agentBusy ? (
              <span className="text-xs font-semibold text-accent">Agent is drafting</span>
            ) : awaitingAgent ? (
              <span className="text-xs font-semibold text-accent">Awaiting agent reply</span>
            ) : (
              <span className="text-xs text-muted">Latest reply is in</span>
            )}
          </div>

          <div
            ref={transcriptRef}
            className="max-h-[58vh] min-h-[360px] space-y-4 overflow-y-auto px-5 py-6"
            aria-live="polite"
            aria-relevant="additions text"
          >
            {messages.length ? (
              messages.map((message) => <MessageBubble key={message.id} message={message} />)
            ) : (
              <EmptyState
                eyebrow="Quiet thread"
                title="No messages yet"
                body="The first inbound message will appear here."
              />
            )}
            {agentError ? (
              <div className="space-y-3">
                <Notice tone="warn">{agentError}</Notice>
                <Button
                  variant="secondary"
                  onClick={() => {
                    setAgentError(null)
                    void queryClient.invalidateQueries({
                      queryKey: ['conversation', conversationId],
                    })
                    void queryClient.invalidateQueries({ queryKey: ['messages', conversationId] })
                    void queryClient.invalidateQueries({ queryKey: ['deal-sheet', conversationId] })
                  }}
                >
                  Recheck thread
                </Button>
              </div>
            ) : null}
            {streamingText ? <StreamingMessage text={streamingText} /> : null}
            {agentBusy && !streamingText ? (
              <ThinkingIndicator speaker={creatorQuery.data?.display_name ?? 'the creator'} />
            ) : null}
          </div>

          <div className="border-t border-line px-5 py-4">
            {user?.acting_role === 'brand' ? (
              <form onSubmit={handleSend} className="space-y-3">
                <label
                  htmlFor="composer"
                  className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted"
                >
                  Reply as the brand
                </label>
                <Textarea
                  ref={composerRef}
                  id="composer"
                  value={body}
                  onChange={(event) => setBody(event.target.value)}
                  placeholder="Counter, change the terms, accept, or walk away…"
                  maxLength={4000}
                  disabled={sending || agentBusy}
                  aria-busy={agentBusy}
                />
                {sendError ? (
                  <p className="text-sm leading-6 text-warn" role="alert">
                    {sendError}
                  </p>
                ) : null}
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-xs text-muted">
                    {agentBusy
                      ? 'The composer unlocks when the agent finishes this turn.'
                      : "The agent replies in the creator's voice."}
                  </p>
                  <Button type="submit" disabled={sending || agentBusy || !body.trim()}>
                    {sending ? 'Sending…' : 'Send message'}
                  </Button>
                </div>
              </form>
            ) : (
              <Notice tone="accent">
                You are in creator view. The agent speaks for you here; use{' '}
                <Link
                  to={`/creators/${creatorId}/approvals`}
                  className="underline underline-offset-4"
                >
                  approvals
                </Link>{' '}
                to direct it.
              </Notice>
            )}
          </div>
        </section>

        <DealSheetPanel
          dealSheet={dealSheetQuery.data}
          agreement={agreement}
          loading={dealSheetQuery.isPending}
          error={dealSheetQuery.error}
          isCreatorView={user?.acting_role === 'creator'}
          creatorId={creatorId}
        />
      </div>
    </div>
  )
}

function StreamingMessage({ text }: { text: string }) {
  return (
    <article className="flex flex-col items-end gap-1" aria-label="Agent reply streaming">
      <div className="flex items-baseline gap-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">
        <span>Agent</span>
        <span>Streaming</span>
      </div>
      <div className="max-w-[85%] whitespace-pre-wrap border border-accent/30 bg-accent-soft px-4 py-3 text-sm leading-6 text-ink">
        {text}
        <span className="ml-1 inline-block h-4 w-0.5 animate-pulse bg-accent align-middle" />
      </div>
    </article>
  )
}

function ThinkingIndicator({ speaker }: { speaker: string }) {
  return (
    <div
      className="flex items-center gap-3 border border-line bg-paper px-4 py-3 text-sm text-muted"
      role="status"
      aria-live="polite"
    >
      <span className="flex items-end gap-1" aria-hidden="true">
        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent [animation-delay:-0.2s]" />
        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent [animation-delay:-0.1s]" />
        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent" />
      </span>
      <span>Drafting as {speaker}…</span>
    </div>
  )
}

function MessageBubble({ message }: { message: Message }) {
  const isAgent = message.author === 'agent'
  return (
    <article className={cn('flex flex-col gap-1', isAgent ? 'items-end' : 'items-start')}>
      <div className="flex items-baseline gap-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">
        <span>{authorLabel(message.author)}</span>
        <time dateTime={message.created_at}>{formatRelativeTime(message.created_at)}</time>
      </div>
      <div
        className={cn(
          'max-w-[85%] whitespace-pre-wrap border px-4 py-3 text-sm leading-6',
          isAgent ? 'border-accent/30 bg-accent-soft text-ink' : 'border-line bg-paper text-ink',
        )}
      >
        {message.body}
      </div>
    </article>
  )
}
