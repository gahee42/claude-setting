import type { AgentInfo, On } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import {
  findOwnScript,
  focusedScript,
  ghosttyJs,
  isSessionTerminal,
  jsText,
  parseOwner,
  settleTasks,
  sideCommand,
  splitScript,
  trackShell,
} from '../hooks/side'

const ID = 'dc54fc3b-0272-4cba-b9cc-d71a00a62d46'

const RUN_SIDE = {
  command: 'side',
  args: '',
  origin: { kind: 'composer' },
  presentation: { isFullscreen: true, columns: 140 },
} as const

const START = { cwd: '/work', surface: 'terminal', isInteractive: true } as const

type Machine = {
  env?: Record<string, string>
  tty?: string // the tty the lookup finds, beside Claude Code's pid 4242; '' fails it
  ghostty?: string // the pid of the Ghostty app above Claude Code, '777' by default; '' where none is (tmux)
  columns?: number
  own?: string // the terminal the title marker finds
  focused?: string // `id, working directory` of Ghostty's focused terminal
  made?: string // the split's new terminal id
}

/** The engine and the machine beneath: a session in /work, HOME=/Users/me; what was run, written, copied. */
function world(on: On, m: Machine) {
  const files: Record<string, string> = {}
  const splits: string[] = []
  const copied: string[] = []
  const lookups: string[] = [] // each title-marker lookup of this session's terminal
  const scripts: string[] = [] // every script handed to osascript
  const mtimes: Record<string, number> = {}
  const clock = mock.clock(on, { now: 1_000_000 })
  mock.env(on, { HOME: '/Users/me', PATH: '/opt/homebrew/bin:/usr/bin', TERM_PROGRAM: 'ghostty', ...m.env })
  on('session.id', () => ({ value: ID }))
  on('session.info', () => ({ value: { transcriptPath: '/t.jsonl' } }))
  on('session.root', () => ({ value: '/work' }))
  on('session.cwd', () => ({ value: '/work/.claude/worktrees/a' }))
  let stall: Promise<void> | null = null // the next agent list waits on this
  on('agent.list', async () => {
    const held = stall
    stall = null
    if (held) await held
    return { value: [] as AgentInfo[] }
  })
  on('command.register', () => ({ value: { command: 'side' } }))
  on('fs.write', (_, e) => {
    files[e.path] = e.text
    mtimes[e.path] = clock.now()
    return { value: undefined }
  })
  on('fs.exists', (_, e) => ({ value: e.path in files }))
  on('fs.stat', (_, e) => ({ value: { kind: 'file', size: (files[e.path] ?? '').length, mtimeMs: mtimes[e.path] ?? 0, isLink: false, resolve: false } }))
  on('fs.read', (_, e) => ({ value: files[e.path] ?? '' }))
  on('fs.remove', (_, e) => {
    delete files[e.path]
    return { value: undefined }
  })
  on('process.run', (_, e) => {
    const cmd = e.argv[0] ?? ''
    const arg = e.argv.at(-1) ?? ''
    if (cmd === 'osascript') scripts.push(arg)
    let out: string | null = null
    if (cmd === '/bin/sh') out = m.tty === '' ? '' : `${m.tty ?? 'ttys003'} 4242 ${m.ghostty ?? '777'}`.trim()
    else if (cmd === 'stty') out = `61 ${m.columns ?? 140}`
    else if (arg.includes('title(marker)')) {
      lookups.push(arg)
      out = m.own ?? 'T1'
    }
    else if (arg.includes("prop('GTfT'")) out = m.focused ?? ''
    else if (arg.includes("send('GhstSplt'")) {
      splits.push(arg)
      out = m.made ?? 'NEW'
    }
    const ok = out !== null && out !== ''
    return { value: { exitCode: ok ? 0 : 1, stdout: ok ? `${out}\n` : '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('ui.copy', (_, e) => {
    copied.push(e.text)
    return { value: { isCopied: true } }
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.state', (_, e) => ({ status: e.status }))
  on('session.end', (_, e) => ({ sessionId: e.sessionId }))
  on('classic.Stop', () => ({})) // no settings hook beneath: the turn ends as it would
  // The engine's own status line beneath the mod: the command's text.
  on('ui.render', { component: 'StatusLine' }, ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>{e.props.text ?? ''}</Text>
  })
  /** side.py's heartbeat for the panel `key`, folded or not: the empty file touched now. */
  const beat = (key: string) => {
    files[`/Users/me/.claude/side/${key}.alive`] = ''
    mtimes[`/Users/me/.claude/side/${key}.alive`] = clock.now()
  }
  /** Holds the next feed write mid-way, at its agent list, until the function it returns is called. */
  const holdNextFeed = () => {
    let release = () => {}
    stall = new Promise<void>(resolve => {
      release = resolve
    })
    return release
  }
  return { files, splits, copied, clock, lookups, scripts, beat, holdNextFeed }
}

const STATUS_LINE = {
  plugin: 'side-panel',
  component: 'StatusLine',
  requestId: 'status',
  surface: 'terminal',
  props: { text: 'Opus 5.5  ctx 16%', isManaged: false, isWorking: false, maxRows: 5, columns: 100 },
} as const

/** The status line under the prompt as drawn now: its text, or '' where the mod hid it. */
async function statusLine($: Engine, isManaged = false): Promise<string> {
  const ui = await $.ui.mount({ ...STATUS_LINE, props: { ...STATUS_LINE.props, isManaged } })
  const text = (await ui.find({ type: 'Text', text: /ctx/ }))?.text ?? ''
  await ui.unmount()
  return text
}

const lastFeed = (files: Record<string, string>) => JSON.parse(Object.values(files).at(-1) ?? '{}') as Record<string, unknown>

const WAITING = '/Users/me/.claude/side/waiting/4242.json'
const PROMPT = { status: 'waiting', waitingFor: 'permission prompt' } as const
const BACKGROUND = '/Users/me/.claude/side/background/4242.json'
const SHELL = { id: 'b1', type: 'shell', status: 'running', description: 'CI 기다리기', command: 'gh pr checks --watch' }
const AGENT = { id: 'a1', type: 'subagent', status: 'running', description: '찾기', agent_type: 'Explore' }

/** A turn's end as a session has it: the Stop with what is still in flight, then the session going idle. */
async function endTurn($: Engine, inFlight: NonNullable<Parameters<Engine['classic']['Stop']>[0]['background_tasks']>) {
  await $.classic.Stop({ stop_hook_active: false, background_tasks: inFlight })
  await $.session.state({ status: 'idle' })
}

test('script text is quoted; the split goes left, waits for nothing and gives the keys back', () => {
  expect(jsText('a "b" \\c')).toBe('"a \\"b\\" \\\\c"')
  const script = splitScript(495, 'T1', 'python3 "/Users/me/.claude/side.py" k', ['PATH=/bin'], '/Users/me')
  expect(script).toContain('const TARGET = D.descriptorWithProcessIdentifier(495)\n')
  expect(script).toContain('const t = terminal("T1")')
  expect(script).toContain("send('GhstSplt', t, { GSpd: D.descriptorWithEnumCode(code('GSlf')), GSpS: cfg })")
  expect(script).toContain(`cfg.setDescriptorForKeyword(D.descriptorWithString("python3 \\"/Users/me/.claude/side.py\\" k"), code('GScC'))`)
  expect(script).toContain(`cfg.setDescriptorForKeyword(D.descriptorWithString("/Users/me"), code('GScD'))`)
  expect(script).toContain('const envs = ["PATH=/bin"]')
  expect(script).toContain("cfg.setDescriptorForKeyword(D.descriptorWithBoolean(false), code('GScW'))")
  expect(script).toContain("send('GhstFcus', t)")
  expect(sideCommand('/Users/me', 'k')).toBe('python3 "/Users/me/.claude/side.py" k')
  expect(sideCommand('/Users/me', 'k', true)).toBe('python3 "/Users/me/.claude/side.py" k --folded')
})

test("the terminal finder titles this session's tty, asks Ghostty for that title, and puts the title back", () => {
  const script = findOwnScript(495, 'ttys003', 'claude-side-x')
  expect(script).toContain('const TARGET = D.descriptorWithProcessIdentifier(495)\n')
  expect(script).toContain('const marker = "claude-side-x"')
  expect(script).toContain(`sh.doShellScript("printf '\\\\033]2;%s\\\\007' " + quoted(s) + " > /dev/ttys003")`)
  expect(script).toContain("get(prop('pnam', terms)).map((n, at) => n === marker ? ids[at] : '')")
  expect(script).toContain('title(marker)')
  expect(script).toContain('title(at >= 0 ? allNames[at] : "")')
})

test("scripts send their Apple events to the Ghostty given by its pid, by its bundle id only where none is known", () => {
  const BY_PID = 'const TARGET = D.descriptorWithProcessIdentifier(495)\n'
  const BY_BUNDLE = "const TARGET = D.descriptorWithBundleIdentifier('com.mitchellh.ghostty')\n"
  expect(ghosttyJs(495)).toContain(BY_PID)
  expect(ghosttyJs(undefined)).toContain(BY_BUNDLE)
  expect(ghosttyJs(1)).toContain(BY_BUNDLE)
  expect(focusedScript(495)).toContain(BY_PID)
  expect(focusedScript(495)).toContain("prop('GTfT', prop('GWsT', prop('GFWn', null)))")
  for (const script of [ghosttyJs(495), focusedScript(495), findOwnScript(495, 'ttys003', 'm'), splitScript(495, 'T', 'c', [], '/')]) {
    expect(script).not.toContain('tell application')
    expect(script).not.toMatch(/Application\("Ghostty"\)|Application\(\d/) // macOS would pick which Ghostty answers
    expect(script).not.toMatch(/\n[[(]/) // a line opening with [ or ( would join the one above it
  }
})

test('the process lookup gives a tty, a pid and the Ghostty above them, or nothing', () => {
  expect(parseOwner('ttys003 81806 495\n')).toEqual({ tty: 'ttys003', pid: 81806, ghostty: 495 })
  expect(parseOwner('ttys003 81806\n')).toEqual({ tty: 'ttys003', pid: 81806 })
  expect(parseOwner('ttys003')).toBe(null)
  expect(parseOwner('?? 81806')).toBe(null)
  expect(parseOwner('')).toBe(null)
})

test('the focused terminal is this session only where it started, or above its worktree', () => {
  expect(isSessionTerminal('/work', '/work', '/work')).toBe(true)
  expect(isSessionTerminal('/work/', '/elsewhere', '/work/.claude/worktrees/a')).toBe(true)
  expect(isSessionTerminal('/other', '/work', '/work')).toBe(false)
  expect(isSessionTerminal('/wo', '/work', '/work/x')).toBe(false)
  expect(isSessionTerminal('', '/work', '/work')).toBe(false)
})

test('shells run until they leave the in-flight list; subagents stay out', () => {
  let list = trackShell([], { id: 'b1', label: 'yarn test' })
  list = settleTasks(list, [
    { id: 'm1', type: 'monitor', description: 'CI 지켜보기' },
    { id: 's1', type: 'subagent', description: '찾기' },
  ])
  expect(list).toEqual([
    { id: 'b1', label: 'yarn test', isRunning: false },
    { id: 'm1', label: 'CI 지켜보기', isRunning: true },
  ])
})

test('in Ghostty the panel opens by itself as the session starts, left of its own terminal', async ($, on) => {
  const { files, splits, copied, clock } = world(on, {})
  await $.session.start(START)
  expect(splits).toEqual([])

  await clock.advance(1_500)
  expect(splits.length).toBe(1)
  expect(splits[0]).toContain('const t = terminal("T1")')
  expect(splits[0]).toContain('"PATH=/opt/homebrew/bin:/usr/bin"')
  expect(splits[0]).not.toContain('--folded') // 140 columns: full width
  expect(copied).toEqual([])
  // the pid lets side.py close the panel when Claude Code is gone without a session.end
  expect(lastFeed(files)).toMatchObject({ sessionId: ID, transcript: '/t.jsonl', termId: 'NEW', pid: 4242, agents: [], tasks: [] })
  // the terminal it split, so side.py can put this session first in its list of sessions
  expect(lastFeed(files)).toMatchObject({ sessionTermId: 'T1' })
})

test('every script talks to the Ghostty this session runs in, by its pid: another Ghostty beside it never answers', async ($, on) => {
  const { scripts, splits, clock } = world(on, { ghostty: '495' })
  await $.session.start(START)
  await clock.advance(1_500)
  expect(splits.length).toBe(1)
  expect(scripts.length).toBe(2) // the terminal finder, the split
  for (const script of scripts) expect(script).toContain('const TARGET = D.descriptorWithProcessIdentifier(495)\n')
})

test('with no Ghostty above Claude Code, the scripts go by Ghostty\'s bundle id', async ($, on) => {
  const { scripts, splits, clock } = world(on, { ghostty: '' })
  await $.session.start(START)
  await clock.advance(1_500)
  expect(splits.length).toBe(1)
  expect(scripts.length).toBe(2)
  for (const script of scripts) expect(script).toContain("const TARGET = D.descriptorWithBundleIdentifier('com.mitchellh.ghostty')\n")
})

test('in a narrow terminal it opens by itself folded, and /side there opens it full width', async ($, on) => {
  const { splits, files, clock } = world(on, { columns: 100 })
  await $.session.start(START)
  await clock.advance(1_500)
  expect(splits.length).toBe(1)
  expect(splits[0]).toContain('const t = terminal("T1")')
  expect(splits[0]).toMatch(/side\.py\\" [\w-]+ --folded"/)
  expect(lastFeed(files)).toMatchObject({ termId: 'NEW', sessionTermId: 'T1' })

  await $.command.run(RUN_SIDE) // closes it
  await $.command.run(RUN_SIDE)
  expect(splits.length).toBe(2)
  expect(splits[1]).not.toContain('--folded')
})

test('outside Ghostty nothing opens by itself', async ($, on) => {
  const { splits, files, clock } = world(on, { env: { TERM_PROGRAM: 'iTerm.app' } })
  await $.session.start(START)
  await clock.advance(1_500)
  expect(splits).toEqual([])
  expect(files).toEqual({})
})

test('with autoOpen off nothing opens by itself', { options: { autoOpen: false } }, async ($, on) => {
  const { splits, clock } = world(on, {})
  await $.session.start(START)
  await clock.advance(1_500)
  expect(splits).toEqual([])
})

test('/side closes the open panel, and a reload does not open it again until /side', async ($, on) => {
  const { files, splits, clock } = world(on, {})
  await $.session.start(START)
  await clock.advance(1_500)
  expect(splits.length).toBe(1)

  const { text } = await $.command.run(RUN_SIDE)
  expect(text).toContain('닫았어요')
  expect(lastFeed(files)).toMatchObject({ closed: true })

  await $.session.start(START) // what /reload-plugins runs again
  await clock.advance(1_500)
  expect(splits.length).toBe(1)

  expect((await $.command.run(RUN_SIDE)).text).toBe('왼쪽에 세션 패널을 열었어요. /side 로 닫아요.')
  expect(splits.length).toBe(2)
})

test('when the tty lookup fails, a typed /side splits the focused terminal only if it is this session', async ($, on) => {
  const { splits, files } = world(on, { tty: '', focused: 'F1, /work' })
  await $.session.start(START)
  await $.command.run(RUN_SIDE)
  expect(splits[0]).toContain('const t = terminal("F1")')
  expect(lastFeed(files)).not.toHaveProperty('pid')
  expect(lastFeed(files)).toMatchObject({ sessionTermId: 'F1' })
})

test('when the focused terminal is another one, /side copies the command instead', async ($, on) => {
  const { splits, copied, files } = world(on, { tty: '', focused: 'F9, /somewhere/else' })
  await $.session.start(START)
  const { text } = await $.command.run(RUN_SIDE)
  expect(splits).toEqual([])
  expect(lastFeed(files)).not.toHaveProperty('sessionTermId')
  expect(copied[0]).toMatch(/^python3 "\/Users\/me\/\.claude\/side\.py" [\w-]+$/)
  expect(text).toContain('복사했어요')
})

test('while a permission prompt waits, a file names this terminal; it goes once the session works again', async ($, on) => {
  const { files, clock } = world(on, {})
  await $.session.start(START)
  await clock.advance(1_500)

  await $.session.state(PROMPT)
  expect(JSON.parse(files[WAITING] ?? '{}')).toMatchObject({ termId: 'T1', pid: 4242, waitingFor: 'permission prompt' })

  await $.session.state({ status: 'busy' })
  expect(files[WAITING]).toBeUndefined()
})

test('with no panel open, the waiting file looks up this terminal once and keeps it', { options: { autoOpen: false } }, async ($, on) => {
  const { files, lookups } = world(on, { own: 'T7' })
  await $.session.start(START)
  expect(lookups).toEqual([])

  await $.session.state(PROMPT)
  expect(JSON.parse(files[WAITING] ?? '{}')).toMatchObject({ termId: 'T7' })
  await $.session.state({ status: 'idle' })
  expect(files[WAITING]).toBeUndefined()
  await $.session.state({ status: 'waiting', waitingFor: 'input needed' })
  expect(JSON.parse(files[WAITING] ?? '{}')).toMatchObject({ termId: 'T7', waitingFor: 'input needed' })
  expect(lookups.length).toBe(1)
})

test('a reload removes a waiting file left from before it', { options: { autoOpen: false } }, async ($, on) => {
  const { files } = world(on, {})
  files[WAITING] = JSON.stringify({ termId: 'T1', pid: 4242 })
  await $.session.start(START)
  await $.session.state({ status: 'busy' }) // queued behind the start's own check
  expect(files[WAITING]).toBeUndefined()
})

test('a headless run writes no waiting or background file: it would find the session that started it', async ($, on) => {
  const { files } = world(on, {})
  await $.session.start({ ...START, isInteractive: false })
  await $.session.state(PROMPT)
  await endTurn($, [SHELL])
  expect(files).toEqual({})
})

test('a turn that ends with background work in flight leaves a file naming this terminal; one with none removes it', async ($, on) => {
  const { files, clock } = world(on, {})
  await $.session.start(START)
  await clock.advance(1_500)

  await endTurn($, [SHELL, AGENT])
  expect(JSON.parse(files[BACKGROUND] ?? '{}')).toMatchObject({ termId: 'T1', pid: 4242, running: 2 })
  await $.session.state({ status: 'busy' }) // a turn of the person's own while it runs keeps it
  expect(files[BACKGROUND]).toBeDefined()

  await endTurn($, [])
  expect(files[BACKGROUND]).toBeUndefined()
})

test('a background subagent alone is work in flight too', async ($, on) => {
  const { files, clock } = world(on, {})
  await $.session.start(START)
  await clock.advance(1_500)
  await endTurn($, [AGENT])
  expect(JSON.parse(files[BACKGROUND] ?? '{}')).toMatchObject({ termId: 'T1', running: 1 })
})

test('with no panel open, the background file looks up this terminal once and keeps it', { options: { autoOpen: false } }, async ($, on) => {
  const { files, lookups } = world(on, { own: 'T7' })
  await $.session.start(START)
  await endTurn($, [SHELL])
  expect(JSON.parse(files[BACKGROUND] ?? '{}')).toMatchObject({ termId: 'T7' })
  await $.session.state(PROMPT)
  expect(JSON.parse(files[WAITING] ?? '{}')).toMatchObject({ termId: 'T7' })
  expect(lookups.length).toBe(1)
})

test('a reload keeps the background file while the work runs; the session ending removes it', async ($, on) => {
  const { files, clock } = world(on, {})
  await $.session.start(START)
  await clock.advance(1_500)
  await endTurn($, [SHELL])

  await $.session.start(START)
  await $.session.state({ status: 'idle' }) // queued behind the start's own check
  expect(files[BACKGROUND]).toBeDefined()

  await $.session.end({ reason: 'clear', sessionId: ID, resume: { id: ID } })
  expect(files[BACKGROUND]).toBeUndefined()
})

test('a headless /side opens nothing: it would split the session that started it', async ($, on) => {
  const { files, splits, copied, lookups } = world(on, {})
  await $.session.start({ ...START, isInteractive: false })
  const { text } = await $.command.run(RUN_SIDE)
  expect(splits).toEqual([])
  expect(lookups).toEqual([])
  expect(copied).toEqual([])
  expect(files).toEqual({})
  expect(text).toContain('claude -p')
})

test('outside Ghostty no waiting or background file is written', async ($, on) => {
  const { files } = world(on, { env: { TERM_PROGRAM: 'iTerm.app' } })
  await $.session.start(START)
  await $.session.state(PROMPT)
  await endTurn($, [SHELL])
  expect(files).toEqual({})
})

test('while the panel runs the status line steps aside; quiet or closed, it is back', async ($, on) => {
  const { files, clock, beat } = world(on, {})
  await $.session.start(START)
  await clock.advance(1_500)
  const { key } = lastFeed(files) as { key: string }
  expect(await statusLine($)).toBe('Opus 5.5  ctx 16%') // opened, but side.py has not started yet

  beat(key)
  await clock.advance(2_000)
  expect(await statusLine($)).toBe('')
  expect(await statusLine($, true)).toBe('Opus 5.5  ctx 16%') // a managed status line is not ours to hide

  await clock.advance(6_000) // side.py stopped beating: not on screen, though not yet given up for closed
  expect(await statusLine($)).toBe('Opus 5.5  ctx 16%')

  beat(key)
  await clock.advance(2_000)
  expect(await statusLine($)).toBe('')
  await $.command.run(RUN_SIDE) // closed: back at once, before the next feed
  expect(await statusLine($)).toBe('Opus 5.5  ctx 16%')
})

test('a panel opened folded in a narrow terminal hides the status line too', async ($, on) => {
  const { files, splits, clock, beat } = world(on, { columns: 80 })
  await $.session.start(START)
  await clock.advance(1_500)
  expect(splits[0]).toContain('--folded')
  beat((lastFeed(files) as { key: string }).key)
  await clock.advance(2_000)
  expect(await statusLine($)).toBe('')
})

test('with hideStatusLine off the status line stays beside an open panel', { options: { hideStatusLine: false } }, async ($, on) => {
  const { files, clock, beat } = world(on, {})
  await $.session.start(START)
  await clock.advance(1_500)
  beat((lastFeed(files) as { key: string }).key)
  await clock.advance(2_000)
  expect(await statusLine($)).toBe('Opus 5.5  ctx 16%')
})

// Real time, for work the engine does on its own: a feed write let go. The test types leave timers out.
const { setTimeout: after } = globalThis as unknown as { setTimeout: (run: () => void, ms: number) => unknown }
const settle = (ms: number) => new Promise<void>(resolve => after(resolve, ms))

test('/side closes the panel even while a feed write is under way: the write does not land after the close', async ($, on) => {
  const { files, clock, holdNextFeed } = world(on, {})
  await $.session.start(START)
  await clock.advance(1_500)
  const feed = `/Users/me/.claude/side/${(lastFeed(files) as { key: string }).key}.json`
  const release = holdNextFeed()
  await clock.advance(2_000) // the feed write every two seconds starts, and is held
  const closing = $.command.run(RUN_SIDE)
  await Promise.race([closing, settle(100)])
  release()
  await closing
  await settle(100)
  expect(JSON.parse(files[feed] ?? '{}')).toMatchObject({ closed: true })
})

test('the session ending while a feed write is under way still tells the panel', async ($, on) => {
  const { files, clock, holdNextFeed } = world(on, {})
  await $.session.start(START)
  await clock.advance(1_500)
  const feed = `/Users/me/.claude/side/${(lastFeed(files) as { key: string }).key}.json`
  const release = holdNextFeed()
  await clock.advance(2_000)
  const ending = $.session.end({ reason: 'prompt_input_exit', sessionId: ID, resume: { id: ID } })
  await Promise.race([ending, settle(100)])
  release()
  await ending
  await settle(100)
  expect(JSON.parse(files[feed] ?? '{}')).toMatchObject({ ended: true })
})
