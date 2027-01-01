# gbf_raid_rescue

[简体中文](./README.md) · **English**

## Features

- Listen for 8-character raid IDs in group messages, render cards in the style of the in-game raid list, and send them as PNGs
- Use `@机器人 #救援统计` to view the group’s all-time leaderboard
- Download raid data (titles, thumbnails, and fallback tables) once from the configured server and store it locally
- Without local data, use live game data and thumbnails from the game CDN, keeping the original titles
- Queue raid IDs for processing at a configurable interval, with excess requests waiting in the queue
- Send a card only once per recorded raid ID by default, with an option to generate it again
- Use the included sign-in script to retrieve cookies, the game user ID, and the game version automatically

## Dependencies

- Python 3.11 or later
- NoneBot2 and `nonebot-adapter-onebot` using OneBot V11
- Python packages `httpx` and `Pillow`
- (Optional) Automated sign-in requires `websockets` and a Chromium-based browser (Edge, Chrome, or Chromium)

## Installation

1. Install the dependencies

```bash
pip install httpx pillow
```

2. Install NoneBot2 and the OneBot V11 adapter
3. Copy the `gbf_raid_rescue` directory into the `plugins` directory of your NoneBot project
4. Copy the keys from `.env.example` into the project’s `.env` file
5. Follow “Account setup” below to obtain the cookies and game user ID
6. Fill in the required settings listed in the configuration table
7. Restart NoneBot
8. Send an 8-character raid ID in the group
9. Send `@机器人 #救援统计` in the group to view the leaderboard

## Account setup

1. Run the following from the root of your NoneBot project

```bash
pip install websockets
python plugins/gbf_raid_rescue/setup_account.py
```

2. The script opens a separate browser window and loads the game’s sign-in page
3. Sign in to the game account assigned to this service in that window, without using your regular browser
4. After sign-in, the script automatically reads the cookies, game user ID, and version
5. The script saves the cookie file and writes `RAID_RESCUE_UID`, `RAID_RESCUE_VERSION`, and `RAID_RESCUE_COOKIE_FILE` to the project’s `.env`
6. The script closes the browser and deletes the temporary profile on exit, leaving your regular browser and other accounts signed in there unaffected

## Configuration

### Required (or use the sign-in script to fill these in)

| Key | Description |
| --- | --- |
| `RAID_RESCUE_COOKIE_FILE` | Game cookie file path |
| `RAID_RESCUE_UID` | Game user ID |

### Optional

