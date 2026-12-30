// The row above the prompt in Claude Code. It only draws: what it says is worked out by watch.py (next_steps), when a turn is over.
// It listens to no tool call and sends nothing anywhere. Switched off, it does nothing at all.

import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Row } from './types'

const row = atom({ plugin: 'watchdawg', key: 'row' } as const, null)

const tell = async ($: EngineInterface, name: 'Row' | 'Hide'): Promise<Row | null> => {
  const python = (await $.env.get('WINDIR')) ? 'python' : 'python3'
  const event = { hook_event_name: name, session_id: await $.session.id() }
  const { stdout } = await $.process.run([python, `${$.plugin.root}/skills/review/scripts/watch.py`], {
    stdin: JSON.stringify(event),
    timeoutMs: 5000,
  })
  const found = JSON.parse(stdout || 'null')
  if (typeof found?.systemMessage === 'string') $.ui.toast(found.systemMessage) // a fault of watch.py. It says so only once
  return found?.text && found.button && (found.prompt || found.command) ? found : null
}

export const register: Register = (on, options) => {
  if (options.row === false) return

  on('turn.start', async ($, e, next) => {
    if (!e.agentId) await update($, row, () => null)
    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    const done = await next(e)
    if (!e.agentId) {
      const found = e.reason === 'answer' ? await tell($, 'Row').catch(() => null) : null // no Python, or no answer within five seconds: then there is no row
      await update($, row, () => found)
    }
    return done
  })

  on('session.end', async ($, e, next) => {
    await update($, row, () => null)
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const now = await read($, row)
    // Not every app sends all that the types promise, and a fault in here would only make the row vanish. So it relies on nothing
    if (!now || e.props?.hasSurvey || e.props?.view?.agentId) return next(e)

    const { Box, Button, Text } = $.ui.resolve(e)
    const hide = async () => {
      await update($, row, () => null)
      await tell($, 'Hide').catch(() => null) // no Python, or no answer within five seconds: then it may come back once
    }
    const go = async () => {
      await update($, row, () => null)
      try {
        if (now.command) await $.command.run({ command: now.command, args: now.args ?? '' })
        else if (now.prompt) {
          const { drop } = await $.prompt.submit({ text: now.prompt, consent: `Pressed ${now.button}` })
          if (drop !== undefined) throw new Error(drop)
        }
      } catch (why) {
        await update($, row, (newer) => newer ?? now)
        $.ui.toast(`${now.button} could not start: ${why instanceof Error ? why.message : String(why)}`)
      }
    }
    return (
      <Box gap="sm">
        <Text dimColor>Watchdawg</Text>
        <Text>{now.text}</Text>
        <Button key="go" variant="primary" label={now.button} onPress={go} />
        {/* No role="dismiss": the desktop app sets such a row aside while a card of its own shows, as it often does when a turn ends */}
        <Button key="hide" label="Hide" onPress={hide} />
      </Box>
    )
  })
}
