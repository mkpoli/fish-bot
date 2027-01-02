#!/usr/bin/env node
/**
 * HTTP bridge: 大肥魚 asks for one page, and it is read in Vivaldi on the computer of its owner through Playwriter.
 *
 *     node browser_page_bridge.mjs --host 127.0.0.1 --port 8794 --token-file /path/to/token
 *
 * POST /page {"url": "https://…"} → {"url", "title", "text", "links", "cut", "unfinished"}, or {"error", "code"}.
 * The limits are in `browser_pages.mjs`.
 */

import { execFile } from 'node:child_process'
import { timingSafeEqual } from 'node:crypto'
import { Resolver } from 'node:dns/promises'
import { readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { isIPv6 } from 'node:net'
import { homedir } from 'node:os'
import { pathToFileURL } from 'node:url'
import { parseArgs, promisify } from 'node:util'
import { isPublicAddress, PageError, PageReader } from './browser_pages.mjs'

const PLAYWRITER = `${homedir()}/.bun/install/global/node_modules/playwriter/dist/index.js`
const IPCONFIG = '/mnt/c/Windows/System32/ipconfig.exe'
const STATUS = { refused_address: 403, human_check: 409, not_text: 415, limit: 429, busy: 429, no_browser: 503, timeout: 504 }

/** Vivaldi says it is Chrome and has no account. The Chrome with an account is never taken, nor is a guess among several. */
export function chooseVivaldi(browsers) {
  const found = browsers.filter((browser) => browser.browser === 'Chrome' && !browser.email)
  if (found.length !== 1) throw new PageError('no_browser', 'the browser is not there')
  return found[0]
}

export async function connectVivaldi(playwriter) {
  let connection
  try {
    connection = await playwriter.connectViaExtension({
      selectBrowser: chooseVivaldi, tabGroup: 'fish', tabGroupColor: 'cyan',
      // The relay closes what this connection opened soon after it is gone, also when this process dies.
      idleTimeoutMs: 2_000, logger: { log() {} },
    })
  } catch (error) {
    if (error instanceof PageError) throw error
    throw new PageError('no_browser', 'the browser is not there')
  }
  return {
    async newTab() {
      const page = await connection.browser.contexts()[0].newPage().catch(() => {
        throw new PageError('no_browser', 'the browser opened no tab')
      })
      try {
        return { page, cdp: await playwriter.getCDPSessionForPage({ page }) }
      } catch (error) {
        await page.close().catch(() => {})
        throw error
      }
    },
    close: () => connection.close(),
  }
}

/** The public addresses of the home network, asked once an hour. */
export function homeNetwork({ run = promisify(execFile), resolver, now = Date.now } = {}) {
  let kept = null
  return async () => {
    if (kept && now() - kept.at < 3_600_000) return kept.own
    try {
      const { stdout } = await run(IPCONFIG, [], { timeout: 8_000 })
      const v6 = [...stdout.matchAll(/[0-9a-f:]*:[0-9a-f:]+/gi)].map(([ip]) => ip).filter((ip) => isIPv6(ip) && isPublicAddress(ip))
      const dns = resolver ?? new Resolver({ timeout: 3_000, tries: 2 })
      if (!resolver) dns.setServers(['208.67.222.222', '208.67.220.220'])
      kept = { at: now(), own: { v4: await dns.resolve4('myip.opendns.com'), v6: [...new Set(v6)] } }
    } catch {
      throw new PageError('failed', 'the home network is not known, so nothing is opened')
    }
    return kept.own
  }
}

export function makeServer({ reader, token }) {
  if (!token) throw new Error('a token is needed')
  const wanted = Buffer.from(`Bearer ${token}`)
  return createServer(async (request, answer) => {
    const send = (status, body) => {
      answer.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' })
      answer.end(JSON.stringify(body))
    }
    if (request.method === 'GET' && request.url === '/health') return send(200, { ok: true })
    if (request.method !== 'POST' || request.url !== '/page') return send(404, { error: 'not found' })
    const given = Buffer.from(request.headers.authorization ?? '')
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
      send(200, await reader.read(url))
    } catch (error) {
      const known = error instanceof PageError
      if (!known) console.error(error)
      send(STATUS[error.code] ?? 502, known ? { error: error.message, code: error.code } : { error: 'the page did not open', code: 'failed' })
    }
  })
}

async function main() {
  const { values } = parseArgs({ options: {
    host: { type: 'string', default: '127.0.0.1' }, port: { type: 'string', default: '8794' },
    'token-file': { type: 'string' }, playwriter: { type: 'string', default: PLAYWRITER },
  } })
  if (!values['token-file']) throw new Error('--token-file is needed')
  const token = readFileSync(values['token-file'], 'utf8').trim()
  const playwriter = await import(pathToFileURL(values.playwriter).href)
  const reader = new PageReader({ connect: () => connectVivaldi(playwriter), ownNetwork: homeNetwork() })
  makeServer({ reader, token }).listen(Number(values.port), values.host, () => {
    console.log(`browser-page-bridge listening on http://${values.host}:${values.port}`)
  })
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await main()
