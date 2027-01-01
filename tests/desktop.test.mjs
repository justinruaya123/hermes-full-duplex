import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'

const source = readFileSync('desktop/plugin.js', 'utf8').replace(/^import .*$/gm, '')
const {Vocabulary, Detector, plugin} = Function(source.replace('export default', 'const plugin =') + '\nreturn {Vocabulary, Detector, plugin}')()

test('project hints mix speakers, remove duplicates and redact addresses', () => {
  const terms = new Vocabulary()
  terms.learn('A', 'Use Parakeet on https://MySecret.test and admin@Private.com')
  terms.learn('A', 'Hermes and parakeet with Deepgram')
  assert.deepEqual(new Set(terms.get('A')), new Set(['Parakeet','Hermes','Deepgram']))
  assert.deepEqual(terms.get('B'), [])
  terms.clear('A')
  assert.deepEqual(terms.get('A'), [])
})

test('bounded vocabulary and expiry', () => {
  const v = new Vocabulary()
  for (let i=0;i<30;i++) v.learn('A','Project'+i)
  assert.equal(v.get('A').length,12)
  assert.ok(!v.get('A').includes('Project0'))
  for(let i=0;i<20;i++) v.learn('A', 'okay')
  assert.deepEqual(v.get('A'),[])
})

test('a transient cannot dispatch, sustained speech closes once', () => {
  const d = new Detector()
  assert.equal(d.frame(0.1), 'duck')
  assert.equal(d.frame(0), 'resume')
  assert.equal(d.frame(0.2), 'duck')
  assert.equal(d.frame(0.2), 'start')
  const events = Array.from({length:24},()=>d.frame(0))
  assert.equal(events.filter(x=>x==='end').length,1)
})

const loadVoice = Function('host',source.replace('export default','const plugin =') + '\nreturn {Voice, snapshot, prepare}')
const host = {state: {profile:{get:()=> 'one'}, focusedSessionId:{get:()=> 'chat'}, cwd:{get:()=>'/work'}}}
const {Voice,snapshot,prepare}=loadVoice(host)

test('no credentials, model or local runtime means no microphone', () => {
  const info = {status:{tts:'kokoro',stt:'mlx'},provider:'configured',model:'fast'}
  for(const asr of ['parakeet','deepgram']) assert.throws(()=>prepare(info,{asr}))
  assert.throws(()=>prepare({...info,provider:'auto'},{asr:'hermes'}))
})

test('late model output is fenced before synthesis', async () => {
  const paths=[]
  let finish
  const ctx = {rest:path=>{paths.push(path);return new Promise(resolve=>finish=resolve)}}
  const voice = new Voice(ctx,snapshot(),{},new Vocabulary(),()=>{})
  const answer = voice.answer('Parakeet',0)
  voice.revision++
  finish({text:'Unplayed'})
  await answer
  assert.deepEqual(paths,['/reply'])
  assert.deepEqual(voice.vocabulary.get(voice.owner.scope),['Parakeet'])
})

test('stop while permission is pending releases a late stream', async () => {
  let grant, stopped=false
  Object.defineProperty(globalThis,'navigator',{configurable:true,value:{mediaDevices:{
    getUserMedia:()=>new Promise(resolve=>grant=resolve)
  }}})
  const voice = new Voice({},snapshot(),{},new Vocabulary(),()=>{})
  const pending = voice.listen()
  voice.stop()
  grant({getTracks:()=>[{stop(){stopped=true}}]})
  await pending
  assert.ok(stopped)
})

const { taskFrom } = Function(source.replace('export default','const plugin =')+'\nreturn {taskFrom}')()
test('explicit requests bypass the routing call',()=>{
  assert.equal(taskFrom('Is this running in the background?'),null)
  assert.equal(taskFrom('Work in the background: Compare A and B.'),'Compare A and B.')
  assert.equal(taskFrom('In the background, compare the two plans.'),'compare the two plans.')
})

test('completion waits for a quiet gap and is marked only after playback', async () => {
  const task={state:'completed'}
  let play
  const audio=globalThis.Audio
  globalThis.Audio=class {play(){play=this}}
  try {
    const voice=new Voice({rest:async()=>({audio:'fixture'})},snapshot(),{},new Vocabulary(),()=>{})
    voice.work={active:()=>task}
    voice.stream={}
    voice.show({state:'Listening'})
    voice.detector.loud=1
    voice.notice()
    assert.equal(play,undefined)
    voice.detector.loud=0
    voice.notice()
    voice.notice()
    await new Promise(resolve=>setImmediate(resolve))
    assert.ok(play)
    assert.ok(!task.announced)
    play.onended()
    assert.ok(task.announced)
    assert.equal(voice.phase,'Listening')
    assert.equal(voice.player,null)
  } finally { globalThis.Audio=audio }
})

test('ending voice never cancels a worker', () => {
  const requests=[]
  const voice=new Voice({rest:async path=>requests.push(path)},snapshot(),{},new Vocabulary(),()=>{})
  voice.id='audio'
  voice.work={active:()=>({state:'running'})}
  voice.stop()
  assert.deepEqual(requests,['/cancel'])
})

test('explicit background command goes to the selected worker immediately',async()=>{
  const events=[]
  const voice=new Voice({rest:async path=>events.push(path)},snapshot(),{},new Vocabulary(),()=>{})
  voice.work={start:(_owner,goal)=>events.push(goal)}
  await voice.answer('In the background, compare sizes.',0)
  assert.deepEqual(events,['compare sizes.'])
  assert.equal(voice.phase,'Listening')
})

test('an interrupted draft helps the correction but is never reported as heard', async () => {
  const requests=[]
  const ctx={rest:async (path,{body})=>{requests.push({path,body});throw Error('stop after observation')}}
  const voice=new Voice(ctx,snapshot(),{},new Vocabulary(),()=>{})
  voice.player={pause(){},removeAttribute(){}}
  voice.draft='The Moon is slowly drifting away from Earth.'
  voice.frame(new Int16Array(512).fill(2000))
  voice.frame(new Int16Array(512).fill(2000))
  await voice.answer('Wait, make it shorter.',voice.revision)
  const body=requests.find(x=>x.path==='/reply').body
  assert.match(body.interrupted,/Moon/)
  assert.deepEqual(body.messages.map(x=>x.role),['user'])
})

function localSession(status = {}, prefs = {}) {
  let chat = 'A'
  const local = {
    state:{...host.state, focusedSessionId:{get:()=>chat}},
    profileRoutes:async()=>[{profile:'one',mode:'local'}],
    request:async()=>({provider:'chat-provider',model:'chat-model'})
  }
  const {session} = Function('host',source.replace('export default','const plugin =')+
    '\nreturn {session}')(local)
  const requests = []
  const ctx = {
    storage:{get:()=>prefs, set:()=>assert.fail('must not change saved settings')},
    rest:async path=>{
      requests.push(path)
      return {profile:'one',stt:'apple_mlx_stt',tts:'apple_kokoro',missing:['stt','tts'],
        whisper:true,mac:true,...status}
    }
  }
  return {app:session(ctx), requests, switchChat:()=>{chat='B'}}
}

