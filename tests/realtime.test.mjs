import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const source=readFileSync('desktop/plugin.js','utf8').replace(/^import .*$/gm,'').replace('export default','const plugin =')

function setup(mode='local') {
  const state={profile:'default',connectionId:'local',focusedSessionId:'a',focusedStoredSessionId:'saved',cwd:'/one',gateway:'open'}
  const calls=[],sent=[]
  const host={state:Object.fromEntries(Object.keys(state).map(k=>[k,{get:()=>state[k]}])),
    profileRoutes:async()=>[{profile:'default',targetProfile:'default',connectionId:'local',mode}],
    requestProfile:async(_r,method)=>{calls.push(method);throw Error('disconnected')},
    composer:{submit:(...args)=>{sent.push(args);return true}}}
  const prefs={asr:'nemotron',voice:'mac',talker:JSON.stringify(['eeei','qwen'])}
  const ctx={storage:{get:()=>prefs},rest:async path=>{calls.push(path);return {profile:'default',missing:[],mac:true,nemotron:true,speaker:true,enrolled:true}}}
  const {session,Voice,voiceProvider}=Function('host',source+'\nreturn {session,Voice,voiceProvider}')(host)
  Voice.prototype.listen=function(){this.stream={getTracks:()=>[]};this.show({state:'Listening'})}
  return {app:session(ctx),state,calls,sent,prefs,ctx,voiceProvider,host}
}

test('saved talker starts without a catalog even if model.options is down',async()=>{
  const {app,calls}=setup()
  await app.check()
  assert.equal(app.voice?.prefs.provider,'eeei')
  assert.equal(app.voice.prefs.model,'qwen')
  assert.deepEqual(calls,['/status'])
  app.stop()
})
test('a saved model does not bypass a remote route or a wrong profile',async()=>{
  const a=setup('remote')
  await a.app.check()
  assert.equal(a.app.voice,null)
  assert.deepEqual(a.calls,[])
  const b=setup()
  b.ctx.rest=async()=>({profile:'other',missing:[],mac:true,nemotron:true})
  await b.app.check()
  assert.match(b.app.state.error,/another profile/)
})
test('a malformed saved choice never silently inherits a model',async()=>{
  const {app,prefs,calls}=setup()
  prefs.talker='["chat"]'
  await app.check()
  assert.equal(app.voice,null)
  assert.match(app.state.error,/model/)
  assert.ok(!calls.includes('model.options'))
})
test('a disconnected gateway permits quick conversation but no submission, replay or busy polling',async()=>{
  const {app,state,calls,sent,ctx}=setup()
  state.gateway='closed'
  await app.check()
  const v=app.voice
  assert.ok(v)
  const heard=[]
  ctx.rest=async path=>{calls.push(path);return {text:'Yellow.'}}
  v.speak=async text=>heard.push(text)
  await v.answer('What color is a banana?',0)
  assert.deepEqual(heard,['Yellow.'])
  await v.answer('In the background, plan a trip.',0)
  assert.deepEqual(sent,[])
  assert.match(app.state.caption,/not sent|didn.t send/i)
  await app.desk.sync()
  assert.deepEqual(calls,['/status','/reply'])
  state.gateway='open'
  assert.equal(sent.length,0)
  await v.answer('In the background, plan a trip.',0)
  assert.equal(sent.length,1)
  app.stop()
})

