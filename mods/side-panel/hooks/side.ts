// Pure helpers for side-panel: no `$`, so the tests call them directly.

import type { Task } from '../types'

const MAX_DONE_TASKS = 3
const ACTIVE = new Set(['pending', 'running', 'waiting'])

type AgentLike = { id: string; type: string; description: string; status: string; name?: string }
type InFlight = { id: string; type: string; description: string; command?: string }

export type AgentRow = { id: string; type: string; label: string; status: string }

/** Running agents first, then the most recent others. */
export function agentRows(list: readonly AgentLike[], max = 8): AgentRow[] {
  const rows = list.map(a => ({ id: a.id, type: a.type, label: a.name || a.description, status: a.status }))
  const active = rows.filter(r => ACTIVE.has(r.status))
  const rest = rows.filter(r => !ACTIVE.has(r.status)).reverse()
  return [...active, ...rest].slice(0, max)
}

/** A shell the Bash tool just put in the background. */
export function trackShell(list: readonly Task[], shell: { id: string; label: string }): Task[] {
  if (list.some(t => t.id === shell.id)) return [...list]
  return trim([...list, { ...shell, isRunning: true }])
}

/** At a turn's end: what is in flight runs, everything else we tracked is done. Subagents are listed apart. */
export function settleTasks(list: readonly Task[], inFlight: readonly InFlight[]): Task[] {
  const live = inFlight.filter(t => t.type !== 'subagent')
  const ids = new Set(live.map(t => t.id))
  const kept = list.map(t => ({ ...t, isRunning: ids.has(t.id) }))
  const added = live
    .filter(t => !list.some(k => k.id === t.id))
    .map(t => ({ id: t.id, label: t.description || t.command || t.type, isRunning: true }))
  return trim([...kept, ...added])
}

function trim(list: readonly Task[]): Task[] {
  const done = list.filter(t => !t.isRunning).slice(-MAX_DONE_TASKS)
  return list.filter(t => t.isRunning || done.includes(t))
}

/** A JavaScript string literal, for the scripts below (osascript -l JavaScript). */
export function jsText(s: string): string {
  return JSON.stringify(s)
}

/**
 * The start of every script below: Apple events sent to the Ghostty app with process id `pid`, the one this
 * session runs in. A script addressed by name (`tell application "Ghostty"`, even `Application(pid)` in
 * JavaScript) reaches whichever Ghostty macOS picks: a second one (a check run with `ghostty -e …`, left with
 * no window) answers with no terminals, so no panel opens and side.py lists no sessions. Only where the pid
 * is unknown (0) do they go by Ghostty's bundle id. claude/side.py starts its scripts with the same helpers.
 * The codes are Ghostty's own, from Ghostty.app/Contents/Resources/Ghostty.sdef.
 */
export function ghosttyJs(pid = 0): string {
  return [
    "ObjC.import('Foundation')",
    'const D = $.NSAppleEventDescriptor',
    'const code = s => [...s].reduce((n, c) => n * 256 + c.charCodeAt(0), 0)',
    `const TARGET = ${pid > 1 ? `D.descriptorWithProcessIdentifier(${pid})` : "D.descriptorWithBundleIdentifier('com.mitchellh.ghostty')"}`,
    'function obj(want, from, form, seld) {',
    '  const r = D.recordDescriptor',
    "  r.setDescriptorForKeyword(D.descriptorWithTypeCode(code(want)), code('want'))",
    "  r.setDescriptorForKeyword(from || D.nullDescriptor, code('from'))",
    "  r.setDescriptorForKeyword(D.descriptorWithEnumCode(code(form)), code('form'))",
    "  r.setDescriptorForKeyword(seld, code('seld'))",
    "  return r.coerceToDescriptorType(code('obj '))",
    '}',
    "const ALL = D.descriptorWithDescriptorTypeData(code('abso'), D.descriptorWithTypeCode(code('all ')).data)",
    "const every = (cls, from) => obj(cls, from, 'indx', ALL)",
    "const prop = (p, of) => obj('prop', of, 'prop', D.descriptorWithTypeCode(code(p)))",
    "const terminal = id => obj('Gtrm', null, 'ID  ', D.descriptorWithString(id))",
    'function send(event, direct, params) {',
    '  const ev = D.appleEventWithEventClassEventIDTargetDescriptorReturnIDTransactionID(',
    '    code(event.slice(0, 4)), code(event.slice(4)), TARGET, -1, 0)',
    "  if (direct) ev.setParamDescriptorForKeyword(direct, code('----'))",
    '  for (const k in params || {}) ev.setParamDescriptorForKeyword(params[k], code(k))',
    '  const reply = ev.sendEventWithOptionsTimeoutError(0x13, 5, Ref()) // wait for the reply, never interact',
    "  if (reply.isNil()) throw new Error('no reply')",
    "  const errn = reply.paramDescriptorForKeyword(code('errn'))",
    "  if (!errn.isNil() && errn.int32Value) throw new Error('Ghostty error ' + errn.int32Value)",
    "  return reply.paramDescriptorForKeyword(code('----'))",
    '}',
    'function value(d) {',
    "  if (d.isNil()) return ''",
    '  const t = d.descriptorType',
    "  if (t === code('list')) {",
    '    const out = []',
    '    for (let i = 1; i <= d.numberOfItems; i++) out.push(value(d.descriptorAtIndex(i)))',
    '    return out',
    '  }',
    "  if (t === code('true') || t === code('fals') || t === code('bool')) return d.booleanValue",
    "  if (t === code('type')) return '' // missing value",
    '  const s = d.stringValue',
    "  return s.isNil() ? '' : ObjC.unwrap(s)",
    '}',
    "const get = of => value(send('coregetd', of))",
  ].join('\n')
}

