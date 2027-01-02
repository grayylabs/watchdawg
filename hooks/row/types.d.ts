/** What a button starts: a command of Watchdawg, or a request in our words. */
export type Step = { button?: string; prompt?: string; command?: string; args?: string }

/** One line of the checklist. */
export type Gate = Step & {
  title: string
  state: 'good' | 'bad' | 'open' | 'idle'
  brief: string
  text: string
  lines?: string[]
  leave?: string // the words on the button with which the user lets it be
}

/** One project in which something changed. `step` is the gate to go through next. */
export type Project = { root: string; name: string; text: string; about: string; report: string; gates: Gate[]; step: number | null }

/** All that the row shows, as row.py worked it out. */
export type Shown = { hidden?: false; level: string; text: string; caught: string; projects: Project[]; more: Step[] }
export type Board = Shown | { hidden: true }

declare module 'claude-code' {
  interface PluginState {
    watchdawg: { board: Board | null; isOpen: boolean; isWorking: boolean; at: string }
  }
}