test('stale Live startup cannot start the microphone after switching chat',async()=>{
  const {app,state,ctx}=setup()
  let finish
  ctx.rest=()=>new Promise(r=>finish=r)
  const starting=app.check()
  await new Promise(r=>setImmediate(r))
  state.focusedSessionId=state.focusedStoredSessionId='b'
  finish({profile:'default',missing:[],mac:true,nemotron:true})
  await starting
  assert.equal(app.voice,null)
})
test('switching chats keeps the stream, cancels old ASR locally and closes on stop',async()=>{
  const {app,state,calls}=setup()
  await app.check()
  const old=app.voice
  const ops=[]
  old.live={request:async(path,data)=>ops.push([path,data.id]),close:()=>ops.push(['close'])}
  old.id='old'
  old.prefs.hints=false
  state.focusedSessionId=state.focusedStoredSessionId='b'
  app.follow()
  assert.equal(old.live,app.voice.live)
  assert.deepEqual(ops,[['/cancel','old']])
  assert.ok(!calls.includes('/cancel'))
  app.stop()
  assert.deepEqual(ops.at(-1),['close'])
})
test('a provider error leaves the next microphone turn available',async()=>{
  const {ctx,app}=setup()
  await app.check()
  ctx.rest=async()=>{throw Error('down')}
  await app.voice.answer('What color is a banana?',0)
  assert.equal(app.voice.phase,'Listening')
  assert.match(app.state.caption,/model did not answer/i)
  app.stop()
})
test('binary PCM is ordered, bounded and never sent via a model event',async()=>{
  const {LiveStream}=Function(source+'\nreturn {LiveStream}')()
  const wire=new LiveStream()
  const packets=[]
  wire.ws={readyState:1,bufferedAmount:0,send:p=>packets.push(p),close(){}}
  const response=wire.request('/chunk',{sequence:4,end:true,audio:new Uint8Array([1,2])})
  assert.deepEqual([...packets[0]],[0,0,0,1,0,0,0,4,1,1,2])
  wire.receive(JSON.stringify({id:1,data:{text:'okay'}}))
  assert.deepEqual(await response,{text:'okay'})
  wire.ws.bufferedAmount=1e6
  await assert.rejects(wire.request('/chunk',{}),/unavailable/)
  wire.ws.bufferedAmount=0
  const last=wire.request('/reply',{})
  wire.close()
  await assert.rejects(last,/closed/)
  assert.equal(wire.pending.size,0)
})

test('stop ends capture immediately but lets queued final exchanges reach storage',async()=>{
  const {app}=setup()
  await app.check()
  const v=app.voice
  const saved=[]
  let finish
  v.live={request:async(path,body)=>{
    assert.equal(path,'/exchange')
    saved.push(body.words)
    if(saved.length===1) await new Promise(resolve=>finish=resolve)
    return {row:saved.length}
  },close:()=>saved.push('closed')}
  app.desk.save(v,{words:'one'})
  const second=app.desk.save(v,{words:'two'})
  app.stop()
  assert.equal(v.stopped,true)
  assert.deepEqual(saved,['one'])
  finish()
  await second
  await new Promise(r=>setImmediate(r))
  assert.deepEqual(saved,['one','two','closed'])
})

test('Talk to Hermes uses one scoped provider with an explicit return to stock',async()=>{
  const {app,ctx,state,calls,voiceProvider}=setup()
  const stored=new Map()
  ctx.storage.get=(key,defaultValue)=>stored.get(key) ?? (key==='voice.default' ?
    {asr:'nemotron',voice:'mac',talker:'["eeei","Qwen"]'} : defaultValue)
  ctx.storage.set=(k,v)=>stored.set(k,v)
  const provider=voiceProvider(app,ctx)
  assert.equal(provider.matches({profile:'other'}),false)
  assert.equal(provider.matches({connectionId:'remote'}),false)
  assert.equal(provider.matches({profile:'default',connectionId:'local'}),true)
  assert.equal(provider.enabled(),true)
  await provider.toggle()
  assert.ok(provider.active())
  assert.deepEqual(calls,['/status'])
  provider.setEnabled(false)
  assert.equal(provider.enabled(),false)
  assert.equal(provider.active(),false)
  provider.setEnabled(true)
  state.connectionId='remote'
  assert.equal(provider.matches({connectionId:'remote'}),true)
})

