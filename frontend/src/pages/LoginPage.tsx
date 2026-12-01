import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'

import { useAuth } from '../auth/AuthProvider'
import { ApiError } from '../lib/api'
import { Button, Field, Input, SectionLabel } from '../components/ui'

export function LoginPage() {
  const { user, isLoading, login } = useAuth()
  const navigate = useNavigate()
  const [username, setUsername] = useState('demo')
  const [password, setPassword] = useState('change-me')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper px-6">
        <p className="text-sm text-muted">Opening the desk…</p>
      </div>
    )
  }

  if (user) {
    return <Navigate to="/" replace />
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      await login(username, password)
      navigate('/', { replace: true })
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.detail
          : 'The desk could not be opened. Check the connection and try again.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen bg-paper text-ink">
      <div className="mx-auto flex min-h-screen max-w-[1280px] flex-col px-5 py-5 sm:px-8">
        <header className="flex flex-wrap items-baseline justify-between gap-3 border-b border-line pb-5">
          <div className="flex items-baseline gap-3">
            <span className="font-display text-2xl tracking-tight">AI Talent Agent</span>
            <span className="text-[10px] font-semibold uppercase tracking-[0.22em] text-muted">
              Manager's desk
            </span>
          </div>
          <span className="text-xs text-muted">Demo access</span>
        </header>

        <main className="grid flex-1 items-center gap-12 py-12 lg:grid-cols-[1.2fr_0.8fr] lg:gap-20">
          <section aria-labelledby="login-title">
            <SectionLabel>For creators who negotiate</SectionLabel>
            <h1
              id="login-title"
              className="mt-5 max-w-2xl font-display text-5xl leading-[1.02] tracking-tight sm:text-6xl"
            >
              Every brand message, handled like a manager.
            </h1>
            <p className="mt-6 max-w-xl text-lg leading-8 text-muted">
              Qualify the offer, defend the rate, trade the terms, and stop for the creator when the
              answer is not yours to give.
            </p>
            <dl className="mt-10 grid max-w-xl gap-4 border-t border-line pt-6 sm:grid-cols-3">
              {[
                ['Rules', 'The floor stays the floor.'],
                ['Voice', 'Written like the creator.'],
                ['Decisions', 'Nothing closes without approval.'],
              ].map(([term, detail]) => (
                <div key={term}>
                  <dt className="text-[11px] font-semibold uppercase tracking-[0.18em] text-muted">
                    {term}
                  </dt>
                  <dd className="mt-1 text-sm leading-6 text-ink">{detail}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section className="border border-line bg-surface p-6 sm:p-8">
            <SectionLabel>Sign in</SectionLabel>
            <h2 className="mt-3 font-display text-3xl tracking-tight">Open the desk</h2>
            <p className="mt-2 text-sm leading-6 text-muted">
              One demo login. Switch between the brand and creator sides after signing in.
            </p>

            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <Field label="Username">
                <Input
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  autoComplete="username"
                  required
                />
              </Field>
              <Field label="Password">
                <Input
                  type="password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete="current-password"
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

              <Button type="submit" disabled={submitting} className="w-full">
                {submitting ? 'Opening…' : 'Enter the desk'}
              </Button>
            </form>

            <p className="mt-5 border-t border-line pt-4 text-xs leading-5 text-muted">
              Demo credentials: <span className="font-mono text-ink">demo</span> /{' '}
              <span className="font-mono text-ink">change-me</span>
            </p>
          </section>
        </main>

        <footer className="border-t border-line pt-4 text-xs text-muted">
          Built for the creator's side of the table.
        </footer>
      </div>
    </div>
  )
}
