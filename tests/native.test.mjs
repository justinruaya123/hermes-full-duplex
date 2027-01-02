import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'

const source=readFileSync('desktop/plugin.js','utf8').replace(/^import .*$/gm,'').replace('export default','const plugin =')
async function afterAck(voice) {
  const now=Date.now
  const elapsed=now()+450
  Date.now=()=>elapsed
  try {voice.notice()} finally {Date.now=now}
  await new Promise(r=>setImmediate(r))
}

function fixture() {
  const state={focusedSessionId:'live-a',focusedStoredSessionId:'a',profile:'local',connectionId:'mac',cwd:'/A'}
  const sent=[],calls=[]
  const host={state:Object.fromEntries(Object.keys(state).map(k=>[k,{get:()=>state[k]}])),
    composer:{submit:(id,text)=>{sent.push([id,text]);return true}}}
  const {session,snapshot,Voice}=Function('host',source+'\nreturn {session,snapshot,Voice}')(host)
  const ctx={rest:async(path,{body})=>{calls.push([path,body]);return path==='/reply'?{text:'Okay.'}:{audio:'ok'}}}
  const app=session(ctx)
  const owner=app.owner=snapshot()
  const voice=app.voice=new Voice(ctx,owner,{native:true,asr:'nemotron'},app.vocabulary,x=>app.show(x))
  voice.stream={getTracks:()=>[]}
  voice.show({state:'Listening'})
  voice.desk=app.desk
  app.desk.watch(owner)
  const event=(type,payload={},extra={})=>app.desk.event({session_id:'live-a',profile:'local',connectionId:'mac',type,payload,...extra})
  const change=()=>{Object.assign(state,{focusedSessionId:'live-b',focusedStoredSessionId:'b',cwd:'/B'});app.follow()}
  return {app,state,host,sent,calls,ctx,voice,event,change,snapshot}
}

test('project questions and limitation replies go directly to the selected native composer',async()=>{
  const {app,ctx,voice,sent,calls}=fixture()
  voice.speak=async(_,rev,note)=>note.delivered()
  await voice.answer('What is this project about?',0)
  assert.equal(calls.length,0)
  ctx.rest=async()=>({text:"I don't have any project details or access to your files, so which project do you mean?"})
  await voice.answer('What are we building?',0)
  assert.deepEqual(sent,[['a','What is this project about?'],['a','What are we building?']])
  assert.equal(voice.phase,'Listening')
  app.stop()
})

test('explicit jobs retain the original wording, including background intent',async()=>{
  const {app,voice,sent,calls}=fixture()
  voice.speak=async(_,rev,note)=>note.delivered()
  await voice.answer('In the background, compare these drafts.',0)
  assert.equal(sent.length,1)
  assert.equal(sent[0][0],'a')
  assert.equal(sent[0][1],'In the background, compare these drafts.')
  assert.deepEqual(calls,[])
  app.stop()
})

test('an unavailable composer never falls through to the private worker or a different chat',async()=>{
  const {app,voice,host,calls}=fixture()
  host.composer.submit=()=>false
  await voice.answer('In the background, compare drafts.',0)
  assert.equal(voice.phase,'Listening')
  assert.match(app.state.caption,/send|chat/i)
  assert.deepEqual(calls,[])
  app.stop()
})

test('chat switch retains capture, clears old speech and rejects late router decisions',async()=>{
  const {app,voice,ctx,change,state,sent}=fixture()
  let resolve
  ctx.rest=()=>new Promise(r=>resolve=r)
  const pending=voice.answer('How does it work?',0)
  const stream=voice.stream
  voice.localTerms=['PrivateProject']
  voice.turn={frames:[1]}
  change()
  resolve({route:'task'})
  await pending
  assert.equal(app.voice.stream,stream)
  assert.equal(app.voice.owner.stored,'b')
  assert.deepEqual(app.voice.history,[])
  assert.ok(!app.voice.localTerms?.length)
  assert.ok(!app.voice.turn)
  assert.equal(sent.length,0)
  state.profile='other'
  app.follow()
  assert.equal(app.voice,null)
})

test('only the owner glows and background summaries never receive the active conversation',async()=>{
  const {app,event,change,ctx,calls}=fixture()
  const Audio=globalThis.Audio
  globalThis.Audio=class { play(){} }
  try {
    event('subagent.start',{subagent_id:'kid'})
    assert.ok(app.desk.lit('live-a'))
    change()
    event('message.complete',{text:'Private response from A.'},{replayed:true})
    event('message.complete',{text:'Private response from A.'},{profile:'remote'})
    assert.equal(calls.length,0)
    event('message.complete',{text:'Private response from A.',status:'complete'})
    assert.equal(calls.length,1)
    assert.equal(calls[0][1].brief,'reply')
    assert.deepEqual(calls[0][1].messages,[{role:'user',content:'Private response from A.'}])
    assert.ok(app.desk.lit('live-a'))
    assert.ok(!app.desk.lit('live-b'))
    await new Promise(r=>setImmediate(r))
    assert.equal(calls[1][0],'/speak')
    assert.doesNotMatch(JSON.stringify(calls[1]),/Private response/)
    assert.match(calls[1][1].content,/A — Okay/)
    app.voice.player.onended()
    assert.ok(!app.desk.lit('live-a'))
    assert.deepEqual(app.voice.history,[])
  } finally {app.stop();globalThis.Audio=Audio}
})

test('requests for input survive a user sentence and clear if already resolved',()=>{
  const {app,voice,event,calls}=fixture()
  voice.detector.loud=5
  event('approval.request',{prompt_id:'p',command:'never read this'})
  assert.ok(app.desk.lit('live-a'))
  assert.equal(calls.length,0)
  event('approval.settled',{prompt_id:'p'})
  voice.detector.loud=0
  voice.notice()
  assert.equal(calls.length,0)
  assert.ok(!app.desk.lit('live-a'))
  app.stop()
})

test('an interruption shortens the native answer instead of reading the same notice again',async()=>{
  const {app,voice,event,calls}=fixture()
  const Audio=globalThis.Audio
  globalThis.Audio=class {play(){} pause(){} removeAttribute(){}}
  try {
    event('message.complete',{text:'The first part of our plan is complete.'})
    await new Promise(r=>setImmediate(r))
    voice.accept({candidate:true})
    await voice.answer('Make it shorter.',voice.revision)
    assert.match(calls.find(x=>x[0]==='/reply')[1].interrupted,/first part/)
    assert.equal(calls.filter(x=>x[0]==='/speak').length,2)
    assert.equal(calls.at(-1)[1].content,'Okay.')
  } finally {app.stop();globalThis.Audio=Audio}
})

test('a blocked request has priority over an older completion and does not leak its question',async()=>{
  const {app,voice,event,calls}=fixture()
  voice.detector.loud=4
  event('message.complete',{text:'Earlier reply.'})
  event('clarify.request',{question:'Sensitive text',prompt_id:'n'})
  voice.detector.loud=0
  voice.notice()
  assert.match(calls[0][1].content,/input/)
  assert.doesNotMatch(calls[0][1].content,/Sensitive/)
  app.stop()
})

test('session change drops the old turn even if focus briefly becomes empty',async()=>{
  const {app,voice,state}=fixture()
  state.focusedSessionId=null
  state.focusedStoredSessionId=null
  app.follow()
  state.focusedSessionId='live-a'
  state.focusedStoredSessionId='a'
  app.follow()
  assert.equal(app.voice.phase,'Listening')
  assert.notEqual(app.voice,voice)
  app.stop()
})

test('window handoff stops the old mic first, strips text and ignores other profiles',()=>{
  const {app,event,voice,snapshot}=fixture()
  const link=Function('host',source+'\nreturn linkWindows')({})
  const sent=[]
  const channel={postMessage:m=>sent.push(m),close(){}}
  const win={document:{hasFocus:()=>false}}
  const ctx={addEventListener(){},onDispose(){}}
  let stops=0
  voice.stream.getTracks=()=>[{stop(){stops++}}]
  voice.detector.loud=3
  event('message.complete',{text:'Private A'})
  const log=link(ctx,app,channel,win)
  const claim={type:'claim',id:'B',connection:'mac',name:'different'}
  channel.onmessage({data:claim})
  assert.equal(stops,0)
  channel.onmessage({data:{...claim,name:'local'}})
  assert.equal(stops,1)
  assert.equal(sent.at(-1).type,'grant')
  assert.equal(app.voice,null)
  assert.doesNotMatch(JSON.stringify(sent),/Private A/)
  log({type:'clarify.request',session_id:'live-a',payload:{question:'Private B'}})
  assert.doesNotMatch(JSON.stringify(sent),/Private B/)
})

test('native desk uses the shell’s own direct submit even for a busy chat',async()=>{
  const {app,voice,sent,ctx}=fixture()
  voice.speak=async(_,rev,note)=>note.delivered()
  ctx.rest=async()=>({route:'chat',text:'A rewritten instruction'})
  await voice.answer('Include an appendix too.',0)
  assert.deepEqual(sent,[['a','Include an appendix too.']])
  app.stop()
})

test('a correction to a running subagent goes to the parent unchanged, without a routing round trip',async()=>{
  const {app,voice,event,sent,calls}=fixture()
  voice.speak=async(_,rev,note)=>note.delivered()
  event('subagent.start',{subagent_id:'one'})
  await voice.answer('Just a simple HTML website, please.',0)
  assert.deepEqual(sent,[['a','Just a simple HTML website, please.']])
  assert.deepEqual(calls,[])
  app.stop()
})

test('a task classification is only a native chat handoff, never instructions to start a child',async()=>{
  const {app,voice,ctx,sent}=fixture()
  voice.speak=async(_,rev,note)=>note.delivered()
  ctx.rest=async()=>({route:'task'})
  await voice.answer('Make a website out of this.',0)
  await voice.answer('Keep it simple.',0)
  assert.deepEqual(sent,[['a','Make a website out of this.'],['a','Keep it simple.']])
  app.stop()
})

test('an accepted handoff gets a short spoken acknowledgment but mm-hmm never becomes a chat turn',async()=>{
  const {app,voice,sent,calls}=fixture()
  const lines=[]
  voice.speak=async(text,rev,note)=>{lines.push(note?.line || text);note?.delivered?.()}
  await voice.answer('What is this project?',0)
  await afterAck(voice)
  assert.equal(lines.length,1)
  assert.match(lines[0],/check/i)
  await voice.answer('Mm-hmm.',0)
  assert.equal(sent.length,1)
  assert.equal(lines.length,1)
  assert.equal(calls.length,0)
  app.stop()
})

test('a public interim sentence is spoken once and status is scoped to the same chat',async()=>{
  const {app,voice,event,change}=fixture()
  const lines=[]
  voice.speak=async(text,rev,note)=>{lines.push(note.line);note.delivered()}
  event('subagent.start',{subagent_id:'kid',goal:'Create a website'})
  event('message.interim',{text:'I have the layout ready.'})
  event('message.complete',{status:'complete',text:'I have the layout ready.'})
  assert.deepEqual(lines,['I have the layout ready.'])
  assert.equal(app.desk.context(voice.owner).state,'running')
  change()
  assert.equal(app.desk.context(app.owner),null)
  app.stop()
})

test('a missed completion is recovered once from the selected transcript without speaking old replies',async()=>{
  const {app,voice,host}=fixture()
  const lines=[]
  voice.speak=async(text,rev,note)=>{lines.push(note.line);note.delivered()}
  let rows=[{role:'assistant',text:'Old content',row_id:21,timestamp:1}]
  host.requestProfile=async(route,verb,params)=>{
    assert.equal(route.profile,'local')
    if (verb==='subagent.list')return {subagents:[]}
    assert.equal(verb,'session.transcript')
    assert.equal(params.session_id,'a')
    return {session_id:'a',rows}
  }
  voice.prefs.route={profile:'local'}
  await app.desk.sync()
  assert.deepEqual(lines,[])
  rows.push({role:'assistant',text:'Beets.',row_id:23,timestamp:Date.now()/1000})
  await app.desk.sync()
  await app.desk.sync()
  assert.deepEqual(lines,['Beets.'])
  app.stop()
})

