/** What the row says, as watch.py worked it out: its button starts a command, or sends a prompt. */
export type Row = { text: string; button: string; prompt?: string; command?: string; args?: string }

declare module 'claude-code' {
  interface PluginState {
    watchdawg: { row: Row | null }
  }
}
