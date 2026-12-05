import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'

import { useAuth } from '../auth/AuthProvider'
import { api } from '../lib/api'
import { creatorAccentBg, initials } from '../lib/format'
import { Button, cn } from './ui'

function navClass({ isActive }: { isActive: boolean }) {
  return cn(
    'inline-flex min-h-11 items-center rounded-[3px] px-3 text-sm font-semibold transition-colors',
    isActive ? 'bg-ink text-paper' : 'text-muted hover:bg-surface hover:text-ink',
  )
}

export function AppShell() {
  const { user, actingAs, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const mainRef = useRef<HTMLElement | null>(null)
  const creatorsQuery = useQuery({
    queryKey: ['creators'],
    queryFn: api.listCreators,
    enabled: Boolean(user),
  })
  const creators = useMemo(() => creatorsQuery.data?.items ?? [], [creatorsQuery.data])
  const [selectedCreatorId, setSelectedCreatorId] = useState<string>('')
  const [switching, setSwitching] = useState(false)
  const [loggingOut, setLoggingOut] = useState(false)

  useEffect(() => {
    if (user?.acting_creator_id) {
      setSelectedCreatorId(user.acting_creator_id)
    } else if (!selectedCreatorId && creators[0]) {
      setSelectedCreatorId(creators[0].id)
    }
  }, [creators, selectedCreatorId, user?.acting_creator_id])

  useEffect(() => {
    mainRef.current?.focus()
  }, [location.pathname])

  if (!user) {
    return null
  }

  const actingCreatorId = user.acting_creator_id
  const activeCreator = creators.find((creator) => creator.id === actingCreatorId)

  async function switchRole(role: 'brand' | 'creator', creatorId?: string) {
    if (switching) return
    setSwitching(true)
    try {
      await actingAs(role, creatorId)
      if (role === 'brand') {
        navigate('/brand')
      } else if (creatorId) {
        navigate(`/creators/${creatorId}/inbox`)
      }
    } finally {
      setSwitching(false)
    }
  }

  async function handleLogout() {
    setLoggingOut(true)
    try {
      await logout()
      navigate('/login', { replace: true })
    } finally {
      setLoggingOut(false)
    }
  }

  return (
    <div className="min-h-screen bg-paper text-ink">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-[3px] focus:bg-ink focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-paper"
      >
        Skip to content
      </a>
      <header className="border-b border-line bg-paper">
        <div className="mx-auto flex max-w-[1320px] flex-wrap items-center gap-x-6 gap-y-3 px-5 py-3 sm:px-8">
          <Link
            to={
              user.acting_role === 'creator' && actingCreatorId
                ? `/creators/${actingCreatorId}/inbox`
                : '/brand'
            }
            className="group flex items-baseline gap-3"
          >
            <span className="font-display text-2xl tracking-tight">AI Talent Agent</span>
            <span className="hidden text-[10px] font-semibold uppercase tracking-[0.22em] text-muted sm:inline">
              Manager's desk
            </span>
          </Link>

          <nav className="flex flex-1 flex-wrap items-center gap-1" aria-label="Primary">
            {user.acting_role === 'brand' ? (
              <NavLink to="/brand" className={navClass}>
                Brand desk
              </NavLink>
            ) : actingCreatorId ? (
              <>
                <NavLink to={`/creators/${actingCreatorId}/inbox`} className={navClass}>
                  Inbox
                </NavLink>
                <NavLink to={`/creators/${actingCreatorId}/approvals`} className={navClass}>
                  Approvals
                </NavLink>
                <NavLink to={`/creators/${actingCreatorId}/settings`} className={navClass}>
                  Settings
                </NavLink>
                <NavLink to={`/creators/${actingCreatorId}/deals`} className={navClass}>
                  Closed deals
                </NavLink>
              </>
            ) : null}
          </nav>

          <div className="flex flex-wrap items-center gap-2">
            {activeCreator ? (
              <span className="hidden items-center gap-2 text-xs text-muted md:flex">
                <span
                  className={cn(
                    'flex h-7 w-7 items-center justify-center rounded-full text-[10px] font-bold text-paper',
                    creatorAccentBg(activeCreator.slug),
                  )}
                  aria-hidden="true"
                >
                  {initials(activeCreator.display_name)}
                </span>
                {activeCreator.display_name}
              </span>
            ) : null}

            <div className="flex items-center rounded-[3px] border border-line bg-surface p-0.5">
              <button
                type="button"
                onClick={() => switchRole('brand')}
                disabled={switching || user.acting_role === 'brand'}
                className={cn(
                  'min-h-11 rounded-[2px] px-3 text-xs font-semibold transition-colors',
                  user.acting_role === 'brand' ? 'bg-ink text-paper' : 'text-muted hover:text-ink',
                )}
              >
                Brand
              </button>
              <button
                type="button"
                onClick={() => switchRole('creator', selectedCreatorId || creators[0]?.id)}
                disabled={switching || !creators.length || user.acting_role === 'creator'}
                className={cn(
                  'min-h-11 rounded-[2px] px-3 text-xs font-semibold transition-colors',
                  user.acting_role === 'creator'
                    ? 'bg-ink text-paper'
                    : 'text-muted hover:text-ink',
                )}
              >
                Creator
              </button>
            </div>

            {user.acting_role === 'creator' ? (
              <select
                id="acting-creator"
                name="acting-creator"
                aria-label="Acting creator"
                value={selectedCreatorId}
                onChange={(event) => switchRole('creator', event.target.value)}
                disabled={switching || creators.length === 0}
                className="min-h-11 rounded-[3px] border border-line bg-surface px-2 text-xs font-semibold text-ink"
              >
                {creators.map((creator) => (
                  <option key={creator.id} value={creator.id}>
                    {creator.display_name}
                  </option>
                ))}
              </select>
            ) : null}

            <Button
              variant="ghost"
              onClick={handleLogout}
              disabled={loggingOut}
              className="min-h-11 px-3"
            >
              {loggingOut ? 'Signing out' : 'Sign out'}
            </Button>
          </div>
        </div>
      </header>

      <main
        id="main"
        ref={mainRef}
        tabIndex={-1}
        className="mx-auto max-w-[1320px] px-5 py-8 focus:outline-none sm:px-8 sm:py-10"
      >
        <Outlet />
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-[1320px] flex-wrap items-center justify-between gap-2 px-5 py-5 text-xs text-muted sm:px-8">
          <span>One creator's rules. Every conversation.</span>
          <span className="font-mono">
            {user.acting_role === 'creator' ? 'Creator view' : 'Brand view'}
          </span>
        </div>
      </footer>
    </div>
  )
}
