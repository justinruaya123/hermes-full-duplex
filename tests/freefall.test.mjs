import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'

const source=readFileSync('desktop/plugin.js','utf8').replace(/^import .*$/gm,'').replace('export default','const plugin =')
function link(t) {
  const state={profile:'default',focusedSessionId:'r1',focusedStoredSessionId:'s1',
    cwd:'/Projects/Atlas',connectionId:'local',gateway:'open',busyBySession:{}}
  const frames=[],sent=[],rpc=[],drafts=[]
  const host={
    state:Object.fromEntries(Object.keys(state).map(k=>[k,{get:()=>state[k]}])),
    composer:{
      submit:(chat,text)=>{sent.push([chat,text]);return true},
      insertText:async(chat,text)=>{drafts.push([chat,text]);return true}
    },
    profileRoutes:async()=>[{profile:'default',connectionId:'local',mode:'local'}],
    async requestProfile(route,method,args){rpc.push({route,method,args});return {task_id:'btw-1'}}
  }
  const {session,snapshot,FreefallPanel}=Function('host',source+'\nreturn {session,snapshot,FreefallPanel}')(host)
  const app=session({})
  const panel=app.panel=new FreefallPanel(app)
  panel.stream={ws:{readyState:1,bufferedAmount:0,send:data=>frames.push(JSON.parse(data))},close(){}}
  t.after(()=>panel.close())
  panel.set('Linked')
  panel.follow(snapshot())
  const change=(id='2')=>{
    state.focusedSessionId='r'+id
    state.focusedStoredSessionId='s'+id
    state.cwd=id==='1'?'/Projects/Atlas':'/Projects/'+id
    panel.follow(snapshot())
  }
  const event=(type,payload={},other={})=>panel.event({type,payload,session_id:'r1',profile:'default',connectionId:'local',...other})
  const message=(event,extra={})=>panel.receive({event,scope:panel.scope,...extra})
  const activity=(status,ref='10',title='Plan the itinerary')=>message('activity',{task:{ref,status,title}})
  return {app,panel,frames,sent,rpc,drafts,host,state,event,message,activity,change}
}

test('automatic help is off by default, then only new input requests enter a tool-free Hermes side question once',async t=>{
  const {activity,message,rpc,sent,frames,event,app}=link(t)
  const spoken=[]
  app.desk.external=(_,line)=>spoken.push(line)
  await activity('needs input')
  await message('auto',{enabled:true})
  await activity('needs input')
  await activity('active','11')
  assert.equal(rpc.length,0)
  await activity('needs input','11')
  await activity('needs input','11')
  assert.equal(rpc.length,1)
  assert.equal(rpc[0].method,'prompt.btw')
  assert.equal(rpc[0].args.session_id,'r1')
  assert.match(rpc[0].args.text,/Plan the itinerary/)
  event('btw.complete',{task_id:'different',text:'Never show this'})
  event('btw.complete',{task_id:'btw-1',text:'Check which day works.'})
  assert.deepEqual(spoken,['Check which day works.'])
  assert.doesNotMatch(JSON.stringify(frames),/Never show/)
  assert.deepEqual(sent,[])
})

test('no automatic handoff across projects, offline snapshots or a revoked grant',async t=>{
  const {activity,message,rpc,sent,change}=link(t)
  await message('auto',{enabled:true})
  await activity('active')
  change()
  await activity('needs input')
  await message('activity',{offline:true})
  await activity('needs input','12')
  await activity('active','13')
  await message('auto',{enabled:false})
  await activity('needs input','13')
  assert.deepEqual([sent,rpc],[[],[]])
})

test('voice can request a preview from final enrolled speech and stop steps independently',async t=>{
  const {panel,frames,message,app}=link(t)
  const owner=panel.owner
  assert.equal(panel.device(owner,'scroll down',true).includes('preview'),true)
  await message('step',{enabled:true,status:'ready'})
  panel.device(owner,'scroll down',false)
  panel.device(owner,'scroll down and click',true)
  panel.device({...owner,key:'wrong'},'scroll down',true)
  assert.equal(frames.filter(m=>m.op==='scroll').length,0)
  assert.match(panel.device(owner,'Scroll down.',true),/preview/i)
  assert.equal(frames.filter(m=>m.op==='scroll').length,1)
  assert.equal(frames.at(-1).direction,'down')
  assert.equal(app.desk.device(owner,'Stop computer use.',true).includes('off'),true)
  assert.equal(frames.at(-1).op,'stopSteps')
  assert.equal(panel.linked(),true)
})

test('only real changes to an observed task can notify, with no routine speech or replay',async t=>{
  const {app,activity,message,change}=link(t)
  const said=[]
  app.desk.external=(owner,line)=>said.push([owner.chat,line])
  await activity('completed')
  await activity('active','11')
  await activity('completed','11')
  await activity('completed','11')
  await activity('active','12')
  change('2')
  await activity('needs input','12')
  await message('activity',{offline:true})
  await activity('needs input','12')
  assert.equal(said.length,2)
  assert.equal(said[0][0],'r1')
  assert.match(said[0][1],/itinerary/)
  assert.equal(said[1][0],'r1')
  assert.match(said[1][1],/input|help|decision|waiting/)
})

