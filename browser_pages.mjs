/**
 * Reads one public web page in a browser of its own. Members of the chat choose the addresses, so the browser starts
 * with an empty profile, every connection goes through `guardProxy`, and a tab only fetches. The browser itself is
 * passed in: `browser_page_bridge.mjs` starts the real one, the tests give a fake.
 */

import { lookup as dnsLookup } from 'node:dns/promises'
import http from 'node:http'
import { BlockList, connect as dial, isIP } from 'node:net'

export class PageError extends Error {
  constructor(code, message) {
    super(message)
    this.code = code
  }
}

const refused = (message) => new PageError('refused_address', message)

// ---- Addresses -----------------------------------------------------------------------------------------------------

const NOT_PUBLIC_V4 = [
  ['0.0.0.0', 8], ['10.0.0.0', 8], ['100.64.0.0', 10], ['127.0.0.0', 8], ['169.254.0.0', 16], ['172.16.0.0', 12],
  ['192.0.0.0', 24], ['192.0.2.0', 24], ['192.31.196.0', 24], ['192.52.193.0', 24], ['192.88.99.0', 24],
  ['192.168.0.0', 16], ['192.175.48.0', 24], ['198.18.0.0', 15], ['198.51.100.0', 24], ['203.0.113.0', 24],
  ['224.0.0.0', 4], ['240.0.0.0', 4],
]
// Inside 2000::/3, the only space of public IPv6 addresses. 2001::/23 holds Teredo, 2002::/16 is 6to4: both wrap IPv4.
const NOT_PUBLIC_V6 = [['2001::', 23], ['2001:db8::', 32], ['2002::', 16], ['2620:4f:8000::', 48], ['3fff::', 20]]

const notPublic = new BlockList()
for (const [net, bits] of NOT_PUBLIC_V4) notPublic.addSubnet(net, bits, 'ipv4')
for (const [net, bits] of NOT_PUBLIC_V6) notPublic.addSubnet(net, bits, 'ipv6')
const globalV6 = new BlockList()
globalV6.addSubnet('2000::', 3, 'ipv6')

export function isPublicAddress(address) {
  const ip = String(address).replace(/^\[|\]$/g, '')
  const family = isIP(ip)
  if (family === 4) return !notPublic.check(ip, 'ipv4')
  if (family === 6) return globalV6.check(ip, 'ipv6') && !notPublic.check(ip, 'ipv6')
  return false
}

/** The public addresses of the home network itself: a router or a device can answer there from the inside. */
export function ownNetworkList({ v4 = [], v6 = [] }) {
  const own = new BlockList()
  for (const ip of v4) own.addAddress(ip, 'ipv4')
  for (const ip of v6) own.addSubnet(ip, 56, 'ipv6')
  return own
}

const LOCAL_NAMES = [
  'localhost', 'local', 'internal', 'intranet', 'private', 'corp', 'home', 'lan', 'localdomain', 'home.arpa', 'test',
  'invalid', 'onion', 'ts.net', 'tailscale.com', 'beta.tailscale.net',
]
// Names that lead to whatever address is written in them.
const ADDRESS_NAMES = ['nip.io', 'sslip.io', 'xip.io', 'localtest.me', 'lvh.me', 'traefik.me']

const under = (host, names) => names.some((name) => host === name || host.endsWith(`.${name}`))

/** The parsed address, or a PageError. Without the network: the name alone. */
export function parseAddress(raw) {
  let url
  try {
    url = new URL(raw)
  } catch {
    throw refused('this is no web address')
  }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') throw refused('only http and https addresses are opened')
  if (url.username || url.password) throw refused('an address with a user name in it is not opened')
  const host = url.hostname.replace(/\.+$/, '').toLowerCase()
  if (isIP(host.replace(/^\[|\]$/g, ''))) {
    if (!isPublicAddress(host)) throw refused('the address is not on the public internet')
    return { url, host }
  }
  if (!host.includes('.') || under(host, LOCAL_NAMES) || under(host, ADDRESS_NAMES)) {
    throw refused('the address is not on the public internet')
  }
  return { url, host }
}