test('child completion waits for useful content and technical results become a spoken brief',async()=>{
  const {app,voice,ctx,event}=fixture()
  const lines=[]
  voice.speak=async(text,rev,note)=>{lines.push(note.line);note.delivered()}
  let brief
  ctx.rest=async (path,{body})=>{
    assert.equal(path,'/reply')
    brief=body
    return {text:'Your guide is ready. It works offline.'}
  }
  event('subagent.complete',{status:'completed',subagent_id:'kid'})
  assert.equal(lines.length,0)
  event('message.complete',{text:'**Guide built.** Works offline.\nMEDIA:/Users/private/out.html\n```\nTOKEN=secret\n```'})
  await new Promise(r=>setImmediate(r))
  assert.equal(brief.brief,'reply')
  assert.doesNotMatch(JSON.stringify(brief),/private|secret/)
  assert.deepEqual(lines,['Your guide is ready. It works offline.'])
  app.stop()
})

test('the retired voice cannot speak a late summary after moving',async()=>{
  const {app,voice,ctx,event,change}=fixture()
  let finish
  const lines=[]
  voice.speak=async(text,rev,note)=>lines.push(note.line)
  ctx.rest=async()=>new Promise(r=>finish=r)
  event('message.complete',{text:'The equation is $x^2=4$.'})
  change()
  finish({text:'Private summary.'})
  await new Promise(r=>setImmediate(r))
  assert.deepEqual(lines,[])
  app.stop()
})

test('Live uses only the native chat even with an old isolated setting',()=>{
  const preferences=Function('host',source+'\nreturn preferences')({})
  assert.equal(preferences({storage:{get:()=>({native:false})}},'local').native,true)
})

test('one talker answers while a summary is pending and a newer result supersedes it',async()=>{
  const {app,voice,ctx,event,sent}=fixture()
  const lines=[],models=[]
  voice.prefs.model='fast'
  voice.speak=async(text,rev,note)=>{lines.push(text || note.line);note?.delivered();voice.show({state:'Listening'})}
  let finish
  ctx.rest=async(path,{body})=>{
    models.push(body.model)
    if(body.brief) return new Promise(r=>finish=r)
    return {text:'Four.'}
  }
  event('message.interim',{text:'**First** draft is ready.'})
  await voice.answer('What is two plus two?',0)
  event('message.complete',{text:'The final draft is ready.'})
  finish({text:'First draft.'})
  await new Promise(r=>setImmediate(r))
  assert.deepEqual(lines,['Four.','The final draft is ready.'])
  assert.deepEqual(models,['fast','fast'])
  assert.deepEqual(sent,[])
  app.stop()
})

test('verifying speech alone does not cancel an answer for a backchannel',async test=>{
  if (!Uint8Array.prototype.toBase64) {
    Uint8Array.prototype.toBase64=function(){return Buffer.from(this).toString('base64')}
    test.after(()=>delete Uint8Array.prototype.toBase64)
  }
  const {voice,app,ctx}=fixture()
  let stops=0
  voice.player={pause(){stops++},removeAttribute(){},volume:1}
  voice.lastSpeech='Here are your options.'
  voice.show({state:'Speaking'})
  const t={candidate:true,rev:0,sequence:0,echo:voice.lastSpeech}
  ctx.rest=async(url,{body})=>url==='/start'?{id:'s'}:body.end?{text:'Mm-hmm.'}:{verified:true}
  await voice.send(t,[new Int16Array(512)],false)
  assert.equal(stops,0)
  await voice.send(t,[new Int16Array(512)],true)
  assert.equal(stops,0)
  assert.equal(voice.player.volume,1)
  assert.equal(voice.revision,0)
  app.stop()
})

test('no stale summary after a correction and no stale private task on the next chat',async()=>{
  const {app,voice,event,ctx,change}=fixture()
  const lines=[]
  let finish
  ctx.rest=()=>new Promise(r=>finish=r)
  voice.speak=async(text,rev,note)=>{lines.push(note.line);note.delivered()}
  event('subagent.start',{subagent_id:'a1'})
  event('message.interim',{text:'**Private** draft is ready.'})
  await voice.answer('Just an HTML page.',0)
  finish({text:'The old draft is ready.'})
  await new Promise(r=>setImmediate(r))
  assert.deepEqual(lines,['Got it.'])
  change()
  assert.equal(app.desk.context(app.owner),null)
  app.stop()
})

test('Live creates no parallel execution controller',()=>{
  const {app,voice}=fixture()
  assert.equal(app.work,undefined)
  assert.equal(voice.work,undefined)
  app.stop()
})

test('a fast reply saves its full text and the reported cut without saving an acknowledgment',async t=>{
  const {app,voice,ctx,sent}=fixture()
  const saved=[]
  const before=globalThis.Audio
  t.after(()=>{app.stop();globalThis.Audio=before})
  globalThis.Audio=class {play(){} pause(){} removeAttribute(){}}
  ctx.rest=async(path,{body})=>{
    if(path==='/exchange'){saved.push(body);return {row:76}}
    if(path==='/reply')return {text:'The Earth orbits the Sun.'}
    return {audio:'ok'}
  }
  await voice.answer('Why?',0)
  assert.equal(saved.length,0)
  voice.player.onboundary({charIndex:10})
  const stale=voice.player.onended
  voice.accept({candidate:true})
  stale()
  assert.equal(saved.length,1)
  assert.equal(saved[0].boundary,10)
  assert.equal(saved[0].words,'Why?')
  assert.equal(saved[0].answer,'The Earth orbits the Sun.')
  assert.equal(saved[0].chat,'a')
  assert.equal(voice.cut.boundary,10)
  await voice.answer('In the background, make a list.',voice.revision)
  await afterAck(voice)
  voice.player.onended()
  assert.equal(saved.length,1)
  assert.equal(sent.length,1)
})

test('routine interim progress updates context silently and a public decision accepts a short answer once',async()=>{
  const {app,voice,event,sent}=fixture()
  const spoken=[]
  voice.speak=async(text,rev,note)=>{spoken.push(note?.line || text);note?.delivered()}
  event('message.interim',{text:'I’m still checking the files.'})
  assert.deepEqual(spoken,[])
  assert.match(app.desk.context(voice.owner).result,/checking/)
  event('message.interim',{text:'One quote excludes delivery. Include it in both?'})
  assert.equal(spoken.length,1)
  await voice.answer('Mm-hmm.',0)
  assert.deepEqual(sent,[])
  await voice.answer('Yes.',0)
  assert.deepEqual(sent,[['a','Yes.']])
  app.stop()
})

test('a child finishing ahead of a correction never confirms application or speaks an old result',async()=>{
  const {app,voice,event,sent}=fixture()
  const lines=[]
  voice.speak=async(_,r,n)=>{lines.push(n.line);n.delivered()}
  event('message.start',{turn_id:'old'})
  event('subagent.start',{subagent_id:'one'})
  await voice.answer('Include shipping.',0)
  event('subagent.complete',{subagent_id:'one'})
  event('message.complete',{turn_id:'old',text:'The uncorrected list is done.'})
  assert.deepEqual(lines,['Got it.'])
  assert.match(voice.hint,/check|confirm/i)
  event('message.start',{turn_id:'new'})
  event('message.complete',{turn_id:'new',text:'Shipping is included.'})
  assert.equal(lines.at(-1),'Shipping is included.')
  assert.deepEqual(sent,[['a','Include shipping.']])
  app.stop()
})

test('short replies cannot approve a tool and a project switch forgets a decision',async()=>{
  const {app,voice,event,change,sent}=fixture()
  voice.speak=async(_,r,n)=>n?.delivered()
  event('message.complete',{text:'Include tax?'})
  assert.equal(app.desk.decision(voice.owner,'Yes.'),'answer')
  event('approval.request',{prompt_id:'p'})
  await voice.answer('Yes.',0)
  assert.equal(sent.length,0)
  change()
  assert.equal(app.desk.decision(app.owner,'Yes.'),'unbound')
  app.stop()
})

test('an interrupted proposal and a stale summary cannot authorize a short decision',()=>{
  const {app,voice,event}=fixture()
  voice.speak=(_,r,n)=>n.delivered(false)
  event('message.complete',{text:'Should I add shipping?'})
  assert.equal(app.desk.decision(voice.owner,'Yes.'),'unbound')
  app.stop()
})

test('a completed reply with no playback boundaries saves once and does not echo in recovery',async t=>{
  const {app,voice,ctx,host}=fixture()
  const before=globalThis.Audio
  t.after(()=>{app.stop();globalThis.Audio=before})
  globalThis.Audio=class{play(){}}
  const saved=[]
  ctx.rest=async(path,{body})=>{
    if(path==='/exchange'){saved.push(body);return {row:81}}
    if(path==='/reply')return {text:'Four.'}
    return {audio:'ok'}
  }
  await voice.answer('Two plus two?',0)
  const done=voice.player.onended
  done()
  done()
  await new Promise(r=>setImmediate(r))
  assert.equal(saved.length,1)
  assert.equal(saved[0].interrupted,false)
  assert.equal(saved[0].boundary,null)
  voice.prefs.route={profile:'local'}
  host.requestProfile=async(_,verb)=>verb==='session.transcript'?{session_id:'a',rows:[
    {role:'assistant',row_id:81,text:'Four.',timestamp:Date.now()/1000}]}:{subagents:[]}
  await app.desk.sync()
  assert.equal(voice.phase,'Listening')
})

test('P5 sends only clear requests for work down the direct path',()=>{
  const hint=Function('host',source+'\nreturn routeHint')({})
  for (const words of ['Build a website for this.','Run the tests.','Review the pull request.', 'In the background, compare my drafts.']) {
    assert.equal(hint(words,false,false),'chat',words)
  }
  for(const words of ['How do I build a website?', 'What is a repository?', 'Explain the word “run”.','Just how tall is it?', 'No.', 'Wait, make it shorter.']) {
    assert.equal(hint(words,true,false),null,words)
  }
  assert.equal(hint('Include shipping.',true,false),'change')
  assert.equal(hint('Make it shorter.',true,true),null)
})

test('P5 timestamps the first actual substantive start and excludes an acknowledgment',async t=>{
  const {voice,app,event,ctx}=fixture()
  const before=globalThis.Audio
  t.after(()=>{app.stop();globalThis.Audio=before})
  globalThis.Audio=class {play(){} pause(){} removeAttribute(){}}
  ctx.rest=async path=>path==='/reply'?{text:'Four.'}:{audio:'ok'}
  await voice.answer('What is two plus two?',0,performance.now()-50)
  assert.equal(app.timings.rows[0].playback,undefined)
  voice.player.onplaying()
  voice.player.onplaying()
  assert.equal(app.timings.rows.length,1)
  assert.ok(app.timings.rows[0].playback>=50)
  voice.player.onended()
  await voice.answer('What is this project?',0,performance.now()-10)
  await afterAck(voice)
  voice.player.onplaying()
  voice.player.onended()
  assert.equal(app.timings.rows.filter(r=>r.playback!=null).length,1)
  assert.doesNotMatch(JSON.stringify(app.timings.rows),/project|two|Four|live-a|local/)
})

