import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'

const source=readFileSync('desktop/plugin.js','utf8').replace(/^import .*$/gm,'').replace('export default','const plugin =')
const host={state:Object.fromEntries(Object.entries({profile:'default',connectionId:'local',cwd:'/project',focusedSessionId:'a'})
  .map(([k,value])=>[k,{get:()=>value}]))}
const {Voice,snapshot,Vocabulary,preferences,shareTitan}=Function('host',source+'\nreturn {Voice,snapshot,Vocabulary,preferences,shareTitan}')(host)
function fixture(t,prefs={}) {
  const events=[], states=[]
  const ctx={rest:async path=>{events.push(path);return {audio:'wav'}}}
  const voice=new Voice(ctx,snapshot(),{voice:'mac',...prefs},new Vocabulary(),s=>states.push(s))
  function replace(key,value) {
    const original=Object.getOwnPropertyDescriptor(globalThis,key)
    Object.defineProperty(globalThis,key,{value,configurable:true})
    t.after(()=>original ? Object.defineProperty(globalThis,key,original) : delete globalThis[key])
  }
  replace('speechSynthesis',{getVoices:()=>[{localService:true,lang:'en-US'}],speak:()=>events.push('system'),cancel(){}})
  replace('SpeechSynthesisUtterance',class {})
  replace('Audio',class {
    async setSinkId(device){events.push(device);if(device==='missing')throw Error('gone')}
    play(){events.push('play')}
    pause(){}
    removeAttribute(){}
  })
  return {voice,events,states,replace}
}

test('saved devices are profile-local and do not replace provider preferences',()=>{
  const ctx={storage:{get:(key,otherwise)=>({'devices.default':{input:'mic',output:'speaker'},'voice.default':{voice:'mac'}}[key]??otherwise)}}
  const prefs=preferences(ctx,'default')
  assert.equal(prefs.input,'mic')
  assert.equal(prefs.output,'speaker')
  assert.equal(prefs.voice,'mac')
  assert.ok(!preferences(ctx,'other').input)
})

test('explicit microphone uses exact matching and keeps echo control',async t=>{
  const {voice,states,replace}=fixture(t,{input:'headset'})
  let config
  replace('navigator',{mediaDevices:{getUserMedia:async opts=>{
    config=opts.audio
    throw Object.assign(Error('gone'),{name:'OverconstrainedError'})
  }}})
  await voice.listen()
  assert.deepEqual(config,{deviceId:{exact:'headset'},channelCount:1,echoCancellation:true,noiseSuppression:true})
  assert.match(states.at(-1).error,/microphone.*unavailable/i)
})
test('system default still uses local speech directly',async t=>{
  const {voice,events}=fixture(t)
  await voice.speak('Hello',0)
  assert.deepEqual(events,['system'])
})
for (const mode of ['mac','hermes']) test(mode+' routes to the selected output before playback',async t=>{
  const {voice,events}=fixture(t,{voice:mode,output:'desk'})
  await voice.speak('Hello',0)
  assert.deepEqual(events,['/speak','desk','play'])
})
test('a missing output never plays on another device',async t=>{
  const {voice,events,states}=fixture(t,{output:'missing'})
  await voice.speak('Hello',0)
  assert.deepEqual(events,['/speak','missing'])
  assert.match(states.at(-1).error,/output.*unavailable/i)
})
test('stop during output selection fences late playback',async t=>{
  const {voice,events,replace}=fixture(t,{output:'desk'})
  let ready
  replace('Audio',class {
    setSinkId(){return new Promise(resolve=>ready=resolve)}
    play(){events.push('played')}
    pause(){}
    removeAttribute(){}
  })
  const speaking=voice.speak('Hello',0)
  await new Promise(r=>setImmediate(r))
  voice.stop()
  ready()
  await speaking
  assert.deepEqual(events,['/speak'])
})
test('the two menus separate inputs and outputs and preserve a disconnected device',()=>{
  const choices=Function(source+'\nreturn deviceChoices')()
  const list=[
    {kind:'audioinput',deviceId:'default',label:'Default - Headset'},
    {kind:'audioinput',deviceId:'mic',label:'Headset'},
    {kind:'audiooutput',deviceId:'out',label:'Headset'},
    {kind:'videoinput',deviceId:'camera',label:'Camera'}
  ]
  const input=choices(list,'audioinput','mic')
  assert.deepEqual(input.enumOptions,['','mic'])
  assert.equal(input.optionLabels[''],'System default')
  assert.deepEqual(choices(list,'audiooutput','out').enumOptions,['','out'])
  const gone=choices(list,'audiooutput','disconnected')
  assert.deepEqual(gone.disabledOptions,['disconnected'])
  assert.equal(gone.optionLabels.disconnected,'Unavailable')
  assert.equal(gone.optionLabels.out,'Headset')
})

