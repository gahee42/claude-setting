// side-panel
// A tall column of this session's info LEFT of Claude Code, top to bottom: title, session id,
// artifacts, PRs, agents, background shells. Claude Code docks a mod's pane on the right only, so
// the column is a terminal split. In Ghostty it opens by itself as a session starts (autoOpen),
// folded in a terminal narrower than WIDE_COLUMNS, or with /side: a script (JavaScript for Automation)
// splits this session's terminal, found by its tty, and hands the keys back to Claude Code. Its Apple
// events go to the Ghostty this session runs in, by its pid, so another Ghostty running beside it can't
// answer instead. Elsewhere /side copies the command to paste into a split.
// The split runs ~/.claude/side.py (claude/side.py in this repo), which reads the feed this
// mod writes every two seconds, ~/.claude/side/<key>.json, and touches <key>.alive while it
// runs. The feed names the terminal the panel split from, so side.py can tell this session in
// its list of Ghostty's sessions. /side again, or the session's end, closes it; the feed names this Claude Code process too,
// so the panel also closes when the process is gone without an end (killed, crashed).
// While this session waits on the person (a permission prompt, a question), the mod writes
// ~/.claude/side/waiting/<pid>.json naming its Ghostty terminal, and removes it once the wait ends,
// so every open panel can mark this session apart from one that is only idle.
// A turn that ends with background work in flight (a shell, a monitor, a workflow, a background agent)
// leaves the session idle, its title ✳ as one that is done; the mod then writes
// ~/.claude/side/background/<pid>.json naming its Ghostty terminal, until a turn ends with none,
// so every open panel draws this session working, not asleep.
// The panel draws what the status line shows (statusline.py keeps it for side.py), so while the panel
// runs, folded or not (<key>.alive is fresh), the status line under the prompt is hidden
// (hideStatusLine); closed or gone, the status line is back.

import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, SessionState } from 'claude-code'

import type { Open } from '../types'
import {
  agentRows,
  findOwnScript,
  focusedScript,
  isSessionTerminal,
  parseOwner,
  settleTasks,
  sideCommand,
  splitScript,
  trackShell,
  TTY_SH,
} from './side'

const FEED_MS = 2_000
const GONE_MS = 15_000 // side.py's heartbeat stopped this long ago: the split was closed by hand
const WAIT_MS = 5 * 60_000 // a pasted command that never started
const AUTO_DELAY_MS = 1_500 // let Claude Code draw its first frame before the terminal narrows
const WIDE_COLUMNS = 110 // opened by itself narrower than this, it starts folded: 34 columns would leave Claude Code under 76
const SHOWN_MS = 5_000 // side.py's heartbeat (every second) is this fresh: the panel is on screen

// Change a tag when that value's fields change: a reload declines what an earlier version stored.
// An optional field added keeps the tag, so a reload keeps an open panel.
const open = atom({ plugin: 'side-panel', key: 'open' } as const, null, { shape: 'open-1' })
const tasks = atom({ plugin: 'side-panel', key: 'tasks' } as const, [], { shape: 'tasks-1' })
// The person closed it (/side, or by hand): a reload or /clear doesn't open it again; /side does.
const dismissed = atom({ plugin: 'side-panel', key: 'dismissed' } as const, false)
// Background work in flight at the last turn's end: kept, so a reload goes on drawing the session working.
const inFlight = atom({ plugin: 'side-panel', key: 'inFlight' } as const, 0)
// The panel is on screen, folded or not: the status line under the prompt steps aside.
const panelShowing = atom({ plugin: 'side-panel', key: 'panelShowing' } as const, false)

type Extra = { ended?: true; closed?: true }

// /clear ends the session and starts the next without a session.start; the panel follows it.
let carried: Open | null = null
// This session's Claude Code process and the Ghostty it runs in, looked up once per load.
let owner: { tty: string; pid: number; ghostty?: number } | null = null
// This session's Ghostty terminal, once a lookup found it: kept, since each lookup flashes the title.
let ownTermId = ''
// The last session.state this load heard; before any, $.session.info() says.
let heard: SessionState | undefined
// A person's session. A `claude -p` run from inside one finds that session's tty and pid as its own,
// so it would mark or split the wrong session; only an interactive one writes the waiting file or opens a panel.
let isInteractive = false
// The waiting and background files' writes and removals, one after another, so the last state wins.
let markSync: Promise<void> = Promise.resolve()
// The feed's writes and the open panel's changes, one after another: a write every FEED_MS that was under way
// can't land after /side or the session's end wrote `closed` or `ended`, which the panel would then miss.
let feedSync: Promise<unknown> = Promise.resolve()
// A feed write is queued or under way: the next FEED_MS adds none behind it.
let isTicking = false