test('extra P5 shortcuts are opt-in and a shortcut cannot rewrite the submitted words', async()=>{
  const {app,voice,sent,ctx}=fixture()
  let model=0
  voice.speak=async(text,r,n)=>n?.delivered()
  ctx.rest=async()=>{model++;return {route:'chat'}}
  await voice.answer('Review the pull request.',0)
  assert.equal(model,1)
  voice.prefs.shortcuts=true
  await voice.answer('Run the tests.',0)
  assert.equal(model,1)
  assert.deepEqual(sent,[['a','Review the pull request.'],['a','Run the tests.']])
  app.stop()
})

test('a late decision and an unrelated yes never reach another chat',async()=>{
  const {app,voice,event,change,sent,ctx}=fixture()
  voice.speak=async(_,r,n)=>n.delivered()
  event('message.complete',{text:'Should I include travel?'})
  change()
  ctx.rest=async()=>({route:'chat'})
  await app.voice.answer('Yes.',0)
  assert.deepEqual(sent,[])
  app.stop()
})

test('P5 retains only 256 measurements, separates load and suppresses a sparse p95',()=>{
  const {app}=fixture()
  for (let i=0;i<270;i++) app.timings.record(app.timings.begin(undefined,i!==268),'chat')
  assert.equal(app.timings.rows.length,256)
  const report=app.timings.report()
  assert.equal(report.length,2)
  assert.match(report.find(x=>x.startsWith('Busy')),/ \/ /)
  assert.doesNotMatch(report.find(x=>x.startsWith('Idle')), / \/ /)
  app.stop()
})

test('an old native turn arriving after the replacement cannot disrupt the new one',()=>{
  const {app,voice,event}=fixture()
  const lines=[]
  voice.speak=(_,r,n)=>{lines.push(n.line);n.delivered()}
  event('message.start',{turn_id:'a1'})
  event('message.start',{turn_id:'a2'})
  event('message.complete',{turn_id:'a1',text:'Stale.'})
  event('message.complete',{turn_id:'a2',text:'Ready.'})
  assert.deepEqual(lines,['Ready.'])
  app.stop()
})

test('busy chat defers two local writes in spoken order without resending to the composer',async()=>{
  const {app,voice,ctx,sent}=fixture()
  const writes=[]
  let accept
  ctx.rest=async(path,{body})=>{
    assert.equal(path,'/exchange')
    writes.push(body.nonce)
    if(writes.length===1) return new Promise(resolve=>accept=resolve)
    return {row:70+writes.length}
  }
  const first=app.desk.save(voice,{nonce:'u1'})
  const second=app.desk.save(voice,{nonce:'u2'})
  assert.deepEqual(writes,['u1'])
  accept({row:71})
  await Promise.all([first,second])
  assert.deepEqual(writes,['u1','u2'])
  assert.deepEqual(sent,[])
  app.stop()
})

test('a native summary gets an unknown marker when audio has no ranges and no duplicate chat copy', async t=>{
  const {app,voice,event,calls}=fixture()
  const before=globalThis.Audio
  t.after(()=>{app.stop();globalThis.Audio=before})
  globalThis.Audio=class {play(){} pause(){} removeAttribute(){}}
  event('message.complete',{text:'Here is the report.'})
  await new Promise(r=>setImmediate(r))
  voice.accept({candidate:true})
  assert.equal(voice.cut.boundary,null)
  assert.equal(voice.cut.seconds,null)
  assert.ok(!calls.some(([path])=>path==='/exchange'))
})

test('a new parent turn invalidates both a delayed brief and an old decision playback callback',async()=>{
  const {app,voice,ctx,event}=fixture()
  const lines=[]
  let finish,previous
  voice.speak=(_,r,n)=>{lines.push(n.line);previous=n}
  event('message.start',{turn_id:'a1'})
  event('message.complete',{turn_id:'a1',text:'Should I include shipping?'})
  event('message.start',{turn_id:'a2'})
  previous.delivered()
  assert.equal(app.desk.decision(voice.owner,'Yes.'),'unbound')
  ctx.rest=()=>new Promise(r=>finish=r)
  event('message.complete',{turn_id:'a2',text:'**Prior** report.'})
  event('message.start',{turn_id:'a3'})
  finish({text:'Stale report.'})
  await new Promise(r=>setImmediate(r))
  assert.deepEqual(lines,['Should I include shipping?'])
  app.stop()
})

test('an explicit update to the running task is still steering during a spoken answer',async()=>{
  const {app,voice,event,sent,calls}=fixture()
  voice.speak=(_,r,n)=>n?.delivered()
  event('subagent.start',{subagent_id:'abc'})
  voice.interrupted='The Moon orbits the Earth.'
  await voice.answer('Update the task, include delivery.',0)
  assert.deepEqual(sent,[['a','Update the task, include delivery.']])
  assert.deepEqual(calls,[])
  app.stop()
})

test('P3 idle wake keeps unaddressed speech on the Mac and resumes on the first addressed turn',async()=>{
  const {app,voice,calls,sent}=fixture()
  voice.prefs.enrolled=true
  voice.prefs.idle='30'
  voice.lastActivity=performance.now()-31000
  voice.frame(new Int16Array(512))
  assert.equal(voice.idle,true)
  await voice.answer('I was just talking to Sam.',0)
  assert.equal(calls.length,0)
  assert.equal(sent.length,0)
  assert.equal(voice.idle,true)
  voice.speak=async()=>{}
  await voice.answer('Hey Hermes, what is two plus two?',0)
  assert.equal(voice.idle,false)
  assert.equal(calls[0][1].messages.at(-1).content,'what is two plus two?')
  app.stop()
})

test('P3 idle survives chat changes, stops announcements and ignores a nearby conversation',async()=>{
  const {app,voice,event,change,calls}=fixture()
  Object.assign(voice.prefs,{enrolled:true,idle:'30'})
  voice.lastActivity=performance.now()-31000
  voice.frame(new Int16Array(512))
  change()
  event('message.complete',{text:'The report is ready.'})
  assert.ok(app.voice.idle)
  assert.deepEqual(calls,[])
  await app.voice.answer('She told Hermes to call later.',0)
  assert.ok(app.voice.idle)
  assert.deepEqual(calls,[])
  app.stop()
})

test('P4 a quick parent answer wins over a pending acknowledgment',async()=>{
  const {app,voice,event}=fixture()
  const lines=[]
  voice.speak=(_,r,n)=>{lines.push(n.line);n.delivered()}
  await voice.answer('What did we decide in this chat?',0)
  event('message.complete',{text:'We chose the first option.'})
  assert.deepEqual(lines,['We chose the first option.'])
  app.stop()
})

test('P4 wait holds speech without sending a task or model request',async()=>{
  const {app,voice,calls,sent}=fixture()
  voice.interrupted='The answer starts here.'
  await voice.answer('Hold on.',0)
  assert.ok(voice.holdNotices)
  assert.deepEqual(sent,[])
  assert.deepEqual(calls,[])
  app.stop()
})

test('P5 the adaptive pause gives an unfinished sentence time but never executes partial words',()=>{
  const {Detector,quietFrames}=Function(source+'\nreturn {Detector,quietFrames}')()
  assert.equal(quietFrames('What is the capital of Japan?'),14)
  assert.equal(quietFrames('I want to compare the cost of'),40)
  assert.equal(quietFrames('Can you check kung'),40)
  assert.equal(quietFrames('Compare the two cities and...'),40)
  assert.equal(quietFrames('Wait, make it shorter.'),14)
  assert.equal(quietFrames(''),22)
  const d=new Detector()
  d.frame(.2);d.frame(.2)
  for(let i=0;i<25;i++) assert.notEqual(d.frame(0,40),'end')
  d.frame(.2)
  for(let i=0;i<13;i++) assert.notEqual(d.frame(0,14),'end')
  assert.equal(d.frame(0,14),'end')
})

test('P4 later speech prevents playback even when the synthesizer was already working',async t=>{
  const {app,voice,ctx}=fixture()
  const before=globalThis.Audio
  let play=0,resolve
  globalThis.Audio=class {play(){play++} pause(){} removeAttribute(){}}
  t.after(()=>{app.stop();globalThis.Audio=before})
  ctx.rest=()=>new Promise(r=>resolve=r)
  const pending=voice.speak('The old answer.',0)
  voice.turn={candidate:true}
  resolve({audio:'ok'})
  await new Promise(r=>setImmediate(r))
  assert.equal(play,0)
  voice.accept(voice.turn)
  await pending
  assert.equal(play,0)
})

test('a technical update removes indented media paths before the talker sees them',()=>{
  const clean=Function(source+'\nreturn publicUpdate')()
  assert.equal(clean('Finished.\n   MEDIA:internal-build.zip'),'Finished.')
})

test('first caption is measured once, independently of the silence and final decode',async t=>{
  const {app,voice,ctx}=fixture()
  t.after(()=>app.stop())
  if (!Uint8Array.prototype.toBase64) {
    Uint8Array.prototype.toBase64=function(){return Buffer.from(this).toString('base64')}
    t.after(()=>delete Uint8Array.prototype.toBase64)
  }
  voice.prefs.hints=false
  let packets=0
  ctx.rest=async(path,{body})=>path==='/start'?{id:'local'}:
    body.end ? {text:'What is this project?',decode_ms:54} : {partial:++packets===1?'What':'What is this'}
  const feed=async level=>{voice.frame(new Int16Array(512).fill(level));await voice.chain}
  for(let i=0;i<10;i++) await feed(2400)
  assert.equal(app.timings.rows.length,0)
  assert.equal(voice.turn.caption,'What is this')
  for(let i=0;i<22;i++) await feed(0)
  assert.match(app.timings.report()[0],/First words [0-9]+ ms \(1\).*Endpoint.*ASR tail.*Queue \d+ ms.*Final decode 54 ms/)
})

test('a final packet awaiting verification keeps a pending announcement quiet',()=>{
  const {app,voice,event}=fixture()
  const lines=[]
  voice.speak=(_,r,n)=>lines.push(n.line)
  voice.queued=1
  event('message.complete',{text:'The guide is ready.'})
  assert.deepEqual(lines,[])
  voice.queued=0
  voice.notice()
  assert.deepEqual(lines,['The guide is ready.'])
  app.stop()
})

test('conversation moves distinguish continuations, questions and listener sounds',()=>{
  const move=Function(source+'\nreturn conversationMove')()
  assert.equal(move('How does it work.',false),'question')
  assert.equal(move('And what about at night?',true),'followup')
  assert.equal(move('Why?',true),'followup')
  assert.equal(move('What about a second option?',false),'question')
  assert.equal(move('I prefer the shorter version.',true),'context')
  assert.equal(move('Okay, but what happens next?',true),'followup')
  assert.equal(move('I think we should.',true,false),'unfinished')
  assert.equal(move('What are you talking about?',true,false),'question')
  assert.equal(move('Wait, make it shorter.',true),'direct')
  assert.equal(move('You hear me.',false),'direct')
})

test('a long semantic pause after an open clause invites continuation without submitting work',async()=>{
  const {app,voice,calls,sent}=fixture()
  const spoken=[]
  voice.speak=async(text,rev,note)=>spoken.push(note?.line||text)
  await voice.answer('Can you tell me about',0,{complete:false,at:performance.now()})
  assert.deepEqual(spoken,['Mm-hmm.'])
  assert.deepEqual(calls,[])
  assert.deepEqual(sent,[])
  await voice.answer('the phases of the Moon?',0,{complete:true,at:performance.now()})
  assert.deepEqual(calls[0][1].messages.map(m=>m.content),['Can you tell me about','the phases of the Moon?'])
  app.stop()
})

test('a question without ASR punctuation gets a checking cue only after a real handoff',async()=>{
  const {app,voice,sent}=fixture()
  const spoken=[]
  voice.speak=async(_,r,n)=>{spoken.push(n.line);n.delivered()}
  await voice.answer('What changed in this project.',0)
  await afterAck(voice)
  assert.deepEqual(sent,[['a','What changed in this project.']])
  assert.deepEqual(spoken,['Let me check on that.'])
  app.stop()
})

