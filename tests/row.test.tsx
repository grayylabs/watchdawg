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
const TYPED = { command: 'watchdawg-row', args: '', origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 80 } } as const
const DONE = { answer: '', durationMs: 1, isAborted: false, turnId: 't', reason: 'answer' } as const

const POINTS = { title: 'Points', state: 'bad', brief: '1 point', text: '1 left', button: 'Fix', prompt: 'Put it right.', leave: 'Leave as is', lines: ['pay.py:4 every error is caught here'] }
const CHECKS = { title: 'Checks', state: 'good', brief: 'checks passed', text: '`pytest` passed after the last change', button: 'Run checks', prompt: 'Run them.' }
const REVIEW = { title: 'Review', state: 'open', brief: '0/48 reviewed', text: '0 of 48 changed lines read by a reviewer', button: 'Review', command: 'watchdawg:review', args: '' }
const CHANGED = { root: '/shop', name: '', text: '+48 −0', about: 'Since 14:05: +48 −0 in 1 file. It touches money', report: '**Watchdawg**: +48', gates: [POINTS, CHECKS, REVIEW], step: 0 }
const IDLE = { level: 'on', text: 'Watching. Nothing has changed yet', caught: '', projects: [] as (typeof CHANGED)[], more: [{ button: 'Improve', command: 'watchdawg:improve' }] }
const BOARD = { ...IDLE, caught: '3 things pointed out to the agent, 2 put right', projects: [CHANGED] }
const TO_REVIEW = { ...BOARD, projects: [{ ...CHANGED, gates: [REVIEW], step: 0 }] }