export const register: Register = (on, options) => {
  const autoOpen = options.autoOpen !== false
  const hideStatusLine = options.hideStatusLine !== false

  on('ui.render', { component: 'StatusLine' }, async ($, e, next) => {
    if (!hideStatusLine || e.props.isManaged || !(await read($, panelShowing))) return next(e)
    const { Box } = $.ui.resolve(e)
    return <Box />
  })

  on('session.start', async ($, e, next) => {
    const started = await next(e)
    await $.command.register({ name: 'side', description: '왼쪽에 세로로 긴 세션 패널을 열거나 닫는다' })
    $.clock.every(FEED_MS, () => {
      if (isTicking) return
      isTicking = true
      void inTurn(() =>
        tick($).finally(() => {
          isTicking = false
        }),
      )
    })
    if (autoOpen && e.isInteractive && e.surface === 'terminal') {
      $.clock.after(AUTO_DELAY_MS, () => {
        void openByItself($)
      })
    }
    isInteractive = e.isInteractive
    void syncMarks($) // a reload: a file left from before it goes, or stays while the wait or the work does
    return started
  })

  on('session.state', async ($, e, next) => {
    const told = await next(e)
    heard = e
    await syncMarks($)
    return told
  })

  on('command.run', { command: 'side' }, async ($, e) => {
    const home = await $.env.get('HOME')
    if (!home) return { text: 'HOME 을 몰라서 패널을 열 수 없어요.' }

    if (await inTurn(() => closePanel($, home))) return { text: '세션 패널을 닫았어요. /side 로 다시 열어요.' }
    // A headless run has no terminal of its own: the tty lookup finds the session that started it and
    // would split that one, and the run ends without the feed's end written, so the split waits out QUIET.
    if (!isInteractive) return { text: 'claude -p 실행에는 자기 터미널 창이 없어서 패널을 열지 않아요. 대화형 세션에서 /side 를 쓰세요.' }
    await update($, dismissed, () => false)

    const opened = await openPanel($, home, { isPerson: e.origin.kind === 'composer', foldBelow: 0, canCopy: true })
    if (!opened) return { text: '패널을 열지 못했어요.' }
    if (opened.termId) return { text: '왼쪽에 세션 패널을 열었어요. /side 로 닫아요.' }
    const command = sideCommand(home, opened.key)
    const copied = await $.ui.copy({ text: command })
    const how = '터미널을 왼쪽으로 나눈 창에서 실행하세요'
    return { text: copied.isCopied ? `패널 명령을 복사했어요. ${how}:\n${command}` : `${how}:\n${command}` }
  })

  on('session.end', async ($, e, next) => {
    await inTurn(() => endPanel($, e.reason === 'clear'))
    await update($, inFlight, () => 0) // the conversation is over: what it left running wakes no one here
    await syncMarks($)
    return next(e)
  })

  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const ran = await next(e)
    const out = 'result' in ran && !ran.isError ? (ran.result as { backgroundTaskId?: string }) : undefined
    if (out?.backgroundTaskId) {
      const shell = { id: out.backgroundTaskId, label: e.description || e.command || 'shell' }
      await update($, tasks, list => trackShell(list, shell))
    }
    return ran
  })

  on('classic.Stop', async ($, e, next) => {
    const live = e.background_tasks ?? []
    await update($, tasks, list => settleTasks(list, live))
    await update($, inFlight, () => live.length)
    void syncMarks($) // not waited on: the turn's end needn't wait on a terminal lookup; the idle after it does
    return next(e)
  })
}

/** Runs `step` once the feed's earlier writes and changes are done; resolves with what it gives. */
function inTurn<T>(step: () => Promise<T>): Promise<T> {
  const run = feedSync.then(step)
  feedSync = run.catch(() => undefined)
  return run
}

/** Closes the open panel, if there is one (true): its feed says so, and a reload leaves it closed. */
async function closePanel($: EngineInterface, home: string): Promise<boolean> {
  const current = await read($, open)
  if (!current) return false
  await writeFeed($, home, current, { closed: true })
  await update($, open, () => null)
  await update($, dismissed, () => true)
  await markShowing($, false)
  return true
}

