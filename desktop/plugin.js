import { Button, COMPOSER_AREAS, CHAT_OVERLAY_AREA, useChatOverlay, host, useValue } from '@hermes/plugin-sdk'
import { createElement as h, useEffect, useState } from 'react'

// Nemotron hints stay local. Only Deepgram has an opt-in cloud vocabulary.
const soundKey=s=>s.toLowerCase().replace(/\s+/g,'').replace(/([aeiou])[aeiou]+/g,'$1')
const letters={ay:'a',bee:'b',cee:'c',dee:'d',ef:'f',gee:'g',aitch:'h',jay:'j',kay:'k',
    el:'l',em:'m',en:'n',oh:'o',pee:'p',cue:'q',ar:'r',ess:'s',tee:'t',vee:'v',ex:'x',zee:'z'}
const spell=phrase=>phrase.toLowerCase().split(/\s+/).map(w=>w.length===1?w:letters[w] || '-').join('')

const explicitSpelling=/\b(?:spelled|spell it|spelling is) ([a-z][a-z0-9]{2,23})[.!]?$/i

const personalCorrection=/^(?:no[, ]+)?I meant ([a-z]{4,24}),? not ([a-z]{4,24})[.!?]?$/i
const protectedName=/token|secret|password|apikey|\d{5}|^(?:stop|start|task|turn|pause|resume|cancel|send|remove|delete|update|scroll|interrupt|open|save|write|change|never|bearer)$/i
const credential=/\b(?:token|api[ _-]?key|secret|password|bearer)\b/i
const literal=text=>explicitSpelling.test(text) || personalCorrection.test(text)

function uniqueTerms(recent,stored=[]) {
  const words=new Map()
  for (const word of [...recent,...stored]) {
    const key=word.toLowerCase()
    if (!words.has(key)) words.set(key,word)
    if (words.size===12) break
  }
  return [...words.values()]
}

