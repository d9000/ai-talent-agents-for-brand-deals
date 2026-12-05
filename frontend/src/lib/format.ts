const statusMeta: Record<string, { label: string; className: string; dot: string }> = {
  new: { label: 'New', className: 'border-line bg-paper text-muted', dot: 'bg-muted' },
  qualifying: {
    label: 'Qualifying',
    className: 'border-line bg-surface text-ink',
    dot: 'bg-muted',
  },
  negotiating: {
    label: 'Negotiating',
    className: 'border-line bg-surface text-ink',
    dot: 'bg-accent',
  },
  awaiting_creator: {
    label: 'Needs creator',
    className: 'border-accent/40 bg-accent-soft text-accent-strong',
    dot: 'bg-accent',
  },
  awaiting_brand: {
    label: 'Waiting on brand',
    className: 'border-line bg-surface text-ink',
    dot: 'bg-muted',
  },
  closed: { label: 'Closed', className: 'border-ok/30 bg-ok/10 text-ok', dot: 'bg-ok' },
  declined: { label: 'Declined', className: 'border-line bg-paper text-muted', dot: 'bg-muted' },
  filtered: { label: 'Filtered', className: 'border-warn/30 bg-paper text-warn', dot: 'bg-warn' },
  stalled: { label: 'Stalled', className: 'border-line bg-paper text-muted', dot: 'bg-muted' },
  draft: { label: 'Draft', className: 'border-line bg-paper text-muted', dot: 'bg-muted' },
  quoted: { label: 'Quoted', className: 'border-line bg-surface text-ink', dot: 'bg-muted' },
  agreeing: {
    label: 'Agreeing',
    className: 'border-accent/40 bg-accent-soft text-accent-strong',
    dot: 'bg-accent',
  },
  pending: {
    label: 'Pending',
    className: 'border-accent/40 bg-accent-soft text-accent-strong',
    dot: 'bg-accent',
  },
  approved: { label: 'Approved', className: 'border-ok/30 bg-ok/10 text-ok', dot: 'bg-ok' },
  rejected: { label: 'Rejected', className: 'border-warn/30 bg-paper text-warn', dot: 'bg-warn' },
  active: { label: 'Active', className: 'border-ok/30 bg-ok/10 text-ok', dot: 'bg-ok' },
  superseded: {
    label: 'Superseded',
    className: 'border-line bg-paper text-muted',
    dot: 'bg-muted',
  },
  expired: { label: 'Expired', className: 'border-line bg-paper text-muted', dot: 'bg-muted' },
}

export function statusMetaFor(status: string) {
  return (
    statusMeta[status] ?? {
      label: status.replaceAll('_', ' '),
      className: 'border-line bg-paper text-muted',
      dot: 'bg-muted',
    }
  )
}

export function formatMoney(value: string | null | undefined, currency = 'USD'): string {
  if (value == null) return '—'
  const parsed = Number.parseFloat(value)
  if (Number.isNaN(parsed)) return value
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency,
    currencyDisplay: 'narrowSymbol',
    maximumFractionDigits: 2,
  }).format(parsed)
}

export function formatNumber(value: number | null | undefined): string {
  if (value == null) return '—'
  return new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 }).format(value)
}

export function formatRelativeTime(value: string | null | undefined): string {
  if (!value) return 'No messages yet'
  const date = new Date(value)
  const diff = date.getTime() - Date.now()
  const abs = Math.abs(diff)
  const divisions: Array<[Intl.RelativeTimeFormatUnit, number]> = [
    ['day', 1000 * 60 * 60 * 24],
    ['hour', 1000 * 60 * 60],
    ['minute', 1000 * 60],
  ]
  const formatter = new Intl.RelativeTimeFormat('en', { numeric: 'auto' })
  for (const [unit, ms] of divisions) {
    if (abs >= ms) {
      return formatter.format(Math.round(diff / ms), unit)
    }
  }
  return 'just now'
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(new Date(value))
}

export function formatPercent(value: number | null | undefined): string {
  if (value == null) return '—'
  return `${formatNumber(value)}%`
}

export function formatUplift(value: number | null | undefined): string {
  if (value == null) return '—'
  return `${formatNumber(value)}×`
}

export function creatorAccent(slug: string | null | undefined): string {
  return slug === 'tomas-ibarra' ? 'text-creator-tomas' : 'text-accent'
}

export function creatorAccentBg(slug: string | null | undefined): string {
  return slug === 'tomas-ibarra' ? 'bg-creator-tomas' : 'bg-accent'
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('')
}

export function reasonLabel(code: string): string {
  const labels: Record<string, string> = {
    BELOW_FLOOR: 'Below the floor',
    USAGE_CAP: 'Usage beyond the cap',
    EXCLUSIVITY_CAP: 'Exclusivity beyond the cap',
    PAYMENT_TERMS: 'Payment terms beyond the maximum',
    APPROVAL_ITEM: 'Approval-required category or format',
    AMBIGUOUS: 'Ambiguous rules',
    POST_CLOSE_CHANGE: 'Post-close change',
  }
  return labels[code] ?? code.replaceAll('_', ' ').toLowerCase()
}

export function authorLabel(author: string): string {
  if (author === 'brand') return 'Brand'
  if (author === 'creator') return 'Creator'
  if (author === 'agent') return 'Agent'
  return 'System'
}
