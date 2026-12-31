// The row above the prompt in Claude Code. It only draws: what it says is worked out by row.py, at the start and after each turn.
// It listens to no tool call and sends nothing anywhere. Switched off, it does nothing at all.

import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Board, Gate, Step } from './types'

const board = atom({ plugin: 'watchdawg', key: 'board' } as const, null)
const isOpen = atom({ plugin: 'watchdawg', key: 'isOpen' } as const, false)
const isWorking = atom({ plugin: 'watchdawg', key: 'isWorking' } as const, false)
const at = atom({ plugin: 'watchdawg', key: 'at' } as const, '') // the project that the user chose to look at, by its folder

const SHOW = 'watchdawg-row'
const LEVELS = ['off', 'on', 'strict'] as const
const SIGN = { good: '✓', bad: '✗', open: '○', idle: '·' } as const
const COLOR = { good: 'success', bad: 'error', open: 'warning', idle: 'inactive' } as const

let isDrawn = false // then the row says what a message would say otherwise
let asked = 0 // questions so far. An answer to an earlier one than the last comes too late
let turns = 0 // counts beginnings and ends, so that what takes a while can tell whether another turn has begun
let isSilent = false // it has said already that it gets no answer
const NO_ANSWER = 'Watchdawg gave no answer. It needs Python 3.9 or newer, and git'

/** Asks row.py for the state of things. `more`: how the turn ended, or which button of the row itself was pressed. */
const ask = async ($: EngineInterface, more: { ended?: string; do?: string; root?: string; gate?: string } = {}): Promise<{ now: Board | null; fault?: string }> => {
  const python = (await $.env.get('WINDIR')) ? 'python' : 'python3'
  const event = { hook_event_name: 'Row', session_id: await $.session.id(), cwd: await $.session.cwd(), drawn: isDrawn, ...more }
  const { stdout } = await $.process.run([python, `${$.plugin.root}/skills/review/scripts/watch.py`], {
    stdin: JSON.stringify(event),
    timeoutMs: 10000, // the next prompt waits for this one, and gives up after 15 seconds
  })
  const found = JSON.parse(stdout || 'null')
  if (typeof found?.systemMessage === 'string') return { now: null, fault: found.systemMessage }
  return { now: found?.hidden || (typeof found?.text === 'string' && Array.isArray(found.projects)) ? found : null }
}

/** Without Python, or without an answer in time, there is no row: better none than one that isn't true any more. After a press the old one stays, because nothing happened. */
const refresh = async ($: EngineInterface, more: Parameters<typeof ask>[1] = {}) => {
  const mine = ++asked
  const { now, fault = NO_ANSWER } = await ask($, more).catch(() => ({ now: null, fault: undefined })) // said in the next line
  if (!now && (more.do || !isSilent)) $.ui.toast(fault)
  isSilent = !now
  if (mine === asked && (now || !more.do)) await update($, board, () => now)
  return now
}

/** The turn ends without waiting for the row: in a large project it takes a second or two. If the next turn has begun by then, the agent works on. */
const refreshLater = async ($: EngineInterface, more?: Parameters<typeof ask>[1]) => {
  const mine = ++turns
  await refresh($, more)
  if (mine === turns) await update($, isWorking, () => false)
}

