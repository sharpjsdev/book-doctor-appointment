/**
 * Browser caller-tune / ringback player for WebRTC call connection phase.
 * Starts synchronously inside the click handler (before async API/WebRTC calls)
 * so browser autoplay policies allow audio, and fades out smoothly once connected.
 */

export type CallerTuneMode = 'melody' | 'ringback' | 'off'

export interface CallerTuneOptions {
  mode?: CallerTuneMode
  customUrl?: string
}

const STORAGE_MODE_KEY = 'caller_tune_mode'
const STORAGE_URL_KEY = 'caller_tune_url'

export function getSavedCallerTune(): CallerTuneOptions {
  try {
    const rawMode = localStorage.getItem(STORAGE_MODE_KEY)
    const mode: CallerTuneMode =
      rawMode === 'ringback' || rawMode === 'off' || rawMode === 'melody'
        ? rawMode
        : 'melody'
    const customUrl = localStorage.getItem(STORAGE_URL_KEY) || undefined
    return { mode, customUrl }
  } catch {
    return { mode: 'melody' }
  }
}

export function saveCallerTune(options: CallerTuneOptions): void {
  try {
    if (options.mode) {
      localStorage.setItem(STORAGE_MODE_KEY, options.mode)
    }
    if (options.customUrl !== undefined) {
      const trimmed = options.customUrl.trim()
      if (trimmed) {
        localStorage.setItem(STORAGE_URL_KEY, trimmed)
      } else {
        localStorage.removeItem(STORAGE_URL_KEY)
      }
    }
  } catch {
    // Ignore storage errors in restricted environments
  }
}

// Active playback state (singleton across components)
let sessionToken = 0
let audioCtx: AudioContext | null = null
let masterGain: GainNode | null = null
let loopTimer: number | null = null
let cleanupTimer: number | null = null
let htmlAudio: HTMLAudioElement | null = null

function clearTimers() {
  if (loopTimer !== null) {
    window.clearInterval(loopTimer)
    loopTimer = null
  }
  if (cleanupTimer !== null) {
    window.clearTimeout(cleanupTimer)
    cleanupTimer = null
  }
}

function createAudioContext(): AudioContext | null {
  const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
  if (!Ctx) return null
  const ctx = new Ctx()
  if (ctx.state === 'suspended') {
    void ctx.resume().catch(() => {})
  }
  return ctx
}

function scheduleMelodyPhrase(ctx: AudioContext, dest: AudioNode) {
  const now = ctx.currentTime
  // Warm pentatonic clinic chime (C5-E5-G5-A5-G5-E5) with soft harmonic pad
  const notes = [
    { freq: 523.25, offset: 0.0, dur: 0.55, peak: 0.22 },
    { freq: 659.25, offset: 0.26, dur: 0.55, peak: 0.2 },
    { freq: 783.99, offset: 0.52, dur: 0.65, peak: 0.22 },
    { freq: 880.0, offset: 0.82, dur: 0.75, peak: 0.24 },
    { freq: 783.99, offset: 1.18, dur: 0.65, peak: 0.18 },
    { freq: 659.25, offset: 1.48, dur: 0.9, peak: 0.18 },
  ]

  // Soft warm background drone chord (C4 + G4)
  for (const padFreq of [261.63, 392.0]) {
    const osc = ctx.createOscillator()
    const gain = ctx.createGain()
    osc.type = 'sine'
    osc.frequency.setValueAtTime(padFreq, now)
    gain.gain.setValueAtTime(0.0001, now)
    gain.gain.linearRampToValueAtTime(0.05, now + 0.25)
    gain.gain.exponentialRampToValueAtTime(0.0001, now + 2.4)
    osc.connect(gain)
    gain.connect(dest)
    osc.start(now)
    osc.stop(now + 2.45)
  }

  for (const n of notes) {
    const t = now + n.offset
    const osc = ctx.createOscillator()
    const overtone = ctx.createOscillator()
    const gain = ctx.createGain()

    osc.type = 'sine'
    osc.frequency.setValueAtTime(n.freq, t)
    overtone.type = 'triangle'
    overtone.frequency.setValueAtTime(n.freq * 2, t)

    const overtoneGain = ctx.createGain()
    overtoneGain.gain.setValueAtTime(0.15, t)

    gain.gain.setValueAtTime(0.0001, t)
    gain.gain.linearRampToValueAtTime(n.peak, t + 0.03)
    gain.gain.exponentialRampToValueAtTime(0.0001, t + n.dur)

    osc.connect(gain)
    overtone.connect(overtoneGain)
    overtoneGain.connect(gain)
    gain.connect(dest)

    osc.start(t)
    overtone.start(t)
    osc.stop(t + n.dur + 0.05)
    overtone.stop(t + n.dur + 0.05)
  }
}