/**
 * This session's Claude Code process, the first of the caller's ancestors that has a tty (the
 * commands it runs have none), and the Ghostty app above it: prints the tty, the pid and Ghostty's
 * pid, `ttys003 81806 495`; without the last where no Ghostty is above it (tmux, another terminal).
 */
export const TTY_SH = [
  'p=$PPID; o=""',
  'for i in 1 2 3 4 5 6 7 8 9 10 11 12; do',
  '  case "$p" in ""|0|1) break;; esac',
  '  [ -n "$o" ] || { t=$(ps -o tty= -p "$p" | tr -d " "); case "$t" in ttys*) o="$t $p";; esac; }',
  '  [ -n "$o" ] && case "$(ps -o comm= -p "$p")" in */MacOS/ghostty) echo "$o $p"; exit 0;; esac',
  '  p=$(ps -o ppid= -p "$p" | tr -d " ")',
  'done',
  '[ -n "$o" ] && echo "$o" && exit 0',
  'exit 1',
].join('\n')

/** What TTY_SH printed, or null. */
export function parseOwner(text: string): { tty: string; pid: number; ghostty?: number } | null {
  const [tty = '', pid = '', ghostty = ''] = text.trim().split(/\s+/)
  if (!/^ttys\d+$/.test(tty) || !/^\d+$/.test(pid)) return null
  return /^\d+$/.test(ghostty) ? { tty, pid: Number(pid), ghostty: Number(ghostty) } : { tty, pid: Number(pid) }
}

/**
 * Finds the terminal of Ghostty `pid` drawn on `tty`, focused or not: titles it `marker` for a moment,
 * asks Ghostty which terminal has that title, then gives the terminal its title back. Prints the
 * terminal's id, or nothing.
 */
export function findOwnScript(pid: number | undefined, tty: string, marker: string): string {
  return [
    ghosttyJs(pid),
    'const sh = Application.currentApplication()',
    'sh.includeStandardAdditions = true',
    `const marker = ${jsText(marker)}`,
    "const quoted = s => \"'\" + s.split(\"'\").join(\"'\\\\''\") + \"'\"",
    `const title = s => sh.doShellScript("printf '\\\\033]2;%s\\\\007' " + quoted(s) + ${jsText(` > /dev/${tty}`)})`,
    "const terms = every('Gtrm', null)",
    "const allIds = get(prop('ID  ', terms))",
    "const allNames = get(prop('pnam', terms))",
    'title(marker)',
    'let myId = ""',
    'for (let i = 0; i < 6 && !myId; i++) {',
    "  const ids = get(prop('ID  ', terms))",
    "  const found = get(prop('pnam', terms)).map((n, at) => n === marker ? ids[at] : '').filter(Boolean)",
    '  if (found.length === 1) myId = found[0]',
    '  else delay(0.15)',
    '}',
    'const at = allIds.indexOf(myId)',
    'title(at >= 0 ? allNames[at] : "")',
    'myId',
  ].join('\n')
}

/** The focused terminal of Ghostty `pid`'s front window; osascript prints `id, working directory`. */
export function focusedScript(pid: number | undefined): string {
  return [
    ghosttyJs(pid),
    "const t = prop('GTfT', prop('GWsT', prop('GFWn', null)))",
    "get(prop('ID  ', t)) + ', ' + get(prop('Gwdr', t))",
  ].join('\n')
}

/** Splits terminal `termId` of Ghostty `pid` to the left running `command`, gives the keys back to it, returns the new id. */
export function splitScript(
  pid: number | undefined,
  termId: string,
  command: string,
  env: readonly string[],
  cwd: string,
): string {
  return [
    ghosttyJs(pid),
    'const cfg = D.recordDescriptor',
    `cfg.setDescriptorForKeyword(D.descriptorWithString(${jsText(command)}), code('GScC'))`,
    `cfg.setDescriptorForKeyword(D.descriptorWithString(${jsText(cwd)}), code('GScD'))`,
    'const env = D.listDescriptor',
    `const envs = ${JSON.stringify(env)}`,
    'envs.forEach((e, i) => env.insertDescriptorAtIndex(D.descriptorWithString(e), i + 1))',
    "cfg.setDescriptorForKeyword(env, code('GScE'))",
    // a split made here otherwise stays open, empty, after side.py exits
    "cfg.setDescriptorForKeyword(D.descriptorWithBoolean(false), code('GScW'))",
    `const t = terminal(${jsText(termId)})`,
    "const made = send('GhstSplt', t, { GSpd: D.descriptorWithEnumCode(code('GSlf')), GSpS: cfg })",
    "send('GhstFcus', t)",
    "get(prop('ID  ', made))",
  ].join('\n')
}

/** Whether the terminal at `wd` is the one this session runs in: where it started, or a folder above its cwd. */
export function isSessionTerminal(wd: string, root: string, cwd: string): boolean {
  const clean = (p: string) => p.replace(/\/+$/, '')
  const w = clean(wd)
  return w !== '' && (w === clean(root) || w === clean(cwd) || clean(cwd).startsWith(`${w}/`))
}

/** The command the split runs; `key` names the feed. `isFolded`: side.py starts folded, as narrow as Ghostty lets it. */
export function sideCommand(home: string, key: string, isFolded = false): string {
  return `python3 "${home}/.claude/side.py" ${key}${isFolded ? ' --folded' : ''}`
}