for(const [voice,first,rest] of [
  ['mac','The Moon reflects sunlight.','The visible part changes.'],
  ['heart','Clouds look white from the ground','because the droplets scatter light.'],
]) test(voice+' phrases play in order, one receipt, and interruption drops pending audio',async t=>{
  const {app}=setup()
  await app.check()
  const v=app.voice, played=[], saved=[]
  t.after(()=>app.stop())
  const old=globalThis.Audio
  t.after(()=>globalThis.Audio=old)
  globalThis.Audio=class {
    constructor(src){this.src=src}
    play(){played.push(this.src);this.onplaying?.()}
    pause(){}
    removeAttribute(){}
  }
  v.desk.save=(_,body)=>saved.push(body)
  v.post=async()=>({audio:'tail'})
  v.prefs.voice=voice
  const text=first+' '+rest
  for(const stop of [false,true]){
    played.length=0
    await v.speak(text,v.revision,null,'Why?',null,{text:first,audio:'lead'})
    assert.deepEqual(played,['lead'])
    assert.deepEqual(v.transcript,{user:'Why?',assistant:first})
    const oldEnd=v.player.onended
    if(stop)v.silence()
    oldEnd()
    await new Promise(resolve=>setImmediate(resolve))
    assert.deepEqual(played,stop?['lead']:['lead','tail'])
    assert.deepEqual(v.transcript,stop?null:{user:'Why?',assistant:text})
    if(!stop)v.player.onended()
  }
  assert.deepEqual(saved.map(x=>[x.answer,x.interrupted]),[[text,false],[text,true]])
})

test('a voice phrase can update chat before audio, without settling or reviving a request',async()=>{
  const LiveStream=Function(source+'\nreturn LiveStream')()
  const socket=new LiveStream()
  socket.ws={readyState:1,bufferedAmount:0,send(){}}
  const preview=[]
  const answer=socket.request('/reply',{},line=>preview.push(line))
  const frame=JSON.stringify({id:1,preview:'Yellow.'})
  socket.receive(frame)
  assert.equal(socket.pending.size,1)
  socket.receive(JSON.stringify({id:1,data:{text:'Yellow.'}}))
  socket.receive(frame)
  assert.deepEqual(preview,['Yellow.'])
  assert.deepEqual(await answer,{text:'Yellow.'})
})

test('Heart requires a working Live helper, never a silent switch to another voice',async()=>{
  const {app,prefs}=setup()
  prefs.voice='heart'
  await app.check()
  assert.equal(app.voice,null)
  assert.match(app.state.error,/Heart.*helper/i)
})

test('Heart prepares cached listener clips and keeps both reply phrases on Heart',async t=>{
  const {app}=setup()
  await app.check()
  t.after(()=>app.stop())
  const v=app.voice,requests=[]
  Object.assign(v.prefs,{voice:'heart',predictive:true})
  const prior=globalThis.Audio
  t.after(()=>globalThis.Audio=prior)
  globalThis.Audio=class {play(){this.onplaying?.()}pause(){}removeAttribute(){}}
  v.post=async(path,body)=>{requests.push([path,body.voice,body.content]);return {audio:'wav'}}
  await v.warmCues()
  assert.deepEqual(requests,[['/speak','heart','Hmm.'],['/speak','heart','Mm-hmm.']])
  await v.speak('A complete first sentence. Another follows.',0,null,'Why?',null,
    {text:'A complete first sentence.',audio:'lead'})
  await v.player.onended()
  assert.deepEqual(requests.at(-1),['/speak','heart','Another follows.'])
})

