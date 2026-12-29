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

// One 32 ms frame. Quiet playback on the first likely overlap, qualify it on the next.
class Detector {
  loud = 0
  quiet = 0
  frame(level) {
    if (level > 0.022) {
      this.quiet = 0
      if (++this.loud === 1) return 'duck'
      if (this.loud === 2) return 'start'
    } else if (this.loud === 1) {
      this.loud = 0
      return 'resume'
    } else if (this.loud && ++this.quiet >= 15) {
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
  const {profile, focusedSessionId, cwd, connectionId} = host.state
  const chat = focusedSessionId.get()
  const name = profile.get()
  const folder = cwd.get()
  const project = folder && !/^\/(?:Users\/[^/]+)?\/?$/.test(folder) ? folder : chat
  const scope = JSON.stringify([connectionId?.get(), name, project])
  return {name, chat, scope, connection:connectionId?.get(), key: JSON.stringify([scope,chat])}
}

function preferences(ctx, profile) {
  return {asr:'hermes', hints:true, talker:'', ...ctx.storage.get('voice.' + profile, {})}
}

async function inspect(ctx, owner) {
  const routes = await host.profileRoutes()
  const route = routes.find(r => r.profile === owner.name &&
    (!owner.connection || r.connectionId === owner.connection))
  if (!route || route.mode !== 'local') throw Error('Open a local Hermes profile to use Live voice.')
  const [status, catalog] = await Promise.all([
    ctx.rest('/status'),
    host.request('model.options', owner.chat ? {session_id:owner.chat} : {})
  ]).catch(() => { throw Error('Check the Full Duplex backend and the Hermes model catalog.') })
  if (status.profile !== route.targetProfile && status.profile !== owner.name) {
    throw Error('The voice backend belongs to another profile.')
  }
  const options = new Map()
  for (const p of catalog.providers ?? []) {
    for (const entry of p.models ?? []) {
      const id = typeof entry === 'string' ? entry : entry.id
      if (p.slug && id) options.set(JSON.stringify([p.slug,id]), (p.name || p.slug) + ' · ' + id)
    }
  }
  return {status, options, provider:catalog.provider, model:catalog.model}
}

function prepare(info, prefs) {
  const {status, options} = info
  const [provider, model] = prefs.talker ? JSON.parse(prefs.talker) : [info.provider, info.model]
  if (!model || !provider || ['auto','default'].includes(provider) || (prefs.talker && !options.has(prefs.talker))) {
    throw Error('Choose an available conversation model in Full Duplex settings.')
  }
  if (!status.tts || (prefs.asr === 'hermes' && !status.stt)) throw Error('Set up speech in Hermes settings first.')
  if (prefs.asr === 'deepgram' && !status.deepgram) throw Error('Set DEEPGRAM_API_KEY in this Hermes profile.')
  if (prefs.asr === 'parakeet' && !status.parakeet) throw Error('Local Parakeet needs the MLX runtime and English checkpoint.')
  const recognition = {hermes:status.stt, deepgram:'Deepgram Nova-3', parakeet:'Local Parakeet · English only'}[prefs.asr]
  const hints = prefs.asr === 'deepgram' && prefs.hints
  return {...prefs, provider, model, hints, recognition, tts:status.tts}
}

function encode(frames) {
  const pcm = new Int16Array(frames.length * 512)
  frames.forEach((frame,i) => pcm.set(frame,i*512))
  return new Uint8Array(pcm.buffer).toBase64()
}

class Voice {
  detector = new Detector()
  pre = []
  history = []
  revision = 0
  queued = 0
  chain = Promise.resolve()
  constructor(ctx, owner, prefs, vocabulary, show) {
    Object.assign(this, {ctx, owner, prefs, vocabulary, show})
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
    if (this.id && snapshot().key === this.owner.key) {
      this.ctx.rest('/cancel', {method:'POST', body:{id:this.id, sequence:0, audio:''}}).catch(()=>{})
    }
    this.id = null
  }
  frame(frame) {
    if (!this.current()) return this.stop()
    let power = 0
    for (const sample of frame) power += sample * sample
    const event = this.detector.frame(Math.sqrt(power/frame.length)/32768)
    if (this.player && event === 'duck') this.player.volume = 0.06
    if (this.player && event === 'resume') this.player.volume = 1
    if (!this.turn) {
      this.pre.push(frame)
      if (this.pre.length > 8) this.pre.shift()
      if (event !== 'start') return
      this.silence()
      this.show({state:'Listening'})
      this.turn = {frames:this.pre, n:0, rev:++this.revision, sequence:0}
      this.pre = []
    } else this.turn.frames.push(frame)
    const turn = this.turn
    if (++turn.n > 930) return this.stop('That turn was too long. Try a shorter question.')
    const end = event === 'end'
    if (turn.frames.length < 5 && !end) return
    const frames = turn.frames.splice(0)
    if (end) {
      this.turn = null
      this.show({state:'Thinking'})
    }
    if (++this.queued > 24) return this.stop('Recognition fell behind. Try again.')
    this.chain = this.chain.then(() => this.send(turn, frames, end)).catch(() => {
      if (this.current(turn.rev)) this.stop('Recognition failed. Check your speech provider.')
    }).finally(() => { this.queued-- })
  }
  async send(turn, frames, end) {
    if (!this.current()) return
    if (turn.sequence === 0) {
      if (!this.current(turn.rev)) return
      const terms = this.prefs.hints ? this.vocabulary.get(this.owner.scope) : []
      const {id} = await this.post('/start', {asr:this.prefs.asr, terms})
      turn.id = this.id = id
      if (!this.current()) return this.cancel()
    }
    if (!turn.id || turn.id !== this.id) return
    const data = await this.post('/chunk', {id:this.id, sequence:turn.sequence++, audio:encode(frames), end})
    if (!end) return
    this.id = null
    if (!this.current(turn.rev)) return
    if (!data.text?.trim()) return this.show({state:'Listening'})
    this.answer(data.text.trim(), turn.rev)
  }
  async answer(text, revision) {
    const {provider,model} = this.prefs
    this.history = [...this.history.slice(-6), {role:'user',content:text}]
    if (this.prefs.asr !== 'deepgram' || this.prefs.hints) this.vocabulary.learn(this.owner.scope, text)
    let error = 'The conversation model did not answer. Check Full Duplex settings.'
    try {
      const reply = await this.post('/reply', {provider,model,messages:this.history})
      if (!this.current(revision)) return
      const message = {role:'assistant',content:reply.text}
      error = 'Playback failed. Check your Hermes voice settings.'
      const result = await this.post('/speak', message)
      if (!this.current(revision)) return
      const player = this.player = new Audio(result.audio)
      player.onended = () => {
        if (!this.current(revision)) return
        if (this.prefs.asr !== 'deepgram' || this.prefs.hints) this.vocabulary.learn(this.owner.scope, reply.text)
        this.history.push(message)
        this.player = null
        this.show({state:'Listening'})
      }
      player.onerror = () => { if (this.current(revision)) this.stop(error) }
      this.show({state:'Speaking', caption:reply.text})
      await player.play()
    } catch {
      if (this.current(revision)) this.stop(error)
    }
  }
}

function Settings({ctx, app}) {
  const profile = useValue(host.state.profile)
  const chat = useValue(host.state.focusedSessionId)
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
  },[profile,chat])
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
  let warning = error
  if (info) try { prepare(info,prefs) } catch (e) { warning = e.message }
  return h('section',{style:{display:'grid',gap:18,maxWidth:520,padding:16,fontSize:14}},
    select('Conversation model','talker',[
      ['', 'Use chat model' + (info?.model ? ' · ' + info.model : '')], ...(info?.options ?? [])]),
    select('Recognition','asr',[
      ['hermes','Hermes' + (info?.status.stt ? ' · ' + info.status.stt : '')],
      ['deepgram','Deepgram Nova-3 · English and Tagalog'],
      ['parakeet','Local Parakeet · English only']]),
    prefs.asr === 'deepgram' && h('label',null,h('input',{type:'checkbox',
      checked:prefs.hints,onChange:e=>save('hints',e.target.checked)}),
      ' Send up to 12 recent project terms to Deepgram'),
    h('div',null,'Playback · ' + (info?.status.tts || 'Hermes voice settings')),
    warning && h('p',{role:'alert'},warning),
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
  const active = Boolean(state.state || state.checking || state.offer)
  const title = active ? 'End Live voice' : 'Live voice'
  return h('button',{type:'button','aria-label':title,'aria-pressed':active,title,
    onClick:()=>active ? app.stop() : app.check(),
    style:{display:'inline-grid',placeItems:'center',width:30,height:30,borderRadius:'50%',
      border:'none',cursor:'pointer',background:active?'var(--ui-text, #666)':'transparent',
      color:active?'var(--ui-bg, white)':'inherit'}},
    h('svg',{width:18,height:18,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',
      strokeWidth:2,strokeLinecap:'round','aria-hidden':true},
      h('path',{d:active?'M6 6H18V18H6Z':'M3 10v4m4.5-8v12M12 3v18m4.5-13v8M21 10v4'})))
}

function Strip({app}) {
  const {offer, error, state, caption, checking} = useVoice(app)
  if (!offer && !error && !state && !checking) return null
  return h('div',{style:{display:'flex',alignItems:'center',gap:10,padding:'8px 12px',fontSize:13}},
    h('span',{role:error?'alert':'status',style:{flex:1,overflowWrap:'anywhere'}},
      offer ? 'Use your microphone until stopped? Audio goes to ' + offer.recognition +
        (offer.hints ? ' with up to 12 project terms' : '') +
        '. Text goes to ' + offer.model + ' (' + offer.provider + ') and ' + offer.tts + '.'
      : error || caption || state || 'Checking voice settings…'),
    offer && h(Button,{size:'sm',onClick:()=>app.begin()},'Start'),
    (offer || error) && h(Button,{size:'sm',variant:'ghost',onClick:()=>app.stop()},error?'Dismiss':'Cancel'))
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
          app.show({offer:prepare(info,preferences(ctx,owner.name))})
        }
      } catch (e) {
        if (owner === app.owner) app.show({error:e.message})
      }
    },
    begin() {
      if (!app.state.offer || snapshot().key !== app.owner?.key) return app.stop()
      const voice = app.voice = new Voice(ctx,app.owner,app.state.offer,app.vocabulary,value=>app.show(value))
      app.show({state:'Connecting microphone…'})
      voice.listen()
    }
  }
  return app
}

export default {
  id:'hermes-full-duplex', name:'Full Duplex',
  register(ctx) {
    const app = session(ctx)
    const changed = () => {
      if (app.owner && snapshot().key !== app.owner.key) app.stop()
    }
    const atoms = [host.state.profile,host.state.focusedSessionId,host.state.cwd,host.state.connectionId]
    const off = atoms.filter(Boolean).map(atom=>atom.subscribe(changed))
    ctx.onDispose(()=>{ app.stop(); off.forEach(fn=>fn()) })
    ctx.register({id:'voice',area:COMPOSER_AREAS.actions,render:()=>h(Controls,{app})})
    ctx.register({id:'speech',area:COMPOSER_AREAS.top,render:()=>h(Strip,{app})})
    ctx.registerSettingsPage({id:'settings',title:'Full Duplex',render:()=>h(Settings,{ctx,app})})
  }
}
