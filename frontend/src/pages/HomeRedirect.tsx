import { Navigate } from 'react-router-dom'

import { useAuth } from '../auth/AuthProvider'

export function HomeRedirect() {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
  if (user.acting_role === 'creator' && user.acting_creator_id) {
    return <Navigate to={`/creators/${user.acting_creator_id}/inbox`} replace />
  }
  return <Navigate to="/brand" replace />
}
