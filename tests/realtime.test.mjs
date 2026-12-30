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
  return {app:session(ctx),state,calls,sent,prefs,ctx,voiceProvider}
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
  assert.equal(provider.matches({}),false)
})

test('phrases play in order, one receipt, and interruption drops pending audio',async t=>{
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
  const first='The Moon reflects sunlight.'
  const text=first+' The visible part changes.'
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
