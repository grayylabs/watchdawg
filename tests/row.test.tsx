// The row above the prompt, drawn and pressed in Claude Code's own test kit: claude plugin test .
import type { On, RenderSurface } from 'claude-code'
import { expect, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

const BAND = {
  plugin: 'watchdawg',
  component: 'AbovePrompt',
  requestId: 'above-prompt',
  props: { hasSurvey: false, isCollapsed: false, isWorking: false, maxRows: 10, bodyColumns: 80, scroll: { offset: 0, bodyRows: 10 }, view: {} },
} as const
const SURFACES = ['terminal', 'desktop', 'vscode', 'mobile'] as const
const DONE = { answer: '', durationMs: 1, isAborted: false, turnId: 't', reason: 'answer' } as const
const FIX = { text: '1 point left in pay.py', button: 'Fix', prompt: 'Put it right.' }
const REVIEW = { text: 'This change touches money', button: 'Review', command: 'watchdawg:review' }

/** Stands for the engine and for watch.py, and keeps what was started. */
const engine = (on: On, says: string, refuses = '') => {
  const calls: string[][] = []
  on('env.get', () => ({ value: undefined }))
  on('session.id', () => ({ value: 's1' }))
  on('turn.start', () => ({ turnId: 't' }))
  on('turn.complete', () => ({ text: '' }))
  on('session.end', () => ({ sessionId: 's1' }))
  on('process.run', (_, e) => (calls.push(['run', e.argv[0] ?? '', e.init?.stdin ?? '']), { value: { exitCode: 0, stdout: says, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }))
  on('prompt.submit', (_, e) => {
    if (refuses) return { drop: refuses }
    calls.push(['prompt', e.text])
    return { text: e.text }
  })
  on('command.run', (_, e, next) => {
    if (refuses) return next(e) // nothing beneath answers, so it rejects, as the real one does with a name it doesn't know
    calls.push(['command', e.command, e.args])
    return { text: '' }
  })
  on('ui.toast', (_, e) => (calls.push(['toast', e.text ?? '']), { value: undefined }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>nothing</Text>
  })
  return calls
}
const band = ($: Engine, surface: RenderSurface, props = {}) => $.ui.mount({ ...BAND, surface, props: { ...BAND.props, ...props } })
const said = async (ui: Pick<Awaited<ReturnType<typeof band>>, 'find'>) => Boolean(await ui.find({ type: 'Text', text: /Watchdawg/ }))

test('it asks watch.py once and shows what it says, everywhere', async ($, on) => {
  const calls = engine(on, JSON.stringify(REVIEW))
  await $.turn.complete(DONE)
  expect(calls.length).toBe(1)
  expect(calls[0]?.[1]).toBe('python3')
  expect(JSON.parse(calls[0]?.[2] ?? '')).toEqual({ hook_event_name: 'Row', session_id: 's1' })
  for (const surface of SURFACES) {
    const ui = await band($, surface)
    expect((await ui.find({ type: 'Text', text: /money/ }))?.text).toBe('This change touches money')
    await ui.unmount()
  }
})

test('the desktop app has no reason to set the row aside', async ($, on) => {
  engine(on, JSON.stringify(REVIEW))
  await $.turn.complete(DONE)
  const ui = await band($, 'desktop')
  // it does so with every row that has a dismiss button, while a card of its own shows. That is at the end of a turn, when this row comes
  const hide = await ui.find({ type: 'Button', key: 'hide' })
  expect(hide?.props.label).toBe('Hide')
  expect(hide?.props.role).toBe(undefined)
})

test('a press starts the command, and the row is gone', async ($, on) => {
  const calls = engine(on, JSON.stringify(REVIEW))
  await $.turn.complete(DONE)
  const ui = await band($, 'desktop')
  await ui.press({ key: 'go' })
  expect(calls.at(-1)).toEqual(['command', 'watchdawg:review', ''])
  expect(await said(ui)).toBe(false)
})

test('a press sends the prompt', async ($, on) => {
  const calls = engine(on, JSON.stringify(FIX))
  await $.turn.complete(DONE)
  const ui = await band($, 'terminal')
  await ui.press({ key: 'go' })
  expect(calls.at(-1)).toEqual(['prompt', 'Put it right.'])
})

test('it can be put away', async ($, on) => {
  const calls = engine(on, JSON.stringify(FIX))
  await $.turn.complete(DONE)
  const ui = await band($, 'desktop')
  await ui.press({ key: 'hide' })
  expect(await said(ui)).toBe(false)
  expect(calls.length).toBe(2)
  expect(JSON.parse(calls[1]?.[2] ?? '')).toEqual({ hook_event_name: 'Hide', session_id: 's1' }) // else it would be back after a turn of the program
})

test('a command hears which project is meant', async ($, on) => {
  const calls = engine(on, JSON.stringify({ ...REVIEW, args: 'the project in /shop' }))
  await $.turn.complete(DONE)
  const ui = await band($, 'desktop')
  await ui.press({ key: 'go' })
  expect(calls.at(-1)).toEqual(['command', 'watchdawg:review', 'the project in /shop'])
})

for (const step of [REVIEW, FIX]) {
  test(`a step that could not begin stays, and says so: ${step.button}`, async ($, on) => {
    const calls = engine(on, JSON.stringify(step), 'not now')
    await $.turn.complete(DONE)
    const ui = await band($, 'desktop')
    await ui.press({ key: 'go' })
    expect(await said(ui)).toBe(true)
    expect(calls.at(-1)?.[0]).toBe('toast')
    expect(calls.at(-1)?.[1]).toMatch(`${step.button} could not start`)
  })
}

test('a fault of Watchdawg itself is heard', async ($, on) => {
  const calls = engine(on, JSON.stringify({ systemMessage: 'Watchdawg stumbled' }))
  await $.turn.complete(DONE)
  expect(calls.at(-1)).toEqual(['toast', 'Watchdawg stumbled'])
})

test('it needs nothing from the app but to be asked', async ($, on) => {
  engine(on, JSON.stringify(FIX))
  await $.turn.complete(DONE)
  // the desktop app doesn't have to send what the terminal sends
  const ui = await $.ui.mount({ ...BAND, surface: 'desktop', props: {} as typeof BAND.props })
  expect(await said(ui)).toBe(true)
  await ui.unmount()
  const late = await band($, 'desktop', { isWorking: true }) // asked a moment before it noticed that the turn is over
  expect(await said(late)).toBe(true)
})

test('there is no row while work goes on, for a helper, or after a stop or a clear', async ($, on) => {
  engine(on, JSON.stringify(FIX))
  await $.turn.complete({ ...DONE, agentId: 'a1' })
  let ui = await band($, 'desktop')
  expect(await said(ui)).toBe(false)
  await ui.unmount()
  await $.turn.complete(DONE)
  await $.turn.start({ text: '', turnId: 't', agentId: 'a1' }) // a helper's turn is none of the user's
  ui = await band($, 'desktop')
  expect(await said(ui)).toBe(true)
  await ui.unmount()
  await $.turn.start({ text: '', turnId: 't' })
  ui = await band($, 'desktop')
  expect(await said(ui)).toBe(false)
  await ui.unmount()
  await $.turn.complete({ ...DONE, reason: 'aborted', isAborted: true })
  ui = await band($, 'desktop')
  expect(await said(ui)).toBe(false)
  await ui.unmount()
  await $.turn.complete(DONE)
  await $.session.end({ reason: 'clear', sessionId: 's1', resume: { id: 's1' } })
  ui = await band($, 'desktop')
  expect(await said(ui)).toBe(false)
})

for (const says of ['', 'null', 'Traceback', '{"text": "half"}']) {
  test(`an answer that is none draws nothing: ${says || 'empty'}`, async ($, on) => {
    engine(on, says)
    await $.turn.complete(DONE)
    const ui = await band($, 'desktop')
    expect(await said(ui)).toBe(false)
  })
}

test('switched off, it does nothing at all', { options: { row: false } }, async ($, on) => {
  const calls = engine(on, JSON.stringify(FIX))
  await $.turn.complete(DONE)
  expect(calls.length).toBe(0)
})