| Key | Default | Description |
| --- | --- | --- |
| `RAID_RESCUE_DATA_SERVER` | Empty | Remote data server address, e.g. `http://SERVER:9877` |
| `RAID_RESCUE_DATA_KEY_FILE` / `RAID_RESCUE_DATA_KEY` | Empty | Data server key, use either option with the file taking precedence |
| `RAID_RESCUE_DATA_DIR` | `data/gbf_raid_rescue` | Local data directory |
| `RAID_RESCUE_COOKIE_WRITEBACK` | `true` | Write Set-Cookie updates to the cookie file |
| `RAID_RESCUE_VERSION_WRITEBACK` | `true` | Write X-VERSION updates to .env |
| `RAID_RESCUE_SYNC_ON_START` | `false` | Run data sync at startup |
| `RAID_RESCUE_SYNC_FORCE` | `false` | Force a fresh download |
| `RAID_RESCUE_SYNC_TIMEOUT` | `30` | Data download timeout in seconds |
| `RAID_RESCUE_SYNC_CONCURRENCY` | `8` | Concurrent data downloads |
| `RAID_RESCUE_ENABLED` | `true` | Master switch |
| `RAID_RESCUE_GROUPS` | Empty | Enabled group IDs, empty for all groups |
| `RAID_RESCUE_REPEAT_SECONDS` | `60` | Deduplication window in seconds for the same ID in the same group |
| `RAID_RESCUE_SEARCH_SLOTS` | `false` | Scan search slots if the live lists have no match |
| `RAID_RESCUE_VERSION` | Empty | X-VERSION request header, fetched automatically when blank |
| `RAID_RESCUE_TIMEOUT` | `10` | Game request timeout in seconds |
| `RAID_RESCUE_PROCESS_INTERVAL` | `1` | Processing interval between raid IDs in seconds |
| `RAID_RESCUE_REPEAT_CARD` | `false` | Generate another card for a recorded raid ID |
| `RAID_RESCUE_GAME_BASE` | `https://game.granbluefantasy.jp/` | Game site URL |
| `RAID_RESCUE_CDN_BASE` | `https://prd-game-a-granbluefantasy.akamaized.net` | Game asset CDN URL |
| `RAID_RESCUE_USER_AGENT` | Built-in Chrome UA | User-Agent for game requests |
| `RAID_RESCUE_RETRY_ATTEMPTS` | `3` | Maximum attempts for transient network errors, including the first attempt |
| `RAID_RESCUE_RETRY_DELAY` | `1.5` | Retry delay in seconds |
| `RAID_RESCUE_KEEPALIVE_SECONDS` | `30` | HTTP keep-alive in seconds |
| `RAID_RESCUE_HTTP_MAX_CONNECTIONS` | `8` | Maximum connections in the HTTP pool |
| `RAID_RESCUE_ENV_FILE` | Empty | Path to the .env file for X-VERSION updates |
| `RAID_RESCUE_STATS_ENABLED` | `true` | Enable statistics and the leaderboard |
| `RAID_RESCUE_DB_PATH` | `data/raid_rescue.sqlite3` | Statistics database path |
| `RAID_RESCUE_STATS_COMMAND` | `救援统计` | Leaderboard command name |
| `RAID_RESCUE_STATS_ROWS` | `10` | Number of leaderboard rows |
| `RAID_RESCUE_STATS_FONT` | `msyh.ttc` | Leaderboard font file |
| `RAID_RESCUE_AVATAR_URL` | `https://q1.qlogo.cn/g` | QQ avatar endpoint |
| `RAID_RESCUE_AVATAR_SIZE` | `100` | QQ avatar size |
| `RAID_RESCUE_STATS_LAYOUT` | Empty | Leaderboard layout JSON, leave blank for the default layout |
| `RAID_RESCUE_CARD_UI_DIR` | Empty | Card asset directory, leave blank to use the bundled resources |
| `RAID_RESCUE_CARD_FONT` | `msyh.ttc` | Card font file |

## Implementation

### Modules

| File | Responsibility |
| --- | --- |
| `rescue.py` | Plugin entry point, configuration, message handling, deduplication, queue, game API requests, data sync and fallback, statistics and leaderboard commands |
| `card.py` | Raid data, title and thumbnail parsing, game CDN image fallback |
| `raid_painter.py` | Draw raid cards with Pillow and output PNGs |
| `catalog.py` | Read local data (manifest / shared / quests / images) |
| `sync.py` | Fetch data from the server, verify SHA-256, write to a temporary directory and replace the existing directory |
| `stats_db.py` / `storage.py` | SQLite storage and leaderboard queries |
| `stats_card.py` | Leaderboard rendering and column layout |
| `command.py` | `#` command matching |
| `setup_account.py` | Account sign-in script for cookies / UID / version |
| `resources/` | Card background, sprite sheet, and job icons |

### Message processing

```text
Group message
  -> accepts: allowed group, sender other than the bot, text containing an 8-digit hexadecimal raid ID
  -> respond: deduplicate by bot, group, and raid ID within RAID_RESCUE_REPEAT_SECONDS
  -> Enqueue
  -> worker: process entries in order at RAID_RESCUE_PROCESS_INTERVAL intervals
  -> _handle_rescue
       1 Validate the raid ID
       2 Check whether the ID has been recorded
       3 Record stats and fetch live raid data concurrently
       4 Render the card as a PNG
       5 Send the image
```

