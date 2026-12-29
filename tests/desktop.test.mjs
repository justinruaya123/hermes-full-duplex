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