/** As the session ends: a /clear carries the panel to the next session; any other end tells it to close. */
async function endPanel($: EngineInterface, isClear: boolean): Promise<void> {
  const current = await read($, open)
  if (!current) return
  if (isClear) {
    carried = current
    return
  }
  const home = await $.env.get('HOME')
  if (home) await writeFeed($, home, current, { ended: true })
  await update($, open, () => null)
  await markShowing($, false)
}

async function tick($: EngineInterface): Promise<void> {
  let current = await read($, open)
  if (!current && carried) {
    current = carried
    carried = null
    const restored = current
    await update($, open, () => restored)
  }
  if (!current) return markShowing($, false)
  const home = await $.env.get('HOME')
  if (!home) return

  const now = await $.clock.now()
  const alive = `${home}/.claude/side/${current.key}.alive`
  const seen = (await $.fs.exists(alive)) ? (await $.fs.stat(alive)).mtimeMs : 0
  if ((seen && now - seen > GONE_MS) || (!seen && now - current.openedAt > WAIT_MS)) {
    await update($, open, () => null)
    if (seen) await update($, dismissed, () => true)
    return markShowing($, false)
  }
  await markShowing($, now - seen <= SHOWN_MS)
  await writeFeed($, home, current)
}

/** Whether the panel is on screen in place of the status line; the status line redraws only on a change. */
async function markShowing($: EngineInterface, isShowing: boolean): Promise<void> {
  if ((await read($, panelShowing)) !== isShowing) await update($, panelShowing, () => isShowing)
}

async function writeFeed($: EngineInterface, home: string, current: Open, extra: Extra = {}): Promise<void> {
  const { transcriptPath } = await $.session.info()
  const feed = {
    key: current.key,
    sessionId: await $.session.id(),
    transcript: transcriptPath,
    termId: current.termId,
    sessionTermId: current.sessionTermId,
    pid: (await claudeProcess($))?.pid,
    at: await $.clock.now(),
    agents: agentRows(await $.agent.list()),
    tasks: await read($, tasks),
    ...extra,
  }
  await $.fs.write(`${home}/.claude/side/${current.key}.json`, JSON.stringify(feed))
}

/** Queues bringing the waiting and background files in line with the session; resolves once they are. */
function syncMarks($: EngineInterface): Promise<void> {
  markSync = markSync
    .then(() => writeWaiting($))
    .catch(() => undefined)
    .then(() => writeBackground($))
    .catch(() => undefined)
  return markSync
}

/**
 * While the session waits on the person, ~/.claude/side/waiting/<pid>.json names its Ghostty
 * terminal; otherwise there is none. Ghostty only: side.py finds sessions by their terminal.
 */
async function writeWaiting($: EngineInterface): Promise<void> {
  const at = await markPath($, 'waiting')
  if (!at) return
  const state = heard ?? (await $.session.info()).state
  if (state?.status !== 'waiting') return unmark($, at.path)
  const termId = await sessionTerminal($)
  if (!termId) return
  const mark = { termId, pid: at.pid, waitingFor: state.waitingFor ?? '', at: await $.clock.now() }
  await $.fs.write(at.path, JSON.stringify(mark))
}

/**
 * While the last turn ended with background work in flight, ~/.claude/side/background/<pid>.json
 * names this session's Ghostty terminal and how much runs; otherwise there is none.
 */
async function writeBackground($: EngineInterface): Promise<void> {
  const at = await markPath($, 'background')
  if (!at) return
  const running = await read($, inFlight)
  if (!running) return unmark($, at.path)
  const termId = await sessionTerminal($)
  if (!termId) return
  await $.fs.write(at.path, JSON.stringify({ termId, pid: at.pid, running, at: await $.clock.now() }))
}

/**
 * Where this session's mark of `kind` goes, ~/.claude/side/<kind>/<pid>.json; null where none is kept:
 * a headless run, which would find the session that started it, and outside Ghostty, as side.py finds
 * sessions by their terminal.
 */
async function markPath($: EngineInterface, kind: 'waiting' | 'background'): Promise<{ path: string; pid: number } | null> {
  if (!isInteractive || (await $.env.get('TERM_PROGRAM')) !== 'ghostty') return null
  const home = await $.env.get('HOME')
  const pid = (await claudeProcess($))?.pid
  return home && pid ? { path: `${home}/.claude/side/${kind}/${pid}.json`, pid } : null
}

async function unmark($: EngineInterface, path: string): Promise<void> {
  if (await $.fs.exists(path)) await $.fs.remove(path)
}

