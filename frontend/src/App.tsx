import { Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './features/auth/AuthContext'
import { RequireAuth } from './features/auth/RequireAuth'
import DashboardLayout from './layouts/DashboardLayout'
import PublicVoicePage from './pages/PublicVoicePage'
import LoginPage from './pages/LoginPage'
import DashboardPage from './pages/DashboardPage'
import AppointmentsPage from './pages/AppointmentsPage'
import DoctorsPage from './pages/DoctorsPage'
import ServicesPage from './pages/ServicesPage'
import CustomersPage from './pages/CustomersPage'
import AgentsPage from './pages/AgentsPage'
import CallsPage from './pages/CallsPage'
import AnalyticsPage from './pages/AnalyticsPage'
import SettingsPage from './pages/SettingsPage'
import SuperadminPage from './pages/SuperadminPage'

function SuperadminOnly({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth()
  if (isLoading) return null
  if (!user) return <Navigate to="/login" replace />
  if (!user.is_superadmin) return <Navigate to="/dashboard" replace />
  return <>{children}</>
}

function ClinicOnly({ children }: { children: React.ReactNode }) {
  const { user } = useAuth()
  if (user?.is_superadmin) return <Navigate to="/superadmin" replace />
  return <>{children}</>
}

function PrivateApp() {
  return (
    <RequireAuth>
      <ClinicOnly>
        <DashboardLayout>
          <Routes>
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/appointments" element={<AppointmentsPage />} />
            <Route path="/customers" element={<CustomersPage />} />
            <Route path="/staff" element={<DoctorsPage />} />
            <Route path="/services" element={<ServicesPage />} />
            <Route path="/agents" element={<AgentsPage />} />
            <Route path="/calls" element={<CallsPage />} />
            <Route path="/analytics" element={<AnalyticsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </DashboardLayout>
      </ClinicOnly>
    </RequireAuth>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/" element={<PublicVoicePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/superadmin"
          element={
            <RequireAuth>
              <SuperadminOnly>
                <SuperadminPage />
              </SuperadminOnly>
            </RequireAuth>
          }
        />
        <Route path="/*" element={<PrivateApp />} />
      </Routes>
    </AuthProvider>
  )
}