test('semantic repair uses a matching public answer only after playback starts, with one talker request',async t=>{
  const {app,sent}=setup()
  await app.check()
  t.after(()=>app.stop())
  const v=app.voice,requests=[],saved=[]
  Object.assign(v.prefs,{voice:'heart',hints:true})
  const before=globalThis.Audio
  t.after(()=>globalThis.Audio=before)
  globalThis.Audio=class {play(){}pause(){}removeAttribute(){}}
  v.desk.save=(_,body)=>saved.push(body)
  v.live={close(){},request:async(path,body)=>{
    requests.push(path)
    if(path==='/reply'){
      assert.equal(body.phrases,true)
      return {text:'Parakeet is a speech recognizer.'}
    }
    return {audio:'wav'}
  }}
  await v.answer('What is pair a keet?',0)
  assert.equal(v.transcript.user,'What is pair a keet?')
  v.player.onplaying()
  assert.equal(v.transcript.user,'What is Parakeet?')
  assert.equal(v.history.at(-1).content,'What is Parakeet?')
  await v.player.onended()
  assert.equal(saved[0].words,'What is Parakeet?')
  assert.deepEqual(requests,['/reply','/speak'])
  assert.deepEqual(sent,[])
})

test('semantic edits respect math context, ambiguity, identifiers, numbers and negation',()=>{
  const refine=Function(source+'\nreturn refineTranscript')()
  assert.equal(refine('Integral of expert times e to the minus x?', 'For x squared times e to the minus x, integrate twice.'),
    'Integral of x squared times e to the minus x?')
  assert.equal(refine('Who is an expert?', 'An expert on x squared.'),'Who is an expert?')
  assert.equal(refine('Is it x to the fourth?', 'X squared.'),'Is it x to the fourth?')
  assert.equal(refine('Is it pair a keet?', 'Parakeet or Pairakeet?'),'Is it pair a keet?')
  assert.equal(refine('Not pair a keet 2.0!', 'Parakeet 3.0.'),'Not Parakeet 2.0!')
  assert.equal(refine('Is /pair/a/keet safe?', 'Parakeet.'),'Is /pair/a/keet safe?')
  assert.equal(refine('What is pair a keet?', 'I do not know.'),'What is pair a keet?')
})

test('semantic repair can resolve spelled technical abbreviations using only matching answer tokens',()=>{
  const refine=Function(source+'\nreturn refineTranscript')()
  assert.equal(refine('Does em el ex run locally?', 'MLX runs on Apple silicon.'),'Does MLX run locally?')
  assert.equal(refine('What about a s r?', 'ASR means speech recognition.'),'What about ASR?')
  assert.equal(refine('What about a s r?', 'The answer is yes.'),'What about a s r?')
  assert.equal(refine('Use em el ex 4, not 5.', 'The answer is MLX 5.'),'Use MLX 4, not 5.')
  assert.equal(refine('Check https://example.com/MLX?', 'MLX.'),'Check https://example.com/MLX?')
})

test('a routed request never uses a model rewrite or a second decision request',async t=>{
  const {app,sent}=setup()
  await app.check()
  t.after(()=>app.stop())
  const v=app.voice,requests=[]
  Object.assign(v.prefs,{voice:'heart',hints:true})
  v.live={close(){},request:async(path)=>{requests.push(path);return {route:'chat',text:'Parakeet.'}}}
  const request='What is pair a keet?'
  await v.answer(request,0)
  assert.deepEqual(requests,['/reply'])
  assert.equal(sent.length,1)
  assert.equal(sent[0][1],request)
})

test('an interruption discards unscheduled Heart sentences', async t=>{
  const {app}=setup()
  await app.check()
  t.after(()=>app.stop())
  const v=app.voice,requests=[]
  v.prefs.voice='heart'
  const prior=globalThis.Audio
  t.after(()=>globalThis.Audio=prior)
  globalThis.Audio=class {play(){this.onplaying?.()}pause(){}removeAttribute(){}}
  v.post=async(_,body)=>{requests.push(body.content);return {audio:'wav'}}
  await v.speak('First sentence. Second sentence. Third sentence.',0,null,'Why?',null,
    {text:'First sentence.',audio:'lead'})
  assert.deepEqual(requests,['Second sentence.'])
  const stale=v.player.onended
  v.silence()
  await stale()
  assert.deepEqual(requests,['Second sentence.'])
})