/** Checks the addresses of one reading; a name is looked up once. */
export class AddressCheck {
  constructor({ lookup = (host) => dnsLookup(host, { all: true }), own = new BlockList() } = {}) {
    this.lookup = lookup
    this.own = own
    this.names = new Map()
  }

  assertPublicIP(address) {
    const ip = String(address).replace(/^\[|\]$/g, '')
    if (!isPublicAddress(ip) || this.own.check(ip, isIP(ip) === 6 ? 'ipv6' : 'ipv4')) {
      throw refused('the address is not on the public internet')
    }
  }

  /** The addresses a connection may go to: all of the name, when each of them is public. */
  async addresses(raw) {
    const { host } = parseAddress(raw)
    const literal = host.replace(/^\[|\]$/g, '')
    if (isIP(literal)) {
      this.assertPublicIP(literal)
      return [{ address: literal, family: isIP(literal) }]
    }
    if (!this.names.has(host)) this.names.set(host, this.lookup(host))
    let found
    try {
      found = await this.names.get(host)
    } catch {
      throw new PageError('unreachable', `no address was found for ${host}`)
    }
    if (!found.length) throw new PageError('unreachable', `no address was found for ${host}`)
    for (const { address } of found) this.assertPublicIP(address)
    return found.map(({ address }) => ({ address, family: isIP(address) }))
  }
}

// ---- The only way out ----------------------------------------------------------------------------------------------

const HOP_HEADERS = /^(?:connection|proxy-.*|keep-alive|te|trailer|transfer-encoding|upgrade)$/i

/**
 * A proxy for the browser. It looks each name up itself and connects to the very addresses it checked, so a name cannot
 * lead elsewhere a moment later. `getCheck()` gives an AddressCheck. `reach` is for the tests.
 */
export function guardProxy({ getCheck, reach = dial, silence = 60_000 }) {
  // A connection that says nothing for a minute is ended, whether it ever came about or not.
  const open = (options) => {
    const onward = reach(options)
    return onward.setTimeout(silence, () => onward.destroy(new Error('silent')))
  }
  const checked = async (address) => {
    const found = await (await getCheck()).addresses(address)
    return (_host, options, done) => (options.all ? done(null, found) : done(null, found[0].address, found[0].family))
  }
  const proxy = http.createServer(async (request, answer) => {
    const end = (status) => {
      if (!answer.headersSent) answer.writeHead(status)
      answer.end()
    }
    try {
      if (request.method !== 'GET' || !/^http:/i.test(request.url)) return end(403)
      const url = new URL(request.url)
      const lookup = await checked(url.href)
      // The browser may have gone while the name was looked up.
      if (answer.destroyed || request.socket.destroyed) return
      const headers = Object.fromEntries(Object.entries(request.headers).filter(([name]) => !HOP_HEADERS.test(name)))
      const onward = http.get({
        host: url.hostname.replace(/^\[|\]$/g, ''), port: url.port || 80, path: url.pathname + url.search, headers: { ...headers, host: url.host },
        // Without an agent, or Node would make the connection itself and look the name up anew.
        createConnection: (options) => open({ host: options.host, port: options.port, lookup }),
      }, (found) => {
        answer.writeHead(found.statusCode, Object.fromEntries(Object.entries(found.headers).filter(([name]) => !HOP_HEADERS.test(name))))
        found.on('error', () => answer.destroy())
        found.pipe(answer)
      })
      onward.on('error', () => end(502))
      answer.on('close', () => onward.destroy())
    } catch {
      end(403)
    }
  })
  proxy.on('connect', async (request, socket, head) => {
    socket.on('error', () => {})
    // Read from the start, since only a socket that is read tells that the other side has gone.
    const early = [head]
    const keep = (part) => early.push(part)
    const leave = () => socket.destroy()
    socket.on('data', keep)
    socket.on('end', leave)
    try {
      const url = new URL(`https://${request.url}`)
      if (url.host !== request.url.toLowerCase().replace(/:443$/, '')) throw refused('this is no name and port')
      const lookup = await checked(url.href)
      if (socket.destroyed) return
      const onward = open({ host: url.hostname.replace(/^\[|\]$/g, ''), port: Number(url.port || 443), lookup })
      onward.on('connect', () => {
        socket.write('HTTP/1.1 200 Connection established\r\n\r\n')
        socket.off('data', keep)
        socket.off('end', leave)
        onward.write(Buffer.concat(early))
        onward.pipe(socket)
        socket.pipe(onward)
      })
      onward.on('error', () => socket.destroy())
      onward.on('close', () => socket.destroy())
      socket.on('close', () => onward.destroy())
    } catch {
      socket.end('HTTP/1.1 403 Forbidden\r\n\r\n')
    }
  })
  return proxy
}

