import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'

const source=readFileSync('desktop/plugin.js','utf8').replace(/^import .*$/gm,'')
const host={state:{profile:{get:()=> 'one'},focusedSessionId:{get:()=> 'a'},cwd:{get:()=>'/work'}}}
const {Voice,Vocabulary,snapshot}=Function('host',source.replace('export default','const plugin =')+
  '\nreturn {Voice,Vocabulary,snapshot}')(host)
function setup(t) {
  const requests=[]
  const previous=globalThis.Audio
  t.after(()=>{globalThis.Audio=previous})
  globalThis.Audio=class {
    plays=0
    currentTime=1.5
    play(){this.plays++}
    pause(){this.paused=true}
    removeAttribute(){this.discarded=true}
  }
  const ctx={rest:async path=>{
    requests.push(path)
    return {audio:'fixture',text:'Shorter.'}
  }}
  return {requests,voice:new Voice(ctx,snapshot(),{},new Vocabulary(),()=>{})}
}

async function overlap(t) {
  const {voice,requests}=setup(t)
  await voice.speak('The first draft saves $200.',0)
  const player=voice.player
  const lateEnd=player.onended
  voice.frame(new Int16Array(512).fill(3000))
  voice.frame(new Int16Array(512).fill(3000))
  assert.ok(player.paused)
  voice.turn=null
  lateEnd()
  assert.equal(voice.history.length,0)
  return {voice,requests,player}
}

test('an exact acknowledgment resumes the same player, at the same position, once',async t=>{
  const {voice,requests,player}=await overlap(t)
  await voice.answer('Mm-hmm.',voice.revision)
  assert.equal(player.plays,2)
  assert.equal(player.currentTime,1.5)
  assert.equal(player.volume,1)
  assert.deepEqual(requests,['/speak'])
  player.onended()
  assert.equal(voice.history.length,1)
})

test('Taglish correction replaces held speech and preserves a playback marker',async t=>{
  const {voice,player}=await overlap(t)
  await voice.answer('Mm-hmm, yung presyo lang muna.',voice.revision)
  assert.ok(player.discarded)
  assert.equal(player.plays,1)
  assert.equal(voice.cut.seconds,1.5)
  assert.match(voice.cut.text,/200/)
  assert.notEqual(voice.player,player)
  voice.stop()
  assert.equal(voice.cut,null)
})

test('stop and expired revisions cannot resume held audio',async t=>{
  const {voice,player}=await overlap(t)
  const revision=voice.revision
  voice.stop()
  await voice.answer('mm-hmm',revision)
  assert.ok(player.discarded)
  assert.equal(player.plays,1)
})
