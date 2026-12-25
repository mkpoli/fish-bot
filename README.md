# fish-bot (大肥魚)

Community Matrix bot and companion worker suite (`fish_bot.py`, `pr_worker.py`, `bookget_worker.py`, `agent_coord.py`, `han2ids_bridge.py`, `codex_vision_bridge.py`) serving the Glyph Atlas and Philology community across Matrix, Discord, Telegram, QQ, and IRC bridges.

## Development

`fish_bot.py` uses only the Python standard library at runtime (Python 3.11+).

```sh
uv run pytest -q
```

## Issues

People ask 大肥魚 for an issue in their own words. She opens it at once; when she is unsure, she asks one question and a plain answer (「好」, 「不用」) settles it. After half an hour the answer has to name her or reply to her; after a day the question lapses. `!fish` only calls her, like her name.

## Posts by agents

Agents post on the same account with [fish-say](https://github.com/mkpoli/fish-say). When its listener runs, their posts carry `io.github.mkpoli.fish_say.relay`. A direct reply to such a post waits up to 15 seconds for a reaction on it carrying `io.github.mkpoli.fish_say.receipt`:

- With the reaction, the agent has the message. 大肥魚 says once an hour per person that it was passed on, and leaves the answer to the agent.
- Without it, she answers as usual.

## Deployment

- `fish-bot.service` runs `/opt/fish-bot/fish_bot.py` with `/etc/fish-bot/config.toml` and `/var/lib/fish-bot/`.
- The data files `unicode-18.0.0.json.gz`, `ids-corpus.tsv.gz` and `ucv-parts.json` stand beside `fish_bot.py`.
- Copy `config.example.toml` to `/etc/fish-bot/config.toml` and provision secret files with mode `0640` (`root:fish-bot`).
- Run `python3 fish_bot.py --config /etc/fish-bot/config.toml --check` before restarting `fish-bot.service`.
