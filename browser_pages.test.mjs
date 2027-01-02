import assert from 'node:assert/strict'
import { test } from 'node:test'
import http from 'node:http'
import net from 'node:net'
import { homeNetwork, makeServer, oneAddress, OwnVivaldi } from './browser_page_bridge.mjs'
import { AddressCheck, guardProxy, isHumanCheck, isPublicAddress, ownNetworkList, PAGE_POLICY, PageReader, parseAddress } from './browser_pages.mjs'

const PUBLIC = '93.184.215.14'
const rest = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
const plenty = () => Infinity
const settle = { every: 1, quiet: 2, most: 60 }
const code = (wanted) => (error) => error.code === wanted || assert.fail(`${error.code}: ${error.message}`)

/** A browser whose tab asks for the given requests, as the real one tells them. */
function fakeBrowser({ hops = [{}], requests = [], content = { title: 't', text: 'the text', links: [] }, hang = false, stuck = false, later = [] } = {}) {
  const log = { sent: [], closed: 0, tabs: 0, atOnce: 0, most: 0, failed: [], continued: [] }
  const newTab = async () => {
    log.tabs += 1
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
    const ask = (event) => paused({ resourceType: 'XHR', ...event, request: { method: 'GET', headers: {}, ...event.request } })
    const visit = async (address, { status = 200, headers = [] } = {}) => {
      const sent = await ask({ resourceType: 'Document', request: { url: address } })
      if (!sent.ok) throw new Error('net::ERR_BLOCKED_BY_CLIENT')
      const answered = await paused({ resourceType: 'Document', request: { url: address, method: 'GET' }, responseStatusCode: status, responseHeaders: headers })
      if (!answered.ok) throw new Error('net::ERR_BLOCKED_BY_CLIENT')
      emit('Network.responseReceived', { type: 'Document', frameId: 'main', response: { url: address, status } })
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
    }
    return { page, cdp, async close() { log.closed += 1; log.atOnce -= 1; if (stuck) await new Promise(() => {}) } }
  }
  return { newTab, log }
}

const NAMES = { 'rebound.example': ['10.0.0.5', PUBLIC], 'home.example': ['2400:cafe:1:9::1'], 'router.example': ['8.8.4.4'], 'nowhere.example': [] }
const getCheck = async () => new AddressCheck({
  own: ownNetworkList({ v4: ['8.8.4.4'], v6: ['2400:cafe:1:2::5'] }),
  lookup: async (host) => (NAMES[host] ?? [PUBLIC]).map((address) => ({ address })),
})
const reader = (browser, more = {}) => new PageReader({ newTab: browser.newTab, getCheck, settle, ...more })

test('a page is read, in a tab that is closed', async () => {
  const browser = fakeBrowser()
  const page = await reader(browser).read('http://dict.example/search?q=⿱山能')
  assert.equal(page.text, 'the text')
  assert.deepEqual([browser.log.tabs, browser.log.closed], [1, 1])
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
    'http://printer.local/', 'http://router.lan/', 'http://10.0.0.1.nip.io/', 'http://user:pw@a.example/', 'http://a.example@127.0.0.1/']) {
    assert.throws(() => parseAddress(address), code('refused_address'), address)
  }
  for (const address of ['http://yedict.com/search/ids?q=⿱山能', 'https://github.com/', 'http://8.8.8.8/']) parseAddress(address)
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
  for (const url of ['http://192.168.1.1/', 'http://rebound.example/', 'file:///etc/passwd']) {
    const browser = fakeBrowser({ hops: [{}, { url }] })
    await assert.rejects(reader(browser).read('https://a.example/'), code('refused_address'), url)
    assert.deepEqual([browser.log.closed, browser.log.continued.length], [1, 1])
  }
})

test('a page that leads inside by script gives no text', async () => {
  const browser = fakeBrowser({ later: ['http://192.168.1.1/'] })
  await assert.rejects(reader(browser).read('https://a.example/'), code('refused_address'))
})

test('the tab only fetches, and only what a text needs', async () => {
  const request = (url, more = {}) => ({ ...more, request: { url, method: more.method ?? 'GET' } })
  const browser = fakeBrowser({ requests: [
    request('https://a.example/api'), request('https://a.example/api', { method: 'POST' }), request('https://a.example/api', { method: 'DELETE' }),
    request('http://192.168.1.1/x'), request('http://router.example/'), request('https://a.example/p.png', { resourceType: 'Image' }),
    request('https://a.example/beacon', { resourceType: 'Ping' }), request('https://a.example/frame', { resourceType: 'Document', frameId: 'inner' }),
  ] })
  await reader(browser).read('https://a.example/')
  assert.equal(browser.log.failed.length, 7)
  assert.equal(browser.log.continued.length, 2)
  const sent = new Map(browser.log.sent)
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
  assert.equal(browser.log.closed, 1)
})

