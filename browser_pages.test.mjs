import assert from 'node:assert/strict'
import { test } from 'node:test'
import { chooseVivaldi, homeNetwork, makeServer } from './browser_page_bridge.mjs'
import { isHumanCheck, isPublicAddress, PAGE_POLICY, PageReader, parseAddress } from './browser_pages.mjs'

const PUBLIC = '93.184.215.14'
const settle = { every: 1, quiet: 2, most: 60 }
const code = (wanted) => (error) => error.code === wanted || assert.fail(`${error.code}: ${error.message}`)

/** A browser whose tab asks for the given requests, as the real one tells them. */
function fakeBrowser({ hops = [{}], requests = [], content = { title: 't', text: 'the text', links: [] }, hang = false, stuck = false, later = [] } = {}) {
  const log = { sent: [], closed: 0, tabs: 0, disconnected: 0, atOnce: 0, most: 0, failed: [], continued: [] }
  const connect = async () => {
    log.most = Math.max(log.most, ++log.atOnce)
    const handlers = {}
    const emit = (name, event) => (handlers[name] ?? []).forEach((f) => f(event))
    const waiting = new Map()
    let id = 0
    let url = 'about:blank'
    const paused = (event) => new Promise((resolve) => {
      const requestId = `r${++id}`
      waiting.set(requestId, resolve)
      emit('Fetch.requestPaused', { requestId, frameId: 'main', ...event })
    })
    const cdp = {
      on: (name, f) => (handlers[name] ??= []).push(f),
      async send(method, params) {
        log.sent.push([method, params])
        if (method === 'Page.getFrameTree') return { frameTree: { frame: { id: 'main' } } }
        if (method === 'Fetch.failRequest') log.failed.push(params)
        if (method === 'Fetch.continueRequest') log.continued.push(params)
        if (method.startsWith('Fetch.') && params.requestId) waiting.get(params.requestId)({ ok: method !== 'Fetch.failRequest', params })
        return {}
      },
    }
    const ask = (event) => paused({ resourceType: 'XHR', ...event, request: { method: 'GET', headers: { Cookie: 'sid=1', Accept: '*/*' }, ...event.request } })
    const visit = async (address, { ip = PUBLIC, status = 200, headers = [] } = {}) => {
      const sent = await ask({ resourceType: 'Document', request: { url: address } })
      if (!sent.ok) throw new Error('net::ERR_BLOCKED_BY_CLIENT')
      const answered = await paused({ resourceType: 'Document', request: { url: address, method: 'GET' }, responseStatusCode: status, responseHeaders: headers })
      if (!answered.ok) throw new Error('net::ERR_BLOCKED_BY_CLIENT')
      emit('Network.responseReceived', { type: 'Document', frameId: 'main', response: { url: address, status, remoteIPAddress: ip } })
      url = address
    }
    const page = {
      on() {}, async addInitScript() {}, url: () => url,
      async goto(address) {
        if (hang) await new Promise(() => {})
        for (const [index, hop] of hops.entries()) await visit(hop.url ?? (index ? '' : address), hop)
        for (const request of requests) await ask(request)
      },
      async evaluate() {
        for (const next of later.splice(0)) await visit(next).catch(() => {})
        return content
      },
      async close() { log.closed += 1; if (stuck) await new Promise(() => {}) },
    }
    return { async newTab() { log.tabs += 1; return { page, cdp } }, async close() { log.disconnected += 1; log.atOnce -= 1 } }
  }
  return { connect, log }
}

const reader = (browser, more = {}) => new PageReader({
  connect: browser.connect, ownNetwork: async () => ({ v4: ['8.8.4.4'], v6: ['2400:cafe:1:2::5'] }), settle,
  lookup: async (host) => ({ 'rebound.example': [{ address: PUBLIC }, { address: '10.0.0.5' }], 'home.example': [{ address: '2400:cafe:1:9::1' }],
    'router.example': [{ address: '8.8.4.4' }], 'nowhere.example': [] })[host] ?? [{ address: PUBLIC }],
  ...more,
})