### Raid ID validation

- Call `POST /quest/battle_key_check` with the cookies, `RAID_RESCUE_UID`, and `X-VERSION`
- On a 409 response indicating an output format issue, retrieve `X-VERSION` from the game homepage and retry once
- If `X-VERSION` is blank, fetch it automatically before the first validation
- Parse `raid_id`, `quest_id`, `quest_type`, `select_bp`, `is_from_party`, and `entry_type` from `redirect`
- On validation failure (error, popup, or unparseable redirect), log “救援校验未完成”

### Fetching live raid data

- Fetch `rest/quest/assist_list/0` and `rest/quest/assist_list/1` concurrently and match by `multi_raid_id`
- At the same time, stream `quest/content/supporter_raid/<raid_id>/...` up to the `prt-supporter-list` marker and parse the truncated response
- Use the matching list entry to generate the card, otherwise parse the page fields
- Optionally set `RAID_RESCUE_SEARCH_SLOTS=true` to scan the user’s search slots as well

### Resolving titles and thumbnails

- Prefer the local catalog, using Chinese titles from `boss_pages`, English fallback data, and the summon name table
- Use the original title from live game data when no translation is available
- Look up the thumbnail by quest_id in the catalog, otherwise download it by asset name from the game CDN and cache it under `cdn/quests` in the data directory
- Keep fallback titles in the original language without translation

### Card rendering

- Load the background, sprite sheet, and job icons from `resources/raid-rescue-game/assets`
- Render in memory with Pillow and output a 606×162 PNG, or 606×192 with a raid comment
- Preload assets and fonts at startup, reuse the cache at runtime, and draw each card on a separate canvas

### Recorded raid IDs and repeat cards

- After successful validation, write to `rescue_codes` and increment `user_quest_counts` if statistics are enabled
- Count only the first occurrence of each raid ID globally, with no extra credit for reposts
- With the default `RAID_RESCUE_REPEAT_CARD=false`, skip card generation for recorded IDs and log the event
- When set to `true`, reposting after the group cooldown generates a card with the current raid status, while statistics still count the ID only once
- With statistics disabled, use an in-memory set of IDs seen by the current process

### Data sync and fallback

- The local data directory contains `manifest.json`, `shared.json`, `quests/`, and `images/quests/`
- When local data is missing or a forced refresh runs at startup, request `manifest`, `shared`, and individual quest files from the data server
- Verify quest files and images against the SHA-256 hashes in the manifest, then replace the original data directory with the temporary directory after all checks pass
- With local data present and no forced refresh, the plugin does not contact the data server at runtime
- Without local data, fall back to live game data and thumbnails from the game CDN

### Statistics and leaderboard

- Recorded fields include group ID, user, raid ID, quest_id, quest title, and time first seen
- `@机器人 #救援统计` shows the top ten users by cumulative count in the current group
- Sort by total count, time the total was first reached, and user ID, with earlier totals winning ties
- Override the leaderboard layout with `RAID_RESCUE_STATS_LAYOUT` JSON (columns, positions, font sizes, and format strings)
- Render the leaderboard with Pillow without a browser

### Sign-in script

- Detect a browser automatically, launch a window with a separate temporary profile, and open the game’s sign-in page
- Leave the regular browser’s debugging port and profile untouched
- Poll `window.Game.userId` to detect successful sign-in
- Read cookies for `granbluefantasy.jp` via CDP, including HttpOnly cookies, and use them to retrieve `X-VERSION`
- Write the cookie file and project `.env`, then close the browser and remove the temporary profile on exit

### Requests and connections

