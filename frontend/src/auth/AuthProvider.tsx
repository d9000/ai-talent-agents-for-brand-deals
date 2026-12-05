import { createContext, useContext, useMemo, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type ActingRole, type AuthContext as AuthData } from '../lib/api'

type AuthValue = {
  user: AuthData | null
  isLoading: boolean
  error: Error | null
  login: (username: string, password: string) => Promise<AuthData>
  logout: () => Promise<void>
  actingAs: (role: ActingRole, creatorId?: string) => Promise<AuthData>
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const authQuery = useQuery({
    queryKey: ['auth'],
    queryFn: api.me,
    retry: false,
    staleTime: Infinity,
  })

  const value = useMemo<AuthValue>(
    () => ({
      user: authQuery.data ?? null,
      isLoading: authQuery.isPending,
      error: authQuery.error,
      login: async (username, password) => {
        const data = await api.login(username, password)
        queryClient.setQueryData(['auth'], data)
        await queryClient.invalidateQueries({
          predicate: (query) => query.queryKey[0] !== 'auth',
        })
        return data
      },
      logout: async () => {
        if (authQuery.data) {
          await api.logout(authQuery.data.csrf_token)
        }
        queryClient.clear()
        queryClient.setQueryData(['auth'], null)
      },
      actingAs: async (role, creatorId) => {
        if (!authQuery.data) {
          throw new Error('Not signed in')
        }
        const data = await api.actingAs(authQuery.data.csrf_token, role, creatorId)
        queryClient.setQueryData(['auth'], data)
        await queryClient.invalidateQueries({
          predicate: (query) => query.queryKey[0] !== 'auth',
          refetchType: 'none',
        })
        return data
      },
    }),
    [authQuery.data, authQuery.error, authQuery.isPending, queryClient],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext)
  if (!value) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return value
}