// ---- One tab -------------------------------------------------------------------------------------------------------

const MAX_TEXT = 500_000
const MAX_NAVIGATIONS = 8
const MAX_REQUESTS = 400
// Pictures, fonts, sockets, pings and everything unnamed stay out.
const READ_TYPES = new Set(['Document', 'Script', 'Stylesheet', 'XHR', 'Fetch'])
const TEXT_TYPE = /^(?:text\/(?:html|plain|xml)|application\/(?:xhtml\+xml|json|xml))\b/i
// Without allow-forms, allow-popups, allow-downloads and allow-top-navigation the page can do none of these.
export const PAGE_POLICY = "sandbox allow-scripts allow-same-origin; form-action 'none'; frame-src 'none'; worker-src 'none'; "
  + "object-src 'none'; connect-src http: https: data: blob:; webrtc 'block'"

/** Puts every request of the tab through the check. Returns what was seen; `seen.fault` ends the reading. */
export async function guardTab({ cdp, check }) {
  let stop
  const stopped = new Promise((_, reject) => { stop = reject })
  stopped.catch(() => {})
  const seen = { fault: null, stopped, status: 0, navigations: 0, requests: 0, open: new Set() }
  const fault = (error) => {
    seen.fault ??= error instanceof PageError ? error : new PageError('failed', 'the page did not open')
    stop(seen.fault)
  }
  const { frameTree } = await cdp.send('Page.getFrameTree')
  const mainFrame = frameTree.frame.id
  const isPage = (event) => (event.resourceType ?? event.type) === 'Document' && event.frameId === mainFrame

  const request = async (event) => {
    const page = isPage(event)
    const refuse = async (error) => {
      if (page) fault(error)
      await cdp.send('Fetch.failRequest', { requestId: event.requestId, errorReason: 'BlockedByClient' })
    }
    if (seen.fault) return refuse(seen.fault)
    if (event.request.method !== 'GET') return refuse(new PageError('failed', 'the page wants to send something'))
    if (!READ_TYPES.has(event.resourceType) || (event.resourceType === 'Document' && !page)) return refuse()
    if (++seen.requests > MAX_REQUESTS) return refuse(new PageError('failed', 'the page asks for too much'))
    if (page && ++seen.navigations > MAX_NAVIGATIONS) return refuse(new PageError('failed', 'the page leads on and on'))
    try {
      await check.addresses(event.request.url)
    } catch (error) {
      return refuse(error)
    }
    if (event.networkId && !page) seen.open.add(event.networkId)
    await cdp.send('Fetch.continueRequest', { requestId: event.requestId })
  }

  const response = async (event) => {
    const headers = event.responseHeaders ?? []
    const header = (name) => headers.find((h) => h.name.toLowerCase() === name)?.value ?? ''
    const status = event.responseStatusCode ?? 0
    const redirect = status >= 300 && status < 400 && header('location')
    if (!redirect && isPage(event) && !event.responseErrorReason
        && (/^\s*attachment/i.test(header('content-disposition')) || !TEXT_TYPE.test(header('content-type') || 'text/html'))) {
      fault(new PageError('not_text', 'the address gives a file, not a page'))
      await cdp.send('Fetch.failRequest', { requestId: event.requestId, errorReason: 'BlockedByClient' })
      return
    }
    if (redirect || event.responseErrorReason) {
      await cdp.send('Fetch.continueRequest', { requestId: event.requestId })
      return
    }
    await cdp.send('Fetch.continueResponse', {
      requestId: event.requestId, responseCode: status,
      responseHeaders: [...headers, { name: 'Content-Security-Policy', value: PAGE_POLICY }],
    })
  }

  cdp.on('Fetch.requestPaused', (event) => {
    const answered = event.responseStatusCode !== undefined || event.responseErrorReason !== undefined
    Promise.resolve(answered ? response(event) : request(event)).catch(async (error) => {
      if (isPage(event)) fault(error)
      await Promise.resolve(cdp.send('Fetch.failRequest', { requestId: event.requestId, errorReason: 'Failed' })).catch(() => {})
    })
  })
  cdp.on('Network.responseReceived', (event) => {
    if (isPage(event)) seen.status = event.response.status
  })
  for (const done of ['Network.loadingFinished', 'Network.loadingFailed']) cdp.on(done, (event) => seen.open.delete(event.requestId))

  await cdp.send('Network.enable')
  // A page made ready ahead of time would load in a tab of its own, past this check.
  await cdp.send('Page.setPrerenderingAllowed', { isAllowed: false })
  await cdp.send('Fetch.enable', {
    patterns: [{ urlPattern: '*', requestStage: 'Request' }, { urlPattern: '*', resourceType: 'Document', requestStage: 'Response' }],
  })
  return seen
}

