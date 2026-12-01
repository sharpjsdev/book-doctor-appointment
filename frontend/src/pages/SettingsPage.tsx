import { useState, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { businessApi, notificationsApi } from '../services/api'
import { useAuth } from '../features/auth/AuthContext'
import { Save, Mail, Clock, Plus, Trash2, CalendarOff } from 'lucide-react'

const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

type HourRow = {
  weekday: number
  opens_at: string | null
  closes_at: string | null
  is_closed: boolean
}

export default function SettingsPage() {
  const { tenant } = useAuth()
  const qc = useQueryClient()
  const [displayName, setDisplayName] = useState('')
  const [phone, setPhone] = useState('')
  const [city, setCity] = useState('')
  const [address, setAddress] = useState('')
  const [fromEmail, setFromEmail] = useState('')
  const [testRecipient, setTestRecipient] = useState('')
  const [msg, setMsg] = useState('')

  // Opening hours state (supports multiple shifts per weekday)
  const [hours, setHours] = useState<HourRow[]>([])
  const [holidayDate, setHolidayDate] = useState('')
  const [holidayReason, setHolidayReason] = useState('')

  const { data: profileRes } = useQuery({
    queryKey: ['business-profile'],
    queryFn: () => businessApi.getProfile(),
    enabled: !!tenant,
  })

  const { data: hoursRes } = useQuery({
    queryKey: ['business-hours'],
    queryFn: () => businessApi.getHours(),
    enabled: !!tenant,
  })

  const { data: holidaysRes } = useQuery({
    queryKey: ['business-holidays'],
    queryFn: () => businessApi.getHolidays(),
    enabled: !!tenant,
  })

  useEffect(() => {
    const p = profileRes?.data?.data
    if (p) {
      setDisplayName(p.display_name || '')
      setPhone(p.phone || '')
      setCity(p.city || '')
      setAddress(p.address || '')
    }
  }, [profileRes])

  useEffect(() => {
    const h = hoursRes?.data?.data
    if (Array.isArray(h)) {
      setHours(
        h.map((row: any) => ({
          weekday: row.weekday,
          opens_at: row.opens_at || '',
          closes_at: row.closes_at || '',
          is_closed: !!row.is_closed,
        }))
      )
    }
  }, [hoursRes])

  const saveProfile = useMutation({
    mutationFn: () =>
      businessApi.upsertProfile({ display_name: displayName, phone, city, address }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['business-profile'] })
      setMsg('Clinic profile saved!')
    },
  })

  const saveHours = useMutation({
    mutationFn: () =>
      businessApi.setHours(
        hours.map((h) => ({
          weekday: h.weekday,
          opens_at: h.is_closed ? null : h.opens_at || '10:00',
          closes_at: h.is_closed ? null : h.closes_at || '17:30',
          is_closed: h.is_closed,
        }))
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['business-hours'] })
      setMsg('Clinic opening hours saved!')
    },
  })

  const addHoliday = useMutation({
    mutationFn: () => businessApi.addHoliday({ holiday_date: holidayDate, reason: holidayReason || null }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['business-holidays'] })
      setHolidayDate('')
      setHolidayReason('')
      setMsg('Holiday added!')
    },
  })

  const deleteHoliday = useMutation({
    mutationFn: (id: string) => businessApi.deleteHoliday(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['business-holidays'] }),
  })

  const saveEmail = useMutation({
    mutationFn: () =>
      notificationsApi.configureEmail({ provider: 'smtp', from_email: fromEmail }),
    onSuccess: () => setMsg('Email integration saved!'),
  })

  const sendTestEmail = useMutation({
    mutationFn: () => notificationsApi.testEmail(testRecipient),
    onSuccess: () => setMsg('Test email notification logged!'),
  })

  const holidays = holidaysRes?.data?.data || []

  const addShift = (weekday: number) => {
    setHours((prev) => [
      ...prev.filter((h) => !(h.weekday === weekday && h.is_closed)),
      { weekday, opens_at: '10:00', closes_at: '15:00', is_closed: false },
    ])
  }

  const toggleDayClosed = (weekday: number) => {
    const dayRows = hours.filter((h) => h.weekday === weekday)
    const currentlyClosed = dayRows.length > 0 && dayRows.every((h) => h.is_closed)
    if (currentlyClosed) {
      setHours((prev) => [
        ...prev.filter((h) => h.weekday !== weekday),
        { weekday, opens_at: '10:00', closes_at: '17:30', is_closed: false },
      ])
    } else {
      setHours((prev) => [
        ...prev.filter((h) => h.weekday !== weekday),
        { weekday, opens_at: null, closes_at: null, is_closed: true },
      ])
    }
  }

  const updateHourRow = (idx: number, patch: Partial<HourRow>) => {
    setHours((prev) => prev.map((row, i) => (i === idx ? { ...row, ...patch } : row)))
  }

  const removeHourRow = (idx: number) => {
    setHours((prev) => prev.filter((_, i) => i !== idx))
  }

  return (
    <div>
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Clinic Settings</h1>
        <p className="text-gray-500 text-sm">Profile, Opening Hours, Holidays & Email notifications</p>
      </div>

      {msg && (
        <div className="mb-6 p-3 rounded-lg bg-green-50 border border-green-200 text-sm text-green-800">
          {msg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Profile */}
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
          <h2 className="font-semibold text-gray-900 mb-4">Clinic Profile</h2>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              saveProfile.mutate()
            }}
            className="space-y-4"
          >
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Display Name</label>
              <input
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                required
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Phone</label>
                <input
                  type="text"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">City</label>
                <input
                  type="text"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Address</label>
              <input
                type="text"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
              />
            </div>
            <button
              type="submit"
              disabled={saveProfile.isPending}
              className="inline-flex items-center gap-2 bg-primary-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary-700 disabled:opacity-50"
            >
              <Save className="w-4 h-4" /> Save Profile
            </button>
          </form>
        </div>

        {/* Email & Holidays */}
        <div className="space-y-6">
          <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 space-y-6">
            <div>
              <h2 className="font-semibold text-gray-900 mb-4 flex items-center gap-2">
                <Mail className="w-4 h-4 text-primary-600" /> Email Notifications
              </h2>
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  saveEmail.mutate()
                }}
                className="flex gap-2"
              >
                <input
                  type="email"
                  value={fromEmail}
                  onChange={(e) => setFromEmail(e.target.value)}
                  required
                  placeholder="appointments@clinic.in"
                  className="flex-1 border border-gray-300 rounded-lg px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  className="bg-primary-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary-700"
                >
                  Save
                </button>
              </form>
            </div>

            <div className="pt-4 border-t border-gray-100">
              <h3 className="text-sm font-medium text-gray-800 mb-2">Send Test Email</h3>
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  sendTestEmail.mutate()
                }}
                className="flex gap-2"
              >
                <input
                  type="email"
                  value={testRecipient}
                  onChange={(e) => setTestRecipient(e.target.value)}
                  required
                  placeholder="patient@example.com"
                  className="flex-1 border border-gray-300 rounded-lg px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  className="bg-gray-800 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-gray-900"
                >
                  Send Test
                </button>
              </form>
            </div>
          </div>

          {/* Holidays */}
          <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
            <h2 className="font-semibold text-gray-900 mb-4 flex items-center gap-2">
              <CalendarOff className="w-4 h-4 text-primary-600" /> Clinic Holidays
            </h2>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                if (holidayDate) addHoliday.mutate()
              }}
              className="flex gap-2 mb-4"
            >
              <input
                type="date"
                value={holidayDate}
                onChange={(e) => setHolidayDate(e.target.value)}
                required
                className="border border-gray-300 rounded-lg px-3 py-2 text-sm"
              />
              <input
                type="text"
                value={holidayReason}
                onChange={(e) => setHolidayReason(e.target.value)}
                placeholder="Reason (e.g. Diwali)"
                className="flex-1 border border-gray-300 rounded-lg px-3 py-2 text-sm"
              />
              <button
                type="submit"
                className="bg-primary-600 text-white px-3 py-2 rounded-lg text-sm font-medium hover:bg-primary-700"
              >
                <Plus className="w-4 h-4" />
              </button>
            </form>
            {holidays.length === 0 ? (
              <p className="text-xs text-gray-400">No upcoming holidays added.</p>
            ) : (
              <div className="space-y-2">
                {holidays.map((h: any) => (
                  <div key={h.id} className="flex items-center justify-between text-sm bg-gray-50 px-3 py-2 rounded-lg">
                    <div>
                      <span className="font-medium text-gray-900">{h.holiday_date}</span>
                      {h.reason && <span className="text-gray-500 ml-2">— {h.reason}</span>}
                    </div>
                    <button
                      onClick={() => deleteHoliday.mutate(h.id)}
                      className="text-gray-400 hover:text-red-600"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Opening Hours (supports split shifts) */}
      <div className="mt-6 bg-white rounded-xl shadow-sm border border-gray-100 p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="font-semibold text-gray-900 flex items-center gap-2">
              <Clock className="w-4 h-4 text-primary-600" /> Clinic Opening Hours (Split Shifts Supported)
            </h2>
            <p className="text-xs text-gray-500 mt-0.5">
              Configure morning & evening shifts for each day or mark a day closed
            </p>
          </div>
          <button
            onClick={() => saveHours.mutate()}
            disabled={saveHours.isPending}
            className="inline-flex items-center gap-2 bg-primary-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary-700 disabled:opacity-50"
          >
            <Save className="w-4 h-4" /> {saveHours.isPending ? 'Saving…' : 'Save Hours'}
          </button>
        </div>

        <div className="space-y-3">
          {WEEKDAYS.map((dayName, wd) => {
            const indexedRows = hours
              .map((row, idx) => ({ row, idx }))
              .filter(({ row }) => row.weekday === wd)
            const isClosed = indexedRows.length > 0 && indexedRows.every(({ row }) => row.is_closed)

            return (
              <div key={wd} className="flex flex-col sm:flex-row sm:items-center gap-3 py-2 border-b border-gray-50 last:border-b-0">
                <div className="w-32 font-medium text-sm text-gray-800">{dayName}</div>
                <div className="flex-1 flex flex-wrap items-center gap-2">
                  {isClosed || indexedRows.length === 0 ? (
                    <span className="text-xs px-2.5 py-1 rounded bg-red-50 text-red-600 font-medium">
                      Closed
                    </span>
                  ) : (
                    indexedRows.map(({ row, idx }) => (
                      <div key={idx} className="flex items-center gap-1.5 bg-gray-50 px-2.5 py-1 rounded-lg border border-gray-200">
                        <input
                          type="time"
                          value={row.opens_at || ''}
                          onChange={(e) => updateHourRow(idx, { opens_at: e.target.value })}
                          className="text-xs bg-transparent"
                        />
                        <span className="text-gray-400 text-xs">–</span>
                        <input
                          type="time"
                          value={row.closes_at || ''}
                          onChange={(e) => updateHourRow(idx, { closes_at: e.target.value })}
                          className="text-xs bg-transparent"
                        />
                        <button
                          type="button"
                          onClick={() => removeHourRow(idx)}
                          className="text-gray-400 hover:text-red-600 ml-1"
                          title="Remove shift"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ))
                  )}
                  <button
                    type="button"
                    onClick={() => addShift(wd)}
                    className="text-xs text-primary-600 hover:underline px-2 py-1"
                  >
                    + Add Shift
                  </button>
                  <button
                    type="button"
                    onClick={() => toggleDayClosed(wd)}
                    className="text-xs text-gray-500 hover:text-gray-800 px-2 py-1"
                  >
                    {isClosed ? 'Mark Open' : 'Mark Closed'}
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
