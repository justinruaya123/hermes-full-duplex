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
