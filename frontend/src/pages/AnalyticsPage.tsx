import { useQuery } from '@tanstack/react-query'
import { analyticsApi } from '../services/api'
import { useAuth } from '../features/auth/AuthContext'
import { PhoneCall, CalendarCheck, IndianRupee, Percent } from 'lucide-react'

export default function AnalyticsPage() {
  const { tenant } = useAuth()

  const { data: res, isLoading } = useQuery({
    queryKey: ['analytics-overview'],
    queryFn: () => analyticsApi.overview(),
    enabled: !!tenant,
  })

  const stats = res?.data?.data || {}

  const cards = [
    { label: 'Total Calls', value: stats.total_calls ?? 0, icon: PhoneCall, color: 'bg-blue-50 text-blue-600' },
    { label: 'Voice Bookings', value: stats.voice_bookings ?? 0, icon: CalendarCheck, color: 'bg-green-50 text-green-600' },
    { label: 'Conversion Rate', value: `${stats.booking_conversion_rate ?? 0}%`, icon: Percent, color: 'bg-purple-50 text-purple-600' },
    { label: 'Estimated Revenue', value: `₹${stats.estimated_revenue_inr ?? 0}`, icon: IndianRupee, color: 'bg-amber-50 text-amber-600' },
  ]

  return (
    <div>
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Analytics</h1>
        <p className="text-gray-500 text-sm">Clinic call & booking performance</p>
      </div>

      {isLoading ? (
        <div className="text-gray-400">Loading analytics…</div>
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
            {cards.map(({ label, value, icon: Icon, color }) => (
              <div key={label} className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 flex items-center justify-between">
                <div>
                  <p className="text-sm text-gray-500">{label}</p>
                  <p className="text-2xl font-bold text-gray-900 mt-1">{value}</p>
                </div>
                <div className={`p-3 rounded-full ${color}`}>
                  <Icon className="w-6 h-6" />
                </div>
              </div>
            ))}
          </div>

          <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 grid grid-cols-2 sm:grid-cols-4 gap-4 text-sm">
            <div>
              <p className="text-gray-500">AI Answered</p>
              <p className="font-semibold text-lg">{stats.calls_answered_by_ai ?? 0}</p>
            </div>
            <div>
              <p className="text-gray-500">Human Handoffs</p>
              <p className="font-semibold text-lg">{stats.calls_transferred_to_human ?? 0}</p>
            </div>
            <div>
              <p className="text-gray-500">Cancelled</p>
              <p className="font-semibold text-lg">{stats.cancelled_appointments ?? 0}</p>
            </div>
            <div>
              <p className="text-gray-500">No-Show Rate</p>
              <p className="font-semibold text-lg">{stats.no_show_rate ?? 0}%</p>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