test('a page is read, in a tab that is closed', async () => {
  const browser = fakeBrowser()
  const page = await reader(browser).read('http://dict.example/search?q=⿱山能')
  assert.equal(page.text, 'the text')
  assert.deepEqual([browser.log.tabs, browser.log.closed, browser.log.disconnected], [1, 1, 1])
})

test('only public addresses are public', () => {
  for (const ip of ['127.0.0.1', '10.1.2.3', '172.16.0.1', '172.31.255.1', '192.168.1.1', '169.254.169.254', '100.102.249.117', '0.0.0.0', '224.0.0.1',
    '255.255.255.255', '::1', '::', 'fe80::1', 'fc00::1', 'fd7a:115c:a1e0::1', '::ffff:127.0.0.1', '::ffff:8.8.8.8', '64:ff9b::7f00:1', '2002:7f00:1::',
    '2001:0:1::', '2001:db8::1', 'ff02::1', 'x', '']) assert.equal(isPublicAddress(ip), false, ip)
  for (const ip of ['8.8.8.8', '172.32.0.1', '100.128.0.1', '2606:4700::1111', '[2606:4700::1111]']) assert.equal(isPublicAddress(ip), true, ip)
})

test('addresses that are refused by their look', () => {
  for (const address of ['file:///etc/passwd', 'chrome://settings', 'vivaldi://settings', 'javascript:alert(1)', 'data:text/html,x', 'about:blank', 'ftp://a.example/',
    'view-source:http://a.example/', 'chrome-extension://abc/x.html', 'nonsense', 'http://localhost/', 'http://LOCALHOST.:80/', 'http://a.localhost/', 'http://nas/', 'http://127.1/',
    'http://2130706433/', 'http://0x7f.0.0.1/', 'http://0177.0.0.1/', 'http://１２７.0.0.1/', 'http://[::1]/', 'http://[::ffff:10.0.0.1]/', 'http://pc.tail1234.ts.net/', 'http://pc.ts.net./',
    'http://printer.local/', 'http://router.lan/', 'http://10.0.0.1.nip.io/', 'http://user:pw@a.example/', 'http://a.example@127.0.0.1/',
    'https://github.com/mkpoli', 'https://GitHub.com./', 'https://api.github.com/', 'https://mail.google.com/', 'https://www.google.co.jp/', 'https://dash.cloudflare.com/', 'https://discord.com/',
    'https://web.telegram.org/', 'https://app.element.io/', 'https://matrix.org/', 'https://x.com/a', 'https://www.amazon.co.jp/', 'https://www.rakuten-bank.co.jp/', 'https://ebank.example/',
    'https://rare.glyphatlas.org/admin', 'https://han.mkpo.li/', 'https://mail.uni.example/', 'https://login.uni.example/']) {
    assert.throws(() => parseAddress(address), code('refused_address'), address)
  }
  for (const address of ['http://yedict.com/search/ids?q=⿱山能', 'https://books.google.com/books?id=1', 'https://treebank.example/', 'https://notgithub.com/', 'http://8.8.8.8/']) parseAddress(address)
})

test('a name that leads inside is refused before a tab is opened', async () => {
  for (const host of ['rebound.example', 'home.example', 'router.example']) {
    const browser = fakeBrowser()
    await assert.rejects(reader(browser).read(`http://${host}/`), code('refused_address'))
    assert.equal(browser.log.tabs, 0)
  }
  await assert.rejects(reader(fakeBrowser()).read('http://nowhere.example/'), code('unreachable'))
})

test('every redirect is checked again, and the tab is closed', async () => {
  for (const url of ['http://192.168.1.1/', 'http://rebound.example/', 'https://github.com/', 'file:///etc/passwd']) {
    const browser = fakeBrowser({ hops: [{}, { url }] })
    await assert.rejects(reader(browser).read('https://a.example/'), code('refused_address'), url)
    assert.deepEqual([browser.log.closed, browser.log.disconnected, browser.log.continued.length], [1, 1, 1])
  }
})

test('a page that leads inside by script gives no text', async () => {
  const browser = fakeBrowser({ later: ['http://192.168.1.1/'] })
  await assert.rejects(reader(browser).read('https://a.example/'), code('refused_address'))
})