function slowTalker(t){
  const f=fixture()
  const {voice,ctx,app}=f
  t.mock.timers.enable({apis:['setTimeout']})
  const old=globalThis.Audio, spoken=[], saved=[]
  globalThis.Audio=class {
    constructor(text){this.text=text}
    play(){spoken.push(this.text);this.onplaying?.()}
    pause(){}
    removeAttribute(){}
  }
  t.after(()=>{app.stop();globalThis.Audio=old})
  let finish
  ctx.rest=async(path,{body})=>{
    if(path==='/reply')return new Promise(resolve=>finish=resolve)
    if(path==='/exchange'){saved.push(body);return {row:15}}
    return {audio:body.content}
  }
  const tick=async(ms=850)=>{t.mock.timers.tick(ms);await new Promise(r=>setImmediate(r))}
  return {...f,spoken,saved,finish:value=>finish(value),tick}
}

test('a slow follow-up gets one short cue, serialized ahead of the real answer and absent from history',async t=>{
  const {voice,finish,tick,spoken,saved,app}=slowTalker(t)
  voice.history=[{role:'assistant',content:'A ripe banana is yellow.'}]
  const answer=voice.answer('And what happens when it gets overripe?',0)
  await tick(200)
  assert.deepEqual(spoken,[])
  await tick()
  assert.deepEqual(spoken,['Hmm.'])
  const cue=voice.player
  finish({text:'It turns brown.'})
  await tick()
  assert.equal(voice.player,cue)
  cue.onended()
  await answer
  assert.deepEqual(spoken,['Hmm.','It turns brown.'])
  voice.player.onended()
  assert.equal(saved.length,1)
  assert.equal(saved[0].answer,'It turns brown.')
  assert.ok(!JSON.stringify(voice.history).includes('Hmm.'))
  assert.equal(app.timings.rows.length,1)
})

test('fast answers win and a pending cue cannot interrupt user speech',async t=>{
  const {voice,finish,tick,spoken}=slowTalker(t)
  const answer=voice.answer('What is two plus two?',0)
  finish({text:'Four.'})
  await answer
  voice.player.onended()
  await tick()
  assert.deepEqual(spoken,['Four.'])
  const next=voice.answer('Why?',0)
  voice.turn={candidate:true}
  await tick()
  voice.accept(voice.turn)
  finish({text:'Too late.'})
  await next
  assert.deepEqual(spoken,['Four.'])
})

test('a thinking cue and a later native handoff never double acknowledge',async t=>{
  const {voice,finish,tick,spoken,sent}=slowTalker(t)
  const answer=voice.answer('Which dependencies are currently out of date?',0)
  await tick()
  assert.equal(spoken.length,1)
  voice.player.onended()
  finish({route:'chat'})
  await answer
  await afterAck(voice)
  assert.equal(sent.length,1)
  assert.equal(spoken.length,1)
})

test('a listener sound never cancels pending playback, a longer correction still interrupts',async()=>{
  const {voice,app}=fixture()
  voice.live={close(){},request:async(path,body)=>path==='/start'?{id:'t'}:
    {verified:true,partial:body.sequence===0?'Okay.':'Okay, but use fewer words.'}}
  voice.draft='The Moon reflects sunlight.'
  voice.show({state:'Preparing audio'})
  const turn={rev:0,sequence:0,echo:voice.draft,candidate:true}
  await voice.send(turn,[new Int16Array(512)],false)
  assert.equal(voice.revision,0)
  await voice.send(turn,[new Int16Array(512)],false)
  assert.equal(voice.revision,1)
  app.stop()
})

test('a failed model during a cue recovers to Listening when the cue finishes',async t=>{
  const {voice,ctx,tick}=slowTalker(t)
  let fail
  ctx.rest=async path=>path==='/reply'?new Promise((_,reject)=>fail=reject):{audio:'thinking'}
  const answer=voice.answer('What might explain that?',0)
  await tick()
  fail(Error('unavailable'))
  await tick()
  voice.player.onended()
  await answer
  assert.equal(voice.phase,'Listening')
  assert.match(voice.hint,/did not answer/)
})

test('a late synthesized cue cannot overwrite a ready answer or its playback receipt',async t=>{
  const {voice,ctx,tick,spoken}=slowTalker(t)
  let reply,late
  ctx.rest=async(path,{body})=>{
    if(path==='/reply')return new Promise(resolve=>reply=resolve)
    if(body.content==='Let me think.')return new Promise(resolve=>late=resolve)
    return {audio:body.content}
  }
  const answer=voice.answer('What causes an eclipse?',0)
  await tick()
  reply({text:'One body blocks the light.'})
  await answer
  late({audio:'Let me think.'})
  await tick()
  assert.deepEqual(spoken,['One body blocks the light.'])
  assert.equal(voice.receipt.answer,spoken[0])
  assert.equal(voice.phase,'Speaking')
})

test('a delayed cue is cancelled across chats and a stopped session never replays it',async t=>{
  const {voice,finish,tick,spoken,change}=slowTalker(t)
  const answer=voice.answer('When did this happen?',0)
  change()
  await tick()
  finish({text:'Yesterday.'})
  await answer
  assert.deepEqual(spoken,[])
})

test('predictive mode skips a wait acknowledgment when a quick answer is ready',async t=>{
  const {voice,finish,tick,spoken}=slowTalker(t)
  voice.prefs.predictive=true
  const answer=voice.answer('Why is the sky blue?',0)
  await tick(500)
  assert.deepEqual(spoken,[])
  finish({text:'Air scatters blue light.'})
  await answer
  assert.deepEqual(spoken,['Air scatters blue light.'])
})

test('only a current verified mid-turn cue can play and it yields to the endpoint',async t=>{
  const {voice,spoken,tick,saved}=slowTalker(t)
  voice.prefs={semantic:true,predictive:true,asr:'nemotron',voice:'mac',enrolled:true}
  voice.cueAudio=new Map([['Hmm.',{audio:'Hmm.'}]])
  const turn=voice.turn={frames:Array(5),candidate:false,offset:0,rev:0,sequence:0,n:5}
  voice.detector.loud=5
  const data={verified:true,listener:true,quiet:0,complete:null}
  voice.midTurn(turn,{...data,verified:false},5)
  voice.midTurn(turn,{...data,quiet:3},5)
  voice.midTurn(turn,{...data,complete:true},5)
  voice.midTurn(turn,{...data,listener:false},5)
  voice.midTurn({...turn},data,5)
  voice.midTurn(turn,data,1)
  assert.deepEqual(spoken,[])
  voice.midTurn(turn,data,5)
  await tick()
  assert.deepEqual(spoken,['Hmm.'])
  assert.equal(voice.phase,'Listening')
  assert.equal(voice.revision,0)
  voice.player.onended()
  voice.midTurn(turn,data,5)
  await tick()
  assert.equal(spoken.length,1)
  assert.equal(saved.length,0)
  assert.deepEqual(voice.history,[])
})

test('the end of a real turn immediately cuts any remaining listener audio',async t=>{
  const {voice,tick,spoken}=slowTalker(t)
  voice.prefs={semantic:true,predictive:true,asr:'nemotron',voice:'mac',enrolled:true}
  voice.cueAudio=new Map([['Hmm.',{audio:'Hmm.'}]])
  const turn=voice.turn={frames:Array(10),candidate:false,offset:0,rev:0,sequence:0,n:10,
    pause:{at:10,quiet:13,complete:true}}
  voice.detector.loud=5
  voice.enqueue=()=>{}
  voice.midTurn(turn,{verified:true,listener:true,quiet:0,complete:null},10)
  await tick()
  assert.equal(spoken.length,1)
  const late=voice.player.onended
  voice.detector.quiet=13
  voice.frame(new Int16Array(512))
  assert.equal(turn.ended,true)
  assert.equal(voice.player,null)
  late()
  assert.equal(voice.phase,'Transcribing…')
  assert.equal(voice.revision,0)
})

test('optional mid-turn audio failure cannot end recognition',async t=>{
  const {voice,tick}=slowTalker(t)
  voice.prefs={semantic:true,predictive:true,asr:'nemotron',voice:'mac',enrolled:true}
  voice.cueAudio=new Map([['Hmm.',{audio:'Hmm.'}]])
  const turn=voice.turn={frames:Array(8),candidate:false,rev:0}
  voice.midTurn(turn,{verified:true,listener:true,quiet:0,complete:null},8)
  await tick()
  voice.player.onerror()
  assert.equal(voice.turn,turn)
  assert.equal(voice.phase,'Listening')
  assert.equal(voice.player,null)
})

test('a burst of saved voice turns refreshes the same chat only once',async t=>{
  const {app,voice,ctx,host}=fixture()
  t.after(()=>app.stop())
  const opened=[]
  host.openSession=async id=>opened.push(id)
  ctx.rest=async()=>({row:42})
  await Promise.all(['one','two','three'].map(nonce=>app.desk.save(voice,{nonce})))
  assert.deepEqual(opened,['a'])
})

test('inline speech revises the current chat, drops stale words and never submits partials',t=>{
  const {app,voice,sent}=fixture()
  t.after(()=>app.stop())
  voice.preview('What about para')
  voice.preview('What about Parakeet?')
  assert.deepEqual(voice.lineFor('live-a','a'),{user:'What about Parakeet?',assistant:''})
  assert.equal(voice.lineFor('live-b','b'),null)
  assert.equal(voice.lineFor('live-a','b'),null)
  voice.preview('What about Parakeet?','It supports streaming.')
  assert.equal(voice.lineFor('live-a','a').assistant,'It supports streaming.')
  voice.silence()
  assert.equal(voice.lineFor('live-a','a'),null)
  assert.deepEqual(sent,[])
  assert.doesNotMatch(source,/Interrupted at /)
})

test('a new final hypothesis can repair joined names and a simple restart without dropping an emphasis',()=>{
  const V=Function(source+'\nreturn Vocabulary')()
  const v=new V()
  const hints=['Parakeet','Nemotron','Hermes','Kokoro']
  assert.equal(v.correct('a','Try para keet and kok oro.',hints,true),'Try Parakeet and Kokoro.')
  assert.equal(v.correct('a','Could we could we test Nemtron?',hints,true),'Could we test Nemotron?')
  assert.equal(v.correct('a','Could we could we test Nemtron?',hints,false),'Could we could we test Nemtron?')
  assert.equal(v.correct('a','No, no. Very very fast.',hints,true),'No, no. Very very fast.')
  assert.equal(v.correct('b','Test Nemtron.',[],true),'Test Nemtron.')
  assert.equal(v.correct('a','Use Nemtron today.',[...hints,'Nemtrons'],true),'Use Nemtron today.')
  assert.equal(v.correct('a','Run run tests on branch foo.',hints,true),'Run run tests on branch foo.')
})

test('a predictive listener can acknowledge a long wait without holding a ready answer', async t=>{
  const {voice,tick,spoken,finish}=slowTalker(t)
  voice.prefs.predictive=true
  voice.cueAudio=new Map([['Hmm.',{audio:'Hmm.'}]])
  const answering=voice.answer('Can you explain how the Moon changes shape?',0)
  await tick(500)
  assert.deepEqual(spoken,[])
  await tick(900)
  assert.deepEqual(spoken,['Hmm.'])
  assert.equal(voice.lastCue,'Hmm.')
  voice.player.onended()
  finish({text:'We see different parts.'})
  await answering
  assert.deepEqual(spoken,['Hmm.','We see different parts.'])
})

