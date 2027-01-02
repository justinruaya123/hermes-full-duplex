// @vitest-environment jsdom
// Run inside the patched Desktop composer tree with REAL_PLUGIN pointing to desktop/plugin.js.
import { readFileSync } from 'node:fs'
import { createElement, useEffect, useState } from 'react'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { expect, it, vi } from 'vitest'

import { Button } from '@/components/ui/button'
import { I18nProvider } from '@/i18n'
import { registerVoiceProvider } from '@/store/plugin-voice'
import { $voiceSpokenLines } from '@/store/voice-spoken-lines'

import { PortalPrimaryActions } from './portal/portal-actions'
import { ComposerTopSlot } from './composer-top-slot'

function createPlugin() {
  const host = {
    state: Object.fromEntries(
      Object.entries({
        profile: 'default',
        connectionId: 'local',
        focusedSessionId: 'live',
        focusedStoredSessionId: 'stored',
        cwd: '/one'
      }).map(([key, value]) => [key, { get: () => value }])
    )
  }
  const raw = readFileSync(process.env.REAL_PLUGIN!, 'utf8')
    .replace(/^import .*$/gm, '')
    .replace('export default', 'const plugin =')
  const api = Function(
    'host',
    'useState',
    'useEffect',
    'h',
    'useValue',
    'Button',
    raw + '\nreturn {session,Voice,snapshot,voiceProvider,FreefallPanel,Strip}'
  )(host, useState, useEffect, createElement, (atom: { get: () => unknown }) => atom.get(), Button)
  const ctx = { storage: { get: (key: string, value: unknown) => key === 'talk.default' || value } }
  const app = api.session(ctx)
  app.nativeTalk = app.nativeControls = true
  const panel = (app.panel = new api.FreefallPanel(app))
  const provider = api.voiceProvider(app, ctx)
  const release = registerVoiceProvider(provider)
  app.check = () => {
    app.owner = api.snapshot()
    const voice = (app.voice = new api.Voice(
      ctx,
      app.owner,
      { native: true, asr: 'nemotron' },
      app.vocabulary,
      app.show
    ))
    voice.desk = app.desk
    app.desk.watch(app.owner)
    voice.show({ state: 'Listening' })
  }
  return {
    api,
    app,
    panel,
    provider,
    dispose() {
      cleanup()
      release()
      panel.close()
    }
  }
}

it('updates a single native transcript in place and clears it after playback', () => {
  const { app, dispose } = createPlugin()
  try {
    app.check()
    const voice = app.voice
    render(
      <>
        <ComposerTopSlot sessionId="live" />
        <ComposerTopSlot sessionId="other" />
      </>
    )
    act(() => {
      voice.preview('Paki')
      voice.show({ state: 'Transcribing…', caption: 'Paki' })
    })
    const row = screen.getByRole('listitem')
    expect(row.textContent).toBe('You said: Paki')
    act(() => {
      voice.preview('Paki check.', 'Sure.')
      voice.show({ state: 'Speaking', caption: 'Sure.' })
    })
    const lines = screen.getAllByRole('listitem')
    expect(lines[0]).toBe(row)
    expect(lines.map(r => r.textContent)).toEqual(['You said: Paki check.', 'Sure.'])
    act(() => voice.show({ state: 'Listening' }))
    expect(screen.queryByRole('listitem')).toBeNull()
    expect($voiceSpokenLines.get()).toEqual({})
  } finally {
    dispose()
  }
})

it('runs the actual Full Duplex controls during a busy turn without a second composer', () => {
  const { api, app, panel, provider, dispose } = createPlugin()
  const stop = vi.fn()
  try {
    render(
      <MemoryRouter>
        <I18nProvider configClient={null} initialLocale="en">
          <ComposerTopSlot sessionId="live" />
          <api.Strip app={app} />
          <PortalPrimaryActions
            busy
            hasComposerPayload
            canSubmit
            canSteer
            cardWaiting={false}
            disabled={false}
            onSteer={vi.fn()}
            onQueue={vi.fn()}
            onStop={stop}
            onStartConversation={() => provider.toggle('live')}
          />
        </I18nProvider>
      </MemoryRouter>
    )
    const talk = () => screen.getByRole('button', { name: 'Talk to Hermes' })
    expect(screen.getAllByRole('button', { name: /Turn on Freefall/ })).toHaveLength(1)
    const monitor = screen.getByRole('button', { name: 'Turn on Freefall' })
    expect(monitor.getAttribute('data-variant')).toBe('ghost')
    expect(monitor.getAttribute('data-size')).toBe('icon')
    expect(monitor.getAttribute('aria-pressed')).toBe('false')
    fireEvent.click(talk())
    const voice = app.voice
    act(() => {
      panel.stream = { ws: { readyState: 1, send: vi.fn(), bufferedAmount: 0 }, close: vi.fn() }
      panel.set('Linked')
      panel.follow(api.snapshot())
      voice.preview('Paki check.', 'It’s ready.')
      voice.show({ state: 'Speaking', caption: 'It’s ready.' })
    })
    expect(screen.getAllByRole('listitem').map(r => r.textContent)).toEqual(['You said: Paki check.', 'It’s ready.'])
    expect(screen.queryByLabelText('Talk to Hermes')).toBeNull()
    expect(screen.queryByLabelText('End call')).toBeNull()
    expect(screen.queryByText('Speaking')).toBeNull()
    expect(screen.queryByRole('textbox')).toBeNull()
    expect(screen.getByRole('button', { name: 'Turn off Freefall link' }).getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: 'Turn off Freefall link' }))
    expect(panel.linked()).toBe(false)
    expect(app.voice).toBe(voice)
    fireEvent.click(screen.getByRole('button', { name: 'End voice conversation' }))
    expect(app.voice).toBeNull()
    expect(talk()).toBeTruthy()
    expect(stop).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Stop' }))
    expect(stop).toHaveBeenCalledOnce()
  } finally {
    dispose()
  }
})