/** Stands for the engine and for row.py, and keeps what was started. */
const engine = (on: On, says: unknown, refuses = '') => {
  const calls: string[][] = []
  const answer: { now: string; pressed?: string; wait: Promise<void>; refuses: Promise<string> } = { now: typeof says === 'string' ? says : JSON.stringify(says), wait: Promise.resolve(), refuses: Promise.resolve(refuses) }
  on('env.get', () => ({ value: undefined }))
  on('session.id', () => ({ value: 's1' }))
  on('session.cwd', () => ({ value: '/shop' }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('command.register', (_, e) => (calls.push(['register', e.name]), { value: { command: e.name } }))
  on('turn.start', () => ({ turnId: 't' }))
  on('turn.complete', () => ({ text: '' }))
  on('session.end', () => ({ sessionId: 's1' }))
  on('process.run', async (_, e) => {
    const asks = e.init?.stdin ?? ''
    calls.push(['run', e.argv[0] ?? '', asks])
    await answer.wait
    return { value: { exitCode: 0, stdout: JSON.parse(asks).do ? (answer.pressed ?? answer.now) : answer.now, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('prompt.submit', async (_, e) => {
    const why = await answer.refuses
    if (why) return { drop: why }
    calls.push(['prompt', e.text])
    return { text: e.text }
  })
  on('command.run', (_, e, next) => {
    if (refuses) return next(e) // nothing beneath answers, so it rejects, as the real one does with a name it doesn't know
    calls.push(['command', e.command, e.args])
    return { text: '' }
  })
  on('ui.copy', (_, e) => (calls.push(['copy', e.text]), { value: refuses ? { isCopied: false, reason: 'no-clipboard' } : { isCopied: true } }))
  on('ui.toast', (_, e) => (calls.push(['toast', e.text ?? '']), { value: undefined }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>nothing</Text>
  })
  return { calls, answer, asked: () => calls.filter((x) => x[0] === 'run').map((x) => JSON.parse(x[2] ?? '')) }
}
/** Lets what runs in the background come to its end. */
const settle = async () => {
  for (let n = 0; n < 200; n++) await Promise.resolve()
}
const ends = async ($: Engine, more = {}) => {
  await $.turn.complete({ ...DONE, ...more })
  await settle()
}
const band = ($: Engine, surface: RenderSurface = 'desktop', props = {}) => $.ui.mount({ ...BAND, surface, props: { ...BAND.props, ...props } })
type Drawn = Pick<Awaited<ReturnType<typeof band>>, 'find'>
const says = async (ui: Drawn, text: RegExp) => Boolean(await ui.find({ type: 'Text', text }))
const has = async (ui: Drawn, key: string) => Boolean(await ui.find({ type: 'Button', key }))

for (const surface of SURFACES) {
  test(`one line with what is known and the next step, and all of it on demand: ${surface}`, async ($, on) => {
    const { asked } = engine(on, BOARD)
    await ends($)
    expect(asked()).toEqual([{ hook_event_name: 'Row', session_id: 's1', cwd: '/shop', drawn: false, watch: 'on', ended: 'answer' }])
    const ui = await band($, surface)
    expect(await says(ui, /^Watchdawg$/)).toBe(surface !== 'mobile')
    for (const text of [/^\+48 −0$/, /✗ 1 point/, /✓ checks passed/, /○ 0\/48 reviewed/]) expect(await says(ui, text)).toBe(true)
    expect((await ui.find({ type: 'Button', key: 'go' }))?.props.label).toBe('Fix')
    expect(await says(ui, /touches money/)).toBe(false)
    expect((await ui.find({ type: 'Button', key: 'details' }))?.props.label).toBe('More ▲')
    await ui.press({ key: 'details' })
    expect((await ui.find({ type: 'Button', key: 'details' }))?.props.label).toBe('Less ▼')
    for (const text of [/touches money/, /1 left/, /pay\.py:4/, /passed after the last change/, /read by a reviewer/, /3 things pointed out/]) expect(await says(ui, text)).toBe(true)
    for (const key of ['do:0', 'do:2', 'leave:0', 'off', 'on', 'strict', 'more:Improve', 'copy', 'fresh', 'hide']) expect(await has(ui, key)).toBe(true)
    expect(await has(ui, 'do:1')).toBe(false) // what is done needs no button
    expect(await has(ui, 'next')).toBe(false)
    await ui.press({ key: 'details' })
    expect(await says(ui, /touches money/)).toBe(false)
  })
}

test('the logo is there, closed and open, and a terminal shows its sunglasses', async ($, on) => {
  engine(on, BOARD)
  await ends($)
  for (const surface of SURFACES) {
    const ui = await band($, surface)
    for (const _ of ['closed', 'open']) {
      const logo = await ui.find({ type: 'Svg' })
      expect(Boolean(logo)).toBe(surface !== 'terminal')
      if (surface === 'mobile') expect(logo?.props.alt).toBe('Watchdawg') // the name isn't written beside it there
      expect(await says(ui, /⌐■-■/)).toBe(surface === 'terminal')
      await ui.press({ key: 'details' })
    }
    await ui.unmount()
  }
})

test('only what is wrong is red', async ($, on) => {
  engine(on, BOARD)
  await ends($)
  const ui = await band($)
  const color = async (text: RegExp) => (await ui.find({ type: 'Text', text }))?.props.color
  expect(await color(/^✗ 1 point$/)).toBe('error')
  expect(await color(/^✓ checks passed$/)).toBe(undefined)
  expect(await color(/^✓$/)).toBe('success')
  expect(await color(/^○$/)).toBe('warning')
})

test('it is there from the start, also with nothing to do', async ($, on) => {
  const { calls, asked } = engine(on, IDLE)
  await $.session.start({ cwd: '/shop', surface: 'desktop' } as Parameters<typeof $.session.start>[0])
  await settle()
  expect(asked().length).toBe(1)
  expect(calls[0]).toEqual(['register', 'watchdawg-row'])
  await ends($)
  const ui = await band($)
  expect(await says(ui, /Nothing has changed yet/)).toBe(true)
  expect(await has(ui, 'go')).toBe(false)
  await ui.press({ key: 'details' })
  expect(await has(ui, 'more:Improve')).toBe(true)
  expect(await has(ui, 'copy')).toBe(false)
})

test('the desktop app has no reason to set the row aside', async ($, on) => {
  engine(on, BOARD)
  await ends($)
  const ui = await band($)
  await ui.press({ key: 'details' })
  // it does so with every row that has a dismiss button, while a card of its own shows. That is at the end of a turn, when this row matters
  expect((await ui.find({ type: 'Button', key: 'hide' }))?.props.role).toBe(undefined)
})

test('a press sends the prompt, and nobody can press twice', async ($, on) => {
  const { calls } = engine(on, BOARD)
  await ends($)
  const ui = await band($, 'terminal')
  await ui.press({ key: 'go' })
  expect(calls.at(-1)).toEqual(['prompt', 'Put it right.'])
  expect(await has(ui, 'go')).toBe(false)
})

test('a press starts the command', async ($, on) => {
  const { calls } = engine(on, TO_REVIEW)
  await ends($)
  const ui = await band($)
  await ui.press({ key: 'go' })
  expect(calls.at(-1)).toEqual(['command', 'watchdawg:review', ''])
})

test('a press starts the command, and says which project is meant', async ($, on) => {
  const { calls } = engine(on, { ...BOARD, projects: [{ ...CHANGED, gates: [{ ...REVIEW, args: 'The project is in /shop' }], step: 0 }] })
  await ends($)
  const ui = await band($)
  await ui.press({ key: 'go' })
  expect(calls.at(-1)).toEqual(['command', 'watchdawg:review', 'The project is in /shop'])
})

for (const [name, state] of [['Review', TO_REVIEW], ['Fix', BOARD]] as const) {
  test(`a step that could not begin stays, and says so: ${name}`, async ($, on) => {
    const { calls } = engine(on, state, 'not now')
    await ends($)
    const ui = await band($)
    await ui.press({ key: 'go' })
    expect(await has(ui, 'go')).toBe(true)
    expect(calls.at(-1)?.[1]).toMatch(`${name} could not start`)
  })
}

test('the buttons of the row itself ask row.py', async ($, on) => {
  const { asked } = engine(on, BOARD)
  await ends($)
  const ui = await band($)
  await ui.press({ key: 'details' })
  for (const [key, more] of [['leave:0', { do: 'leave', gate: 'Points', root: '/shop' }], ['strict', { do: 'strict' }], ['off', { do: 'off' }], ['fresh', { do: 'fresh', root: '/shop' }]] as const) {
    await ui.press({ key })
    expect(asked().at(-1)).toEqual({ hook_event_name: 'Row', session_id: 's1', cwd: '/shop', drawn: true, watch: 'on', ...more })
  }
})

test('the state of things can be copied', async ($, on) => {
  const { calls } = engine(on, BOARD)
  await ends($)
  const ui = await band($)
  await ui.press({ key: 'details' })
  await ui.press({ key: 'copy' })
  expect(calls.slice(-2)).toEqual([['copy', '**Watchdawg**: +48'], ['toast', 'Copied, for your pull request']])
})

test('an app that takes no copy says so', async ($, on) => {
  const { calls } = engine(on, BOARD, 'no')
  await ends($)
  const ui = await band($)
  await ui.press({ key: 'details' })
  await ui.press({ key: 'copy' })
  expect(calls.at(-1)).toEqual(['toast', 'This app took no copy'])
})

test('it can be put away, and a command brings it back', async ($, on) => {
  const { calls, answer, asked } = engine(on, BOARD)
  await ends($)
  const ui = await band($)
  await ui.press({ key: 'details' })
  answer.now = '{"hidden": true}'
  await ui.press({ key: 'hide' })
  expect(asked().at(-1)?.do).toBe('hide')
  expect(calls.at(-1)?.[1]).toMatch('/watchdawg-row')
  expect(await says(ui, /Watchdawg/)).toBe(false)
  answer.now = JSON.stringify(BOARD)
  const back = await $.command.run(TYPED)
  expect(asked().at(-1)?.do).toBe('show')
  expect(back.text).toMatch('back')
  expect(await says(ui, /Watchdawg/)).toBe(true)
  answer.now = '{"hidden": true}'
  await $.command.run(TYPED)
  expect(asked().at(-1)?.do).toBe('hide')
})

test('each of several projects can be seen', async ($, on) => {
  const { calls, asked } = engine(on, { ...BOARD, projects: [CHANGED, { ...CHANGED, root: '/till', name: 'till', report: 'till', about: 'Since 15:00: +1 −0 in 1 file, in till', gates: [CHECKS], step: null }] })
  await ends($)
  const ui = await band($)
  await ui.press({ key: 'details' })
  expect((await ui.find({ type: 'Button', key: 'next' }))?.props.label).toBe('Next project (1 of 2)')
  await ui.press({ key: 'next' })
  expect(await says(ui, /in till/)).toBe(true)
  await ui.press({ key: 'copy' }) // only what is shown: the other one may be nobody's business
  expect(calls.at(-2)).toEqual(['copy', 'till'])
  await ui.press({ key: 'fresh' })
  expect(asked().at(-1)?.root).toBe('/till')
  await ui.press({ key: 'next' })
  expect(await says(ui, /touches money/)).toBe(true)
})

test('after a look at another project the short row is about the next step again', async ($, on) => {
  engine(on, { ...BOARD, projects: [CHANGED, { ...CHANGED, root: '/till', name: 'till', text: 'till', about: 'All about till', gates: [CHECKS], step: null }] })
  await ends($)
  const ui = await band($)
  await ui.press({ key: 'details' })
  await ui.press({ key: 'next' })
  await ui.press({ key: 'details' })
  expect(await has(ui, 'go')).toBe(true)
  await ui.press({ key: 'details' })
  await ui.press({ key: 'next' })
  await $.turn.start({ text: '', turnId: 't' })
  await ends($)
  expect(await says(ui, /All about till/)).toBe(true) // the user is still looking at it
  await ui.press({ key: 'details' })
  await $.turn.start({ text: '', turnId: 't' })
  await ends($)
  await ui.press({ key: 'details' })
  expect(await says(ui, /touches money/)).toBe(true)
})

test('a press that gets no answer says so, and shows how things are', async ($, on) => {
  const { calls, answer, asked } = engine(on, BOARD)
  await ends($)
  const ui = await band($)
  await ui.press({ key: 'details' })
  answer.pressed = ''
  for (const key of ['strict', 'hide']) {
    await ui.press({ key })
    expect(calls.filter((x) => x[0] === 'toast').at(-1)?.[1]).toMatch('no answer within 10 seconds')
    expect(asked().at(-1)?.do).toBe(undefined)
    expect(await says(ui, /touches money/)).toBe(true)
  }
  answer.now = JSON.stringify({ ...BOARD, level: 'strict' }) // the press came through, only the answer took too long
  await ui.press({ key: 'strict' })
  expect((await ui.find({ type: 'Button', key: 'strict' }))?.props.variant).toBe('primary')
  answer.now = ''
  await ui.press({ key: 'on' })
  expect(await says(ui, /Watchdawg/)).toBe(false) // better none than one that isn't true any more
})

test('a row that is there from the first turn on says so before that turn ends', async ($, on) => {
  const { asked } = engine(on, BOARD)
  await $.session.start({ cwd: '/shop', surface: 'desktop' } as Parameters<typeof $.session.start>[0])
  await settle()
  expect(asked().map((x) => x.drawn)).toEqual([false])
  await $.turn.start({ text: '', turnId: 't' })
  await settle()
  expect(asked().length).toBe(1) // no app has drawn it, so there is nothing new to tell
  await band($)
  for (let n = 0; n < 2; n++) await $.turn.start({ text: '', turnId: 't' })
  await settle()
  expect(asked().map((x) => x.drawn)).toEqual([false, true])
  await $.session.end({ reason: 'clear', sessionId: 's1', resume: { id: 's1' } })
  await $.turn.start({ text: '', turnId: 't' })
  await settle()
  expect(asked().map((x) => x.drawn)).toEqual([false, true, false]) // after /clear no session starts, and the row would be away until this turn ends
})

test('a row that is folded away says nothing in the place of a message, and is there when it is unfolded', async ($, on) => {
  const { asked } = engine(on, BOARD)
  await ends($)
  const ui = await band($, 'desktop', { isCollapsed: true })
  expect(await says(ui, /Watchdawg/)).toBe(true)
  await ends($)
  expect(asked().at(-1)?.drawn).toBe(false)
  await ui.unmount()
  await band($)
  await ends($)
  expect(asked().at(-1)?.drawn).toBe(true)
})

test('a row that is gone says nothing in the place of a message', async ($, on) => {
  const { answer, asked } = engine(on, BOARD)
  await ends($)
  await band($)
  await ends($)
  expect(asked().at(-1)?.drawn).toBe(true)
  answer.now = ''
  await ends($)
  await settle()
  await ends($)
  expect(asked().at(-1)?.drawn).toBe(false)
})

test('the command that hides the row says only what is so', async ($, on) => {
  const { answer } = engine(on, BOARD)
  await ends($)
  await band($)
  answer.pressed = '' // the press got no answer, and the row is still there
  expect((await $.command.run(TYPED)).text).toMatch('could not be changed')
  answer.pressed = JSON.stringify({ hidden: true })
  expect((await $.command.run(TYPED)).text).toMatch('is hidden')
  answer.pressed = JSON.stringify(BOARD)
  expect((await $.command.run(TYPED)).text).toMatch('is back')
})

test('looser rules can be accepted', async ($, on) => {
  const rules = { title: 'Rules', state: 'open', brief: 'looser rules', text: 'They ask for less', leave: 'Accept' }
  const { asked } = engine(on, { ...BOARD, projects: [{ ...CHANGED, gates: [rules], step: null }] })
  await ends($)
  const ui = await band($)
  await ui.press({ key: 'details' })
  expect((await ui.find({ type: 'Button', key: 'leave:0' }))?.props.label).toBe('Accept')
  await ui.press({ key: 'leave:0' })
  expect(asked().at(-1)).toEqual({ hook_event_name: 'Row', session_id: 's1', cwd: '/shop', drawn: true, watch: 'on', do: 'leave', gate: 'Rules', root: '/shop' })
})

test('without an answer it says so once', async ($, on) => {
  const { calls } = engine(on, '')
  await ends($)
  await ends($)
  expect(calls.filter((x) => x[0] === 'toast').length).toBe(1)
})

test('a press that is refused when a turn has begun gives back no button', async ($, on) => {
  let refuse = (_: string) => {}
  const { calls, answer } = engine(on, BOARD)
  answer.refuses = new Promise((x) => (refuse = x))
  await ends($)
  const ui = await band($)
  const pressed = ui.press({ key: 'go' })
  await settle()
  await $.turn.start({ text: '', turnId: 't' })
  await settle()
  refuse('not now')
  await pressed
  expect(calls.at(-1)?.[1]).toMatch('could not start')
  expect(await has(ui, 'go')).toBe(false)
})

test('while the agent works it says so, and starts nothing', async ($, on) => {
  engine(on, BOARD)
  await ends($)
  await $.turn.start({ text: '', turnId: 't', agentId: 'a1' }) // a helper's turn is none of the user's
  const ui = await band($)
  expect(await has(ui, 'go')).toBe(true)
  await $.turn.start({ text: '', turnId: 't' })
  expect(await says(ui, /Watching while the agent works/)).toBe(true)
  expect(await says(ui, /1 point/)).toBe(false)
  expect(await has(ui, 'go')).toBe(false)
  await ui.press({ key: 'details' })
  for (const key of ['do:0', 'do:2', 'leave:0', 'fresh', 'more:Improve']) expect(await has(ui, key)).toBe(false)
  expect(await says(ui, /how it was before/)).toBe(true)
  await ends($, { reason: 'aborted', isAborted: true })
  expect(await has(ui, 'do:0')).toBe(true)
})

test('an answer that comes when the next turn has begun gives back no button that starts something', async ($, on) => {
  const { answer } = engine(on, BOARD)
  await ends($)
  const ui = await band($)
  answer.now = JSON.stringify(TO_REVIEW)
  let release = () => {}
  answer.wait = new Promise<void>((x) => (release = x))
  await ends($) // it hasn't answered yet, and the turn is over all the same
  await $.turn.start({ text: '', turnId: 't2' })
  release()
  await settle()
  expect(await says(ui, /Watching while the agent works/)).toBe(true)
  expect(await has(ui, 'go')).toBe(false)
  await ends($)
  expect((await ui.find({ type: 'Button', key: 'go' }))?.props.label).toBe('Review')
})

test('a button of the row itself, pressed while the agent works, gives back no button that starts something', async ($, on) => {
  const { answer } = engine(on, BOARD)
  await ends($)
  await $.turn.start({ text: '', turnId: 't' })
  const ui = await band($)
  await ui.press({ key: 'details' })
  await ui.press({ key: 'strict' })
  await settle()
  expect(await has(ui, 'do:0')).toBe(false)
  let release = () => {}
  answer.wait = new Promise<void>((x) => (release = x))
  await ends($)
  const pressed = ui.press({ key: 'on' }) // before the answer to the end of the turn is there
  release()
  await pressed
  await settle()
  expect(await has(ui, 'do:0')).toBe(true)
})

test("a helper's turn asks nothing", async ($, on) => {
  const { calls } = engine(on, BOARD)
  await ends($, { agentId: 'a1' })
  expect(calls.length).toBe(0)
})

test('it yields to a survey, to the view of a helper, and to the end', async ($, on) => {
  engine(on, BOARD)
  await ends($)
  for (const props of [{ hasSurvey: true }, { view: { agentId: 'a1' } }]) {
    const ui = await band($, 'desktop', props)
    expect(await says(ui, /Watchdawg/)).toBe(false)
    await ui.unmount()
  }
  await $.session.end({ reason: 'clear', sessionId: 's1', resume: { id: 's1' } })
  expect(await says(await band($), /Watchdawg/)).toBe(false)
})

test('it needs nothing from the app but to be asked', async ($, on) => {
  engine(on, BOARD)
  await ends($)
  // the desktop app doesn't have to send what the terminal sends
  const ui = await $.ui.mount({ ...BAND, surface: 'desktop', props: {} as typeof BAND.props })
  expect(await says(ui, /Watchdawg/)).toBe(true)
})

test('a fault of Watchdawg itself is heard', async ($, on) => {
  const { calls } = engine(on, { systemMessage: 'Watchdawg stumbled' })
  await ends($)
  expect(calls.at(-1)).toEqual(['toast', 'Watchdawg stumbled'])
})

test('another fault is heard too, and the same one only once', async ($, on) => {
  const { calls, answer } = engine(on, { systemMessage: 'one' })
  await ends($)
  await ends($)
  answer.now = JSON.stringify({ systemMessage: 'two' })
  await ends($)
  expect(calls.filter((x) => x[0] === 'toast').map((x) => x[1])).toEqual(['one', 'two'])
})

for (const nonsense of ['', 'null', 'Traceback', '{"text": "half"}']) {
  test(`an answer that is none draws nothing: ${nonsense || 'empty'}`, async ($, on) => {
    engine(on, nonsense)
    await ends($)
    expect(await says(await band($), /Watchdawg/)).toBe(false)
  })
}

test('switched off, it does nothing at all', { options: { row: false } }, async ($, on) => {
  const { calls } = engine(on, BOARD)
  await ends($)
  expect(calls.length).toBe(0)
})