test('a follow-up can use the predictor once playback echo clears, never during the echo guard',async t=>{
  const {app,voice,calls}=fixture()
  t.after(()=>app.stop())
  Object.assign(voice.prefs,{semantic:true,enrolled:true,predictive:true,voice:'mac'})
  voice.live={close(){},request:async(path,body)=>{calls.push([path,body]);return path==='/start'?{id:'x'}:{}}}
  for (const delta of [500,-500]) {
    voice.echoUntil=Date.now()+delta
    const turn=voice.turn={frames:[],offset:0,sequence:0,rev:0,candidate:true}
    await voice.send(turn,[new Int16Array(512)],false)
    assert.equal(!!calls.at(-2)[1].predictive,delta<0)
  }
})

test('a missed background result gets one spoken summary, kept out of the new chat',async t=>{
  const {app,voice,event,change,host,ctx}=fixture()
  t.after(()=>app.stop())
  const spoken=[],reads=[],briefs=[]
  event('session.title',{title:'Garden'})
  event('message.start',{turn_id:'a1'})
  change()
  app.voice.prefs.route={profile:'local'}
  app.voice.speak=async(_,rev,n)=>{spoken.push(n.line);n.delivered()}
  ctx.rest=async(path,{body})=>{briefs.push(body);return {text:'The new page works offline.'}}
  host.requestProfile=async(route,method,{session_id})=>{
    if(method==='subagent.list')return {subagents:[]}
    reads.push(session_id)
    return {session_id,rows:[{role:'assistant',row_id:10,timestamp:Date.now()/1000,
      text:'**Result** The new page works offline.\nMEDIA:/Users/private/a.pdf'}]}
  }
  await app.desk.sync(true)
  await app.desk.sync(true)
  assert.deepEqual(reads,['a'])
  assert.equal(briefs.length,1)
  assert.equal(briefs[0].brief,'reply')
  assert.doesNotMatch(JSON.stringify(briefs),/private/)
  assert.deepEqual(spoken,['Garden — The new page works offline.'])
  assert.deepEqual(app.voice.history,[])
  assert.equal(app.desk.context(app.owner),null)
  assert.equal(app.desk.lit('live-a'),false)
})

test('a summary already underway survives focus moving and waits for a pause',async t=>{
  const {app,ctx,event,change}=fixture()
  t.after(()=>app.stop())
  let finish
  const spoken=[]
  ctx.rest=()=>new Promise(r=>finish=r)
  const publishing=event('message.complete',{text:'**The build passed**'})
  change()
  app.voice.detector.loud=4
  app.voice.speak=async(_,r,n)=>{spoken.push(n.line);n.delivered()}
  finish({text:'The build passed.'})
  await publishing
  assert.deepEqual(spoken,[])
  assert.ok(app.desk.lit('a'))
  app.voice.detector.loud=0
  app.voice.notice()
  assert.deepEqual(spoken,['A — The build passed.'])
  assert.deepEqual(app.voice.history,[])
})

test('different requests get specific acknowledgments and repeats vary without another call',async t=>{
  const {app,voice,calls}=fixture()
  t.after(()=>app.stop())
  const lines=[]
  voice.speak=async(_,rev,n)=>{lines.push(n.line);n.delivered()}
  for (const text of ['In the background, write a guide.','In the background, write a poem.','Review this project.']){
    await voice.answer(text,0)
    await afterAck(voice)
  }
  assert.equal(calls.length,0)
  assert.equal(new Set(lines).size,3)
  assert.match(lines[0],/draft|writ/i)
  assert.match(lines[2],/review|look/i)
  assert.doesNotMatch(lines.join(' '),/get back to you/)
})

test('an idle background completion waits until addressed and summarizes once',async t=>{
  const {app,event,change,ctx}=fixture()
  t.after(()=>app.stop())
  change()
  app.voice.idle=true
  const requests=[],spoken=[]
  ctx.rest=async(path,{body})=>{requests.push(body);return {text:'The draft is ready.'}}
  app.voice.speak=async(_,r,n)=>{spoken.push(n.line);n.delivered()}
  await event('message.complete',{text:'**Draft complete**'})
  assert.deepEqual(requests,[])
  await app.voice.answer('Hermes',0)
  await new Promise(r=>setImmediate(r))
  assert.equal(requests.length,1)
  assert.deepEqual(spoken,['A — The draft is ready.'])
})

test('a completion event with a row ID but no body recovers exactly that result',async t=>{
  const {app,event,change,host,ctx}=fixture()
  t.after(()=>app.stop())
  change()
  app.voice.prefs.route={}
  const spoken=[]
  ctx.rest=async()=>({text:'Your answer is 42.'})
  app.voice.speak=async(_,rev,n)=>{spoken.push(n.line);n.delivered()}
  host.requestProfile=async(_,method,{session_id})=>method==='subagent.list'?{}:
    {session_id,rows:[{role:'assistant',row_id:13,timestamp:Date.now()/1000,text:'The answer is 42.'}]}
  await event('message.complete',{persisted_turn:{final_assistant_row_id:13}})
  await app.desk.sync(true)
  assert.deepEqual(spoken,['A — Your answer is 42.'])
})

test('a request to repeat misheard speech stays conversational and does not launch work',async t=>{
  const {app,ctx,voice,sent}=fixture()
  t.after(()=>app.stop())
  let calls=0,spoken
  ctx.rest=async()=>{calls++;return {text:"I'm not sure what you mean there. Could you repeat that?"}}
  voice.speak=async line=>{spoken=line}
  await voice.answer("A kind of changes can't china cheng cauliflower",0)
  assert.equal(calls,1)
  assert.match(spoken,/repeat that/)
  assert.deepEqual(sent,[])
})

test('an explicit swap goes to the owning composer once, without model-generated edits',async t=>{
  const {app,voice,sent,calls}=fixture()
  t.after(()=>app.stop())
  const request='Swap the positions of kale and cauliflower.'
  await voice.answer(request,0)
  assert.deepEqual(sent,[['a',request]])
  assert.deepEqual(calls,[])
})

test('a scoped repeat question from the talker never becomes an edit',async t=>{
  const {app,voice,sent,ctx}=fixture()
  t.after(()=>app.stop())
  const reply="I'm not sure I caught that clearly. Could you repeat what you were saying about cauliflower?"
  ctx.rest=async()=>({text:reply})
  let said
  voice.speak=async text=>{said=text}
  await voice.answer("A kind of changes can't china cheng cauliflower",0)
  assert.deepEqual(sent,[])
  assert.equal(said,reply)
})

test('an event that arrives during the focus transition can still be heard once',async t=>{
  const {app,voice,event,change,ctx}=fixture()
  t.after(()=>app.stop())
  voice.moving=true
  const calls=[]
  ctx.rest=async(path,{body})=>{calls.push(path);return {text:'The tests passed.'}}
  await event('message.complete',{text:'**Success** Twelve tests passed.'})
  assert.deepEqual(calls,[])
  change()
  const lines=[]
  app.voice.speak=async(_,r,n)=>{lines.push(n.line);n.delivered()}
  await new Promise(r=>setImmediate(r))
  assert.deepEqual(calls,['/reply'])
  assert.deepEqual(lines,['A — The tests passed.'])
  assert.ok(!app.desk.lit('live-a'))
})

test('a pop-out restores a pending result by ID without broadcasting the response',async t=>{
  const first=fixture()
  first.voice.detector.loud=4
  await first.event('message.complete',{text:'Private source.',persisted_turn:{final_assistant_row_id:83}})
  const roster=structuredClone(first.app.desk.roster())
  assert.doesNotMatch(JSON.stringify(roster),/Private source/)
  first.app.stop()

  const {app,change,host,ctx}=fixture()
  t.after(()=>app.stop())
  change()
  const spoken=[]
  app.voice.speak=(_,r,n)=>{spoken.push(n.line);n.delivered()}
  app.voice.prefs.route={profile:'local'}
  ctx.rest=async(_,options)=>{
    assert.equal(options.body.messages[0].content,'Private source.')
    return {text:'The report is ready.'}
  }
  host.requestProfile=async(_,verb,{session_id})=>verb==='subagent.list'?{}:
    {session_id,rows:[{role:'assistant',text:'Private source.',row_id:83,timestamp:Date.now()/1000}]}
  app.desk.restore(roster)
  await new Promise(r=>setImmediate(r))
  await app.desk.sync(true)
  assert.deepEqual(spoken,['A — The report is ready.'])
  assert.deepEqual(app.voice.history,[])
})

test('long results keep the outcome and final decision without leaking artifacts or the entire list',async t=>{
  const {app,voice,ctx,event}=fixture()
  t.after(()=>app.stop())
  let source
  ctx.rest=async(_,opts)=>{source=opts.body.messages[0].content;return {text:'All 36 entries are ready.'}}
  voice.speak=async(_,rev,n)=>n.delivered()
  const text='All 36 entries are ready.\n\n'+('A sample entry. '.repeat(300))+
    '\n\nMEDIA:/Users/owner/file.pdf\n36. Blue whale. Should I sort them?'
  await event('message.complete',{text})
  assert.match(source,/All 36 entries/)
  assert.match(source,/Blue whale\. Should I sort them\?$/)
  assert.doesNotMatch(source,/owner|file.pdf/)
  assert.ok(source.length<=1500)
  assert.equal(app.desk.context(app.owner).result,source)
})

test('Nemotron repairs a repeated spoken edit before native steering, without another model request',async t=>{
  const {voice,app,sent,event,calls}=fixture()
  t.after(()=>app.stop())
  voice.history=[
    {role:'user',content:"Let's add another vegetable."},
    {role:'user',content:'Maybe we should make it a fruit?'},
    {role:'assistant',content:"It's already a fruit — Persimmon, #21."}
  ]
  voice.prefs.hints=true
  voice.speak=async(_,rev,note)=>note.delivered()
  event('message.start',{turn_id:'work'})
  let raw
  voice.live={close(){},request:async(path,b)=>{
    if(path==='/start') return {id:'edit'}
    assert.equal(path,'/chunk')
    return b.end?{text:raw}:{partial:raw,verified:true}
  }}
  for(const [i,line] of ['Uh, chin to vegetable.','Change standard vegetable.'].entries()) {
    raw=line
    const turn={sequence:0,rev:voice.revision,candidate:true}
    await voice.send(turn,[new Int16Array(512)],false)
    assert.equal(sent.length,i)
    await voice.send(turn,[new Int16Array(512)],true)
  }
  assert.deepEqual(sent,[['a','Uh, change that to vegetable.'],['a','Change that to vegetable.']])
  assert.deepEqual(calls,[])
})

test('edit repairs preserve the final target, respect ordinary language and use only this chat',()=>{
  const repair=Function(source+'\nreturn repairEdit')()
  const history=[{role:'user',content:'Use a notebook and a pencil.'},{role:'user',content:'Make it a pen.'}]
  assert.equal(repair('Chin to a pencil.',history),'Change that to a pencil.')
  assert.equal(repair('Change standard notebook.',[],'Change that to notebook'),'Change that to notebook.')
  for(const line of ['Chin to a pencil.','Change standard notebook.']) assert.equal(repair(line,[]),line)
  for(const line of ['Chin to chest.','Change standard settings.','Change standard notebook size.',
      'Change standard notebook.','Change that to a pencil.','Do not change that to a pen.',
      'Uh, chin to delete.','Chin to pencil, then send it.','Chin to a laptop.']) {
    assert.equal(repair(line,history),line)
  }
  assert.equal(repair('Change standard ink.',[],'Change that to pencil'),'Change standard ink.')
  assert.equal(repair('Chin to a pencil.',[...history,{role:'assistant',content:'Rest your chin to a pencil.'}]),'Chin to a pencil.')
})

