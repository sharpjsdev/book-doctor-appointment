import { useState, useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import Vapi from '@vapi-ai/web'
import { publicApi } from '../services/api'
import { useAuth } from '../features/auth/AuthContext'
import {
  Mic, MicOff, PhoneOff, MapPin, Clock, Stethoscope, Building2, CheckCircle2,
  ArrowRight, Volume2, Search, Sparkles, UserRound, Music2,
} from 'lucide-react'
import { startCallerTune, stopCallerTune } from '../utils/callerTune'

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

type ClinicHour = { weekday: number; opens_at: string | null; closes_at: string | null; is_closed: boolean }
type PublicClinic = {
  id: string
  name: string
  slug: string
  business_type: string
  city: string | null
  address: string | null
  phone: string | null
  description: string | null
  voice_ready: boolean
  hours: ClinicHour[]
  doctors: { name: string; specialization: string | null }[]
  services: { name: string; price: number | null; duration_minutes: number }[]
}

function formatHoursSummary(hours: ClinicHour[]): string {
  if (!hours || hours.length === 0) return 'Hours available on call'
  const openDays = hours.filter((h) => !h.is_closed && h.opens_at && h.closes_at)
  if (openDays.length === 0) return 'Schedule unavailable'
  const mondayShifts = openDays
    .filter((h) => h.weekday === 0)
    .map((h) => `${h.opens_at}–${h.closes_at}`)
  const hasSunClosed = hours.some((h) => h.weekday === 6 && h.is_closed)
  if (mondayShifts.length > 0) {
    return `Mon–Sat: ${mondayShifts.join(' & ')}${hasSunClosed ? ' · Sun Closed' : ''}`
  }
  const first = openDays[0]
  return `${WEEKDAYS[first.weekday]}: ${first.opens_at}–${first.closes_at}`
}

export default function PublicVoicePage() {
  const { user } = useAuth()
  const [search, setSearch] = useState('')
  const [selectedClinicId, setSelectedClinicId] = useState<string>('')
  const [callState, setCallState] = useState<'idle' | 'connecting' | 'listening' | 'speaking'>('idle')
  const [isMuted, setIsMuted] = useState(false)
  const [micLevel, setMicLevel] = useState(0)
  const [errorMsg, setErrorMsg] = useState('')
  const vapiRef = useRef<Vapi | null>(null)

  useEffect(() => {
    return () => {
      stopCallerTune()
      vapiRef.current?.stop()
    }
  }, [])

  const { data: clinicsRes, isLoading } = useQuery({
    queryKey: ['public-clinics'],
    queryFn: () => publicApi.listClinics(),
  })

  const clinics: PublicClinic[] = clinicsRes?.data?.data || []

  const filteredClinics = clinics.filter((c) => {
    const q = search.trim().toLowerCase()
    if (!q) return true
    return (
      c.name.toLowerCase().includes(q) ||
      (c.city || '').toLowerCase().includes(q) ||
      c.doctors.some(
        (d) =>
          d.name.toLowerCase().includes(q) ||
          (d.specialization || '').toLowerCase().includes(q)
      ) ||
      c.services.some((s) => s.name.toLowerCase().includes(q))
    )
  })

  useEffect(() => {
    if (clinics.length > 0 && (!selectedClinicId || !clinics.some((c) => c.id === selectedClinicId))) {
      const readyFirst = clinics.find((c) => c.voice_ready) || clinics[0]
      setSelectedClinicId(readyFirst.id)
    }
  }, [clinics, selectedClinicId])

  const selectedClinic = clinics.find((c) => c.id === selectedClinicId) || null

  const stopCall = async () => {
    stopCallerTune()
    try {
      await vapiRef.current?.stop()
    } finally {
      setCallState('idle')
      setIsMuted(false)
      setMicLevel(0)
    }
  }

  const toggleMute = () => {
    if (!vapiRef.current) return
    const next = !isMuted
    vapiRef.current.setMuted(next)
    setIsMuted(next)
  }

  const handleClinicChange = async (clinicId: string) => {
    if (callState !== 'idle') {
      await stopCall()
    }
    setErrorMsg('')
    setSelectedClinicId(clinicId)
  }

  const startCall = async () => {
    if (!selectedClinic) return
    if (callState !== 'idle') {
      await stopCall()
      return
    }
    setErrorMsg('')
    setIsMuted(false)
    setMicLevel(0)
    setCallState('connecting')
    // Start caller tune synchronously on user click so browser autoplay allows it
    startCallerTune()

    try {
      // Explicitly request session for the selected clinic's own AI receptionist
      const res = await publicApi.createVoiceSession(selectedClinic.id)
      if (!res.data.success) {
        stopCallerTune()
        setCallState('idle')
        setErrorMsg(res.data.message || 'Voice receptionist is currently unavailable.')
        return
      }
      const { public_key, assistant_id } = res.data.data
      if (vapiRef.current) {
        await vapiRef.current.stop()
      }

      const vapi = new Vapi(public_key)
      vapiRef.current = vapi

      vapi.on('call-start', () => {
        stopCallerTune()
        vapi.setMuted(false)
        setCallState('listening')
      })
      vapi.on('speech-start', () => {
        stopCallerTune()
        setCallState('speaking')
      })
      vapi.on('speech-end', () => setCallState('listening'))
      vapi.on('local-volume-level', (vol: number) => {
        setMicLevel(Math.min(100, Math.round(vol * 100)))
      })
      vapi.on('call-end', () => {
        stopCallerTune()
        setCallState('idle')
        setIsMuted(false)
        setMicLevel(0)
      })
      vapi.on('error', (err: any) => {
        stopCallerTune()
        setCallState('idle')
        setIsMuted(false)
        setMicLevel(0)
        setErrorMsg(err?.error?.message || err?.message || 'Microphone or connection error. Please allow mic access.')
      })

      await vapi.start(assistant_id, undefined, undefined, undefined, undefined, {
        clientSideNoiseCancellationEnabled: false,
      })
    } catch (err: any) {
      stopCallerTune()
      setCallState('idle')
      setMicLevel(0)
      setErrorMsg(err?.response?.data?.detail || err?.message || 'Could not connect to AI Receptionist.')
    }
  }

  const isInCall = callState !== 'idle'
  const loginTarget = user ? (user.is_superadmin ? '/superadmin' : '/dashboard') : '/login'
  const loginLabel = user ? (user.is_superadmin ? 'Superadmin Console' : 'Clinic Dashboard') : 'Clinic Login'

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50/40 to-teal-50/50 flex flex-col">
      {/* Top Navbar */}
      <header className="w-full border-b border-slate-200/70 bg-white/85 backdrop-blur-md sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-primary-600 text-white flex items-center justify-center shadow-sm">
              <Stethoscope className="w-5 h-5" />
            </div>
            <div>
              <span className="font-bold text-slate-900 text-base tracking-tight">AppointmentAI</span>
              <span className="hidden sm:inline-block ml-2 text-xs text-slate-500 border-l border-slate-200 pl-2">
                24×7 AI Voice Receptionist
              </span>
            </div>
          </div>

          <Link
            to={loginTarget}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-primary-600 px-3 py-1.5 rounded-lg hover:bg-primary-50/60 transition-colors"
          >
            {loginLabel}
            <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-8 sm:py-10">
        <div className="text-center max-w-2xl mx-auto mb-6">
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-primary-50 text-primary-700 text-xs font-semibold mb-3 border border-primary-100">
            <Sparkles className="w-3.5 h-3.5" /> Instant Voice Appointment Desk
          </span>
          <h1 className="text-3xl sm:text-4xl font-bold text-slate-900 tracking-tight">
            Find Your Clinic &amp; Talk to Receptionist
          </h1>
          <p className="text-slate-600 mt-2 text-sm sm:text-base">
            Search by clinic name or doctor name, select your clinic, and tap the mic to book in Hindi or English.
          </p>
        </div>

        {/* Always-visible Search Bar */}
        <div className="max-w-2xl mx-auto mb-8">
          <div className="relative">
            <Search className="w-5 h-5 text-slate-400 absolute left-4 top-3.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by clinic name, doctor name, city, or service…"
              className="w-full bg-white border border-slate-200 rounded-2xl pl-12 pr-4 py-3 text-sm shadow-sm focus:outline-none focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400"
            />
          </div>
        </div>

        {isLoading ? (
          <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-12 text-center text-slate-400">
            Loading available clinics…
          </div>
        ) : clinics.length === 0 ? (
          <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-12 text-center text-slate-500">
            No clinics are active right now.
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Step 1: Clinic & Doctor Search Results */}
            <div className="lg:col-span-5">
              <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
                <div className="flex items-center justify-between mb-3">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    1. Select Clinic ({filteredClinics.length})
                  </span>
                  <span className="text-[11px] text-slate-400">Click to connect</span>
                </div>

                <div className="space-y-2.5 max-h-[460px] overflow-y-auto pr-0.5">
                  {filteredClinics.length === 0 ? (
                    <div className="text-center py-8">
                      <p className="text-xs text-slate-500">No clinic or doctor matched "{search}".</p>
                      <button
                        type="button"
                        onClick={() => setSearch('')}
                        className="mt-2 text-xs text-primary-600 hover:underline"
                      >
                        Show all clinics
                      </button>
                    </div>
                  ) : (
                    filteredClinics.map((c) => {
                      const active = selectedClinicId === c.id
                      return (
                        <button
                          key={c.id}
                          type="button"
                          onClick={() => handleClinicChange(c.id)}
                          className={`w-full text-left p-3.5 rounded-xl border transition-all ${
                            active
                              ? 'border-primary-500 bg-primary-50/60 ring-1 ring-primary-500 shadow-sm'
                              : 'border-slate-200 hover:border-slate-300 hover:bg-slate-50/70 bg-white'
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="flex items-start gap-2.5 min-w-0">
                              <div className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
                                active ? 'bg-primary-600 text-white' : 'bg-slate-100 text-slate-500'
                              }`}>
                                <Building2 className="w-4 h-4" />
                              </div>
                              <div className="min-w-0">
                                <div className="font-semibold text-slate-900 text-sm truncate">{c.name}</div>
                                {c.city && <div className="text-xs text-slate-500 mt-0.5">{c.city}</div>}
                              </div>
                            </div>

                            <div className="flex items-center gap-1.5 shrink-0">
                              <span className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${
                                c.voice_ready
                                  ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                  : 'bg-amber-50 text-amber-700 border border-amber-200'
                              }`}>
                                {c.voice_ready ? 'AI Live' : 'Setup'}
                              </span>
                              {active && <CheckCircle2 className="w-4 h-4 text-primary-600" />}
                            </div>
                          </div>

                          {/* Doctors listed on card for instant visibility */}
                          {c.doctors.length > 0 && (
                            <div className="mt-2.5 flex flex-wrap gap-1.5 pl-10">
                              {c.doctors.map((d, idx) => (
                                <span
                                  key={idx}
                                  className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-700"
                                >
                                  <UserRound className="w-3 h-3 text-slate-400" />
                                  {d.name}
                                </span>
                              ))}
                            </div>
                          )}
                        </button>
                      )
                    })
                  )}
                </div>
              </div>
            </div>

            {/* Step 2: Selected Clinic Spotlight + Mic-Only Voice Stage */}
            <div className="lg:col-span-7">
              {selectedClinic && (
                <div className="bg-white rounded-3xl border border-slate-200/80 shadow-lg overflow-hidden">
                  {/* Clinic Spotlight Header */}
                  <div className="bg-gradient-to-r from-primary-600 to-teal-600 text-white p-6">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <span className="text-[11px] uppercase tracking-wider font-semibold text-primary-100">
                          Selected Clinic Receptionist
                        </span>
                        <h2 className="text-xl sm:text-2xl font-bold mt-0.5">{selectedClinic.name}</h2>
                        {selectedClinic.address && (
                          <p className="text-xs sm:text-sm text-primary-50/90 flex items-start gap-1.5 mt-1.5">
                            <MapPin className="w-4 h-4 shrink-0 mt-0.5" />
                            <span>{selectedClinic.address}</span>
                          </p>
                        )}
                      </div>
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/15 backdrop-blur-sm text-xs font-medium">
                        <Clock className="w-3.5 h-3.5" />
                        {formatHoursSummary(selectedClinic.hours)}
                      </span>
                    </div>

                    {(selectedClinic.doctors.length > 0 || selectedClinic.services.length > 0) && (
                      <div className="mt-4 pt-3 border-t border-white/15 flex flex-wrap gap-2">
                        {selectedClinic.doctors.map((d, idx) => (
                          <span key={`doc-${idx}`} className="text-xs px-2.5 py-1 rounded-lg bg-white/15 text-white">
                            {d.name}{d.specialization ? ` · ${d.specialization}` : ''}
                          </span>
                        ))}
                        {selectedClinic.services.map((s, idx) => (
                          <span key={`svc-${idx}`} className="text-xs px-2.5 py-1 rounded-lg bg-black/15 text-primary-50">
                            {s.name}{s.price !== null ? ` ₹${s.price}` : ''}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Mic-Only Voice Stage */}
                  <div className="p-8 sm:p-10 flex flex-col items-center text-center">
                    <p className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                      {isInCall ? `Connected: ${selectedClinic.name}` : `Talk to ${selectedClinic.name}`}
                    </p>
                    <p className="text-xs text-slate-500 mb-6">
                      {isInCall ? 'Speak clearly in Hindi or English' : 'Tap the microphone button below to begin'}
                    </p>

                    <div className="relative flex items-center justify-center my-2">
                      {isInCall && (
                        <span
                          className={`absolute rounded-full transition-transform duration-150 ${
                            callState === 'speaking'
                              ? 'bg-emerald-400/25 animate-ping'
                              : 'bg-primary-400/20'
                          }`}
                          style={{
                            width: `${150 + micLevel * 0.6}px`,
                            height: `${150 + micLevel * 0.6}px`,
                          }}
                        />
                      )}
                      {!isInCall && selectedClinic.voice_ready && (
                        <span className="absolute w-36 h-36 rounded-full bg-primary-100/70 animate-pulse" />
                      )}

                      <button
                        type="button"
                        disabled={!selectedClinic.voice_ready}
                        onClick={startCall}
                        aria-label={isInCall ? 'End voice call' : `Talk to ${selectedClinic.name} receptionist`}
                        className={`relative z-10 w-28 h-28 rounded-full flex items-center justify-center shadow-xl transition-all duration-200 focus:outline-none focus:ring-4 ${
                          !selectedClinic.voice_ready
                            ? 'bg-slate-200 text-slate-400 cursor-not-allowed'
                            : callState === 'speaking'
                            ? 'bg-emerald-600 hover:bg-emerald-700 text-white focus:ring-emerald-200 scale-105'
                            : isInCall
                            ? 'bg-primary-600 hover:bg-primary-700 text-white focus:ring-primary-200'
                            : 'bg-primary-600 hover:bg-primary-700 hover:scale-105 text-white focus:ring-primary-200'
                        }`}
                      >
                        {callState === 'speaking' ? (
                          <Volume2 className="w-11 h-11 animate-pulse" />
                        ) : (
                          <Mic className="w-11 h-11" />
                        )}
                      </button>
                    </div>

                    <div className="mt-6 min-h-[28px] flex items-center justify-center">
                      {!selectedClinic.voice_ready ? (
                        <span className="text-xs px-3 py-1 rounded-full bg-amber-50 text-amber-700 border border-amber-200">
                          AI Receptionist is not published for this clinic yet
                        </span>
                      ) : callState === 'idle' ? (
                        <span className="text-sm font-medium text-slate-600">
                          Start Voice Call
                        </span>
                      ) : callState === 'connecting' ? (
                        <span className="inline-flex items-center gap-1.5 text-xs px-3.5 py-1.5 rounded-full bg-blue-50 text-blue-700 font-medium border border-blue-200 animate-pulse">
                          <Music2 className="w-3.5 h-3.5" />
                          Ringing {selectedClinic.name}…
                        </span>
                      ) : callState === 'speaking' ? (
                        <span className="text-xs px-3.5 py-1.5 rounded-full bg-emerald-50 text-emerald-700 font-semibold border border-emerald-200">
                          Receptionist speaking…
                        </span>
                      ) : (
                        <span className="text-xs px-3.5 py-1.5 rounded-full bg-primary-50 text-primary-700 font-semibold border border-primary-200">
                          Listening… Speak now
                        </span>
                      )}
                    </div>

                    {isInCall && (
                      <div className="mt-6 flex items-center gap-3">
                        <button
                          type="button"
                          onClick={toggleMute}
                          className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium border transition-colors ${
                            isMuted
                              ? 'bg-amber-50 border-amber-300 text-amber-800'
                              : 'bg-slate-50 border-slate-200 text-slate-700 hover:bg-slate-100'
                          }`}
                        >
                          {isMuted ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4 text-emerald-600" />}
                          {isMuted ? 'Unmute' : 'Mute'}
                        </button>

                        <button
                          type="button"
                          onClick={stopCall}
                          className="inline-flex items-center gap-2 px-5 py-2 rounded-xl text-sm font-medium bg-red-600 hover:bg-red-700 text-white shadow-sm transition-colors"
                        >
                          <PhoneOff className="w-4 h-4" /> End Call
                        </button>
                      </div>
                    )}

                    {errorMsg && (
                      <div className="mt-5 w-full p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
                        {errorMsg}
                      </div>
                    )}

                    <p className="mt-8 text-xs text-slate-400">
                      Tip: Use earphones for best voice clarity.
                    </p>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  )
}