test('uninterrupted Heart advances one sentence at a time on the same player', async t=>{
  const {app}=setup()
  await app.check()
  t.after(()=>app.stop())
  const v=app.voice,requests=[]
  v.prefs.voice='heart'
  const prior=globalThis.Audio
  t.after(()=>globalThis.Audio=prior)
  globalThis.Audio=class {play(){this.onplaying?.()}pause(){}removeAttribute(){}}
  v.post=async(_,body)=>{requests.push(body.content);return {audio:'wav'}}
  await v.speak('First sentence. Second sentence. Third sentence.',0,null,'Why?',null,
    {text:'First sentence.',audio:'lead'})
  const player=v.player
  await player.onended()
  assert.equal(v.player,player)
  assert.deepEqual(requests,['Second sentence.','Third sentence.'])
  await player.onended()
  assert.equal(v.receipt.boundary,'First sentence. Second sentence.'.length)
})

test('a fully prepared Heart answer plays once without posting another synthesis',async t=>{
  const {app}=setup()
  t.after(()=>app.stop())
  await app.check()
  const v=app.voice, played=[], saved=[], old=globalThis.Audio
  t.after(()=>globalThis.Audio=old)
  globalThis.Audio=class {
    constructor(src){this.src=src}
    play(){played.push(this.src);this.onplaying?.()}
    pause(){}
    removeAttribute(){}
  }
  v.desk.save=(_,body)=>saved.push(body)
  v.post=async()=>({audio:'duplicate'})
  await v.speak('Yellow.',v.revision,null,'Color?',null,{text:'Yellow.',audio:'prepared'})
  assert.deepEqual(played,['prepared'])
  v.player.onended()
  assert.deepEqual(saved.map(x=>x.answer),['Yellow.'])
})

test('a fresh native call cannot open capture for a stale draft',async()=>{
  const {app,ctx,calls,voiceProvider}=setup()
  await voiceProvider(app,ctx).toggle('other')
  assert.deepEqual(calls,[])
  assert.equal(app.voice,undefined)
})

test('a remote chat uses local speech only and submits committed text to its own composer',async()=>{
  const {app,ctx,state,calls,sent,host}=setup()
  state.connectionId='workstation'
  const route={profile:'default',targetProfile:'work',connectionId:'workstation',mode:'remote'}
  host.profileRoutes=async()=>[route]
  const live={request:async(path,body)=>{
    calls.push([path,body.profile])
    return {profile:'default',missing:[],mac:true,nemotron:true,speaker:true,enrolled:true}
  },close:()=>{}}
  ctx.files={readText:async()=>({ok:true,text:JSON.stringify({port:3333,key:'a'.repeat(64)})})}
  const {session,LiveStream,Voice}=Function('host',source+'\nreturn {session,LiveStream,Voice}')(host)
  LiveStream.connect=async()=>live
  Voice.prototype.listen=function(){this.stream={getTracks:()=>[]};this.loadTerms()}
  const client=session(ctx)
  await client.check()
  const v=client.voice
  assert.equal(v?.prefs.route,route,client.state.error)
  assert.deepEqual(calls,[['/status','default']])
  v.notice=()=>{}
  await v.answer('What is my project called?',v.revision)
  assert.deepEqual(sent,[['saved','What is my project called?']])
  assert.deepEqual(calls,[['/status','default']])
  client.desk.event({type:'message.start',session_id:'a',profile:'default',connectionId:'local',payload:{turn_id:'wrong'}})
  assert.equal(client.desk.roster()[0].turn,undefined)
  client.desk.event({type:'message.start',session_id:'a',profile:'default',connectionId:'workstation',payload:{turn_id:'right'}})
  assert.equal(client.desk.roster()[0].turn,'right')
  state.connectionId='local'
  client.follow()
  assert.equal(client.voice,null)
})