function stopTrial(t) {
  const f=fixture(), requests=[]
  const {voice,app,event,host}=f
  t.after(()=>app.stop())
  voice.prefs.route={profile:'local',connectionId:'mac',mode:'local'}
  voice.prefs.enrolled=true
  host.state.busyBySession={get:()=>({'live-a':true})}
  host.requestProfile=async(...args)=>{requests.push(args);return {}}
  event('message.start',{turn_id:'first',execution_generation:12})
  voice.lastSpeech='Here is a long explanation.'
  voice.show({state:'Speaking'})
  voice.player={volume:1,pause(){},removeAttribute(){}}
  let packet
  voice.live={close(){},request:async path=>path==='/start'?{id:'t'}:packet}
  // Use a real onset so a new task during ASR cannot become the stop target.
  for(let i=0;i<3;i++) voice.frame(new Int16Array(512).fill(3000))
  const turn=voice.turn
  const send=async data=>{
    packet=data
    if('text' in data) voice.turn=null
    await voice.send(turn,[new Int16Array(512)],'text' in data)
    await new Promise(resolve=>setImmediate(resolve))
  }
  return {...f,send,requests}
}

test('bare Stop silences a verified partial immediately and leaves work and Live alone',async t=>{
  const {voice,send,requests,sent,calls}=stopTrial(t)
  await send({partial:'Stop',verified:true})
  assert.equal(voice.player,null)
  await send({text:'Stop.'})
  assert.deepEqual([requests,sent,calls],[[],[],[]])
  assert.ok(voice.stream)
  assert.equal(voice.phase,'Listening')
})

test('only an explicit final stop task interrupts the selected native turn and holds its queue',async t=>{
  const {voice,send,requests,sent,calls}=stopTrial(t)
  await send({partial:'Stop task',verified:true})
  assert.deepEqual(requests,[])
  await send({text:'Please stop the current task.'})
  assert.deepEqual(requests.map(r=>r.slice(0,3)),[[voice.prefs.route,'session.interrupt',
    {session_id:'live-a',hold_queue:true,execution_generation:12}]])
  assert.deepEqual([sent,calls],[[],[]])
  assert.equal(voice.phase,'Listening')
  assert.ok(voice.stream)
})

test('stop task refuses a replacement turn and never falls through to a chat prompt',async t=>{
  const {send,requests,event,sent,calls,voice}=stopTrial(t)
  await send({partial:'Stop',verified:true})
  event('message.start',{turn_id:'second',execution_generation:13})
  await send({text:'Stop task.'})
  assert.deepEqual([requests,sent,calls],[[],[],[]])
  assert.match(voice.hint,/changed|ended/)
})

test('a partial stop task can resolve to ordinary speech',async t=>{
  const {send,requests,voice}=stopTrial(t)
  const heard=[]
  voice.answer=text=>heard.push(text)
  await send({partial:'Stop task',verified:true})
  await send({text:'Stop task switching for a moment.'})
  assert.deepEqual(heard,['Stop task switching for a moment.'])
  assert.deepEqual(requests,[])
})

test('a spoken skill request during work is steered once and the same turn can answer',async t=>{
  const {app,voice,sent,calls,event}=fixture()
  t.after(()=>app.stop())
  const lines=[]
  voice.prefs.predictive=true
  voice.speak=async(_,rev,note)=>{lines.push(note.line);note.delivered()}
  event('message.start',{turn_id:'banner'})
  const text='Okay, a UI Pro Max skill for this make it even better.'
  await voice.answer(text,0)
  assert.deepEqual(sent,[['a',text]])
  assert.deepEqual(calls,[])
  assert.deepEqual(lines,['Got it.'])
  event('message.complete',{turn_id:'banner',text:'The title is easier to read.'})
  assert.deepEqual(lines,['Got it.','The title is easier to read.'])
})

test('a busy chat still answers side questions and preserves spoken corrections verbatim',async t=>{
  const {app,voice,sent,calls,event}=fixture()
  t.after(()=>app.stop())
  voice.speak=async(_,rev,note)=>note?.delivered()
  event('message.start',{turn_id:'active'})
  await voice.answer('What does the UX skill do?',0)
  assert.equal(calls[0][0],'/reply')
  await voice.answer('Okay, please use the typography skill.',0)
  assert.deepEqual(sent,[['a','Okay, please use the typography skill.']])
})

test('stop task never cancels an independent child and a disconnect cannot turn it into text',async t=>{
  const {host,event,voice,send,requests,sent,calls}=stopTrial(t)
  event('subagent.start',{subagent_id:'keep'})
  host.state.busyBySession.get=()=>({'live-a':false})
  await send({text:'Cancel the task.'})
  assert.deepEqual([requests,sent,calls],[[],[],[]])
  assert.equal(voice.phase,'Listening')
  assert.match(voice.hint,/ended|running|changed/)
})

test('a refused stop is reported once without replay or closing Live',async t=>{
  const {host,voice,send,sent,calls}=stopTrial(t)
  let n=0
  host.requestProfile=async()=>{n++;throw Error('stale')}
  await send({text:'Stop this turn.'})
  assert.equal(n,1)
  assert.match(voice.hint,/confirm|stop/)
  assert.deepEqual([sent,calls],[[],[]])
  assert.equal(voice.phase,'Listening')
  assert.ok(voice.stream)
})

test('a slow direct request can get one predictive cue without double acknowledging the handoff',async t=>{
  const {voice,finish,spoken,tick,sent}=slowTalker(t)
  voice.prefs.predictive=true
  voice.cueAudio=new Map([['Hmm.',{audio:'Hmm.'}]])
  const answer=voice.answer('The banner needs a different layout.',0)
  await tick(1150)
  assert.deepEqual(spoken,['Hmm.'])
  voice.player.onended()
  finish({route:'chat'})
  await answer
  await afterAck(voice)
  assert.deepEqual(spoken,['Hmm.'])
  assert.deepEqual(sent,[['a','The banner needs a different layout.']])
})

test('a verified stop still silences speech if the answer contains a longer word like nonstop',async t=>{
  const {voice,send,requests}=stopTrial(t)
  voice.turn.echo='The train ran nonstop.'
  await send({partial:'Stop',verified:true})
  assert.equal(voice.player,null)
  await send({text:'Stop!'})
  assert.deepEqual(requests,[])
})

test('a stop request in speaker echo never interrupts the active turn',async t=>{
  const {voice,send,requests,calls,sent}=stopTrial(t)
  voice.turn.echo='Say stop task to interrupt the current turn.'
  await send({partial:'Stop',verified:true})
  await send({text:'Stop task.'})
  assert.ok(voice.player)
  assert.deepEqual([requests,calls,sent],[[],[],[]])
})

test('a disconnected gateway never receives or queues stop task',async t=>{
  const {host,voice,send,requests,sent,calls}=stopTrial(t)
  host.state.gateway={get:()=>'closed'}
  await send({text:'Stop the task.'})
  assert.deepEqual([requests,sent,calls],[[],[],[]])
  assert.match(voice.hint,/disconnected/)
  assert.equal(voice.phase,'Listening')
})

test('a disabled local correction setting keeps the raw transcript',async t=>{
  const {app,voice}=fixture()
  t.after(()=>app.stop())
  voice.prefs.hints=false
  voice.history=[{role:'user',content:'Change that to vegetable.'}]
  voice.live={close(){},request:async path=>path==='/start'?{id:'edit'}:{text:'Change standard vegetable.'}}
  let heard
  voice.answer=line=>heard=line
  await voice.send({sequence:0,rev:0},[new Int16Array(512)],true)
  assert.equal(heard,'Change standard vegetable.')
})

test('a busy ASR check delays a steering receipt without silently losing it',async t=>{
  const {voice,app,event,sent}=fixture()
  t.after(()=>app.stop())
  const lines=[]
  voice.speak=async(_,rev,note)=>{lines.push(note.line);note.delivered()}
  event('message.start',{turn_id:'banner'})
  voice.queued=1
  await voice.answer('Use the typography skill.',0)
  assert.deepEqual(lines,[])
  assert.equal(sent.length,1)
  const start=Date.now()
  t.mock.method(Date,'now',()=>start+2500)
  voice.queued=0
  voice.notice()
  voice.notice()
  assert.deepEqual(lines,['Got it.'])
})

test('a short speaker match quiets playback provisionally and resumes after a non-command',async t=>{
  const {voice,send,sent,requests,calls}=stopTrial(t)
  await send({duck:true})
  assert.equal(voice.player.volume,0.06)
  assert.equal(voice.revision,0)
  await send({text:''})
  assert.equal(voice.player.volume,1)
  assert.deepEqual([sent,requests,calls],[[],[],[]])
})

test('a final Hermes answer teaches the next Nemotron turn without reinforcing the first ASR guess',async t=>{
  const {voice,event,app,sent}=fixture()
  t.after(()=>app.stop())
  voice.prefs.hints=true
  voice.speak=async(_,rev,note)=>note?.delivered()
  await voice.answer('Check Beats and Radishes in this project.',0)
  event('message.start',{turn_id:'a'})
  event('message.interim',{text:'Maybe WrongSpelling.'})
  event('message.complete',{turn_id:'a',text:'The list has **Beets**, Radishes and Bok Choy.'})
  const requests=[]
  voice.live={close(){},request:async(path,data)=>{
    requests.push([path,data])
    if(path==='/start')return {id:'n'}
    return data.end?{text:'Swap beats and radishes.',spelling:'Swap Beets and radishes.'}:
      {partial:'Swap beats and radishes',spelling:'Swap Beets and radishes',verified:true}
  }}
  const turn={rev:0,sequence:0,candidate:true}
  await voice.send(turn,[new Int16Array(512)],false)
  const terms=requests[0][1].terms
  assert.ok(terms.includes('Beets') && terms.includes('Bok') && terms.includes('Choy'))
  for (const token of ['Beats','The','WrongSpelling']) assert.ok(!terms.includes(token))
  assert.equal(voice.transcript.user,'Swap Beets and Radishes')
  assert.equal(sent.length,1)
  await voice.send(turn,[new Int16Array(512)],true)
  assert.deepEqual(sent.at(-1),['a','Swap Beets and Radishes.'])
  assert.deepEqual(requests.map(([path])=>path),['/start','/chunk','/chunk'])
})

test('a result in another chat never trains the active microphone, even in the same folder',async t=>{
  const {voice,app,state,ctx,event}=fixture()
  t.after(()=>app.stop())
  voice.prefs.hints=true
  voice.speak=async(_,rev,note)=>note?.delivered()
  ctx.rest=async()=>({terms:[],text:'Here is the update.'})
  event('message.complete',{text:'Project AlphaNebula is ready.'})
  assert.ok(voice.speechTerms().includes('AlphaNebula'))
  Object.assign(state,{focusedSessionId:'live-b',focusedStoredSessionId:'b'})
  app.follow()
  event('message.complete',{text:'The FalconProject is ready.'})
  await new Promise(resolve=>setImmediate(resolve))
  assert.deepEqual(app.voice.speechTerms(),[])
})

test('only explicit spelling and final answers can promote novel local terms, with a bounded budget',async t=>{
  const {voice,app,ctx,event}=fixture()
  t.after(()=>app.stop())
  Object.assign(voice.prefs,{hints:true,native:true})
  voice.speak=async(_,rev,note)=>note?.delivered()
  ctx.rest=async()=>({text:'Okay.'})
  await voice.answer('Is it Nemotran?',0)
  assert.ok(!voice.speechTerms().includes('Nemotran'))
  await voice.answer('It is spelled Nemotron.',0)
  assert.ok(voice.speechTerms().includes('Nemotron'))
  event('message.complete',{text:'See https://HiddenHost and me@SecretCloud.com or `DontLearnMe`.'})
  assert.ok(!voice.speechTerms().some(w=>/Hidden|Cloud|DontLearn/.test(w)))
  voice.localTerms=Array.from({length:12},(_,i)=>'Project'+i)
  assert.equal(voice.speechTerms().length,12)
  voice.prefs.hints=false
  assert.deepEqual(voice.speechTerms(),[])
})

