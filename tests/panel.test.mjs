import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'

const source=readFileSync('desktop/plugin.js','utf8').replace(/^import .*$/gm,'')
const build=()=>Function(source.replace('export default','const plugin =')+'\nreturn FreefallPanel')()

test('minimizing mirrors only public text, restoring clears it, stale interrupts are ignored',()=>{
  const Panel=build()
  const sent=[]
  let stops=0
  const app={voice:{revision:3,accept(){stops++}},state:{state:'Speaking',caption:'Hi',context:'private'}}
  const panel=new Panel(app)
  panel.stream={ws:{send:data=>sent.push(JSON.parse(data)),readyState:1,bufferedAmount:0},close(){}}
  panel.mirror(true)
  assert.deepEqual(sent,[{state:'Speaking',text:'Hi',id:1,live:true}])
  panel.mirror(true)
  assert.equal(sent.length,1)
  app.voice.revision++
  panel.interrupt(1)
  assert.equal(stops,0)
  panel.mirror(true)
  panel.interrupt(2)
  assert.equal(stops,1)
  panel.mirror(false)
  assert.equal(sent.at(-1).state,'Hidden')
  panel.interrupt(2)
  assert.equal(stops,1)
})

test('leaving local default profile disconnects even if the voice call is off',()=>{
  const Panel=build()
  for (const owner of [{name:'other'}, {name:'default',connection:'remote'}]) {
    let closed=0
    const panel=new Panel({})
    panel.stream={close(){closed++}}
    panel.follow({name:'default',connection:'local',chat:'other'})
    assert.equal(closed,0)
    panel.follow(owner)
    assert.equal(closed,1)
  }
})

function taskLink(){
  const drafts=[], requests=[]
  const owner={chat:'run',stored:'stored',key:'A',name:'default',connection:'local'}
  const host={composer:{async insertText(...args){drafts.push(args);return true}}}
  const Panel=Function('host','owner',source.replace('export default','const plugin =')+
    '\nsnapshot=()=>({...owner});return FreefallPanel')(host,owner)
  const panel=new Panel({})
  panel.stream={ws:{readyState:1,send:data=>requests.push(JSON.parse(data))},close(){}}
  panel.set('Linked')
  return {panel,owner,drafts,requests}
}

test('import appends a reviewable draft once, never submits or imports notes',async()=>{
  const {panel,drafts,requests}=taskLink()
  panel.importTask()
  panel.importTask()
  assert.deepEqual(requests,[{op:'latest_task',id:1}])
  const reply={id:1,task:{title:'Compare dates',status:'needs input',notes:'private'}}
  await panel.receiveTask(reply)
  await panel.receiveTask(reply)
  assert.equal(drafts.length,1)
  assert.equal(drafts[0][0],'stored')
  assert.match(drafts[0][1],/Compare dates/)
  assert.match(drafts[0][1],/needs input/)
  assert.doesNotMatch(drafts[0][1],/private/)
  assert.deepEqual(drafts[0][2],{mode:'block'})
})

test('no stale task import after chat switch, disconnect or failed read',async()=>{
  for(const cause of ['switch','disconnect','offline','empty']){
    const {panel,owner,drafts}=taskLink()
    panel.importTask()
    if(cause==='switch'){owner.key='B';panel.follow(owner);owner.key='A'}
    if(cause==='disconnect')panel.close()
    await panel.receiveTask({id:1,task:['offline','empty'].includes(cause)?null:{status:'active',title:'secret'},error:cause==='offline'})
    assert.deepEqual(drafts,[])
  }
})

test('draft text cannot hydrate file mentions or slash commands and retries stay explicit',async()=>{
  const {panel,drafts}=taskLink()
  panel.importTask()
  await panel.receiveTask({id:1,error:true})
  assert.equal(panel.note,'Retry import')
  panel.importTask()
  await panel.receiveTask({id:2,task:{status:'queued',title:'/new\n@file:private /task'}})
  assert.equal(drafts.length,1)
  assert.doesNotMatch(drafts[0][1],/[@/\r]/)
  panel.follow({name:'default',connection:'local',key:'other'})
  assert.equal(panel.note,'')
})
