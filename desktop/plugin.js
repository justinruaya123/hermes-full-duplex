import { Button, COMPOSER_AREAS, host, useValue } from '@hermes/plugin-sdk'
import { createElement as h, useEffect, useState } from 'react'

// Terms stay in this renderer. A profile or workspace name never enters the hints.
class Vocabulary {
  scopes = new Map()
  learn(scope, text) {
    const turns = this.scopes.get(scope) ?? []
    const terms = []
    for (const token of text.split(/\s+/)) {
      const word = token.replace(/^[("'“]+|[).,!?"”]+$/g, '')
      if (!/^[A-Za-z][A-Za-z0-9]{2,23}$/.test(word)) continue
      if (/^(Use|The|This|For|With|What|You|Can|Make|Are|And|That|How|Let|Yes|Here|Your|Now|Please|From|When|Will|Have|Was|But|Just|Its|Okay|Try|Start|Stop|Wait|Ang|Mga|Yung)$/i.test(word)) continue
      if (/[A-Z0-9]/.test(word) && !/\d{5}|token|secret|password|apikey/i.test(word)) {
        terms.push(word)
      }
    }
    turns.push(terms.slice(-12))
    this.scopes.delete(scope)
    this.scopes.set(scope, turns.slice(-12))
    if (this.scopes.size > 16) this.clear(this.scopes.keys().next().value)
  }
  get(scope) {
    const scores = new Map()
    for (const [i, terms] of (this.scopes.get(scope) ?? []).entries()) {
      for (const word of new Set(terms)) {
        const key = word.toLowerCase()
        const old = scores.get(key)
        scores.set(key, {word, count: (old?.count ?? 0) + 1, recent: i})
      }
    }
    return [...scores.values()].sort((a,b) => b.count - a.count || b.recent - a.recent)
      .slice(0,12).map(x => x.word)
  }
  clear(scope) { this.scopes.delete(scope) }
}

// Fast local onset only. The MLX worker separately checks speech with Silero.
class Detector {
  constructor(onset=2, scale=1) { this.onset = onset; this.scale = scale }
  loud = 0
  quiet = 0
  frame(level) {
    if (level > this.scale * (this.loud >= this.onset ? 0.012 : 0.022)) {
      this.quiet = 0
      if (++this.loud === this.onset-1) return 'duck'
      if (this.loud === this.onset) return 'start'
    } else if (this.loud < this.onset) {
      const ducked = this.loud === this.onset-1
      this.loud = 0
      if (ducked) return 'resume'
    } else if (this.loud && ++this.quiet >= 22) {
      this.loud = 0
      return 'end'
    }
  }
}

const worklet = `
class Frames extends AudioWorkletProcessor {
  constructor() { super(); this.data = new Int16Array(512); this.n = 0 }
  process(inputs) {
    const mono = inputs[0][0]
    if (mono) for (let i=0;i<mono.length;i++) {
      this.data[this.n++] = Math.max(-32768, Math.min(32767, mono[i] * 32768))
      if (this.n === 512) {
        this.port.postMessage(this.data)
        this.n = 0
      }
    }
    return true
  }
}
registerProcessor('voice-frames', Frames)`

function snapshot() {
  const {profile, focusedSessionId, focusedSessionOwner, cwd, connectionId} = host.state
  const owner = focusedSessionOwner?.get()
  const chat = focusedSessionOwner && !owner ? null : focusedSessionId.get()
  const name = owner?.profile ?? profile.get()
  const connection = owner?.connectionId ?? connectionId?.get()
  const folder = cwd.get()
  const project = folder && !/^\/(?:Users\/[^/]+)?\/?$/.test(folder) ? folder : chat
  const scope = JSON.stringify([connection, name, project])
  return {name, chat, scope, connection, key: JSON.stringify([scope,chat])}
}

function preferences(ctx, profile) {
  return {asr:'hermes', voice:'hermes', hints:true, talker:'', worker:'', ...ctx.storage.get('voice.' + profile, {})}
}

async function inspect(ctx, owner) {
  const routes = await host.profileRoutes(owner.connection || undefined)
  const route = routes.find(r => r.profile === owner.name &&
    (!owner.connection || r.connectionId === owner.connection))
  if (!route || route.mode !== 'local') throw Error('Open a local Hermes profile to use Live voice.')
  const query = params => route.connectionId
    ? host.requestProfile(route, 'model.options', params, 30000, {spawnPriority:'foreground'})
    : host.request('model.options', params)
  let profileModel = !owner.chat
  const params = {explicit_only:true}
  const models = owner.chat ? query({...params,session_id:owner.chat}).catch(error => {
    // A restored tab can outlive the gateway's live session. Only ask its own
    // route for a profile model, and identify that choice before consent.
    const missing = (error?.data?.reason ?? error?.message) === 'not_found'
    if (!route.connectionId || error?.code !== 4001 || !missing || snapshot().key !== owner.key) throw error
    profileModel = true
    return query(params)
  }) : query(params)
  const [status, catalog] = await Promise.all([
    ctx.rest('/status').catch(() => {
      throw Error('Full Duplex backend unavailable. Check that the plugin is enabled in this local profile.')
    }),
    models.catch(error => {
      if (error?.code === 5098 || /5098|version mismatch|code skew|restart|out of date/i.test(error?.message)) {
        throw Error('Hermes needs a gateway restart before it can load the model catalog.')
      }
      if (/timed out|timeout|reconnecting|disconnected/i.test(error?.message)) {
        throw Error('Hermes lost the connection to the model catalog. Retry when this chat reconnects.')
      }
      throw Error('The model catalog is unavailable. Check this chat’s Hermes connection and try again.')
    })
  ])
  if (status.profile !== (route.targetProfile || owner.name)) {
    throw Error('The voice backend belongs to another profile.')
  }
  if (!Array.isArray(status.missing)) {
    throw Error('Restart Hermes Desktop to load the updated Full Duplex backend.')
  }
  const options = new Map()
  for (const p of catalog.providers ?? []) {
    for (const entry of p.models ?? []) {
      const id = typeof entry === 'string' ? entry : entry.id
      if (p.slug && id) options.set(JSON.stringify([p.slug,id]), (p.name || p.slug) + ' · ' + id)
    }
  }
  return {status, options, provider:catalog.provider, model:catalog.model, profileModel}
}

function prepare(info, prefs) {
  const {status, options} = info
  function resolve(selection, role) {
    const available = !selection || options?.has(selection)
    const [provider,model] = available && selection ? JSON.parse(selection) : [info.provider,info.model]
    if (!available || !model || !provider || ['auto','default'].includes(provider)) {
      throw Error('Choose an available ' + role + ' model in Full Duplex settings.')
    }
    return [provider,model]
  }
  const [provider,model] = resolve(prefs.talker,'conversation')
  const [workerProvider,workerModel] = resolve(prefs.worker,'background')
  if (prefs.asr === 'hermes' && status.missing?.includes('stt')) {
    throw Error('Apple MLX is unavailable. Choose Local Whisper and a working voice in Full Duplex settings.')
  }
  if (prefs.voice !== 'mac' && status.missing?.includes('tts')) {
    throw Error('Kokoro is unavailable. Choose macOS system voice in Full Duplex settings.')
  }
  if (prefs.voice === 'mac' && !status.mac) throw Error('macOS speech is unavailable.')
  if (prefs.asr === 'whisper' && !status.whisper) throw Error('Local Whisper base is unavailable.')
  if ((prefs.voice !== 'mac' && !status.tts) || (prefs.asr === 'hermes' && !status.stt)) throw Error('Set up speech in Hermes settings first.')
  if (prefs.asr === 'deepgram' && !status.deepgram) throw Error('Set DEEPGRAM_API_KEY in this Hermes profile.')
  if (status.reenroll) throw Error('Record a new Voice ID for the updated speaker model.')
  if (status.enrolled && (prefs.asr !== 'nemotron' || !status.speaker)) throw Error('Voice ID requires Nemotron and the local speaker model.')
  if (prefs.asr === 'nemotron' && !status.nemotron) throw Error('Nemotron needs the local MLX streaming worker. Check the installation and restart the gateway.')
  if (prefs.asr === 'parakeet' && !status.parakeet) throw Error('Local Parakeet needs the MLX runtime and English checkpoint.')
  const recognition = {hermes:status.stt, whisper:'Local Whisper · English', deepgram:'Deepgram Nova-3', nemotron:'Nemotron streaming · English only', parakeet:'Local Parakeet · English only'}[prefs.asr]
  const hints = prefs.asr === 'deepgram' && prefs.hints
  return {...prefs, enrolled:status.enrolled, provider, model, hints, recognition, tts:prefs.voice === 'mac' ? 'macOS speech' : status.tts,
    workerProvider,workerModel,profileModel:info.profileModel}
}

function speechChoice(info, prefs) {
  try {
    return {offer:prepare(info,prefs)}
  } catch (error) {
    const {missing,whisper,mac} = info.status
    const unavailable = missing.includes('stt') || missing.includes('tts')
    if (unavailable && prefs.asr === 'hermes' && prefs.voice === 'hermes' && whisper && mac) {
      const local = prepare(info,{...prefs,asr:'whisper',voice:'mac'})
      return {error:'Hermes speech is unavailable. Try English Whisper and the macOS voice for this session?',local}
    }
    throw error
  }
}

function encode(frames) {
  const pcm = new Int16Array(frames.length * 512)
  frames.forEach((frame,i) => pcm.set(frame,i*512))
  return new Uint8Array(pcm.buffer).toBase64()
}

class Voice {
  pre = []
  history = []
  revision = 0
  queued = 0
  chain = Promise.resolve()
  constructor(ctx, owner, prefs, vocabulary, show) {
    Object.assign(this, {ctx, owner, prefs, vocabulary})
    this.show = value => { this.phase = value.state; show(value) }
    this.meter = value => show({state:this.phase,level:value,
      caption:this.turn?.caption || (Date.now()<this.hintUntil ? this.hint : undefined)})
    this.meterTick = 0
    this.gated = prefs.asr === 'nemotron'
    this.mlx = prefs.asr === 'hermes' && prefs.recognition === 'mlx_stt'
    this.detector = new Detector(this.mlx || this.gated ? 3 : 2, this.gated && prefs.enrolled ? 0.5 : 1)
  }
  current(revision = this.revision) {
    return !this.stopped && this.revision === revision && snapshot().key === this.owner.key
  }
  post(path, body) {
    if (!this.current()) throw Error('Voice session ended.')
    return this.ctx.rest(path, {method:'POST', body, timeoutMs:40000})
  }
  async listen() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio:{echoCancellation:true, noiseSuppression:true, channelCount:1}
      })
      if (!this.current()) return stream.getTracks().forEach(t=>t.stop())
      this.stream = stream
      stream.getAudioTracks()[0].onended = () => this.stop('Microphone disconnected.')
      const audio = this.audio = new AudioContext({sampleRate:16000})
      const url = URL.createObjectURL(new Blob([worklet], {type:'text/javascript'}))
      try { await audio.audioWorklet.addModule(url) } finally { URL.revokeObjectURL(url) }
      if (!this.current()) return
      await audio.resume()
      if (!this.current()) return
      this.input = audio.createMediaStreamSource(stream)
      this.node = new AudioWorkletNode(audio, 'voice-frames')
      this.node.port.onmessage = event => this.frame(event.data)
      this.input.connect(this.node).connect(audio.destination)
      this.show({state:'Listening'})
      this.notice()
    } catch {
      if (this.current()) this.stop('Check microphone access and audio support in Hermes Desktop.')
    }
  }
  silence() {
    if (this.player) {
      this.player.onended = this.player.onerror = null
      this.player.pause()
      this.player.removeAttribute('src')
      this.player = null
    }
  }
  stop(error) {
    if (this.stopped) return
    this.stopped = true
    this.silence()
    this.input?.disconnect()
    this.node?.port.close()
    this.node?.disconnect()
    this.stream?.getTracks().forEach(t => t.stop())
    this.audio?.close().catch(()=>{})
    this.cancel()
    this.pre = this.history = []
    this.turn = null
    this.show(error ? {error} : {})
  }
  cancel() {
    const here = snapshot()
    if (this.id && here.connection === this.owner.connection && here.name === this.owner.name) {
      this.ctx.rest('/cancel', {method:'POST', body:{id:this.id, sequence:0, audio:''}}).catch(()=>{})
    }
    this.id = null
  }
  frame(frame) {
    if (!this.current()) return this.stop()
    let power = 0
    for (const sample of frame) power += sample * sample
    const level = Math.sqrt(power/frame.length)/32768
    const event = this.detector.frame(level)
    if (this.phase === 'Listening' && this.meterTick++ % 3 === 0) {
      this.meter(Math.min(1,level * 16))
    }
    if (!this.gated && this.player && event === 'duck') this.player.volume = 0.06
    if (!this.gated && event === 'resume') {
      if (this.player) this.player.volume = 1
      else this.notice()
    }
    if (!this.turn) {
      this.pre.push(frame)
      if (this.pre.length > (this.gated ? 10 : 8)) this.pre.shift()
      if (event !== 'start') return
      this.hintUntil = 0
      this.turn = {frames:this.pre, n:0, rev:this.revision, sequence:0}
      if (this.gated) {
        this.turn.candidate = true
        this.turn.echo = (this.player && this.lastSpeech) || this.draft || (Date.now() < this.echoUntil ? this.lastSpeech : '')
        this.candidate = this.turn
      } else this.accept(this.turn)
      this.pre = []
    } else this.turn.frames.push(frame)
    const turn = this.turn
    if (++turn.n > 930) return this.stop('That turn was too long. Try a shorter question.')
    const end = event === 'end'
    if (this.mlx) {
      // Whisper takes complete snapshots. Never queue multiple speculative decodes.
      if (end) {
        this.turn = null
        this.show({state:'Transcribing…',caption:turn.caption})
      } else if (this.queued || this.detector.quiet || turn.n > 400 ||
                 turn.n - (turn.lastPreview || 0) < (this.slowPreview ? 120 : 44)) return
      turn.lastPreview = turn.n
      const audio = turn.frames.slice()
      this.enqueue(turn, async () => {
        if (!this.current(turn.rev) || (!end && this.turn !== turn)) return
        const start = Date.now()
        const request = {rev:turn.rev, sequence:0, preview:!end, source:turn}
        for (let i=0; i<audio.length; i+=40) {
          if (!this.current(turn.rev)) return this.cancel()
          await this.send(request, audio.slice(i,i+40), i+40>=audio.length)
        }
        if (!end) this.slowPreview = Date.now()-start > 2000
      })
      return
    }
    // Hermes only transcribes completed turns. Batch its PCM to avoid filling
    // the send queue while a previous local transcription is finishing.
    const batch = this.prefs.asr === 'hermes' ? 40 : this.prefs.asr === 'nemotron' ? 10 : 5
    if (turn.frames.length < batch && !end) return
    const frames = turn.frames.splice(0)
    if (end) {
      this.turn = null
      if (!turn.candidate) this.show({state:'Transcribing…',caption:turn.caption})
    }
    this.enqueue(turn,()=>this.send(turn,frames,end))
  }
  accept(turn) {
    if (this.draft) this.interrupted = this.draft
    this.draft = null
    this.silence()
    turn.rev = ++this.revision
    turn.candidate = false
    this.show({state:this.gated && !this.turn ? 'Transcribing…' : 'Listening'})
  }
  matchesPlayback(turn, text) {
    const clean = s => s.toLowerCase().replace(/[^a-z0-9 ]/g,'').replace(/ +/g,' ').trim()
    const phrase = clean(text)
    return !!turn.echo && (!phrase || clean(turn.echo).includes(phrase))
  }
  enqueue(turn,run) {
    if (++this.queued > 24) return this.stop('Recognition fell behind. Try again.')
    this.chain = this.chain.then(run).catch(() => {
      this.cancel()
      if (this.current(turn.rev)) this.stop('Recognition failed. Check your speech provider.')
    }).finally(() => { this.queued-- })
  }
  async send(turn, frames, end) {
    if (!this.current()) return
    if (turn.sequence === 0) {
      if (!this.current(turn.rev)) return
      const terms = this.prefs.hints ? this.vocabulary.get(this.owner.scope) : []
      // Retry only an explicitly refused start. Never replay an audio packet.
      for (let attempt = 0; ; attempt++) {
        if (!this.current(turn.rev)) return
        try {
          const {id} = await this.post('/start', {asr:this.prefs.asr, terms})
          turn.id = this.id = id
          break
        } catch (error) {
          if (attempt >= 10 || !error?.message?.includes('Finish the active voice turn first.')) throw error
          await new Promise(resolve=>setTimeout(resolve, Math.min(250 * 2 ** attempt, 2000)))
        }
      }
      if (!this.current()) return this.cancel()
    }
    if (!turn.id || turn.id !== this.id) return
    const data = await this.post('/chunk', {id:this.id, sequence:turn.sequence++, audio:encode(frames), end})
    if (end) this.id = null
    if (turn.candidate) {
      if (this.candidate !== turn || !this.current(turn.rev)) return
      const words = (end ? data.text : data.partial)?.trim()
      const echo = words && (this.matchesPlayback(turn, words) ||
        (turn.echo && /^(?:mhm|mm[- ]?hmm|uh[- ]?huh)[.!]?$/i.test(words)))
      const clearWords = words && (end || !turn.echo || words.split(/\s+/).length >= 2)
      if (!echo && (data.verified || clearWords)) {
        this.accept(turn)
      } else {
        if (end && !turn.echo && this.phase === 'Listening' && turn.n >= 45 && this.prefs.enrolled) {
          this.hint = 'Couldn’t confirm your voice. Try again.'
          this.hintUntil = Date.now()+2600
          this.show({state:'Listening',caption:this.hint})
        }
        if (end) this.notice()
        return
      }
    }
    if (!end) {
      if (data.partial && this.current(turn.rev)) {
        turn.caption = data.partial
        this.show({state:this.phase,caption:turn.caption})
      }
      return
    }
    if (!this.current(turn.rev)) return
    if (turn.preview) {
      const caption = data.text?.trim()
      if (caption && (this.turn === turn.source || this.phase === 'Transcribing…')) {
        turn.source.caption = caption
        this.show({state:this.phase,caption})
      }
      return
    }
    if (!data.text?.trim()) { this.show({state:'Listening'}); this.notice(); return }
    this.answer(data.text.trim(), turn.rev)
  }
  async answer(text, revision) {
    if (!this.current(revision)) return
    const {provider,model} = this.prefs
    const interrupted = this.interrupted
    this.interrupted = null
    if (/^(?:please )?stop (?:talking|speaking)[.!?]*$/i.test(text)) {
      this.holdNotices = true
      this.silence()
      this.show({state:'Listening'})
      return
    }
    const goal = taskFrom(text)
    if (goal && this.work) {
      const ok = this.work.propose(this.owner,goal,this.prefs)
      this.show({state:'Listening'})
      if (!ok) this.show({state:'Listening',caption:'Finish or dismiss the current task first.'})
      return
    }
    this.holdNotices = false
    this.show({state:'Replying…',caption:text})
    const job = this.work?.active()
    this.history = [...this.history.slice(-6), {role:'user',content:text}]
    if (this.prefs.asr !== 'deepgram' || this.prefs.hints) this.vocabulary.learn(this.owner.scope, text)
    const task = job && job.state!=='proposal' ?
      {state:job.state, finding:job.finding || '', result:(job.result || '').slice(0,1500)} : null
    try {
      const reply = await this.post('/reply', {provider,model,messages:this.history,task,interrupted})
      if (!this.current(revision)) return
      await this.speak(reply.text, revision, this.pendingNotice())
    } catch {
      if (this.current(revision)) this.stop('The conversation model did not answer. Check Full Duplex settings.')
    }
  }
  pendingNotice() {
    if (this.holdNotices) return null
    const job = this.work?.active()
    return job?.state === 'completed' && !job.announced ? job : null
  }
  notice() {
    if (!this.current() || !this.stream || this.turn || this.detector.loud ||
        this.player || this.phase !== 'Listening') return
    const job = this.pendingNotice()
    if (job) this.speak('', this.revision, job)
  }
  async speak(text, revision, notice=null) {
    this.draft = text || null
    this.show({state:'Preparing audio',caption:text})
    try {
      const message = {role:'assistant',content:text}
      const prefix = 'Your background task is complete. '
      if (prefix.length + text.length > 4000) notice = null
      const content = notice ? (prefix + text).trim() : text
      let player = this.prefs.voice === 'mac' && localPlayer(content)
      if (!player) {
        const result = await this.post('/speak', {...message,content,voice:this.prefs.voice || 'hermes'})
        if (!this.current(revision)) return
        player = new Audio(result.audio)
      }
      this.player = player
      this.lastSpeech = content
      player.onended = () => {
        if (!this.current(revision)) return
        this.draft = null
        this.echoUntil = Date.now()+800
        if (notice) notice.announced = true
        if (text) {
          if (this.prefs.asr !== 'deepgram' || this.prefs.hints) this.vocabulary.learn(this.owner.scope, text)
          this.history.push(message)
        }
        this.player = null
        this.show({state:'Listening'})
        this.notice()
      }
      player.onerror = () => { if (this.current(revision)) this.stop('Playback failed. Check the selected voice.') }
      this.show({state:'Speaking', caption:content})
      await player.play()
    } catch {
      if (this.current(revision)) this.stop('Playback failed. Check the selected voice.')
    }
  }
}

