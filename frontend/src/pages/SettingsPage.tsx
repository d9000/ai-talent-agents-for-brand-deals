import { useEffect, useState, type FormEvent } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'

import { useAuth } from '../auth/AuthProvider'
import {
  Button,
  ButtonLink,
  ErrorState,
  Field,
  Input,
  Notice,
  SectionLabel,
  Skeleton,
  Textarea,
  cn,
} from '../components/ui'
import {
  api,
  type RateCard,
  type RateCardItem,
  type Rules,
  type RulesInput,
  type Voice,
} from '../lib/api'
import { creatorAccent, creatorAccentBg, initials } from '../lib/format'

type Tab = 'rate-card' | 'rules' | 'voice'

const tabs: Array<{ id: Tab; label: string }> = [
  { id: 'rate-card', label: 'Rate card' },
  { id: 'rules', label: 'Rules' },
  { id: 'voice', label: 'Voice' },
]

const kindOptions = [
  ['reel', 'Instagram Reel', 'deliverable'],
  ['story_set', 'Instagram Stories (set)', 'set'],
  ['tiktok', 'TikTok video', 'video'],
  ['yt_integration', 'YouTube integration', 'video'],
  ['yt_dedicated', 'Dedicated YouTube video', 'video'],
  ['yt_short', 'YouTube Short', 'video'],
  ['twitch_mention', 'Twitch mention', 'deliverable'],
] as const

export function SettingsPage() {
  const { creatorId } = useParams()
  const { user } = useAuth()
  const [tab, setTab] = useState<Tab>('rate-card')

  const creatorQuery = useQuery({
    queryKey: ['creator', creatorId],
    queryFn: () => api.getCreator(creatorId ?? ''),
    enabled: Boolean(creatorId),
  })
  const rateCardQuery = useQuery({
    queryKey: ['rate-card', creatorId],
    queryFn: () => api.getRateCard(creatorId ?? ''),
    enabled: Boolean(creatorId),
  })
  const rulesQuery = useQuery({
    queryKey: ['rules', creatorId],
    queryFn: () => api.getRules(creatorId ?? ''),
    enabled: Boolean(creatorId),
  })
  const voiceQuery = useQuery({
    queryKey: ['voice', creatorId],
    queryFn: () => api.getVoice(creatorId ?? ''),
    enabled: Boolean(creatorId),
  })

  if (!creatorId || !user) {
    return <ErrorState error={new Error('Missing creator')} />
  }

  if (
    creatorQuery.isPending ||
    rateCardQuery.isPending ||
    rulesQuery.isPending ||
    voiceQuery.isPending
  ) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-96 w-full" />
      </div>
    )
  }

  if (creatorQuery.isError || rateCardQuery.isError || rulesQuery.isError || voiceQuery.isError) {
    return (
      <ErrorState
        error={
          creatorQuery.error ??
          rateCardQuery.error ??
          rulesQuery.error ??
          voiceQuery.error ??
          new Error('Settings unavailable')
        }
        retry={() => {
          void creatorQuery.refetch()
          void rateCardQuery.refetch()
          void rulesQuery.refetch()
          void voiceQuery.refetch()
        }}
      />
    )
  }

  if (!rateCardQuery.data || !rulesQuery.data || !voiceQuery.data) {
    return <ErrorState error={new Error('Settings unavailable')} />
  }

  const creator = creatorQuery.data
  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-start justify-between gap-5 border-b border-line pb-8">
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
            <SectionLabel>Creator settings</SectionLabel>
            <h1 className="mt-2 font-display text-4xl tracking-tight">{creator.display_name}</h1>
            <p
              className={cn(
                'mt-1 text-xs font-semibold uppercase tracking-[0.16em]',
                creatorAccent(creator.slug),
              )}
            >
              Rate card v{rateCardQuery.data.version} · everything the agent may promise
            </p>
          </div>
        </div>
        <ButtonLink to={`/creators/${creatorId}/inbox`} variant="secondary">
          Back to inbox
        </ButtonLink>
      </header>

      <div
        className="inline-flex flex-wrap gap-1 border border-line bg-surface p-1"
        role="tablist"
        aria-label="Creator settings"
      >
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            onClick={() => setTab(item.id)}
            className={cn(
              'min-h-11 rounded-[2px] px-4 text-xs font-semibold transition-colors',
              tab === item.id ? 'bg-ink text-paper' : 'text-muted hover:bg-paper hover:text-ink',
            )}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === 'rate-card' ? (
        <RateCardEditor
          creatorId={creatorId}
          csrf={user.csrf_token}
          rateCard={rateCardQuery.data}
          rules={rulesQuery.data}
        />
      ) : null}
      {tab === 'rules' ? (
        <RulesEditor creatorId={creatorId} csrf={user.csrf_token} rules={rulesQuery.data} />
      ) : null}
      {tab === 'voice' ? (
        <VoiceEditor
          creatorId={creatorId}
          csrf={user.csrf_token}
          voice={voiceQuery.data}
          languages={creator.languages}
        />
      ) : null}
    </div>
  )
}