test('a side answer arriving before the RPC receipt is matched by its eventual task id',async t=>{
  const {activity,message,event,host,frames,app}=link(t)
  const spoken=[]
  app.desk.external=(_,line)=>spoken.push(line)
  host.requestProfile=async(_route,method,args)=>{
    event('btw.complete',{task_id:'early',text:'Leave on Monday.',question:args.text})
    return {task_id:'early'}
  }
  await message('auto',{enabled:true})
  await activity('active')
  await activity('needs input')
  assert.deepEqual(spoken,['Leave on Monday.'])
  await message('auto',{enabled:false})
  event('btw.complete',{task_id:'early',text:'Stale'})
  assert.doesNotMatch(JSON.stringify(frames),/Stale/)
})

test('a chat switch cancels old voice controls; one click on the connected monitor unlinks without stopping voice',async t=>{
  const {panel,frames,app,change,message}=link(t)
  const scope=panel.scope
  change()
  let stops=0
  panel.interrupt=()=>stops++
  app.stop=()=>stops++
  await message('interrupt',{scope,id:5})
  await message('endVoice',{scope,id:6})
  assert.equal(stops,0)
  await panel.toggle({})
  assert.equal(panel.linked(),false)
  assert.equal(stops,0)
})

test('a focused local window may take the companion with voice off, without sending task text',async t=>{
  const {panel,app,host,activity}=link(t)
  const {linkWindows}=Function('host',source+'\nreturn {linkWindows}')(host)
  const messages=[],events={}
  const ctx={addEventListener(_win,key,fn){events[key]=fn},onDispose(){}}
  const channel={postMessage:v=>messages.push(v)}
  let focus=false
  const win={document:{hasFocus:()=>focus}}
  linkWindows(ctx,app,channel,win)
  await activity('active')
  await channel.onmessage({data:{type:'freefallClaim',id:'a',name:'default',connection:'remote'}})
  assert.equal(messages.length,0)
  await channel.onmessage({data:{type:'freefallClaim',id:'b',name:'default',connection:'local'}})
  assert.equal(messages[0]?.type,'freefallGrant')
  assert.doesNotMatch(JSON.stringify(messages),/itinerary|Atlas|r1|s1/)
  panel.close()
  focus=true
  events.focus()
  const id=messages.find(m=>m.type==='freefallClaim').id
  let follow=false
  panel.toggle=(_,adopt)=>follow=adopt
  await channel.onmessage({data:{type:'freefallGrant',id,name:'default',connection:'local'}})
  assert.equal(follow,true)
})

test('Hermes is the only composer, and the mirror never gets a separate question, answer or task title',async t=>{
  const {panel,frames,sent,message,event,activity}=link(t)
  await activity('active')
  await message('ask',{text:'Try to write',id:1})
  event('message.start',{turn_id:'T'})
  event('message.complete',{turn_id:'T',text:'Private chat answer.'})
  assert.deepEqual(sent,[])
  assert.doesNotMatch(JSON.stringify(frames),/Private chat|itinerary|Try to write/)
  assert.equal(panel.device(panel.owner,'Help me with this Freefall task.',true),undefined)
})

test('status changes never auto-submit as the user or leak an internal prompt in a side question',async t=>{
  const {message,activity,rpc,sent}=link(t)
  await message('auto',{enabled:true})
  await activity('active')
  await activity('needs input')
  assert.equal(rpc.length,1)
  assert.equal(rpc[0].method,'prompt.btw')
  assert.doesNotMatch(rpc[0].args.text,/do not|treat the|assistant|context only/i)
  assert.deepEqual(sent,[])
})

test('an old companion cannot hang up a newer call in the same chat',async t=>{
  const {panel,app,message,frames}=link(t)
  let stops=0
  app.stop=()=>stops++
  app.state={state:'Listening'}
  app.voice={revision:1}
  panel.mirror(true)
  const old=frames.at(-1).id
  app.voice={revision:1}
  panel.mirror(true)
  await message('endVoice',{id:old})
  assert.equal(stops,0)
  await message('endVoice',{id:frames.at(-1).id})
  assert.equal(stops,1)
  panel.mirror(false)
  await message('endVoice',{id:frames.at(-1).id})
  assert.equal(stops,1)
})

test('native minimize takes precedence over document visibility through caption changes',t=>{
  const {app,host,panel,frames}=link(t)
  const provider=Function('host',source+'\nreturn voiceProvider')(host)(app,{})
  app.voice={revision:4}
  app.state={state:'Speaking',caption:'Hello.'}
  provider.onWindowVisibility(true)
  assert.equal(frames.at(-1).state,'Speaking')
  app.show({state:'Speaking',caption:'Hello there.'})
  assert.equal(frames.at(-1).text,'Hello there.')
  provider.onWindowVisibility(false)
  assert.equal(frames.at(-1).state,'Hidden')
  assert.equal(frames.at(-1).text,'')
  panel.close()
})