// Use only a local system voice. Never cancel an existing speech queue.
function localPlayer(content) {
  const synth = globalThis.speechSynthesis
  if (!synth || synth.speaking || synth.pending || !globalThis.SpeechSynthesisUtterance) return
  const voices = synth.getVoices().filter(v=>v.localService && /^en[-_]/i.test(v.lang))
  const voice = voices.find(v=>v.default) || voices.find(v=>v.lang==='en-US') || voices[0]
  if (!voice) return
  const utterance = new SpeechSynthesisUtterance(content)
  utterance.voice = voice
  utterance.lang = voice.lang
  return {
    set volume(value) { if (value < 1) synth.pause?.(); else synth.resume?.() },
    play() {
      utterance.onend = ()=>this.onended?.()
      utterance.onerror = ()=>this.onerror?.()
      synth.speak(utterance)
    },
    pause() {
      utterance.onend = utterance.onerror = null
      synth.cancel()
      if (synth.paused) synth.resume()
    },
    removeAttribute() {}
  }
}

function taskFrom(text) {
  const match = text.trim().match(/^(?:please\s+)?(?:work\s+|run(?: this)?\s+)?in (?:the )?background[,:.\s-]+(.+)$/i)
  return match?.[1].trim() || null
}

const working = job => ['starting','running','stopping','disconnected'].includes(job?.state)

