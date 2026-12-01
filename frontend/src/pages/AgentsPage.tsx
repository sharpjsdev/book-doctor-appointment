import { useState, useRef, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import Vapi from '@vapi-ai/web'
import { agentsApi, voiceApi } from '../services/api'
import { useAuth } from '../features/auth/AuthContext'
import { Bot, UploadCloud, FlaskConical, PhoneCall, PhoneOff, Plus, Mic, MicOff, AlertCircle, Music2, Square, Play } from 'lucide-react'
import { CallerTuneMode, getSavedCallerTune, saveCallerTune, startCallerTune, stopCallerTune } from '../utils/callerTune'

type TranscriptLine = { role: 'user' | 'assistant'; text: string }

const VOICE_PRESETS = [
  { label: 'Indian Male — Aarav (Natural Hindi & English)', provider: 'azure', voiceId: 'hi-IN-AaravNeural', gender: 'male' },
  { label: 'Indian Male — Madhur (Hindi & English)', provider: 'azure', voiceId: 'hi-IN-MadhurNeural', gender: 'male' },
  { label: 'Indian Female — Ananya (Natural Hindi & English)', provider: 'azure', voiceId: 'hi-IN-AnanyaNeural', gender: 'female' },
  { label: 'Indian Female — Swara (Hindi & English)', provider: 'azure', voiceId: 'hi-IN-SwaraNeural', gender: 'female' },
  { label: 'Global Male — Adam (ElevenLabs)', provider: '11labs', voiceId: 'pNInz6obpgDQGcFmaJgB', gender: 'male' },
  { label: 'Global Female — Rachel (ElevenLabs)', provider: '11labs', voiceId: '21m00Tcm4TlvDq8ikWAM', gender: 'female' },
  { label: 'Custom Voice ID (ElevenLabs)', provider: '11labs', voiceId: '__custom__', gender: 'auto' },
]

export default function AgentsPage() {
  const { tenant } = useAuth()
  const qc = useQueryClient()
  const [name, setName] = useState('Clinic Hindi Receptionist')
  const [language, setLanguage] = useState('hi')
  const [voicePreset, setVoicePreset] = useState('hi-IN-AaravNeural')
  const [customVoiceId, setCustomVoiceId] = useState('')
  const [voiceGender, setVoiceGender] = useState<'auto' | 'male' | 'female'>('male')
  const [voiceInited, setVoiceInited] = useState(false)
  const [statusMsg, setStatusMsg] = useState('')
  const [activeCallAgentId, setActiveCallAgentId] = useState<string | null>(null)
  const [callState, setCallState] = useState<'idle' | 'connecting' | 'connected' | 'speaking'>('idle')
  const [isMuted, setIsMuted] = useState(false)
  const [micLevel, setMicLevel] = useState(0)
  const [transcripts, setTranscripts] = useState<TranscriptLine[]>([])
  const [tuneMode, setTuneMode] = useState<CallerTuneMode>(() => getSavedCallerTune().mode || 'melody')
  const [tuneUrl, setTuneUrl] = useState<string>(() => getSavedCallerTune().customUrl || '')
  const [previewingTune, setPreviewingTune] = useState(false)
  const vapiRef = useRef<Vapi | null>(null)

  useEffect(() => {
    return () => {
      stopCallerTune()
      vapiRef.current?.stop()
    }
  }, [])

  const { data: agentsRes } = useQuery({
    queryKey: ['agents'],
    queryFn: () => agentsApi.list(),
    enabled: !!tenant,
  })

  useEffect(() => {
    const first = agentsRes?.data?.data?.[0]
    if (first && !voiceInited && first.voice_id) {
      const matched = VOICE_PRESETS.find((p) => p.voiceId === first.voice_id)
      if (matched) {
        setVoicePreset(matched.voiceId)
      } else {
        setVoicePreset('__custom__')
        setCustomVoiceId(first.voice_id)
      }
      if (first.voice_gender === 'male' || first.voice_gender === 'female') {
        setVoiceGender(first.voice_gender)
      }
      setVoiceInited(true)
    }
  }, [agentsRes, voiceInited])

  const createAgent = useMutation({
    mutationFn: () => agentsApi.create({ name, language }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['agents'] })
      setStatusMsg('Agent created as draft')
    },
  })

  const publishAgent = useMutation({
    mutationFn: (id: string) => {
      const preset = VOICE_PRESETS.find((p) => p.voiceId === voicePreset)
      const selectedVoiceId = voicePreset === '__custom__' ? customVoiceId.trim() : voicePreset
      return agentsApi.publish(id, {
        voice_provider: preset?.provider || '11labs',
        ...(selectedVoiceId ? { voice_id: selectedVoiceId } : {}),
        voice_gender: voiceGender,
      })
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['agents'] })
      setStatusMsg('Agent published & synced to Vapi! Ready to test.')
    },
    onError: (err: any) => setStatusMsg(err.response?.data?.detail || 'Publish failed'),
  })

  const testAgent = useMutation({
    mutationFn: (id: string) => agentsApi.test(id),
    onSuccess: (res) => {
      const checks = res.data.data?.checks
      setStatusMsg(
        `Test ${res.data.data?.passed ? 'PASSED' : 'FAILED'} — Services: ${checks?.services_count}, Doctors: ${checks?.doctors_count}`
      )
    },
  })

  const stopBrowserCall = async () => {
    stopCallerTune()
    setPreviewingTune(false)
    try {
      await vapiRef.current?.stop()
    } finally {
      setActiveCallAgentId(null)
      setCallState('idle')
      setIsMuted(false)
      setMicLevel(0)
      setStatusMsg('Browser voice call ended.')
    }
  }

  const toggleTunePreview = () => {
    if (previewingTune) {
      stopCallerTune()
      setPreviewingTune(false)
      return
    }
    if (tuneMode === 'off') return
    setPreviewingTune(true)
    startCallerTune({ mode: tuneMode, customUrl: tuneUrl })
  }

  const toggleMute = () => {
    if (!vapiRef.current) return
    const next = !isMuted
    vapiRef.current.setMuted(next)
    setIsMuted(next)
  }

  const startBrowserCall = async (agentId: string) => {
    if (activeCallAgentId === agentId) {
      await stopBrowserCall()
      return
    }
    setPreviewingTune(false)
    setStatusMsg('')
    setTranscripts([])
    setMicLevel(0)
    setIsMuted(false)
    setActiveCallAgentId(agentId)
    setCallState('connecting')
    setStatusMsg('Connecting & ringing AI Receptionist…')
    startCallerTune({ mode: tuneMode, customUrl: tuneUrl })

    try {
      const res = await voiceApi.createBrowserSession(agentId)
      if (!res.data.success) {
        stopCallerTune()
        setActiveCallAgentId(null)
        setCallState('idle')
        setStatusMsg(res.data.message || 'Browser calling not configured')
        return
      }
      const { public_key, assistant_id } = res.data.data
      if (!assistant_id) {
        stopCallerTune()
        setActiveCallAgentId(null)
        setCallState('idle')
        setStatusMsg('Publish this agent to Vapi first.')
        return
      }

      if (vapiRef.current) {
        await vapiRef.current.stop()
      }

      const vapi = new Vapi(public_key)
      vapiRef.current = vapi

      vapi.on('call-start', () => {
        stopCallerTune()
        setCallState('connected')
        vapi.setMuted(false)
        setStatusMsg('Connected! Speak into your microphone in Hindi or Hinglish (use earphones if speakers echo).')
      })
      vapi.on('speech-start', () => {
        stopCallerTune()
        setCallState('speaking')
      })
      vapi.on('speech-end', () => setCallState('connected'))
      vapi.on('local-volume-level', (vol: number) => {
        setMicLevel(Math.min(100, Math.round(vol * 100)))
      })
      vapi.on('message', (msg: any) => {
        if (msg?.type === 'transcript' && msg?.transcriptType === 'final' && msg?.transcript) {
          const role = msg.role === 'user' ? 'user' : 'assistant'
          setTranscripts((prev) => [...prev.slice(-15), { role, text: msg.transcript }])
        }
      })
      vapi.on('call-end', () => {
        stopCallerTune()
        setActiveCallAgentId(null)
        setCallState('idle')
        setMicLevel(0)
        setStatusMsg('Call ended.')
        qc.invalidateQueries({ queryKey: ['appointments'] })
      })
      vapi.on('error', (err: any) => {
        stopCallerTune()
        setActiveCallAgentId(null)
        setCallState('idle')
        setMicLevel(0)
        const errMsg = err?.error?.message || err?.message || 'Could not connect call'
        setStatusMsg(`Voice error: ${errMsg}`)
      })

      // Disable Krisp clientSideNoiseCancellation which can drop mic audio on local Windows browsers
      await vapi.start(assistant_id, undefined, undefined, undefined, undefined, {
        clientSideNoiseCancellationEnabled: false,
      })
    } catch (err: any) {
      stopCallerTune()
      setActiveCallAgentId(null)
      setCallState('idle')
      setMicLevel(0)
      setStatusMsg(err?.response?.data?.detail || err?.message || 'Failed to start browser session')
    }
  }

  const agents = agentsRes?.data?.data || []

  return (
    <div>
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">AI Receptionist Agent</h1>
        <p className="text-gray-500 text-sm">Configure, test, and publish your Hindi-first Vapi voice receptionist</p>
      </div>

      {statusMsg && (
        <div className="mb-4 p-3 rounded-lg bg-primary-50 border border-primary-200 text-sm text-primary-800">
          {statusMsg}
        </div>
      )}

      <div className="mb-6 p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800 flex items-start gap-2">
        <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
        <span>
          <strong>Tip:</strong> Agar aap Vapi Dashboard (<code className="bg-amber-100 px-1 rounded">dashboard.vapi.ai</code>) mein test karein aur purana City Clinic Draft dikhe, toh top bar mein orange <strong>Draft → Discard Draft</strong> click karein. Browser call ke liye earphones use karne se echo nahi hota.
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
          <h2 className="font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Plus className="w-4 h-4 text-primary-600" /> New AI Agent
          </h2>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              createAgent.mutate()
            }}
            className="space-y-4"
          >
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Agent Name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Primary Language</label>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
              >
                <option value="hi">Hindi / Hinglish (hi)</option>
                <option value="en">English (en)</option>
              </select>
            </div>
            <button
              type="submit"
              disabled={createAgent.isPending}
              className="w-full bg-primary-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-primary-700"
            >
              Create Agent
            </button>
          </form>
        </div>

        <div className="lg:col-span-2 space-y-4">
          {agents.map((ag: any) => {
            const isCalling = activeCallAgentId === ag.id
            return (
              <div key={ag.id} className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
                <div className="flex items-start justify-between mb-4">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-lg bg-primary-50 text-primary-600 flex items-center justify-center">
                      <Bot className="w-5 h-5" />
                    </div>
                    <div>
                      <h3 className="font-semibold text-gray-900">{ag.name}</h3>
                      <p className="text-xs text-gray-500">
                        Provider: {ag.provider} · Language: {ag.language}
                        {ag.provider_assistant_id ? ` · Assistant ID: ${ag.provider_assistant_id}` : ''}
                      </p>
                    </div>
                  </div>
                  <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium capitalize ${
                    ag.status === 'active' ? 'bg-green-100 text-green-700' : 'bg-yellow-100 text-yellow-700'
                  }`}>
                    {ag.status}
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-4 p-3 bg-gray-50 rounded-lg border border-gray-100">
                  <div>
                    <label className="block text-xs font-medium text-gray-600 mb-1">Voice</label>
                    <select
                      value={voicePreset}
                      onChange={(e) => {
                        const val = e.target.value
                        setVoicePreset(val)
                        const found = VOICE_PRESETS.find((p) => p.voiceId === val)
                        if (found) setVoiceGender(found.gender as 'auto' | 'male' | 'female')
                      }}
                      className="w-full border border-gray-200 rounded px-2.5 py-1.5 text-xs bg-white"
                    >
                      {VOICE_PRESETS.map((p) => (
                        <option key={p.voiceId} value={p.voiceId}>{p.label}</option>
                      ))}
                    </select>
                    {voicePreset === '__custom__' && (
                      <input
                        type="text"
                        value={customVoiceId}
                        onChange={(e) => setCustomVoiceId(e.target.value)}
                        placeholder="ElevenLabs Voice ID"
                        className="mt-1.5 w-full border border-gray-200 rounded px-2.5 py-1 text-xs bg-white"
                      />
                    )}
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-gray-600 mb-1">Voice Tone / Grammar</label>
                    <select
                      value={voiceGender}
                      onChange={(e) => setVoiceGender(e.target.value as 'auto' | 'male' | 'female')}
                      className="w-full border border-gray-200 rounded px-2.5 py-1.5 text-xs bg-white"
                    >
                      <option value="auto">Auto-detect from Voice</option>
                      <option value="male">Male tone (Hindi & English)</option>
                      <option value="female">Female tone (Hindi & English)</option>
                    </select>
                  </div>
                  <div className="sm:col-span-2 pt-2 border-t border-gray-200/70">
                    <label className="block text-xs font-medium text-gray-600 mb-1 flex items-center gap-1">
                      <Music2 className="w-3.5 h-3.5 text-primary-600" /> Connecting Caller Tune
                    </label>
                    <div className="flex flex-wrap items-center gap-2">
                      <select
                        value={tuneMode}
                        onChange={(e) => {
                          const next = e.target.value as CallerTuneMode
                          setTuneMode(next)
                          saveCallerTune({ mode: next })
                          if (previewingTune) {
                            stopCallerTune()
                            setPreviewingTune(false)
                          }
                        }}
                        className="border border-gray-200 rounded px-2.5 py-1.5 text-xs bg-white"
                      >
                        <option value="melody">Soft Clinic Melody</option>
                        <option value="ringback">Classic Indian Ringback</option>
                        <option value="off">Off (Silent)</option>
                      </select>
                      <input
                        type="url"
                        value={tuneUrl}
                        onChange={(e) => {
                          setTuneUrl(e.target.value)
                          saveCallerTune({ customUrl: e.target.value })
                        }}
                        placeholder="Optional custom MP3/WAV URL…"
                        className="flex-1 min-w-[180px] border border-gray-200 rounded px-2.5 py-1.5 text-xs bg-white"
                      />
                      <button
                        type="button"
                        disabled={tuneMode === 'off'}
                        onClick={toggleTunePreview}
                        className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded border text-xs font-medium disabled:opacity-40 ${
                          previewingTune
                            ? 'border-red-300 bg-red-50 text-red-700'
                            : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-100'
                        }`}
                      >
                        {previewingTune ? <Square className="w-3 h-3" /> : <Play className="w-3 h-3" />}
                        {previewingTune ? 'Stop' : 'Preview'}
                      </button>
                    </div>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    onClick={() => testAgent.mutate(ag.id)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-200 text-xs font-medium text-gray-700 hover:bg-gray-50"
                  >
                    <FlaskConical className="w-3.5 h-3.5" /> Run Tool Sanity Test
                  </button>
                  <button
                    onClick={() => publishAgent.mutate(ag.id)}
                    disabled={publishAgent.isPending}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary-600 text-white text-xs font-medium hover:bg-primary-700 disabled:opacity-50"
                  >
                    <UploadCloud className="w-3.5 h-3.5" /> {publishAgent.isPending ? 'Publishing…' : 'Publish to Vapi'}
                  </button>
                  <button
                    onClick={() => startBrowserCall(ag.id)}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-white text-xs font-medium ${
                      isCalling ? 'bg-red-600 hover:bg-red-700' : 'bg-green-600 hover:bg-green-700'
                    }`}
                  >
                    {isCalling ? (
                      <>
                        <PhoneOff className="w-3.5 h-3.5" />
                        {callState === 'connecting' ? 'Connecting…' : callState === 'speaking' ? 'AI Speaking (End)' : 'End Call'}
                      </>
                    ) : (
                      <>
                        <PhoneCall className="w-3.5 h-3.5" /> Talk to Assistant
                      </>
                    )}
                  </button>

                  {isCalling && (
                    <button
                      onClick={toggleMute}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-medium ${
                        isMuted ? 'border-red-300 bg-red-50 text-red-700' : 'border-gray-200 bg-white text-gray-700'
                      }`}
                    >
                      {isMuted ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5 text-green-600" />}
                      {isMuted ? 'Unmute Mic' : `Mic Active (${micLevel}%)`}
                    </button>
                  )}
                </div>

                {isCalling && (
                  <div className="mt-4 pt-3 border-t border-gray-100">
                    <div className="flex items-center gap-2 mb-2">
                      <span className="text-xs text-gray-500 w-16">Mic Level</span>
                      <div className="flex-1 h-2 bg-gray-100 rounded-full overflow-hidden">
                        <div
                          className="h-full bg-green-500 transition-all duration-100"
                          style={{ width: `${micLevel}%` }}
                        />
                      </div>
                    </div>
                    {transcripts.length > 0 && (
                      <div className="mt-2 bg-gray-50 rounded-lg p-3 max-h-48 overflow-y-auto space-y-1.5 text-xs">
                        {transcripts.map((t, idx) => (
                          <div key={idx} className={t.role === 'user' ? 'text-right' : 'text-left'}>
                            <span className={`inline-block px-2.5 py-1 rounded-lg ${
                              t.role === 'user' ? 'bg-primary-600 text-white' : 'bg-white border border-gray-200 text-gray-800'
                            }`}>
                              <strong>{t.role === 'user' ? 'You: ' : 'AI: '}</strong>{t.text}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