function RateCardEditor({
  creatorId,
  csrf,
  rateCard,
  rules,
}: {
  creatorId: string
  csrf: string
  rateCard: RateCard
  rules: Rules
}) {
  const queryClient = useQueryClient()
  const [items, setItems] = useState<RateCardItem[]>(rateCard.items)
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setItems(rateCard.items)
  }, [rateCard])

  const usedKinds = new Set(items.map((item) => item.kind))
  const nextKind = kindOptions.find(([kind]) => !usedKinds.has(kind))

  function updateItem(index: number, patch: Partial<RateCardItem>) {
    setItems((current) =>
      current.map((item, itemIndex) => (itemIndex === index ? { ...item, ...patch } : item)),
    )
  }

  function addItem() {
    if (!nextKind) return
    setItems((current) => [
      ...current,
      { kind: nextKind[0], list_price: '0.00', floor_price: '0.00', unit: nextKind[2] },
    ])
  }

  function removeItem(index: number) {
    setItems((current) => current.filter((_, itemIndex) => itemIndex !== index))
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setNotice(null)
    setError(null)
    try {
      const updated = await api.updateRateCard(csrf, creatorId, {
        items,
        rules: toRulesInput(rules),
      })
      setNotice(
        `Rate card v${updated.version} saved. Existing quotes and agreements keep their snapshots.`,
      )
      await queryClient.invalidateQueries({ queryKey: ['rate-card', creatorId] })
      await queryClient.invalidateQueries({ queryKey: ['rules', creatorId] })
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'The rate card could not be saved.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={save} className="space-y-5">
      {notice ? <Notice tone="ok">{notice}</Notice> : null}
      {error ? <Notice tone="warn">{error}</Notice> : null}

      <div className="border border-line bg-surface">
        <div className="flex flex-wrap items-baseline justify-between gap-3 border-b border-line px-5 py-4">
          <div>
            <SectionLabel>Deliverables</SectionLabel>
            <p className="mt-1 text-sm text-muted">
              List price and the floor the agent may never cross.
            </p>
          </div>
          <Button type="button" variant="secondary" onClick={addItem} disabled={!nextKind}>
            Add deliverable
          </Button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-line text-left text-[10px] uppercase tracking-[0.14em] text-muted">
                <th className="px-4 py-3 font-semibold">Deliverable</th>
                <th className="px-3 py-3 font-semibold">List price</th>
                <th className="px-3 py-3 font-semibold">Floor</th>
                <th className="px-3 py-3 font-semibold">Unit</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody>
              {items.map((item, index) => (
                <tr key={`${item.kind}-${index}`} className="border-b border-line/70 last:border-0">
                  <td className="px-4 py-3">
                    <select
                      value={item.kind}
                      onChange={(event) => {
                        const option = kindOptions.find(([kind]) => kind === event.target.value)
                        updateItem(index, {
                          kind: event.target.value,
                          unit: option ? option[2] : item.unit,
                        })
                      }}
                      aria-label={`Deliverable ${index + 1}`}
                      className="min-h-10 w-full rounded-[2px] border border-line bg-surface px-2 text-sm"
                    >
                      {kindOptions.map(([kind, label]) => (
                        <option
                          key={kind}
                          value={kind}
                          disabled={usedKinds.has(kind) && kind !== item.kind}
                        >
                          {label}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="px-3 py-3">
                    <Input
                      value={item.list_price}
                      onChange={(event) => updateItem(index, { list_price: event.target.value })}
                      inputMode="decimal"
                      aria-label={`List price for ${item.kind}`}
                      className="min-h-10 min-w-28 font-mono"
                    />
                  </td>
                  <td className="px-3 py-3">
                    <Input
                      value={item.floor_price}
                      onChange={(event) => updateItem(index, { floor_price: event.target.value })}
                      inputMode="decimal"
                      aria-label={`Floor price for ${item.kind}`}
                      className="min-h-10 min-w-28 font-mono"
                    />
                  </td>
                  <td className="px-3 py-3 text-xs text-muted">{item.unit}</td>
                  <td className="px-4 py-3 text-right">
                    <Button
                      type="button"
                      variant="ghost"
                      onClick={() => removeItem(index)}
                      aria-label={`Remove ${item.kind}`}
                    >
                      Remove
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-xl text-xs leading-5 text-muted">
          Saving creates an immutable rate card version. The rules on the next tab travel with it.
        </p>
        <Button type="submit" disabled={saving || items.length === 0}>
          {saving ? 'Saving…' : 'Save rate card version'}
        </Button>
      </div>
    </form>
  )
}

function RulesEditor({
  creatorId,
  csrf,
  rules,
}: {
  creatorId: string
  csrf: string
  rules: Rules
}) {
  const queryClient = useQueryClient()
  const [form, setForm] = useState<Rules>(rules)
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setForm(rules)
  }, [rules])

  function update<K extends keyof Rules>(key: K, value: Rules[K]) {
    setForm((current) => ({ ...current, [key]: value }))
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setNotice(null)
    setError(null)
    try {
      const updated = await api.updateRules(csrf, creatorId, toRulesInput(form))
      setForm(updated)
      setNotice('Rules saved as a new rate-card version. Existing quotes keep their snapshots.')
      await queryClient.invalidateQueries({ queryKey: ['rules', creatorId] })
      await queryClient.invalidateQueries({ queryKey: ['rate-card', creatorId] })
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'The rules could not be saved.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={save} className="space-y-5">
      {notice ? <Notice tone="ok">{notice}</Notice> : null}
      {error ? <Notice tone="warn">{error}</Notice> : null}

      <div className="grid gap-5 border border-line bg-surface p-5 sm:grid-cols-2">
        <Field label="Usage rate %">
          <Input
            type="number"
            value={form.usage_rate_pct}
            onChange={(event) => update('usage_rate_pct', Number(event.target.value))}
            min={0}
            max={100}
            step="0.01"
          />
        </Field>
        <Field label="Max usage days">
          <Input
            type="number"
            value={form.usage_max_days}
            onChange={(event) => update('usage_max_days', Number(event.target.value))}
            min={0}
          />
        </Field>
        <Field label="Exclusivity rate %">
          <Input
            type="number"
            value={form.exclusivity_rate_pct}
            onChange={(event) => update('exclusivity_rate_pct', Number(event.target.value))}
            min={0}
            max={100}
            step="0.01"
          />
        </Field>
        <Field label="Max exclusivity days">
          <Input
            type="number"
            value={form.exclusivity_max_days}
            onChange={(event) => update('exclusivity_max_days', Number(event.target.value))}
            min={0}
          />
        </Field>
        <Field label="Bundle threshold">
          <Input
            type="number"
            value={form.bundle_min_items}
            onChange={(event) => update('bundle_min_items', Number(event.target.value))}
            min={0}
          />
        </Field>
        <Field label="Bundle discount %">
          <Input
            type="number"
            value={form.bundle_discount_pct}
            onChange={(event) => update('bundle_discount_pct', Number(event.target.value))}
            min={0}
            max={100}
            step="0.01"
          />
        </Field>
        <Field label="Max payment terms (days)">
          <Input
            type="number"
            value={form.payment_terms_max_days}
            onChange={(event) => update('payment_terms_max_days', Number(event.target.value))}
            min={0}
          />
        </Field>
        <Field label="Notes">
          <Input
            value={form.notes ?? ''}
            onChange={(event) => update('notes', event.target.value || null)}
            placeholder="Free-form guidance for the agent"
          />
        </Field>
      </div>

      <div className="grid gap-5 border border-line bg-surface p-5 sm:grid-cols-3">
        <Field label="Blocked categories" hint="One per line">
          <Textarea
            value={form.blocked_categories.join('\n')}
            onChange={(event) => update('blocked_categories', lines(event.target.value))}
            className="min-h-36"
          />
        </Field>
        <Field label="Approval categories" hint="One per line">
          <Textarea
            value={form.approval_categories.join('\n')}
            onChange={(event) => update('approval_categories', lines(event.target.value))}
            className="min-h-36"
          />
        </Field>
        <Field label="Approval formats" hint="One per line">
          <Textarea
            value={form.approval_formats.join('\n')}
            onChange={(event) => update('approval_formats', lines(event.target.value))}
            className="min-h-36"
          />
        </Field>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-xl text-xs leading-5 text-muted">
          These limits drive quotes, escalation, and the close gate. The agent cannot override them.
        </p>
        <Button type="submit" disabled={saving}>
          {saving ? 'Saving…' : 'Save rules'}
        </Button>
      </div>
    </form>
  )
}

function VoiceEditor({
  creatorId,
  csrf,
  voice,
  languages,
}: {
  creatorId: string
  csrf: string
  voice: Voice
  languages: string[]
}) {
  const queryClient = useQueryClient()
  const [tone, setTone] = useState(voice.tone)
  const [style, setStyle] = useState(voice.style)
  const [emojiPolicy, setEmojiPolicy] = useState(voice.emoji_policy)
  const [examples, setExamples] = useState(voice.examples.join('\n'))
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setTone(voice.tone)
    setStyle(voice.style)
    setEmojiPolicy(voice.emoji_policy)
    setExamples(voice.examples.join('\n'))
  }, [voice])

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setNotice(null)
    setError(null)
    try {
      const updated = await api.updateVoice(csrf, creatorId, {
        tone,
        style,
        emoji_policy: emojiPolicy,
        examples: lines(examples),
      })
      setNotice('Voice saved. Future drafts will use it.')
      await queryClient.invalidateQueries({ queryKey: ['voice', creatorId] })
      setExamples(updated.examples.join('\n'))
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'The voice could not be saved.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={save} className="space-y-5">
      {notice ? <Notice tone="ok">{notice}</Notice> : null}
      {error ? <Notice tone="warn">{error}</Notice> : null}

      <div className="grid gap-5 border border-line bg-surface p-5 sm:grid-cols-2">
        <Field label="Tone">
          <Input value={tone} onChange={(event) => setTone(event.target.value)} />
        </Field>
        <Field label="Style">
          <Input value={style} onChange={(event) => setStyle(event.target.value)} />
        </Field>
        <Field label="Emoji policy">
          <Input value={emojiPolicy} onChange={(event) => setEmojiPolicy(event.target.value)} />
        </Field>
        <Field label="Languages">
          <Input value={languages.join(' · ')} readOnly aria-readonly="true" />
        </Field>
        <Field label="Example messages" hint="One per line">
          <Textarea
            value={examples}
            onChange={(event) => setExamples(event.target.value)}
            className="min-h-36"
          />
        </Field>
      </div>

      <div className="border border-line bg-surface p-5">
        <SectionLabel>Preview</SectionLabel>
        <p className="mt-3 max-w-2xl font-display text-2xl leading-9 tracking-tight">
          “{voicePreview(examples)}”
        </p>
        <p className="mt-2 text-xs leading-5 text-muted">
          A standard reply shaped by {tone.toLowerCase()} tone, {style.toLowerCase()} style, and the
          {emojiPolicy.toLowerCase()} emoji policy.
        </p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-xl text-xs leading-5 text-muted">
          The draft node receives this profile and recent examples. It does not adopt the brand's
          tone.
        </p>
        <Button type="submit" disabled={saving}>
          {saving ? 'Saving…' : 'Save voice'}
        </Button>
      </div>
    </form>
  )
}

function toRulesInput(rules: Rules): RulesInput {
  return {
    usage_rate_pct: rules.usage_rate_pct,
    usage_max_days: rules.usage_max_days,
    exclusivity_rate_pct: rules.exclusivity_rate_pct,
    exclusivity_max_days: rules.exclusivity_max_days,
    bundle_min_items: rules.bundle_min_items,
    bundle_discount_pct: rules.bundle_discount_pct,
    payment_terms_max_days: rules.payment_terms_max_days,
    blocked_categories: rules.blocked_categories,
    approval_categories: rules.approval_categories,
    approval_formats: rules.approval_formats,
    notes: rules.notes,
  }
}

function lines(value: string): string[] {
  return value
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
}

function voicePreview(examples: string): string {
  const example = examples
    .split('\n')
    .map((line) => line.trim())
    .find(Boolean)
  if (example) return example
  return `Thanks for thinking of me — I'd love to make this work. Here's the number that works for me, and I'm happy to talk through the details.`
}