// A background handle outlives microphone permission. Poll only its owning chat.
function background(ctx, app) {
  const byChat = new Map()
  let timer
  let disposed = false
  const active = () => byChat.get(snapshot().key)
  function refresh() {
    if (disposed) return
    clearTimeout(timer)
    app.show({...app.state})
    const job = active()
    if (working(job) && !job.busy && job.state !== 'disconnected') {
      timer = setTimeout(() => update(job,'/progress'), 750)
    }
    app.voice?.notice()
  }
  async function update(job, path) {
    if (!job || disposed || active() !== job) return
    // Cancellation may overtake a poll. Its late state must never undo the stop.
    if (job.busy && !(path === '/stop-work' && job.busy === '/progress')) return
    if (path === '/work' && job.state !== 'proposal') return
    job.busy = path
    const revision = job.revision = (job.revision || 0) + 1
    const {chat,nonce,model,provider,goal} = job
    const body = path === '/work' ? {chat,nonce,goal,model,provider,confirmed:true} : {chat,nonce}
    if (path === '/work') job.state = 'starting'
    if (path === '/stop-work') job.state = 'stopping'
    refresh()
    try {
      const result = await ctx.rest(path, {method:'POST',body,timeoutMs:45000})
      if (job.revision !== revision) return
      if (job.id && job.id !== result.id) throw Error('Task changed')
      Object.assign(job,result)
    } catch {
      if (job.revision === revision) job.state = 'disconnected'
    } finally {
      if (job.revision === revision) {
        job.busy = null
        refresh()
      }
    }
  }
  return {
    active, refresh, update,
    propose(owner, goal, prefs) {
      if (owner.key !== snapshot().key || active()) return false
      if (byChat.size >= 32) return false
      byChat.set(owner.key,{goal,chat:owner.chat,nonce:crypto.randomUUID(),state:'proposal',
        provider:prefs.workerProvider,model:prefs.workerModel})
      refresh()
      return true
    },
    dismiss(job) {
      if (active() === job && !working(job)) byChat.delete(snapshot().key)
      refresh()
    },
    dispose() { disposed=true; clearTimeout(timer); byChat.clear() }
  }
}

