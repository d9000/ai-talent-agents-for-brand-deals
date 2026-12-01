import { Navigate, Route, Routes } from 'react-router-dom'

import { useAuth } from './auth/AuthProvider'
import { AppShell } from './components/AppShell'
import { ApprovalsPage } from './pages/ApprovalsPage'
import { BrandWorkspacePage } from './pages/BrandWorkspacePage'
import { ConversationPage } from './pages/ConversationPage'
import { DealsPage } from './pages/DealsPage'
import { HomeRedirect } from './pages/HomeRedirect'
import { InboxPage } from './pages/InboxPage'
import { LoginPage } from './pages/LoginPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { SettingsPage } from './pages/SettingsPage'

function ProtectedShell() {
  const { user, isLoading } = useAuth()
  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper px-6">
        <p className="text-sm text-muted">Opening the desk…</p>
      </div>
    )
  }
  if (!user) {
    return <Navigate to="/login" replace />
  }
  return <AppShell />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedShell />}>
        <Route index element={<HomeRedirect />} />
        <Route path="/brand" element={<BrandWorkspacePage />} />
        <Route path="/creators/:creatorId/inbox" element={<InboxPage />} />
        <Route
          path="/creators/:creatorId/conversations/:conversationId"
          element={<ConversationPage />}
        />
        <Route path="/creators/:creatorId/approvals" element={<ApprovalsPage />} />
        <Route path="/creators/:creatorId/settings" element={<SettingsPage />} />
        <Route path="/creators/:creatorId/deals" element={<DealsPage />} />
      </Route>
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}
