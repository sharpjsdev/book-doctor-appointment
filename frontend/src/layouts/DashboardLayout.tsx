import { Link, useLocation } from 'react-router-dom'
import { useAuth } from '../features/auth/AuthContext'
import { clsx } from 'clsx'
import {
  LayoutDashboard, Calendar, Users, Stethoscope, Settings,
  LogOut, Building2, PhoneCall, Bot, BarChart3, ClipboardList, Mic,
} from 'lucide-react'

const NAV_ITEMS = [
  { to: '/dashboard', icon: LayoutDashboard, label: 'Overview' },
  { to: '/appointments', icon: Calendar, label: 'Appointments' },
  { to: '/customers', icon: Users, label: 'Patients' },
  { to: '/staff', icon: Stethoscope, label: 'Doctors' },
  { to: '/services', icon: ClipboardList, label: 'Services' },
  { to: '/agents', icon: Bot, label: 'AI Agent' },
  { to: '/calls', icon: PhoneCall, label: 'Calls' },
  { to: '/analytics', icon: BarChart3, label: 'Analytics' },
  { to: '/settings', icon: Settings, label: 'Settings' },
]

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const { tenant, user, logout } = useAuth()
  const location = useLocation()

  return (
    <div className="min-h-screen flex">
      {/* Sidebar */}
      <aside className="w-64 bg-gray-900 text-white flex flex-col fixed h-full">
        <div className="p-5 border-b border-gray-700">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-primary-500 flex items-center justify-center shrink-0">
              <Building2 className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <p className="font-semibold text-sm truncate">{tenant?.name || 'AppointmentAI'}</p>
              <p className="text-xs text-gray-400 capitalize">{tenant?.business_type || 'Clinic'}</p>
            </div>
          </div>
        </div>

        <nav className="flex-1 p-4 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map(({ to, icon: Icon, label }) => (
            <Link
              key={to}
              to={to}
              className={clsx(
                'flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors',
                location.pathname.startsWith(to)
                  ? 'bg-primary-600 text-white'
                  : 'text-gray-300 hover:bg-gray-800 hover:text-white'
              )}
            >
              <Icon className="w-5 h-5" />
              {label}
            </Link>
          ))}
        </nav>

        <div className="p-4 border-t border-gray-700 space-y-2.5">
          <Link
            to="/"
            className="flex items-center gap-2 text-primary-300 hover:text-white text-xs font-medium"
          >
            <Mic className="w-3.5 h-3.5" />
            Patient Voice Portal (/)
          </Link>
          <div className="text-xs text-gray-400 truncate">{user?.email}</div>
          <button
            onClick={logout}
            className="flex items-center gap-2 text-gray-300 hover:text-white text-sm w-full"
          >
            <LogOut className="w-4 h-4" />
            Sign out
          </button>
        </div>
      </aside>

      {/* Main content */}
      <main className="ml-64 flex-1 p-8 min-h-screen bg-gray-50">
        {children}
      </main>
    </div>
  )
}