- Game API and data downloads use httpx clients with `trust_env=False`, bypassing system and environment proxy settings
- Game requests reuse a persistent client and keep-alive connections
- Retry transient network failures (disconnects and protocol errors) according to `RAID_RESCUE_RETRY_ATTEMPTS` and `RAID_RESCUE_RETRY_DELAY`
- `RAID_RESCUE_COOKIE_WRITEBACK` and `RAID_RESCUE_VERSION_WRITEBACK` control automatic updates to local files

## Risk notices

### Account restrictions

- The plugin uses game account cookies to request game API endpoints automatically, a form of tab navigation
- Frequent requests, bulk processing, or disabling or shortening the processing interval may trigger risk controls
- Use a separate secondary account and keep the default `RAID_RESCUE_PROCESS_INTERVAL` and retry settings
- Avoid making large numbers of concurrent requests with the same account
- No account issues caused by this behavior have been reported so far, any updates will be posted here

### Credential security

- Treat cookies, `RAID_RESCUE_UID`, and the data server key as account credentials, never commit them to a repository or share them with others
- Restrict local access to `.env` and cookie files and avoid shared directories
- If cookies leak, sign out of the game immediately, obtain new cookies, and replace the cookie file contents
- The sign-in script stores the session in a temporary local browser profile and automatically removes it on exit

### Browsers and automation

- Only the account sign-in script requires a local Chromium-based browser, and card rendering runs without one
- The sign-in script opens a visible browser window for manual sign-in, so run it only in a trusted environment
- Do not modify the script to connect to your regular browser’s debugging port, to avoid interfering with your browsing and accounts

### Data and third parties

- A third party may operate the data server and is responsible for the integrity, availability, and legality of its content
- The data server is an upstream project still under development, its contents are currently private
- Fallback mode uses original titles and thumbnails from the game CDN, with little difference in speed after the first request
- Card assets come from the game client, please do not redistribute them or use them commercially

### Behavior in group chats

- By default, failures are logged without sending error messages to the group
- Raid IDs are processed in queue order with a delay between requests, so do not rely on immediate replies
- Recorded IDs do not produce another card by default, set `RAID_RESCUE_REPEAT_CARD=true` to allow repeat cards
- Each raid ID counts once globally, even when forwarded across groups

## Data and fallback

1. Without local data, use live game data and thumbnails from the game CDN
2. Fallback cards display untranslated in-game titles
3. Fetch fallback thumbnails from the game CDN by asset name and cache them on first use under `cdn` in the data directory
4. To update existing local data, set both `RAID_RESCUE_SYNC_ON_START=true` and `RAID_RESCUE_SYNC_FORCE=true`

## Updating data

> [!CAUTION]
> Sync replaces the entire `RAID_RESCUE_DATA_DIR` and removes its `.old` sibling, so use a dedicated directory

1. Update `manifest.json`, `shared.json`, `quests/`, and `images/` under `rescue_pack` on the server
2. On the client, set `RAID_RESCUE_SYNC_ON_START=true` and `RAID_RESCUE_SYNC_FORCE=true`, then restart NoneBot
3. Set both back to `false` after a successful download

## Troubleshooting

1. For `救援校验未完成`, check cookies, UID, and `RAID_RESCUE_VERSION`
2. For `救援资料拉取失败`, check `RAID_RESCUE_DATA_SERVER`, the key, and the files on the server
3. For `救援卡片生成失败`, check `RAID_RESCUE_CARD_FONT` and the `assets/` directory under `RAID_RESCUE_CARD_UI_DIR`
4. If a card has no title or thumbnail, repeat the data update steps

## License

- The code is licensed under the MIT License, see LICENSE
- Card assets belong to their respective copyright holders and are excluded from this license

## Security reminders

- Do not commit or distribute cookies, `RAID_RESCUE_UID`, or the data server key
- The sign-in script uses a separate temporary browser profile without affecting your regular browser or other accounts
- Check the permitted uses of card assets before distribution

### Disclaimer

- This project is for learning and personal use only and is unaffiliated with the game and platform operators
- The plugin developer assumes no responsibility for any consequences of using this project