test('the address the browser in fact reached is checked', async () => {
  for (const ip of ['192.168.1.1', '[::1]', '8.8.4.4', '[2400:cafe:1:77::1]', '', '127.0.0.1']) {
    await assert.rejects(reader(fakeBrowser({ hops: [{ ip }] })).read('https://a.example/'), code('refused_address'), ip)
  }
})

test('the tab only fetches, without cookies, and only what a text needs', async () => {
  const request = (url, more = {}) => ({ ...more, request: { url, method: more.method ?? 'GET' } })
  const browser = fakeBrowser({ requests: [
    request('https://a.example/api'), request('https://a.example/api', { method: 'POST' }), request('https://a.example/api', { method: 'DELETE' }),
    request('http://192.168.1.1/x'), request('https://api.github.com/user'), request('https://a.example/p.png', { resourceType: 'Image' }),
    request('https://a.example/beacon', { resourceType: 'Ping' }), request('https://a.example/frame', { resourceType: 'Document', frameId: 'inner' }),
  ] })
  await reader(browser).read('https://a.example/')
  assert.equal(browser.log.failed.length, 7)
  assert.equal(browser.log.continued.length, 2)
  for (const { headers } of browser.log.continued) {
    assert.deepEqual(headers.filter(({ name }) => name.toLowerCase() === 'cookie'), [{ name: 'Cookie', value: '' }])
  }
  const sent = new Map(browser.log.sent)
  assert.deepEqual(sent.get('Emulation.setDocumentCookieDisabled'), { disabled: true })
  assert.deepEqual(sent.get('Network.setBypassServiceWorker'), { bypass: true })
  assert.deepEqual(sent.get('Page.setPrerenderingAllowed'), { isAllowed: false })
  const policy = sent.get('Fetch.continueResponse').responseHeaders.at(-1)
  assert.deepEqual(policy, { name: 'Content-Security-Policy', value: PAGE_POLICY })
  for (const allowed of ['allow-forms', 'allow-popups', 'allow-downloads', 'allow-top-navigation', 'allow-modals']) assert.ok(!PAGE_POLICY.includes(allowed))
  const methods = browser.log.sent.map(([method]) => method)
  assert.ok(!methods.some((method) => /^(?:Input|Target|Storage|Browser)\./.test(method)))
})

test('a file is not downloaded', async () => {
  for (const headers of [[{ name: 'Content-Disposition', value: 'attachment; filename=a.html' }], [{ name: 'content-type', value: 'application/zip' }]]) {
    await assert.rejects(reader(fakeBrowser({ hops: [{ headers }] })).read('https://a.example/'), code('not_text'))
  }
})

test('a check for humans ends the reading', async () => {
  for (const content of [{ title: 'Just a moment...', text: 'x' }, { title: '', text: '请完成安全验证' }, { title: '', text: '', marked: true }]) {
    const browser = fakeBrowser({ content })
    await assert.rejects(reader(browser).read('https://a.example/'), code('human_check'))
    assert.equal(browser.log.closed, 1)
  }
  assert.equal(isHumanCheck({ title: 'History of the CAPTCHA', text: 'Verify you are human. '.repeat(200), marked: true }), false)
})

test('an error of the site and an empty page are named', async () => {
  await assert.rejects(reader(fakeBrowser({ hops: [{ status: 403 }] })).read('https://a.example/'), code('http'))
  await assert.rejects(reader(fakeBrowser({ content: { title: '', text: ' ' } })).read('https://a.example/'), code('empty'))
})

test('a page that hangs is given up and closed', async () => {
  const browser = fakeBrowser({ hang: true })
  await assert.rejects(reader(browser, { timeout: 30 }).read('https://a.example/'), code('timeout'))
  assert.deepEqual([browser.log.closed, browser.log.disconnected], [1, 1])
})

test('a tab that does not close still ends the connection', async () => {
  const browser = fakeBrowser({ stuck: true })
  await reader(browser, { closing: 10 }).read('https://a.example/')
  assert.equal(browser.log.disconnected, 1)
})