/* c8 ignore start */
function readDocument(limit) {
  const marks = ['#challenge-form', '#challenge-running', '#challenge-stage', '.cf-turnstile', '#px-captcha', '#ddv1-captcha-container',
    '#sec-cpt-if', '.g-recaptcha', '.h-captcha', 'iframe[src*="challenges.cloudflare.com"]', 'script[src*="/cdn-cgi/challenge-platform/"]',
    'iframe[src*="recaptcha"]', 'iframe[src*="hcaptcha.com"]', 'iframe[src*="captcha-delivery.com"]']
  const links = [...document.querySelectorAll('a[href]')].map((a) => a.href).filter((href) => /^https?:/.test(href))
  return {
    title: document.title.slice(0, 200),
    text: (document.body?.innerText ?? '').slice(0, limit),
    links: [...new Set(links)].slice(0, 20),
    marked: marks.some((mark) => document.querySelector(mark)),
  }
}
/* c8 ignore stop */

const CHECK_TITLE = /^(?:just a moment|attention required! \| cloudflare|access denied|安全验证|安全驗證|人机验证|人機驗證|verify(?:ing)? you are human)/i
const CHECK_TEXT = /verify(?:ing)? (?:that )?you are (?:a )?human|checking your browser|performing security verification|checking the security of your connection|enter the characters (?:seen|you see)|unusual activity from your network|are you a robot|i'?m not a robot|press (?:&|and) hold|完成(?:安全)?[验驗][证證]|[当當]前[环環]境[异異]常|[请請]完成安全[验驗][证證]|人[机機][验驗][证證]|ロボットではありません/i

export function isHumanCheck({ title = '', text = '', marked = false }) {
  return text.length < 2000 && (marked || CHECK_TITLE.test(title.trim()) || CHECK_TEXT.test(text))
}

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** Opens the address in the given empty tab and returns its text. Never clicks, types or sends. */
export async function readTab({ page, cdp, address, check, settle = { every: 400, quiet: 1200, most: 25_000 } }) {
  const target = parseAddress(address).url.href
  await check.addresses(target)
  const seen = await guardTab({ cdp, check })
  page.on('download', (download) => void Promise.resolve(download.cancel()).catch(() => {}))
  page.on('dialog', (dialog) => void Promise.resolve(dialog.dismiss()).catch(() => {}))
  try {
    const opening = page.goto(target, { waitUntil: 'domcontentloaded' })
    opening.catch(() => {})
    await Promise.race([opening, seen.stopped])
  } catch (error) {
    throw seen.fault ?? new PageError('unreachable', `the page did not open: ${String(error.message).split('\n')[0].slice(0, 160)}`)
  }
  const started = Date.now()
  let found = null
  let since = Date.now()
  let unfinished = false
  while (true) {
    if (seen.fault) throw seen.fault
    const now = await page.evaluate(readDocument, MAX_TEXT).catch(() => null) // null: between two pages
    if (now && isHumanCheck(now)) throw new PageError('human_check', 'the site shows a check for humans in place of the page')
    if (!now || now.text !== found?.text) since = Date.now()
    found = now ?? found
    if (now?.text.trim() && !seen.open.size && Date.now() - since >= settle.quiet) break
    if (Date.now() - started >= settle.most) {
      unfinished = true
      break
    }
    await pause(settle.every)
  }
  await check.addresses(page.url())
  if (seen.fault) throw seen.fault
  if (seen.status >= 400) throw new PageError('http', `the site answered ${seen.status}`)
  if (!found?.text.trim()) throw new PageError('empty', 'the page stayed empty in the browser too')
  return { url: page.url(), title: found.title, text: found.text, links: found.links, cut: found.text.length >= MAX_TEXT, unfinished }
}

