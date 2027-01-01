// Exercise the worktree's Desktop controller. Simulate the media clock and host UI only.
import {readFileSync} from 'node:fs'
import {createInterface} from 'node:readline'
import {setTimeout as delay} from 'node:timers/promises'

const [wsPath,folder]=process.argv.slice(2)
const {default:Socket}=await import(wsPath)
globalThis.WebSocket=class extends Socket { constructor(url){super(url,{origin:'file://'})} }
const source=readFileSync(new URL('../desktop/plugin.js',import.meta.url),'utf8')
  .replace(/^import .*$/gm,'').replace('export default','const plugin =')
const state={focusedSessionId:'synthetic',focusedStoredSessionId:null,profile:'default',connectionId:'local',cwd:'/isolated',gateway:'open'}
const host={state:Object.fromEntries(Object.keys(state).map(k=>[k,{get:()=>state[k]}])),profileRoutes:async()=>[{profile:'default',connectionId:'local',mode:'local'}]}
const {Voice,snapshot,startVoice,prepare,session}=Function('host',source+'\nreturn {Voice,snapshot,startVoice,prepare,session}')(host)
const lines=createInterface({input:process.stdin})[Symbol.asyncIterator]()
const next=async()=>JSON.parse((await lines.next()).value)
const {key,port,model,provider,stops,probe,wait}=await next()
const ctx={files:{readText:async()=>({ok:true,text:JSON.stringify({key,port})})},rest:async()=>{throw Error('REST disabled')}}
const prefs={taglishCheck:process.env.DUPLEX_TAGLISH_CHECK==='1',taglish:process.env.DUPLEX_TAGLISH==='1',earlyReply:!!probe && process.env.DUPLEX_EARLY_REPLY==='1',titanHints:probe?.hints,asr:probe?.asr || 'nemotron',voice:'heart',talker:JSON.stringify([provider,model]),native:true,hints:true,predictive:true}
const app=session(ctx),owner=app.owner=snapshot()
const now=()=>performance.now()
let spoken,answered
let label='warm',at=now(),first=false,final=false,verified=false,playing=false,submitted=false
const log=(event,value)=>console.log(JSON.stringify({label,event,ms:Math.round(now()-at),value}))
const begin=name=>{label=name;at=now();first=final=verified=false}
const {live,info}=await startVoice(ctx,owner,prefs)
const voice=app.voice=new Voice(ctx,owner,prepare(info,prefs),app.vocabulary,x=>{if(x.error)log('error',x.error)})
voice.live=live
voice.stream={getTracks:()=>[]}
voice.desk=app.desk
voice.desk.watch(owner)
const event=(type,payload)=>voice.desk.event({type,session_id:owner.chat,payload})
voice.phrases=probe?.phrases
voice.corrections=probe?.corrections
voice.spelled=probe?.spelled
voice.localTerms=probe?.terms || ['Kokoro','Nemotron','Hermes']
if(probe && !probe.answers)voice.answer=async text=>{log('committed',text);voice.show({state:'Listening'})}
voice.desk.save=()=>{}
voice.desk.submit=(_,text)=>{submitted=true;log('submit',text);return true}
voice.desk.interrupt=()=>{throw Error('Unexpected task stop')}
voice.show({state:'Listening'})
if(probe?.room){
  const discard=voice.discardTurn.bind(voice)
  voice.discardTurn=(...args)=>{discard(...args);final=true;log('rejected')}
}
const original=live.request.bind(live)
live.request=async(path,body,...args)=>{
  if((stops || (probe && !probe.answers)) && path==='/reply')throw Error('No inference during stop replay')
  if(path==='/exchange')throw Error('No writes')
  const result=await original(path,body,...args)
  if(path==='/chunk'){
    if(result.verified && !verified){verified=true;log('verified')}
    if(result.listener)log('proposal')
    if(result.partial && !first){first=true;log('partial')}
    if(body.end){final=true;log('final',result.rejected?'rejected':result.text)}
  }
  if(path==='/reply'){
    if(probe?.answers)answered=result.text
    log('reply',result.route || result.text)
  }
  return result
}
globalThis.Audio=class {
  constructor(src){this.src=src}
  set volume(v){if(v<0.1)log('duck')}
  async play(){
    const audio=Buffer.from(this.src.split(',')[1],'base64')
    if(audio.toString('ascii',0,4)!=='RIFF'||audio.readUInt32LE(24)!==24000||audio.length<=48)throw Error('Invalid WAV')
    playing=true
    this.onplaying?.()
    if(voice.receipt?.words)spoken=true
    log(voice.receipt?.words?'audio':'notice',Math.round((audio.length-44)/48))
    this.timer=setTimeout(()=>{playing=false;this.onended?.()},(audio.length-44)/48)
  }
  pause(){if(playing)log('cut');playing=false;clearTimeout(this.timer)}
  removeAttribute(){}
}
async function until(fn,ms=18000){
  const deadline=now()+ms
  while(!fn() && !voice.stopped && now()<deadline)await delay(10)
  if(!fn())throw Error('Timeout at '+label+' '+voice.phase)
}
async function say(name){
  begin(name)
  if(probe?.answers){
    log('clock',Date.now())
    spoken=false
    answered=null
  }
  const b=readFileSync(folder+'/'+name+'.pcm')
  for(let i=0;i<b.length+64000 && !final;i+=1024){
    const frame=new Int16Array(512)
    if(i<b.length)b.copy(Buffer.from(frame.buffer),0,i,i+1024)
    voice.frame(frame)
    await delay(Math.max(0,at+i/32+32-now()))
  }
  if(name==='other'){await delay(300);return}
  await until(()=>final,3500)
  if(probe?.answers){
    await until(()=>spoken && !voice.player && voice.phase==='Listening' && !voice.queued,45000)
    log('finished',answered)
  }
  else if(probe)await until(()=>!voice.queued && !voice.player)
  else if(name==='moon')await until(()=>playing && voice.receipt?.words)
  else if(name==='steer')await until(()=>submitted)
  else await until(()=>!voice.player && voice.phase==='Listening' && !voice.queued)
}
try {
  await live.request('/warm',{predictive:true})
  await voice.warmCues()
  log('ready')
  if(probe){
    if(probe.load)await next()
    for(const name of probe.names){
      if(probe.series){console.log(JSON.stringify({event:'trial',label:name}));await next()}
      await say(name)
    }
    log('done')
  } else if(stops){
    const line='The Moon orbits Earth, and its shape changes throughout the month.'
    voice.cueAudio=new Map([[line,await live.request('/speak',{voice:'heart',role:'assistant',content:line})]])
    for(let i=0;i<=stops;i++){
      if(wait){console.log(JSON.stringify({event:'trial',label:'stop'}));await next()}
      begin('play')
      await voice.speak(line,voice.revision)
      await until(()=>playing)
      await say('stop')
      if(!wait)log('trial',i)
    }
    log('done')
  } else {
  const {child}=await next()
  const job={subagent_id:child}
  await event('subagent.start',job)
  for(const name of ['banana','moon','stop','next','other','steer'])await say(name)
  const {result}=await next()
  await until(()=>!voice.player && voice.phase==='Listening')
  begin('result')
  await event('subagent.complete',job)
  await event('message.complete',{text:result})
  await until(()=>playing)
  await until(()=>!playing && !voice.player)
  log('done')
  }
} finally {app.stop();process.stdin.destroy()}