test('confirmed names outrank sentence openers and punctuation, including split abbreviations',()=>{
  const {Vocabulary}=Function(source+'\nreturn {Vocabulary}')()
  const v=new Vocabulary()
  v.learn('a','Sounds good. Check **Bok Choy** with **UI Pro Max**. Did it work?')
  const terms=v.get('a')
  assert.ok(terms.includes('UI'))
  assert.ok(!terms.includes('Sounds') && !terms.includes('Did'))
  assert.equal(v.correct('a','Use UIPro Max.',[],true),'Use UI Pro Max.')
  assert.equal(v.correct('a','Visit UIPro.io and UIPro@example.com.',[],true),'Visit UIPro.io and UIPro@example.com.')
})

test('a literal spelling correction is never rewritten by an older near match',async t=>{
  const {voice,app}=fixture()
  t.after(()=>app.stop())
  voice.prefs.hints=true
  voice.localTerms=['Nemotran']
  voice.live={close(){},request:async path=>path==='/start'?{id:'n'}:
    {text:'It is spelled Nemotron.',spelling:'It is spelled Nemotran.'}}
  let heard
  voice.answer=text=>heard=text
  await voice.send({sequence:0,rev:0},[new Int16Array(512)],true)
  assert.equal(heard,'It is spelled Nemotron.')
})

test('newly confirmed spellings displace earlier guesses and stay private to the recognizer',async t=>{
  const {voice,app,ctx,calls}=fixture()
  t.after(()=>app.stop())
  voice.prefs.hints=true
  voice.speak=async(_,rev,note)=>note?.delivered()
  voice.localTerms=['PrivateProjectWord']
  voice.learnAnswer('Try Deepgram with **Nemotron**.')
  await voice.answer('What color is a banana?',0)
  assert.ok(!JSON.stringify(calls).includes('PrivateProjectWord'))
  assert.ok(voice.speechTerms().includes('Nemotron'))
})

test('explicit Stop removes an unanswered voice request from the next quick turn',async t=>{
  const {voice,send}=stopTrial(t)
  voice.history=[{role:'assistant',content:'Yellow.'},{role:'user',content:'Explain the Moon.'}]
  voice.draft='The moon orbits Earth.'
  await send({text:'Stop.'})
  assert.deepEqual(voice.history,[{role:'assistant',content:'Yellow.'}])
  assert.equal(voice.interrupted,null)
})

test('a later listener cue can vary without asking the talker or generating audio',async t=>{
  const {voice,spoken,tick}=slowTalker(t)
  voice.prefs={semantic:true,predictive:true,asr:'nemotron',voice:'mac',enrolled:true}
  voice.lastCue='Hmm.'
  voice.cueAudio=new Map([['Mm-hmm.',{audio:'Mm-hmm.'}]])
  const turn=voice.turn={frames:Array(5),candidate:false,offset:0,rev:0,sequence:0,n:5}
  voice.midTurn(turn,{verified:true,listener:true,quiet:0,complete:null},5)
  await tick()
  assert.deepEqual(spoken,['Mm-hmm.'])
  voice.player.onended()
})

test('explicit personal corrections survive noisy answers within one local voice scope',async t=>{
  const {voice,app}=fixture()
  t.after(()=>app.stop())
  Object.assign(voice.prefs,{hints:true,asr:'nemotron'})
  voice.learnRequest('I meant Parakeet, not Paragate.')
  voice.learnAnswer('CLI HTML PPT TCP SQL SDK GPU DNS YAML PDF XML CSV.')
  assert.equal(voice.speechTerms()[0],'Parakeet')
  assert.equal(voice.speechTerms().length,12)
  assert.deepEqual(voice.corrections,[['Paragate','Parakeet']])
  voice.learnRequest('I meant Stop, not Stopp.')
  voice.learnRequest('I meant PrivateToken, not Paragate.')
  assert.deepEqual(voice.corrections,[['Paragate','Parakeet']])
  const calls=[]
  voice.live={close(){},request:async (path,data)=>{
    if(path==='/start'){calls.push(data);return {id:'start'}}
    return {partial:''}
  }}
  for (const hints of [true,false]){
    voice.prefs.hints=hints
    await voice.send({sequence:0,rev:0},[new Int16Array(512)],false)
  }
  assert.deepEqual(calls[0].corrections,voice.corrections)
  assert.equal(calls[1].corrections,undefined)
})

test('a prior public mishearing and a credential cannot override a live correction',t=>{
  const {voice,app}=fixture()
  t.after(()=>app.stop())
  Object.assign(voice.prefs,{hints:true,asr:'nemotron'})
  voice.learnAnswer('Hermes and Paragate.')
  voice.learnRequest('My password is spelled HiddenWord.')
  voice.learnRequest('I meant Parakeet, not Paragate.')
  assert.ok(!voice.speechTerms().includes('HiddenWord'))
  assert.ok(!voice.speechTerms().includes('Paragate'))
  assert.equal(voice.speechTerms()[0],'Parakeet')
})

test('a learned spelling is not reversed by the desktop caption pass',async t=>{
  const {voice,app}=fixture()
  t.after(()=>app.stop())
  Object.assign(voice.prefs,{hints:true,asr:'nemotron'})
  voice.learnAnswer('Hermes and Nemotran.')
  voice.learnRequest('I meant Nemotron, not Nemotran.')
  voice.live={close(){},request:async path=>path==='/start'?{id:'n'}:
    {text:'Hermes and Nemotran.',spelling:'Hermes and Nemotron.'}}
  let heard
  voice.answer=text=>heard=text
  await voice.send({sequence:0,rev:0},[new Int16Array(512)],true)
  assert.equal(heard,'Hermes and Nemotron.')
})

test('switching chats in the same folder discards late pronunciation hints',async t=>{
  const {voice,ctx,app,state}=fixture()
  t.after(()=>app.stop())
  voice.prefs.hints=true
  let resolve
  ctx.rest=async(path,{body})=>path==='/terms' && body.chat==='a'
    ? new Promise(done=>{resolve=done})
    : {confirmed:['Freefall']}
  voice.learnRequest('I meant Parakeet, not Paragate.')
  voice.loadTerms()
  Object.assign(state,{focusedSessionId:'live-b',focusedStoredSessionId:'b'})
  app.follow()
  resolve({confirmed:['Parakeet'],corrections:[['Paragate','Parakeet']]})
  await new Promise(done=>setImmediate(done))
  assert.deepEqual(app.voice.speechTerms(),['Freefall'])
  assert.deepEqual(app.voice.corrections,[])
})

test('a delayed answer can leave space after a listening cue instead of repeating it',async t=>{
  const {voice,tick,spoken,finish}=slowTalker(t)
  voice.prefs.predictive=true
  voice.lastCue='Hmm.'
  voice.cueAudio=new Map([['Hmm.',{audio:'Hmm.'}],['Mm-hmm.',{audio:'Mm-hmm.'}]])
  const answer=voice.answer('Why is the sky blue?',0)
  await tick(1400)
  assert.deepEqual(spoken,[])
  finish({text:'Air scatters blue light.'})
  await answer
  assert.deepEqual(spoken,['Air scatters blue light.'])
})

test('a pending clarification uses only ready audio and never synthesizes a filler',async t=>{
  const {voice,tick,spoken,finish}=slowTalker(t)
  voice.prefs.predictive=true
  voice.cueAudio=new Map()
  const answer=voice.answer('Can you explain the last part?',0)
  await tick(1400)
  assert.deepEqual(spoken,[])
  finish({text:'Which step was unclear?'})
  await answer
  assert.deepEqual(spoken,['Which step was unclear?'])
})

test('a timed out talker stays open without resending the failed instruction as context',async t=>{
  const {app,voice,ctx,sent}=fixture()
  t.after(()=>app.stop())
  let messages
  ctx.rest=async (path,{body})=>{
    if(path!=='/reply')throw Error('Unexpected route')
    if(!messages){messages=[];throw Error('Voice model connection failed.')}
    messages=body.messages.slice()
    return {text:'Yellow.'}
  }
  voice.speak=async()=>{}
  await voice.answer('Who is there?',0)
  assert.equal(voice.phase,'Listening')
  assert.match(voice.hint,/connection/i)
  await voice.answer('What color is a banana?',0)
  assert.deepEqual(messages.map(m=>m.content),['What color is a banana?'])
  assert.deepEqual(sent,[])
})

test('an opening acknowledgment keeps verified speech quiet until the follow-up resolves',async t=>{
  for(const opening of ['Okay','Okay,','Mm-hmm.']){
    const {voice,send,sent,requests}=stopTrial(t)
    const playing=voice.player
    await send({verified:true})
    await send({verified:true,partial:opening,quiet:0})
    assert.equal(voice.player,playing)
    assert.equal(playing.volume,0.06)
    assert.equal(voice.revision,0)
    await send({verified:true,partial:'Okay, but what about the Moon',quiet:0})
    assert.equal(voice.player,null)
    assert.equal(voice.revision,1)
    assert.deepEqual([sent,requests],[[],[]])
  }
})

test('a verified acknowledgment can be the first partial and still resume the same reply',async t=>{
  const {voice,send,sent,requests}=stopTrial(t)
  const playing=voice.player
  await send({verified:true,partial:'Okay',quiet:0})
  assert.equal(playing.volume,0.06)
  await send({text:'Okay.'})
  assert.equal(voice.player,playing)
  assert.equal(playing.volume,1)
  assert.equal(voice.revision,0)
  assert.deepEqual([sent,requests],[[],[]])
})

test('the first voice match quiets only the current player, even if recognition is blocked',async t=>{
  const {voice}=stopTrial(t)
  const player=voice.player
  const turn=voice.turn
  let progress,finish
  voice.live.request=async (path,body,notify)=>path==='/start'?{id:'x'}:new Promise(resolve=>{
    progress=notify
    finish=resolve
  })
  const pending=voice.send(turn,[new Int16Array(512)],false)
  await new Promise(resolve=>setImmediate(resolve))
  assert.equal(player.volume,1)
  progress({duck:true})
  assert.equal(player.volume,.06)
  assert.equal(voice.revision,0)
  voice.player={...player,volume:1}
  progress({duck:true})
  assert.equal(voice.player.volume,1)
  finish({})
  await pending
})

test('a provisional volume drop cannot keep an unverified turn alive',async t=>{
  const {voice,send,requests,sent}=stopTrial(t)
  const turn=voice.turn
  const player=voice.player
  const request=voice.live.request
  voice.live.request=(path,body,notify)=>{
    if(path==='/chunk') notify?.({duck:true})
    return request(path,body)
  }
  await send({})
  assert.equal(player.volume,.06)
  turn.offset=125
  await send({})
  assert.equal(voice.turn,null)
  assert.equal(player.volume,1)
  assert.equal(voice.revision,0)
  assert.deepEqual([sent,requests],[[],[]])
})

test('joining a busy chat reads one scoped live update, with no prompt or repeat',async t=>{
  const {app,voice,sent,calls,event}=fixture()
  t.after(()=>app.stop())
  const spoken=[]
  voice.speak=async(_,rev,note)=>{spoken.push(note.line);note.delivered()}
  let status={tool:'reading files',todo:{current:'Compare sources',done:2,total:5},stepsDone:4}
  app.progress={session:'live-a',read:()=>status}
  await app.desk.join()
  assert.equal(spoken.length,1)
  assert.match(spoken[0],/reading files|Compare sources/)
  assert.match(app.desk.context(app.owner).result,/2 of 5/)
  assert.deepEqual([sent,calls],[[],[]])
  app.desk.progress(Date.now()+61000)
  assert.equal(spoken.length,1)
  status={stepsDone:6,tool:'editing files'}
  app.desk.progress(Date.now()+62000)
  assert.match(spoken[1],/editing files/)
  await event('message.complete',{text:'The report is ready.'})
  app.desk.progress(Date.now()+120000)
  assert.equal(spoken.at(-1),'The report is ready.')
})