test('missing workers require the explicit session-only action before capture',async()=>{
  const {app,requests}=localSession()
  await app.check()
  assert.match(app.state.error,/unavailable/)
  assert.equal(app.state.offer,undefined)
  assert.equal(app.state.local.asr,'whisper')
  assert.equal(app.state.local.voice,'mac')
  assert.equal(app.voice,null)
  app.useLocal()
  assert.equal(app.voice.prefs.recognition,'Local Whisper · English')
  assert.equal(app.voice.prefs.model,'chat-model')
  assert.deepEqual(requests,['/status'])
  app.stop()
  await app.check()
  assert.ok(app.state.local)
})

test('no local override for another profile, missing weights, stale host or explicit cloud choice',async()=>{
  for (const [status,prefs] of [[{profile:'two'}],[{whisper:false}],[{missing:undefined}],[{deepgram:false},{asr:'deepgram'}]]) {
    const {app}=localSession(status,prefs)
    await app.check()
    assert.ok(app.state.error)
    assert.ok(!app.state.offer && !app.state.local)
  }
})

test('switching chats invalidates the session-only choice',async()=>{
  const {app,switchChat}=localSession()
  await app.check()
  switchChat()
  app.useLocal()
  assert.deepEqual(app.state,{})
})

test('completion during a question joins its reply in one playback',async()=>{
  const task={state:'running'}
  const spoken=[]
  const ctx={rest:async (path,{body})=>{
    if (path==='/reply') {
      task.state='completed'
      return {text:'Seven days.'}
    }
    spoken.push(body.content)
    return {audio:'fixture'}
  }}
  const original=globalThis.Audio
  globalThis.Audio=class {play(){}}
  try {
    const voice=new Voice(ctx,snapshot(),{},new Vocabulary(),()=>{})
    voice.work={active:()=>task}
    voice.stream={}
    await voice.answer('How long is a week?',0)
    assert.deepEqual(spoken,['Your background task is complete. Seven days.'])
    assert.ok(!task.announced)
    voice.player.onended()
    assert.ok(task.announced)
    assert.equal(voice.history.at(-1).content,'Seven days.')
    assert.equal(spoken.length,1)
  } finally { globalThis.Audio=original }
})

test('a stop request silences the foreground without invoking the talker or worker',async()=>{
  const paths=[]
  const voice=new Voice({rest:async path=>paths.push(path)},snapshot(),{},new Vocabulary(),()=>{})
  voice.work={active:()=>({state:'running'})}
  await voice.answer('Stop talking.',0)
  assert.deepEqual(paths,[])
  assert.equal(voice.phase,'Listening')
})

test('cancelling during a progress request takes priority over its late response',async()=>{
  const {background}=Function('host',source.replace('export default','const plugin =')+
    '\nreturn {background}')(host)
  let finish
  const paths=[]
  const ctx={rest:async path=>{
    paths.push(path)
    if(path==='/progress') return new Promise(resolve=>finish=resolve)
    return {id:'child',state:path==='/work'?'running':'stopping'}
  }}
  const work=background(ctx,{show(){}})
  try {
    await work.start(snapshot(),'Write notes.',{workerProvider:'local',workerModel:'test'})
    const job=work.active()
    const pending=work.update(job,'/progress')
    await work.update(job,'/stop-work')
    finish({id:'child',state:'running'})
    await pending
    assert.deepEqual(paths,['/work','/progress','/stop-work'])
    assert.equal(job.state,'stopping')
  } finally { work.dispose() }
})

test('a routed profile must match the actual target, even if the alias matches',async()=>{
  const routed={...host,profileRoutes:async()=>[{profile:'one',mode:'local',targetProfile:'two'}],
    request:async()=>({})}
  const inspect=Function('host',source.replace('export default','const plugin =')+
    '\nreturn inspect')(routed)
  await assert.rejects(inspect({rest:async()=>({profile:'one',missing:[]})},snapshot()),/another profile/)
})

test('a late synthesis cannot start playback after a chat switch',async()=>{
  let finish
  let started=false
  const original=globalThis.Audio
  globalThis.Audio=class {play(){started=true}}
  let chat='a'
  const scoped=loadVoice({state:{...host.state,focusedSessionId:{get:()=>chat}}})
  try {
    const voice=new scoped.Voice({rest:()=>new Promise(resolve=>finish=resolve)},
      scoped.snapshot(),{},new Vocabulary(),()=>{})
    const pending=voice.speak('Only for chat A.',0)
    chat='b'
    finish({audio:'fixture'})
    await pending
    assert.equal(started,false)
    assert.deepEqual(voice.history,[])
  } finally { globalThis.Audio=original }
})

test('a repeated stop after a chat switch closes only the old microphone turn',()=>{
  const seen=[]
  let chat='a'
  const scoped=loadVoice({state:{...host.state,focusedSessionId:{get:()=>chat}}})
  const voice=new scoped.Voice({rest:async(path,{body})=>seen.push([path,body.id])},
    scoped.snapshot(),{},new Vocabulary(),()=>{})
  voice.id='old'
  chat='b'
  voice.stop()
  voice.stop()
  assert.deepEqual(seen,[['/cancel','old']])
})

test('stop talking holds a pending announcement until the next question',async()=>{
  const paths=[]
  const task={state:'completed'}
  const voice=new Voice({rest:async path=>paths.push(path)},snapshot(),{},new Vocabulary(),()=>{})
  voice.work={active:()=>task}
  voice.stream={}
  await voice.answer('Stop speaking!',0)
  voice.notice()
  assert.deepEqual(paths,[])
  assert.ok(!task.announced)
})

test('a completion cannot push a full answer over the speech request limit',async()=>{
  const text='x'.repeat(4000)
  const task={state:'completed'}
  const requests=[]
  const ctx={rest:async (path,{body})=>{
    if (path==='/reply') return {text}
    requests.push(body.content)
    return {audio:'fixture'}
  }}
  const original=globalThis.Audio
  globalThis.Audio=class {play(){}}
  try {
    const voice=new Voice(ctx,snapshot(),{},new Vocabulary(),()=>{})
    voice.work={active:()=>task}
    voice.stream={}
    await voice.answer('Tell me more.',0)
    assert.equal(requests[0].length,4000)
    voice.player.onended()
    await new Promise(resolve=>setImmediate(resolve))
    assert.equal(requests[1],'Your background task is complete.')
    voice.player.onended()
    assert.ok(task.announced)
  } finally { globalThis.Audio=original }
})