function WorkStrip({app}) {
  useVoice(app)
  const task = app.work.active()
  if (!task) return null
  const {state,goal,result,finding,model} = task
  const label = {
    proposal: 'Run in the background with ' + model + '?',
    starting:'Starting task…', running: finding || 'Working in the background',
    completed:'Task complete', cancelled:'Task cancelled', stopping:'Stopping task…',
    failed:'Task failed', lost:'Task unavailable', disconnected:'Cannot check task status'
  }[state]
  const button = (name, path) => h(Button,{size:'sm',variant:'ghost',
    onClick:()=>path ? app.work.update(task,path) : app.work.dismiss(task)},name)
  return h('div',{style:{padding:'6px 12px',fontSize:13}},
    h('div',{style:{display:'flex',gap:6,alignItems:'center'}},
      h('span',{role:'status',style:{flex:1}},label),
      state==='proposal' && button('Run','/work'),
      state==='running' && button('Cancel task','/stop-work'),
      state==='disconnected' && button('Check again','/progress'),
      !working(task) && button(state==='proposal'?'Cancel':'Dismiss')),
    state==='proposal' && h('div',{style:{maxHeight:120,overflow:'auto'}},goal),
    result && h('details',null,h('summary',{style:{cursor:'pointer'}},'View result'),
      h('div',{style:{whiteSpace:'pre-wrap',maxHeight:190,overflow:'auto'}},result)))
}