test('a chat scroll has one narrator, while a direct voice preview still gets a result',async t=>{
  const {app,message,panel}=link(t)
  const lines=[]
  app.voice={current:()=>true}
  app.desk.external=(_,line)=>lines.push(line)
  const step={enabled:true,status:'verified',text:'The view scrolled.'}
  await message('step',{...step,chat:true})
  assert.equal(panel.enabled,true)
  assert.deepEqual(lines,[])
  await message('step',step)
  assert.deepEqual(lines,[step.text])
})

test('a resolved Freefall question retires stale advice and permits a new request',async t=>{
  const {app,activity,message,rpc,event,host}=link(t)
  const spoken=[]
  app.desk.external=(_,line)=>spoken.push(line)
  host.requestProfile=async(_route,_method,args)=>({task_id:'tip-'+rpc.push(args)})
  await message('auto',{enabled:true})
  await activity('active')
  await activity('needs input')
  await activity('completed')
  await activity('active','12')
  await activity('needs input','12')
  assert.equal(rpc.length,2)
  event('btw.complete',{task_id:'tip-1',text:'Too late.'})
  event('btw.complete',{task_id:'tip-2',text:'Use a day pass.'})
  assert.deepEqual(spoken,['Use a day pass.'])
})

test('a consented Freefall launch starts voice once, with independent hangup and no restart on handoff',async t=>{
  const {panel,app,message}=link(t)
  let calls=0
  app.check=()=>{calls++;app.state={checking:true}}
  await message('attached')
  assert.equal(calls,0)
  await message('live',{on:true})
  await message('live',{on:true})
  assert.equal(calls,1)
  app.state={state:'Listening'}
  app.voice={stop(){},revision:1}
  panel.mirror(false)
  assert.equal(panel.last.live,true)
  await message('live',{on:false})
  assert.equal(app.voice,null)
  assert.ok(panel.linked())
  await message('live',{on:true})
  assert.equal(calls,2)
})
test('Freefall joining a call preserves the current capture',async t=>{
  const {panel,app,message}=link(t)
  const voice=app.voice={revision:1}
  app.state={state:'Speaking'}
  app.check=()=>assert.fail('duplicate capture')
  await message('live',{on:true})
  await message('activity',{offline:true})
  assert.equal(app.voice,voice)
  panel.close()
  assert.equal(app.voice,voice)
})
test('a slow build explains the wait once and an offline engine never looks ready',async t=>{
  const {panel,host,message}=link(t)
  const notices=[]
  host.notify=m=>notices.push(m)
  await message('preparing')
  assert.match(notices[0].message,/updating|preparing/i)
  await message('launched',{pending:true})
  assert.equal(panel.waiting,true)
  await message('activity',{offline:false})
  assert.equal(panel.waiting,false)
  await message('activity',{offline:true})
  assert.equal(panel.waiting,true)
  await message('transfer')
  assert.equal(panel.waiting,false)
})

test('Freefall session receives a bounded active chat snapshot only after workspace consent',async t=>{
  const {panel,message,host,frames,change}=link(t)
  t.after(()=>panel.close())
  panel.status='Opened'
  host.requestProfile=async(_,method,args)=>{
    assert.equal(method,'session.transcript')
    return {session_id:args.session_id,rows:[
      {role:'system',text:'not public'},{role:'user',text:'my password is private'},
      {role:'assistant',text:'private data',tool_calls:[{}]},
      {role:'assistant',text:'<think>private</think>Comparing routes.'},
      {role:'user',text:'Find an earlier departure.'}]}
  }
  const initial=panel.scope
  assert.ok(!frames.some(p=>p.op==='context'))
  await message('workspace',{apps:{front:['Transit Maps'],visible:['Notes']}})
  await new Promise(resolve=>setImmediate(resolve))
  const context=frames.filter(p=>p.op==='context').at(-1).text
  assert.match(context,/Comparing routes/)
  assert.match(context,/earlier departure/)
  assert.doesNotMatch(context,/private|not public/)
  assert.match(panel.workspace(panel.owner).snapshot,/Transit Maps/)
  change()
  assert.ok(!panel.workspace(panel.owner))
  await message('workspace',{scope:initial,apps:{front:['Earlier']}})
  assert.ok(!panel.workspace(panel.owner))
  await message('workspace',{apps:{}})
  assert.equal(frames.at(-1).text,'')
})

test('a late transcript read cannot seed a new session',async t=>{
  const {panel,message,host,frames,change}=link(t)
  t.after(()=>panel.close())
  let finish
  host.requestProfile=async()=>new Promise(resolve=>{finish=resolve})
  await message('workspace',{apps:{front:['Finder']}})
  await new Promise(resolve=>setImmediate(resolve))
  change()
  finish({session_id:'s1',rows:[{role:'user',text:'old chat'}]})
  await new Promise(resolve=>setImmediate(resolve))
  assert.ok(!JSON.stringify(frames).includes('old chat'))
})