test('preflight distinguishes backend failure from model catalog failure without exposing errors',async()=>{
  for (const broken of ['backend','catalog']) {
    const fail=async()=>{throw Error('private transport details')}
    const local={...host,profileRoutes:async()=>[{profile:'one',mode:'local'}],
      request:broken==='catalog'?fail:async()=>({})}
    const inspect=Function('host',source.replace('export default','const plugin =')+
      '\nreturn inspect')(local)
    const ctx={rest:broken==='backend'?fail:async()=>({profile:'one',missing:[]})}
    await assert.rejects(inspect(ctx,snapshot()),error=>{
      assert.doesNotMatch(error.message,/private|transport/)
      assert.match(error.message,new RegExp(broken))
      assert.doesNotMatch(error.message,broken==='backend'?/catalog/:/backend/)
      return true
    })
  }
})

test('the model picker uses the exact local route even if the foreground socket is elsewhere',async()=>{
  const route={profile:'one',targetProfile:'one',mode:'local',connectionId:'this-device'}
  const calls=[]
  const routed={state:{...host.state,connectionId:{get:()=>route.connectionId}},
    profileRoutes:async connection=>{calls.push(connection);return [route]},
    request:async()=>assert.fail('must not ask an ambient gateway'),
    requestProfile:async (owner,method,params)=>{
      calls.push([owner,method,params])
      return {provider:'local',model:'test'}
    }}
  const {inspect,snapshot}=Function('host',source.replace('export default','const plugin =')+
    '\nreturn {inspect,snapshot}')(routed)
  const info=await inspect({rest:async()=>({profile:'one',missing:[]})},snapshot())
  assert.equal(info.model,'test')
  assert.deepEqual(calls,[route.connectionId,[route,'model.options',{explicit_only:true,session_id:'chat'}]])
})

test('a local chat stays pinned to its connection when the active gateway belongs elsewhere',()=>{
  let owner={profile:'one',connectionId:'local'}
  const local=loadVoice({state:{...host.state,focusedSessionOwner:{get:()=>owner},
    connectionId:{get:()=>'elsewhere'}}})
  const current=local.snapshot()
  assert.equal(current.connection,'local')
  const voice=new local.Voice({},current,{},new Vocabulary(),()=>{})
  owner=null
  assert.ok(!voice.current())
  assert.ok(!local.snapshot().chat)
})

test('only a missing live chat can offer the same profile’s model for review',async()=>{
  const route={profile:'one',targetProfile:'one',mode:'local',connectionId:'local'}
  for (const reason of ['not_found','permission_denied','profile_mismatch','invalid_params']) {
    const calls=[]
    const local={state:{...host.state,connectionId:{get:()=>'local'}},
      profileRoutes:async()=>[route],requestProfile:async (owner,method,params)=>{
        assert.equal(owner,route)
        calls.push(params)
        if(params.session_id) throw Object.assign(Error(reason),{code:4001})
        return {provider:'configured',model:'from-profile'}
      }}
    const {session}=Function('host',source.replace('export default','const plugin =')+
      '\nreturn {session}')(local)
    const app=session({storage:{get:(k,d)=>d},
      rest:async()=>({profile:'one',missing:[],stt:'configured',tts:'configured'})})
    await app.check()
    if (reason==='not_found') {
      assert.equal(app.voice.prefs.profileModel,true)
      assert.equal(app.voice.prefs.workerModel,'from-profile')
      app.stop()
      assert.equal(calls.length,2)
    } else {
      assert.ok(app.state.error)
      assert.equal(app.state.offer,undefined)
      assert.equal(calls.length,1)
    }
  }
})

test('busy ASR retries only admission and sends the final audio once',async()=>{
  const calls=[]
  const ctx={rest:async path=>{
    calls.push(path)
    if(calls.length===1) throw Error('409: {"detail":"Finish the active voice turn first."}')
    return path==='/start' ? {id:'new'} : {text:''}
  }}
  const voice=new Voice(ctx,snapshot(),{asr:'hermes'},new Vocabulary(),()=>{})
  const old=Uint8Array.prototype.toBase64
  if(!old) Uint8Array.prototype.toBase64=function(){return Buffer.from(this).toString('base64')}
  try {
    await voice.send({sequence:0,rev:0},[new Int16Array(512)],true)
    assert.deepEqual(calls,['/start','/start','/chunk'])
    assert.equal(voice.id,null)
  } finally {if(!old) delete Uint8Array.prototype.toBase64}
})

test('ending voice or superseding a waiting turn drops its pending retry',async()=>{
  for (const change of [v=>v.stop(),v=>v.revision++]) {
    const calls=[]
    const voice=new Voice({rest:async path=>{
      calls.push(path)
      setImmediate(()=>change(voice))
      throw Error('Finish the active voice turn first.')
    }},snapshot(),{asr:'hermes'},new Vocabulary(),()=>{})
    await voice.send({sequence:0,rev:0},[],true)
    assert.deepEqual(calls,['/start'])
  }
})

test('other errors never retry admission',async()=>{
  const calls=[]
  const voice=new Voice({rest:async path=>{
    calls.push(path)
    throw Error('409: invalid provider')
  }},snapshot(),{asr:'hermes'},new Vocabulary(),()=>{})
  await assert.rejects(voice.send({sequence:0,rev:0},[],true),/invalid provider/)
  assert.deepEqual(calls,['/start'])
})

test('Hermes batches fit the packet limit and preserve the end of speech',async()=>{
  const voice=new Voice({},snapshot(),{asr:'hermes'},new Vocabulary(),()=>{})
  const sent=[]
  voice.send=async(_turn,frames,end)=>sent.push([frames.length,end])
  for(let i=0;i<80;i++) voice.frame(new Int16Array(512).fill(1800))
  for(let i=0;i<22;i++) voice.frame(new Int16Array(512))
  await voice.chain
  assert.deepEqual(sent,[[40,false],[40,false],[22,true]])
  assert.ok(sent.every(([n])=>Math.ceil(n*1024/3)*4<=65536))
})

test('the conversation and automatic task use separate catalog entries',async()=>{
  const talker=JSON.stringify(['chat','quick'])
  const worker=JSON.stringify(['agent','deep'])
  const info={status:{stt:'mlx',tts:'speech'},profileModel:true,provider:'fallback',model:'fallback',
    options:new Map([[talker,'Quick'],[worker,'Deep']])}
  const prefs=prepare(info,{talker,worker,asr:'hermes'})
  assert.deepEqual([prefs.provider,prefs.model],['chat','quick'])
  assert.deepEqual([prefs.workerProvider,prefs.workerModel],['agent','deep'])
  const requests=[]
  const {background}=Function('host',source.replace('export default','const plugin =')+
    '\nreturn {background}')(host)
  const work=background({rest:async (path,{body})=>{
    requests.push({path,body})
    return {state:'completed',id:'child'}
  }},{show(){}})
  try {
    await work.start(snapshot(),'Summarize.',prefs)
    const [{path,body}]=requests
    assert.deepEqual([path,body.provider,body.model,body.dispatch],['/work','agent','deep','explicit'])
  } finally {work.dispose()}
})