const prompts = [
  'My voice should sound clear at this distance.',
  'The morning light comes through the window.',
  'Please make the next answer a little shorter.',
  'Hermes, what time does the meeting begin?'
]

function VoiceID({ctx, app, status, changed}) {
  const [samples,setSamples] = useState([])
  const [enrolled,setEnrolled] = useState(status.enrolled && !status.reenroll)
  const [phase,setPhase] = useState('')
  const [error,setError] = useState('')
  const [capture] = useState(()=>({key:snapshot().key}))
  useEffect(()=>{ capture.closed=false; return ()=>{ capture.closed=true; capture.cancel?.() } },[capture])
  const step = samples.length
  async function record() {
    if (phase) return
    app.stop()
    const valid = () => !capture.closed && capture.key === snapshot().key
    if (!valid()) return setError('Reopen Full Duplex in the original local profile.')
    setError('')
    setPhase('Opening microphone…')
    let stream, audio, node, timer
    function release() {
      clearTimeout(timer)
      node?.port.close()
      node?.disconnect()
      stream?.getTracks().forEach(t=>t.stop())
      audio?.close().catch(()=>{})
      capture.cancel = null
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({audio:{
        channelCount:1, echoCancellation:true, noiseSuppression:true}})
      if (!valid()) return
      audio = new AudioContext({sampleRate:16000})
      const url = URL.createObjectURL(new Blob([worklet],{type:'text/javascript'}))
      try { await audio.audioWorklet.addModule(url) } finally { URL.revokeObjectURL(url) }
      await audio.resume()
      if (!valid()) return
      node = new AudioWorkletNode(audio,'voice-frames')
      const frames = []
      const clip = await new Promise((resolve,reject)=>{
        capture.cancel = ()=>reject(Error('Cancelled'))
        timer = setTimeout(()=>reject(Error('Timeout')),7500)
        stream.getAudioTracks()[0].onended = capture.cancel
        node.port.onmessage = ({data})=>{
          frames.push(data)
          if (frames.length===140) resolve(encode(frames))
        }
        audio.createMediaStreamSource(stream).connect(node).connect(audio.destination)
        setPhase('Listening…')
      })
      release()
      if (!valid()) return
      const next = [...samples,clip]
      if (next.length < prompts.length) return setSamples(next)
      setPhase('Checking your voice…')
      const result = await ctx.rest('/voice-id',{method:'POST',timeoutMs:45000,
        body:{profile:status.profile,samples:next}})
      if (valid()) {
        setEnrolled(result.enrolled)
        changed(result.enrolled)
        setSamples([])
      }
    } catch (e) {
      if (valid()) {
        setSamples([])
        if (e.message !== 'Cancelled') setError(!stream ?
          'Check microphone access.' : 'Couldn’t verify your voice. Try again in a quiet room.')
      }
    } finally {
      if (capture.cancel || stream?.active) release()
      if (valid()) setPhase('')
    }
  }
  async function forget() {
    app.stop()
    setPhase('Deleting…')
    try {
      await ctx.rest('/voice-id/delete',{method:'POST',body:{profile:status.profile}})
      if (!capture.closed) {setEnrolled(false);changed(false);setError('')}
    } catch { setError('Couldn’t delete Voice ID. Check the local connection.') }
    finally { if (!capture.closed) setPhase('') }
  }
  const button = (label,onClick,disabled=false)=>h(Button,{variant:'outline',size:'sm',onClick,disabled},label)
  return h('section',{style:{display:'grid',gap:8}},
    h('strong',null,enrolled?'Voice ID · On':'Voice ID'),
    h('span',null,enrolled?'Nemotron checks your voice before interrupting.':
      'Read four phrases in a quiet room. Only your voiceprint is saved on this Mac, for this profile.'),
    !enrolled && h('span',null,(step===3?'Check':(step+1)+' of 3')+' · “'+prompts[step]+'”'),
    h('div',{style:{display:'flex',gap:8}},
      enrolled ? button(phase||'Delete Voice ID',forget,!!phase) :
        button(phase||(step===3?'Verify voice':'Record phrase'),record,!!phase),
      (phase==='Listening…'||(step>0 && !phase)) && button('Cancel',()=>{
        capture.cancel?.()
        setSamples([])
      })),
    status.reenroll && !phase && !step && button('Delete previous Voice ID',forget),
    error && h('span',{role:'alert'},error))
}