class Vocabulary {
  scopes = new Map()
  learn(scope, text, mentioned='') {
    const turns = this.scopes.get(scope) ?? []
    const terms = []
    const prior=new Set(mentioned.toLowerCase().match(/\b[a-z]{5,24}\b/g))
    for (const token of text.split(credential,1)[0].replace(/`[^`]*`/g,' ').split(/\s+/)) {
      const word = token.replace(/^[*("'“]+|[*).,!?"”]+$/g, '')
      if (!/^(?:[A-Za-z][A-Za-z0-9]{2,23}|[A-Z]{2})$/.test(word)) continue
      if (/^(Use|The|This|For|With|What|You|Can|Make|Are|And|That|How|Let|Yes|Here|Your|Now|Please|From|When|Will|Have|Was|But|Just|Its|Okay|Try|Start|Stop|Wait|Ang|Mga|Yung|See|Change|Swap|Check|Could|Would|Should|Which|About|There|These|Those|Using|After|Before|Where|Every|While|Other|Their|Think|Did|Talk|Sounds|Good|Checked|Swapped|Do|It|Or|In|To|On|No|An|Is|At)$/i.test(word)) continue
      if ((/[A-Z0-9]/.test(word) || prior.has(word)) && !/\d{5}|token|secret|password|apikey/i.test(word)) {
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
  correct(scope, text, context=[], final=false, selected) {
    if (literal(text)) return text
    if (final) text=text.replace(/^(can you|could we|could you|how do we|what is|make a)\s+\1(?=\s)/i,'$1')
    // Only an explicit definition question can introduce an unknown spelling.
    text=text.replace(/\b(what (?:does|do|is) )([a-z]+(?: [a-z]+){2,4}?)(?= (?:stand for|mean)\b)/i,
      (full,prefix,name)=>{
        const code=spell(name)
        return /^[a-z]{3,5}$/.test(code) ? prefix+code.toUpperCase() : full
      })
    // Re-evaluate each hypothesis from scratch. Never match links, names in
    // addresses, or two competing spellings. Keep original punctuation.
    const words = selected ?? uniqueTerms(this.get(scope),context)
    if (!words.length) return text
    const tokens = text.split(/(\s+)/)
    for (let i=0; i<tokens.length; i+=2) {
      let joined = ''
      for (let j=i; j<tokens.length && j<=i+6; j+=2) {
        const match = tokens[j].match(/^([a-z0-9]+)([.,!?;:]*)$/i)
        if (!match) break
        joined += match[1].toLowerCase()
        const exact = words.find(w=>w.toLowerCase()===joined)
        if (exact) {
          if (i!==j && words.some(w=>w!==exact && soundKey(w)===soundKey(exact))) break
          tokens.splice(i,j-i+1,exact+match[2])
          break
        }
        if (i===j && /^[A-Z]{2}[A-Z][a-z]+$/.test(match[1]) &&
            words.includes(match[1].slice(0,2)) && words.includes(match[1].slice(2))) {
          tokens[i] = match[1].slice(0,2)+' '+match[1].slice(2)+match[2]
          break
        }
        if (j===i && joined.length>=7 && /^[a-z]+$/.test(joined)) {
          const near = words.filter(word=>{
            const w=word.toLowerCase()
            if (!/^[a-z]+$/.test(w) || w.slice(0,2)!==joined.slice(0,2)) return false
            if (w.length===joined.length) return [...w].filter((c,k)=>c!==joined[k]).length===1
            if (!final || !/[A-Z]/.test(word) || Math.abs(w.length-joined.length)!==1) return false
            const [long,short]=w.length>joined.length ? [w,joined] : [joined,w]
            return [...long].some((_,k)=>long.slice(0,k)+long.slice(k+1)===short)
          })
          if (near.length===1) tokens[i] = near[0]+match[2]
        }
        if (match[2]) break
      }
    }
    // Use the same local evidence for provisional and committed captions.
    const line=tokens.join('')
    return line.includes(' ') ? refineTranscript(line,words.join(' ')) : line
  }
  clear(scope) { this.scopes.delete(scope) }
}

// Reconcile a split name with a unique spelling in scoped vocabulary or the public answer.
// Keep the original whenever more than one plausible spelling survives.
function refineTranscript(words,answer) {
  if (words.length>600 || answer.length>600 || literal(words)) return words
  const terms=[...new Set(answer.match(/\b(?:[A-Z]{3,5}|[A-Z][a-zA-Z]{5,23})\b/g) || [])]
  const parts=words.split(/(\s+)/)
  for (let i=0;i<parts.length && terms.length;i+=2) {
    if (!/^[a-z]+$/i.test(parts[i])) continue
    for (let j=i+2;j<parts.length && j<=i+8;j+=2) {
      const last=parts[j].match(/^([a-z]+)([,.?!]*)$/i)
      if (!last) break
      const phrase=parts.slice(i,j).join('')+last[1]
      if (!/\b(?:and|or|the|not|no|to|in|of|is|on|at|for|by|from|with|do|can|my|it)\b/i.test(phrase)) {
        const sound=soundKey(phrase)
        const spelled=spell(phrase)
        const matches=terms.filter(term=>/^[A-Z]+$/.test(term) ?
          term.toLowerCase()===spelled : soundKey(term)===sound)
        if (matches.length===1) {
          parts.splice(i,j-i+1,matches[0]+last[2])
          break
        }
      }
      if (last[2]) break
    }
  }
  const line=parts.join('')
  // Only resolve the homophone in a matching mathematical expression.
  if (/\bx (?:squared|square)\b/i.test(answer)) {
    return line.replace(/\b((?:integral|derivative) of )expert(?= (?:times|plus|minus|over|multiplied by)\b)/i,'$1x squared')
  }
  return line
}

// Short edit prefixes can collapse into ordinary words. Keep the final noun
// and punctuation. Never infer a target from a partial or another project.
function repairEdit(text,history,partial='') {
  const match=text.match(/^((?:uh+|um+|ah+|okay|please)[, ]+)?(chin to|change standard) ((?:(?:a|an|the) )?([a-z]{3,24}))([.!]?)$/i)
  if (!match) return text
  const [,lead='',heard,target,noun,end]=match
  const recent=history.slice(-7).map(m=>m.content.toLowerCase())
  const literal=(heard+' '+target).toLowerCase()
  if (recent.some(line=>line.includes(literal))) return text
  const edit='change that to '+target.toLowerCase()
  const earlier=partial.toLowerCase().replace(/^(?:uh+|um+|ah+|okay|please)[, ]+/,'').replace(/[.!]$/,'')
  const last=history.findLast(m=>m.role==='user')?.content.toLowerCase() || ''
  const retry=last.replace(/[.!]$/,'').endsWith(' to '+target.toLowerCase()) &&
    /\b(?:chin|change (?:that|it)) to\b/.test(last)
  const contrast=/^chin/i.test(heard) && /\b(?:make|change|switch|turn) (?:that|it|this)\b/.test(last) &&
    recent.some(line=>line.split(/[^a-z]+/).includes(noun.toLowerCase()))
  if (earlier!==edit && !retry && !contrast) return text
  return lead+(lead?'change':'Change')+' that to '+target+end
}

const stopSpeech=/^(?:please[, ]+)?stop(?: (?:talking|speaking))?(?:,? please)?[.!?]*$/i
const stopTurn=/^(?:please[, ]+)?(?:stop|cancel|interrupt) (?:(?:the|this|that|my) )?(?:current )?(?:task|turn|run)(?:,? please)?[.!]*$/i

// Fast local onset only. The MLX worker separately checks speech with Silero.
class Detector {
  constructor(onset=2, scale=1) { this.onset = onset; this.scale = scale }
  loud = 0
  quiet = 0
  resume = 0
  frame(level, pause=22, gated=false) {
    if (level > this.scale * (this.loud >= this.onset ? 0.012 : 0.022)) {
      // During a spoken pause, a one- or two-frame impulse is still silence.
      if (gated && this.loud >= this.onset && this.quiet && ++this.resume < 3) {
        this.quiet++
        return
      }
      this.quiet = this.resume = 0
      if (++this.loud === this.onset-1) return 'duck'
      if (this.loud === this.onset) return 'start'
    } else if (this.loud < this.onset) {
      this.resume = 0
      const ducked = this.loud === this.onset-1
      this.loud = 0
      if (ducked) return 'resume'
    } else {
      this.resume = 0
      if (++this.quiet >= pause) return this.end()
    }
  }
  end() {
    this.loud = this.resume = 0
    return 'end'
  }
}

// Partials can adjust the pause, never submit work. Each frame is 32 ms.
const STREAM_FRAMES=5
function quietFrames(caption='') {
  const words=caption.trim()
  if (!words) return 22
  if (/\b(and|or|but|because|if|with|about|of|the|to|uh|um|yung|kasi|pero|ang|ng|sa|kung|tapos|dahil|para|at saka|at)[,.… ]*$/i.test(words)) return 40
  if (/[?]$/.test(words) || /^(?:(?:wait|please)[, ]+)?(?:hold on|stop talking|make it shorter|one second)[.!]*$/i.test(words)) return 14
  return 22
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
  const runtime = focusedSessionId.get()
  const stored = host.state.focusedStoredSessionId?.get()
  // Hermes reserves 'new' for a pinned, empty primary composer. A
  // temporarily unresolved stored session must never target that draft.
  const draft = !!owner && !runtime && !stored
  const chat = focusedSessionOwner && !owner ? null : draft ? 'new' : runtime
  const name = owner?.profile ?? profile.get()
  const connection = owner?.connectionId ?? connectionId?.get()
  const folder = cwd.get()
  const project = folder && !/^\/(?:Users\/[^/]+)?\/?$/.test(folder) ? folder : stored || chat
  const scope = JSON.stringify([connection, name, project])
  const label = project===stored || project===chat ? '' : project?.split('/').filter(Boolean).pop()
  return {name, chat, stored, draft, label, scope, connection, key: JSON.stringify([scope,stored || chat])}
}

// The audio device and the selected project are independent. A remote
// project can use the Mac helper, never its own gateway for media.
function remoteChat(owner) {
  return !!owner.connection && owner.connection!=='local'
}

function audioProfile(owner) {
  return remoteChat(owner) ? 'default' : owner.name
}

function devices(ctx,profile) {
  const saved=ctx.storage.get('devices.'+profile,{})
  return {input:saved.input || '',output:saved.output || ''}
}

function openMicrophone(input) {
  const audio={echoCancellation:true,noiseSuppression:true,channelCount:1}
  if (input) audio.deviceId={exact:input}
  return navigator.mediaDevices.getUserMedia({audio})
}

function microphoneError(error,input) {
  return input && ['OverconstrainedError','NotFoundError'].includes(error.name)
    ? 'Selected microphone unavailable. Choose another in Voice settings.'
    : 'Check microphone access and audio support in Hermes Desktop.'
}

const outputError='Selected output unavailable. Choose another in Voice settings.'

const titanModels = new Map([
  ['titan-nemotron','Nemotron 3.5'],
  ['titan-unified','Parakeet Unified'],
  ['titan-eou','Parakeet Realtime EOU'],
  ['titan-whisper','Whisper Turbo · rolling']
])
const shareTitan = prefs => titanModels.has(prefs.asr) && prefs.asr!=='titan-whisper' &&
  prefs.hints===true && prefs.titanHints===true
const streamingASR = asr => asr==='nemotron' || asr==='deepgram' || titanModels.has(asr)

function preferences(ctx, profile) {
  return {asr:profile==='default'?'nemotron':'hermes', voice:'hermes', hints:true, cloudHints:false, talker:'',idle:'0', ...ctx.storage.get('voice.' + profile, {}), ...devices(ctx,profile), native:true}
}

async function localRoute(owner) {
  const routes = await host.profileRoutes(owner.connection || undefined)
  const route = routes.find(r => r.profile === owner.name &&
    (!owner.connection || r.connectionId === owner.connection))
  if (!route || route.mode !== 'local') throw Error('Open a local Hermes profile to use Live voice.')
  return route
}

function checkStatus(status,profile) {
  if (status.profile!==profile) throw Error('The voice backend belongs to another profile.')
  if (!Array.isArray(status.missing)) throw Error('Restart Hermes Desktop to load the updated Full Duplex backend.')
}

async function inspect(ctx, owner) {
  const route=await localRoute(owner)
  const query = params => route.connectionId
    ? host.requestProfile(route, 'model.options', params, 30000, {spawnPriority:'foreground'})
    : host.request('model.options', params)
  let profileModel = !owner.chat || owner.draft
  const params = {explicit_only:true}
  const models = !profileModel ? query({...params,session_id:owner.chat}).catch(error => {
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
  checkStatus(status,route.targetProfile || owner.name)
  const options = new Map()
  for (const p of catalog.providers ?? []) {
    for (const entry of p.models ?? []) {
      const id = typeof entry === 'string' ? entry : entry.id
      if (p.slug && id) options.set(JSON.stringify([p.slug,id]), (p.name || p.slug) + ' · ' + id)
    }
  }
  return {status, options, route, provider:catalog.provider, model:catalog.model, profileModel}
}

function prepare(info, prefs, checkingSettings=false) {
  const {status, options} = info
  function resolve(selection, role) {
    const available = !selection || options?.has(selection)
    const [provider,model] = available && selection ? JSON.parse(selection) : [info.provider,info.model]
    if (!available || !model || !provider || ['auto','default'].includes(provider)) {
      throw Error('Choose an available ' + role + ' model in Full Duplex settings.')
    }
    return [provider,model]
  }
  const [provider,model] = info.savedTalker || resolve(prefs.talker,'conversation')
  const [workerProvider,workerModel] = prefs.native ? [info.provider,info.model] : resolve(prefs.worker,'background')
  if (prefs.asr === 'hermes' && status.missing?.includes('stt')) {
    throw Error('Apple MLX is unavailable. Choose Local Whisper and a working voice in Full Duplex settings.')
  }
  const heart=prefs.voice==='heart'
  const localVoice=heart || prefs.voice==='mac'
  if (heart && (!streamingASR(prefs.asr) || !prefs.talker)) throw Error('Kokoro Heart needs a streaming recognizer and a saved conversation model.')
  if (!localVoice && status.missing?.includes('tts')) {
    throw Error('Kokoro is unavailable. Choose macOS system voice in Full Duplex settings.')
  }
  if (prefs.voice === 'mac' && !status.mac) throw Error('macOS speech is unavailable.')
  if (prefs.asr === 'whisper' && !status.whisper) throw Error('Local Whisper base is unavailable.')
  if ((!localVoice && !status.tts) || (prefs.asr === 'hermes' && !status.stt)) throw Error('Set up speech in Hermes settings first.')
  // The gateway cannot tell whether the local call helper can open Keychain.
  if (prefs.asr === 'deepgram' && !status.deepgram && !checkingSettings) throw Error('Set DEEPGRAM_API_KEY in this Hermes profile.')
  if (status.reenroll) throw Error('Record a new Voice ID for the updated speaker model.')
  if (status.enrolled && (!streamingASR(prefs.asr) || !status.speaker)) throw Error('Voice ID requires a streaming recognizer and the local speaker model.')
  if (prefs.asr === 'nemotron' && status.isolated && !status.scicom)
    throw Error('Install Scicom or turn off isolation in Voice ID.')
  if (prefs.asr === 'nemotron' && !status.nemotron) throw Error('Nemotron needs the local MLX streaming worker. Check the installation and restart the gateway.')
  if (prefs.asr === 'parakeet' && !status.parakeet) throw Error('Local Parakeet needs the MLX runtime and English checkpoint.')
  if (titanModels.has(prefs.asr) && (!status.enrolled || (!checkingSettings && status.remote!==prefs.asr))) {
    throw Error('SCL-Titan needs Voice ID and a connected streaming endpoint.')
  }
  const recognition = titanModels.has(prefs.asr) ? 'SCL-Titan · '+titanModels.get(prefs.asr) : {hermes:status.stt, whisper:'Local Whisper · English', deepgram:'Deepgram Nova-3', nemotron:'Nemotron streaming · English only', parakeet:'Local Parakeet · English only'}[prefs.asr]
  const hints = prefs.asr==='deepgram' ? prefs.cloudHints===true : streamingASR(prefs.asr) && prefs.hints
  const semantic=streamingASR(prefs.asr) && !!status.semantic && prefs.semanticTurns!==false
  const predictive=semantic && prefs.predictive===true && status.enrolled && localVoice
  if (predictive && !status.predictive) throw Error('Install Streaming Turn v0.7 or disable predictive listening.')
  return {...prefs, semantic, predictive,
    adaptive:!status.semantic && prefs.adaptive,
    route:info.route, enrolled:status.enrolled, provider, model, hints, recognition, tts:heart ? 'Kokoro Heart' : prefs.voice === 'mac' ? 'macOS speech' : status.tts,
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

// One private connection per Live session. Only the adapter handles framing.
const liveEvents={
  '/recognition':'recognition.check', '/status':'session.open', '/warm':'session.warm', '/start':'turn.start',
  '/cancel':'turn.cancel', '/reply':'response.create', '/speak':'speech.create',
  '/terms':'context.terms', '/exchange':'exchange.save'
}

class LiveStream {
  pending=new Map()
  serial=0

  static async connect(ctx,path='/live') {
    if (!ctx.files?.readText) return null
    const file=await ctx.files.readText('data','live.json')
    if (!file.ok && ['not-found','unavailable'].includes(file.error)) return null
    if (!file.ok) throw Error('Cannot read local Live settings.')
    const {port,key}=JSON.parse(file.text)
    if (!Number.isInteger(port) || port<1024 || port>65535 || !/^[a-f0-9]{64}$/.test(key)) {
      throw Error('Invalid local Live settings.')
    }
    const stream=new LiveStream()
    const ws=stream.ws=new WebSocket('ws://127.0.0.1:'+port+path)
    try {
      await stream.handshake(key)
      return stream
    } catch {
      stream.close()
      throw Error('Local voice service unavailable. Restart Full Duplex.')
    }
  }

  handshake(secret) {
    const ws=this.ws
    return new Promise((resolve,reject)=>{
      const timer=setTimeout(reject,5000)
      let expected
      ws.onclose=ws.onerror=()=>{clearTimeout(timer);reject()}
      ws.onmessage=async ({data})=>{
        try {
          if (!expected) {
            if (!/^[a-f0-9]{64}$/.test(data)) throw Error()
            const bytes=text=>new TextEncoder().encode(text)
            const key=await crypto.subtle.importKey('raw',bytes(secret),{name:'HMAC',hash:'SHA-256'},false,['sign'])
            const salt=crypto.randomUUID().replaceAll('-','')
            const sign=async role=>{
              const proof=await crypto.subtle.sign('HMAC',key,bytes(role+':'+data+salt))
              return Array.from(new Uint8Array(proof),v=>v.toString(16).padStart(2,'0')).join('')
            }
            expected=await sign('server')
            ws.send(JSON.stringify([salt,await sign('client')]))
            return
          }
          if (expected!==data) throw Error()
          clearTimeout(timer)
          ws.onmessage=event=>this.receive(event.data)
          ws.onclose=ws.onerror=()=>this.close(true)
          resolve()
        } catch {clearTimeout(timer);reject()}
      }
    })
  }

  receive(raw) {
    let event
    try {event=JSON.parse(raw)} catch {return this.close(true)}
    const request=this.pending.get(event.id)
    if (!request) return
    if (event.duck===true) {
      request.onDuck?.({duck:true})
      return
    }
    if (typeof event.preview==='string') {
      if (event.preview.length<=600) request.onPreview?.(event.preview)
      return
    }
    this.pending.delete(event.id)
    clearTimeout(request.timer)
    if (event.error) request.reject(Error(event.error))
    else request.resolve(event.data)
  }

  request(path,body={},onPreview) {
    return new Promise((resolve,reject)=>{
      if (this.ws.readyState!==1 || this.pending.size>=16 || this.ws.bufferedAmount>262144) {
        return reject(Error('Live stream unavailable.'))
      }
      const id=++this.serial
      if (path==='/chunk') {
        const packet=new Uint8Array(9+body.audio.byteLength)
        const header=new DataView(packet.buffer)
        header.setUint32(0,id)
        header.setUint32(4,body.sequence)
        header.setUint8(8,Number(body.end))
        packet.set(body.audio,9)
        this.ws.send(packet)
      } else {
        const type=liveEvents[path]
        if (!type) return reject(Error('Unsupported Live request.'))
        this.ws.send(JSON.stringify({id,type,data:body}))
      }
      const timer=setTimeout(()=>{
        this.pending.delete(id)
        reject(Error('Local voice request timed out.'))
      },path==='/status'?8000:40000)
      this.pending.set(id,{resolve,reject,timer,...(path==='/chunk'?{onDuck:onPreview}:{onPreview})})
    })
  }

  close(lost=false) {
    this.ws.onclose=this.ws.onerror=this.ws.onmessage=null
    this.ws.close()
    for (const request of this.pending.values()) {
      clearTimeout(request.timer)
      request.reject(Error('Live stream closed.'))
    }
    this.pending.clear()
    if (lost) this.onlost?.()
  }
}

function gatewayReady() {
  return !host.state.gateway || host.state.gateway.get()==='open'
}

async function startVoice(ctx,owner,prefs) {
  if (remoteChat(owner)) {
    if (!prefs.talker || !['nemotron','parakeet'].includes(prefs.asr) || !['heart','mac'].includes(prefs.voice)) {
      throw Error('Choose a saved talker, local streaming recognition and Heart or macOS speech on this Mac.')
    }
  }
  // Inherit the active chat model only when explicitly configured to do so.
  const heart=prefs.voice==='heart'
  if (heart && (!prefs.talker || !streamingASR(prefs.asr))) throw Error('Kokoro Heart needs a streaming recognizer and a saved conversation model.')
  if (!prefs.talker && prefs.asr==='deepgram' && owner.name==='default') {
    throw Error('Choose a conversation model in Full Duplex settings for Deepgram Live.')
  }
  if (titanModels.has(prefs.asr) && !prefs.talker) throw Error('Choose a conversation model for SCL-Titan.')
  if (!prefs.talker) return {info:await inspect(ctx,owner)}
  let pair
  try {pair=JSON.parse(prefs.talker)} catch { /* handled below */ }
  if (!Array.isArray(pair) || pair.length!==2 || pair.some(x=>typeof x!=='string' || !x.trim()) ||
      ['auto','default'].includes(pair[0])) throw Error('Choose a conversation model in Full Duplex settings.')
  const remote=remoteChat(owner)
  const route=remote ? (await host.profileRoutes(owner.connection)).find(r=>
    r.profile===owner.name && r.connectionId===owner.connection && r.mode==='remote') : await localRoute(owner)
  if (!route) throw Error('Reconnect this chat’s device before starting voice.')
  const profile=remote ? 'default' : route.targetProfile || owner.name
  const live=profile==='default' && audioProfile(owner)==='default' && streamingASR(prefs.asr) && (heart || prefs.voice==='mac')
    ? await LiveStream.connect(ctx) : null
  try {
    if (remote && !live) throw Error('Remote chats require this Mac’s local voice helper.')
    if (prefs.asr==='deepgram' && profile==='default' && !live) {
      throw Error('Deepgram Live needs the local helper, a saved conversation model and Heart or macOS speech.')
    }
    if (titanModels.has(prefs.asr) && !live) throw Error('SCL-Titan requires the local Live helper and Heart or macOS speech.')
    if (heart && !live) throw Error('Kokoro Heart requires the local Live helper on the default profile.')
    const status=live ? await live.request('/status',{profile,voice:prefs.voice,
      ...(prefs.asr==='deepgram' ? {asr:'deepgram',scope:owner.key} : titanModels.has(prefs.asr) ? {asr:prefs.asr,share_hints:shareTitan(prefs)} : {})}) : await ctx.rest('/status')
    if (heart && !status.heart) throw Error('Kokoro Heart is unavailable. Check the local Live helper.')
    checkStatus(status,profile)
    return {live,info:{route,status,savedTalker:pair}}
  } catch (error) {
    live?.close()
    throw error
  }
}

function encode(frames,binary=false) {
  const pcm = new Int16Array(frames.length * 512)
  frames.forEach((frame,i) => pcm.set(frame,i*512))
  const bytes=new Uint8Array(pcm.buffer)
  return binary ? bytes : bytes.toBase64()
}

const cues = {question:'Let me think.',followup:'Hmm.',checking:'Let me check on that.',
  context:'Got it.',unfinished:'Mm-hmm.'}

class Voice {
  idle = false
  lastActivity = performance.now()
  pre = []
  history = []
  revision = 0
  queued = 0
  chain = Promise.resolve()
  constructor(ctx, owner, prefs, vocabulary, show) {
    Object.assign(this, {ctx, owner, prefs, vocabulary})
    this.show = value => {
      this.phase = value.state
      if (this.phase==='Listening' && !this.turn) this.preview()
      show(value)
    }
    this.meter = value => show({state:this.phase,level:value,
      caption:this.idle ? 'Paused · say “Hermes”' : this.turn?.caption || (Date.now()<this.hintUntil ? this.hint : undefined)})
    this.meterTick = 0
    this.gated = streamingASR(prefs.asr)
    this.mlx = prefs.asr === 'hermes' && prefs.recognition === 'mlx_stt'
    this.detector = new Detector(this.mlx || this.gated ? 3 : 2, this.gated && prefs.enrolled ? 0.5 : 1)
  }
  current(revision = this.revision) {
    return !this.stopped && !this.moving && this.revision === revision && snapshot().key === this.owner.key
  }
  preview(user,assistant='') {
    this.transcript=user || assistant ? {user,assistant} : null
  }
  lineFor(sessionId,storedId,spoken) {
    // The composer uses its runtime ID until the stored session loads.
    const chat=sessionId ?? (storedId ? null : 'new')
    if (chat!==this.owner.chat || !this.current() ||
        (storedId && storedId!==sessionId && this.owner.stored && storedId!==this.owner.stored)) return null
    return this.transcript || (spoken ? {assistant:spoken} : null)
  }
  post(path, body, onPreview) {
    if (!this.current()) throw Error('Voice session ended.')
    if (this.live) return this.live.request(path,body,onPreview)
    return this.ctx.rest(path, {method:'POST', body, timeoutMs:40000})
  }
  get termScope() {
    return this.gated && this.desk ? this.owner.key : this.owner.scope
  }
  workspace() {
    return this.desk?.workspace?.(this.owner)
  }
  appNames() {
    if (this.prefs.asr!=='nemotron' || !this.prefs.hints) return []
    const apps=this.workspace()?.apps
    return apps ? ['front','shared','visible','open'].flatMap(key=>apps[key] || []) : []
  }
  appPhrases() {
    return this.appNames().filter(name=>/^[A-Z][a-zA-Z]{2,15} [A-Z][a-zA-Z]{2,15}$/.test(name))
  }
  appTerms() {
    return uniqueTerms(this.appNames().flatMap(name=>name.split(/\s+/)).filter(word=>
      /^[A-Za-z]{4,24}$/.test(word) && !protectedName.test(word))).slice(0,5)
  }
  speechTerms() {
    if (!this.prefs.hints) return []
    const recent=this.vocabulary.get(this.termScope)
    if (this.prefs.asr==='deepgram') return uniqueTerms(recent,this.localTerms).filter(word=>word.length>=3)
    if (!this.gated) return recent.filter(word=>word.length>=3)
    if (this.prefs.asr!=='nemotron') return uniqueTerms(recent,this.localTerms)
    // Keep confirmed corrections first and reserve room for the selected chat.
    const active=[...(this.spelled || []),...this.appTerms(),...recent.slice(0,6),...(this.localTerms || []),...recent]
    if (!this.corrections?.length) return uniqueTerms(active)
    const rejected=new Set(this.corrections.map(([word])=>word.toLowerCase()))
    return uniqueTerms(active.filter(word=>!rejected.has(word.toLowerCase())))
  }
  learnAnswer(text) {
    if (!this.gated || !this.prefs.hints || !this.current()) return
    const last=this.history.findLast(m=>m.role==='user')
    this.vocabulary.learn(this.termScope,publicUpdate(text),last?.content)
  }
  learnRequest(text) {
    if (credential.test(text)) return
    if (this.gated && this.desk) {
      // One recognition guess is not a spelling authority.
      const correction=this.prefs.asr==='nemotron' && text.match(personalCorrection)
      if (correction && this.prefs.hints) {
        const [,name,heard]=correction
        if ([name,heard].some(w=>protectedName.test(w)) || name.toLowerCase()===heard.toLowerCase()) return
        this.corrections=[[heard,name],...(this.corrections || []).filter(([a,b])=>a!==heard || b!==name)].slice(0,4)
        this.spelled=uniqueTerms([name],this.spelled)
        return
      }
      const name=text.match(explicitSpelling)?.[1]
      if (name && !protectedName.test(name) && this.prefs.hints) {
        this.vocabulary.learn(this.termScope,name,name)
        this.spelled=uniqueTerms([name],this.spelled)
      }
    } else if (this.prefs.asr!=='deepgram' || this.prefs.hints) {
      this.vocabulary.learn(this.termScope,text)
    }
  }
  loadTerms() {
    if (this.gated && this.prefs.hints && this.owner.stored && this.prefs.route?.mode!=='remote') {
      this.post('/terms',{chat:this.owner.stored,profile:this.owner.name}).then(({confirmed,terms,title,phrases,spelled,corrections})=>{
        if (!this.current() || this.termsEpoch) return
        this.localTerms = confirmed || terms
        if (this.prefs.asr==='nemotron') {
          this.spelled=uniqueTerms(this.spelled || [],spelled)
          this.corrections=[...(this.corrections || []),...(corrections || [])].slice(0,4)
        }
        this.phrases = phrases
        const turn=this.turn
        if (turn?.raw && !turn.candidate && this.current(turn.rev)) {
          turn.caption=this.vocabulary.correct(this.termScope,turn.raw,this.localTerms)
          this.preview(turn.caption)
          this.show({state:this.phase,caption:turn.caption})
        }
        if (title) this.owner.label = title
      }).catch(()=>{}) // Live vocabulary remains available without stored history.
    }
  }
  async listen() {
    try {
      // Load the offline model in parallel with opening the mic.
      if (this.gated) this.post('/warm',{predictive:!!this.prefs.predictive}).catch(()=>{})
      if (this.prefs.output) {
        await this.checkOutput()
        if (!this.current()) return
      }
      const stream = await openMicrophone(this.prefs.input)
      if (!this.current()) return stream.getTracks().forEach(t=>t.stop())
      this.stream = stream
      this.loadTerms()
      if (this.prefs.voice === 'mac' && !this.prefs.output) globalThis.speechSynthesis?.getVoices?.()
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
      this.desk?.sync()
      this.desk?.join?.()
      if (this.desk) this.warmCues()
      this.show({state:'Listening'})
      this.notice()
    } catch (error) {
      if (this.current()) this.stop(microphoneError(error,this.prefs.input))
    }
  }
  async warmCues() {
    // Only fixed phrases from local synthesis. Never cache a conversation.
    const voice=this.prefs.voice
    if (voice!=='heart' && (!this.prefs.output || voice!=='mac')) return
    this.cueAudio=new Map()
    for (const content of this.prefs.predictive ? [cues.followup,'Mm-hmm.'] : voice==='heart' ? [cues.followup] : Object.values(cues)) {
      if (!this.current() || !this.stream) return
      try {
        const result=await this.post('/speak',{role:'assistant',voice,content})
        this.cueAudio.set(content,result)
      } catch { return } // Regular playback can still synthesize on demand.
    }
  }
  async checkOutput() {
    const id=this.prefs.output
    if (!id) return
    try {
      const list=await navigator.mediaDevices.enumerateDevices()
      if (list.some(d=>d.kind==='audiooutput' && d.deviceId===id)) return
    } catch { /* A pinned output must never silently switch to the system device. */ }
    if (this.current()) this.stop(outputError)
  }
  // Keep playback receipts distinct from generation and task completion.
  finishSpeech(interrupted) {
    const receipt=this.receipt
    this.receipt=null
    if (!receipt) return
    const played=this.player?.played
    const seconds=played?.length ? played.end(played.length-1) : null
    const {content,boundary,words,answer,offset}=receipt
    if (interrupted) this.cut={content,boundary,seconds}
    if (words && answer) {
      // A prefixed notice belongs to another turn. Never attach its time or
      // words to this answer, or map a paraphrase back onto the native text.
      const body={words,answer,interrupted,nonce:crypto.randomUUID(),
        boundary:boundary===null ? null : Math.max(0,boundary-offset),
        seconds:offset ? null : seconds}
      this.desk.save(this,body)
    }
  }
  silence() {
    this.preview()
    this.finishSpeech(true)
    if (this.playingNotice?.thinking) this.playingNotice.delivered(false)
    if (this.player) {
      this.player.onended = this.player.onerror = null
      this.player.pause()
      this.player.removeAttribute('src')
      this.player = null
    }
  }
  stop(error,transfer=false) {
    if (this.stopped) return
    this.stopped = true
    this.silence()
    this.input?.disconnect()
    this.node?.port.close()
    this.node?.disconnect()
    this.stream?.getTracks().forEach(t => t.stop())
    this.audio?.close().catch(()=>{})
    this.cancel()
    if (!transfer && this.live) {
      const live=this.live
      live.onlost=null
      // Capture has stopped. A busy native turn can still hold the chat lease.
      if (live.saves?.size) Promise.allSettled([...live.saves]).then(()=>live.close())
      else live.close()
    }
    this.pre = this.history = []
    this.turn = null
    this.show(error ? {error} : {})
  }
  cancel() {
    const here = snapshot()
    if (this.id && here.connection === this.owner.connection && here.name === this.owner.name) {
      const body={id:this.id,sequence:0,audio:''}
      const cancel=this.live ? this.live.request('/cancel',body) : this.ctx.rest('/cancel',{method:'POST',body})
      cancel.catch(()=>{})
    }
    this.id = null
  }
  discardTurn(turn, hint) {
    // A room noise or speaker change is not a call or job cancellation.
    turn.discarded = true
    turn.frames.length = 0
    if (turn.id && turn.id === this.id) this.cancel()
    if (this.turn === turn) {
      this.turn = null
      this.detector.end()
    }
    if (turn.ducked && turn.ducked===this.player) this.player.volume = 1
    if (!turn.candidate && !this.player && !this.turn) {
      this.hint = hint
      this.hintUntil = Date.now()+3500
      this.show({state:'Listening',caption:hint})
    }
  }
  frame(frame) {
    if (!this.current()) return
    let power = 0
    for (const sample of frame) power += sample * sample
    const level = Math.sqrt(power/frame.length)/32768
    if (this.gated && this.prefs.enrolled && this.prefs.idle>0 && !this.idle &&
        !this.turn && !this.queued && !this.detector.loud && this.phase==='Listening' &&
        performance.now()-this.lastActivity>=this.prefs.idle*1000) this.idle=true
    const pause = this.turn?.pause
    // Keep a bounded silence timeout if the local worker is still catching up.
    // A short speaker match already includes 160 ms of release. Allow
    // continuation before finalizing. Only the final words can stop playback.
    const short = this.turn?.shortStop && !this.detector.resume && this.detector.quiet
    const limit = short ? 10 : this.gated && this.prefs.adaptive ? quietFrames(this.turn?.caption) : 22
    let event = this.detector.frame(level,pause ? 46 : limit,this.gated)
    if (this.turn?.shortStop && !this.detector.quiet) this.turn.shortStop=false
    if (pause) {
      const pending = this.turn.frames.length + 1 - pause.at
      const quiet = pause.quiet + pending
      this.lastVoiced = performance.now() - quiet*32
      // Extrapolate at most one packet. Sustained new audio gets a fresh
      // Silero decision before we commit the previous pause.
      const settled = !this.detector.resume && this.detector.quiet >= pending + 3
      const isolated = pause.isolated && pause.verified && pause.complete === true &&
        !this.turn.candidate && !this.detector.resume && pending <= 2 &&
        pause.quiet >= Math.max(14,pause.target ?? 14)
      if (isolated || (settled && pause.complete != null && pending <= STREAM_FRAMES &&
          quiet >= (pause.target ?? (pause.complete ? 14 : 40)))) event = this.detector.end()
    } else if (this.detector.loud && !this.detector.quiet) this.lastVoiced=performance.now()
    if (this.phase === 'Listening' && this.meterTick++ % 3 === 0) {
      if (!this.turn && !this.detector.loud && this.desk) this.notice()
      const speech = this.turn && !this.turn.candidate && !this.detector.quiet && !pause?.quiet
      this.meter(speech ? Math.min(1,level * 16) : 0)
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
      this.turn = {frames:this.pre, onset:performance.now(), n:0, rev:this.revision, sequence:0,
        target:this.desk?.turnTarget?.(this.owner)}
      if (this.gated) {
        this.turn.candidate = true
        this.turn.echo = (this.player && this.lastSpeech) || this.draft || (Date.now() < this.echoUntil ? this.lastSpeech : '')
        this.turn.offset = 0
      } else this.accept(this.turn)
      this.pre = []
    } else this.turn.frames.push(frame)
    const turn = this.turn
    if (++turn.n > 930) return this.discardTurn(turn,'Long turn skipped. Please repeat in shorter parts.')
    const end = event === 'end'
    if (end && this.playingNotice?.midturn) {
      this.silence()
      this.playingNotice=null
    }
    if (end) turn.endpoint={at:performance.now(),lastVoiced:this.lastVoiced,first:turn.first,complete:pause?.complete}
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
    if (this.gated) {
      if (end) {
        turn.ended = true
        this.turn = null
        if (!turn.candidate) this.show({state:'Transcribing…',caption:turn.caption})
      }
      if (!turn.sending && (end || turn.frames.length - turn.offset >= this.packetFrames(turn))) {
        turn.sending = true
        this.enqueue(turn, () => this.drain(turn))
      }
      return
    }
    // Hermes only transcribes completed turns. Batch its PCM to avoid filling
    // the send queue while a previous local transcription is finishing.
    const batch = this.prefs.asr === 'hermes' ? 40 : 5
    if (turn.frames.length < batch && !end) return
    const frames = turn.frames.splice(0)
    if (end) {
      this.turn = null
      if (!turn.candidate) this.show({state:'Transcribing…',caption:turn.caption})
    }
    this.enqueue(turn,()=>this.send(turn,frames,end))
  }
  packetFrames(turn) {
    // Check the verified prefix one frame earlier. If empty, finish the
    // packet on the original grid. Never split the speaker check.
    if (this.prefs.asr !== 'nemotron' || !turn.pause?.verified || this.player ||
        turn.caption || turn.offset >= 40 || turn.pause.quiet) return STREAM_FRAMES
    return turn.offset % STREAM_FRAMES === 4 ? 1 : 4
  }
  async drain(turn) {
    // One drain per utterance. Keep PCM only until finalization (at most 32s).
    // Earlier verified speech may have advanced the revision while this waited.
    if (turn.candidate && !turn.sequence) turn.rev = this.revision
    try {
      while (!turn.discarded && this.current(turn.rev) && (turn.ended || turn.frames.length - turn.offset >= this.packetFrames(turn))) {
        // Keep verification windows small. Catch up in larger blocks once accepted.
        const next = Math.min(turn.frames.length, turn.offset + (turn.candidate ? 20 : 40))
        const final = turn.ended && next === turn.frames.length
        try {
          await this.send(turn, turn.frames.slice(turn.offset,next), final)
          turn.offset = next
          if (final) break
        } catch (error) {
          if (!this.current(turn.rev)) return
          if (turn.discarded) return
          if (this.prefs.asr==='deepgram' || titanModels.has(this.prefs.asr) || !/ECONNRESET|timed? ?out|socket hang up|connection (reset|closed)|voice turn expired/i.test(error?.message)) throw error
          this.cancel()
          if (turn.retried) {
            if (this.turn === turn) this.turn = null
            this.hint = 'Lost audio connection. Please repeat that.'
            this.hintUntil = Date.now()+3000
            if (!this.player) this.show({state:'Listening',caption:this.hint})
            break
          }
          // Only replay local, uncommitted PCM into a fresh verified decoder.
          turn.retried = true
          turn.sequence = turn.offset = 0
          turn.pause = null
          turn.shortStop = false
        }
      }
    } finally {
      turn.sending = false
      if (turn.ended) turn.frames.length = 0
    }
  }
  accept(turn) {
    if (this.draft) this.interrupted = this.draft
    if (this.player) this.playingNotice?.delivered?.(false)
    this.playingNotice = null
    this.draft = null
    this.silence()
    turn.rev = ++this.revision
    turn.candidate = false
    this.show({state:this.gated && !this.turn ? 'Transcribing…' : 'Listening'})
  }
  matchesPlayback(turn, text) {
    const clean = s => s.toLowerCase().replace(/[^a-z0-9 ]/g,'').replace(/ +/g,' ').trim()
    const phrase = clean(text)
    if (!turn.echo) return false
    const playing=clean(turn.echo)
    if (stopSpeech.test(text) || stopTurn.test(text)) return (' '+playing+' ').includes(' '+phrase+' ')
    return !phrase || playing.includes(phrase)
  }
  enqueue(turn,run) {
    if (++this.queued > 24) return this.stop('Recognition fell behind. Try again.')
    this.chain = this.chain.then(run).catch(error => {
      this.cancel()
      if (this.current(turn.rev)) this.stop(error?.message?.includes('Smart Turn unavailable')
        ? 'Check the Smart Turn model or turn off semantic detection.'
        : 'Recognition failed. Check your speech provider.')
    }).finally(() => {
      if (!--this.queued) this.notice()
    })
  }
  async send(turn, frames, end) {
    if (!this.current() || turn.discarded || turn.source?.discarded) return
    if (turn.sequence === 0) {
      if (!this.current(turn.rev)) return
      const terms = this.speechTerms()
      // Freeze the same corrected vocabulary for the helper and caption pass.
      const apps=this.appTerms()
      const phrases=apps.length ? [...this.appPhrases().filter(name=>
        name.split(' ').every(word=>terms.includes(word))),...(this.phrases || [])].slice(0,2) : this.phrases
      if (this.prefs.asr==='nemotron' && (apps.length || this.corrections?.length)) turn.selected=terms
      const spellings=apps.length ? uniqueTerms(this.spelled || [],apps) : this.spelled
      const shortReply=!this.player && !this.idle && this.prefs.enrolled && this.prefs.asr==='nemotron' &&
        (this.desk?.hasQuestion?.(this.owner) || this.followup?.until>Date.now())
      turn.termsEpoch = this.termsEpoch
      // Retry only an explicitly refused start. Never replay an audio packet.
      for (let attempt = 0; ; attempt++) {
        if (!this.current(turn.rev)) return
        try {
          const predict=this.prefs.predictive && !this.idle && !turn.echo && !turn.retried &&
            !this.player && Date.now() >= (this.echoUntil || 0)
          const early=this.prefs.earlyReply && this.prefs.asr==='nemotron' && this.prefs.voice==='heart' &&
            this.desk && this.live && !turn.preview && !this.idle && !this.player && !this.interrupted &&
            !this.desk.context(this.owner) && !this.pendingNotice() && !this.workspace()
          const {id} = await this.post('/start', {asr:this.prefs.asr, terms,
            ...(shortReply ? {short_reply:true} : {}),
            ...(this.prefs.asr==='nemotron' && this.prefs.taglish ? {taglish:true,taglish_check:this.prefs.taglishCheck===true} : {}),
            ...(early ? {early:{provider:this.prefs.provider,model:this.prefs.model,messages:this.history.slice(-6)}} : {}),
            ...(this.prefs.asr==='deepgram' ? {scope:this.owner.key} : {}),
            ...((this.prefs.asr==='nemotron' || titanModels.has(this.prefs.asr)) && terms.length && phrases?.length ? {phrases} : {}),
            ...((this.prefs.asr==='nemotron' || shareTitan(this.prefs)) && spellings && terms.length ? {spelled:spellings} : {}),
            ...(this.prefs.asr==='nemotron' && terms.length && this.corrections?.length ? {corrections:this.corrections} : {}),
            ...(predict ? {predictive:true} : {}),
            ...(this.gated && this.player && turn.echo ? {playback:true} : {}),
            ...(this.live && this.player && turn.echo && this.prefs.asr==='nemotron' && this.prefs.enrolled
              ? {early_duck:true} : {}),
            ...(this.prefs.semantic ? {semantic:true} : {}), ...(this.prefs.enrolled ? {require_voice:true} : {})})
          turn.id = this.id = id
          break
        } catch (error) {
          if (attempt >= 10 || !error?.message?.includes('Finish the active voice turn first.')) throw error
          await new Promise(resolve=>setTimeout(resolve, Math.min(250 * 2 ** attempt, 2000)))
        }
      }
      if (!this.current() || turn.discarded || turn.source?.discarded) return this.cancel()
    }
    if (!turn.id || turn.id !== this.id) return
    if (end && turn.endpoint) turn.endpoint.queue=performance.now()-turn.endpoint.at
    const player=turn.candidate && turn.echo && this.desk && !end && this.player
    const duck=()=>{
      if (player && player===this.player && turn.candidate && !turn.discarded &&
          turn.id===this.id && this.current(turn.rev)) {
        player.volume=0.06
        turn.ducked=player
      }
    }
    const data = await this.post('/chunk', {id:this.id, sequence:turn.sequence++, audio:encode(frames,!!this.live), end},
      player && this.prefs.enrolled ? event=>{if (event?.duck) duck()} : undefined)
    if (turn.discarded || turn.source?.discarded || !this.current(turn.rev)) return
    if (end && data.rejected) data.text=''
    if (!end && data.speaker_changed) return this.discardTurn(turn,'Speaker changed. Please repeat that.')
    // A constant TV or fan may never reach the energy endpoint. Rotate
    // only unverified audio and leave playback and pending answers alone.
    if (!end && turn.candidate && this.prefs.enrolled &&
        turn.offset >= 125 && !data.verified && !data.partial && !data.duck) return this.discardTurn(turn)
    if (end && turn.endpoint && Number.isFinite(data.decode_ms)) turn.endpoint.decode=data.decode_ms
    if (end) this.id = null
    const key = end ? 'text' : 'partial'
    const raw=data[key]?.trim() || ''
    if ((this.prefs.asr==='nemotron' || titanModels.has(this.prefs.asr)) && data[key] && this.prefs.hints !== false) {
      if (!end) turn.raw=data[key]
      const allow=turn.termsEpoch===this.termsEpoch && !literal(raw)
      const caption=allow && data.spelling || raw
      data[key] = this.vocabulary.correct(this.termScope,caption,this.localTerms,end && !turn.preview,
        allow ? turn.selected : undefined)
    }
    if (!end && this.turn === turn && this.prefs.semantic && Number.isInteger(data.quiet)) {
      turn.pause = {at:turn.offset+frames.length,quiet:data.quiet,complete:data.complete,
        target:data.target,verified:data.verified,isolated:data.isolated}
    }
    if (this.idle && !end) return
    if (turn.candidate) {
      if (!this.current(turn.rev)) return
      const words = (end ? data.text : data.partial)?.trim()
      const listener = words && this.desk && backchannel(words)
      const echo = words && (listener || this.matchesPlayback(turn, raw))
      // A listener response during a pending answer must not advance its revision.
      if (this.desk && !end && !words && !this.player && this.phase !== 'Listening') return
      const clearWords = words && (end || !turn.echo || words.split(/\s+/).length >= 2 ||
        (stopSpeech.test(raw) && !this.prefs.enrolled))
      // A voiceprint tells us who spoke. Wait for words before cancelling
      // playback so a brief "mm-hmm" can resume the same utterance.
      // “Okay” can still become “Okay, but …”. Keep the reply quiet until
      // the acknowledgment is final or the speaker continues.
      if (player && (!words || listener) && (data.verified || data.duck)) {
        duck()
        turn.shortStop = this.prefs.asr==='nemotron' && data.duck === true &&
          this.turn === turn && this.detector.quiet >= 5 &&
          !this.detector.resume && turn.frames.length - turn.offset - frames.length < STREAM_FRAMES
        return
      }
      if (turn.ducked && turn.ducked===this.player && (end || (echo && !listener))) this.player.volume=1
      if (!echo && ((data.verified && (!this.desk || !turn.echo || words)) || clearWords)) {
        this.accept(turn)
      } else {
        if (end && data.rejected && !turn.echo && this.phase === 'Listening' && this.prefs.enrolled) {
          this.hint = 'Couldn’t confirm your voice. Try again.'
          this.hintUntil = Date.now()+2600
          this.show({state:'Listening',caption:this.hint})
        }
        if (end) this.notice()
        return
      }
    }
    if (!end) {
      if (this.prefs.predictive && this.current(turn.rev)) {
        if (data.listener_unavailable) {
          this.hint='Predictive listening unavailable for this turn.'
          this.hintUntil=Date.now()+2500
        } else if (data.listener) this.midTurn(turn,data,turn.offset+frames.length)
      }
      if (data.partial && this.current(turn.rev)) {
        if (!turn.endpoint) turn.first ??= performance.now()-turn.onset
        if (this.gated && this.prefs.hints && /\bchange that to /i.test(raw)) turn.edit=raw
        turn.caption = this.gated && this.prefs.hints ? repairEdit(data.partial,this.history,turn.edit) : data.partial
        this.preview(turn.caption)
        this.show({state:this.phase,caption:turn.caption})
      }
      return
    }
    if (!this.current(turn.rev)) return
    if (turn.preview) {
      const caption = data.text?.trim()
      if (caption && (this.turn === turn.source || this.phase === 'Transcribing…')) {
        turn.source.caption = caption
        this.preview(caption)
        this.show({state:this.phase,caption})
      }
      return
    }
    if (!data.text?.trim()) { this.show({state:'Listening'}); this.notice(); return }
    const text=this.gated && this.prefs.hints ? repairEdit(data.text.trim(),this.history,turn.edit) : data.text.trim()
    this.answer(text,turn.rev,turn.endpoint,raw,turn.target,turn.id)
  }
  async answer(text, revision, endpoint, raw=text, target, turn) {
    if (!this.current(revision)) return
    if (this.idle) {
      const addressed=text.match(/^(?:(?:hey|hi|okay|ok)[, ]+)?hermes\b[,.:!? -]*(.*)$/i)
      if (!addressed) { this.show({state:'Listening',caption:'Paused · say “Hermes”'}); return }
      this.idle=false
      this.desk?.resume()
      text=addressed[1].trim()
    }
    this.lastActivity=performance.now()
    if (!text) { this.show({state:'Listening'});this.notice();return }
    const {provider,model} = this.prefs
    const interrupted = this.interrupted
    this.interrupted = null
    // Only the recognizer's final words can request a native interrupt.
    const halt=this.desk && stopTurn.test(raw)
    if (halt || stopSpeech.test(raw) ||
        (interrupted && /^(?:wait|hold on|one second|hang on)[.!?]*$/i.test(text))) {
      // Don't send an unanswered request back to the talker after an explicit stop.
      if (stopSpeech.test(raw) && this.history.at(-1)?.role==='user') this.history.pop()
      this.holdNotices = !halt && !/^stop[.!?]*$/i.test(raw)
      this.silence()
      this.show({state:'Listening'})
      if (halt) {
        const hint=await this.desk.interrupt(this.owner,target)
        if (this.current(revision) && hint) {
          this.hint=hint
          this.hintUntil=Date.now()+4500
          this.show({state:'Listening',caption:hint})
        }
      }
      return
    }
    const native = this.desk
    const device=native?.device?.(this.owner,raw,this.prefs.enrolled)
    if (device) {
      this.show({state:'Listening',caption:device})
      this.desk.external(this.owner,device)
      return
    }
    if (native && backchannel(text)) {
      this.show({state:'Listening'})
      this.notice()
      return
    }
    const job = native ? native.context(this.owner) : this.work?.active?.()
    const move=native && conversationMove(text,!!(job || this.history.length || interrupted),endpoint?.complete)
    if (move==='unfinished') {
      // Keep an open clause in this conversation only. Never submit it as work.
      this.history=[...this.history.slice(-6),{role:'user',content:text}]
      this.show({state:'Listening'})
      if (!this.prefs.predictive && this.canCue()) return this.speak('',revision,{line:cues.unfinished,listening:true})
      return
    }
    let cue
    const timing=native?.timings.begin(endpoint,working(job))
    const hint=native && (native.freefall?.(this.owner,raw) ? 'chat' :
      routeHint(text,working(job),!!interrupted,!!this.prefs.shortcuts))
    const workspace=this.workspace()
    const pending=this.followup
    this.followup=null
    let decision=native?.decision(this.owner,text)
    if (decision==='unbound' && pending?.until>Date.now() && pending.scope===workspace?.scope &&
        pending.message===this.history.at(-1)) decision='followup'
    const correcting=hint==='change' && !decision
    const handoff = () => {
      if (!this.current(revision)) return
      this.holdNotices = false
      this.show({state:'Listening'})
      if (!this.desk.submit(this.owner,text)) {
        native.timings.record(timing,'failed')
        this.hint = gatewayReady() ? 'Couldn’t send to this chat. Check the connection.' : 'Hermes disconnected. Task not sent. Try again after reconnecting.'
        this.hintUntil = Date.now()+4000
        this.show({state:'Listening',caption:this.hint})
        return
      }
      if (hint || decision==='answer') {
        this.learnRequest(text)
        this.history=[...this.history.slice(-6),{role:'user',content:text}]
      }
      native.timings.record(timing,correcting?'change':'chat')
      const line=cue?.played ? null : receiptLine(text,move,correcting || decision==='answer',this.lastAck)
      if (line) this.lastAck=line
      this.desk.acknowledge(this.owner,line,correcting)
    }
    const delegate = (goal, dispatch) => {
      this.holdNotices = false
      this.show({state:'Listening'})
      return this.work.start(this.owner,goal,this.prefs,dispatch)
    }
    const goal = taskFrom(text)
    if (decision==='unbound') {
      this.show({state:'Listening'})
      this.notice()
      return
    }
    if (decision==='blocked') {
      this.hint='Use the decision controls in the owning chat.'
      this.hintUntil=Date.now()+3500
      this.show({state:'Listening',caption:this.hint})
      return
    }
    // The remote composer owns context and persistence. Never look up a
    // remote session ID in this Mac's database or send speculative drafts.
    if (hint && (goal || !workspace) || (!workspace && native && this.owner.draft) || decision==='answer' ||
        (native && this.prefs.route?.mode==='remote')) return handoff()
    if (goal && this.work) return delegate(goal,'explicit')
    this.holdNotices = false
    this.preview(text)
    this.show({state:'Replying…',caption:text})
    this.history = [...this.history.slice(-6), {role:'user',content:text}]
    this.learnRequest(text)
    const task = job ?
      {state:job.state, finding:job.finding || '', result:(job.result || '').slice(0,1500)} : null
    try {
      const allow_delegate = !native && !!this.work && !working(job) && !interrupted
      if (native && !interrupted && !decision && !workspace) cue=this.waitCue(move,revision)
      const phrases = native && this.live && (this.prefs.voice==='heart' || this.prefs.output && this.prefs.voice==='mac') &&
        /qwen/i.test(model) && !this.pendingNotice()
      const reply = await this.post('/reply', {provider,model,messages:this.history,task,interrupted,allow_delegate,native:!!native,
        ...(workspace ? {workspace:workspace.snapshot} : {}),
        ...(phrases ? {phrases:true,...(this.prefs.earlyReply ? {turn} : {})} : {})},line=>{
          if (!phrases || !this.current(revision) || needsContext(line)) return
          cue?.cancel()
          this.preview(text,line)
          this.show({state:'Replying…',caption:text})
        })
        .finally(()=>{
          cue?.cancel()
          if (cue && this.playingNotice===cue) return cue.done
        })
      if (!this.current(revision)) return
      if (native) {
        if (reply.route==='freefall') {
          const current=this.workspace()
          const ok=workspace && current?.scope===workspace.scope && this.prefs.enrolled &&
            native.navigate(this.owner,workspace.scope,raw,this.history.slice(-3,-1))
          this.show({state:'Listening'})
          if (!ok) native.external(this.owner,this.prefs.enrolled ?
            'Check the Freefall connection. I didn’t send that.' : 'Turn on Voice ID to use Freefall by voice.')
          return
        }
        if (reply.route==='task' || reply.route==='chat' || reply.delegate || needsContext(reply.text)) return handoff()
      }
      if (allow_delegate && reply.delegate === true) return delegate(text,'router')
      const started=native?.timings.record(timing,'quick')
      await this.speak(reply.text, revision, this.pendingNotice(),native ? text : null,started,reply.lead)
    } catch (error) {
      if (!this.current(revision)) return
      const offline=/connection failed|timed? out|network error|failed to fetch/i.test(error?.message)
      const hint=offline ? 'Voice model connection failed. Try again when connected.' :
        'The conversation model did not answer. Check Full Duplex settings.'
      if (!native) return this.stop(hint)
      native.timings.record(timing,'failed')
      if (this.history.at(-1)?.role==='user' && this.history.at(-1).content===text) this.history.pop()
      this.hint=hint
      this.hintUntil=Date.now()+5000
      this.show({state:'Listening',caption:this.hint})
    }
  }
  midTurn(turn,data,at) {
    // Predictions can only play a neutral sound inside the same verified turn.
    // Do not wait for synthesis, advance a revision, or speak across a pause.
    if (!data.listener || !data.verified || data.quiet!==0 || data.complete!=null) return
    const valid=()=>this.current(turn.rev) && this.turn===turn && !turn.candidate && !turn.echo &&
      !turn.ended && turn.frames.length-at<=3 && !this.detector.quiet && !this.idle &&
      this.phase==='Listening' && !this.player && !this.pendingNotice() &&
      Date.now()>=(this.nextCue || 0)
    if (valid() && !turn.cued) {
      turn.cued=true
      const line=this.lastCue===cues.followup && this.cueAudio?.has('Mm-hmm.') ? 'Mm-hmm.' : cues.followup
      this.speak('',turn.rev,{line,midturn:true,valid})
    }
  }
  canCue() {
    return this.stream && !this.idle && !this.player && !this.turn && !this.detector.loud &&
      !this.pendingNotice() && Date.now() >= (this.nextCue || 0)
  }
  waitCue(move,revision) {
    if (this.prefs.predictive && !['question','followup','direct'].includes(move)) return
    const line = this.prefs.predictive ? cues.followup : cues[move]
    if (!line || (this.prefs.predictive && (this.lastCue===line || !this.cueAudio?.has(line)))) return
    // Only fill an actual wait. A ready answer invalidates unplayed synthesis.
    let waiting=true
    const {promise,resolve}=Promise.withResolvers()
    const cue={line,thinking:true,done:promise,delivered:resolve,
      valid:()=>waiting && this.current(revision) && this.canCue(),
      cancel:()=>{waiting=false;clearTimeout(timer)}}
    const timer=setTimeout(()=>{
      if (this.phase==='Replying…' && !this.queued && cue.valid()) this.speak('',revision,cue)
    },this.prefs.predictive ? 1100 : 650)
    return cue
  }
  pendingNotice() {
    if (this.holdNotices) return null
    if (this.desk) return this.desk.pending(this.owner)
    const job = this.work?.active()
    return job?.state === 'completed' && !job.announced ? job : null
  }
  notice() {
    if (!this.current() || !this.stream || this.idle || this.queued || this.turn || this.detector.loud ||
        this.player || this.phase !== 'Listening') return
    const job = this.pendingNotice()
    if (job) this.speak('', this.revision, job)
  }
  async speak(text, revision, notice=null, words=null, started=null, lead=null) {
    if (!notice?.thinking && !notice?.midturn) {
      this.draft = text || null
      if (words && text) this.preview(words,lead?.text && text.startsWith(lead.text+' ') ? lead.text : text)
      this.show({state:'Preparing audio',caption:text})
    }
    try {
      const message = {role:'assistant',content:text}
      const prefix = notice?.line ? notice.line + ' ' : 'Your background task is complete. '
      if (prefix.length + text.length > 4000) notice = null
      const content = notice ? (prefix + text).trim() : text
      if (this.desk && (words || notice?.answer)) {
        this.receipt={content,words,answer:text,offset:content.length-text.length,boundary:null}
      }
      // Web Speech always uses the OS default. For a pinned output, synthesize
      // the same local speech to WAV and select the sink before playing it.
      const split = !notice && lead?.audio && text.startsWith(lead.text+' ') ? lead.text.length : 0
      // Keep only one future sentence on the single Heart renderer. A
      // superseded long answer must not queue its entire tail before a correction.
      let boundary=split
      const rest=text.slice(split).trim()
      const parts=split && this.prefs.voice==='heart'
        ? [...new Intl.Segmenter('en',{granularity:'sentence'}).segment(rest)].map(s=>s.segment.trim())
        : [rest]
      let scheduled=split
      const prefetch=()=>{
        if (!parts.length) return null
        const part=parts.shift()
        scheduled=text.indexOf(part,scheduled)+part.length
        return this.post('/speak',{...message,content:part,voice:this.prefs.voice}).catch(()=>null)
      }
      let remainder
      let player = !split && !this.prefs.output && this.prefs.voice === 'mac' && localPlayer(content)
      if (!player) {
        if (notice?.midturn && !this.cueAudio?.has(content)) return
        const ready = !notice && lead?.audio && text===lead.text
        const result = split || ready ? lead : this.cueAudio?.get(content) ||
          await this.post('/speak', {...message,content,voice:this.prefs.voice || 'hermes'})
        if (!this.current(revision)) return
        player = new Audio(result.audio)
        if (this.prefs.output) {
          try { await player.setSinkId(this.prefs.output) }
          catch {
            if (this.current(revision)) this.stop(outputError)
            return
          }
        }
      }
      // Don't start a reply over a possible follow-up while ASR checks ownership.
      while (!notice?.midturn && this.desk && this.current(revision) && (this.turn || this.detector.loud || this.queued)) {
        await new Promise(resolve=>setTimeout(resolve,32))
      }
      if (!this.current(revision)) return
      if (notice?.valid && !notice.valid()) {
        if (notice.thinking || notice.midturn) return
        this.receipt=this.draft=null
        this.show({state:'Listening'})
        if (text) return this.speak(text,revision,null,words,started)
        this.notice()
        return
      }
      this.playingNotice = notice
      if (!text && notice?.answer) this.draft = notice.answer
      this.player = player
      if (!notice?.midturn) this.lastSpeech = content
      const current=()=>this.player===player && this.current(revision)
      player.onplaying = () => {
        if (!current()) return
        if (notice?.midturn) { this.lastCue=content; this.nextCue=Date.now()+15000 }
        if (notice?.thinking || notice?.listening) {
          if (notice.thinking) this.lastCue=content
          notice.played=true
          this.nextCue=Date.now()+6000
        }
        if (started && !notice) started()
        // ASR repair runs after first playback. It cannot delay or dispatch a turn.
        if (words && text && this.gated && this.prefs.hints && this.receipt && !this.receipt.checked) {
          this.receipt.checked=true
          const repaired=refineTranscript(words,text)
          if (repaired!==words) {
            const source=this.history.at(-1)
            if (source?.role==='user' && source.content===words) source.content=repaired
            this.receipt.words=words=repaired
            this.preview(words,this.transcript?.assistant || text)
            this.show({state:'Speaking',caption:content})
          }
        }
      }
      player.onboundary = event => {
        const i=event.charIndex
        if (!current() || !this.receipt || !Number.isInteger(i) || i<0 || i>content.length) return
        this.receipt.boundary=Math.max(this.receipt.boundary || 0,i)
        this.show({state:'Speaking',caption:content,boundary:this.receipt.boundary})
      }
      player.onended = async () => {
        if (!current()) return
        if (remainder) {
          // Reuse the chosen sink. A correction or chat switch invalidates
          // all clips. Only the complete reply owns a chat receipt.
          if (this.receipt) this.receipt.boundary=boundary
          if (words) {
            this.preview(words,text)
            this.show({state:'Speaking',caption:content})
          }
          const next = await remainder
          if (!current()) return
          if (!next?.audio) return player.onerror()
          boundary=scheduled
          remainder=prefetch()
          player.src=next.audio
          try { await player.play() } catch { if (current()) player.onerror() }
          return
        }
        if (notice?.midturn) {
          this.player=this.playingNotice=null
          return
        }
        this.lastActivity=performance.now()
        this.finishSpeech(false)
        this.draft = null
        this.playingNotice = null
        this.echoUntil = Date.now()+800
        if (notice?.delivered) notice.delivered()
        else if (notice) notice.announced = true
        if (text) {
          if (this.gated && this.desk) this.learnAnswer(text)
          else if (this.prefs.asr !== 'deepgram' || this.prefs.hints) this.vocabulary.learn(this.termScope,text)
          this.history.push(message)
          if (words && /[?]$/.test(text.trim())) {
            this.followup={message,scope:this.workspace()?.scope,until:Date.now()+30000}
          }
        }
        this.player = null
        if (notice?.thinking) return this.show({state:'Replying…'})
        this.show({state:'Listening'})
        this.notice()
      }
      player.onerror = () => {
        if (!current()) return
        if (notice?.midturn) player.onended()
        else this.stop('Playback failed. Check the selected voice.')
      }
      if (!notice?.midturn) this.show({state:'Speaking', caption:content})
      if (split) remainder=prefetch()
      await player.play()
    } catch {
      if (notice?.midturn) {
        if (this.playingNotice===notice) this.player?.onended?.()
        return
      }
      if (notice?.thinking && this.playingNotice!==notice) return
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
      utterance.onstart = ()=>this.onplaying?.()
      utterance.onboundary = e=>this.onboundary?.(e)
      utterance.onend = ()=>this.onended?.()
      utterance.onerror = ()=>this.onerror?.()
      synth.speak(utterance)
    },
    pause() {
      utterance.onboundary = utterance.onend = utterance.onerror = null
      synth.cancel()
      if (synth.paused) synth.resume()
    },
    removeAttribute() {}
  }
}

// Match the entire utterance. “Okay, but…” and “Right?” need a response.
const backchannel = text => /^(?:mm+|m+h+m+|mm?[- ]hmm?|uh[- ]?huh|hmm+|okay|ok|i see|got it|ah[,]? okay|uhum|ah[,]? sige)[,.!…]*$/i.test(text.trim())

// Smart Turn decides whether the thought sounds complete. Final words and
// recent context choose a listening cue only. They never authorize a tool.
function conversationMove(text,context,complete) {
  const words=text.trim()
  if (complete===false && !words.endsWith('?') &&
      /\b(?:about|because|and|or|but|if|we should|i was going to|kasi|pero)[,.… ]*$/i.test(words)) return 'unfinished'
  if (context && /^(?:(?:okay|ok|yeah)[, ]+)?(?:and|but|so|what about|how about|what if|paano naman|eh kung)\b|^(?:why|how|then what|bakit)[?.!]*$/i.test(words)) return 'followup'
  if (/^(?:(?:please|so)[, ]+)?(?:what|how|why|when|where|who|whose|which|is|are|do|does|did|can|could|will|would|should|ano|bakit|paano|saan|sino|kailan)\b/i.test(words) || words.endsWith('?')) return 'question'
  if (/^(?:i prefer|i mean|i meant|my preference|for context|actually|ang ibig kong sabihin)\b/i.test(words)) return 'context'
  return 'direct'
}

function needsContext(text='') {
  if (/\b(?:can|could|would) you (?:please )?(?:repeat (?:that|the last part|what you)|say that again)\b/i.test(text)) return false
  return /\b(?:i (?:don['’]t|do not) (?:know|have|see)|i (?:can['’]t|cannot|am unable to) (?:see|tell|access|check|open)|i['’]m (?:not sure|unsure|drawing a blank)|which (?:project|file|repo)|could you (?:clarify|share|provide|paste))\b/i.test(text)
}

// Fast paths only select a destination. Hermes decides whether and how to act.
function routeHint(text,busy=false,interrupted=false,shortcuts=true) {
  // Ignore conversational lead-ins only for classification. The composer
  // receives the entire committed utterance and owns native steering/queueing.
  const request=text.replace(/^(?:(?:uh+|um+|ah+|ok(?:ay)?|yeah|please)[, ]+){1,3}/i,'')
  if (/^change (?:that|it|this) to \S/i.test(request)) return busy ? 'change' : 'chat'
  if (busy && !/\?$/.test(request) &&
      /^(?:(?:an?|the) [\w -]{1,60} skill (?:for (?:this|that|it)|to (?:make|improve|update))|(?:use|apply|try) (?:the |a )?[\w -]{1,60} skill)\b/i.test(request)) return 'change'
  text=request
  if (/^(?:please )?(?:swap|reorder|replace)\s+\S.+\s+\S/i.test(text)) return 'chat'
  if (taskFrom(text) || /\b(?:this|the current|our|my|selected) (?:project|repo(?:sitory)?|codebase|workspace|chat|folder|branch)\b/i.test(text)) return 'chat'
  if (/^(?:wait[, ]+)?(?:please )?(?:make (?:it|that) (?:shorter|simpler)|say that again|repeat that)\b/i.test(text)) return null
  if (busy && /^(?:please )?update (?:the )?task\b[,:. -]+\S/i.test(text)) return 'change'
  if (busy && !interrupted && /^(?:instead|keep|make it|also|change|actually|add|include|use|just(?! (?:how|why|what|when|wondering)))\b[ ,]+\S/i.test(text)) return 'change'
  if (shortcuts && /^(?:please )?(?:run (?:the |my )?(?:tests?|build|linter)|(?:create|build|make) (?:a |an |the )?(?:website|web page|spreadsheet|file|pull request)|review (?:the |my )?(?:pull request|diff|code changes))\b/i.test(text)) return 'chat'
  return null
}

function receiptLine(text,move,correcting,previous) {
  // These describe accepted intent. Only a later Hermes result can claim success.
  const options=correcting ? [cues.context,'I’ll pass that change along.'] :
    /\b(?:review|inspect|audit)\b/i.test(text) ? ['I’ll take a look.','Let me review that.'] :
    /\b(?:write|draft|compose)\b/i.test(text) ? ['I’ll start a draft.','I’ll work on that.'] :
    /\b(?:compare|difference)\b/i.test(text) ? ['I’ll compare them.','Let me check the differences.'] :
    /\b(?:test|tests|verify|debug)\b/i.test(text) ? ['I’ll check that.','Let me look into it.'] :
    /\b(?:swap|replace|change|update|edit|move)\b/i.test(text) ? ['I’ll check that change.','Let me look at that edit.'] :
    move==='question' || move==='followup' ? [cues.checking,'I’ll look into it.'] :
    ['I’m on it.','I’ll take a look.']
  return options[0]===previous ? options[1] : options[0]
}

// Monotonic client clock. Keep anonymous measurements in this window only.
class Timings {
  rows=[]
  begin(endpoint,busy) {
    const now=performance.now()
    return {now,queue:endpoint?.queue,decode:endpoint?.decode,endpoint:endpoint?.at ?? endpoint ?? now,lastVoiced:endpoint?.lastVoiced,first:endpoint?.first,busy}
  }
  record(start,route) {
    const now=performance.now()
    const row={busy:start.busy,route,first:start.first,asr:start.now-start.endpoint,decision:now-start.now}
    if (start.queue!=null) row.queue=start.queue
    if (start.decode!=null) row.decode=start.decode
    if (start.lastVoiced!=null) row.endpoint=start.endpoint-start.lastVoiced
    this.rows.push(row)
    if (this.rows.length>256) this.rows.shift()
    return ()=>{
      if (row.playback!=null) return
      const playing=performance.now()
      row.output=playing-now
      row.playback=playing-(start.lastVoiced ?? start.endpoint)
    }
  }
  report() {
    const lines=[]
    for (const busy of [false,true]) {
      for (const route of ['quick','chat','change','failed']) {
        const rows=this.rows.filter(r=>r.busy===busy && r.route===route)
        if (!rows.length) continue
        const values=[]
        for (const [field,label] of [['first','First words'],['endpoint','Endpoint'],['asr','ASR tail'],['queue','Queue'],['decode','Final decode'],['decision','Decision'],['output','Audio startup'],['playback','To speech']]) {
          const times=rows.map(r=>r[field]).filter(Number.isFinite).sort((a,b)=>a-b)
          if (!times.length) continue
          const at=q=>Math.round(times[Math.ceil(q*times.length)-1])
          values.push(label+' '+at(.5)+(times.length>=100?' / '+at(.95):'')+' ms ('+times.length+')')
        }
        lines.push([busy?'Busy':'Idle',route,...values].join(' · '))
      }
    }
    return lines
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
    if (working(job) && !job.busy && job.failures < 6) {
      const delay = Math.min(1200 * 2 ** job.failures, 10000)
      timer = setTimeout(() => update(job,'/progress'), delay)
    }
    app.voice?.notice()
  }
  async function update(job, path) {
    if (!job || disposed || active() !== job) return
    // Cancellation may overtake a poll. Its late state must never undo the stop.
    if (job.busy && !(path === '/stop-work' && job.busy === '/progress')) return
    if (path === '/work' && (job.state !== 'starting' || !job.goal.trim())) return
    job.busy = path
    const revision = job.revision = (job.revision || 0) + 1
    const {chat,nonce,model,provider,goal} = job
    const body = path === '/work' ? {chat,nonce,goal,model,provider,dispatch:job.dispatch,
      stored_chat:job.stored,profile:job.profile} : {chat,nonce}
    if (path === '/stop-work') job.state = 'stopping'
    refresh()
    try {
      const result = await ctx.rest(path, {method:'POST',body,timeoutMs:45000})
      if (job.revision !== revision) return
      if (job.id && job.id !== result.id) throw Error('Task changed')
      Object.assign(job,result,{failures:0})
      if (result.saved && job.stored && !disposed && active() === job && host.openSession) {
        host.openSession(job.stored,{profile:job.profile,refreshInPlace:true})
          .catch(()=>{ job.refreshFailed = true; refresh() })
      }
    } catch (error) {
      if (job.revision === revision) {
        job.failures++
        job.state = /no longer available/i.test(error?.message) ? 'lost' : 'disconnected'
      }
    } finally {
      if (job.revision === revision) {
        job.busy = null
        refresh()
      }
    }
  }
  return {
    active, refresh, update,
    start(owner, goal, prefs, dispatch='explicit') {
      if (owner.key !== snapshot().key || working(active()) || !goal.trim()) return
      if (active()?.result && !active().saved) {
        app.show({state:'Listening',caption:'Copy and dismiss the unsaved result first.'})
        return
      }
      if (!active() && byChat.size >= 32) {
        app.show({state:'Listening',caption:'Dismiss a finished task before starting another.'})
        return
      }
      const job = {goal,dispatch,chat:owner.chat,stored:owner.stored,profile:owner.name,failures:0,
        nonce:crypto.randomUUID(),state:'starting',provider:prefs.workerProvider,model:prefs.workerModel}
      byChat.set(owner.key,job)
      return update(job,'/work')
    },
    dismiss(job) {
      if (active() === job && !working(job)) byChat.delete(snapshot().key)
      refresh()
    },
    dispose() { disposed=true; clearTimeout(timer); byChat.clear() }
  }
}

const prompts = [
  'My voice should sound clear at this distance.',
  'The morning light comes through the window.',
  'Please make the next answer a little shorter.',
  'Hermes, what time does the meeting begin?'
]

function VoiceID({ctx, app, status, changed, local}) {
  const [isolate,setIsolate] = useState(false)
  const [samples,setSamples] = useState([])
  const [enrolled,setEnrolled] = useState(status.enrolled && !status.reenroll)
  const [phase,setPhase] = useState('')
  const [error,setError] = useState('')
  const [capture] = useState(()=>({key:snapshot().key}))
  useEffect(()=>{ capture.closed=false; return ()=>{ capture.closed=true; capture.cancel?.() } },[capture])
  const step = samples.length
  const updating = enrolled && isolate
  const recording = !enrolled || updating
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
      stream = await openMicrophone(devices(ctx,status.profile).input)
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
        body:{profile:status.profile,samples:next,isolate}})
      if (valid()) {
        setEnrolled(result.enrolled)
        setIsolate(false)
        changed(result.enrolled,result.isolated)
        setSamples([])
      }
    } catch (e) {
      if (valid()) {
        setSamples([])
        if (e.message !== 'Cancelled') setError(!stream ?
          microphoneError(e,devices(ctx,status.profile).input) : 'Couldn’t verify your voice. Try again in a quiet room.')
      }
    } finally {
      if (capture.cancel || stream?.active) release()
      if (valid()) setPhase('')
    }
  }
  async function disable() {
    app.stop()
    setPhase('Turning off…')
    try {
      await ctx.rest('/voice-id/isolation-off',{method:'POST',body:{profile:status.profile}})
      if (!capture.closed) {changed(true,false);setError('')}
    } catch { setError('Couldn’t turn off isolation. Check the local connection.') }
    finally { if (!capture.closed) setPhase('') }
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
    h('span',null,isolate?'Read four phrases. Two voiceprints stay in this profile on your Mac. Recordings are discarded.':
      enrolled?(status.isolated?'Voice isolation is on for local Nemotron.':'Your voice is checked locally before interrupting.'):
      'Read four phrases in a quiet room. Only your voiceprint is saved on this Mac, for this profile.'),
    local && status.scicom && !enrolled && h('label',null,h('input',{type:'checkbox',
      checked:isolate,disabled:!!phase||!!step,onChange:e=>setIsolate(e.target.checked)}),' Isolate my voice'),
    recording && h('span',null,(step===3?'Check':(step+1)+' of 3')+' · “'+prompts[step]+'”'),
    h('div',{style:{display:'flex',gap:8}},
      enrolled && !updating && status.isolated && button('Turn off isolation',disable,!!phase),
      enrolled && !updating && !status.isolated && local && status.scicom &&
        button('Set up voice isolation',()=>setIsolate(true),!!phase),
      !recording ? button(phase||'Delete Voice ID',forget,!!phase) :
        button(phase||(step===3?'Verify voice':'Record phrase'),record,!!phase),
      (phase==='Listening…'||((step>0 || updating) && !phase)) && button('Cancel',()=>{
        capture.cancel?.()
        setIsolate(false)
        setSamples([])
      })),
    status.reenroll && !phase && !step && button('Delete previous Voice ID',forget),
    error && h('span',{role:'alert'},error))
}

function deviceChoices(list,kind,selected) {
  const names={'':'System default'}
  for (const device of list) {
    const id=device.deviceId
    if (device.kind!==kind || !id || id==='default' || id==='communications') continue
    names[id]=device.label || (kind==='audioinput'?'Microphone ':'Speaker ')+Object.keys(names).length
  }
  const missing=selected && !Object.hasOwn(names,selected)
  if (missing) names[selected]='Unavailable'
  return {enumOptions:Object.keys(names),optionLabels:names,disabledOptions:missing?[selected]:[]}
}

function DeviceSettings({ctx,profile,Field,app}) {
  const [selected,setSelected]=useState(()=>devices(ctx,profile))
  const [list,setList]=useState([])
  const [failed,setFailed]=useState(false)
  useEffect(()=>{
    const media=navigator.mediaDevices
    let revision=0
    async function refresh() {
      const current=++revision
      try {
        const result=await media.enumerateDevices()
        if (current===revision) {setList(result);setFailed(false)}
      } catch { if (current===revision) setFailed(true) }
    }
    media?.addEventListener('devicechange',refresh)
    refresh()
    return ()=>{revision++;media?.removeEventListener('devicechange',refresh)}
  },[])
  function row(key,label,kind) {
    const value=selected[key]
    const options=deviceChoices(list,kind,value)
    function onChange(id) {
      const next={...devices(ctx,profile),[key]:id}
      ctx.storage.set('devices.'+profile,next)
      setSelected(next)
    }
    if (Field) return h(Field,{key,schemaKey:'voice.'+key,labelOverride:label,schema:{type:'select'},
      value,onChange,...options,descriptionOverride:app.voice?'Applies to your next call.':''})
    return h('label',{key,style:{display:'grid',gap:6}},label,
      h('select',{value,onChange:e=>onChange(e.target.value)},
        options.enumOptions.map(id=>h('option',{key:id,value:id,disabled:options.disabledOptions.includes(id)},options.optionLabels[id]))))
  }
  return [row('input','Microphone','audioinput'),row('output','Audio output','audiooutput'),
    failed && h('span',{key:'error',role:'alert'},'Couldn’t list audio devices. Check microphone access.')]
}

function recognitionAdvice(result) {
  const {memory,gpu,remote,suggested}=result
  const readings=[memory==null ? null : memory ? 'High memory pressure' : 'Normal memory pressure',
    gpu==null ? null : 'GPU '+gpu+'%',remote ? titanModels.get(remote)+' available on Titan' : 'Titan unavailable']
  const label=suggested==='nemotron' ? 'local Nemotron' : titanModels.get(suggested)
  return readings.filter(Boolean).join(' · ')+'. '+(label ? 'Suggested for your next call — '+label+'.' :
    'Check your local model and Voice ID.')
}

function RecognitionCheck({ctx,app}) {
  const [advice,setAdvice]=useState('')
  const [busy,setBusy]=useState(false)
  async function check() {
    if (app.voice || busy) return
    setBusy(true)
    setAdvice('')
    let live
    try {
      const owner=snapshot()
      const route=await localRoute(owner)
      if (owner.name!=='default' || (route.targetProfile || owner.name)!=='default') return
      live=await LiveStream.connect(ctx)
      if (!live) throw Error()
      const result=await live.request('/recognition',{profile:'default'})
      if (snapshot().key===owner.key) setAdvice(recognitionAdvice(result))
    } catch {
      setAdvice('Couldn’t check recognition. Make sure Live is idle and the local helper is running.')
    } finally {
      live?.close()
      setBusy(false)
    }
  }
  return h('div',null,h('button',{type:'button',disabled:busy || !!app.voice,onClick:check},
    busy ? 'Checking…' : 'Check Mac and Titan'),advice && h('p',{role:'status'},advice))
}

function Settings({ctx, app}) {
  const profile = useValue(host.state.focusedSessionProfile || host.state.profile) || snapshot().name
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
  if (info) try { prepare(info,prefs,true) } catch (e) { warning = e.message }
  return h('section',{style:{display:'grid',gap:18,maxWidth:520,padding:16,fontSize:14}},
    !app.nativeTalk && h('p',{role:'alert'},'This Desktop build needs the Full Duplex voice provider integration.'),
    !app.nativeTalk && h(DeviceSettings,{ctx,profile,app,key:profile}),
    select('Conversation model','talker',models),
    h('label',null,h('input',{type:'checkbox',checked:!!prefs.shortcuts,
      onChange:e=>save('shortcuts',e.target.checked)}),
      ' Send clear build, review and test requests straight to Hermes chat'),
    select('Recognition','asr',[
      ['hermes','Hermes' + (info?.status.stt ? ' · ' + info.status.stt : '')],
      ['whisper','Local Whisper · English'],
      ['deepgram','Deepgram Nova-3 · Cloud · English and Tagalog'],
      ['nemotron','Nemotron streaming · English only'],
      ['parakeet','Local Parakeet · English only'],
      ...Array.from(titanModels,([key,label])=>[key,'SCL-Titan · '+label])]),
    profile==='default' && (prefs.asr==='nemotron' || titanModels.has(prefs.asr)) &&
      h(RecognitionCheck,{ctx,app,key:JSON.stringify([profile,connection,chat,prefs.asr])}),
    titanModels.has(prefs.asr) && h('p',null,'Voice ID checks speech on this Mac before audio goes to SCL-Titan.'),
    titanModels.has(prefs.asr) && prefs.asr!=='titan-whisper' && prefs.hints &&
      h('label',null,h('input',{type:'checkbox',checked:prefs.titanHints===true,
        onChange:e=>save('titanHints',e.target.checked)}),' Share up to eight project names and phrases with SCL-Titan'),
    prefs.asr==='nemotron' && h('label',null,h('input',{type:'checkbox',
      checked:prefs.taglish===true,onChange:e=>save('taglish',e.target.checked)}),
      ' Help with Taglish spelling · experimental, English speech model'),
    prefs.asr==='nemotron' && prefs.taglish && h('label',null,h('input',{type:'checkbox',
      checked:prefs.taglishCheck===true,onChange:e=>save('taglishCheck',e.target.checked)}),
      ' Check Taglish pronunciation with local Whisper Base during pauses'),
    prefs.asr==='nemotron' && prefs.voice==='heart' && h('label',null,h('input',{type:'checkbox',
      checked:prefs.earlyReply===true,onChange:e=>save('earlyReply',e.target.checked)}),
      ' Prepare answers during pauses · sends provisional speech text to Qwen and may cost extra'),
    prefs.asr === 'deepgram' && h('label',null,h('input',{type:'checkbox',
      checked:prefs.cloudHints===true,onChange:e=>save('cloudHints',e.target.checked)}),
      ' Send up to 12 recent project terms to Deepgram'),
    (prefs.asr === 'nemotron' || titanModels.has(prefs.asr)) && h('label',null,h('input',{type:'checkbox',
      checked:prefs.hints,onChange:e=>save('hints',e.target.checked)}),
      ' Correct project terms locally from this chat and recent speech'),
    streamingASR(prefs.asr) && info?.status.enrolled && select('Pause after inactivity · say “Hermes” to resume','idle',
      [['0','Never'],['30','30 seconds'],['120','2 minutes'],['300','5 minutes']]),
    streamingASR(prefs.asr) && (info?.status.semantic
      ? h('label',null,h('input',{type:'checkbox',checked:prefs.semanticTurns!==false,
        onChange:e=>save('semanticTurns',e.target.checked)}),' Use semantic turn detection')
      : h('label',null,h('input',{type:'checkbox',
      checked:!!prefs.adaptive,onChange:e=>save('adaptive',e.target.checked)}),
      ' Adjust pause length to the sentence')),
    streamingASR(prefs.asr) && ['mac','heart'].includes(prefs.voice) && info?.status.enrolled &&
      info.status.semantic && prefs.semanticTurns!==false && h('label',null,h('input',{type:'checkbox',
        checked:prefs.predictive===true,onChange:e=>save('predictive',e.target.checked)}),
      ' Predictive listening · experimental English'),
    select('Playback','voice',[
      ['hermes','Hermes' + (info?.status.tts ? ' · ' + info.status.tts : '')],
      ['mac','macOS system voice'],['heart','Kokoro Heart · MLX']]),
    app.timings.rows.length>0 && h('details',null,
      h('summary',{style:{cursor:'pointer'}},'Voice timings'),
      h('p',null,'Median from this window. The 95th percentile appears at 100 samples. To speech runs from the last detected speech frame to playback start. It excludes acknowledgments.'),
      ...app.timings.report().map(line=>h('p',{key:line},line))),
    warning && h('p',{role:'alert'},warning),
    info && (info.status.enrolled || (streamingASR(prefs.asr) && info.status.speaker)) &&
      h(VoiceID,{ctx,app,status:info.status,local:prefs.asr==='nemotron',key:connection+':'+profile+':'+chat+':'+prefs.asr,
        changed:(enrolled,isolated=false)=>setInfo(old=>old && ({...old,status:{...old.status,enrolled,isolated,reenroll:false}}))}),
    h('div',null,h(Button,{variant:'outline',size:'sm',onClick:()=>{
      const owner=snapshot()
      app.vocabulary.clear(owner.scope)
      app.vocabulary.clear(owner.key)
      if (app.voice?.owner.key===owner.key) {
        app.voice.localTerms=[]
        app.voice.phrases=[]
        app.voice.spelled=[]
        app.voice.corrections=[]
        app.voice.termsEpoch=(app.voice.termsEpoch || 0)+1
      }
    }},
      'Clear project terms')))
}

function useVoice(app) {
  const [state,set] = useState(app.state)
  useEffect(()=>{app.listeners.add(set); set(app.state); return ()=>{app.listeners.delete(set)}},[app])
  return state
}

function voiceProvider(app,ctx) {
  const key=()=> 'talk.' + audioProfile(snapshot())
  const active=()=>Boolean(app.state.state || app.state.checking)
  return {
    name:'Full Duplex',
    renderAccessory() { return h(ComputerLink,{app,ctx}) },
    onWindowVisibility(hidden) {
      app.hidden=hidden
      app.panel?.mirror()
    },
    bindProgress(session,read) {
      const source=app.progress={session,read}
      return ()=>{ if (source===app.progress) app.progress=null }
    },
    renderTranscript(sessionId,storedId,Rows) {
      return Rows ? h(LiveLine,{app,sessionId,storedId,Rows}) : null
    },
    renderSettings(Field) {
      const owner=snapshot()
      const profile=audioProfile(owner)
      return h('div',null,h(DeviceSettings,{key:profile,ctx,profile,Field,app}),
        remoteChat(owner) ? h('p',null,'Audio stays on this Mac. Change models on the local profile.') :
          h(Settings,{key:owner.scope,ctx,app}))
    },
    matches({connectionId,profile}) {
      const owner=snapshot()
      return !!owner.connection && (!connectionId || connectionId===owner.connection) &&
        (!profile || profile===owner.name)
    },
    // The level meter notifies subscribers on every frame. During a call
    // ownership is already known, so leave profile storage alone.
    enabled:()=>active() || (ctx.storage.get(key(),null) ?? Boolean(preferences(ctx,audioProfile(snapshot())).talker)),
    setEnabled(value) {
      if (!value) app.stop()
      ctx.storage.set(key(),value)
      app.show(app.state)
    },
    active,
    subscribe(fn) {
      app.listeners.add(fn)
      return ()=>app.listeners.delete(fn)
    },
    toggle:sessionId=>{
      if (active()) return app.stop()
      if (!sessionId || sessionId===snapshot().chat) return app.check()
    }
  }
}

function Controls({app}) {
  return h('button',{type:'button','aria-label':'End call',title:'End call',onClick:()=>app.stop(),
    style:{display:'grid',placeItems:'center',width:30,height:30,borderRadius:15,flexShrink:0,
      border:'none',cursor:'pointer',background:'var(--ui-text, #666)',color:'var(--ui-bg, white)'}},
    h('svg',{width:18,height:18,viewBox:'0 0 24 24',fill:'currentColor','aria-hidden':true},
      h('rect',{x:6,y:6,width:12,height:12,rx:2})))
}

function speechText(text,boundary) {
  if (!Number.isInteger(boundary)) return text
  return h('span',null,text.slice(0,boundary),h('span',{style:{opacity:0.54}},text.slice(boundary)))
}

function LiveLine({app,sessionId,storedId,Rows}) {
  const {boundary,state,caption}=useVoice(app)
  const line=app.voice?.lineFor(sessionId,storedId,state==='Speaking' && caption)
  if (!line) return null
  const assistant=line.assistant || (state==='Speaking' && caption)
  return h(Rows,{user:line.user,assistant:assistant ? speechText(assistant,boundary) : null})
}

function Strip({app}) {
  const inline=app.nativeTalk && (app.voice?.transcript || app.state.state==='Speaking')
  const {error, state, caption, boundary, checking, local, level=0} = useVoice(app)
  if (!error && !state && !checking) return null
  // The native waveform and caption already show who's speaking.
  if (app.nativeControls && inline && state==='Speaking' && caption && !error) return null
  return h('div',{style:{display:'flex',alignItems:'center',gap:10,padding:'8px 12px',fontSize:13}},
    state==='Listening' && h('span',{'aria-hidden':true,style:{display:'flex',alignItems:'center',height:18,gap:2}},
      [6,14,10,16,7].map((height,i)=>h('i',{key:i,style:{width:2,borderRadius:2,
        background:'currentColor',height:3+height*level,transition:'height 80ms'}}))),
    h('span',{role:error?'alert':'status',style:{flex:1,overflowWrap:'anywhere'}},
      error || (!inline && caption && speechText(caption,boundary)) || state || 'Connecting…'),
    app.nativeTalk && !app.nativeControls && (state || checking) && h(Controls,{app}),
    local && h(Button,{size:'sm',onClick:()=>app.useLocal()},'Use once'),
    error && h(Button,{size:'sm',variant:'ghost',onClick:()=>app.stop()},'Dismiss'))
}

// The host owns the transcript, queue, steering and child roster. We only
// submit finalized speech and track public updates from chats visited in Live.
function nativeDesk(app) {
  const chats = new Map()
  const listeners = new Set()
  const repaint = () => listeners.forEach(fn=>fn())
  function watch(owner) {
    const id = owner.stored || owner.chat
    const item = chats.get(id) || {children:new Set(),since:Date.now()/1000,row:0}
    if (item.owner?.chat!==owner.chat || !item.run) item.run={}
    chats.delete(id)
    chats.set(id,Object.assign(item,{owner}))
    if (chats.size > 32) chats.delete(chats.keys().next().value)
  }
  function find(id) {
    if (!id) return
    return chats.get(id) || [...chats.values()].find(item=>item.owner.chat===id)
  }
  const writes=new Map()
  let queued=0
  function save(voice,body) {
    if (queued>=24) {
      voice.hint='Chat storage is busy. This exchange was not saved.'
      voice.hintUntil=Date.now()+5000
      return
    }
    queued++
    const key=voice.owner.key
    const previous=writes.get(key)
    const run=()=>writeExchange(voice,body,()=>writes.get(key)===pending)
    const pending=(previous ? previous.then(run) : run()).finally(()=>{
      queued--
      voice.live?.saves?.delete(pending)
      if (writes.get(key)===pending) writes.delete(key)
    })
    if (voice.live) (voice.live.saves ??= new Set()).add(pending)
    writes.set(key,pending)
    return pending
  }
  async function writeExchange(voice,body,isLast) {
    const {owner,ctx}=voice
    if (owner.draft || voice.prefs.route?.mode==='remote') return
    const item=find(owner.chat)
    const chat=owner.stored
    try {
      if (!chat) throw Error('No stored chat')
      for (let attempt=0;attempt<34;attempt++) {
        const delay=attempt ? Math.min(500 * 2**(attempt-1),10000) : 0
        if (delay) await new Promise(resolve=>setTimeout(resolve,delay))
        const active=snapshot()
        if (active.name!==owner.name || active.connection!==owner.connection) return
        const payload={...body,profile:owner.name,chat}
        const response=voice.live ? await voice.live.request('/exchange',payload) :
          await ctx.rest('/exchange',{method:'POST',timeoutMs:8000,body:payload})
        if (response.busy) {
          if (!attempt && voice.current()) {
            voice.hint='Saving after the current chat turn.'
            voice.hintUntil=Date.now()+2500
          }
          continue // Only an explicit pre-write refusal is retryable.
        }
        if (!response.row) throw Error('No receipt')
        if (item) item.saved=[...(item.saved || []).slice(-15),response.row]
        if (isLast() && gatewayReady() && snapshot().key===owner.key && !host.state.busyBySession?.get()?.[owner.chat]) {
          host.openSession?.(chat,{profile:owner.name,refreshInPlace:true})?.catch(()=>{})
        }
        return
      }
    } catch { /* An uncertain write is never resubmitted. */ }
    if (voice.current()) {
      voice.hint='Couldn’t confirm this reply was saved. Check the chat.'
      voice.hintUntil=Date.now()+5500
    }
  }
  // Bind at voice onset. A child or pending summary alone is not a running turn.
  function turnTarget(owner) {
    if (!host.state.busyBySession?.get()?.[owner.chat]) return
    return find(owner.chat)?.run
  }
  async function interrupt(owner,target) {
    if (!target || target!==turnTarget(owner) || owner.key!==snapshot().key)
      return target ? 'That turn ended or changed.' : 'No active turn in this chat.'
    const route=app.voice?.prefs.route
    if (!gatewayReady() || !route) return 'Hermes disconnected. The turn may still be running.'
    try {
      const result=await host.requestProfile(route,'session.interrupt',
        {session_id:owner.chat,hold_queue:true,...target},8000)
      if (result?.hold_stored===false) return 'The queue may resume after a restart.'
    } catch { return 'Couldn’t confirm the stop. Check the chat.' }
  }
  function submit(owner,text) {
    if (!gatewayReady() || !owner.chat || owner.key!==snapshot().key || !text.trim() || /^\s*\//.test(text)) return false
    try {
      return host.composer.submit(owner.stored || owner.chat,text) === true
    } catch { return false }
  }
  function acknowledge(owner,line,correcting) {
    const item=find(owner.chat)
    item.question=null
    item.since=Date.now()/1000
    if (correcting) {
      item.correction={turn:item.turn,children:new Set(item.children)}
      item.token=item.update=null
      item.result=''
    }
    // Let a fast answer replace the filler. The mic loop revisits pending notices.
    const after=Date.now()+(correcting ? 0 : 400)
    item.ack=line && {kind:'ack',text:line,revision:app.voice.revision,after,
      expires:after+(correcting ? 6000 : 1800)}
    item.updating=true
    repaint()
    app.voice.notice()
  }
  function decision(owner,text) {
    if (!/^(yes|no|yes please|no thanks|oo|hindi)[.!?]*$/i.test(text)) return
    const item=find(owner.chat)
    if (item?.input) return 'blocked'
    if (item?.question>Date.now()) return 'answer'
    return 'unbound'
  }
  // Reuse Desktop's GPT-Live progress snapshot. No extra model call, prompt,
  // transcript write or tool output, including when voice joins mid-turn.
  function snapshotProgress(owner,checkIn=true) {
    const source=app.progress
    if (!source || source.session!==owner.chat || owner.key!==app.owner?.key ||
        owner.key!==snapshot().key) return
    const value=source.read()
    if (!value) return
    if (value.waiting) return 'I need your input in the chat.'
    const {todo,tool}=value
    // Strip private spans before choosing a sentence. A raw tool count
    // says nothing about how close the job is to being done.
    const line=publicUpdate(value.commentary).split(/(?<=[.!?])\s+/).at(-1)
    if (line && plainSpeech(line) && /[.!?]$/.test(line)) return line
    const step=publicUpdate(todo?.current)
    const count=todo?.done>0 && todo.done<todo.total ? 'I’ve finished '+todo.done+' of '+todo.total+' steps. ' : ''
    if (step && plainSpeech(step)) return count+'I’m on “'+step.replace(/[.!?]$/,'')+'” now.'
    if (tool && !tool.startsWith('using ') && plainSpeech(tool)) return count+'I’m '+tool+'.'
    if (count) return count.trim()
    if (checkIn) return 'I’m still working on your request.'
  }
  function progress(now=Date.now(),joining=false) {
    const voice=app.voice
    if (!voice?.current() || voice.idle || !app.owner) return
    const item=find(app.owner.chat)
    if (!item || item.finished || item.token || item.input || item.update || item.ack || item.external) return
    if (!joining && (now<(item.nextProgress || Infinity) || now<(app.quietAt || 0)+12000 ||
        voice.player || voice.turn || voice.detector.loud || voice.phase!=='Listening')) return
    const line=snapshotProgress(app.owner,joining) ||
      (joining && item.children.size ? 'I’m still working on that in the background.' : null)
    if (!line || item.lastProgress===line || item.last?.endsWith(line)) return
    item.lastProgress=line
    item.nextProgress=now+20000
    item.progress={kind:'progress',text:line}
    voice.notice()
  }
  function join() {
    // The gateway can finish a turn while the microphone is still opening.
    // Release that reply before considering a possibly older progress snapshot.
    if (!app.voice?.idle) resume()
    const item=app.owner && find(app.owner.chat)
    if (item && !item.finished && app.progress?.session===app.owner.chat && app.progress.read()) {
      item.finished=false
      item.updating=true
      item.nextProgress=Date.now()+12000
      progress(Date.now(),true)
    }
  }
  function context(owner) {
    const item=find(owner.chat)
    if (!item || owner.key!==app.owner?.key) return null
    const status=!item.finished && snapshotProgress(owner)
    const busy=status || item.updating || item.children.size || host.state.busyBySession?.get()?.[owner.chat]
    if (!busy && !item.result && !item.failed) return null
    return {state:busy?'running':item.failed?'failed':'completed', result:status || item.result || ''}
  }
  // A brief has one public source message and no conversational history.
  function resume() {
    for (const item of chats.values()) {
      const note=item.update
      if (!note?.deferred) continue
      item.last=''
      publish(item,note.kind,note.deferred)
    }
  }
  // Each newer result replaces any earlier brief still in flight.
  async function publish(item,kind,raw) {
    const voice=app.voice
    const here=app.owner?.key===item.owner.key
    const text=publicUpdate(raw)
    if (text && item.last===text && item.failed===(kind==='failed')) return
    if (here && kind==='reply' && text) voice?.learnAnswer(text)
    if (kind==='progress' && !importantUpdate(text)) {
      item.result=text.slice(0,1500)
      return
    }
    item.question=null
    item.progress=item.ack=null
    item.last=text
    item.kind=kind
    item.failed=kind==='failed'
    item.result=text.slice(0,1500)
    // The parent can repeat its public check-in as it releases a child.
    // A queued line is still owed until playback actually starts.
    if (here && kind!=='failed' && text && text===item.lastProgress &&
        (text===item.heardProgress || voice?.playingNotice?.line===text)) {
      item.token=item.update=null
      repaint()
      return
    }
    if (!voice || (text && (voice.idle || !voice.current()))) {
      item.token=null
      item.update={kind,deferred:text}
      repaint()
      return
    }
    const token=item.token={}
    item.update=null
    let line=text
    if (text && (!here || !plainSpeech(text))) {
      repaint()
      const {provider,model}=voice.prefs
      try {
        const reply=await voice.post('/reply',{provider,model,native:true,brief:kind,
          messages:[{role:'user',content:text}]})
        line=publicUpdate(reply.text)
        if (!line || line.length>600 || /\[\[|[\\$`]/.test(line)) throw Error('Invalid speech')
      } catch {
        line=kind==='failed' ? 'I hit a problem. Can you check the details in the chat?' :
          'I left the details in the chat.'
      }
      if (item.token!==token || find(item.owner.chat)!==item || !app.voice || app.voice.stopped) return
    }
    item.token=null
    item.update={kind,text:line,question:/[?]$/.test(text)}
    repaint()
    app.voice.notice()
  }
  function event(e) {
    if ((!app.voice && !app.state?.checking) || app.voice?.stopped || e.replayed) return
    const item = find(e.session_id)
    if (!item || (e.connectionId && item.owner.connection!==e.connectionId) ||
        (e.profile && item.owner.name!==e.profile)) return
    const p = e.payload || {}
    if (e.type==='session.info' || e.type==='session.title') {
      item.label = (p.title || p.project?.name || item.label || '').slice(0,64)
      return
    }
    if (e.seq != null) {
      const epoch = e.replay_epoch ?? e.replayEpoch
      if (epoch===item.epoch && e.seq<=item.seq) return
      item.epoch = epoch
      item.seq = e.seq
    }
    const failed=['error','failed','timeout'].includes(p.status)
    switch (e.type) {
      case 'message.start':
        if (p.turn_id && item.turn===p.turn_id) break
        item.turn=p.turn_id
        const generation=e.execution_generation ?? p.execution_generation
        item.run=Number.isInteger(generation) ? {execution_generation:generation} : {}
        item.since=Date.now()/1000
        item.awaiting=0
        item.token=item.update=item.question=item.progress=null
        item.last=item.lastProgress=item.heardProgress=item.result=''
        item.failed=item.finished=false
        item.nextProgress=Date.now()+12000
        item.updating=true
        break
      case 'subagent.start':
      case 'subagent.progress':
        item.children.add(p.subagent_id)
        if (item.updating) return
        item.updating=true
        break
      case 'subagent.complete':
        item.children.delete(p.subagent_id)
        if (item.correction?.children.has(p.subagent_id) && app.owner?.key===item.owner.key) {
          app.voice.hint='The task ended. Check whether your change was included.'
          app.voice.hintUntil=Date.now()+5000
        }
        // Hermes follows the child event with its public, user-facing reply.
        item.updating=false
        item.awaiting=Date.now()+30000
        if (failed) item.failed=true
        break
      case 'clarify.request':
      case 'approval.request':
        item.progress=item.ack=null
        item.question=null
        item.input = {kind:'input',id:p.prompt_id}
        break
      case 'request.cancel':
      case 'approval.cancelled':
      case 'approval.settled':
      case 'clarify.settled':
        if (item.input && (!p.prompt_id || item.input.id===p.prompt_id)) item.input = null
        break
      case 'message.interim':
      case 'message.complete':
      case 'background.complete': {
        const interim=e.type==='message.interim'
        const turn=p.turn_id || p.persisted_turn?.turn_id
        if (turn && item.turn && turn!==item.turn) break
        if (!interim) {
          item.run=item.progress=null
          item.finished=true
        }
        if (item.correction?.children.size && item.correction.turn && (turn || item.turn)===item.correction.turn && !failed) {
          if (!interim) {
            item.updating=false
            item.row=Math.max(item.row,p.persisted_turn?.final_assistant_row_id || 0)
            item.awaiting=Date.now()+30000
          }
          break
        }
        if (!interim) item.correction=null
        item.updating=interim
        if (p.paused || ['interrupted','cancelled'].includes(p.status) || p.partial) {
          item.token=item.update=item.ack=null
          break
        }
        if (!interim) {
          item.awaiting=0
          const row=p.persisted_turn?.final_assistant_row_id || 0
          if (row && row<=item.row) break
          item.row=Math.max(item.row,p.text || failed ? row : row-1)
        }
        if (interim && app.owner?.key!==item.owner.key) break
        if (!p.text && !failed) {
          item.awaiting=Date.now()+30000
          break
        }
        repaint()
        return publish(item,failed?'failed':interim?'progress':'reply',p.text)
      }
      default:return
    }
    repaint()
    app.voice?.notice()
  }
  // Recover a missed terminal event without replaying history on Live start.
  async function sync(onlyBusy=false) {
    const voice=app.voice, route=voice?.prefs.route
    if (!gatewayReady() || !voice?.desk || !route || !voice.current()) return
    const current=find(app.owner.chat)
    const busy=item=>item.updating || item.children.size || item.awaiting>Date.now() ||
      host.state.busyBySession?.get()?.[item.owner.chat]
    // One extra transcript at most per tick. Rotate through active background work.
    const others=[...chats.values()].filter(item=>item!==current && busy(item) && !item.syncing)
    const other=others.sort((a,b)=>(a.checked || 0)-(b.checked || 0))[0]
    await Promise.all([current && (!onlyBusy || busy(current)) && recover(current,voice,route,!onlyBusy),
      other && recover(other,voice,route)])
  }
  async function recover(item,voice,route,joining=false) {
    if (item.syncing || item.owner.draft) return
    const owner=item.owner
    item.checked=Date.now()
    const id=owner.stored || owner.chat
    item.syncing=true
    const seq=item.seq
    try {
      const [transcript,roster]=await Promise.all([
        host.requestProfile(route,'session.transcript',{session_id:id,limit:6,order:'latest'},8000),
        host.requestProfile(route,'subagent.list',{session_id:owner.chat},8000).catch(()=>null)
      ])
      if (app.voice!==voice || !voice.current() || seq!==item.seq || transcript.session_id!==id) return
      if (roster?.subagents) item.children=new Set(roster.subagents
        .filter(child=>['running','queued'].includes(child.status)).map(child=>child.subagent_id))
      const row=transcript.rows?.findLast(r=>r.role==='assistant' && r.text && !item.saved?.includes(r.row_id) && !r.tool_calls?.length &&
        (!r.display_kind || r.display_kind==='message'))
      if (row && row.row_id>item.row) {
        item.row=row.row_id
        if (row.timestamp>=item.since)
          return await event({type:'message.complete',session_id:owner.chat,payload:{text:row.text}})
      }
      // The parent may have yielded the composer before voice connected.
      // The existing roster read is enough. Never narrate a child's private goal.
      if (joining && item.children.size && !item.updating && !item.lastProgress)
        progress(Date.now(),true)
    } catch { /* The live subscription remains authoritative while reconnecting. */ }
    finally { item.syncing=false }
  }
  function pending(owner) {
    for (const key of ['input','update','external','ack','progress']) {
      for (const item of chats.values()) {
        const note = item[key]
        if (!note || note.deferred) continue
        if (key==='ack') {
          if (note.revision!==app.voice.revision || Date.now()>note.expires) {item.ack=null;continue}
          if (Date.now()<note.after) continue
        }
        const here = item.owner.key===owner.key
        const place = here ? 'this chat' : item.label || item.owner.label || 'another chat'
        if ((key==='ack' || key==='progress') && !here) continue
        const line = here && note.text ? note.text :
          (key==='update' || key==='external') && note.text ? place+' — '+note.text :
          note.kind==='input' ? 'I need your input in ' + place + '.' :
          note.kind==='failed' ? 'Something needs attention in ' + place + '.' :
          'I’ve left a reply in ' + place + '.'
        const valid=()=>item[key]===note
        return {line,valid,answer:here && key==='update' ? note.text : null, delivered(finished=true) {
          if (!valid()) return
          if (key==='progress') item.heardProgress=note.text
          if (finished && here && note.question && /[?]$/.test(line)) item.question=Date.now()+30000
          item[key]=null
          repaint()
        }}
      }
    }
  }
  return {
    watch,submit,event,pending,context,acknowledge,sync,progress,join,save,decision,resume,turnTarget,interrupt,timings:app.timings,
    device(owner,raw,enrolled) { return app.panel?.device(owner,raw,enrolled) },
    hasQuestion(owner) { return find(owner.chat)?.question>Date.now() },
    workspace(owner) { return app.panel?.workspace?.(owner) },
    navigate(owner,scope,raw,history) {
      if (find(owner.chat)?.input) return false
      return app.panel?.navigate(owner,scope,raw,history)
    },
    freefall(owner,raw) {
      return app.panel?.linked() && app.panel.owner?.key===owner.key && /\bfree ?fall\b/i.test(raw)
    },
    external(owner,line) {
      const item=find(owner.chat)
      if (!item || item.owner.key!==owner.key || !app.voice?.current()) return
      item.external={kind:'external',text:line.slice(0,400)}
      app.voice.notice()
    },
    roster() {
      return [...chats.values()].map(({owner,label,input,update,token,seq,epoch,updating,since,row,children,awaiting,saved,turn})=>({
        owner,label,input,since,children,seq,epoch,updating,saved,turn,
        row:update || token ? 0 : row, awaiting:update || token ? Date.now()+30000 : awaiting
      }))
    },
    restore(roster) {
      for (const item of roster) {
        const {owner}=item
        if (owner.name!==app.owner.name || owner.connection!==app.owner.connection) continue
        const id=owner.stored || owner.chat
        chats.set(id,{...item,owner:chats.get(id)?.owner || owner})
      }
      repaint()
      app.voice.notice()
      sync(true)
    },
    leave(owner) {
      const item=find(owner.chat)
      if (!item) return
      item.question=item.ack=item.progress=null
      item.result=''
    },
    lit(id) {
      const item=find(id)
      return !!(item?.updating || item?.token || item?.input || item?.update)
    },
    subscribe(fn) { listeners.add(fn);return ()=>listeners.delete(fn) },
    clear() { chats.clear();repaint() }
  }
}

