/**
 * Reads one public web page in a browser that belongs to a person. Members of the chat choose the addresses, so every
 * request of the tab passes `AddressCheck`, carries no cookies, and only fetches. The browser itself is passed in:
 * `browser_page_bridge.mjs` gives the real one, the tests give a fake.
 */

import { lookup as dnsLookup } from 'node:dns/promises'
import { BlockList, isIP } from 'node:net'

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

// Sites where the owner of the browser may be signed in. The tab sends no cookies; this list is the second lock.
const SIGNED_IN_SITES = [
  // our own sites, with their admin pages
  'glyphatlas.org', 'mkpo.li', 'aynu.org', 'workers.dev', 'pages.dev',
  // mail, documents, accounts
  'gmail.com', 'outlook.com', 'live.com', 'office.com', 'office365.com', 'microsoftonline.com', 'microsoft.com', 'proton.me',
  'protonmail.com', 'fastmail.com', 'icloud.com', 'apple.com', 'zoho.com', 'mail.ru', 'yandex.ru', 'yandex.com', 'qq.com', '163.com',
  '126.com', 'yahoo.com', 'yahoo.co.jp', 'notion.so', 'notion.site', 'notion.com', 'dropbox.com', 'box.com', 'todoist.com',
  '1password.com', 'bitwarden.com', 'lastpass.com', 'okta.com', 'auth0.com',
  // code, hosting, AI
  'github.com', 'github.dev', 'gitlab.com', 'bitbucket.org', 'cloudflare.com', 'amazonaws.com', 'azure.com', 'vercel.com', 'netlify.com',
  'digitalocean.com', 'hetzner.com', 'hetzner.cloud', 'npmjs.com', 'pypi.org', 'openai.com', 'chatgpt.com', 'claude.ai', 'anthropic.com', 'claude.com',
  'deepseek.com', 'x.ai', 'playwriter.dev', 'tailscale.net', 'openrouter.ai',
  // chat and social networks
  'matrix.org', 'element.io', 'discord.com', 'discord.gg', 'discordapp.com', 'telegram.org', 't.me', 'telegram.me', 'whatsapp.com', 'line.me',
  'signal.org', 'slack.com', 'zulipchat.com', 'zoom.us', 'x.com', 'twitter.com', 'facebook.com', 'messenger.com', 'instagram.com',
  'threads.net', 'threads.com', 'linkedin.com', 'reddit.com', 'tiktok.com', 'bsky.app', 'mastodon.social', 'weibo.com', 'weibo.cn', 'douban.com',
  'xiaohongshu.com', 'bilibili.com', 'youtube.com', 'twitch.tv', 'pixiv.net', 'vk.com', 'pinterest.com', 'tumblr.com', 'quora.com',
  // shops and payment
  'ebay.com', 'rakuten.co.jp', 'rakuten.com', 'mercari.com', 'taobao.com', 'tmall.com', 'jd.com', 'aliexpress.com', 'alipay.com',
  'alibaba.com', 'kongfz.com', 'kojodan.jp', 'kosho.or.jp', 'booth.pm', 'etsy.com', 'steampowered.com', 'steamcommunity.com', 'paypal.com', 'stripe.com', 'wise.com',
  'revolut.com', 'paypay.ne.jp', 'patreon.com', 'ko-fi.com', 'coinbase.com', 'binance.com',
  // banks, cards, offices
  'mufg.jp', 'smbc.co.jp', 'smbc-card.com', 'mizuhobank.co.jp', 'resonabank.co.jp', 'japanpost.jp', 'netbk.co.jp', 'sonybank.jp', 'sonybank.net',
  'sbisec.co.jp', 'sbishinseibank.co.jp', 'jibunbank.co.jp', 'jcb.co.jp', 'saisoncard.co.jp', 'americanexpress.com', 'visa.com', 'mastercard.com',
  'icbc.com.cn', 'ccb.com', 'boc.cn', 'abchina.com', 'cmbchina.com', 'bankcomm.com', 'hsbc.com', 'chase.com', 'citi.com',
  'bankofamerica.com', 'wellsfargo.com', 'myna.go.jp', 'e-tax.nta.go.jp',
]
// Names with one site per country, and banks by the shape of the name.
const SIGNED_IN_PATTERNS = [
  /(?:^|\.)google\.(?:[a-z]{2,3}|com?\.[a-z]{2})$/, /(?:^|\.)amazon\.(?:[a-z]{2,3}|com?\.[a-z]{2})$/,
  /(?:^|\.)ebay\.(?:[a-z]{2,3}|com?\.[a-z]{2})$/, /(?:^|[.-])(?:net|e|i|online)?bank(?:ing)?\./, /\.bank$/,
  /^(?:web|roundcube|open)?mail\d*\./, /^(?:admin|sso|login|signin|accounts?|auth|idp|vpn|remote|intranet)\./,
]
const OPEN_SITES = [/^books\.google\.(?:[a-z]{2,3}|com?\.[a-z]{2})$/]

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
  if (!OPEN_SITES.some((open) => open.test(host)) && (under(host, SIGNED_IN_SITES) || SIGNED_IN_PATTERNS.some((p) => p.test(host)))) {
    throw refused('a site where the owner of the browser may be signed in is not opened')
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

  async assert(raw) {
    const { url, host } = parseAddress(raw)
    const literal = host.replace(/^\[|\]$/g, '')
    if (isIP(literal)) {
      this.assertPublicIP(literal)
      return url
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
    return url
  }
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

const withoutIdentity = (headers) => [
  ...Object.entries(headers).filter(([name]) => !/^(?:cookie|authorization|proxy-authorization)$/i.test(name))
    .map(([name, value]) => ({ name, value: String(value) })),
  // An empty Cookie header takes the place of the one the browser would add.
  { name: 'Cookie', value: '' },
]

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
      await check.assert(event.request.url)
    } catch (error) {
      return refuse(error)
    }
    if (event.networkId && !page) seen.open.add(event.networkId)
    await cdp.send('Fetch.continueRequest', { requestId: event.requestId, headers: withoutIdentity(event.request.headers) })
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

  // The browser looks a name up by itself. What it in fact reached is checked once more before any text is used.
  const reached = (answer, page) => {
    if (!/^https?:/i.test(answer.url)) return
    try {
      if (answer.remoteIPAddress) check.assertPublicIP(answer.remoteIPAddress)
      else if (page) throw refused('it is not known which address answered')
    } catch (error) {
      fault(error)
    }
  }

  cdp.on('Fetch.requestPaused', (event) => {
    const answered = event.responseStatusCode !== undefined || event.responseErrorReason !== undefined
    Promise.resolve(answered ? response(event) : request(event)).catch(async (error) => {
      if (isPage(event)) fault(error)
      await Promise.resolve(cdp.send('Fetch.failRequest', { requestId: event.requestId, errorReason: 'Failed' })).catch(() => {})
    })
  })
  cdp.on('Network.requestWillBeSent', (event) => {
    if (event.redirectResponse) reached(event.redirectResponse, isPage(event))
  })
  cdp.on('Network.responseReceived', (event) => {
    reached(event.response, isPage(event))
    if (isPage(event)) seen.status = event.response.status
  })
  for (const done of ['Network.loadingFinished', 'Network.loadingFailed']) cdp.on(done, (event) => seen.open.delete(event.requestId))

  await cdp.send('Network.enable')
  await cdp.send('Network.setCacheDisabled', { cacheDisabled: true })
  await cdp.send('Network.setBypassServiceWorker', { bypass: true })
  await cdp.send('Emulation.setDocumentCookieDisabled', { disabled: true })
  // A page made ready ahead of time would load in a tab of its own, past this check.
  await cdp.send('Page.setPrerenderingAllowed', { isAllowed: false })
  await cdp.send('Fetch.enable', {
    patterns: [{ urlPattern: '*', requestStage: 'Request' }, { urlPattern: '*', resourceType: 'Document', requestStage: 'Response' }],
  })
  return seen
}

