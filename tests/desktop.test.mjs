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
test('only an explicit request creates a task proposal',()=>{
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

test('an explicit request remains a proposal until confirmed',async()=>{
  const events=[]
  const voice=new Voice({rest:async path=>events.push(path)},snapshot(),{},new Vocabulary(),()=>{})
  voice.work={propose:(_owner,goal)=>events.push(goal)}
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

test('missing workers offer a session-only choice before microphone consent',async()=>{
  const {app,requests}=localSession()
  await app.check()
  assert.match(app.state.error,/unavailable/)
  assert.equal(app.state.offer,undefined)
  assert.equal(app.state.local.asr,'whisper')
  assert.equal(app.state.local.voice,'mac')
  app.useLocal()
  assert.equal(app.state.offer.recognition,'Local Whisper · English')
  assert.equal(app.state.offer.model,'chat-model')
  assert.equal(app.voice,null)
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
    work.propose(snapshot(),'Write notes.',{workerProvider:'local',workerModel:'test'})
    const job=work.active()
    await work.update(job,'/work')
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
      assert.equal(app.state.offer.profileModel,true)
      assert.equal(app.state.offer.workerModel,'from-profile')
      assert.equal(app.voice,null)
      assert.equal(calls.length,2)
    } else {
      assert.ok(app.state.error)
      assert.equal(app.state.offer,undefined)
      assert.equal(calls.length,1)
    }
  }
})