test('a tab that does not close holds nobody up', async () => {
  const browser = fakeBrowser({ stuck: true })
  const pages = reader(browser, { closing: 10 })
  await pages.read('https://a.example/')
  await pages.read('https://b.example/')
  assert.equal(browser.log.closed, 2)
})

test('a tab that comes too late is closed as well', async () => {
  const browser = fakeBrowser()
  const newTab = () => new Promise((resolve) => setTimeout(() => resolve(browser.newTab()), 60))
  await assert.rejects(reader({ newTab }, { timeout: 20 }).read('https://a.example/'), code('timeout'))
  assert.deepEqual([browser.log.tabs, browser.log.closed], [1, 1])
})

test('one page at a time, and not too many in line', async () => {
  const browser = fakeBrowser()
  const pages = reader(browser, { waiting: 2 })
  const all = await Promise.allSettled(['a', 'b', 'c', 'd'].map((name) => pages.read(`https://${name}.example/`)))
  assert.deepEqual(all.map(({ status }) => status), ['fulfilled', 'fulfilled', 'fulfilled', 'rejected'])
  assert.equal(all[3].reason.code, 'busy')
  assert.equal(browser.log.most, 1)
})

test('a page that nobody waits for is given up, in line and in the browser', async () => {
  const browser = fakeBrowser({ hang: true })
  const pages = reader(browser)
  const [first, second] = [new AbortController(), new AbortController()]
  const both = [pages.read('https://a.example/', { signal: first.signal }), pages.read('https://b.example/', { signal: second.signal })].map((page) => assert.rejects(page, code('gone')))
  await rest(10)
  second.abort()
  await both[1]
  assert.deepEqual([browser.log.tabs, browser.log.closed], [1, 0])
  first.abort()
  await both[0]
  assert.deepEqual([browser.log.tabs, browser.log.closed], [1, 1])
})

test('a turn that comes too late is not taken, and the next still waits for the page before', async () => {
  const browser = fakeBrowser({ hang: true })
  const pages = reader(browser, { timeout: 60, patience: 20 })
  const first = assert.rejects(pages.read('https://a.example/'), code('timeout'))
  await assert.rejects(pages.read('https://b.example/'), code('busy'))
  await assert.rejects(pages.read('https://c.example/'), code('busy'))
  await first
  assert.deepEqual([browser.log.tabs, browser.log.most], [1, 1])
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
  await assert.rejects(reader(browser, { getCheck: async () => new AddressCheck({ own: ownNetworkList(await ownNetwork()) }) }).read('https://a.example/'), code('failed'))
  assert.equal(browser.log.tabs, 0)
})

test('the home network is read from Windows and asked anew after ten seconds, once for all', async () => {
  let runs = 0
  let time = 0
  const own = homeNetwork({ now: () => time, resolver: { resolve4: async () => ['8.8.4.4'] },
    run: async () => ({ stdout: `IPv6 : 2400:cafe:1:2::5\r\n Link-local : fe80::1%12\r\n IPv4 : 192.168.1.2 ${++runs}` }) })
  assert.deepEqual(await own(), { v4: ['8.8.4.4'], v6: ['2400:cafe:1:2::5'] })
  await own()
  assert.equal(runs, 1)
  time = 10_000
  await Promise.all([own(), own()])
  assert.equal(runs, 2)
})

/** The proxy, with the internet played by one local server. `reached` lists the addresses that it was led to. */
async function withProxy(run, { slow = 0, mute = false, silence = 1_000 } = {}) {
  const reached = []
  const onward = []
  const site = http.createServer((request, answer) => answer.end(`${request.method} ${request.headers.host} ${request.url}`))
  await new Promise((resolve) => site.listen(0, '127.0.0.1', resolve))
  const reach = ({ host, port, lookup }) => {
    if (net.isIP(host)) reached.push([host, port])
    else lookup(host, { all: true }, (_, found) => reached.push([...found.map(({ address }) => address), Number(port)]))
    onward.push(mute ? new net.Socket() : net.connect(site.address().port, '127.0.0.1'))
    return onward.at(-1)
  }
  const proxy = guardProxy({ getCheck: async () => { await rest(slow); return getCheck() }, reach, silence })
  await new Promise((resolve) => proxy.listen(0, '127.0.0.1', resolve))
  const say = (text) => new Promise((resolve) => {
    let all = ''
    const socket = net.connect(proxy.address().port, '127.0.0.1', () => socket.write(text))
    socket.on('data', (part) => { all += part })
    socket.on('close', () => resolve(all))
    setTimeout(() => socket.end(), 80)
  })
  try {
    await run({ say, reached, onward })
  } finally {
    proxy.close()
    site.close()
  }
}