export const register: Register = (on, options) => {
  if (options.row === false) return

  on('session.start', async ($, e, next) => {
    await $.command.register({ name: SHOW, description: "Shows or hides Watchdawg's row above the prompt" })
    const done = await next(e)
    void refresh($)
    return done
  })

  on('command.run', { command: SHOW }, async ($) => {
    const before = await read($, board)
    const now = await refresh($, { do: before && !before.hidden ? 'hide' : 'show' })
    return { text: now ? (now.hidden ? `The row is hidden. /${SHOW} brings it back` : 'The row is back') : 'Nothing has changed' }
  })

  on('turn.start', async ($, e, next) => {
    if (!e.agentId) {
      turns++
      await update($, isWorking, () => true)
      await update($, at, () => '') // the short row is about the next step again
    }
    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    const done = await next(e)
    if (!e.agentId) void refreshLater($, { ended: e.reason })
    return done
  })

  on('session.end', async ($, e, next) => {
    asked++
    await update($, board, () => null)
    await update($, isOpen, () => false)
    await update($, isWorking, () => false)
    await update($, at, () => '')
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const now = await read($, board)
    // Not every app sends all that the types promise, and a fault in here would only make the row vanish. So it relies on nothing
    if (!now || now.hidden || e.props?.hasSurvey || e.props?.view?.agentId) return next(e)
    isDrawn = true

    const { Box, Button, Text } = $.ui.resolve(e)
    const works = await read($, isWorking)
    const open = await read($, isOpen)
    const chosen = await read($, at)
    const place = Math.max(0, now.projects.findIndex((x) => x.root === chosen))
    const project = now.projects[place]
    const step = project && project.step !== null ? project.gates[project.step] : undefined

    const go = (what: Step) => async () => {
      const mine = ++turns
      await update($, isWorking, () => true) // so that nobody presses twice
      try {
        if (what.command) await $.command.run({ command: what.command, args: what.args ?? '' })
        else if (what.prompt) {
          const { drop } = await $.prompt.submit({ text: what.prompt, consent: `Pressed ${what.button}` })
          if (drop !== undefined) throw new Error(drop)
        }
      } catch (why) {
        if (mine === turns) await update($, isWorking, () => false)
        $.ui.toast(`${what.button} could not start: ${why instanceof Error ? why.message : String(why)}`)
      }
    }
    const press = (what: Step, key: string, isMain = false) =>
      what.button && !works ? <Button key={key} variant={isMain ? 'primary' : 'secondary'} label={what.button} onPress={go(what)} /> : null
    const does = (key: string, label: string, act: () => unknown) => <Button key={key} dimColor label={label} onPress={act} />
    const copy = async () => {
      const { isCopied } = await $.ui.copy({ text: project?.report ?? '', surface: e.surface })
      $.ui.toast(isCopied ? 'Copied, for your pull request' : 'This app took no copy')
    }
    const toggle = does('details', open ? 'Less' : 'Details', async () => {
      await update($, at, () => '')
      await update($, isOpen, (x) => !x)
    })
    const line = (gate: Gate, n: number) => (
      <Box key={gate.title} flexDirection="column">
        <Box gap="sm" flexWrap="wrap">
          <Text color={COLOR[gate.state]}>{SIGN[gate.state]}</Text>
          <Text bold>{gate.title}</Text>
          <Text dimColor={gate.state === 'idle'}>{gate.text}</Text>
          {gate.state === 'good' ? null : press(gate, `do:${n}`, n === project?.step)}
          {gate.leave && !works ? does(`leave:${n}`, 'Leave as is', () => refresh($, { do: 'leave', gate: gate.title, root: project?.root })) : null}
        </Box>
        {(gate.lines ?? []).map((x, i) => (
          <Text key={`${n}:${i}`} dimColor wrap="truncate-end">{`   ${x}`}</Text>
        ))}
      </Box>
    )

    if (!open)
      return (
        <Box gap="sm" flexWrap="wrap">
          <Text dimColor>Watchdawg</Text>
          <Text>{works ? 'Watching while the agent works' : (project?.text ?? now.text)}</Text>
          {works ? null : project?.gates.filter((x) => x.brief).map((x) => <Text key={x.title} color={COLOR[x.state]}>{`${SIGN[x.state]} ${x.brief}`}</Text>)}
          {step ? press(step, 'go', true) : null}
          {toggle}
        </Box>
      )
    return (
      <Box flexDirection="column">
        <Box gap="sm" flexWrap="wrap">
          <Text dimColor>Watchdawg</Text>
          <Text>{works ? 'Watching while the agent works. This is how it was before' : (project?.about ?? now.text)}</Text>
          {now.projects.length > 1 ? does('next', `Next project (${place + 1} of ${now.projects.length})`, () => update($, at, () => now.projects[(place + 1) % now.projects.length]?.root ?? '')) : null}
          {toggle}
        </Box>
        {project?.gates.map(line)}
        {now.caught ? <Text dimColor>{now.caught}</Text> : null}
        <Box gap="sm" flexWrap="wrap">
          <Text dimColor>Look closely</Text>
          {LEVELS.map((x) => (
            <Button key={x} variant={x === now.level ? 'primary' : 'secondary'} label={x} onPress={() => refresh($, { do: x })} />
          ))}
          {now.more.map((x) => press(x, `more:${x.button}`))}
          {project ? does('copy', 'Copy', copy) : null}
          {project && !works ? does('fresh', 'Start fresh', () => refresh($, { do: 'fresh', root: project.root })) : null}
          {does('hide', 'Hide', async () => {
            if ((await refresh($, { do: 'hide' }))?.hidden) $.ui.toast(`/${SHOW} brings it back`)
          })}
        </Box>
      </Box>
    )
  })
}
