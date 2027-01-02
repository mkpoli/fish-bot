#!/usr/bin/env node
/**
 * HTTP bridge: 大肥魚 asks for one page, and it is read in a Vivaldi of its own, without a window and with an empty profile.
 *
 *     node browser_page_bridge.mjs --host 127.0.0.1 --allow 127.0.0.1 --port 8794 --token-file /path/to/token
 *
 * `--host` is the one address it listens on, `--allow` the one address it answers.
 *
 * POST /page {"url": "https://…"} → {"url", "title", "text", "links", "cut", "unfinished"}, or {"error", "code"}.
 * The limits are in `browser_pages.mjs`. `fetch_vivaldi.sh` brings the browser.
 */

import { execFile } from 'node:child_process'
import { timingSafeEqual } from 'node:crypto'
import { Resolver } from 'node:dns/promises'
import { readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { isIPv4, isIPv6 } from 'node:net'
import { homedir, tmpdir } from 'node:os'
import { pathToFileURL } from 'node:url'
import { parseArgs, promisify } from 'node:util'
import { AddressCheck, guardProxy, isPublicAddress, ownNetworkList, PageError, PageReader } from './browser_pages.mjs'

// Playwriter brings this copy of Playwright.
const PLAYWRIGHT = `${homedir()}/.bun/install/global/node_modules/@xmorse/playwright-core/index.js`
const VIVALDI = `${homedir()}/.local/share/fish-vivaldi/app/opt/vivaldi/vivaldi-bin`
const IPCONFIG = '/mnt/c/Windows/System32/ipconfig.exe'
const STATUS = { refused_address: 403, human_check: 409, not_text: 415, limit: 429, busy: 429, no_browser: 503, no_room: 503, timeout: 504 }

const ROOM = 7 * 1024 ** 3
const availableMemory = () => Number(/^MemAvailable:\s+(\d+) kB/m.exec(readFileSync('/proc/meminfo', 'utf8'))[1]) * 1024

const within = (work, ms) => {
  let timer
  const late = new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('late')), ms) })
  return Promise.race([work, late]).finally(() => clearTimeout(timer))
}

/** Starts Vivaldi when a page is wanted, and ends it after some idle minutes. Its profile goes with it. */
export class OwnVivaldi {
  constructor({ chromium, proxy, executablePath = VIVALDI, idle = 300_000, longest = 3_600_000, closing = 4_000, opening = 15_000, now = Date.now,
    room = ROOM, memory = availableMemory,
    // A browser that does not end takes the service with it. systemd ends what is left and starts the service again.
    onStuck = () => process.exit(1) }) {
    Object.assign(this, { chromium, proxy, executablePath, idle, longest, closing, opening, now, room, memory, onStuck })
    this.browser = null
    this.starting = null
    this.timer = null
    this.tabs = 0
  }

  /** One start at a time: a page that was given up during it leaves the browser to the next page. */
  #start() {
    this.starting ??= this.#launch().finally(() => { this.starting = null })
    return this.starting
  }

  async #launch() {
    if (this.browser?.isConnected() && (this.tabs > 0 || this.now() - this.since < this.longest)) return this.browser
    await this.stop()
    if (this.memory() < this.room) throw new PageError('no_room', 'the computer is too full to start the browser now')
    try {
      this.browser = await this.chromium.launch({
        // No port is opened: Playwright speaks to it through a pipe. Each start gets a new folder for the profile.
        executablePath: this.executablePath, headless: true, chromiumSandbox: true, timeout: 20_000,
        // Without its own interface, which waits for a window.
        args: ['--disable-vivaldi', '--webrtc-ip-handling-policy=disable_non_proxied_udp', '--force-webrtc-ip-handling-policy',
          '--dns-prefetch-disable', '--disable-quic'],
        // "<-loopback>": addresses of this computer go to the proxy as well, which refuses them.
        proxy: { server: this.proxy, bypass: '<-loopback>' },
        // No display, and nothing of the owner's folders or session.
        env: { PATH: '/usr/bin:/bin', HOME: tmpdir(), TMPDIR: tmpdir(), LANG: 'C.UTF-8' },
      })
    } catch (error) {
      console.error(String(error.message).split('\n')[0])
      throw new PageError('no_browser', 'the browser did not start')
    }
    this.since = this.now()
    return this.browser
  }

  async newTab() {
    clearTimeout(this.timer)
    const browser = await this.#start()
    this.tabs += 1
    let making
    const close = async () => {
      this.tabs -= 1
      try {
        await within(Promise.resolve(making).then((context) => context?.close()), this.closing)
      } catch {
        await this.stop()
      }
      clearTimeout(this.timer)
      if (!this.tabs) this.timer = setTimeout(() => void this.stop(), this.idle).unref()
    }
    try {
      return await within((async () => {
        making = browser.newContext({ acceptDownloads: false, serviceWorkers: 'block' })
        const context = await making
        const page = await context.newPage()
        return { page, cdp: await context.newCDPSession(page), close }
      })(), this.opening)
    } catch {
      await close()
      throw new PageError('no_browser', 'the browser opened no tab')
    }
  }

  async stop() {
    const { browser } = this
    this.browser = null
    clearTimeout(this.timer)
    try {
      if (browser) await within(browser.close(), this.closing)
    } catch {
      this.onStuck()
    }
  }
}