test('a removed background model cannot silently fall back to the profile',()=>{
  const info={provider:'chat',model:'quick',options:new Map(),status:{stt:'mlx',tts:'speech'}}
  assert.throws(()=>prepare(info,{worker:'["old","gone"]'}),/background/i)
  assert.equal(prepare(info,{worker:''}).workerModel,'quick')
})

test('one explicit waveform click starts the configured mic without a Start prompt',async()=>{
  const {app}=localSession({missing:[],stt:'mlx_stt',tts:'configured'})
  let requests=0
  Object.defineProperty(globalThis,'navigator',{configurable:true,value:{mediaDevices:{
    getUserMedia:()=>{requests++;return new Promise(()=>{})}
  }}})
  await app.check()
  assert.equal(requests,1)
  assert.ok(app.voice)
  assert.equal(app.state.offer,undefined)
  app.stop()
})

test('a preview can show words but only the final can dispatch work',async()=>{
  let shown,proposed
  const v=new Voice({rest:async path=>path==='/start'?{id:'preview'}:
    {text:'In the background, write a draft.'}},snapshot(),
    {asr:'hermes',recognition:'mlx_stt'},new Vocabulary(),s=>shown=s)
  v.work={start:(_owner,goal)=>{proposed=goal;return true}}
  const old=Uint8Array.prototype.toBase64
  if(!old) Uint8Array.prototype.toBase64=function(){return Buffer.from(this).toString('base64')}
  try {
    for(let i=0;i<50;i++) v.frame(new Int16Array(512).fill(1900))
    await v.chain
    assert.match(shown.caption,/write a draft/)
    assert.equal(proposed,undefined)
    assert.equal(v.history.length,0)
    for(let i=0;i<26;i++) v.frame(new Int16Array(512))
    await v.chain
    assert.equal(proposed,'write a draft.')
  } finally {if(!old)delete Uint8Array.prototype.toBase64}
})

test('shows final words while waiting for a reply and never speaks an expired answer',async()=>{
  let shown,finish
  const v=new Voice({rest:()=>new Promise(resolve=>finish=resolve)},snapshot(),{},new Vocabulary(),s=>shown=s)
  const pending=v.answer('What color is a banana?',0)
  assert.equal(shown?.caption,'What color is a banana?')
  v.stop()
  finish({text:'Yellow.'})
  await pending
  assert.equal(v.player,undefined)
})

test('local macOS voice can be interrupted without cancelling the job',async()=>{
  let stopped=0,played
  globalThis.speechSynthesis={getVoices:()=>[{localService:true,lang:'en-US',default:true}],
    speak:u=>{played=u},cancel:()=>stopped++}
  globalThis.SpeechSynthesisUtterance=class{constructor(text){this.text=text}}
  try {
    const v=new Voice({rest:async()=>assert.fail('unexpected network')},snapshot(),{voice:'mac'},new Vocabulary(),()=>{})
    await v.speak('The Moon goes around the Earth.',0)
    assert.match(played.text,/Moon/)
    for(let i=0;i<2;i++) v.frame(new Int16Array(512).fill(2000))
    assert.equal(stopped,1)
    assert.match(v.interrupted,/Moon/)
  } finally {delete globalThis.speechSynthesis;delete globalThis.SpeechSynthesisUtterance}
})

test('brief mechanical sounds cannot cancel a reply on the local MLX route',()=>{
  const v=new Voice({},snapshot(),{asr:'hermes',recognition:'mlx_stt'},new Vocabulary(),()=>{})
  let stops=0
  v.player={pause(){stops++},removeAttribute(){},volume:1}
  for(let i=0;i<2;i++) v.frame(new Int16Array(512).fill(2000))
  v.frame(new Int16Array(512))
  assert.equal(stops,0)
  assert.equal(v.player.volume,1)
  assert.equal(v.revision,0)
  assert.equal(v.turn,undefined)
  for(let i=0;i<3;i++) v.frame(new Int16Array(512).fill(1800))
  assert.equal(stops,1)
  assert.equal(v.revision,1)
})

test('a silent final clears a tentative caption without chat, speech or work',async()=>{
  let shown
  const v=new Voice({rest:async path=>{
    assert.equal(path,'/chunk')
    return {text:''}
  }},snapshot(),{asr:'hermes',recognition:'mlx_stt'},new Vocabulary(),s=>shown=s)
  v.id='silent'
  v.work={start:()=>assert.fail('no task from noise'),active:()=>null}
  const orig=Uint8Array.prototype.toBase64
  if(!orig) Uint8Array.prototype.toBase64=function(){return Buffer.from(this).toString('base64')}
  try {
    await v.send({id:'silent',rev:0,sequence:1},[new Int16Array(512)],true)
    assert.deepEqual(shown,{state:'Listening'})
    assert.equal(v.history.length,0)
    assert.equal(v.id,null)
  } finally {if(!orig) delete Uint8Array.prototype.toBase64}
})

test('Nemotron displays incremental text and dispatches only the final transcript',async()=>{
  let shown,goal
  const ctx={rest:async(path,{body})=>path==='/start'?{id:'n'}:
    body.end?{text:'In the background, compare two plans.'}:{partial:'In the background, compare'}}
  const info={status:{nemotron:true,mac:true},provider:'local',model:'test'}
  const prefs=prepare(info,{asr:'nemotron',voice:'mac'})
  assert.match(prefs.recognition,/Nemotron.*English/)
  const v=new Voice(ctx,snapshot(),prefs,new Vocabulary(),s=>shown=s)
  v.work={start:(_owner,text)=>{goal=text;return true}}
  const old=Uint8Array.prototype.toBase64
  if(!old)Uint8Array.prototype.toBase64=function(){return Buffer.from(this).toString('base64')}
  try {
    const turn={rev:0,sequence:0}
    await v.send(turn,[new Int16Array(512)],false)
    assert.equal(shown.caption,'In the background, compare')
    assert.equal(goal,undefined)
    await v.send(turn,[new Int16Array(512)],true)
    assert.equal(goal,'compare two plans.')
  } finally {if(!old)delete Uint8Array.prototype.toBase64}
  assert.throws(()=>prepare({...info,status:{mac:true}},{asr:'nemotron',voice:'mac'}),/Nemotron/)
})