// ---- One page at a time, a few an hour -----------------------------------------------------------------------------

const HOUR = 3_600_000

export class PageReader {
  /**
   * `newTab()` gives `{ page, cdp, close() }` with nothing kept from earlier pages, and starts the browser when it is
   * off. `getCheck()` gives an AddressCheck.
   */
  constructor({ newTab, getCheck, now = Date.now, timeout = 50_000, perHour = 30, perSite = 8, waiting = 3, patience = 12_000,
    keep = 600_000, closing = 5_000, settle }) {
    Object.assign(this, { newTab, getCheck, now, timeout, perHour, perSite, waiting, patience, keep, closing, settle })
    this.cache = new Map()
    this.opened = []
    this.queued = 0
    this.turn = Promise.resolve()
  }

  /** `signal` ends the reading when nobody waits for it any more. */
  async read(address, { signal } = {}) {
    const { url } = parseAddress(address)
    if (this.queued > this.waiting) throw new PageError('busy', 'the browser is busy with other pages')
    this.queued += 1
    const before = this.turn
    let release
    this.turn = new Promise((resolve) => { release = resolve })
    // A turn that comes too late is not taken. The line goes on only when the page before is done.
    const start = async () => {
      let timer
      const late = new Promise((_, reject) => { timer = setTimeout(() => reject(new PageError('busy', 'the browser is busy with other pages')), this.patience) })
      await Promise.race([before, late, gone]).finally(() => clearTimeout(timer))
      return this.#readNow(url, gone)
    }
    const gone = new Promise((_, reject) => {
      const leave = () => reject(new PageError('gone', 'nobody waits for the page'))
      if (signal?.aborted) leave()
      signal?.addEventListener('abort', leave, { once: true })
    })
    gone.catch(() => {})
    try {
      return await start()
    } finally {
      this.queued -= 1
      void before.then(release)
    }
  }

  async #readNow(url, gone) {
    const now = this.now()
    for (const [key, { at }] of this.cache) if (now - at >= this.keep) this.cache.delete(key)
    const kept = this.cache.get(url.href)
    if (kept) return kept.page
    this.opened = this.opened.filter(({ at }) => now - at < HOUR)
    if (this.opened.length >= this.perHour) throw new PageError('limit', 'the browser has opened enough pages for this hour')
    if (this.opened.filter(({ host }) => host === url.hostname).length >= this.perSite) {
      throw new PageError('limit', 'the browser has opened enough pages of this site for this hour')
    }
    this.opened.push({ at: now, host: url.hostname })
    const page = await this.#open(url.href, gone)
    this.cache.set(url.href, { at: now, page })
    return page
  }

  async #open(address, gone) {
    let timer
    const late = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new PageError('timeout', 'the page took too long')), this.timeout)
    })
    late.catch(() => {})
    const inTime = (work) => Promise.race([work, late, gone])
    let opening
    try {
      const check = await inTime(this.getCheck())
      await inTime(check.addresses(address))
      opening = this.newTab()
      const tab = await inTime(opening)
      return await inTime(readTab({ ...tab, address, check, settle: this.settle }))
    } finally {
      clearTimeout(timer)
      // Also a tab that arrives after the time was up is closed. `close` itself has an end.
      if (opening) {
        const closing = opening.then((tab) => tab.close(), () => {}).catch(() => {})
        await Promise.race([closing, pause(this.closing)])
      }
    }
  }
}
