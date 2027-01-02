// The row above the prompt in Claude Code. It only draws: what it says is worked out by row.py, at the start and after each turn.
// It listens to no tool call and sends nothing anywhere. Switched off, it does nothing at all.

import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, RenderChildren } from 'claude-code'

import type { Board, Gate, Step } from './types'

const board = atom({ plugin: 'watchdawg', key: 'board' } as const, null)
const isOpen = atom({ plugin: 'watchdawg', key: 'isOpen' } as const, false)
const isWorking = atom({ plugin: 'watchdawg', key: 'isWorking' } as const, false)
const at = atom({ plugin: 'watchdawg', key: 'at' } as const, '') // the project that the user chose to look at, by its folder

const SIDE = { sign: 2, title: 10 } as const // columns, so that the texts begin below each other. Behaviour is the longest title
const SHOW = 'watchdawg-row'
// assets/icon.svg with heavier lines: at this size its own ones are thinner than a pixel. A terminal draws no pictures, so there it's only the sunglasses
const LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024"><rect width="1024" height="1024" rx="224" fill="#3a3a3a"/><g transform="translate(512 512) scale(1.8) translate(-245 -240)" fill="#fff" stroke="#fff"><path fill="none" stroke-width="36" d="M245 146Q282 146 304 138L366 26Q400 96 404 196Q416 250 392 298L330 342L326 400Q312 452 245 454Q178 452 164 400L160 342L98 298Q74 250 86 196Q90 96 124 26L186 138Q208 146 245 146Z"/><path stroke-width="8" d="M264 212Q324 200 380 213Q387 262 358 288Q328 308 298 290Q270 268 264 212ZM226 212Q166 200 110 213Q103 262 132 288Q162 308 192 290Q220 268 226 212ZM208 356Q245 344 282 356Q280 382 245 398Q210 382 208 356Z"/><path stroke-width="24" d="M108 212H382"/></g></svg>'
const GLASSES = '⌐■-■'
const LEVELS = ['off', 'on', 'strict'] as const
const SIGN = { good: '✓', bad: '✗', open: '○', idle: '·' } as const
const COLOR = { good: 'success', bad: 'error', open: 'warning', idle: 'inactive' } as const

let isDrawn = false // then the row says what a message would say otherwise
let isKnown = false // what row.py heard last about that
let asked = 0 // questions so far. An answer to an earlier one than the last comes too late
let turns = 0 // counts beginnings and ends, so that what takes a while can tell whether another turn has begun
let level: unknown // the plugin's own setting `watch`. A hook gets it from Claude Code, a program that we start doesn't
let told: string | undefined // the fault that was said last, so that the same one isn't said after each turn
const LIMIT = 10 // seconds for one answer. The next prompt waits for it, and gives up after 15
const NO_ANSWER = `Watchdawg gave no answer within ${LIMIT} seconds, or could not start. It needs Python 3.9 or newer, and git`

/** Asks row.py for the state of things. `more`: how the turn ended, or which button of the row itself was pressed. */
const ask = async ($: EngineInterface, more: { ended?: string; do?: string; root?: string; gate?: string } = {}): Promise<{ now: Board | null; fault?: string }> => {
  isKnown = isDrawn
  const python = (await $.env.get('WINDIR')) ? 'python' : 'python3'
  const event = { hook_event_name: 'Row', session_id: await $.session.id(), cwd: await $.session.cwd(), drawn: isKnown, watch: level, ...more }
  const { stdout } = await $.process.run([python, '-E', `${$.plugin.root}/skills/review/scripts/watch.py`], {
    stdin: JSON.stringify(event),
    timeoutMs: LIMIT * 1000,
  })
  const found = JSON.parse(stdout || 'null')
  if (typeof found?.systemMessage === 'string') return { now: null, fault: found.systemMessage }
  return { now: found?.hidden || (typeof found?.text === 'string' && Array.isArray(found.projects)) ? found : null }
}