test('the proxy connects to the addresses it checked', () => withProxy(async ({ say, reached }) => {
  assert.match(await say('GET http://a.example/x?y=1 HTTP/1.1\r\nHost: other.example\r\n\r\n'), /^HTTP\/1\.1 200[^]*GET a\.example \/x\?y=1/)
  assert.match(await say('CONNECT a.example:443 HTTP/1.1\r\nHost: a.example:443\r\n\r\nGET / HTTP/1.1\r\nHost: in.example\r\n\r\n'), /^HTTP\/1\.1 200 Connection[^]*GET in\.example \//)
  assert.match(await say('CONNECT 9.9.9.9:8443 HTTP/1.1\r\nHost: x\r\n\r\n'), /^HTTP\/1\.1 200/)
  assert.deepEqual(reached, [[PUBLIC, 80], [PUBLIC, 443], ['9.9.9.9', 8443]])
}))

test('the proxy lets nothing inside, and sends nothing', () => withProxy(async ({ say, reached }) => {
  for (const to of ['127.0.0.1:8790', 'localhost:80', '[::1]:443', '192.168.1.1:443', '2130706433:80', 'rebound.example:443', 'router.example:443', 'home.example:443',
    'pc.ts.net:443', 'nowhere.example:443', 'a.example@127.0.0.1:443', 'a.example:443/x', '/', '']) {
    assert.doesNotMatch(await say(`CONNECT ${to} HTTP/1.1\r\nHost: a.example\r\n\r\n`), / 200 /, to)
  }
  for (const line of ['GET http://127.0.0.1:8790/', 'GET http://rebound.example/', 'GET http://localhost/', 'POST http://a.example/', 'GET /', 'GET ftp://a.example/', 'GET https://a.example/']) {
    assert.match(await say(`${line} HTTP/1.1\r\nHost: a.example\r\nContent-Length: 0\r\n\r\n`), /^HTTP\/1\.1 403/, line)
  }
  assert.deepEqual(reached, [])
}))

test('the proxy opens nothing for a browser that has gone, and ends a silent connection', async () => {
  const asks = ['GET http://a.example/ HTTP/1.1\r\nHost: a\r\n\r\n', 'CONNECT a.example:443 HTTP/1.1\r\nHost: a\r\n\r\n']
  await withProxy(async ({ say, reached }) => {
    await Promise.all(asks.map(say))
    await rest(200)
    assert.deepEqual(reached, [])
  }, { slow: 200 })
  await withProxy(async ({ say, onward }) => {
    await Promise.all(asks.map(say))
    assert.deepEqual(onward.map(({ destroyed }) => destroyed), [true, true])
  }, { mute: true, silence: 20 })
})

function fakeChromium({ fails = false, stuck = false, never = false, endless = false, slow = 0 } = {}) {
  const log = { started: [], ended: 0, contexts: 0 }
  const launch = async (options) => {
    if (fails) throw new Error('no such file')
    log.started.push(options)
    await rest(slow)
    let on = true
    return {
      isConnected: () => on,
      newContext: async () => { log.contexts += 1; if (never) await new Promise(() => {}); return { newPage: async () => ({}), newCDPSession: async () => ({}), close: () => (stuck ? new Promise(() => {}) : Promise.resolve()) } },
      close: async () => { on = false; log.ended += 1; if (endless) await new Promise(() => {}) },
    }
  }
  return { launch, log }
}

test('Vivaldi starts when it is wanted, without window, port or old profile, and ends when idle', async () => {
  const chromium = fakeChromium()
  const vivaldi = new OwnVivaldi({ memory: plenty, chromium, proxy: 'http://127.0.0.1:1', idle: 30 })
  assert.equal(chromium.log.started.length, 0)
  await (await vivaldi.newTab()).close()
  await (await vivaldi.newTab()).close()
  assert.deepEqual([chromium.log.started.length, chromium.log.contexts, chromium.log.ended], [1, 2, 0])
  const [options] = chromium.log.started
  assert.deepEqual([options.headless, options.chromiumSandbox, options.proxy], [true, true, { server: 'http://127.0.0.1:1', bypass: '<-loopback>' }])
  assert.ok(!('DISPLAY' in options.env) && !('WAYLAND_DISPLAY' in options.env) && options.env.HOME !== process.env.HOME)
  assert.ok(!options.args.some((arg) => /remote-debugging-port|user-data-dir|no-sandbox/.test(arg)))
  await rest(60)
  assert.equal(chromium.log.ended, 1)
  await (await vivaldi.newTab()).close()
  assert.equal(chromium.log.started.length, 2)
  await vivaldi.stop()
})

test('Vivaldi is started anew after an hour, and when a tab is stuck', async () => {
  const chromium = fakeChromium()
  let time = 0
  const vivaldi = new OwnVivaldi({ memory: plenty, chromium, proxy: 'p', now: () => time, longest: 100 })
  await (await vivaldi.newTab()).close()
  time = 100
  await (await vivaldi.newTab()).close()
  assert.deepEqual([chromium.log.started.length, chromium.log.ended], [2, 1])
  await vivaldi.stop()
  const hung = fakeChromium({ stuck: true })
  await (await new OwnVivaldi({ memory: plenty, chromium: hung, proxy: 'p', closing: 10 }).newTab()).close()
  assert.equal(hung.log.ended, 1)
})

test('a Vivaldi that opens no tab is ended, and one that does not end takes the service with it', async () => {
  const never = fakeChromium({ never: true })
  const vivaldi = new OwnVivaldi({ memory: plenty, chromium: never, proxy: 'p', opening: 10, closing: 10 })
  await assert.rejects(vivaldi.newTab(), code('no_browser'))
  assert.deepEqual([never.log.ended, vivaldi.tabs], [1, 0])
  let stuck = 0
  const endless = new OwnVivaldi({ memory: plenty, chromium: fakeChromium({ endless: true }), proxy: 'p', closing: 10, onStuck: () => { stuck += 1 } })
  await (await endless.newTab()).close()
  await endless.stop()
  assert.equal(stuck, 1)
})

test('a page given up during the start leaves one browser, and it still ends when idle', async () => {
  const chromium = fakeChromium({ slow: 40 })
  const vivaldi = new OwnVivaldi({ memory: plenty, chromium, proxy: 'p', idle: 20 })
  const late = vivaldi.newTab().then((tab) => tab.close())
  await rest(5)
  await (await vivaldi.newTab()).close()
  await late
  assert.deepEqual([chromium.log.started.length, vivaldi.tabs], [1, 0])
  await rest(50)
  assert.equal(chromium.log.ended, 1)
})

test('Vivaldi does not start while the memory is short, and a running one goes on', async () => {
  const chromium = fakeChromium()
  let free = 7 * 1024 ** 3 - 1
  const vivaldi = new OwnVivaldi({ chromium, proxy: 'p', memory: () => free })
  await assert.rejects(vivaldi.newTab(), code('no_room'))
  assert.equal(chromium.log.started.length, 0)
  free += 1
  await (await vivaldi.newTab()).close()
  free = 0
  await (await vivaldi.newTab()).close()
  assert.equal(chromium.log.started.length, 1)
  await vivaldi.stop()
})

test('the bridge listens on one address and answers one client', async () => {
  for (const host of ['0.0.0.0', '::', '0:0:0:0:0:0:0:0', '::ffff:0.0.0.0', '2001:db8::1', '', undefined, 'localhost', '*']) assert.throws(() => oneAddress(host), undefined, host)
  assert.equal(oneAddress('100.64.0.1'), '100.64.0.1')
  const server = makeServer({ reader: reader(fakeBrowser()), token: 'secret', allow: '100.64.0.2' })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  try {
    await assert.rejects(fetch(`http://127.0.0.1:${server.address().port}/page`, { method: 'POST', headers: { authorization: 'Bearer secret' }, body: '{"url":"https://a.example/"}' }))
  } finally {
    server.close()
  }
})

test('a Vivaldi that does not start is said to be missing', async () => {
  await assert.rejects(new OwnVivaldi({ memory: plenty, chromium: fakeChromium({ fails: true }), proxy: 'p' }).newTab(), code('no_browser'))
})

test('the bridge needs its token', async () => {
  assert.throws(() => makeServer({ reader: {}, token: '', allow: '127.0.0.1' }))
  for (const allow of [undefined, '', '2001:0db8:0:0:0:0:0:1', 'localhost']) assert.throws(() => makeServer({ reader: {}, token: 'secret', allow }))
  const server = makeServer({ reader: reader(fakeBrowser()), token: 'secret', allow: '127.0.0.1' })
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
