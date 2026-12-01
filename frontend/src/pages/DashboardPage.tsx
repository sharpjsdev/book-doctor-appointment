import { useQuery } from '@tanstack/react-query'
import { useAuth } from '../features/auth/AuthContext'
import { appointmentsApi, staffApi, servicesApi } from '../services/api'
import { Calendar, Users, Stethoscope, TrendingUp, User, Phone } from 'lucide-react'

function StatCard({ icon: Icon, label, value, color }: {
  icon: any; label: string; value: string | number; color: string
}) {
  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm text-gray-500">{label}</p>
          <p className="text-2xl font-bold text-gray-900 mt-1">{value}</p>
        </div>
        <div className={`p-3 rounded-full ${color}`}>
          <Icon className="w-6 h-6" />
        </div>
      </div>
    </div>
  )
}

export default function DashboardPage() {
  const { user, tenant } = useAuth()

  const { data: appointments } = useQuery({
    queryKey: ['appointments'],
    queryFn: () => appointmentsApi.list(),
    enabled: !!tenant,
    refetchInterval: 30000,
  })

  const { data: staff } = useQuery({
    queryKey: ['staff'],
    queryFn: () => staffApi.list(),
    enabled: !!tenant,
  })

  const { data: services } = useQuery({
    queryKey: ['services'],
    queryFn: () => servicesApi.list(),
    enabled: !!tenant,
  })

  const apptList = appointments?.data?.data || []
  const todayAppts = apptList.filter((a: any) => {
    const d = new Date(a.starts_at)
    const today = new Date()
    return d.toDateString() === today.toDateString()
  })

  return (
    <div>
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">
          Namaste, {user?.full_name?.split(' ')[0]}!
        </h1>
        <p className="text-gray-500 mt-1">
          {tenant?.name} — {new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' })}
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
        <StatCard icon={Calendar} label="Today's Appointments" value={todayAppts.length}
          color="bg-blue-50 text-blue-600" />
        <StatCard icon={TrendingUp} label="Total Appointments" value={apptList.length}
          color="bg-green-50 text-green-600" />
        <StatCard icon={Users} label="Doctors" value={staff?.data?.data?.length || 0}
          color="bg-purple-50 text-purple-600" />
        <StatCard icon={Stethoscope} label="Services" value={services?.data?.data?.length || 0}
          color="bg-orange-50 text-orange-600" />
      </div>

      {/* Today's appointments */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Today's Schedule</h2>
        {todayAppts.length === 0 ? (
          <div className="text-center py-12 text-gray-400">
            <Calendar className="w-12 h-12 mx-auto mb-3 opacity-40" />
            <p>No appointments today</p>
          </div>
        ) : (
          <div className="space-y-3">
            {todayAppts.map((a: any) => (
              <div key={a.id} className="flex items-center gap-4 p-3 rounded-lg bg-gray-50 hover:bg-gray-100 transition-colors">
                <div className="text-sm font-mono text-gray-600 w-16 shrink-0">
                  {new Date(a.starts_at).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-gray-900 flex items-center gap-1">
                      <User className="w-3.5 h-3.5 text-primary-600" />
                      {a.customer_name || 'Patient'}
                    </span>
                    {a.customer_phone && (
                      <span className="text-xs text-gray-500 flex items-center gap-1">
                        <Phone className="w-3 h-3" /> {a.customer_phone}
                      </span>
                    )}
                    {a.booking_reference && (
                      <span className="text-xs font-mono text-gray-400">({a.booking_reference})</span>
                    )}
                  </div>
                  <div className="text-xs text-gray-500 mt-0.5">
                    {a.doctor_name || 'Any Doctor'} · {a.service_name || 'Consultation'} · {a.source}
                  </div>
                </div>
                <span className={`px-2.5 py-1 rounded-full text-xs font-medium capitalize ${
                  a.status === 'confirmed' ? 'bg-green-100 text-green-700' :
                  a.status === 'pending' ? 'bg-yellow-100 text-yellow-700' :
                  'bg-gray-100 text-gray-600'
                }`}>
                  {a.status}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