test('Nemotron waits for speech evidence before changing playback or revision',async()=>{
  const original=Uint8Array.prototype.toBase64
  if(!original) Uint8Array.prototype.toBase64=function(){return Buffer.from(this).toString('base64')}
  try {
    const ctx={rest:async p=>p==='/start'?{id:'a'}:{}}
    const v=new Voice(ctx,snapshot(),{asr:'nemotron'},new Vocabulary(),()=>{})
    let stops=0
    v.player={volume:1,pause(){stops++},removeAttribute(){}}
    v.draft='Here are the phases of the Moon.'
    for(let i=0;i<10;i++) v.frame(new Int16Array(512).fill(2700))
    await v.chain
    assert.equal(stops,0)
    assert.equal(v.player.volume,1)
    assert.equal(v.revision,0)
    const t=v.turn
    ctx.rest=async()=>({partial:'the phases of the moon'})
    await v.send(t,[new Int16Array(512)],false)
    assert.equal(stops,0)
    ctx.rest=async()=>({verified:true})
    await v.send(t,[new Int16Array(512)],false)
    assert.equal(stops,1)
    assert.equal(v.revision,1)
    assert.match(v.interrupted,/Moon/)
  } finally {if(!original)delete Uint8Array.prototype.toBase64}
})

test('an enrolled profile cannot silently fall through to a different recognizer',()=>{
  const status={stt:'mlx_stt',nemotron:true,enrolled:true,speaker:true,mac:true}
  const info={status,provider:'local',model:'fast'}
  assert.throws(()=>prepare(info,{asr:'hermes',voice:'mac'}),/Voice ID/)
  assert.equal(prepare(info,{asr:'nemotron',voice:'mac'}).asr,'nemotron')
  status.speaker=false
  assert.throws(()=>prepare(info,{asr:'nemotron',voice:'mac'}),/Voice ID/)
})

test('a rejected tap and a completed echo both leave the current voice alone',async()=>{
  const original=Uint8Array.prototype.toBase64
  if(!original) Uint8Array.prototype.toBase64=function(){return Buffer.from(this).toString('base64')}
  try {
    for (const text of ['', 'Phases of the Moon.']) {
      const ctx={rest:async path=>path==='/start'?{id:'x'}:{text}}
      const v=new Voice(ctx,snapshot(),{asr:'nemotron'},new Vocabulary(),()=>{})
      const player={volume:1,pause(){assert.fail('silenced')},removeAttribute(){}}
      v.player=player
      v.draft='Here are the phases of the Moon.'
      v.show({state:'Speaking'})
      for(let i=0;i<32;i++)v.frame(new Int16Array(512).fill(i<6?2600:0))
      await v.chain
      assert.equal(v.phase,'Speaking')
      assert.equal(v.player,player)
      assert.equal(v.revision,0)
      assert.equal(v.history.length,0)
      assert.equal(v.id,null)
    }
  } finally {if(!original)delete Uint8Array.prototype.toBase64}
})

test('the composer leaves call entry to Talk to Hermes and keeps one end control',()=>{
  assert.doesNotMatch(source,/area:COMPOSER_AREAS.actions/)
  const render=Function('useState','useEffect','h',source.replace('export default','const plugin =')+
    '\nreturn Controls')(s=>[s],()=>{},(type,props,...children)=>({type,props,children}))
  assert.equal(render({app:{state:{state:'Listening'}}}).props['aria-label'],'End call')
})

test('quiet Nemotron input can reach Voice ID without claiming transcription',async()=>{
  const orig=Uint8Array.prototype.toBase64
  if(!orig) Uint8Array.prototype.toBase64=function(){return Buffer.from(this).toString('base64')}
  try {
    const states=[]
    let packets=0
    const v=new Voice({rest:async p=>{
      if(p==='/start')return {id:'quiet'}
      packets++
      return {rejected:true}
    }},snapshot(),{asr:'nemotron',enrolled:true},new Vocabulary(),state=>states.push(state))
    v.show({state:'Listening'})
    for(let i=0;i<65;i++) {
      v.frame(new Int16Array(512).fill(i<42?500:0))
      await v.chain
    }
    await v.chain
    assert.ok(packets>=5)
    assert.equal(v.revision,0)
    assert.ok(!states.find(s=>s.state==='Transcribing…'))
    assert.match(states.at(-1).caption,/confirm/i)
  } finally {if(!orig)delete Uint8Array.prototype.toBase64}
})

const getBackground = Function('host',source.replace('export default','const plugin =')+
  '\nreturn background')(host)

test('a reset during polling resumes the existing subagent without launching another',async()=>{
  const calls=[], timers=[]
  const schedule=globalThis.setTimeout
  globalThis.setTimeout=(fn,delay)=>{timers.push({fn,delay});return 1}
  const ctx={rest:async (path,{body})=>{
    calls.push([path,body.nonce])
    if(calls.length===2) throw Error('read ECONNRESET')
    return {id:'child-A',state:path==='/work'?'running':'completed',result:path==='/work'?'':'Guide'}
  }}
  const work=getBackground(ctx,{show(){}})
  try {
    await work.start(snapshot(),'Write a guide.',{workerModel:'sol'})
    const job=work.active()
    await timers.at(-1).fn()
    assert.equal(job.state,'disconnected')
    assert.equal(job.id,'child-A')
    assert.equal(job.failures,1)
    await timers.at(-1).fn()
    assert.equal(job.state,'completed')
    assert.equal(job.result,'Guide')
    assert.equal(new Set(calls.map(c=>c[1])).size,1)
    assert.deepEqual(calls.map(c=>c[0]),['/work','/progress','/progress'])
  } finally { work.dispose();globalThis.setTimeout=schedule }
})

function testStream(ctx, run) {
  const orig=Uint8Array.prototype.toBase64
  if(!orig) Uint8Array.prototype.toBase64=function(){return Buffer.from(this).toString('base64')}
  const v=new Voice(ctx,snapshot(),{asr:'nemotron',enrolled:true},new Vocabulary(),()=>{})
  v.show({state:'Listening'})
  return run(v).finally(()=>{if(!orig)delete Uint8Array.prototype.toBase64})
}
function frames(v,n,level=2000) {
  for(let i=0;i<n;i++) v.frame(new Int16Array(512).fill(level))
}

test('a blocked local decoder coalesces queued frames and commits a single complete utterance',async()=>{
  let ready
  const packets=[]
  await testStream({rest:async(path,{body})=>{
    if(path==='/start')return new Promise(resolve=>ready=resolve)
    assert.equal(path,'/chunk')
    packets.push(body)
    return body.end?{text:'The Moon.'}:{verified:true}
  }},async v=>{
    const replies=[]
    v.answer=text=>replies.push(text)
    frames(v,20)
    await new Promise(r=>setImmediate(r))
    frames(v,280)
    frames(v,22,0)
    ready({id:'n'})
    await v.chain
    assert.ok(!v.stopped)
    assert.deepEqual(replies,['The Moon.'])
    assert.equal(packets.reduce((n,p)=>n+Buffer.from(p.audio,'base64').length,0),322*1024)
    assert.ok(packets.every((p,i)=>p.sequence===i && p.audio.length<=65536))
    assert.ok(packets.length<=12)
  })
})