function importantUpdate(text) {
  return /[?]|\b(?:blocked|failed|cannot|can’t|missing|need your|changed|instead|requires|ready|found|discovered|problem|conflict)\b/i.test(text)
}

function publicUpdate(raw) {
  if (typeof raw!=='string') return ''
  const clean=raw.replace(/<(think|thinking|analysis|reasoning)\b[^>]*>[\s\S]*?(?:<\/\1>|$)/gi,'')
    .replace(/^\s*MEDIA:.*$/gim,' ').replace(/```[\s\S]*?(?:```|$)/g,' ')
    .replace(/https?:\/\/\S+|\/(?:Users|home|var|tmp)\/\S+/g,' ')
    .replace(/(?:bearer\s+|(?:token|api[_-]?key|secret|password)\s*[:=]\s*)\S+/gi,'[redacted]')
    .replace(/\s+/g,' ').trim()
  if (clean.length<=1500) return clean
  // Keep the outcome and closing decision within the same context budget.
  const head=clean.slice(0,720).replace(/\s+\S*$/,'')
  const tail=clean.slice(-720).replace(/^\S*\s+/,'')
  return head+' […] '+tail
}

function plainSpeech(text) {
  return text.length<=100 && !/[<>{}\[\]#*_`$\\^=|]|\b(?:ERROR|WARN|Exception|Traceback|[Ss]ubagent|[Dd]elegate)\b/.test(text)
}

function Glow({app}) {
  const {sessionId}=useChatOverlay()
  const [,setTick]=useState(0)
  useEffect(()=>app.desk.subscribe(()=>setTick(n=>n+1)),[app])
  return h('div',{'aria-hidden':true,style:{
    position:'absolute',inset:0,pointerEvents:'none',borderRadius:12,
    boxShadow:'inset 0 0 26px 1px rgba(118,128,255,0.18)',
    opacity:app.desk.lit(sessionId)?1:0,transition:'opacity 220ms ease-out'}})
}

// Lifecycle and captions travel independently of the voice socket and its speaker lease.
class FreefallPanel {
  serial=0
  requestId=0
  note=''
  generation=0
  status=''
  listeners=new Set()
  constructor(app) { this.app=app }
  set(status) {
    this.status=status
    this.feedback('')
  }
  close(status='') {
    this.waiting=false
    this.pending=this.owner=this.task=this.observed=this.apps=this.request=null
    this.recent=this.context=''
    this.auto=this.enabled=false
    this.records.clear()
    this.generation++
    this.stream?.close()
    this.stream=this.last=null
    this.set(status)
  }
  // The talker selects the destination. Only final spoken words cross as a request.
  scope=Math.floor(Math.random()*2**48)
  records=new Map()
  linked() { return this.status==='Linked' || this.status==='Opened' }
  send(packet) {
    const ws=this.stream?.ws
    if (ws?.readyState!==1 || ws.bufferedAmount>32768) return false
    try { ws.send(JSON.stringify(packet)); return true } catch { return false }
  }
  record(owner) {
    let record=this.records.get(owner.key)
    if (!record) {
      if (this.records.size>=24) this.records.delete(this.records.keys().next().value)
      this.records.set(owner.key,record={owner})
    }
    record.owner=owner
    return record
  }
  follow(owner) {
    if (this.importKey && this.importKey!==owner.key) {
      this.pending=this.importKey=null
      this.feedback('')
    }
    if (owner.name!=='default' || remoteChat(owner)) return this.close()
    if (!this.linked() || (this.owner?.key===owner.key && this.owner?.chat===owner.chat)) return
    this.scope++
    this.apps=this.request=null
    this.recent=this.context=''
    this.owner=owner
    this.last=null
    this.mirror(false)
    this.send({op:'focus',scope:this.scope,chat:owner.chat || '',stored:owner.stored || '',
      label:owner.label || (owner.draft?'New chat':'Hermes')})
    this.mirror()
  }
  async loadContext(owner,scope) {
    if (!owner.stored || !host.profileRoutes || !host.requestProfile) return
    try {
      const route=await localRoute(owner)
      const result=await host.requestProfile(route,'session.transcript',
        {session_id:owner.stored,limit:6,order:'latest'},5000)
      if (!this.apps || result?.session_id!==owner.stored || scope!==this.scope || owner.key!==this.owner?.key ||
          owner.key!==snapshot().key) return
      this.recent=result.rows.filter(row=>['user','assistant'].includes(row.role) &&
        (!row.display_kind || row.display_kind==='message') && !row.tool_calls?.length &&
        typeof row.text==='string' && !credential.test(row.text))
        .slice(-2).map(row=>row.role+': '+publicUpdate(row.text).slice(0,180)).join('\n')
      this.syncContext()
    } catch { /* A new local chat can start with just its project name. */ }
  }
  syncContext(history=[]) {
    if (!this.apps || !this.owner) return
    const live=history.filter(m=>!credential.test(m.content)).map(m=>
      m.role+': '+publicUpdate(m.content).slice(0,160))
    const job=this.app.desk?.context?.(this.owner)?.result
    const label=publicUpdate(this.owner.label).slice(0,64)
    this.context=[label && !credential.test(label) ? 'Project: '+label : '', ...live,
      job && !credential.test(job) ? publicUpdate(job).slice(0,160) : '',this.recent]
      .filter(Boolean).join('\n').slice(0,720)
    this.send({op:'context',scope:this.scope,text:this.context})
  }
  workspace(owner) {
    if (!this.linked() || this.owner?.key!==owner.key || owner.key!==snapshot().key ||
        this.status!=='Opened' || !this.apps) return
    const snapshotText=JSON.stringify({apps:this.apps,session:this.context,
      task:this.task && {title:publicUpdate(this.task.title),status:this.task.status}})
    return {scope:this.scope,apps:this.apps,snapshot:snapshotText.slice(0,1200)}
  }
  navigate(owner,scope,raw,history) {
    if (this.workspace(owner)?.scope!==scope || this.waiting || !raw || raw.length>400 ||
        /[\r\n]/.test(raw) || credential.test(raw)) return false
    this.syncContext(history)
    this.request=++this.requestId
    return this.send({op:'navigate',scope,id:this.request,text:raw})
  }
  notify(message,kind='info') {
    host.notify?.({kind,title:'Freefall',message})
  }
  async receive(msg) {
    if (msg.event==='preparing') {
      this.notify('Preparing Freefall for this version. The first build can take a few minutes. You can keep talking.')
      return
    }
    if (msg.event==='live' && typeof msg.on==='boolean') {
      const owner=snapshot()
      if (!this.stream || owner.name!=='default' || remoteChat(owner)) return
      const {app}=this
      if (!msg.on) {
        if (app.voice || app.state.checking) app.stop()
      } else if (!app.voice && !app.state.checking) {
        // Consent and the native Live switch share the normal Talk entry point.
        // A focus handoff never emits this request.
        await app.check()
      }
      return
    }
    if (msg.event==='attached' || msg.event==='launched') {
      this.waiting=msg.pending===true
      this.set(msg.event==='launched'?'Opened':'Linked')
      this.follow(snapshot())
      this.mirror()
      return
    }
    if (msg.event==='task') return this.receiveTask(msg)
    if (['cancel','unlink','transfer','lost','error'].includes(msg.event)) {
      if (msg.event==='error') this.notify(msg.reason==='update'
        ? 'Couldn’t prepare this Freefall release. Check the connection and Command Line Tools, then retry.'
        : 'Couldn’t open Freefall. Close any other copy and retry.','warning')
      if (msg.event==='lost') this.notify('Freefall disconnected. Voice can keep running.','warning')
      return this.close(msg.event==='error'?'Unavailable':'')
    }
    if (!this.linked() || !this.owner || this.owner.key!==snapshot().key || msg.scope!==this.scope) return
    if (msg.event==='interrupt') return this.interrupt(msg.id)
    const record=this.record(this.owner)
    if (msg.event==='workspace') {
      const first=!this.apps
      this.apps=msg.apps && Object.keys(msg.apps).length ? msg.apps : null
      if (!this.apps) {
        this.recent=this.context=''
        this.send({op:'context',scope:this.scope,text:''})
      } else if (first) {
        this.syncContext()
        this.loadContext(this.owner,this.scope)
      }
      return
    }
    if (msg.event==='receipt' && this.request && msg.request===this.request) {
      this.request=null
      if (msg.status!=='sent') this.app.desk.external(this.owner,
        msg.status==='permissions' ? 'Check Freefall’s Mac permissions.' :
        msg.status==='review' ? 'There’s a confirmation waiting in Freefall.' :
        'Freefall isn’t ready. I didn’t send that.')
      return
    }
    if (msg.event==='step') {
      this.enabled=msg.enabled===true
      if (!msg.chat && msg.text && !['pending','cancelled','declined'].includes(msg.status)) {
        if (!this.app.voice?.current()) this.notify(msg.text)
        else this.app.desk.external(this.owner,msg.text)
      }
      return
    }
    if (msg.event==='activity') {
      if (typeof msg.offline==='boolean' && msg.offline!==this.waiting) {
        this.waiting=msg.offline
        this.feedback('')
      }
      const previous=this.task
      this.task=msg.task || null
      if (record.advice && this.task && (this.task.ref!==record.advice.ref || this.task.status!=='needs input')) {
        record.advice=null
      }
      if (!this.task) { this.observed=null;return }
      if (this.task.ref!==previous?.ref) {
        this.observed={owner:this.owner,ref:this.task.ref}
        return
      }
      if (!this.observed || !['active','queued'].includes(previous.status)) return
      const {owner}=this.observed
      if (this.auto && this.task.status==='needs input' && owner.key===this.owner.key &&
          !this.observed.sent && !record.advice && !owner.draft && gatewayReady()) {
        this.observed.sent=true
        return this.advise(record,this.task)
      }
      const title=publicUpdate(this.task.title)
      const about=plainSpeech(title) && title && title.length<65 ? ' “'+title+'”' : ''
      if (this.task.status==='needs input')
        this.app.desk.external(owner,'Freefall is waiting for your input'+(about?' on'+about:'')+'.')
      if (this.task.status==='completed')
        this.app.desk.external(owner,'Freefall finished'+(about || ' your task')+'.')
      return
    }
    if (msg.event==='auto') {
      this.auto=msg.enabled===true
      if (!this.auto) this.records.clear()
      return
    }
    if (msg.event==='endVoice' && msg.id===this.serial && this.last?.voice &&
        this.last.mode!=='Hidden' && this.last.voice===this.app.voice) this.app.stop()
  }
  device(owner,raw,enrolled) {
    if (!this.linked() || this.owner?.key!==owner.key || owner.key!==snapshot().key) return
    if (/^(?:please )?import (?:my |the )?free ?fall task[.!?]*$/i.test(raw)) {
      this.importTask()
      return 'I’ll put the task in your draft.'
    }
    if (/^(?:please )?stop (?:computer use|freefall actions)[.!?]*$/i.test(raw)) {
      this.enabled=false
      if (!this.send({op:'stopSteps',scope:this.scope})) return 'Check Freefall. I couldn’t confirm the stop.'
      return 'I’m turning off scroll previews.'
    }
    const match=/^(?:please[,]? )?scroll (up|down)(?:,? please)?[.!?]*$/i.exec(raw)
    if (!match) return
    if (!this.enabled) return 'Reconnect Freefall and allow scroll previews first.'
    if (!enrolled) return 'Ask in the chat or turn on Voice ID first.'
    if (!this.send({op:'scroll',scope:this.scope,id:++this.requestId,direction:match[1].toLowerCase()}))
      return 'I couldn’t reach the Freefall panel.'
    return 'Review the scroll preview on your Mac.'
  }
  async advise(record,task) {
    // The stock /btw fork denies tools. No automatic conversation turn,
    // queued prompt, attachment, decision, or fallback to a tool-using agent.
    const {owner}=record
    if (owner.draft || !owner.chat || !gatewayReady() || record.advice) return
    const token=record.advice={ref:task.ref}
    try {
      const route=await localRoute(owner)
      if (!this.auto || record.advice!==token || this.owner?.key!==owner.key ||
          owner.key!==snapshot().key || this.task?.ref!==task.ref || this.task.status!=='needs input') {
        if (record.advice===token) record.advice=null
        return
      }
      const text='Freefall needs input on “'+task.title+'”. What would you suggest as the next step?'
      token.question=text
      const reply=await host.requestProfile(route,'prompt.btw',{session_id:owner.chat,text},8000)
      if (!reply?.task_id) throw Error()
      token.id=reply.task_id
      if (token.early?.payload.task_id===token.id) this.event(token.early)
      token.early=null
    } catch {
      if (record.advice!==token) return
      record.advice=null
      this.notify('Freefall needs your input. Check the task in Freefall.','warning')
    }
  }
  event(e) {
    if (!this.linked() || e.replayed || !e.session_id) return
    const record=[...this.records.values()].find(r=>r.owner.chat===e.session_id || r.owner.stored===e.session_id)
    if (!record || (e.profile && e.profile!==record.owner.name) ||
        (e.connectionId && e.connectionId!==record.owner.connection)) return
    const p=e.payload || {}
    if (e.type==='btw.complete' && p.task_id && record.advice) {
      if (!record.advice.id && p.question && p.question===record.advice.question) {
        record.advice.early=e
        return
      }
      if (record.advice.id!==p.task_id) return
      record.advice=null
      if (!this.auto) return
      const line=publicUpdate(p.text)
      if (!line || /^error:/i.test(line)) return this.notify('Check the Freefall task in Hermes.','warning')
      // Hermes already writes btw.complete to its owning thread.
      this.app.desk.external(record.owner,plainSpeech(line) ? line : 'I left a suggestion in the chat.')
    }
  }
  importTask() {
    if (this.pending || !['Linked','Opened'].includes(this.status)) return
    const owner=snapshot()
    if (!owner.chat || owner.name!=='default' || remoteChat(owner)) return
    const id=++this.requestId
    this.importKey=owner.key
    this.pending={id,owner}
    this.feedback('Reading…')
    try {
      this.stream.ws.send(JSON.stringify({op:'latest_task',id}))
    } catch { this.close('Unavailable') }
  }
  feedback(note) {
    this.note=note
    for (const listener of this.listeners) listener()
  }
  async receiveTask({id,task,error}) {
    const request=this.pending
    if (!request || !id || id!==request.id) return
    request.id=null
    const {owner}=request
    const finish=note=>{
      if (this.pending!==request) return
      this.pending=null
      this.feedback(owner.key===snapshot().key ? note : '')
      if (this.owner?.key===owner.key && this.note) this.notify(this.note)
    }
    if (owner.key!==snapshot().key) return finish('')
    if (error) return finish('Retry import')
    if (!task) return finish('No tasks · retry')
    try {
      // A block appends at the existing draft. Never submit a task automatically
      // or hydrate a task's @file or /command as a composer attachment.
      const title=task.title.replace(/\s+/g,' ').replace(/@/g,'＠').replace(/(^|\s)\//g,'$1／')
      const draft='Help me with this Freefall task ('+task.status+').\n“'+title+'”'
      const ok=await host.composer.insertText(owner.stored || owner.chat,draft,{mode:'block'})
      finish(ok?'Added to draft':'Retry import')
    } catch { finish('Retry import') }
  }
  async toggle(ctx,follow=false) {
    if (this.linked() || this.status==='Connecting') return this.close()
    const generation=++this.generation
    this.set('Connecting')
    try {
      const stream=await LiveStream.connect(ctx,follow?'/freefall/follow':'/freefall')
      if (!stream) throw Error()
      if (generation!==this.generation) return stream.close()
      this.stream=stream
      stream.onlost=()=>{if(this.stream===stream) this.close('Unavailable')}
      stream.ws.onmessage=({data})=>{
        if (this.stream!==stream) return
        try {
          this.receive(JSON.parse(data)).catch(()=>this.close('Unavailable'))
        } catch { this.close('Unavailable') }
      }
    } catch {
      if (generation===this.generation) this.close('Unavailable')
    }
  }
  mirror(hidden=this.app.hidden ?? globalThis.document?.hidden) {
    const ws=this.stream?.ws
    if (ws?.readyState!==1 || this.status==='Connecting') return
    const {voice,state}=this.app
    const phase=state?.state?.replace(/…$/,'')
    const visible=hidden && voice && !voice.moving && !voice.stopped && phase
    const mode=!visible?'Hidden':['Speaking','Listening','Transcribing'].includes(phase)?phase:'Thinking'
    const text=visible ? (state.caption || '').slice(0,240) : ''
    const live=!!(voice && !voice.stopped && phase && phase!=='Connecting microphone')
    const revision=voice?.revision
    if (this.last?.live===live && this.last.mode===mode && this.last.text===text &&
        this.last.voice===voice && this.last.revision===revision) return
    if (ws.bufferedAmount>16384) return this.close('Unavailable')
    this.last={mode,text,voice,revision,live}
    ws.send(JSON.stringify({state:mode,text,live,id:++this.serial}))
  }
  interrupt(id) {
    const {voice,state}=this.app
    if (this.last?.mode==='Speaking' && id===this.serial && this.last.voice===voice &&
        voice.revision===this.last.revision && state.state==='Speaking' && !voice.moving) {
      this.last=null
      voice.accept({})
    }
  }
}

function ComputerLink({app,ctx}) {
  const panel=app.panel
  const [,set]=useState(0)
  useEffect(()=>{
    const update=()=>set(value=>value+1)
    panel.listeners.add(update)
    return ()=>panel.listeners.delete(update)
  },[panel])
  const {status}=panel
  useValue(host.state.profile)
  useValue(host.state.focusedSessionId)
  const owner=snapshot()
  if (remoteChat(owner) || owner.name!=='default') return null
  const label=panel.waiting?'Waiting for Freefall · click to disconnect':({
    Connecting:'Cancel Freefall connection',
    Unavailable:'Retry Freefall · check the app and the local helper',
    Linked:'Turn off Freefall link',
    Opened:'Turn off Freefall and quit the app'
  })[status] || 'Turn on Freefall'
  const tone=panel.waiting?'text-(--ui-text-secondary)':panel.linked()?'bg-primary/10 text-primary hover:bg-primary/15 hover:text-primary':
    status==='Unavailable'?'text-destructive':
    'text-(--ui-text-tertiary) hover:bg-(--chrome-action-hover) hover:text-foreground'
  return h(Button,{type:'button',variant:'ghost',size:'icon','aria-label':label,title:label,
    'aria-pressed':panel.linked() && !panel.waiting,'aria-busy':!!panel.waiting || status==='Connecting',
    className:'size-(--composer-control-size) shrink-0 rounded-md '+tone,onClick:()=>panel.toggle(ctx)},
    h('svg',{width:17,height:17,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',strokeWidth:1.8,
      strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},
      h('rect',{x:3,y:4,width:18,height:13,rx:2}),h('path',{d:'M12 17v4M8 21h8'}),
      panel.waiting || status==='Connecting'?h('path',{d:'M8.5 10.5h.1m3.4 0h.1m3.4 0h.1'}):
      panel.linked()?h('path',{d:'m8.5 10.5 2.5 2.5 4.5-5'}):
      status==='Unavailable'?h('path',{d:'M12 7.5v3.2m0 2.7v.1'}):
      null))
}

function session(ctx) {
  const app = {
    state:{}, timings:new Timings(), vocabulary:new Vocabulary(), listeners:new Set(),
    show(value) {
      if (app.state?.state!==value.state) app.quietAt=Date.now()
      app.state = value
      if (app.panel?.stream) app.panel.mirror()
      for (const listener of app.listeners) listener(value)
    },
    stop() {
      clearTimeout(app.moving)
      app.desk.clear()
      app.owner = null
      app.voice?.stop()
      app.voice = null
      app.show({})
    },
    follow() {
      const next = snapshot()
      const old = app.voice
      if (!app.owner || (!old?.moving && app.owner.key===next.key && app.owner.chat===next.chat)) return
      if (!old?.prefs.native || old.stopped || !old.stream ||
          next.name!==app.owner.name || next.connection!==app.owner.connection) return app.stop()
      if (!next.chat) {
        old.moving = true
        old.silence()
        old.cancel()
        app.show({state:'Waiting for a chat…'})
        return
      }
      app.desk.leave(old.owner)
      // Keep one audio capture. Retire the old pipeline, including in-flight
      // ASR, playback and model decisions, before routing any new frames.
      const capture = {}
      for (const key of ['stream','node','input','audio']) {
        capture[key]=old[key]
        old[key]=null
      }
      capture.live=old.live
      capture.cueAudio=old.cueAudio
      old.stop(null,true)
      app.owner = next
      const voice = app.voice = new Voice(ctx,next,old.prefs,app.vocabulary,value=>app.show(value))
      Object.assign(voice,capture,{desk:app.desk,idle:old.idle,lastActivity:old.lastActivity})
      app.desk.watch(next)
      if (voice.node) voice.node.port.onmessage=e=>voice.frame(e.data)
      const track=voice.stream.getAudioTracks?.()[0]
      if (track) track.onended=()=>voice.stop('Microphone disconnected.')
      voice.loadTerms()
      voice.show({state:'Listening'})
      app.desk.join()
      voice.notice()
      app.desk.sync()
    },
    async check() {
      app.stop()
      const owner = app.owner = snapshot()
      if (!owner.chat) return app.show({error:'Open a chat to start Live voice.'})
      app.desk.watch(owner)
      app.show({checking:true})
      let live
      try {
        const prefs=preferences(ctx,audioProfile(owner))
        const result=await startVoice(ctx,owner,prefs)
        live=result.live
        const info=result.info
        if (owner === app.owner && owner.key === snapshot().key) {
          const choice=speechChoice(info,remoteChat(owner) ? {...prefs,earlyReply:false} : prefs)
          if (choice.offer) return app.begin(choice.offer,live)
          app.show(choice)
        }
        live?.close()
      } catch (e) {
        live?.close()
        if (owner === app.owner) app.show({error:e.message})
      }
    },
    useLocal() {
      if (!app.state.local || snapshot().key !== app.owner?.key) return app.stop()
      app.begin(app.state.local)
    },
    begin(offer,live) {
      if (!offer || snapshot().key !== app.owner?.key) return app.stop()
      const voice = app.voice = new Voice(ctx,app.owner,offer,app.vocabulary,value=>app.show(value))
      voice.live=live
      if (live) live.onlost=()=>{
        if (app.voice?.live===live) app.voice.stop('Local voice disconnected. Start Live again.')
      }
      app.show({state:'Connecting microphone…'})
      voice.desk = app.desk
      app.desk.watch(app.owner)
      voice.listen()
    }
  }
  app.desk = nativeDesk(app)
  return app
}

// Desktop pop-outs are separate renderers. Transfer only a live session's
// ownership and update metadata. Never send audio, answers or prompts.
function linkWindows(ctx,app,channel,win) {
  let claim, linkClaim, forwarded=[]
  const focused = ()=>win.document.hasFocus()
  ctx.addEventListener(win,'focus',()=>{
    if (!focused()) return
    const {chat,name,connection}=snapshot()
    if (app.panel && !app.panel.stream && name==='default' && !remoteChat({connection}) && chat) {
      linkClaim=crypto.randomUUID()
      channel.postMessage({type:'freefallClaim',id:linkClaim,name,connection})
    }
    if (app.owner) return
    if (!chat) return
    claim=crypto.randomUUID()
    channel.postMessage({type:'claim',id:claim,name,connection})
  })
  ctx.addEventListener(win,'blur',()=>{claim=linkClaim=null})
  ctx.onDispose(()=>channel.close())
  channel.onmessage=async ({data})=>{
    if (data.type==='freefallClaim' || data.type==='freefallGrant') {
      const owner=snapshot()
      if (!app.panel || owner.name!=='default' || remoteChat(owner) ||
          data.name!==owner.name || data.connection!==owner.connection) return
      if (data.type==='freefallClaim' && !focused() && app.panel.linked()) {
        channel.postMessage({type:'freefallGrant',id:data.id,name:owner.name,connection:owner.connection})
      } else if (data.type==='freefallGrant' && linkClaim && data.id===linkClaim &&
          focused() && !app.panel.stream && owner.chat) {
        linkClaim=null
        await app.panel.toggle(ctx,true)
      }
      return
    }
    if (data.type==='event') {
      if (app.voice?.desk) app.desk.event(data.event)
      return
    }
    if (data.type==='claim') {
      if (focused() || !app.voice?.desk || !app.voice.stream || app.voice.stopped ||
          data.name!==app.owner.name || data.connection!==app.owner.connection) return
      const roster=app.desk.roster()
      forwarded=roster.map(x=>x.owner.chat)
      app.stop()
      channel.postMessage({type:'grant',id:data.id,name:data.name,connection:data.connection,roster})
    } else if (data.type==='grant' && claim && data.id===claim && focused() && !app.owner) {
      claim=null
      const owner=snapshot()
      if (!owner.chat || data.name!==owner.name || data.connection!==owner.connection) return
      await app.check()
      if (app.voice?.desk && app.owner?.key===owner.key) {
        forwarded=[]
        app.desk.restore(data.roster)
      }
    }
  }
  return e=>{
    if (app.voice?.desk || app.state.checking) return app.desk.event(e)
    if (!forwarded.includes(e.session_id) || e.replayed ||
        !/^(message\.(start|complete)|subagent\.(start|complete)|background\.complete|(approval|clarify)\.(request|settled))$/.test(e.type)) return
    const {type,session_id,profile,connectionId,seq,replayEpoch,replay_epoch}=e
    const {status,prompt_id,partial,paused}=e.payload || {}
    channel.postMessage({type:'event',event:{type,session_id,profile,connectionId,seq,replayEpoch,
      replay_epoch,payload:{status,prompt_id,partial,paused}}})
  }
}

export default {
  id:'hermes-full-duplex', name:'Full Duplex',
  register(ctx) {
    const app = session(ctx)
    app.panel=new FreefallPanel(app)
    const visibility=()=>app.panel.mirror()
    globalThis.document?.addEventListener?.('visibilitychange',visibility)
    app.nativeControls=ctx.nativeVoiceControls===true
    if (!app.nativeControls) ctx.register({id:'computer',area:COMPOSER_AREAS.leading,
      render:()=>h(ComputerLink,{app,ctx})})
    const changed = () => {
      const next = snapshot()
      app.panel.follow(next)
      if (app.voice && (app.owner.key!==next.key || app.owner.chat!==next.chat)) {
        app.voice.moving = true
        app.voice.silence()
      }
      clearTimeout(app.moving)
      app.moving = setTimeout(app.follow,60)
    }
    const receive = typeof BroadcastChannel==='function' && typeof window!=='undefined'
      ? linkWindows(ctx,app,new BroadcastChannel('hermes-full-duplex:live'),window)
      : e=>{ if (app.voice?.desk || app.state.checking) app.desk.event(e) }
    ctx.onEvent('*',e=>{
      app.panel.event(e)
      return receive(e)
    })
    ctx.setInterval?.(()=>{
      app.desk.progress()
      app.desk.sync(true)
    },4500)
    ctx.register({id:'activity',area:CHAT_OVERLAY_AREA,render:()=>h(Glow,{app})})
    const atoms = [host.state.profile,host.state.focusedSessionId,host.state.focusedStoredSessionId,host.state.cwd,
      host.state.focusedSessionOwner,host.state.connectionId]
    const off = atoms.filter(Boolean).map(atom=>atom.subscribe(changed))
    if (host.state.gateway?.listen) off.push(host.state.gateway.listen(state=>{
      if (state==='open' && app.voice?.desk) app.desk.sync()
    }))
    const media=globalThis.navigator?.mediaDevices
    const changedDevices=()=>app.voice?.checkOutput()
    media?.addEventListener?.('devicechange',changedDevices)
    ctx.onDispose(()=>{
      globalThis.document?.removeEventListener?.('visibilitychange',visibility)
      app.panel.close()
      media?.removeEventListener?.('devicechange',changedDevices)
      app.stop()
      off.forEach(fn=>fn())
    })
    app.nativeTalk=typeof ctx.registerVoiceProvider==='function'
    if (app.nativeTalk) ctx.registerVoiceProvider(voiceProvider(app,ctx))
    ctx.register({id:'speech',area:COMPOSER_AREAS.top,render:()=>h(Strip,{app})})
    ctx.registerSettingsPage({id:'settings',title:'Full Duplex',render:()=>h(Settings,{ctx,app})})
  }
}