/** Runs in the page before its own scripts: nothing kept for the site is shown to it, and no line past the check is open. */
/* c8 ignore start */
export function emptyStores() {
  const store = () => {
    const kept = new Map()
    return {
      getItem: (key) => kept.get(String(key)) ?? null, setItem: (key, value) => void kept.set(String(key), String(value)),
      removeItem: (key) => void kept.delete(String(key)), clear: () => kept.clear(),
      key: (index) => [...kept.keys()][index] ?? null, get length() { return kept.size },
    }
  }
  const put = (name, value) => {
    try {
      Object.defineProperty(globalThis, name, { value, configurable: false, writable: false })
    } catch { /* the page does without it */ }
  }
  put('localStorage', store())
  put('sessionStorage', store())
  for (const name of ['indexedDB', 'caches', 'RTCPeerConnection', 'webkitRTCPeerConnection', 'WebSocket', 'WebTransport', 'open', 'print',
    'cookieStore', 'BroadcastChannel', 'SharedWorker', 'webkitRequestFileSystem', 'webkitResolveLocalFileSystemURL']) put(name, undefined)
  // On the prototypes, so that the getters cannot be fetched from there.
  const drop = (owner, name) => {
    try {
      if (owner) Object.defineProperty(owner, name, { value: undefined, configurable: false, writable: false })
    } catch { /* the browser has none */ }
  }
  for (const name of ['storage', 'serviceWorker', 'credentials', 'locks', 'webkitPersistentStorage', 'webkitTemporaryStorage']) {
    drop(globalThis.Navigator?.prototype, name)
  }
  for (const name of ['getDirectory', 'persist', 'estimate']) drop(globalThis.StorageManager?.prototype, name)
  for (const name of ['get', 'getAll', 'set', 'delete']) drop(globalThis.CookieStore?.prototype, name)
  for (const name of ['cookieStore', 'localStorage', 'sessionStorage', 'indexedDB', 'caches']) drop(globalThis.Window?.prototype, name)
}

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
const CHECK_TEXT = /verify(?:ing)? (?:that )?you are (?:a )?human|checking your browser|performing security verification|are you a robot|i'?m not a robot|press (?:&|and) hold|完成(?:安全)?[验驗][证證]|[当當]前[环環]境[异異]常|[请請]完成安全[验驗][证證]|人[机機][验驗][证證]|ロボットではありません/i