/** Without Python, or without an answer in time, there is no row: better none than one that isn't true any more. A press may have come through all the same, so then it asks once more how things are. */
const refresh = async ($: EngineInterface, more: Parameters<typeof ask>[1] = {}) => {
  const mine = ++asked
  let { now, fault = NO_ANSWER } = await ask($, more).catch(() => ({ now: null, fault: undefined })) // said in the next line
  if (!now && (more.do || fault !== told)) $.ui.toast(fault)
  if (!now && more.do && mine === asked) now = (await ask($).catch(() => ({ now: null }))).now // that it failed is said already
  told = now ? undefined : fault
  if (!now || now.hidden) isDrawn = false
  if (mine === asked) await update($, board, () => now)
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
  level = options.watch

  on('session.start', async ($, e, next) => {
    await $.command.register({ name: SHOW, description: "Shows or hides Watchdawg's row above the prompt" })
    const done = await next(e)
    void refresh($)
    return done
  })

  on('command.run', { command: SHOW }, async ($) => {
    const before = await read($, board)
    const hides = Boolean(before && !before.hidden)
    const now = await refresh($, { do: hides ? 'hide' : 'show' })
    if (!now || Boolean(now.hidden) !== hides) return { text: 'The row could not be changed. Try it once more' }
    return { text: hides ? `The row is hidden. /${SHOW} brings it back` : 'The row is back' }
  })

  on('turn.start', async ($, e, next) => {
    if (!e.agentId) {
      turns++
      await update($, isWorking, () => true)
      if (isDrawn !== isKnown) void refresh($) // it was asked for before anybody could see it. Else this turn ends with a message that says the same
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
    isDrawn = false // after /clear no session starts, so the next turn asks for the row
    await update($, board, () => null)
    await update($, isOpen, () => false)
    await update($, isWorking, () => false)
    await update($, at, () => '')
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const now = await read($, board)
    // Not every app sends all that the types promise, and a fault in here would only make the row vanish. So it relies on nothing
    const isMine = !e.props?.hasSurvey && !e.props?.view?.agentId
    isDrawn = Boolean(now && !now.hidden && isMine && !e.props?.isCollapsed) // folded away it is still there, but nobody sees it
    if (!now || now.hidden || !isMine) return next(e)

    const { Box, Button, Text } = $.ui.resolve(e)
    const Svg = e.surface === 'terminal' ? null : $.ui.resolve(e).Svg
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
    const does = (key: string, label: string, act: () => unknown) => <Button key={key} plain dimColor label={label} onPress={act} />
    const copy = async () => {
      const { isCopied } = await $.ui.copy({ text: project?.report ?? '', surface: e.surface })
      $.ui.toast(isCopied ? 'Copied, for your pull request' : 'This app took no copy')
    }
    const toggle = does('details', open ? 'Less ▼' : 'More ▲', async () => {
      await update($, at, () => '')
      await update($, isOpen, (x) => !x)
    })
    const isPhone = e.surface === 'mobile' // too narrow for the name beside the logo, and for the buttons beside a long text
    /** What is said on the left, and the buttons always at the same place on the right. A terminal counts in columns, every other app fills its width by itself. */
    const across = (said: RenderChildren[], buttons: RenderChildren[]) => (
      <Box columnGap="md" alignItems="center" justifyContent="flex-end" flexWrap={isPhone ? 'wrap' : 'nowrap'} width={e.surface === 'terminal' ? e.props?.bodyColumns : '100%'}>
        <Box flexGrow={1} flexShrink={1} alignItems="center" columnGap="md">{said}</Box>
        <Box flexShrink={0} columnGap="md">{buttons}</Box>
      </Box>
    )
    const name = (
      <Box columnGap="sm" alignItems="center" flexShrink={0}>
        {Svg ? <Svg source={LOGO} alt={isPhone ? 'Watchdawg' : ' '} width={20} height={20} /> : <Text>{GLASSES}</Text>}
        {isPhone ? null : <Text bold>Watchdawg</Text>}
      </Box>
    )
    const line = (gate: Gate, n: number) => (
      <Box key={gate.title} flexDirection="column">
        {across(
          [
            <Box>
              <Box width={SIDE.sign} flexShrink={0}><Text color={COLOR[gate.state]}>{SIGN[gate.state]}</Text></Box>
              <Box width={SIDE.title} flexShrink={0}><Text bold>{gate.title}</Text></Box>
              <Box flexShrink={1}><Text dimColor={gate.state === 'idle'}>{gate.text}</Text></Box>
            </Box>,
          ],
          [
            gate.state === 'good' ? null : press(gate, `do:${n}`, n === project?.step),
            gate.leave && !works ? does(`leave:${n}`, gate.leave, () => refresh($, { do: 'leave', gate: gate.title, root: project?.root })) : null,
          ],
        )}
        {(gate.lines ?? []).map((x, i) => (
          <Box key={`${n}:${i}`} paddingLeft={SIDE.sign + SIDE.title}><Text dimColor wrap="truncate-end">{x}</Text></Box>
        ))}
      </Box>
    )
    /** Only what is wrong speaks up. The rest is there for whoever looks. */
    const chip = (gate: Gate) =>
      gate.state === 'bad' ? (
        <Text key={gate.title} color="error">{`${SIGN.bad} ${gate.brief}`}</Text>
      ) : (
        <Text key={gate.title}><Text color={COLOR[gate.state]}>{SIGN[gate.state]}</Text><Text dimColor>{` ${gate.brief}`}</Text></Text>
      )

    if (!open)
      return across(
        [
          name,
          <Box flexShrink={1} flexWrap="wrap" columnGap="md">
            <Text>{works ? 'Watching while the agent works' : (project?.text ?? now.text)}</Text>
            {works ? null : (project?.gates ?? []).filter((x) => x.brief).map(chip)}
          </Box>,
        ],
        [step ? press(step, 'go', true) : null, toggle],
      )
    return (
      <Box flexDirection="column">
        {across(
          [name, <Text>{works ? 'Watching while the agent works. This is how it was before' : (project?.about ?? now.text)}</Text>],
          [now.projects.length > 1 ? does('next', `Next project (${place + 1} of ${now.projects.length})`, () => update($, at, () => now.projects[(place + 1) % now.projects.length]?.root ?? '')) : null, toggle],
        )}
        {project?.gates.map(line)}
        {now.caught ? <Text dimColor>{now.caught}</Text> : null}
        {across(
          [
            <Text dimColor>Look closely</Text>,
            <Box columnGap="sm">
              {LEVELS.map((x) => (x === now.level ? <Button key={x} variant="primary" label={x} onPress={() => refresh($, { do: x })} /> : does(x, x, () => refresh($, { do: x }))))}
            </Box>,
          ],
          [
            now.more.map((x) => press(x, `more:${x.button}`)),
            project ? does('copy', 'Copy', copy) : null,
            project && !works ? does('fresh', 'Start fresh', () => refresh($, { do: 'fresh', root: project.root })) : null,
            does('hide', 'Hide', async () => {
              if ((await refresh($, { do: 'hide' }))?.hidden) $.ui.toast(`/${SHOW} brings it back`)
            }),
          ],
        )}
      </Box>
    )
  })
}