test('an ongoing call follows a pinned /new draft without querying a nonexistent transcript',async()=>{
  const {app,host,state,sent,calls}=setup()
  let owner={profile:'default',connectionId:'local'}
  host.state.focusedSessionOwner={get:()=>owner}
  await app.check()
  const mic=app.voice.stream
  state.focusedSessionId=state.focusedStoredSessionId=null
  app.follow()
  assert.equal(app.voice.stream,mic)
  assert.equal(app.owner.chat,'new')
  await app.desk.sync()
  assert.deepEqual(calls,['/status'])
  assert.ok(app.desk.submit(app.owner,'Read the current project.'))
  assert.deepEqual(sent,[['new','Read the current project.']])
  owner=null
  assert.equal(app.desk.submit(app.owner,'Do not send this.'),false)
  app.stop()
})

test('native spoken rows replace partials in the owning thread without a second caption',async()=>{
  const {app,ctx,host}=setup()
  const h=(type,props,...children)=>({type,props,children})
  const ui=Function('host','h','useState','useEffect',source+'\nreturn {voiceProvider,Strip}')(
    host,h,x=>[x],()=>{})
  await app.check()
  app.nativeTalk=true
  const provider=ui.voiceProvider(app,ctx)
  const Rows=()=>{}
  const render=(chat='a')=>{
    const element=provider.renderTranscript(chat,'saved',Rows)
    return element.type(element.props)
  }
  app.voice.preview('Paki')
  app.show({state:'Transcribing…',caption:'Paki'})
  assert.equal(render().props.user,'Paki')
  assert.equal(render('different'),null)
  assert.deepEqual(ui.Strip({app}).children.find(x=>x?.props?.role==='status').children,['Transcribing…'])
  app.voice.preview('Paki check.','Checking.')
  app.show({state:'Speaking',caption:'Checking.'})
  assert.equal(render().type,Rows)
  assert.deepEqual(render().props,{user:'Paki check.',assistant:'Checking.'})
  app.voice.preview()
  app.show({state:'Speaking',caption:'The guide is ready.'})
  assert.equal(render().props.assistant,'The guide is ready.')
  app.stop()
  assert.equal(render(),null)
})

test('composer runtime alias during session hydration retains captions but not another stored chat',async()=>{
  const {app,ctx,host}=setup()
  const h=(type,props)=>({type,props})
  const ui=Function('host','h','useState','useEffect',source+'\nreturn {voiceProvider}')(
    host,h,x=>[x],()=>{})
  await app.check()
  const provider=ui.voiceProvider(app,ctx)
  const render=stored=>{
    const element=provider.renderTranscript('a',stored,()=>{})
    return element.type(element.props)
  }
  app.voice.preview('What about the report?')
  app.show({state:'Transcribing…'})
  assert.equal(render('a')?.props.user,'What about the report?')
  assert.equal(render('different'),null)
  app.stop()
})

test('early duck is an interim audio event and cannot consume the transcription',async()=>{
  const {LiveStream}=Function(source+'\nreturn {LiveStream}')()
  const wire=new LiveStream()
  wire.ws={readyState:1,bufferedAmount:0,send(){},close(){}}
  const updates=[]
  const response=wire.request('/chunk',{sequence:0,end:false,audio:new Uint8Array(4)},x=>updates.push(x))
  wire.receive(JSON.stringify({id:1,duck:true}))
  wire.receive(JSON.stringify({id:1,data:{partial:'Okay, but'}}))
  wire.receive(JSON.stringify({id:1,duck:true}))
  assert.deepEqual(await response,{partial:'Okay, but'})
  assert.deepEqual(updates,[{duck:true}])
})

test('an active call does not reread voice settings on each level update',()=>{
  const {app,ctx,voiceProvider}=setup()
  const provider=voiceProvider(app,ctx)
  let reads=0
  ctx.storage.get=(key,value)=>{ reads++;return key.startsWith("talk.") || value }
  for (const level of [.4,.6,.1]) {
    app.show({state:'Listening',level})
    assert.equal(provider.enabled(),true)
  }
  assert.equal(reads,0)
})
