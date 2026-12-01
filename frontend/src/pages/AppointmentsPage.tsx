import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { appointmentsApi, availabilityApi, servicesApi, staffApi } from '../services/api'
import { useAuth } from '../features/auth/AuthContext'
import { Calendar, Plus, CheckCircle, XCircle, Clock, User, Phone, Stethoscope } from 'lucide-react'

const STATUS_COLORS: Record<string, string> = {
  confirmed: 'bg-green-100 text-green-700',
  pending: 'bg-yellow-100 text-yellow-700',
  completed: 'bg-blue-100 text-blue-700',
  cancelled: 'bg-red-100 text-red-700',
  no_show: 'bg-gray-100 text-gray-700',
}

export default function AppointmentsPage() {
  const { tenant } = useAuth()
  const qc = useQueryClient()
  const [statusFilter, setStatusFilter] = useState('')
  const [showModal, setShowModal] = useState(false)

  // Booking form state
  const [serviceId, setServiceId] = useState('')
  const [staffId, setStaffId] = useState('')
  const [dateStr, setDateStr] = useState(() => new Date().toISOString().slice(0, 10))
  const [slots, setSlots] = useState<{ start: string; end: string }[]>([])
  const [selectedSlot, setSelectedSlot] = useState<{ start: string; end: string } | null>(null)
  const [customerName, setCustomerName] = useState('')
  const [customerPhone, setCustomerPhone] = useState('')
  const [slotError, setSlotError] = useState('')
  const [loadingSlots, setLoadingSlots] = useState(false)

  const { data: apptsRes, isLoading } = useQuery({
    queryKey: ['appointments', statusFilter],
    queryFn: () => appointmentsApi.list(statusFilter || undefined),
    enabled: !!tenant,
    refetchInterval: 30000, // auto-refresh every 30s
  })
  const { data: servicesRes } = useQuery({
    queryKey: ['services'],
    queryFn: () => servicesApi.list(),
    enabled: !!tenant,
  })
  const { data: staffRes } = useQuery({
    queryKey: ['staff'],
    queryFn: () => staffApi.list(),
    enabled: !!tenant,
  })

  const statusAction = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'confirm' | 'complete' | 'cancel' | 'noShow' }) =>
      appointmentsApi[action](id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['appointments'] }),
  })

  const bookMutation = useMutation({
    mutationFn: (payload: object) => appointmentsApi.create(payload),
    onSuccess: (res) => {
      if (res.data.success) {
        qc.invalidateQueries({ queryKey: ['appointments'] })
        setShowModal(false)
        resetForm()
      } else {
        setSlotError(res.data.message || 'Could not book slot')
      }
    },
  })

  const resetForm = () => {
    setSelectedSlot(null)
    setCustomerName('')
    setCustomerPhone('')
    setSlots([])
    setServiceId('')
    setStaffId('')
    setSlotError('')
  }

  const handleSearchSlots = async () => {
    setSlotError('')
    setSelectedSlot(null)
    setSlots([])
    if (!serviceId || !dateStr) {
      setSlotError('Select a service and date')
      return
    }
    setLoadingSlots(true)
    try {
      const res = await availabilityApi.search({
        service_id: serviceId,
        date: dateStr,
        staff_id: staffId || null,
      })
      if (res.data.success) {
        const avSlots = res.data.data?.available_slots || res.data.data?.data?.available_slots || []
        setSlots(avSlots)
        if (avSlots.length === 0) {
          const next = res.data.data?.next_available_date || res.data.data?.data?.next_available_date
          setSlotError(next ? `No slots on this date. Next available: ${next}` : 'No slots available on this date')
        }
      } else {
        setSlots([])
        setSlotError(res.data.message || 'Unavailable')
      }
    } catch {
      setSlotError('Failed to check availability')
    } finally {
      setLoadingSlots(false)
    }
  }

  const handleBook = (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedSlot) return
    bookMutation.mutate({
      service_id: serviceId,
      staff_id: staffId || null,
      starts_at: selectedSlot.start,
      ends_at: selectedSlot.end,
      customer: { full_name: customerName, phone: customerPhone },
      source: 'dashboard',
    })
  }

  const appointments = apptsRes?.data?.data || []
  const services = servicesRes?.data?.data || []
  const doctors = staffRes?.data?.data || []

  const fmtTime = (iso: string) =>
    new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })
  const fmtDate = (iso: string) =>
    new Date(iso).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Appointments</h1>
          <p className="text-gray-500 text-sm">Manage clinic bookings & slots</p>
        </div>
        <button
          onClick={() => { setShowModal(true); resetForm() }}
          className="flex items-center gap-2 bg-primary-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary-700"
        >
          <Plus className="w-4 h-4" /> New Appointment
        </button>
      </div>

      {/* Filters */}
      <div className="flex gap-2 mb-6 flex-wrap">
        {['', 'confirmed', 'pending', 'completed', 'cancelled', 'no_show'].map((st) => (
          <button
            key={st || 'all'}
            onClick={() => setStatusFilter(st)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize border ${
              statusFilter === st
                ? 'bg-primary-600 text-white border-primary-600'
                : 'bg-white text-gray-600 border-gray-200 hover:bg-gray-50'
            }`}
          >
            {st ? st.replace('_', ' ') : 'All'}
          </button>
        ))}
      </div>

      {/* Appointments Table */}
      {isLoading ? (
        <div className="text-center py-16 text-gray-400">Loading…</div>
      ) : appointments.length === 0 ? (
        <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-16 text-center">
          <Calendar className="w-10 h-10 text-gray-300 mx-auto mb-3" />
          <p className="text-gray-500 font-medium">No appointments yet</p>
          <p className="text-gray-400 text-sm mt-1">Book one using the button above, or wait for voice bookings</p>
        </div>
      ) : (
        <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-gray-50 text-gray-500 text-xs uppercase tracking-wider">
                <th className="text-left px-4 py-3 font-medium">Patient</th>
                <th className="text-left px-4 py-3 font-medium">Date & Time</th>
                <th className="text-left px-4 py-3 font-medium">Doctor</th>
                <th className="text-left px-4 py-3 font-medium">Service</th>
                <th className="text-left px-4 py-3 font-medium">Source</th>
                <th className="text-left px-4 py-3 font-medium">Status</th>
                <th className="text-left px-4 py-3 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {appointments.map((a: any) => (
                <tr key={a.id} className="hover:bg-gray-50 transition-colors">
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <div className="w-7 h-7 rounded-full bg-primary-50 text-primary-600 flex items-center justify-center shrink-0">
                        <User className="w-3.5 h-3.5" />
                      </div>
                      <div>
                        <div className="font-medium text-gray-900">{a.customer_name || '—'}</div>
                        {a.customer_phone && (
                          <div className="text-xs text-gray-400 flex items-center gap-1 mt-0.5">
                            <Phone className="w-3 h-3" />
                            {a.customer_phone}
                          </div>
                        )}
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-gray-900">{fmtDate(a.starts_at)}</div>
                    <div className="text-xs text-gray-400">{fmtTime(a.starts_at)} – {fmtTime(a.ends_at)}</div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1.5">
                      <Stethoscope className="w-3.5 h-3.5 text-primary-500" />
                      <span className="text-gray-700">{a.doctor_name || '—'}</span>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-gray-600">{a.service_name || '—'}</td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 rounded text-xs font-medium ${
                      a.source === 'voice' ? 'bg-purple-100 text-purple-700' : 'bg-gray-100 text-gray-600'
                    }`}>
                      {a.source === 'voice' ? '🎙 Voice' : '💻 Dashboard'}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 rounded-full text-xs font-medium capitalize ${
                      STATUS_COLORS[a.status] || 'bg-gray-100 text-gray-600'
                    }`}>
                      {a.status?.replace('_', ' ')}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex gap-1.5">
                      {a.status === 'pending' && (
                        <button
                          onClick={() => statusAction.mutate({ id: a.id, action: 'confirm' })}
                          title="Confirm"
                          className="p-1 text-green-600 hover:bg-green-50 rounded"
                        >
                          <CheckCircle className="w-4 h-4" />
                        </button>
                      )}
                      {(a.status === 'pending' || a.status === 'confirmed') && (
                        <>
                          <button
                            onClick={() => statusAction.mutate({ id: a.id, action: 'complete' })}
                            title="Mark complete"
                            className="p-1 text-blue-600 hover:bg-blue-50 rounded"
                          >
                            <Clock className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => statusAction.mutate({ id: a.id, action: 'cancel' })}
                            title="Cancel"
                            className="p-1 text-red-500 hover:bg-red-50 rounded"
                          >
                            <XCircle className="w-4 h-4" />
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Booking Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between p-5 border-b">
              <h2 className="font-semibold text-gray-900 text-lg flex items-center gap-2">
                <Calendar className="w-5 h-5 text-primary-600" /> Book Appointment
              </h2>
              <button onClick={() => setShowModal(false)} className="text-gray-400 hover:text-gray-600 text-xl">×</button>
            </div>
            <form onSubmit={handleBook} className="p-5 space-y-4">
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Service *</label>
                <select
                  value={serviceId}
                  onChange={(e) => { setServiceId(e.target.value); setSlots([]) }}
                  required
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                >
                  <option value="">Select service…</option>
                  {services.map((s: any) => (
                    <option key={s.id} value={s.id}>
                      {s.name} ({s.duration_minutes} min – ₹{s.price})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Doctor (Optional)</label>
                  <select
                    value={staffId}
                    onChange={(e) => { setStaffId(e.target.value); setSlots([]) }}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                  >
                    <option value="">Any available</option>
                    {doctors.map((d: any) => (
                      <option key={d.id} value={d.id}>{d.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Date *</label>
                  <input
                    type="date"
                    value={dateStr}
                    onChange={(e) => { setDateStr(e.target.value); setSlots([]) }}
                    required
                    min={new Date().toISOString().slice(0, 10)}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <button
                type="button"
                onClick={handleSearchSlots}
                disabled={loadingSlots}
                className="w-full bg-gray-100 hover:bg-gray-200 text-gray-800 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
              >
                {loadingSlots ? 'Checking…' : 'Check Available Slots'}
              </button>

              {slotError && <p className="text-xs text-red-600 bg-red-50 p-2 rounded">{slotError}</p>}

              {slots.length > 0 && (
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Select Slot *</label>
                  <div className="grid grid-cols-3 gap-2 max-h-36 overflow-y-auto">
                    {slots.map((sl) => (
                      <button
                        type="button"
                        key={sl.start}
                        onClick={() => setSelectedSlot(sl)}
                        className={`py-1.5 px-2 rounded text-xs font-medium border ${
                          selectedSlot?.start === sl.start
                            ? 'bg-primary-600 text-white border-primary-600'
                            : 'bg-white text-gray-700 border-gray-200 hover:bg-gray-50'
                        }`}
                      >
                        {new Date(sl.start).toLocaleTimeString('en-IN', {
                          hour: '2-digit',
                          minute: '2-digit',
                        })}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Patient Name *</label>
                  <input
                    type="text"
                    value={customerName}
                    onChange={(e) => setCustomerName(e.target.value)}
                    required
                    placeholder="Amit Verma"
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Phone (+91…)</label>
                  <input
                    type="tel"
                    value={customerPhone}
                    onChange={(e) => setCustomerPhone(e.target.value)}
                    placeholder="+919876543210"
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="px-4 py-2 text-sm text-gray-600 hover:bg-gray-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={!selectedSlot || !customerName || bookMutation.isPending}
                  className="px-4 py-2 text-sm bg-primary-600 text-white rounded-lg font-medium hover:bg-primary-700 disabled:opacity-50"
                >
                  {bookMutation.isPending ? 'Booking…' : 'Confirm Booking'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