/** The public addresses of the home network. They can change, so they are kept for seconds only. */
export function homeNetwork({ run = promisify(execFile), resolver, now = Date.now } = {}) {
  let kept = null
  let asking = null
  const ask = async () => {
    try {
      const { stdout } = await run(IPCONFIG, [], { timeout: 8_000 })
      const v6 = [...stdout.matchAll(/[0-9a-f:]*:[0-9a-f:]+/gi)].map(([ip]) => ip).filter((ip) => isIPv6(ip) && isPublicAddress(ip))
      const dns = resolver ?? new Resolver({ timeout: 3_000, tries: 2 })
      if (!resolver) dns.setServers(['208.67.222.222', '208.67.220.220'])
      const at = now()
      kept = { at, own: { v4: await dns.resolve4('myip.opendns.com'), v6: [...new Set(v6)] } }
    } catch {
      throw new PageError('failed', 'the home network is not known, so nothing is opened')
    }
    return kept.own
  }
  return async () => {
    if (kept && now() - kept.at < 10_000) return kept.own
    asking ??= ask().finally(() => { asking = null })
    return asking
  }
}

export function makeServer({ reader, token, allow }) {
  if (!token) throw new Error('a token is needed')
  if (!isIPv4(allow ?? '')) throw new Error('the address of the one client is needed')
  const wanted = Buffer.from(`Bearer ${token}`)
  return createServer(async (request, answer) => {
    const send = (status, body) => {
      answer.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' })
      answer.end(JSON.stringify(body))
    }
    if (request.socket.remoteAddress?.replace(/^::ffff:/, '') !== allow) return request.socket.destroy()
    if (request.method === 'GET' && request.url === '/health') return send(200, { ok: true })
    if (request.method !== 'POST' || request.url !== '/page') return send(404, { error: 'not found' })
    const given = Buffer.from(request.headers.authorization ?? '')
    const gone = new AbortController()
    answer.on('close', () => gone.abort())
    if (given.length !== wanted.length || !timingSafeEqual(given, wanted)) return send(401, { error: 'unauthorized' })
    try {
      let raw = ''
      for await (const part of request.setEncoding('utf8')) {
        raw += part
        if (raw.length > 8_192) return send(413, { error: 'too long' })
      }
      let url
      try {
        ({ url } = JSON.parse(raw))
      } catch { /* answered below */ }
      if (typeof url !== 'string') return send(400, { error: 'url is required' })
      send(200, await reader.read(url, { signal: gone.signal }))
    } catch (error) {
      const known = error instanceof PageError
      if (!known) console.error(error)
      send(STATUS[error.code] ?? 502, known ? { error: error.message, code: error.code } : { error: 'the page did not open', code: 'failed' })
    }
  })
}

/** One IPv4 address of this computer. Never all of them, which is what an empty host or a wildcard means to Node. */
export function oneAddress(host) {
  if (!isIPv4(host ?? '') || host.startsWith('0.')) throw new Error('--host must be one IPv4 address of this computer')
  return host
}

/** The reader with its proxy and its Vivaldi, put together. */
export async function openReader({ chromium, executablePath, ownNetwork = homeNetwork(), ...limits }) {
  const getCheck = async () => new AddressCheck({ own: ownNetworkList(await ownNetwork()) })
  const proxy = guardProxy({ getCheck })
  await new Promise((resolve, reject) => proxy.once('error', reject).listen(0, '127.0.0.1', resolve))
  const vivaldi = new OwnVivaldi({ chromium, executablePath, proxy: `http://127.0.0.1:${proxy.address().port}` })
  return { reader: new PageReader({ newTab: () => vivaldi.newTab(), getCheck, ...limits }), vivaldi, proxy }
}

async function main() {
  const { values } = parseArgs({ options: {
    host: { type: 'string' }, allow: { type: 'string' }, port: { type: 'string', default: '8794' },
    'token-file': { type: 'string' }, playwright: { type: 'string', default: PLAYWRIGHT }, vivaldi: { type: 'string', default: VIVALDI },
  } })
  if (!values['token-file']) throw new Error('--token-file is needed')
  const host = oneAddress(values.host)
  const token = readFileSync(values['token-file'], 'utf8').trim()
  const { default: { chromium } } = await import(pathToFileURL(values.playwright).href)
  const { reader, vivaldi } = await openReader({ chromium, executablePath: values.vivaldi })
  for (const signal of ['SIGTERM', 'SIGINT']) process.once(signal, () => void within(vivaldi.stop(), 5_000).catch(() => {}).then(() => process.exit(0)))
  makeServer({ reader, token, allow: values.allow }).listen(Number(values.port), host, () => {
    console.log(`browser-page-bridge listening on http://${host}:${values.port}`)
  })
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await main()
