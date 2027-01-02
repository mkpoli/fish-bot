# fish-bot (大肥魚)

Community Matrix bot and companion worker suite (`fish_bot.py`, `bookget_worker.py`, `han2ids_bridge.py`, `codex_vision_bridge.py`, `browser_page_bridge.mjs`) serving the Glyph Atlas and Philology community across Matrix, Discord, Telegram, QQ, and IRC bridges.

## Development

`fish_bot.py` uses only the Python standard library at runtime (Python 3.11+).

```sh
uv run pytest -q
node --test
```

## Issues

People ask 大肥魚 for an issue in their own words. She opens it at once; when she is unsure, she asks one question and a plain answer (「好」, 「不用」) settles it. After half an hour the answer has to name her or reply to her; after a day the question lapses. `!fish` only calls her, like her name.

Her token opens issues in `github.repo` only. For the other repositories she sends an event of type `io.github.mkpoli.fish_say.issue`; the listener of fish-say on the maintainer's computer opens the issue there and answers with `io.github.mkpoli.fish_say.issue_state`. While that computer is off the request waits, and the room gets the number when it comes. Members are not named in an issue.

On a member's word she also changes what stands already: title, text and labels of an issue she wrote, one of her comments, closing and opening again. She asks for it with an event of type `io.github.mkpoli.fish_say.issue_change`, and the listener answers with `io.github.mkpoli.fish_say.issue_change_state` and the link. A text of somebody else, or one that was changed by hand since, stays as it is.

Verse of hers goes out only when `verse.py` passes it: 絕句, 律詩, 對句 and 古詩 by the sounds of the 《廣韻》, 俳句, 시조, lục bát and English by their own count and rhyme. `make_verse_usage.py` builds `verse-usage.json.gz` and `verse-lines.bin` from han-variants and the Tang part of [chinese-poetry](https://github.com/chinese-poetry/chinese-poetry) (MIT).

What she says about the 《廣韻》 (volume, rhyme, 反切) is held against `guangyun.json.gz` before it is sent. `make_guangyun.mjs` builds that file from the tables of nk2028.

Pages of the project's own sites are read as a visitor sees them, with the filters in the address. Sites whose server sends whole pages are fetched directly. With `read_own_pages = true` the others are asked for with an event `io.github.mkpoli.fish_say.look`, and the listener of fish-say opens them in a headless browser and answers with the text. Without an answer it uses what the server sends, marked as incomplete, and notes the wish when that is too little.

With `tell_dianxia = true` a member's matter can go to 殿下 in private. The bot writes it into its own account data (`io.github.mkpoli.fish_say.tell`), which no room gets; the listener of fish-say sends it and notes in `io.github.mkpoli.fish_say.told` what has arrived. The receiver and the key are known to the listener alone.

With `job_progress = true` she says how far a job of the agents is. The listener writes one line per job into `io.github.mkpoli.fish_say.jobs`; a line older than two hours is asked about by an event `io.github.mkpoli.fish_say.progress`, and the answer comes in `io.github.mkpoli.fish_say.progress_state`. News on a job comes in the same event with `news: milestone` and is posted once per room: a copy within 12 hours of the first stays out, and so does a `sent` line on something the room has already been given.

## Pages that a plain fetch cannot show

With `[page_browser]` set, a page is read once more by `browser_page_bridge.mjs` (Node 22 or later) when it is blank, needs JavaScript, shows a check for humans, answers 403/406, or lacks the word given in `find`. The bridge runs on the maintainer's computer and starts a Vivaldi of its own: the Linux build, without a window, with a new empty profile at each start and a fresh context for each page. It starts when a page is wanted and ends after five idle minutes. The Vivaldi of the desktop is never touched. `fetch_vivaldi.sh` brings the browser; `browser-page-bridge.service` is the user unit, and its token file is required. `~/.config/browser-page-bridge.env` names the one address it listens on (`BRIDGE_HOST`) and the one client it answers (`BRIDGE_ALLOW`). `systemctl --user disable --now browser-page-bridge` turns it off, `enable --now` turns it on.

The members choose the addresses, so `browser_pages.mjs` holds these limits:

- Every connection of the browser goes through a proxy. It looks the name up, refuses it when one of its addresses is not public, and connects to the addresses it checked. The public addresses of the home network count as private; they are asked anew every ten seconds, so a changed one is unknown for that long.
- Only GET goes out of a page. Frames, workers, sockets, forms, new windows and downloads are blocked, and nothing is clicked or typed.
- A check for humans ends the reading. The browser keeps its own name (`HeadlessChrome`), so a site can tell it from a person and refuse it.
- One page at a time, 50 seconds for a page once its turn has come, 30 pages an hour, 8 of them from one site. An answer is kept for ten minutes.
- Bridge, proxy and browser share 1.5 GB of memory. The browser does not start while less than 7 GB of the computer are available.

When the page does not open there, 大肥魚 says so.

## Posts by agents

Agents post on the same account with [fish-say](https://github.com/mkpoli/fish-say). When its listener runs, their posts carry `io.github.mkpoli.fish_say.relay`. A direct reply to such a post waits up to 15 seconds for a reaction on it carrying `io.github.mkpoli.fish_say.receipt`:

- With the reaction, the agent has the message. 大肥魚 says once an hour per person that it was passed on, and leaves the answer to the agent.
- Without it, she answers as usual.

A message that is no reply to such a post can still go on with it: a reply further down its thread, a picture sent soon after, or a line that points back (「根據我剛發的」) or names the same 《work》. When an agent answered that person in the room within the last half hour, 大肥魚 sends an event `io.github.mkpoli.fish_say.handover` with the IDs of the message and the post, and waits for the same reaction. If the agent then posts no answer within ten minutes, she answers after all.

## Model providers (`fish-brain`)

Model routing and provider plugins live in `fish_brain.py`. By default, only DeepSeek (`deepseek-flash`) is enabled and Gemini (`gemini-helium` / Hydrogen) is disabled (`enabled = false`).

Configure providers, priority order, per-task overrides, and external plugins under `[brain]` in `config.toml` (top-level `[deepseek]` and `[gemini]` tables are also supported). External plugins can be loaded via `brain.plugins = ["my_pkg.plugin:register"]` or Python entry points in the `fish_brain.plugins` group.

## Deployment

- `fish-bot.service` runs `/opt/fish-bot/fish_bot.py` with `/etc/fish-bot/config.toml` and `/var/lib/fish-bot/`.
- Copy `config.example.toml` to `/etc/fish-bot/config.toml` and provision secret files with mode `0640` (`root:fish-bot`).
- Run `python3 fish_bot.py --config /etc/fish-bot/config.toml --check` before restarting `fish-bot.service`.