test('a disconnected pinned speaker stops the live session even between replies',async t=>{
  const {voice,states,replace}=fixture(t,{output:'bluetooth'})
  let stopped=false
  voice.stream={getTracks:()=>[{stop(){stopped=true}}]}
  replace('navigator',{mediaDevices:{enumerateDevices:async()=>[{kind:'audiooutput',deviceId:'default'}]}})
  await voice.checkOutput()
  assert.equal(stopped,true)
  assert.match(states.at(-1).error,/output.*unavailable/i)
})

test('only pinned Mac audio warms fixed cues and reuses them on the configured output',async t=>{
  const {voice,events}=fixture(t,{voice:'mac',output:'desk'})
  voice.stream={}
  const phrases=[]
  voice.ctx.rest=async(path,{body})=>{
    assert.equal(path,'/speak')
    assert.equal(body.voice,'mac')
    phrases.push(body.content)
    return {audio:'wav'}
  }
  await voice.warmCues()
  assert.deepEqual(events,[])
  assert.equal(phrases.length,5)
  await voice.speak('',0,{line:'Hmm.'})
  assert.equal(phrases.length,5)
  assert.deepEqual(events,['desk','play'])
  await voice.speak('Something specific to the conversation.',0)
  assert.equal(phrases.length,6)
})

test('no speculative speech calls for remote providers or system output',async t=>{
  const {voice,events}=fixture(t,{voice:'hermes',output:'desk'})
  voice.stream={}
  await voice.warmCues()
  voice.prefs={voice:'mac'}
  await voice.warmCues()
  assert.deepEqual(events,[])
})

test('predictive mode only prepares neutral listener cues',async t=>{
  const {voice}=fixture(t,{voice:'mac',output:'desk',predictive:true})
  voice.stream={}
  const phrases=[]
  voice.post=async(path,body)=>{phrases.push(body.content);return {audio:'local'}}
  await voice.warmCues()
  assert.deepEqual(phrases,['Hmm.','Mm-hmm.'])
})

test('remote hints need separate explicit consent and a supported recognizer',()=>{
  const prefs={asr:'titan-eou',hints:true}
  assert.equal(shareTitan(prefs),false)
  assert.equal(shareTitan({...prefs,titanHints:'true'}),false)
  assert.equal(shareTitan({...prefs,titanHints:true}),true)
  assert.equal(shareTitan({...prefs,titanHints:true,hints:false}),false)
  for(const asr of ['titan-whisper','deepgram','nemotron']){
    assert.equal(shareTitan({...prefs,titanHints:true,asr}),false)
  }
})

test('checking recognition never changes settings or starts voice',async()=>{
  const {RecognitionCheck,LiveStream}=Function('host','h','useState',source+
    '\nreturn {RecognitionCheck,LiveStream}')({...host,profileRoutes:async()=>[{profile:'default',connectionId:'local',mode:'local'}]},(tag,props,...children)=>({tag,props,children}),v=>[v,()=>{}])
  const writes=[],requests=[]
  let closed=false
  LiveStream.connect=async()=>({request:async(...args)=>{
    requests.push(args)
    return {gpu:91,memory:false,suggested:'titan-eou',remote:'titan-eou'}
  },close:()=>{closed=true}})
  const ctx={storage:{set:(...args)=>writes.push(args)}}
  const app={}
  const button=RecognitionCheck({ctx,app}).children[0]
  await button.props.onClick()
  assert.deepEqual(requests,[['/recognition',{profile:'default'}]])
  assert.deepEqual(writes,[])
  assert.equal(closed,true)
  assert.equal(app.voice,undefined)
})