/** This session's Ghostty terminal: the one the panel split, else the one a lookup found; '' for none. */
async function sessionTerminal($: EngineInterface): Promise<string> {
  return (await read($, open))?.sessionTermId || ownTermId || (await ownTerminal($))?.termId || ''
}

/** As a session starts, in Ghostty, and not closed by the person earlier; folded in a narrow terminal. */
async function openByItself($: EngineInterface): Promise<void> {
  if ((await read($, open)) || (await read($, dismissed))) return
  if ((await $.env.get('TERM_PROGRAM')) !== 'ghostty') return
  const home = await $.env.get('HOME')
  if (!home) return
  await openPanel($, home, { isPerson: false, foldBelow: WIDE_COLUMNS, canCopy: false })
}

/**
 * In Ghostty, splits this session's terminal to the left running side.py, and starts its feed.
 * side.py starts folded where this session's terminal is narrower than `foldBelow` columns.
 * Where no split can be made: with `canCopy` the feed starts for a command the caller copies
 * (`termId` ''), else nothing happens (null).
 */
async function openPanel(
  $: EngineInterface,
  home: string,
  how: { isPerson: boolean; foldBelow: number; canCopy: boolean },
): Promise<Open | null> {
  let target = ''
  let isFolded = false
  if ((await $.env.get('TERM_PROGRAM')) === 'ghostty') {
    const own = await ownTerminal($)
    if (own) {
      target = own.termId
      isFolded = own.columns < how.foldBelow
    } else if (how.isPerson) {
      // Typed here, the focused terminal is this session's when it stands in the session's folder.
      target = await focusedTerminal($)
    }
  }
  if (!target && !how.canCopy) return null

  const opened: Open = { key: crypto.randomUUID(), termId: '', openedAt: await $.clock.now() }
  await update($, open, () => opened)
  await writeFeed($, home, opened)
  if (!target) return opened

  const path = (await $.env.get('PATH')) ?? '/usr/bin:/bin'
  const ghostty = (await claudeProcess($))?.ghostty
  const script = splitScript(ghostty, target, sideCommand(home, opened.key, isFolded), [`PATH=${path}`], home)
  const made = (await osascript($, script, 10_000)).trim()
  if (!made) return opened
  const placed = { ...opened, termId: made, sessionTermId: target }
  await update($, open, () => placed)
  await writeFeed($, home, placed)
  return placed
}

/** The Claude Code process this session runs in: its tty and pid, and the pid of the Ghostty above it. */
async function claudeProcess($: EngineInterface): Promise<{ tty: string; pid: number; ghostty?: number } | null> {
  owner ??= parseOwner(await output($, ['/bin/sh', '-c', TTY_SH]))
  return owner
}

/** This session's Ghostty terminal, found by the tty Claude Code draws on, and its width. */
async function ownTerminal($: EngineInterface): Promise<{ termId: string; columns: number } | null> {
  const own = await claudeProcess($)
  if (!own) return null
  const size = (await output($, ['stty', '-f', `/dev/${own.tty}`, 'size'])).trim().split(/\s+/)
  const script = findOwnScript(own.ghostty, own.tty, `claude-side-${crypto.randomUUID()}`)
  const termId = (await osascript($, script, 10_000)).trim()
  if (termId) ownTermId = termId
  return termId ? { termId, columns: Number(size[1] ?? 0) } : null
}

/** The focused Ghostty terminal when it stands in this session's folder; else ''. */
async function focusedTerminal($: EngineInterface): Promise<string> {
  const line = (await osascript($, focusedScript((await claudeProcess($))?.ghostty), 5_000)).trim()
  const at = line.indexOf(', ')
  if (at <= 0) return ''
  const isOurs = isSessionTerminal(line.slice(at + 2), await $.session.root(), await $.session.cwd())
  return isOurs ? line.slice(0, at) : ''
}

/** Runs a JavaScript for Automation script: it can send Apple events to one Ghostty by its pid, which AppleScript can't. */
async function osascript($: EngineInterface, script: string, timeoutMs: number): Promise<string> {
  return output($, ['osascript', '-l', 'JavaScript', '-e', script], timeoutMs)
}

/** A command's stdout, or '' when it fails or can't start. */
async function output($: EngineInterface, argv: readonly string[], timeoutMs = 5_000): Promise<string> {
  const ran = await $.process.run(argv, { timeoutMs }).catch(() => null)
  return ran && ran.exitCode === 0 ? ran.stdout : ''
}