test('a queued progress update waits for an open floor and yields to the answer',async t=>{
  const {app,voice,event}=fixture()
  t.after(()=>app.stop())
  const spoken=[]
  voice.speak=async(_,rev,note)=>{spoken.push(note.line);note.delivered()}
  voice.turn={id:2}
  app.progress={session:'live-a',read:()=>({tool:'reading files',stepsDone:2})}
  app.desk.join()
  assert.deepEqual(spoken,[])
  await event('message.complete',{text:'All checks passed.'})
  voice.turn=null
  voice.notice()
  assert.deepEqual(spoken,['All checks passed.'])
})

test('never borrows a different session, pending prompt, private trace or inactive progress',async t=>{
  const {app,voice}=fixture()
  t.after(()=>app.stop())
  const spoken=[]
  voice.speak=async(_,rev,note)=>{spoken.push(note.line);note.delivered()}
  app.progress={session:'other',read:()=>({tool:'reading files'})}
  app.desk.join()
  app.progress={session:'live-a',read:()=>null}
  app.desk.join()
  assert.deepEqual(spoken,[])
  app.progress={session:'live-a',read:()=>({waiting:true,commentary:'<think>private</think>Do this.'})}
  app.desk.join()
  assert.equal(spoken.length,1)
  assert.doesNotMatch(spoken[0],/private|Do this/)
  assert.match(spoken[0],/input|decision|waiting/i)
})

test('joining mid-turn does not let the last completed chat answer stand in for progress',async t=>{
  const {app,voice,event}=fixture()
  t.after(()=>app.stop())
  voice.speak=async(_,rev,note)=>note.delivered()
  await event('message.complete',{text:'Private old recipe.'})
  await event('message.start',{turn_id:'new'})
  app.progress={session:'live-a',read:()=>({tool:'browsing the web',stepsDone:0})}
  assert.doesNotMatch(JSON.stringify(app.desk.context(app.owner)),/recipe/)
})

test('a reply that lands during call startup survives the handshake and wins over progress',async t=>{
  const {app,host,ctx,voice,calls}=fixture()
  t.after(()=>app.stop())
  const {linkWindows}=Function('host',source+'\nreturn {linkWindows}')(host)
  const receive=linkWindows({...ctx,addEventListener(){},onDispose(){}},app,{},{})
  const spoken=[]
  voice.speak=async(_,rev,note)=>{spoken.push(note.line);note.delivered()}
  app.voice=null
  app.show({checking:true})
  await receive({session_id:'live-a',type:'message.complete',payload:{text:'The green route is faster.'}})
  app.voice=voice
  voice.show({state:'Listening'})
  app.progress={session:'live-a',read:()=>({tool:'reading files'})}
  app.desk.join()
  voice.notice()
  voice.notice()
  assert.deepEqual(spoken,['The green route is faster.'])
  assert.deepEqual(calls,[])
  assert.equal(app.desk.context(app.owner).state,'completed')
})

test('an approval during call startup is voiced once without speaking the argument or authorizing it',async t=>{
  const {app,voice,event,calls,sent}=fixture()
  t.after(()=>app.stop())
  const spoken=[]
  voice.speak=async(_,rev,note)=>{spoken.push(note.line);note.delivered()}
  app.voice=null
  app.show({checking:true})
  await event('approval.request',{prompt_id:'approval',text:'secret command'})
  app.voice=voice
  voice.show({state:'Listening'})
  app.desk.join()
  voice.notice()
  assert.equal(spoken.length,1)
  assert.match(spoken[0],/input|approve/i)
  assert.doesNotMatch(spoken[0],/secret/)
  assert.deepEqual([sent,calls],[[],[]])
})

test('progress reports the latest public sentence once and ignores raw tool counts',async t=>{
  const {app,voice,calls,sent}=fixture()
  t.after(()=>app.stop())
  const spoken=[]
  voice.speak=async(_,rev,note)=>{spoken.push(note.line);note.delivered()}
  let status={stepsDone:1,commentary:'<think>Private. Reasoning.</think>I checked the times. The train arrives at four.'}
  app.progress={session:'live-a',read:()=>status}
  app.desk.join()
  assert.deepEqual(spoken,['The train arrives at four.'])
  status={stepsDone:3}
  app.desk.progress(Date.now()+25000)
  status={stepsDone:9}
  app.desk.progress(Date.now()+50000)
  assert.deepEqual(spoken,['The train arrives at four.'])
  assert.deepEqual([sent,calls],[[],[]])
})

test('a mid-turn check-in with no useful detail is brief, even as the tool count changes',async t=>{
  const {app,voice}=fixture()
  t.after(()=>app.stop())
  const spoken=[]
  voice.speak=async(_,rev,note)=>{spoken.push(note.line);note.delivered()}
  const status={stepsDone:1}
  app.progress={session:'live-a',read:()=>status}
  app.desk.join()
  status.stepsDone=9
  app.desk.progress(Date.now()+40000)
  assert.equal(spoken.length,1)
  assert.doesNotMatch(spoken[0],/step|tool|[0-9]/i)
})

for (const phase of ['playing','heard','waiting']) {
  test('parent repeats the current check-in while a child works · '+phase,async t=>{
    const {app,voice,event}=fixture()
    t.after(()=>app.stop())
    const spoken=[]
    const text='I’m checking both routes.'
    voice.speak=async(_,rev,note)=>{
      spoken.push(note.line)
      if (phase==='playing' && spoken.length===1) {
        voice.playingNotice=note
        voice.show({state:'Speaking',caption:note.line})
      } else note.delivered()
    }
    if (phase==='waiting') voice.detector.loud=true
    app.progress={session:'live-a',read:()=>({commentary:text})}
    app.desk.join()
    await event('subagent.start',{subagent_id:'child'})
    await event('message.complete',{text})
    voice.detector.loud=false
    voice.playingNotice=null
    voice.show({state:'Listening'})
    voice.notice()
    assert.deepEqual(spoken,[text])
    await event('subagent.complete',{subagent_id:'child',status:'completed'})
    await event('message.start',{turn_id:'next'})
    await event('message.complete',{text:'Blue is faster by nine minutes.',turn_id:'next'})
    assert.deepEqual(spoken,[text,'Blue is faster by nine minutes.'])
    await event('message.start',{turn_id:'new'})
    await event('message.complete',{text,turn_id:'new'})
    assert.equal(spoken.length,3)
  })
}

test('voice joining an already released turn notices its active child once without reading goals or old chat',async t=>{
  const {app,voice,host,event,sent,calls}=fixture()
  t.after(()=>app.stop())
  voice.prefs.route={profile:'local'}
  const spoken=[]
  voice.speak=async(_,rev,note)=>{spoken.push(note.line);note.delivered()}
  host.requestProfile=async(_,method,{session_id})=>method==='subagent.list'
    ?{subagents:[{subagent_id:'in-flight',status:'running',goal:'Private worker goal',last_tool:'secret_path'}]}
    :{session_id,rows:[{role:'assistant',row_id:19,timestamp:1,text:'An earlier reply.'}]}
  app.progress={session:'live-a',read:()=>null}
  app.desk.join()
  await app.desk.sync()
  await app.desk.sync(true)
  assert.equal(spoken.length,1)
  assert.match(spoken[0],/background/)
  assert.doesNotMatch(spoken[0],/Private|worker goal|secret|earlier/)
  assert.equal(app.desk.context(app.owner).state,'running')
  await event('subagent.complete',{subagent_id:'in-flight',status:'completed'})
  await event('message.start',{turn_id:'summary'})
  await event('message.complete',{text:'The blue route wins.',turn_id:'summary'})
  assert.equal(spoken.length,2)
  assert.equal(spoken[1],'The blue route wins.')
  assert.deepEqual([calls,sent],[[],[]])
})

test('a finished child or new parent answer cannot trigger a stale background check-in',async t=>{
  const {app,voice,host}=fixture()
  t.after(()=>app.stop())
  voice.prefs.route={profile:'local'}
  const spoken=[]
  voice.speak=async(_,rev,note)=>{spoken.push(note.line);note.delivered()}
  let active=false
  host.requestProfile=async(_,method,{session_id})=>method==='subagent.list'
    ?{subagents:[{subagent_id:'id',status:active?'running':'completed'}]}
    :{session_id,rows:active?[{role:'assistant',row_id:20,timestamp:Date.now()/1000+1,text:'Ready now.'}]:[]}
  app.desk.join()
  await app.desk.sync()
  assert.deepEqual(spoken,[])
  active=true
  await app.desk.sync()
  assert.deepEqual(spoken,['Ready now.'])
})

function linkedDesktop(){
  const f=fixture()
  const Panel=Function('host',source+'\nreturn FreefallPanel')(f.host)
  const panel=f.app.panel=new Panel(f.app)
  const packets=[]
  panel.owner=f.voice.owner
  panel.status='Opened'
  panel.apps={front:['Finder'],visible:['Brave Browser'],open:['Maps']}
  panel.send=p=>{packets.push(p);return true}
  Object.assign(f.voice.prefs,{enrolled:true,hints:true})
  f.voice.waitCue=()=>assert.fail('unnecessary waiting cue')
  return {...f,panel,packets,requests:()=>packets.filter(p=>p.op==='navigate')}
}

test('app names bias local recognition and route by the model decision, never a word substitution',async()=>{
  const {voice,app,requests,ctx,sent,panel}=linkedDesktop()
  assert.ok(voice.speechTerms().includes('Brave'))
  assert.deepEqual(voice.appPhrases(),['Brave Browser'])
  voice.prefs.asr='deepgram'
  assert.ok(!voice.speechTerms().includes('Brave'))
  voice.prefs.asr='nemotron'
  ctx.rest=async(_, {body})=>{
    assert.match(body.workspace,/Brave Browser/)
    return {route:'freefall',text:'untrusted replacement'}
  }
  await voice.answer('Open brief.',0)
  assert.deepEqual(requests().map(x=>x.text),['Open brief.'])
  assert.deepEqual(sent,[])
  ctx.rest=async()=>({text:'Here’s the short version.'})
  voice.speak=async()=>{}
  await voice.answer('Keep it brief.',0)
  assert.equal(requests().length,1)
  panel.close()
  assert.ok(!voice.speechTerms().includes('Brave'))
  app.stop()
})

test('a delivered clarification accepts a verified reply once and gives Freefall the conversation separately',async()=>{
  const {voice,app,requests,ctx,packets,sent}=linkedDesktop()
  const Audio=globalThis.Audio
  globalThis.Audio=class {play(){} pause(){} removeAttribute(){}}
  try {
    ctx.rest=async(path,{body})=>path==='/reply' ?
      (body.messages.length===1 ? {text:'Open Brave Browser?'} : {route:'freefall'}) : {audio:'ok'}
    await voice.answer('Turn on the browser.',0)
    assert.ok(!voice.followup)
    voice.player.onended()
    assert.ok(voice.followup)
    await voice.answer('Yes.',0)
    await voice.answer('Yes.',0)
    assert.equal(requests().length,1)
    assert.equal(requests()[0].text,'Yes.')
    assert.match(packets.find(x=>x.op==='context').text,/Open Brave Browser/)
    assert.deepEqual(sent,[])
  } finally {app.stop();globalThis.Audio=Audio}
})

test('a tool approval and a changed link both block voice dispatch',async()=>{
  const {voice,app,requests,ctx,event,panel}=linkedDesktop()
  ctx.rest=async()=>{panel.scope++;return {route:'freefall'}}
  voice.speak=async()=>{}
  await voice.answer('Switch to Maps.',0)
  event('approval.request',{prompt_id:'one'})
  await voice.answer('Yes.',0)
  assert.equal(requests().length,0)
  app.stop()
})