function Settings({ctx, app}) {
  const profile = useValue(host.state.profile)
  const chat = useValue(host.state.focusedSessionId)
  const connection = useValue(host.state.connectionId)
  const [prefs, setPrefs] = useState(() => preferences(ctx,profile))
  const [info, setInfo] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let alive = true
    setInfo(null)
    setError('')
    setPrefs(preferences(ctx,profile))
    inspect(ctx,snapshot()).then(result => { if (alive) setInfo(result) })
      .catch(e => { if (alive) setError(e.message) })
    return () => { alive = false }
  },[profile,chat,connection])
  function save(key, value) {
    app.stop()
    const next = {...prefs,[key]:value}
    ctx.storage.set('voice.' + profile,next)
    setPrefs(next)
  }
  function select(title,key,options) {
    return h('label',{style:{display:'grid',gap:6}},title,
      h('select',{value:prefs[key], onChange:e=>save(key,e.target.value),
        style:{border:'1px solid var(--ui-border, currentColor)',color:'inherit',
          background:'transparent',padding:8,borderRadius:8,width:'100%'}},
        options.map(([value,label])=>h('option',{key:value,value},label))))
  }
  const inherited = info?.profileModel ? 'Use profile model' : 'Use chat model'
  const models = [['', inherited + (info?.model ? ' · ' + info.model : '')], ...(info?.options ?? [])]
  let warning = error
  if (info) try { prepare(info,prefs) } catch (e) { warning = e.message }
  return h('section',{style:{display:'grid',gap:18,maxWidth:520,padding:16,fontSize:14}},
    select('Conversation model','talker',models),
    select('Background agent','worker',models),
    select('Recognition','asr',[
      ['hermes','Hermes' + (info?.status.stt ? ' · ' + info.status.stt : '')],
      ['whisper','Local Whisper · English'],
      ['deepgram','Deepgram Nova-3 · English and Tagalog'],
      ['nemotron','Nemotron streaming · English only'],
      ['parakeet','Local Parakeet · English only']]),
    prefs.asr === 'deepgram' && h('label',null,h('input',{type:'checkbox',
      checked:prefs.hints,onChange:e=>save('hints',e.target.checked)}),
      ' Send up to 12 recent project terms to Deepgram'),
    select('Playback','voice',[
      ['hermes','Hermes' + (info?.status.tts ? ' · ' + info.status.tts : '')],
      ['mac','macOS system voice']]),
    warning && h('p',{role:'alert'},warning),
    info && (info.status.enrolled || (prefs.asr === 'nemotron' && info.status.speaker)) &&
      h(VoiceID,{ctx,app,status:info.status,key:connection+':'+profile+':'+chat,
        changed:enrolled=>setInfo(old=>old && ({...old,status:{...old.status,enrolled,reenroll:false}}))}),
    h('div',null,h(Button,{variant:'outline',size:'sm',onClick:()=>app.vocabulary.clear(snapshot().scope)},
      'Clear project terms')))
}