test('a browser that comes too late is closed as well', async () => {
  const browser = fakeBrowser()
  const slow = { ...browser, connect: () => new Promise((resolve) => setTimeout(() => resolve(browser.connect()), 60)) }
  await assert.rejects(reader(slow, { timeout: 20 }).read('https://a.example/'), code('timeout'))
  assert.deepEqual([browser.log.tabs, browser.log.disconnected], [0, 1])
})

test('one page at a time, and not too many in line', async () => {
  const browser = fakeBrowser()
  const pages = reader(browser, { waiting: 2 })
  const all = await Promise.allSettled(['a', 'b', 'c', 'd'].map((name) => pages.read(`https://${name}.example/`)))
  assert.deepEqual(all.map(({ status }) => status), ['fulfilled', 'fulfilled', 'fulfilled', 'rejected'])
  assert.equal(all[3].reason.code, 'busy')
  assert.equal(browser.log.most, 1)
})

test('a page is kept for a while, and an hour has its limits', async () => {
  const browser = fakeBrowser()
  let time = 0
  const pages = reader(browser, { now: () => time, perHour: 4, perSite: 2, keep: 1_000 })
  await pages.read('https://a.example/1')
  await pages.read('https://a.example/1')
  assert.equal(browser.log.tabs, 1)
  time = 1_000
  await pages.read('https://a.example/1')
  assert.equal(browser.log.tabs, 2)
  await assert.rejects(pages.read('https://a.example/2'), code('limit'))
  await pages.read('https://b.example/')
  await pages.read('https://c.example/')
  await assert.rejects(pages.read('https://d.example/'), code('limit'))
  time = 3_601_000
  await pages.read('https://d.example/')
})

test('nothing is opened while the home network is unknown', async () => {
  const browser = fakeBrowser()
  const ownNetwork = homeNetwork({ run: async () => { throw new Error('no ipconfig') } })
  await assert.rejects(reader(browser, { ownNetwork }).read('https://a.example/'), code('failed'))
  assert.equal(browser.log.tabs, 0)
})

test('the home network is read from Windows and asked once an hour', async () => {
  let runs = 0
  const own = homeNetwork({ now: () => 0, resolver: { resolve4: async () => ['8.8.4.4'] },
    run: async () => ({ stdout: `IPv6 : 2400:cafe:1:2::5\r\n Link-local : fe80::1%12\r\n IPv4 : 192.168.1.2 ${++runs}` }) })
  assert.deepEqual(await own(), { v4: ['8.8.4.4'], v6: ['2400:cafe:1:2::5'] })
  await own()
  assert.equal(runs, 1)
})

test('the Chrome with an account is never chosen', () => {
  const vivaldi = { id: 'v', browser: 'Chrome', email: '' }
  const chrome = { id: 'c', browser: 'Chrome', email: 'someone@example.org' }
  assert.equal(chooseVivaldi([chrome, vivaldi]), vivaldi)
  for (const browsers of [[], [chrome], [vivaldi, { ...vivaldi, id: 'w' }]]) assert.throws(() => chooseVivaldi(browsers), code('no_browser'))
})

test('the bridge needs its token', async () => {
  assert.throws(() => makeServer({ reader: {}, token: '' }))
  const server = makeServer({ reader: reader(fakeBrowser()), token: 'secret' })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  const ask = async (authorization, body) => {
    const answer = await fetch(`http://127.0.0.1:${server.address().port}/page`, { method: 'POST', headers: { authorization }, body })
    return [answer.status, await answer.json()]
  }
  try {
    assert.equal((await ask('Bearer wrong', '{"url":"https://a.example/"}'))[0], 401)
    assert.equal((await ask('Bearer secret', 'x'))[0], 400)
    assert.equal((await ask('Bearer secret', '{"url":"https://a.example/"}'))[1].text, 'the text')
    assert.deepEqual(await ask('Bearer secret', '{"url":"http://127.0.0.1/"}'), [403, { error: 'the address is not on the public internet', code: 'refused_address' }])
  } finally {
    server.close()
  }
})
