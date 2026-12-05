import {
  forwardRef,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react'
import { Link } from 'react-router-dom'

import { ApiError } from '../lib/api'
import { statusMetaFor } from '../lib/format'

export function cn(...values: Array<string | false | null | undefined>): string {
  return values.filter(Boolean).join(' ')
}

const buttonBase =
  'inline-flex min-h-11 items-center justify-center gap-2 rounded-[3px] border px-4 py-2 text-sm font-semibold tracking-tight transition-colors disabled:cursor-not-allowed'

const buttonVariants = {
  primary:
    'border-ink bg-ink text-paper hover:bg-accent hover:border-accent disabled:bg-muted disabled:border-muted',
  secondary:
    'border-line bg-surface text-ink hover:border-ink disabled:text-muted disabled:border-line',
  ghost: 'border-transparent bg-transparent text-muted hover:text-ink hover:bg-surface',
  danger:
    'border-warn/40 bg-paper text-warn hover:bg-warn hover:text-paper disabled:text-muted disabled:border-line',
}

export function Button({
  variant = 'primary',
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: keyof typeof buttonVariants
}) {
  return <button className={cn(buttonBase, buttonVariants[variant], className)} {...props} />
}

export function ButtonLink({
  to,
  variant = 'primary',
  className,
  children,
}: {
  to: string
  variant?: keyof typeof buttonVariants
  className?: string
  children: ReactNode
}) {
  return (
    <Link to={to} className={cn(buttonBase, buttonVariants[variant], className)}>
      {children}
    </Link>
  )
}

export function SectionLabel({ children }: { children: ReactNode }) {
  return (
    <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-muted">{children}</p>
  )
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string
  hint?: string
  children: ReactNode
}) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-semibold uppercase tracking-[0.16em] text-muted">
        {label}
      </span>
      {children}
      {hint ? <span className="mt-1.5 block text-xs leading-5 text-muted">{hint}</span> : null}
    </label>
  )
}

const controlClass =
  'min-h-11 w-full rounded-[3px] border border-line bg-surface px-3 py-2 text-sm text-ink placeholder:text-muted/70 focus:border-ink disabled:cursor-not-allowed disabled:bg-paper disabled:text-muted'

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cn(controlClass, className)} {...props} />
}

export const Textarea = forwardRef<
  HTMLTextAreaElement,
  TextareaHTMLAttributes<HTMLTextAreaElement>
>(function Textarea({ className, ...props }, ref) {
  return (
    <textarea ref={ref} className={cn(controlClass, 'min-h-28 resize-y', className)} {...props} />
  )
})

export function Select({ className, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select className={cn(controlClass, 'pr-8', className)} {...props} />
}

export function StatusBadge({ status }: { status: string }) {
  const meta = statusMetaFor(status)
  return (
    <span
      className={cn(
        'inline-flex items-center gap-2 rounded-full border px-2.5 py-1 text-[11px] font-semibold tracking-wide',
        meta.className,
      )}
    >
      <span className={cn('h-1.5 w-1.5 rounded-full', meta.dot)} aria-hidden="true" />
      {meta.label}
    </span>
  )
}

export function EmptyState({
  eyebrow,
  title,
  body,
  action,
}: {
  eyebrow?: string
  title: string
  body: string
  action?: ReactNode
}) {
  return (
    <div className="border border-dashed border-line bg-surface/60 px-6 py-10">
      {eyebrow ? <SectionLabel>{eyebrow}</SectionLabel> : null}
      <h3 className="mt-3 font-display text-2xl tracking-tight">{title}</h3>
      <p className="mt-2 max-w-lg text-sm leading-6 text-muted">{body}</p>
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  )
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  const apiError = error instanceof ApiError ? error : null
  return (
    <div className="border border-warn/40 bg-surface px-5 py-4">
      <p className="text-xs font-semibold uppercase tracking-[0.18em] text-warn">
        {apiError?.code ?? 'Request failed'}
      </p>
      <p className="mt-2 text-sm leading-6 text-ink">
        {apiError?.detail ?? 'Something went wrong while loading this view.'}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        {retry ? (
          <Button variant="secondary" onClick={retry}>
            Try again
          </Button>
        ) : null}
        {apiError?.requestId ? (
          <span className="font-mono text-[11px] text-muted">Request {apiError.requestId}</span>
        ) : null}
      </div>
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded-sm bg-line/70', className)} />
}

export function Notice({
  children,
  tone = 'neutral',
}: {
  children: ReactNode
  tone?: 'neutral' | 'accent' | 'ok' | 'warn'
}) {
  const tones = {
    neutral: 'border-line bg-surface text-muted',
    accent: 'border-accent/40 bg-accent-soft text-accent-strong',
    ok: 'border-ok/30 bg-ok/10 text-ok',
    warn: 'border-warn/40 bg-paper text-warn',
  }
  return (
    <div className={cn('border px-4 py-3 text-sm leading-6', tones[tone])} role="status">
      {children}
    </div>
  )
}

export function Disclosure({ summary, children }: { summary: string; children: ReactNode }) {
  return (
    <details className="group border-t border-line pt-3">
      <summary className="text-xs font-semibold uppercase tracking-[0.16em] text-muted marker:hidden">
        {summary}
      </summary>
      <div className="mt-3 text-xs leading-5 text-muted">{children}</div>
    </details>
  )
}

export function Stat({
  label,
  value,
  detail,
}: {
  label: string
  value: ReactNode
  detail?: string
}) {
  return (
    <div className="border-t border-line pt-4">
      <SectionLabel>{label}</SectionLabel>
      <p className="mt-2 font-display text-3xl tracking-tight">{value}</p>
      {detail ? <p className="mt-1 text-xs text-muted">{detail}</p> : null}
    </div>
  )
}