function useVoice(app) {
  const [state,set] = useState(app.state)
  useEffect(()=>{app.listeners.add(set); set(app.state); return ()=>{app.listeners.delete(set)}},[app])
  return state
}

function Controls({app}) {
  const state = useVoice(app)
  const active = Boolean(state.state || state.checking)
  const title = active ? 'End Live voice' : 'Live voice'
  return h('button',{type:'button','aria-label':title,'aria-pressed':active,title,
    onClick:()=>active ? app.stop() : app.check(),
    style:{display:'inline-flex',alignItems:'center',justifyContent:'center',gap:4,
      padding:active?0:'0 9px',minWidth:30,height:30,borderRadius:15,flexShrink:0,
      font:'inherit',fontSize:13,fontWeight:500,whiteSpace:'nowrap',
      border:'none',cursor:'pointer',background:active?'var(--ui-text, #666)':'var(--ui-bg-secondary, rgba(128,128,128,.12))',
      color:active?'var(--ui-bg, white)':'inherit'}},
    h('svg',{width:18,height:18,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',
      strokeWidth:2,strokeLinecap:'round','aria-hidden':true},
      h('path',{d:active?'M6 6H18V18H6Z':'M3 10v4m4.5-8v12M12 3v18m4.5-13v8M21 10v4'})),active?null:'Live')
}