test('a reset discards the broken decoder, rechecks the buffered audio and keeps listening',async()=>{
  let starts=0
  const replies=[]
  const ctx={rest:async(path,{body})=>{
    if(path==='/start')return {id:String(++starts)}
    if(path==='/cancel')return {}
    if(body.id==='1')throw Error('read ECONNRESET')
    return body.end?{text:'wait'}:{verified:true}
  }}
  await testStream(ctx,async v=>{
    v.answer=text=>replies.push(text)
    frames(v,40)
    frames(v,22,0)
    await v.chain
    assert.equal(starts,2)
    assert.ok(!v.stopped)
    assert.deepEqual(replies,['wait'])
  })
})

test('a saved result refreshes only its stored chat, without submitting another prompt',async()=>{
  const calls=[]
  let stored='local-a'
  const h={state:{...host.state,focusedStoredSessionId:{get:()=>stored}},
    openSession:async(...args)=>calls.push(args)}
  const {background,snapshot}=Function('host',source.replace('export default','const plugin =')+
    '\nreturn {background,snapshot}')(h)
  const ctx={rest:async (path,{body})=>{
    assert.equal(path,'/work')
    assert.equal(body.stored_chat,'local-a')
    assert.equal(body.profile,'one')
    return {id:'kid',state:'completed',result:'Entire guide',saved:true}
  }}
  const work=background(ctx,{show(){}})
  await work.start(snapshot(),'Write a guide.',{workerModel:'sol'})
  assert.deepEqual(calls,[['local-a',{profile:'one',refreshInPlace:true}]])
  work.dispose()
})

test('a second unverified sound cannot displace a buffered sentence',async()=>{
  const replies=[]
  let count=0
  await testStream({rest:async(path,{body})=>{
    if(path==='/start')return {id:String(++count)}
    return body.id==='1'?(body.end?{text:'Explain the moon.'}:{verified:true}):{}
  }},async v=>{
    v.answer=text=>replies.push(text)
    frames(v,40);frames(v,22,0);frames(v,4);frames(v,22,0)
    await v.chain
    assert.deepEqual(replies,['Explain the moon.'])
    assert.ok(!v.stopped)
  })
})

test('talker can hand off the committed question once, without a second routing request',async()=>{
  const paths=[]
  const ctx={rest:async(path,{body})=>{
    paths.push([path,body])
    if(path==='/reply')return {delegate:true}
    return {state:'running',id:'worker'}
  }}
  const v=new Voice(ctx,snapshot(),{workerModel:'sol'},new Vocabulary(),()=>{})
  v.work=getBackground(ctx,{show(){}})
  try {
    const text='Derive the solution and write a detailed explanation.'
    await v.answer(text,0)
    assert.deepEqual(paths.map(x=>x[0]),['/reply','/work'])
    assert.equal(paths[0][1].allow_delegate,true)
    assert.equal(paths[1][1].goal,text)
    assert.equal(paths[1][1].dispatch,'router')
    assert.equal(v.phase,'Listening')
    await v.answer('In the background, duplicate.',0)
    assert.equal(paths.length,2)
  } finally {v.work.dispose()}
})

test('stale router decisions cannot launch work',async()=>{
  const v=new Voice({rest:async()=>{v.revision++;return {delegate:true}}},snapshot(),{},new Vocabulary(),()=>{})
  v.work={active:()=>null,start:()=>assert.fail('obsolete turn')}
  await v.answer('Compute a plan.',0)
})

test('live local captions and final text use the same bounded project spellings',async()=>{
  const captions=[],answers=[]
  await testStream({rest:async(path,{body})=>{
    if(path==='/start')return {id:'asr'}
    return body.end?{text:'Use deep gram and Nemotran.'}:{partial:'Use deep gram',verified:true}
  }},async v=>{
    v.vocabulary.learn(v.owner.scope,'Deepgram and Nemotron')
    v.answer=text=>answers.push(text)
    v.show=s=>captions.push(s.caption)
    frames(v,20)
    await v.chain
    frames(v,22,0)
    await v.chain
    assert.ok(captions.includes('Use Deepgram'))
    assert.deepEqual(answers,['Use Deepgram and Nemotron.'])
  })
})

test('context correction leaves uncertain words, commands, addresses and other projects alone',()=>{
  const terms=new Vocabulary()
  terms.learn('A','Deepgram Nemotron Nemotren MLX')
  assert.equal(terms.correct('A','M L X and Nemotran'), 'MLX and Nemotran')
  assert.equal(terms.correct('A','stop talking. https://nemotran.com me@deepgram.com'), 'stop talking. https://nemotran.com me@deepgram.com')
  assert.equal(terms.correct('B','deep gram'), 'deep gram')
})

test('Listening never meters raw taps or unverified candidates on Nemotron',()=>{
  const levels=[]
  const v=new Voice({},snapshot(),{asr:'nemotron',enrolled:true},null,s=>{
    if (s.level != null) levels.push(s.level)
  })
  v.show({state:'Listening'})
  frames(v,1,6400)
  frames(v,2,0)
  frames(v,4,4000)
  assert.deepEqual(levels,[0,0,0])
})

test('a tap in the middle of a fixed pause does not reset turn stop',()=>{
  const v=new Voice({},snapshot(),{asr:'nemotron'},null,()=>{})
  v.enqueue=()=>{}
  frames(v,8)
  frames(v,10,0)
  frames(v,1,6400)
  frames(v,11,0)
  assert.ok(!v.turn)
})

test('semantic endpoints follow classified pauses, survive taps and reset on real speech',async()=>{
  for(const complete of [true,false]){
    const responses=[]
    const v=new Voice({},snapshot(),{asr:'nemotron',semantic:true,hints:false},null,()=>{})
    let quiet=0
    v.post=async(path,body)=>{
      if(path==='/start') {assert.equal(body.semantic,true);return {id:'test'}}
      if(body.end)return {text:'Answer me.'}
      return {verified:true,quiet,complete:quiet>=5?complete:null,partial:'Answer me.'}
    }
    v.answer=text=>responses.push(text)
    v.live={}
    const run=async(n,level)=>{frames(v,n,level);await v.chain}
    await run(5,1800)
    assert.ok(!v.stopped)
    for (quiet=5;quiet<=10;quiet+=5)await run(5,0)
    quiet=0
    await run(5,1800)
    assert.ok(v.turn)
    const limit=complete?14:40
    for (quiet=1;quiet<=limit;quiet++){
      await run(1,quiet===9?7000:0)
      if(quiet<limit)assert.equal(responses.length,0)
    }
    assert.deepEqual(responses,['Answer me.'])
  }
})