export function isHumanCheck({ title = '', text = '', marked = false }) {
  return text.length < 1500 && (marked || CHECK_TITLE.test(title.trim()) || CHECK_TEXT.test(text))
}

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** Opens the address in the given empty tab and returns its text. Never clicks, types or sends. */
export async function readTab({ page, cdp, address, check, settle = { every: 400, quiet: 1200, most: 25_000 } }) {
  const target = (await check.assert(address)).href
  const seen = await guardTab({ cdp, check })
  await page.addInitScript(emptyStores)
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
  await check.assert(page.url())
  if (seen.fault) throw seen.fault
  if (seen.status >= 400) throw new PageError('http', `the site answered ${seen.status}`)
  if (!found?.text.trim()) throw new PageError('empty', 'the page stayed empty in the browser too')
  return { url: page.url(), title: found.title, text: found.text, links: found.links, cut: found.text.length >= MAX_TEXT, unfinished }
}

// ---- One page at a time, a few an hour -----------------------------------------------------------------------------

const HOUR = 3_600_000

export class PageReader {
  /**
   * `connect()` opens the browser and gives `{ newTab(): { page, cdp }, close() }`. `ownNetwork()` gives the public
   * addresses of the home network; while they are unknown nothing is read.
   */
  constructor({ connect, ownNetwork, lookup, now = Date.now, timeout = 50_000, perHour = 30, perSite = 8, waiting = 3,
    keep = 600_000, closing = 3_000, settle }) {
    Object.assign(this, { connect, ownNetwork, lookup, now, timeout, perHour, perSite, waiting, keep, closing, settle })
    this.cache = new Map()
    this.opened = []
    this.queued = 0
    this.turn = Promise.resolve()
  }

  async read(address) {
    const { url } = parseAddress(address)
    if (this.queued > this.waiting) throw new PageError('busy', 'the browser is busy with other pages')
    this.queued += 1
    const before = this.turn
    let release
    this.turn = new Promise((resolve) => { release = resolve })
    try {
      await before
      return await this.#readNow(url)
    } finally {
      this.queued -= 1
      release()
    }
  }

  async #readNow(url) {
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
    const page = await this.#open(url.href)
    this.cache.set(url.href, { at: now, page })
    return page
  }

  async #open(address) {
    let timer
    const late = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new PageError('timeout', 'the page took too long')), this.timeout)
    })
    late.catch(() => {})
    const inTime = (work) => Promise.race([work, late])
    let connecting, opening
    try {
      const own = await inTime(this.ownNetwork())
      const check = new AddressCheck({ lookup: this.lookup, own: ownNetworkList(own) })
      await inTime(check.assert(address))
      connecting = this.connect()
      const browser = await inTime(connecting)
      opening = browser.newTab()
      const tab = await inTime(opening)
      return await inTime(readTab({ ...tab, address, check, settle: this.settle }))
    } finally {
      clearTimeout(timer)
      await this.#close(connecting, opening)
    }
  }

  /** Closes the tab and the connection, also when they arrive after the time was up. Nobody waits for it forever. */
  async #close(connecting, opening) {
    const closing = (async () => {
      // A tab that does not close in time is left to the relay, which closes it once the connection is gone.
      await Promise.race([pause(this.closing), (async () => {
        const tab = await Promise.resolve(opening).catch(() => null)
        await tab?.page.close().catch(() => {})
      })()])
      const browser = await Promise.resolve(connecting).catch(() => null)
      await browser?.close().catch(() => {})
    })()
    await Promise.race([closing, pause(2 * this.closing)])
  }
}
