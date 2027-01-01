# HomeSlate

[English](README.md) | **简体中文**

**不是装在手机里的 Personal Agent，而是住在客厅里的 Family Agent。**

让全家人不用学 Prompt、不用打开 App，就能同频日程、提醒与生活瞬间——  
随口喊一声小爱、飞书甩张通知/药盒截图、路过客厅扫一眼并长按半秒销项。

> **[▶ 在线交互式 Demo 立即体验](https://cirsiron.github.io/HomeSlate/)** — 无需部署，直接在浏览器体验中国/海外双预设、长按 0.5 秒销项与四视图 `/admin` 控制台（数据仅存本地浏览器）。
>
> 🔌 闲置旧平板 + 局域网 Docker 即可跑起来 · 🏠 数据全留在家 · 🛡️ 无广告、不抢注意力、确定性防误删

### 为什么是 Family Agent，而不是又一个 Personal Agent？

| 维度 | Personal Agent | HomeSlate（Family Agent） |
| --- | --- | --- |
| **服务对象** | 单个用户 | 一家人（夫妻、老人、孩子都能零门槛看到） |
| **存在方式** | 锁在对话框 / 浏览器标签页里 | 常驻客厅的 5:7 环境看板，抬头即知 |
| **录入方式** | 自己打开 App 写 Prompt | 小爱语音随口说 / 飞书发文字或截图 / `/admin` 控制台与模板 |
| **核心价值** | 提升个人效率 | 降低全家沟通摩擦、忘记成本与反复催促 |
| **可控与边界** | 易产生幻觉、误操作 | LLM 只做语义提取；农历/节气/调休/周期/倒计时全走确定性代码，`销项` 与 `删除规则` 物理分离 |
| **本地生态** | 英文社区与云服务为主 | 本地 SQLite + Docker + `.ics` 导出/导入、**中英双语界面**、**UAPI / Open-Meteo 天气（`°C`/`°F`）**，以及按需开关的微内核插件（农历/节气/调休、小爱语音、飞书长连接、晚餐菜单、儿童打卡等） |

## 界面预览

| 客厅看板 · 微暖杏浅色 | 客厅看板 · 夜间护眼暗色 |
| --- | --- |
| ![客厅看板浅色模式](docs/images/board-light.png) | ![客厅看板暗色模式](docs/images/board-dark.png) |

| 客厅看板 · 海外家庭预设（英文 · °F） | 控制台 · 插件中心与家庭预设 |
| --- | --- |
| ![客厅看板海外预设](docs/images/board-global.png) | ![控制台插件中心](docs/images/admin-plugins.png) |

| 控制台 · 事项控制台与常用模板 | 控制台 · 系统、小爱与晨间播报 |
| --- | --- |
| ![控制台事项管理](docs/images/admin-console.png) | ![控制台系统与小爱](docs/images/admin-system.png) |

## 为中国家庭而设计

![为中国家庭设计的 5 个高频刚需场景与我们刻意不做的 2 件事](docs/images/scenarios-bento.png)

<details>
<summary>查看文字版场景说明</summary>

1. **跨代际健康与看护交接（防漏 · 防重）**：维生素 D3、退烧药、宝宝喂奶、老人降压药支持留痕时间戳与一天多次计次（`keep_active_on_complete`），全家人扫一眼或张嘴问小爱就知道喂没喂、上次几点。
2. **微信群通知与药盒的信息脱水**：物业停水、学校材料、社区疫苗或药盒照片甩给飞书机器人或 `/admin`，自动提炼时间、剂量与频次，顶上客厅横幅或开启多次计次提醒。
3. **厨房缺货 → 手机下单接力**：做饭时喊「看板记一下买生抽、纸尿裤」，或在后台「常用模板」一键添加，自动进入右侧常驻清单，下班一次买完销项。
4. **农历人情、调休节气与长辈关怀**：长辈农历生日、7 日日历 `休`/`班` 调休角标、二十四节气、早间降温（≥ 6°C）与降雨强提醒。
5. **长周期隐性资产维护**：净水器滤芯、空调清洗、车险年检、驱虫与缴费，托管给内置模板和 `interval_days` / `monthly` / `yearly` 重复规则，平时不打扰、到期自动浮现。

**我们刻意不做**：不做「家务积分 / 打卡考核」；不强求老人操作复杂交互。

</details>

## 典型的一天

![典型的一天：全家零门槛同频时间轴](docs/images/typical-day-timeline.png)

<details>
<summary>查看文字版时间轴</summary>

- **07:30 · 出门前（老人 & 孩子）**：旧平板准时亮屏，看到天气、降温/降雨顶部提醒、`休`/`班` 调休与节气；孩子长按半秒划掉「带水壶」「吃维生素」。
- **12:15 · 午休时（职场父母）**：家长群通知或药盒照片甩给飞书机器人，家里客厅屏立刻同步；顺手下单厨房喊进来的买菜清单。
- **15:00 · 下午在家（居家老人）**：小爱播报「该吃降压药了」，随口喊一句完成，或问一句「看板降压药吃了吗」「看板今天喂了几次奶」。
- **19:30 · 晚饭后（全家人）**：看到「5 天后奶奶农历生日」「净水器快换滤芯」；待办清空后自动轮播居家照片。
- **23:00 · 深夜（自动值守）**：自动切入夜间护眼暗色并息屏；凌晨 00:05 轮转周期任务（保留历史留痕），03:00 自动压缩备份数据库。

</details>

## 核心功能

### 客厅看板
- **单屏零滚动布局**：5:7 双栏横屏设计，集成时钟、实时天气、公农历与二十四节气（`calendar-cn` 插件）、7 日日历（含法定节假日 `休` / 调休 `班` 角标）、倒计时、日程与常驻清单，支持强提醒横幅与昼夜主题切换。
- **中英双语切换（`zh-CN` / `en`）**：看板与 `/admin` 均支持实时切换语言（支持 `?lang=en` / `?lang=zh-CN`，结果保存在 `localStorage`），默认由 `APP_LOCALE` 控制。
- **早间天气主动关怀**：`06:00–12:00` 自动检测大幅降温（≥ `6°C`）或雨雪并在顶部展示可关闭强提醒横幅。支持 **UAPI**（国内）与 **Open-Meteo**（全球免费，`°C`/`°F`）。
- **按需扩展的家庭插件**：可在后台「插件中心」按需启用 **本周晚餐菜单**（今日晚餐胶囊 + 7 日菜单弹窗）、**外部 `.ics` 订阅导入**（Google / iCloud / Outlook / 学校课表按成员分色展示）与 **儿童习惯与星星激励**（中国家庭预设默认关闭）。
- **已销项留痕与多次计次**：「今日安排」内嵌紧凑「今日已完成」区与完整时间线弹窗，展示 `HH:mm`、相对时长、来源角标（`平板`/`小爱`/`后台`/`飞书`）；喂奶/用药等开启「一天多次记录」后原位保留不消失并自动计次。
- **手势销项与撤销**：任意整行长按 0.5 秒完成，底部提供 5 秒撤销条。
- **居家瞬间相册**：清单清空后自动轮播家庭照片（默认 10 秒，可调间隔），也可切换 3 套暖调矢量场景。
- **多端实时同步**：看板、后台、插件状态、语音、天气与模板通过 SSE 即时推送，断线重连后自动校准。

### 多入口录入
- **管理控制台（`/admin`）**：四视图覆盖「事项控制台」（图文/药盒智能录入 + 动态表单 + **默认收起、可自定义替换的常用模板** + **留痕记录补录/改时间/撤销**）、「家庭相册」（批量/文件夹导入）、「**插件中心**」（3 大家庭预设 + 11 个内置插件开关 + `.ics`/菜单/打卡配置）与「系统与小爱」（服务状态、触发词速查、**晨间播报预览**、Webhook 一键注册）。
- **小爱语音联动（可选）**：通过 Songloft 接入，支持新增、仅本次销项、撤销上一条、显式取消重复规则以及**只读查询**（吃药了吗/喂了几次奶/今天还有什么事/要带伞吗/放假吗）；未配 LLM 时自动回退到规则解析。
- **飞书机器人（可选）**：WebSocket 长连接收发文字与图片，无需公网回调地址。

### 自动化与集成
- **低耗全球天气**：支持 **UAPI**（国内免注册）与 **Open-Meteo**（全球免费免 Key）及 `°C`/`°F` 单位，默认 `07:00–23:00` 每 45 分钟拉取并本地缓存，其余时段不请求。
- **晨间一句语音简报**：默认 `08:30`（`MORNING_BRIEFING_ENABLED=true`）汇总节日/调休/节气、天气降温降雨与今日重点日程，按日幂等只播报一次。
- **定时播报与巡检**：到点 TTS 语音提醒、每日 `00:05` 自动轮转（保留 `completion_logs` 留痕）、SQLite 定时压缩备份及 Songloft 登录态巡检。
- **标准日历订阅与导入**：提供只读 `.ics` 订阅源（`/api/calendar.ics`），并可通过 `ics-import` 插件只读同步最多 5 个外部日历源。

### 工程特点
- **微内核插件体系**：`PluginHost` 注册表将开关与配置存储在 `app_settings`，通过 SSE 实时同步前后端，支持 3 套家庭预设一键切换。
- **确定性核心**：SQLite 轻量模型，周期规则、公农历、节气、调休与倒计时均由确定性代码计算，LLM 仅做语义提取且不可用时可降级。
- **安全护栏**：`complete_once` 与 `delete_rule` 物理分离，语音去重并支持撤销，避免误删重复规则。
- **轻量自托管**：单容器 Docker 部署，数据全部落盘 `./data/`，内置 PWA 离线外壳与中英双语文档。

## 微内核插件体系与家庭预设

进入 `/admin` → **「插件中心」** 即可一键切换家庭预设或单独开关 11 个内置插件（状态即时通过 SSE 同步到客厅看板）：

### 三大家庭预设

| 预设 | 默认开启插件 | 适用场景 |
| --- | --- | --- |
| **中国家庭推荐（`china`，默认）** | `calendar-cn`、`weather`、`care-logs`、`home-moments`、`templates`、`morning-briefing`、`voice-xiaoai`、`channel-feishu` | 多代同堂中国家庭（默认关闭打卡积分避免内耗） |
| **海外家庭推荐（`global`）** | `weather`、`home-moments`、`templates`、`ics-import`、`meal-plan`、`kid-chores` | 使用 Google / iCloud / Outlook 日历、周菜单与儿童习惯打卡的家庭 |
| **极简纯净模式（`minimal`）** | 仅保留核心看板（日程 + 清单 + 倒计时） | 纯净低干扰壁挂日历 |

### 内置插件清单（11 个）

| 插件 ID | 分类 | `china` 默认 | 功能说明 |
| --- | --- | --- | --- |
| `calendar-cn` | `locale` | 开启 | 农历日期、二十四节气倒计时与法定节假日「`休` / `班`」调休角标 |
| `weather` | `widget` | 开启 | UAPI / Open-Meteo 天气（`°C`/`°F`）与早间降温/降雨强提醒 |
| `care-logs` | `widget` | 开启 | 当日已完成留痕时间戳与一天多次计次（`keep_active_on_complete`） |
| `home-moments` | `widget` | 开启 | 清单清空后自动轮播本机照片或 3 套暖调矢量场景 |
| `templates` | `productivity` | 开启 | 默认收起、可自定义替换的一键采购与长周期维护模板 |
| `morning-briefing` | `automation` | 开启 | 每日早晨汇总天气、节日/节气与重点待办并语音播报一次 |
| `voice-xiaoai` | `channel` | 开启 | 通过 Songloft 接收小爱语音指令、只读查询与 TTS 播报 |
| `channel-feishu` | `channel` | 开启 | 飞书 WebSocket 长连接机器人，收发文字、通知截图与药盒照片 |
| `ics-import` | `calendar` | 关闭 | 只读同步外部 `.ics` 订阅源并按成员分色展示 *(可配置)* |
| `meal-plan` | `family` | 关闭 | 看板今日晚餐胶囊 + 7 日晚餐菜单弹窗 *(可配置)* |
| `kid-chores` | `family` | 关闭 | 儿童习惯打卡与星星激励计数 *(可配置)* |

## 给 AI Agent 的一键安装启动 Prompt

如果你使用 Claude Code、Codex、Cursor、Antigravity 等 AI 编程助手，可以直接把下面整段复制到对话框，让它自动完成安装、启动与验证：

```markdown
请帮我在当前机器上安装并启动 HomeSlate（家庭公告栏与智能提醒系统）。

执行步骤：
1. 环境检查：确认当前在 HomeSlate 项目根目录；检查是否安装 Docker 与 Docker Compose（优先用 Docker 部署），以及端口 8000（和可选的 58091）是否被占用。若无 Docker，则检查 Python 3.12+、uv 和 Node.js 20+ 改用本机启动。
2. 准备配置文件：
   - 如果不存在 .env，执行 `cp .env.example .env`（切勿覆盖已有 .env 或打印任何密钥）。
   - 如果不存在 ./data/family_profile.yaml 且使用 Docker 部署，可执行 `mkdir -p data && cp -n family_profile.example.yaml data/family_profile.yaml`（若已有 ./family_profile.yaml 则优先复制它）。
3. 询问我的可选需求（如果我没提前说明，直接用默认最小可用模式先启动，再告知我后续可补配）：
   - 是否需要同时启动内置 Songloft（用于小爱音箱语音录入和 TTS 播报）：
     - 需要且无现成 Songloft：在 .env 中设置 `SONGLOFT_DOCKER_URL=http://songloft:58091` 和强密码 `SONGLOFT_ADMIN_PASSWORD`，启动时加 `--profile songloft`。
     - 宿主机已有 Songloft：保持默认 `host.docker.internal:58091`（Docker）或 `127.0.0.1:58091`（本机）。
     - 暂不需要：直接默认模式启动。
   - 是否需要固定天气城市或切换海外天气源：默认 `WEATHER_PROVIDER=uapi`（国内免注册）；若走代理或出口 IP 在海外，可填 `WEATHER_CITY` / `WEATHER_ADCODE`，或改用 `WEATHER_PROVIDER=open-meteo`（配合 `WEATHER_LAT` / `WEATHER_LON` 与 `WEATHER_UNIT=C|F`）。
   - 若需要默认英文界面，可设置 `APP_LOCALE=en`。
   - 若 8000 端口被占用，改用 `HOST_PORT=<空闲端口>` 并告知我实际访问端口。
4. 安装与启动：
   - Docker 模式（推荐）：
     - 默认：`docker compose up -d --build`
     - 含内置 Songloft：`docker compose --profile songloft up -d --build`
   - 本机模式（无 Docker）：
     - `uv sync --extra feishu`
     - `cd frontend && npm ci && npm run build && cd ..`
     - 后台或前台启动：`uv run uvicorn app.main:app --host 0.0.0.0 --port 8000`
5. 验证启动结果：
   - 调用 `GET http://127.0.0.1:<端口>/api/health`，确认返回 `status: "ok"` 且 `scheduler_running: true`。
   - 检查 `/`, `/admin`, `/api/board`, `/api/weather`, `/manifest.webmanifest` 均返回 200。
   - 不要为了测试天气反复请求外部接口（`/api/weather` 只读本地缓存）。
6. 完成后向我汇报：
   - 局域网访问地址：平板看板 `http://<局域网IP>:<端口>/`、管理后台 `http://<局域网IP>:<端口>/admin`、健康检查与 `.ics` 日历订阅地址。
   - 若启用了内置 Songloft，提醒我去 `http://<局域网IP>:58091` 登录并启用 MIoT 插件、绑定小米账号、生成 Personal Access Token 填入 `.env` 的 `SONGLOFT_TOKEN` 后重启容器，再到 `/admin` 的「系统与小爱」页点击「一键注册」Webhook（Compose 同网地址为 `http://homeslate:8000/api/xiaoai/webhook`）。
   - 平板上屏提示：长期亮屏推荐 Fully Kiosk Browser；若用 Android Chrome 安装 PWA 且走局域网 HTTP，需在 `chrome://flags/#unsafely-treat-insecure-origin-as-secure` 填入 `http://<局域网IP>:<端口>` 并重启 Chrome（小米 HyperOS 需允许后台弹出界面与通知）。
```

## 快速开始

需要 Python 3.12+、[uv](https://docs.astral.sh/uv/)、Node.js 20+。

```bash
cp .env.example .env
uv sync --extra dev --extra feishu
cd frontend && npm install && npm run build && cd ..
```

启动方式见下一节。如果不手动复制 `family_profile.yaml`，服务首次启动会从 `family_profile.example.yaml` 生成本地文件。它同样被 `.gitignore` 忽略。

## 启动服务

在项目根目录执行：

```bash
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

看到 `Uvicorn running on http://0.0.0.0:8000` 即启动成功。按 `Ctrl+C` 停止前台服务。

另开一个终端验证：

```bash
curl http://127.0.0.1:8000/api/health
```

浏览器打开：

- 平板看板：`http://<服务器局域网IP>:8000/`
- 管理后台：`http://<服务器局域网IP>:8000/admin`
- API 文档：`http://<服务器局域网IP>:8000/docs`
- 健康检查：`http://<服务器局域网IP>:8000/api/health`

需要关闭终端后继续常驻运行，使用下面的 [7×24 常驻部署](#724-常驻部署nas--linux--mac)（Docker / NAS / Linux / Mac）。

## 配置

所有本地配置放在 `.env`，模板见 `.env.example`。`.env` 不会提交。

### LLM 与药盒识别

填写任意 OpenAI-compatible 多模态接口即可启用 LLM 清洗与图片/药盒识别：

```dotenv
LLM_API_BASE=https://api.example.com/v1
LLM_API_KEY=
LLM_MODEL=
```

未配置 `LLM_API_BASE` / `LLM_MODEL` 时：

- 文字语音和 `/api/ingest` 使用确定性解析，常见中文日期、周期、农历、查询和销项口令可正常工作
- 图片录入会返回 `503`，因为图片识别必须依赖多模态模型

`family_profile.yaml` 会作为家庭常识上下文注入 Prompt，不进入数据库。

### 界面语言

```dotenv
APP_LOCALE=zh-CN  # 可选 zh-CN | en；看板与 /admin 仍可随时手动切换或用 ?lang=en 覆盖
```

### 天气与早间关怀（UAPI / Open-Meteo）

默认使用免费免注册的 [UAPI 天气接口](https://uapis.cn/api/v1/misc/weather)（国内推荐）；海外家庭也可切换为免费的 **Open-Meteo**（同样无需 Key）：

```dotenv
WEATHER_ENABLED=true
WEATHER_PROVIDER=uapi  # uapi | open-meteo
WEATHER_UNIT=C         # C | F
WEATHER_LAT=           # Open-Meteo 可选显式纬度
WEATHER_LON=           # Open-Meteo 可选显式经度
WEATHER_CITY=          # UAPI 可选显式城市
WEATHER_ADCODE=        # UAPI 可选显式行政区码
WEATHER_REFRESH_MINUTES=45
WEATHER_ACTIVE_START_HOUR=7
WEATHER_ACTIVE_END_HOUR=23
WEATHER_ALERT_ENABLED=true
WEATHER_ALERT_DROP_C=6
WEATHER_ALERT_START_HOUR=6
WEATHER_ALERT_END_HOUR=12
```

- 默认 `07:00–23:00` 每 45 分钟查询一次，其余时段完全不请求。
- 结果持久化缓存至 `data/weather_cache.json`（内部统一存 `°C` 以保证降温对比稳定，输出时按 `WEATHER_UNIT` 转换），前端 `/api/weather` 与刷新页面只读缓存。
- **定位提醒**：UAPI 默认按服务器出口 IP 自动定位；如果机器走了代理或出口 IP 位于海外导致城市不准，请显式填写 `WEATHER_CITY`（如 `北京市`）或 `WEATHER_ADCODE`（如 `110105`）。

### 晨间语音简报

```dotenv
MORNING_BRIEFING_ENABLED=true
MORNING_BRIEFING_HOUR=8
MORNING_BRIEFING_MINUTE=30
```

按日幂等只播报一次，汇总节日/调休/节气、降温降雨预警与今日重点日程；后台「系统与小爱」可实时预览播报文案。

### Songloft

```dotenv
SONGLOFT_BASE_URL=http://127.0.0.1:58091
SONGLOFT_TOKEN=
SONGLOFT_TTS_PATH=/api/v1/jsplugin/miot/mina/tts
SONGLOFT_HEALTH_PATH=/api/v1/jsplugin/miot/mina/devices
SONGLOFT_WEBHOOK_PATH=/api/v1/jsplugin/miot/conversation/webhooks
SONGLOFT_ACCOUNT_ID=
SONGLOFT_DEVICE_ID=
```

在 Songloft 的 MIoT 插件“对话监听”中开启受管设备后，直接打开 `/admin` → **「系统与小爱」** → **「Webhook 一键注册 / 检测」**。

## 小爱语音口令

| 意图 | 触发词 | 行为 |
| --- | --- | --- |
| 新增 | `看板记一下…` / `家里记一下…` | 解析并创建事项 |
| 销项 | `看板完成了…` / `划掉…` | 仅本次 `complete_once` 并写入留痕；多次计次事项播报时间与今日第 N 次 |
| 撤销 | `看板撤销上一条` | 撤销该设备上一条记录并回滚留痕 |
| 取消规则 | `看板取消…` / `看板删除…` / `家里取消…` | 只有明确说取消/删除才 `delete_rule`，归档规则 |
| 只读查询 | `看板查一下…` / `看板降压药吃了吗` / `看板今天喂了几次奶` / `看板今天要带伞吗` / `看板今天放假吗` | 确定性读取留痕、看板、天气缓存与日历元数据回答 |

上述 `看板` 前缀同时兼容 `小黑板` 别名。Webhook 立即返回 `200 OK`，解析、写库和 TTS 在后台执行。

## 飞书长连接

1. 在飞书开放平台创建企业自建应用，启用机器人。
2. 开启 `im.message.receive_v1` 事件，订阅方式选择“长连接”。
3. 授予读取消息、发送消息、下载消息资源等权限。
4. 安装 `lark-oapi` 并配置：

```dotenv
FEISHU_ENABLED=true
FEISHU_APP_ID=
FEISHU_APP_SECRET=
FEISHU_DOMAIN=https://open.feishu.cn
```

## 调度与运维

| 时间 | 任务 |
| --- | --- |
| 每日 00:05 | 归档过期一次性日程、轮转周期任务（保留历史 `completion_logs`）、安排纪念日预警播报 |
| 每 60 秒 | 扫描到点的 `remind_at` 并调用 Songloft TTS；检查天气缓存是否到期 |
| 每日 08:30 | 晨间一句语音简报（可配时间与开关，按日幂等） |
| 每日 03:00 | SQLite 压缩备份到 `BACKUP_DIR`，默认保留 14 天 |
| 每日 09:00 | 巡检 Songloft 设备/登录态，异常时 POST 到 `HEALTH_ALERT_WEBHOOK` |

## 平板端上屏与 Fully Kiosk Browser

1. 平板与服务器连接同一局域网，访问 `http://<服务器固定IP>:8000`。
2. **客厅长期亮屏推荐：Fully Kiosk Browser**（官方包名 `de.ozerov.fully`，免折腾 HTTPS 与 WebAPK 打包，无地址栏，支持分时段亮屏/休眠与人来亮屏）：

   从屏幕左边缘向右滑打开 Fully Kiosk 设置，按以下建议配置：

   | 设置路径 | 推荐值 | 说明 |
   | --- | --- | --- |
   | `Web Content Settings → Start URL` | `http://<服务器固定IP>:8000/` | 看板地址 |
   | `Toolbars and Appearance` | 隐藏导航栏 / 状态栏 / 操作栏 | 纯全屏展示 |
   | `Device Management → Screen Off Timer (PLUS)` | `120` 秒 | 无人时自动息屏（首次启用需授予 **Device Administrator**） |
   | `Device Management → Keep Screen On` | **开启** | 交由 Fully Kiosk 统一控制息屏计时 |
   | `Device Management → Unlock Screen` | **开启** | 亮屏直接进入看板 |
   | `Power Settings → Schedule Wakeup and Sleep (PLUS)` | `07:00` 亮屏 / `23:00` 休眠 | 每日定时进入活跃与夜间休眠时段 |
   | `Motion Detection (PLUS) → Enable Visual Motion Detection` | **开启** | 使用前置摄像头本地检测（不录像不上传） |
   | `Motion Detection (PLUS) → Detector Sensitivity` | `50` | 默认 90 偏敏感，误唤醒调低、不灵敏调高 |
   | `Motion Detection (PLUS) → Detector Frame Rate` | `1`–`2` FPS | 降低发热与待机功耗，不影响日常走近亮屏 |
   | `Motion Detection (PLUS) → Turn Screen On on Motion` | **开启** | 检测到人走近自动亮屏 |
   | `Motion Detection (PLUS) → Turn Screen Off in Darkness` | **开启** | 关灯后自动息屏，夜间更省电不刺眼 |
   | `Kiosk Mode (PLUS)` | 调试稳定后再开 | 开启后防止误退出，需设退出 PIN |

   **小米 HyperOS / Android 14 必做权限**：
   - 锁屏密码设为「无」（避免亮屏卡在锁屏界面）。
   - 应用信息中允许：**相机**、**通知**、**修改系统设置**、**显示悬浮窗**、**自启动**、**后台弹出界面**。
   - 省电策略设为 **无限制**，并在多任务界面给 Fully Kiosk **下拉加锁**。

3. **Android Chrome 安装 PWA 避坑说明**：
   - 局域网明文 **`http://<IP>:8000`** 会被 Chrome 视为非安全上下文并禁用 Service Worker。如需启用，打开 `chrome://flags/#unsafely-treat-insecure-origin-as-secure`，填入完整地址并重启 Chrome。
   - 若要真正的独立窗口 PWA，建议通过 Tailscale Serve / Caddy 为看板配置可访问的 **HTTPS 域名**。
4. **昼夜主题规则**：默认 `07:00–22:59` 为浅色、`23:00–06:59` 为暗色；右上角按钮可手动切换，跨入下一周期恢复自动；也可用 `?theme=dark` / `?theme=light` 临时指定。
5. 事项整行长按 0.5 秒销项，完成后底部出现 5 秒撤销条。

## 7×24 常驻部署（NAS / Linux / Mac）

只要能跑 Docker 或 Python 3.12 的常开设备都能托管 HomeSlate：**群晖 / 飞牛 / 威联通 / Unraid 等 NAS、树莓派 / 软路由、小主机、常开 Mac**。

### Docker（推荐：NAS / Linux / Mac 通用）

```bash
cp .env.example .env
docker compose up -d --build
```

含内置 Songloft 一键启动：

```bash
docker compose --profile songloft up -d --build
```

容器通过 `./data:/data` 持久化数据库、上传图片、家庭相册、天气缓存和备份。`.env`、`data/`、`songloft/` 均已加入 `.gitignore` 与 `.dockerignore`。

### macOS 专用：防休眠与 launchd

```bash
sudo pmset -a sleep 0 disksleep 0 displaysleep 10 womp 1
mkdir -p logs
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.homeslate.app.plist
```

复制 `deploy/com.homeslate.app.plist.example` 到 `~/Library/LaunchAgents/com.homeslate.app.plist` 并替换 `YOUR_USER`。

## API 摘要

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/api/board` | 看板聚合数据（强提醒、纪念日、日程、清单、`completed_today`、`calendar_days`、`next_solar_term`） |
| `GET` | `/api/weather` | UAPI 天气缓存快照与 `morning_alert` |
| `GET` | `/api/briefing/preview` | 预览当日晨间语音简报 |
| `GET` / `POST` | `/api/songloft/webhooks` | 查询 / 幂等一键注册 Songloft 小爱语音 Webhook |
| `GET` / `POST` | `/api/items` | 事项列表 / 新建 |
| `PATCH` / `DELETE` | `/api/items/{id}` | 修改 / 归档（`?hard=true` 永久删除） |
| `POST` | `/api/items/{id}/complete` | 完成一次（`?source=tablet\|voice\|admin\|feishu`）并返回撤销 Token |
| `POST` | `/api/undo/{token}` | 撤销完成/归档并回滚留痕 |
| `GET` / `POST` | `/api/logs` | 查询留痕记录（`date`/`days`/`item_id`）/ 补录 |
| `PATCH` / `DELETE` | `/api/logs/{id}` | 修改时间备注 / 撤销留痕 |
| `GET` / `PUT` | `/api/templates` | 读取 / 保存自定义常用模板 |
| `POST` | `/api/templates/reset` | 恢复默认模板 |
| `GET` | `/api/events` | SSE：心跳、重连提示、事项变更 |
| `POST` | `/api/xiaoai/webhook` | Songloft 小爱语音 Webhook |
| `POST` | `/api/ingest` | H5/飞书文字、通知截图与药盒照片智能录入 |
| `GET` / `PUT` | `/api/album/settings` | 家庭相册照片和轮换间隔 |
| `POST` | `/api/album/photos` | 批量导入本地图片 |
| `DELETE` | `/api/album/photos/{id}` | 删除一张相册照片 |
| `GET` | `/api/plugins` | 查询全部插件、家庭预设与当前启用状态 |
| `PATCH` | `/api/plugins/{plugin_id}` | 开启/关闭单个插件（广播 SSE `plugins_changed`） |
| `POST` | `/api/plugins/preset/{preset_id}` | 一键应用家庭预设（`china` / `global` / `minimal`） |
| `GET` / `PUT` | `/api/plugins/meal-plan` | 读取 / 更新 7 日晚餐菜单 |
| `GET` / `POST` | `/api/plugins/kid-chores` | 查询 / 新增儿童习惯打卡任务 |
| `POST` / `DELETE` | `/api/plugins/kid-chores/{id}/toggle` · `/{id}` | 切换打卡状态（计星）/ 删除任务 |
| `POST` | `/api/plugins/kid-chores/reset-stars` | 清零累计星星 |
| `GET` / `PUT` | `/api/plugins/ics-import` · `/feeds` | 查询已缓存外部日程 / 保存最多 5 个 `.ics` 源 |
| `POST` | `/api/plugins/ics-import/sync` | 立即同步外部 `.ics` 订阅源 |
| `GET` | `/api/calendar.ics` | 只读日历订阅 |
| `GET` | `/api/health` | 服务、默认语言、调度器、LLM、Songloft、飞书状态 |

## 测试

```bash
uv run pytest -q
cd frontend && npm run build
```

## 目录结构

```text
app/
  api/               FastAPI 路由（items、logs、plugins、voice、system、templates）
  domain/            周期、农历、节气、节假日调休、倒计时确定性逻辑
  plugins/           微内核 PluginHost、内置插件清单与家庭预设
  services/          LLM、Songloft、语音、查询、天气（UAPI/Open-Meteo）、模板、
                     ics_import、meal_plan、kid_chores、调度、备份、飞书、SSE
  config.py          pydantic-settings 配置
  database.py        SQLite Schema、幂等迁移与备份
  repository.py      数据访问
  schemas.py         Pydantic Schema
  main.py            应用工厂、生命周期、静态页面
frontend/
  src/components/    Board / Admin / PluginsTab / AlbumImportButton / Icons
  src/hooks/         SSE 防假死与重连
  src/i18n.tsx       中英双语 Provider
  src/api.ts         API 客户端
  src/styles.css     看板与后台样式
tests/               pytest 测试（53 条用例）
deploy/              launchd 示例
```

## 演进方向

已在当前版本落地：中英双语界面（`zh-CN` / `en`）、全球免费天气源 `Open-Meteo`（`°C`/`°F`）、微内核插件注册表与 3 大家庭预设、外部 `.ics` 订阅导入、本周晚餐菜单与可选儿童习惯打卡。

后续规划：
- **外部插件加载器**：支持按清单加载社区第三方插件，无需修改核心代码。
- **Home Assistant / 人在感应联动**：原生支持毫米波雷达唤醒与智能家居状态小卡片。
- **更多区域语音与消息通道**：在小爱 / 飞书之外扩展 Telegram、WhatsApp、Home Assistant Assist 等适配器。
- **快递取件码解析**：自动提取转发短信/聊天中的取件码并展示在客厅看板。

## 许可证

[MIT](LICENSE)