test('resumed speech vetoes an old complete decision across the packet boundary',()=>{
  const v=new Voice({},snapshot(),{asr:'nemotron',semantic:true},null,()=>{})
  v.enqueue=()=>{}
  frames(v,10)
  frames(v,8,0)
  frames(v,6)
  // Two frames of new speech in the last packet were insufficient for Silero.
  v.turn.pause={at:20,quiet:10,complete:true}
  frames(v,1,0)
  assert.ok(v.turn)
})

test('a new syllable at the deadline gets a chance to resolve',()=>{
  const v=new Voice({},snapshot(),{asr:'nemotron',semantic:true},null,()=>{})
  v.enqueue=()=>{}
  frames(v,10)
  frames(v,13,0)
  v.turn.pause={at:20,quiet:10,complete:true}
  frames(v,1)
  assert.ok(v.turn)
})

test('a long noise burst stays silent, only a failed speaker check shows a Voice ID hint',async()=>{
  for(const rejected of [false,true]){
    await testStream({rest:async path=>path==='/start'?{id:'n'}:{text:'',rejected}},async v=>{
      v.show({state:'Listening'})
      frames(v,34)
      frames(v,23,0)
      await v.chain
      assert.equal(Boolean(v.hint),rejected)
    })
  }
})

test('semantic turn detection defaults on for a capable local Nemotron route only',()=>{
  const info={status:{semantic:true,nemotron:true,mac:true},provider:'provider',model:'talker'}
  const prefs={asr:'nemotron',voice:'mac',native:true,adaptive:true}
  assert.equal(prepare(info,prefs).semantic,true)
  const off=prepare(info,{...prefs,semanticTurns:false})
  assert.equal(off.semantic,false)
  assert.equal(off.adaptive,false)
  info.status.semantic=false
  assert.equal(prepare(info,prefs).semantic,false)
  assert.equal(prepare(info,prefs).adaptive,true)
})

test('active vocabulary reconciles spoken names before routing, including partial captions',()=>{
  const terms=new Vocabulary()
  terms.learn('A','MLX Parakeet Cauliflower')
  for (const final of [false,true]) {
    const input='Use em el ex with pair a keet, not 2.'
    assert.equal(terms.correct('A',input,[],final),'Use MLX with Parakeet, not 2.')
    assert.equal(terms.correct('B',input,[],final),input)
    assert.equal(terms.correct('A','pair a keet',['Pairakeet'],final),'pair a keet')
  }
})

test('an explicit spelling question can introduce an acronym without prior project terms',()=>{
  const terms=new Vocabulary()
  assert.equal(terms.correct('A','What does em el ex mean on a Mac?'), 'What does MLX mean on a Mac?')
  assert.equal(terms.correct('A','What does a s r stand for?'), 'What does ASR stand for?')
  assert.equal(terms.correct('A','What does a bee mean?'), 'What does a bee mean?')
  assert.equal(terms.correct('A','Use em el ex in the draft.'), 'Use em el ex in the draft.')
})

test('Deepgram uses the enrolled local gate with Heart and separate cloud consent',()=>{
  const status={deepgram:true,enrolled:true,speaker:true,semantic:true,predictive:true}
  const info={status,savedTalker:['local','fast']}
  const prefs={asr:'deepgram',voice:'heart',talker:'saved',native:true,hints:true,predictive:true}
  const offered=prepare(info,prefs)
  assert.equal(offered.hints,false)
  assert.equal(offered.semantic,true)
  assert.equal(offered.predictive,true)
  assert.equal(prepare(info,{...prefs,cloudHints:true}).hints,true)
})

test('Nemotron defaults to the Mac profile and respects an explicit provider',()=>{
  const {preferences}=Function(source.replace('export default','const plugin =')+'\nreturn {preferences}')()
  const ctx={storage:{get:(_,fallback)=>fallback}}
  assert.equal(preferences(ctx,'default').asr,'nemotron')
  assert.equal(preferences(ctx,'second').asr,'hermes')
  ctx.storage.get=(key,fallback)=>key==='voice.default'?{asr:'deepgram'}:fallback
  assert.equal(preferences(ctx,'default').asr,'deepgram')
})

test('remote recognition must match the selected worker and enrolled user',()=>{
  const prefs={asr:'titan-eou',voice:'mac',hints:true}
  const status={speaker:true,enrolled:true,mac:true,remote:'titan-eou',semantic:true}
  const info={provider:'local',model:'test',status}
  const ready=prepare(info,prefs)
  assert.match(ready.recognition,/SCL-Titan.*EOU/)
  assert.ok(ready.semantic && ready.hints)
  status.remote='titan-nemotron'
  assert.throws(()=>prepare(info,prefs),/SCL-Titan/)
  status.enrolled=false
  assert.throws(()=>prepare(info,prefs,true),/Voice ID/)
})

test('a remote reset never replays buffered audio',async()=>{
  const v=new Voice({},snapshot(),{asr:'titan-eou',enrolled:true},new Vocabulary(),()=>{})
  let calls=0
  v.send=async()=>{ calls++; throw Error('read ECONNRESET') }
  const turn={rev:v.revision,ended:true,frames:[new Int16Array(512)],offset:0}
  await assert.rejects(v.drain(turn),/ECONNRESET/)
  assert.equal(calls,1)
  assert.equal(turn.frames.length,0)
})

test('a verified short playback interruption gets a shorter release unless speech resumes',async()=>{
  for(const resume of [false,true]){
    const v=new Voice({},snapshot(),{asr:'nemotron',semantic:true,enrolled:true,hints:false},null,()=>{})
    const ended=[]
    v.desk={turnTarget(){},notice(){}}
    v.live={}
    v.player={volume:1,pause(){},removeAttribute(){}}
    v.lastSpeech='Here is the explanation.'
    v.show({state:'Speaking'})
    v.post=async (path,body)=>{
      if(path==='/start') return {id:'short'}
      if(body.end){ended.push(body);return {text:''}}
      return {duck:true}
    }
    frames(v,10)
    await v.chain
    frames(v,8,0)
    await v.chain
    assert.equal(v.player.volume,.06)
    assert.equal(ended.length,0)
    if(resume)frames(v,4)
    else frames(v,4,0)
    await v.chain
    assert.equal(ended.length,resume?0:1)
    if(!resume)assert.equal(v.player.volume,1)
  }
})

test('a shorter semantic deadline respects a new syllable and an explicit hold',()=>{
  for(const [target,level,end] of [[10,0,true],[10,2400,false],[40,0,false]]){
    const v=new Voice({},snapshot(),{asr:'nemotron',semantic:true},null,()=>{})
    v.enqueue=()=>{}
    frames(v,10)
    frames(v,9,0)
    v.turn.pause={at:19,quiet:9,complete:true,target}
    frames(v,1,level)
    assert.equal(v.turn===null,end)
  }
})

