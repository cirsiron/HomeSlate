# HomeSlate

**English** | [简体中文](README.zh-CN.md)

**Not another Personal Agent trapped in your phone — a self-hosted Family Agent living in your living room.**

Keep the whole household in sync without learning prompts or opening an app —  
speak to your smart speaker, drop a notification screenshot into chat, glance at the wall tablet, and long-press for 0.5 seconds to check things off.

> **[▶ Try the Live Interactive Demo](https://cirsiron.github.io/HomeSlate/)** — explore both China & Global presets, long-press completion, and the 4-view `/admin` console right in your browser (local state only, no backend required).
>
> 🔌 Give an old tablet + Docker box a second life · 🏠 100% local data · 🛡️ Zero ads, calm design, deterministic safety guardrails

### Why a Family Agent instead of another Personal Agent?

| Dimension | Personal Agent | HomeSlate (Family Agent) |
| --- | --- | --- |
| **Who it serves** | A single user | The whole family (partners, kids, and grandparents at zero learning curve) |
| **Where it lives** | Inside a chat box or browser tab | A permanent 5:7 zero-scroll ambient display in the living room |
| **How info enters** | Opening an app & writing prompts | Voice commands / chat screenshots / `/admin` console & templates |
| **Core value** | Individual typing efficiency | Lowering household coordination friction, missed doses, and nagging |
| **Safety & bounds** | Hallucinations & accidental deletes | LLM handles semantic extraction only; recurrence/lunar/holidays run in deterministic code, with `complete_once` physically separated from `delete_rule` |
| **Local ecosystem** | Generic cloud-first tooling | Local SQLite + Docker + `.ics` feed/import, **bilingual UI (`en`/`zh-CN`)**, **UAPI & Open-Meteo (`°C`/`°F`)**, plus opt-in regional plugins (lunar calendar, holidays/makeup days, solar terms, Xiaoai via Songloft, Feishu bot, meal plan, kid chores) |

## UI Preview

| Living Room Board · Warm Apricot (Light) | Living Room Board · Night Mode (Dark) |
| --- | --- |
| ![Board Light Mode](docs/images/board-light.png) | ![Board Dark Mode](docs/images/board-dark.png) |

| Living Room Board · Global Preset (English · °F) | Console · Plugins Center & Presets |
| --- | --- |
| ![Board Global Preset](docs/images/board-global.png) | ![Admin Plugins Center](docs/images/admin-plugins.png) |

| Console · Items, Templates & Smart Capture | Console · System, Voice & Briefing |
| --- | --- |
| ![Admin Console](docs/images/admin-console.png) | ![Admin System](docs/images/admin-system.png) |

## Built for Real Multi-Generational Households

![5 high-frequency household scenarios and 2 deliberate non-goals](docs/images/scenarios-bento.png)

<details>
<summary>Read text version of the scenarios</summary>

1. **Cross-generational care handoff (never miss or double-dose)**: Track vitamin D3, fever medicine, baby feeds, and blood pressure pills with timestamps and multi-dose counters (`keep_active_on_complete`). Anyone passing by can see whether it was already given and when.
2. **Distilling noisy group chats**: Drop school, daycare, or property-management screenshots into Feishu or `/admin` (including medicine box photos to auto-extract dosage & frequency). Key dates turn straight into a top alert banner or scheduled voice reminder.
3. **Kitchen shortage → phone order relay**: Call out what just ran out (soy sauce, milk, diapers) or tap a customizable 1-click shopping template; the person placing the online order checks the list once and clears it.
4. **Cultural dates, holidays & weather care**: Lunar birthdays, statutory holiday/makeup-workday badges (`休` / `班`), 24 solar terms, and morning cooling (≥ 6°C) / rain banners keep everyone prepared.
5. **Long-cycle home maintenance**: Water filter replacements, AC cleaning, utility payments, pet deworming, and car insurance renewals live quietly on `interval_days` / `monthly` / `yearly` rules until they actually matter.

**What we deliberately do NOT build**: no chore-point gamification or performance tracking between family members; no complex multi-level menus that grandparents will abandon in three days.

</details>

## A Typical Day

![Typical day timeline across family members](docs/images/typical-day-timeline.png)

<details>
<summary>Read text version of the timeline</summary>

- **07:30 · Before heading out (grandparents & kids)**: The tablet wakes up showing weather, any cooling/rain banner, holiday/makeup badges, and today's items. Kids long-press to check off water bottles and vitamins.
- **12:15 · Lunch break (working parents)**: Forward a school notice or medicine box photo into Feishu or `/admin`; check off the groceries requested from home.
- **15:00 · Afternoon at home (elders)**: Scheduled TTS announces medication time; reply by voice or ask *"was blood pressure medicine taken?"* / *"how many feeds today?"* — no phone app needed.
- **19:30 · After dinner (everyone)**: Grandma's lunar birthday countdown and upcoming filter replacement show up cleanly; once the checklist empties, the board becomes an ad-free family photo frame.
- **23:00 · Late night (quiet standby)**: Switches to dark mode and sleeps; runs `00:05` recurrence rotation and `03:00` compressed SQLite backup automatically.

</details>

## Key Features

### Ambient Living Room Board (`/`)
- **Zero-scroll 5:7 layout**: Clock, live weather, solar/lunar date & 24 solar terms (via `calendar-cn` plugin), 7-day calendar strip with statutory holiday/makeup badges (`休`/`班`), countdowns, schedule, and checklist with light/night theme toggle.
- **Bilingual UI (`en` / `zh-CN`)**: Live language switcher on both the board and `/admin` (`?lang=en` / `?lang=zh-CN`, persisted in `localStorage`), defaulting to `APP_LOCALE`.
- **Proactive morning weather banner**: Detects major temperature drops (≥ `6°C` vs yesterday or tomorrow's forecast) and rain/snow during `06:00–12:00`, dismissible in one tap. Supports both **UAPI** (China) and **Open-Meteo** (global free, `°C`/`°F`).
- **Opt-in global & family widgets**: Toggle **Weekly Meal Plan** (today's dinner pill + 7-day modal), **External `.ics` Calendar Import** (read-only Google / iCloud / Outlook / school feeds color-coded by member), and **Kid Chores & Rewards** (star tracking, **off by default** in the China preset) right from the Plugins tab.
- **Completion logs & multi-dose tracking**: Compact "Completed Today" history with `HH:mm` timestamps, relative time, source tags (`Tablet` / `Voice` / `Admin` / `Feishu`), and a full-day timeline modal. Multi-dose items (baby feeding, fever meds) stay on the board and count doses in place.
- **Long-press completion & undo**: Press any entire row for `0.5s` to complete with dual progress feedback (ring + row sweep) and a `5s` undo toast.
- **Home Moments gallery**: Automatically rotates local family photos (default `10s`) when the checklist is cleared, or switches between 3 warm SVG scenes.
- **Real-time SSE sync**: Board, console, plugins, voice, weather, and templates stay in sync instantly with heartbeat watchdog and auto-reconnect.

### Capture & Control (`/admin`)
- **Four-view console**:
  - **Items Console**: Multimodal smart capture (text, school notices, **medicine box photos**), dynamic form, **customizable templates** (collapsed by default — 1-click shopping items + pre-filled maintenance/care presets), completion log timeline with backfill/edit/revert.
  - **Family Album**: Batch/folder import to `./data/album` with adjustable rotation interval.
  - **Plugins Center**: Microkernel registry with **3 one-click family presets** (`China Family`, `Global Family`, `Minimal Core`), toggles for 11 built-in plugins, and inline configuration for `.ics` feeds, weekly meal plans, and kid chores.
  - **System & Voice**: Service health, trigger-word cheatsheet, one-click Songloft Webhook check/register, morning briefing preview, weather cache stats, and `.ics` feed URL.
- **Voice integration (Xiaoai via Songloft, optional)**: Supports **create**, **complete once**, **undo**, **explicit delete rule**, and **read-only queries** (*was X taken? / how many times today? / today's agenda / umbrella needed? / next holiday?*). Falls back to deterministic parsing when no LLM is configured.
- **Feishu bot (optional)**: WebSocket long connection for text & image capture without exposing a public URL.

### Automation & Engineering
- **Morning voice briefing**: Optional daily spoken briefing (`08:30`) combining greeting, holiday/solar term, weather cooling/rain alert, and top event/countdown (idempotent, once per day).
- **Deterministic core**: Recurrence rules, lunar conversion, solar terms, statutory holidays, countdowns, and completion logs all execute in deterministic code.
- **Low-cost global weather cache**: Supports anonymous **UAPI** (China-optimized) and **Open-Meteo** (global, free, no API key) with `°C`/`°F` output. Fetches every `45 min` only during `07:00–23:00` and persists to `data/weather_cache.json`.
- **Standard `.ics` feed & import**: Export a read-only calendar subscription at `/api/calendar.ics`, and optionally sync up to 5 external `.ics` feeds (Google, iCloud, Outlook, school calendars) with member color coding.
- **Single-container self-hosting**: Everything persists under `./data/`, with built-in PWA shell and automated daily backups.

## Microkernel Plugin Registry & Presets

HomeSlate ships with a lightweight `PluginHost` registry (persisted in `app_settings` and broadcast over SSE) so every household enables only the modules it wants. Switch presets or toggle individual plugins anytime in `/admin` → **Plugins**.

### Family Presets

| Preset | Enabled plugins | Best for |
| --- | --- | --- |
| **China Family (`china`, default)** | `calendar-cn`, `weather`, `care-logs`, `home-moments`, `templates`, `morning-briefing`, `voice-xiaoai`, `channel-feishu` | Multi-generational households in China (kid chores OFF by default to avoid friction) |
| **Global Family (`global`)** | `weather`, `home-moments`, `templates`, `ics-import`, `meal-plan`, `kid-chores` | International households using Google/iCloud/Outlook calendars, dinner planning, and kid routines |
| **Minimal Core (`minimal`)** | Core board only (events, checklist, countdowns) | Distraction-free wall calendar |

### Built-in Plugins (11)

| Plugin ID | Category | Default (`china`) | Description |
| --- | --- | --- | --- |
| `calendar-cn` | `locale` | ON | Lunar dates, 24 solar terms, and China statutory holiday/makeup badges (`休`/`班`) |
| `weather` | `widget` | ON | UAPI / Open-Meteo weather with `°C`/`°F` and morning drop/rain banner |
| `care-logs` | `widget` | ON | Timestamped completion logs & multi-dose tracking (`keep_active_on_complete`) |
| `home-moments` | `widget` | ON | Local photo rotation or 3 warm SVG scenes when the checklist is clear |
| `templates` | `productivity` | ON | Collapsible customizable 1-click shopping & long-cycle routine presets |
| `morning-briefing` | `automation` | ON | Daily spoken summary combining weather, holidays/solar terms, and top events |
| `voice-xiaoai` | `channel` | ON | Xiaoai voice commands, read-only queries, and TTS playback via Songloft |
| `channel-feishu` | `channel` | ON | WebSocket long-connection bot for remote text, flyers, and medicine box photos |
| `ics-import` | `calendar` | OFF | Sync read-only external `.ics` feeds with member color coding *(configurable)* |
| `meal-plan` | `family` | OFF | Compact today's dinner pill + 7-day meal plan modal *(configurable)* |
| `kid-chores` | `family` | OFF | Interactive kid routine checklist with star rewards *(configurable)* |

## Quick Start (Docker Recommended)

### Minimal HomeSlate (no smart speaker required)

```bash
cp .env.example .env
docker compose up -d --build
```

### All-in-one with bundled Songloft (Xiaoai voice)

1. Configure `.env`:
   ```dotenv
   SONGLOFT_DOCKER_URL=http://songloft:58091
   SONGLOFT_ADMIN_USERNAME=admin
   SONGLOFT_ADMIN_PASSWORD=change-this-to-a-strong-password
   ```
2. Start both services:
   ```bash
   docker compose --profile songloft up -d --build
   ```
3. Open `http://<LAN-IP>:58091`, enable the MIoT plugin, sign in, create a Personal Access Token, set `SONGLOFT_TOKEN` in `.env`, and re-run `docker compose --profile songloft up -d`.
4. Open `http://<LAN-IP>:8000/admin` → **System & Voice** → click **One-click Register** (`http://homeslate:8000/api/xiaoai/webhook`).

### Local Development (Python 3.12+ / uv / Node.js 20+)

```bash
cp .env.example .env
uv sync --extra dev --extra feishu
cd frontend && npm install && npm run build && cd ..
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Endpoints:
- Tablet Board: `http://<LAN-IP>:8000/`
- Admin Console: `http://<LAN-IP>:8000/admin`
- API Docs: `http://<LAN-IP>:8000/docs`
- Health Check: `http://<LAN-IP>:8000/api/health`
- Calendar Feed: `http://<LAN-IP>:8000/api/calendar.ics`

## One-Shot AI Agent Install Prompt

If you use Claude Code, Codex, Cursor, or Antigravity, paste the prompt in [README.zh-CN.md](README.zh-CN.md#给-ai-agent-的一键安装启动-prompt) (or ask your agent to follow the Docker/local steps above and verify `/api/health`, `/`, `/admin`, `/api/board`, `/api/weather`, and `/manifest.webmanifest`).

## Configuration Overview

All local settings live in `.env` (see [.env.example](.env.example), gitignored):

- **Locale (`APP_LOCALE`)**: Default interface language (`zh-CN` or `en`). Users can override live via the UI switcher or `?lang=en` / `?lang=zh-CN`.
- **LLM (`LLM_API_BASE` / `LLM_API_KEY` / `LLM_MODEL`)**: Any OpenAI-compatible multimodal endpoint. Optional — text capture falls back to deterministic rules when unset; image/medicine-box capture requires a multimodal model.
- **Weather (`WEATHER_*`)**: Choose `WEATHER_PROVIDER=uapi` (China-optimized, anonymous) or `WEATHER_PROVIDER=open-meteo` (global, free, no API key), plus `WEATHER_UNIT=C` or `F`. Set `WEATHER_CITY` / `WEATHER_ADCODE` (UAPI) or `WEATHER_LAT` / `WEATHER_LON` (Open-Meteo) for explicit location; fetches run every `45 min` during `07:00–23:00`. Morning proactive banner uses `WEATHER_ALERT_ENABLED=true`, `WEATHER_ALERT_DROP_C=6` (canonical `°C`), `WEATHER_ALERT_START_HOUR=6`, `WEATHER_ALERT_END_HOUR=12`.
- **Morning briefing (`MORNING_BRIEFING_*`)**: `MORNING_BRIEFING_ENABLED=true`, `MORNING_BRIEFING_HOUR=8`, `MORNING_BRIEFING_MINUTE=30`.
- **Songloft (`SONGLOFT_*`)**: Connects to MIoT plugin for Xiaoai conversation webhooks and TTS playback.
- **Feishu (`FEISHU_*`)**: Optional WebSocket long-connection bot (`uv sync --extra feishu`).
- **Maintenance**: Daily `00:05` rotation, `60s` reminder/weather scan, `03:00` compressed SQLite backup (`BACKUP_KEEP_DAYS=14`), `09:00` Songloft health check (`HEALTH_ALERT_WEBHOOK`).

## Voice Commands (Chinese / Xiaoai)

| Intent | Trigger examples | Behavior |
| --- | --- | --- |
| Create | `看板记一下…` / `家里记一下…` | Parse and create item |
| Complete once | `看板完成了…` / `划掉…` | Logs completion timestamp (`complete_once`); preserves recurring rules |
| Undo | `看板撤销上一条` | Reverts latest action and completion log for that device |
| Delete rule | `看板取消…` / `看板删除…` | Archives recurring rule only when explicitly requested |
| Query (read-only) | `看板查一下…` / `看板降压药吃了吗` / `看板今天喂了几次奶` / `看板今天要带伞吗` / `看板今天放假吗` | Deterministic answer from completion logs, board, weather cache, and holiday calendar |

## Tablet Setup (Fully Kiosk Browser)

For a dedicated wall/desk tablet, **Fully Kiosk Browser** (`de.ozerov.fully`) provides true fullscreen display, scheduled wake/sleep (`07:00–23:00`), optional motion wakeup, and pull-to-refresh.

Detailed step-by-step settings (including Xiaomi HyperOS / Android 14 permissions and Android Chrome PWA notes) are documented in [README.zh-CN.md](README.zh-CN.md#平板端上屏与-fully-kiosk-browser).

## API Summary

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/board` | Aggregated board data (highlights, countdowns, events, lists, `completed_today`, `calendar_days`, `next_solar_term`) |
| `GET` | `/api/items` | List items (`status`, `include_done`, `include_archived`) |
| `POST` | `/api/items` | Create item |
| `PATCH` | `/api/items/{id}` | Update item or status |
| `DELETE` | `/api/items/{id}` | Archive (or `?hard=true` to permanently delete) |
| `POST` | `/api/items/{id}/complete` | Complete once (`?source=tablet\|voice\|admin\|feishu`), returns `undo_token` & log |
| `POST` | `/api/undo/{token}` | Undo action and revert associated completion log |
| `GET` / `POST` | `/api/logs` | Query completion logs (`date`, `days`, `item_id`) or backfill a record |
| `PATCH` / `DELETE` | `/api/logs/{id}` | Edit timestamp/note or revert a completion log |
| `GET` / `PUT` | `/api/templates` | Read or replace custom shopping & maintenance templates |
| `POST` | `/api/templates/reset` | Reset templates to defaults |
| `GET` | `/api/weather` | Read cached weather snapshot & `morning_alert` |
| `GET` | `/api/briefing/preview` | Preview today's spoken morning briefing |
| `GET` | `/api/events` | SSE live sync stream |
| `POST` | `/api/xiaoai/webhook` | Songloft Xiaoai webhook |
| `POST` | `/api/ingest` | Text / image / medicine-box smart capture |
| `GET` / `PUT` | `/api/album/settings` | Family album photos & rotation interval |
| `POST` | `/api/album/photos` | Batch import local photos |
| `DELETE` | `/api/album/photos/{id}` | Delete a photo |
| `GET` | `/api/plugins` | List all built-in plugins, presets, and enabled state |
| `PATCH` | `/api/plugins/{plugin_id}` | Toggle a plugin on or off (broadcasts SSE `plugins_changed`) |
| `POST` | `/api/plugins/preset/{preset_id}` | Apply a family preset (`china`, `global`, `minimal`) |
| `GET` / `PUT` | `/api/plugins/meal-plan` | Read or update the 7-day dinner meal plan |
| `GET` / `POST` | `/api/plugins/kid-chores` | List or add kid chore items |
| `POST` / `DELETE` | `/api/plugins/kid-chores/{id}/toggle` · `/{id}` | Toggle completion/stars or delete a chore |
| `POST` | `/api/plugins/kid-chores/reset-stars` | Reset accumulated star count |
| `GET` / `PUT` | `/api/plugins/ics-import` · `/feeds` | List cached external events or save up to 5 `.ics` feed URLs |
| `POST` | `/api/plugins/ics-import/sync` | Trigger immediate sync of configured `.ics` feeds |
| `GET` | `/api/calendar.ics` | Read-only `.ics` calendar subscription |
| `GET` | `/api/health` | Service, locale, scheduler, LLM, Songloft, and Feishu status |

## Testing & Layout

```bash
uv run pytest -q
cd frontend && npm run build
```

```text
app/
  api/               FastAPI routers (items, logs, plugins, voice, system, templates)
  domain/            Deterministic recurrence, lunar dates, holidays, solar terms, countdowns
  plugins/           Microkernel PluginHost, built-in manifests, and family presets
  services/          LLM, Songloft, voice, query handler, weather (UAPI/Open-Meteo),
                     templates, ics_import, meal_plan, kid_chores, scheduler, Feishu, SSE
  config.py          pydantic-settings configuration
  database.py        SQLite schema, idempotent migrations, backups
  repository.py      Data access layer
  schemas.py         Pydantic schemas
  main.py            App factory, lifespan, static SPA serving
frontend/
  src/components/    Board / Admin / PluginsTab / AlbumImportButton / Icons
  src/hooks/         SSE watchdog & auto-reconnect
  src/i18n.tsx       Typed zh-CN / en locale provider
  src/api.ts         Typed API client
  src/styles.css     Light/night themes & responsive layout
tests/               pytest test suite (53 tests)
deploy/              launchd example
```

## Roadmap

Shipped in v0.2: bilingual UI (`zh-CN` / `en`), global `Open-Meteo` weather (`°C`/`°F`), microkernel `PluginHost` registry with 3 family presets, external `.ics` calendar import, weekly meal plan, and opt-in kid chores.

Next up:
- **External plugin SDK**: Load third-party community plugins via manifest discovery without modifying core code.
- **Home Assistant & presence sensors**: Native mmWave / motion wake triggers and smart home state tiles.
- **Regional voice & chat adapters**: Additional adapters beyond Xiaoai/Songloft and Feishu (e.g., Telegram, WhatsApp, Home Assistant Assist).
- **Parcel pickup code parser**: Auto-extract delivery locker codes from forwarded SMS or chat messages.

## License

[MIT](LICENSE)