function scheduleRingbackBurst(ctx: AudioContext, dest: AudioNode) {
  const now = ctx.currentTime
  // Standard Indian ringback cadence: 400Hz + 450Hz (0.4s on, 0.2s off, 0.4s on)
  const bursts = [
    { start: 0.0, dur: 0.4 },
    { start: 0.6, dur: 0.4 },
  ]
  for (const b of bursts) {
    const t0 = now + b.start
    const t1 = t0 + b.dur
    const gain = ctx.createGain()
    gain.gain.setValueAtTime(0.0001, t0)
    gain.gain.linearRampToValueAtTime(0.14, t0 + 0.02)
    gain.gain.setValueAtTime(0.14, t1 - 0.02)
    gain.gain.linearRampToValueAtTime(0.0001, t1)
    gain.connect(dest)

    for (const freq of [400, 450]) {
      const osc = ctx.createOscillator()
      osc.type = 'sine'
      osc.frequency.setValueAtTime(freq, t0)
      osc.connect(gain)
      osc.start(t0)
      osc.stop(t1 + 0.02)
    }
  }
}

function startSynthTune(mode: 'melody' | 'ringback', token: number) {
  const ctx = createAudioContext()
  if (!ctx || token !== sessionToken) return

  audioCtx = ctx
  const gain = ctx.createGain()
  gain.gain.setValueAtTime(mode === 'melody' ? 0.55 : 0.45, ctx.currentTime)

  const filter = ctx.createBiquadFilter()
  filter.type = 'lowpass'
  filter.frequency.setValueAtTime(mode === 'melody' ? 1900 : 1200, ctx.currentTime)

  filter.connect(gain)
  gain.connect(ctx.destination)
  masterGain = gain

  if (mode === 'melody') {
    scheduleMelodyPhrase(ctx, filter)
    loopTimer = window.setInterval(() => {
      if (token !== sessionToken || !audioCtx) return
      scheduleMelodyPhrase(audioCtx, filter)
    }, 3100)
  } else {
    scheduleRingbackBurst(ctx, filter)
    loopTimer = window.setInterval(() => {
      if (token !== sessionToken || !audioCtx) return
      scheduleRingbackBurst(audioCtx, filter)
    }, 3000)
  }
}

/**
 * Start playing the connecting caller tune immediately.
 * Safe to call repeatedly; stops any previously active tune first.
 */
export function startCallerTune(options?: CallerTuneOptions): void {
  stopCallerTuneImmediate()

  const saved = getSavedCallerTune()
  const mode: CallerTuneMode = options?.mode ?? saved.mode ?? 'melody'
  const customUrl = options?.customUrl !== undefined ? options.customUrl : saved.customUrl

  if (mode === 'off') return

  const token = ++sessionToken

  if (customUrl && customUrl.trim()) {
    try {
      const audio = new Audio(customUrl.trim())
      audio.loop = true
      audio.volume = 0.45
      htmlAudio = audio

      const fallbackToSynth = () => {
        if (token !== sessionToken) return
        if (htmlAudio === audio) {
          htmlAudio = null
        }
        startSynthTune(mode === 'ringback' ? 'ringback' : 'melody', token)
      }

      audio.addEventListener('error', fallbackToSynth, { once: true })
      const playPromise = audio.play()
      if (playPromise) {
        playPromise.catch(fallbackToSynth)
      }
      return
    } catch {
      // Fallback to built-in Web Audio tune below
    }
  }

  startSynthTune(mode, token)
}

function stopCallerTuneImmediate() {
  sessionToken++
  clearTimers()

  if (htmlAudio) {
    try {
      htmlAudio.pause()
      htmlAudio.currentTime = 0
    } catch {
      // ignore
    }
    htmlAudio = null
  }

  if (audioCtx) {
    const ctxToClose = audioCtx
    audioCtx = null
    masterGain = null
    void ctxToClose.close().catch(() => {})
  }
}

/**
 * Smoothly fade out and stop any playing caller tune (~120ms fade).
 */
export function stopCallerTune(): void {
  sessionToken++
  clearTimers()

  if (htmlAudio) {
    const audio = htmlAudio
    htmlAudio = null
    try {
      audio.pause()
      audio.currentTime = 0
    } catch {
      // ignore
    }
  }

  if (audioCtx && masterGain) {
    const ctx = audioCtx
    const gain = masterGain
    audioCtx = null
    masterGain = null
    try {
      const now = ctx.currentTime
      gain.gain.cancelScheduledValues(now)
      gain.gain.setValueAtTime(Math.max(gain.gain.value, 0.0001), now)
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.12)
      cleanupTimer = window.setTimeout(() => {
        cleanupTimer = null
        void ctx.close().catch(() => {})
      }, 150)
    } catch {
      void ctx.close().catch(() => {})
    }
  } else if (audioCtx) {
    const ctx = audioCtx
    audioCtx = null
    void ctx.close().catch(() => {})
  }
}