test('only the verified Nemotron preview splits a packet before the first caption',()=>{
  const v=new Voice({},snapshot(),{asr:'nemotron',semantic:true},null,()=>{})
  const turn={offset:20,candidate:true}
  assert.equal(v.packetFrames(turn),5)
  turn.pause={quiet:0,verified:true}
  // The echo guard can still be waiting for words from a verified speaker.
  assert.equal(v.packetFrames(turn),4)
  v.player={}
  assert.equal(v.packetFrames(turn),5)
  v.player=null
  turn.candidate=false
  assert.equal(v.packetFrames(turn),4)
  turn.offset=24
  assert.equal(v.packetFrames(turn),1)
  turn.offset=25
  turn.caption='Please'
  assert.equal(v.packetFrames(turn),5)
  turn.caption=''
  turn.offset=40
  assert.equal(v.packetFrames(turn),5)
  const cloud=new Voice({},snapshot(),{asr:'deepgram'},null,()=>{})
  assert.equal(cloud.packetFrames({offset:20}),5)
})

test('continuous unverified speech never ends the call or gets submitted, even with a late start',async()=>{
  const cancelled=[],answers=[]
  let begin,starts=0
  await testStream({rest:async(path,{body})=>{
    if(path==='/start')return ++starts===1?new Promise(resolve=>begin=resolve):{id:'next'}
    if(path==='/cancel'){cancelled.push(body.id);return {}}
    return body.end ? {text:'My question.'} : {verified:true,partial:'My'}
  }},async v=>{
    v.answer=text=>answers.push(text)
    frames(v,10)
    await new Promise(r=>setImmediate(r))
    frames(v,923)
    begin({id:'room'})
    await v.chain
    assert.ok(!v.stopped)
    assert.deepEqual(cancelled,['room'])
    assert.deepEqual(answers,[])
    frames(v,30)
    frames(v,22,0)
    await v.chain
    assert.deepEqual(answers,['My question.'])
  })
})

test('a speaker change discards partial words and keeps listening for the owner',async()=>{
  const cancelled=[],answers=[]
  let packets=0
  await testStream({rest:async(path,{body})=>{
    if(path==='/start')return {id:'a'}
    if(path==='/cancel'){cancelled.push(body.id);return {}}
    if(body.end)return {text:'Stop task.'}
    return ++packets===1?{verified:true,partial:'Please'}:{rejected:true,speaker_changed:true}
  }},async v=>{
    v.answer=text=>answers.push(text)
    frames(v,10)
    await v.chain
    frames(v,5)
    await v.chain
    frames(v,30,0)
    await v.chain
    assert.deepEqual(cancelled,['a'])
    assert.deepEqual(answers,[])
    assert.equal(v.transcript,null)
    assert.equal(v.phase,'Listening')
    assert.ok(!v.stopped)
  })
})

test('background voices rotate without stopping playback or touching a pending answer',async()=>{
  let starts=0,cancels=0
  await testStream({rest:async path=>{
    if(path==='/start')return {id:String(++starts)}
    if(path==='/cancel')cancels++
    return {}
  }},async v=>{
    const player=v.player={volume:1,pause(){assert.fail('interrupted')}}
    v.lastSpeech='Working on the report.'
    v.show({state:'Speaking'})
    for(let i=0;i<200;i++){frames(v,5);await v.chain}
    assert.ok(cancels>=6)
    assert.equal(v.revision,0)
    assert.equal(v.phase,'Speaking')
    assert.equal(v.player,player)
    assert.equal(v.player.volume,1)
    assert.ok(!v.stopped)
  })
})

test('a verified turn at the duration limit is never submitted and the next question works',async()=>{
  const answers=[]
  let cancelled=0
  await testStream({rest:async(path,{body})=>{
    if(path==='/start')return {id:'owner'}
    if(path==='/cancel'){cancelled++;return {}}
    return body.end?{text:'A fresh question.'}:{verified:true,partial:'Draft'}
  }},async v=>{
    v.answer=text=>answers.push(text)
    frames(v,10)
    await v.chain
    frames(v,923)
    await v.chain
    assert.ok(!v.stopped)
    assert.equal(v.transcript,null)
    assert.equal(cancelled,1)
    assert.deepEqual(answers,[])
    frames(v,22,0)
    frames(v,15)
    frames(v,22,0)
    await v.chain
    assert.deepEqual(answers,['A fresh question.'])
  })
})

test('continuous room speech needs a fresh, complete, verified isolated pause',()=>{
  for(const [pause,ends] of [
    [{},true],[{quiet:13},false],[{complete:false},false],[{at:14},false],
    [{isolated:false},false],[{verified:false},false],[{target:24},false]
  ]){
    const v=new Voice({},snapshot(),{asr:'nemotron',semantic:true},null,()=>{})
    v.enqueue=()=>{}
    frames(v,20)
    v.turn.candidate=false
    v.turn.pause={at:20,quiet:14,complete:true,target:10,verified:true,isolated:true,...pause}
    frames(v,1)
    assert.equal(!v.turn,ends,JSON.stringify(pause))
  }
})

test('local isolation requires installed weights only when enabled',()=>{
  const status={speaker:true,enrolled:true,nemotron:true,mac:true,isolated:true,scicom:false}
  const info={status,provider:'configured',model:'fast'}
  const prefs={asr:'nemotron',voice:'mac'}
  assert.throws(()=>prepare(info,prefs),/Scicom/)
  assert.ok(prepare({...info,status:{...status,isolated:false}},prefs))
  assert.ok(prepare({...info,status:{...status,scicom:true}},prefs))
})

test('Voice ID keeps the old enrollment during an optional isolation setup',async()=>{
  const hooks=[]
  let cursor,action
  const useState=initial=>{
    const i=cursor++
    if(!(i in hooks))hooks[i]=typeof initial==='function'?initial():initial
    return [hooks[i],value=>{hooks[i]=value}]
  }
  const component=Function('host','useState','useEffect','h','Button',
    source.replace('export default','const plugin =')+'\nreturn VoiceID')(
      host,useState,()=>{},(tag,props,...children)=>({tag,props,children}),'Button')
  const logic={ctx:{rest:async path=>{action=path}},app:{stop:()=>{}},local:true,
    status:{profile:'one',scicom:true,enrolled:true},changed:()=>{}}
  function buttons(){
    cursor=0
    return Object.fromEntries(component(logic).children.flatMap(node=>node?.children??[])
      .filter(node=>node?.tag==='Button').map(node=>[node.children[0],node.props.onClick]))
  }
  buttons()['Set up voice isolation']()
  assert.ok(buttons()['Record phrase'])
  buttons().Cancel()
  assert.equal(action,undefined)
  assert.ok(buttons()['Delete Voice ID'])
  logic.status.isolated=true
  await buttons()['Turn off isolation']()
  assert.equal(action,'/voice-id/isolation-off')
})