function Strip({app}) {
  const {error, state, caption, checking, local, level=0} = useVoice(app)
  if (!error && !state && !checking) return null
  return h('div',{style:{display:'flex',alignItems:'center',gap:10,padding:'8px 12px',fontSize:13}},
    state==='Listening' && h('span',{'aria-hidden':true,style:{display:'flex',alignItems:'center',height:18,gap:2}},
      [6,14,10,16,7].map((height,i)=>h('i',{key:i,style:{width:2,borderRadius:2,
        background:'currentColor',height:3+height*level,transition:'height 80ms'}}))),
    h('span',{role:error?'alert':'status',style:{flex:1,overflowWrap:'anywhere'}},
      error || caption || state || 'Connecting…'),
    local && h(Button,{size:'sm',onClick:()=>app.useLocal()},'Use once'),
    error && h(Button,{size:'sm',variant:'ghost',onClick:()=>app.stop()},'Dismiss'))
}

function session(ctx) {
  const app = {
    state:{}, vocabulary:new Vocabulary(), listeners:new Set(),
    show(value) {
      app.state = value
      for (const listener of app.listeners) listener(value)
    },
    stop() {
      app.owner = null
      app.voice?.stop()
      app.voice = null
      app.show({})
    },
    async check() {
      app.stop()
      const owner = app.owner = snapshot()
      if (!owner.chat) return app.show({error:'Open a chat to start Live voice.'})
      app.show({checking:true})
      try {
        const info = await inspect(ctx,owner)
        if (owner === app.owner && owner.key === snapshot().key) {
          const choice = speechChoice(info,preferences(ctx,owner.name))
          if (choice.offer) app.begin(choice.offer)
          else app.show(choice)
        }
      } catch (e) {
        if (owner === app.owner) app.show({error:e.message})
      }
    },
    useLocal() {
      if (!app.state.local || snapshot().key !== app.owner?.key) return app.stop()
      app.begin(app.state.local)
    },
    begin(offer) {
      if (!offer || snapshot().key !== app.owner?.key) return app.stop()
      const voice = app.voice = new Voice(ctx,app.owner,offer,app.vocabulary,value=>app.show(value))
      app.show({state:'Connecting microphone…'})
      voice.work = app.work
      voice.listen()
    }
  }
  app.work = background(ctx,app)
  return app
}

export default {
  id:'hermes-full-duplex', name:'Full Duplex',
  register(ctx) {
    const app = session(ctx)
    const changed = () => {
      if (app.owner && snapshot().key !== app.owner.key) app.stop()
      app.work.refresh()
    }
    const atoms = [host.state.profile,host.state.focusedSessionId,host.state.cwd,
      host.state.focusedSessionOwner,host.state.connectionId]
    const off = atoms.filter(Boolean).map(atom=>atom.subscribe(changed))
    ctx.onDispose(()=>{ app.work.dispose(); app.stop(); off.forEach(fn=>fn()) })
    ctx.register({id:'voice',area:COMPOSER_AREAS.actions,render:()=>h(Controls,{app})})
    ctx.register({id:'work',area:COMPOSER_AREAS.top,render:()=>h(WorkStrip,{app})})
    ctx.register({id:'speech',area:COMPOSER_AREAS.top,render:()=>h(Strip,{app})})
    ctx.registerSettingsPage({id:'settings',title:'Full Duplex',render:()=>h(Settings,{ctx,app})})
  }
}
