# HomeSlate

**不是装在手机里的 Personal Agent，而是住在客厅里的 Family Agent。**

让全家人不用学 Prompt、不用打开 App，就能同频日程、提醒与生活瞬间——  
随口喊一声小爱、飞书甩张通知截图、路过客厅扫一眼并长按半秒销项。

> 🔌 闲置旧平板 + 局域网 Docker 即可跑起来 · 🏠 数据全留在家 · 🛡️ 无广告、不抢注意力、确定性防误删

### 为什么是 Family Agent，而不是又一个 Personal Agent？

| 维度 | Personal Agent | HomeSlate（Family Agent） |
| --- | --- | --- |
| **服务对象** | 单个用户 | 一家人（夫妻、老人、孩子都能零门槛看到） |
| **存在方式** | 锁在对话框 / 浏览器标签页里 | 常驻客厅的 5:7 环境看板，抬头即知 |
| **录入方式** | 自己打开 App 写 Prompt | 小爱语音随口说 / 飞书发文字或截图 / `/admin` 控制台 |
| **核心价值** | 提升个人效率 | 降低全家沟通摩擦、忘记成本与反复催促 |
| **可控与边界** | 易产生幻觉、误操作 | LLM 只做语义提取；农历/周期/倒计时全走确定性代码，`销项` 与 `删除规则` 物理分离 |
| **本地生态** | 英文社区与云服务为主 | 原生支持农历、小爱音箱（Songloft）、飞书长连接、UAPI 天气与 `.ics` 订阅 |

### 为中国家庭而设计：5 个高频刚需场景

欧美家庭共享日历偏向夫妻二人排球赛和兴趣班，而中国家庭的真实痛点是**「多代同堂 / 隔代协作」带来的信息断层**，以及**「微信群信息过载」**：

1. **跨代际的「防漏 / 防重」健康与看护交接**：宝宝维生素 D3 吃了吗、退烧药几点喂的、老人降压药今天吃没吃？谁喂完顺手喊一句小爱或长按平板销项，全家人扫一眼就知道；疫苗接种、儿保体检、老人复查等节点提前浮上大屏，到点小爱主动播报。
2. **微信群（物业 / 幼儿园 / 社区）的信息脱水**：明天停水、快递驿站放假、幼儿园要带手工材料……维护者一个人看到转头就忘。把群截图或文字直接甩给飞书机器人或 `/admin`，自动提取时间与关键动作，变成客厅屏顶部的强提醒横幅或到点语音播报。
3. **「厨房缺货」到「手机下单」的异步接力**：发现没酱油、缺纸尿裤的人（做饭的长辈或另一半）和负责买菜下单的人往往不是同一个。厨房随口喊一句「看板记一下买生抽」，自动进入右侧常驻清单；午休或下班在手机打开后台一次性买完销项。
4. **农历人情与长辈生活关怀**：长辈农历生日、传统节日、结婚纪念日提前在客厅屏倒计时亮起，留出买礼物和订饭店的时间，这是欧美日历工具几乎不会考虑的硬需求。
5. **长周期的家庭隐性资产维护**：净水器换滤芯（3–6 个月）、空调清洗、车险续保与年检、宠物驱虫、水电燃气充值——平时不打扰，交给 `interval_days` / `monthly` / `yearly` 重复规则托管，到期自动浮上屏幕提醒一次。

### 我们刻意不做

- **不做「家务积分 / 打卡考核」**：欧美产品热衷让小孩赚星星、夫妻分工打卡，在中国家庭反而容易演变成互相监督和内耗。单人维护、善意提醒，才能用满一年不弃坑。
- **不强求老人操作复杂交互**：长辈对大屏的容忍度只有「路过扫一眼看懂」和「听小爱说一句 / 随口喊一句」。任何需要点多级菜单或背复杂口令的设计，三天就会荒废。

### 典型的一天

- **07:30 · 出门前（老人 & 孩子）**：客厅旧平板准时亮屏，爷爷扫一眼就知道今天冷暖要不要给娃加衣服；孩子出门前把「带水壶」「吃维生素」整行长按半秒销项。
- **12:15 · 午休时（职场父母）**：家长群通知「周五带手工材料、下周二儿童体检」，顺手截图甩给飞书机器人，家里客厅屏立刻同步；再顺便扫一眼厨房喊进来的买菜清单一次下单。
- **15:00 · 下午在家（长辈）**：到点小爱音箱主动播报「该吃降压药了」；老人不用找手机点 App，随口喊一句「小爱同学，看板完成了吃药」，5 秒内后悔还能撤销，不会误删每天的重复提醒。
- **19:30 · 晚饭后（全家人）**：一眼看到「还有 5 天是奶奶农历生日」「净水器快到换滤芯周期」；待办清空后，看板自动轮播居家照片，安静无广告。
- **23:00 · 深夜（安静值守）**：自动切入夜间护眼暗色并息屏；凌晨完成明日周期轮转与数据压缩备份。

## 界面预览

| 客厅看板 · 微暖杏浅色 | 客厅看板 · 夜间护眼暗色 |
| --- | --- |
| ![客厅看板浅色模式](docs/images/board-light.png) | ![客厅看板暗色模式](docs/images/board-dark.png) |

| 控制台 · 事项控制台 | 控制台 · 系统与小爱 |
| --- | --- |
| ![控制台事项管理](docs/images/admin-console.png) | ![控制台系统与小爱](docs/images/admin-system.png) |

## 核心功能

### 客厅看板
- **单屏零滚动布局**：5:7 双栏横屏设计，集成时钟、实时天气、公农历、7 日日历、倒计时、日程与常驻清单，支持强提醒横幅与昼夜主题切换。
- **手势销项与撤销**：任意整行长按 0.5 秒完成，底部提供 5 秒撤销条。
- **居家瞬间相册**：清单清空后自动轮播家庭照片（默认 10 秒，可调间隔），也可切换 3 套暖调矢量场景。
- **多端实时同步**：看板、后台、语音与天气状态通过 SSE 即时推送，断线重连后自动校准。

### 多入口录入
- **管理控制台（`/admin`）**：三视图覆盖「事项控制台」（智能录入 + 动态表单）、「家庭相册」（批量/文件夹导入）与「系统与小爱」（服务状态与 Webhook 一键注册）。
- **小爱语音联动（可选）**：通过 Songloft 接入，支持新增、仅本次销项、撤销上一条与显式取消重复规则；未配 LLM 时自动回退到规则解析。
- **飞书机器人（可选）**：WebSocket 长连接收发文字与图片，无需公网回调地址。

### 自动化与集成
- **低耗实时天气**：接入 UAPI 免注册天气，默认 `07:00–23:00` 每 45 分钟拉取并本地缓存，其余时段零请求。
- **定时播报与巡检**：到点 TTS 语音提醒、每日自动轮转与纪念日早间播报、SQLite 定时压缩备份及 Songloft 登录态巡检。
- **标准日历订阅**：提供只读 `.ics` 订阅源（`/api/calendar.ics`），可接入系统日历。

### 工程特点
- **确定性核心**：SQLite 单表模型，周期规则、公农历与倒计时均由确定性代码计算，LLM 仅做语义提取且不可用时可降级。
- **安全护栏**：`complete_once` 与 `delete_rule` 物理分离，语音去重并支持撤销，避免误删重复规则。
- **轻量自托管**：单容器 Docker 部署，数据全部落盘 `./data/`，内置 PWA 离线外壳与完整中文文档。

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
   - 是否需要固定天气城市（如果本机走代理或出口 IP 在海外，建议填写 `WEATHER_CITY` 或 `WEATHER_ADCODE`；否则留空自动定位）。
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

前端已内置 PWA：Chrome、Edge 和 Android 浏览器可在菜单中选择“安装应用”；iOS Safari 通过“添加到主屏幕”安装。Service Worker 会缓存应用外壳、静态资源和离线页，`/api/*` 与 SSE 不缓存，网络恢复后看板自动全量同步；发现新版本时会显示“立即更新”提示。

## 配置

所有本地配置放在 `.env`，模板见 `.env.example`。`.env` 不会提交。

### LLM

填写任意 OpenAI-compatible 多模态接口即可启用 LLM 清洗与图片识别：

```dotenv
LLM_API_BASE=https://api.example.com/v1
LLM_API_KEY=
LLM_MODEL=
```

未配置 `LLM_API_BASE` / `LLM_MODEL` 时：

- 文字语音和 `/api/ingest` 使用确定性解析，常见中文日期、周期、农历和销项口令可正常工作
- 图片录入会返回 `503`，因为图片识别必须依赖多模态模型

`family_profile.yaml` 会作为家庭常识上下文注入 Prompt，不进入数据库。

### 天气（UAPI）

默认使用免费免注册的 [UAPI 天气接口](https://uapis.cn/api/v1/misc/weather)（匿名约 1,500 积分/月 ≈ 750 次），无需填写 Key：

```dotenv
WEATHER_ENABLED=true
WEATHER_CITY=
WEATHER_ADCODE=
WEATHER_REFRESH_MINUTES=45
WEATHER_ACTIVE_START_HOUR=7
WEATHER_ACTIVE_END_HOUR=23
```

- 默认 `07:00–23:00` 每 45 分钟查询一次（约 22 次/天 ≈ 660 次/月），其余时段完全不请求。
- 结果持久化缓存至 `data/weather_cache.json`，前端 `/api/weather` 与刷新页面只读缓存，不消耗积分。
- **定位提醒**：默认按服务器出口 IP 自动定位；如果机器走了代理或出口 IP 位于海外导致城市不准，请显式填写 `WEATHER_CITY`（如 `北京市`）或 `WEATHER_ADCODE`（如 `110105`）。

### Songloft

本机 Songloft 默认监听 `58091`，默认配置为：

```dotenv
SONGLOFT_BASE_URL=http://127.0.0.1:58091
SONGLOFT_TOKEN=
SONGLOFT_TTS_PATH=/api/v1/jsplugin/miot/mina/tts
SONGLOFT_HEALTH_PATH=/api/v1/jsplugin/miot/mina/devices
SONGLOFT_WEBHOOK_PATH=/api/v1/jsplugin/miot/conversation/webhooks
SONGLOFT_ACCOUNT_ID=
SONGLOFT_DEVICE_ID=
```

在 Songloft 中生成 Personal Access Token 填入 `SONGLOFT_TOKEN`。如果 `SONGLOFT_ACCOUNT_ID` / `SONGLOFT_DEVICE_ID` 留空，HomeSlate 会通过 `mina/devices` 自动选择最近选中的小爱设备；语音即时回执会优先回原 Webhook 的 `account_id` / `device_id`。

在 Songloft 的 MIoT 插件“对话监听”中开启受管设备后，直接打开 `/admin` → **「系统与小爱」** → **「Webhook 一键注册 / 检测」**（支持一键切换 Compose 同网 `http://homeslate:8000/api/xiaoai/webhook` 与宿主机 `http://host.docker.internal:8000/api/xiaoai/webhook` 预设）。

也可手动调用命令注册：

```bash
curl -X POST 'http://127.0.0.1:58091/api/v1/jsplugin/miot/conversation/webhooks' \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <SONGLOFT_TOKEN>' \
  -d '{"url":"http://host.docker.internal:8000/api/xiaoai/webhook","name":"HomeSlate"}'
```

## 小爱语音口令

固定触发词与实现：

| 意图     | 触发词                                | 行为                                          |
| -------- | ------------------------------------- | --------------------------------------------- |
| 新增     | `看板记一下…` / `家里记一下…`         | 解析并创建事项                                |
| 销项     | `看板完成了…` / `划掉…`               | 仅本次 `complete_once`，周期规则保留          |
| 撤销     | `看板撤销上一条`                      | 撤销该设备上一条记录                          |
| 取消规则 | `看板取消…` / `看板删除…` / `家里取消…` | 只有明确说取消/删除才 `delete_rule`，归档规则 |

上述 `看板` 前缀同时兼容 `小黑板` 别名。

支持示例：

- `看板记一下明天下午3点带娃体检`
- `看板记一下每周一三五吃维生素`
- `看板记一下每3天浇花`
- `看板记一下农历八月十五妈妈生日`
- `看板完成了浇花`
- `看板取消浇花`
- `看板撤销上一条`

Webhook 立即返回 `200 OK`，解析、写库和 TTS 在后台执行。

## 飞书长连接

Phase 4 的飞书入口采用 WebSocket 长连接，不需要公网回调地址。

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

启动后向机器人发送文字或图片，HomeSlate 会用同一套 LLM/确定性护栏写入看板，并回复简短结果。飞书事件处理函数只做入队，不在 3 秒事件窗口内执行模型调用。

## 调度与运维

启动服务后 APScheduler 自动运行：

| 时间       | 任务                                                             |
| ---------- | ---------------------------------------------------------------- |
| 每日 00:05 | 归档过期一次性日程、轮转周期任务、安排纪念日预警播报             |
| 每 60 秒   | 扫描到点的 `remind_at` 并调用 Songloft TTS；检查天气缓存是否到期 |
| 每日 03:00 | SQLite 压缩备份到 `BACKUP_DIR`，默认保留 14 天                   |
| 每日 09:00 | 巡检 Songloft 设备/登录态，异常时 POST 到 `HEALTH_ALERT_WEBHOOK` |

`HEALTH_ALERT_WEBHOOK` 可以是飞书机器人 Webhook，也可以是任意接收 `{"text": ..., "message": ...}` 的 Webhook。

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
   - *说明：前置摄像头为固态 CMOS 元件，持续低帧率取流对镜头本身影响极小，但会增加轻微发热与电池耗电；建议配合 `1–2 FPS` 与电池保护（`30%–80%`）。*
   - *说明：`Screen Off Timer`、`Schedule` 与 `Motion Detection` 属于 PLUS 功能，未购买授权前可免费试用体验（屏幕会有水印）；若不想常开摄像头，也可改用 **米家毫米波人在传感器** 联动唤醒。*

3. **Android Chrome 安装 PWA 避坑说明**：
   - 局域网明文 **`http://<IP>:8000`** 会被 Chrome 视为非安全上下文并禁用 Service Worker，且私有局域网 IP 无法被 Google 的 WebAPK 服务器校验打包，通常只能创建「桌面快捷方式」（点开仍在浏览器标签页打开）。
   - 如仍需在局域网 HTTP 下启用 Service Worker：打开 `chrome://flags/#unsafely-treat-insecure-origin-as-secure`，填入完整地址（如 `http://192.168.x.x:8000`，不要带末尾 `/`），设为 `Enabled` 并重启 Chrome（小米 HyperOS 建议先放开后台弹出界面与通知权限，或强行停止后重开）。
   - 若要真正的独立窗口 PWA，建议通过 Tailscale Serve / Caddy 为看板配置可访问的 **HTTPS 域名**。
4. **昼夜主题规则**：默认 `07:00–22:59` 为浅色、`23:00–06:59` 为暗色；右上角按钮可手动切换，**手动选择在当前周期内保持生效，跨入下一周期（`07:00` 或 `23:00`）才恢复自动切换**；也可用 `?theme=dark` / `?theme=light` 临时指定。
5. 事项需要长按 0.5 秒销项，完成后底部出现 5 秒撤销条。
6. 看板每 30 秒收到服务端心跳，超过 60 秒无心跳会主动重建 `EventSource`；亮屏、恢复网络时自动全量拉取。

## 7×24 常驻部署（NAS / Linux / Mac）

只要能跑 Docker 或 Python 3.12 的常开设备都能托管 HomeSlate，常见组合包括：**群晖 / 飞牛 / 威联通 / Unraid 等 NAS、树莓派 / 软路由、小主机、常开 Mac**。

### Docker（推荐：NAS / Linux / Mac 通用）

仅启动 HomeSlate（不需要小爱语音，或宿主机已有现成 Songloft）：

```bash
cp .env.example .env
docker compose up -d --build
```

没有现成 Songloft、希望**一键同时启动 HomeSlate + Songloft**：

1. 在 `.env` 中设置：
   ```dotenv
   SONGLOFT_DOCKER_URL=http://songloft:58091
   SONGLOFT_ADMIN_USERNAME=admin
   SONGLOFT_ADMIN_PASSWORD=请改为强密码
   ```
2. 执行：
   ```bash
   docker compose --profile songloft up -d --build
   ```
3. 打开 `http://<IP>:58091` 登录 Songloft，安装/启用 MIoT 插件并登录小米账号，生成 Personal Access Token 填入 `.env` 的 `SONGLOFT_TOKEN`，再 `docker compose --profile songloft up -d` 让 HomeSlate 生效。
4. 在 Songloft 的 MIoT 插件「对话监听」中注册 Webhook：`http://homeslate:8000/api/xiaoai/webhook`。

容器通过 `./data:/data` 持久化数据库、上传图片、家庭相册、天气缓存和备份；`songloft` 服务通过 `./songloft/data:/app/data` 和 `./songloft/music:/app/music` 持久化配置与音乐库。`.env`、`data/`、`songloft/` 均已加入 `.gitignore` 与 `.dockerignore`，不会进入版本库或镜像。

> **NAS 图形界面提示**：群晖 Container Manager / 飞牛 Docker / 威联通 Container Station 等面板均可直接导入本项目 `docker-compose.yml`（需提前创建 `.env` 并挂载 `./data:/data`）。

### 固定内网 IP

在路由器 DHCP 中把部署设备（NAS / 小主机 / Mac）的 MAC 地址绑定到固定 IP，避免平板端地址失效。

### 防火墙与代理

- 仅向家庭局域网放行 `8000` 端口（以及可选的 Songloft `58091` 端口）
- 如果宿主机开启代理或 TUN，确保 `127.0.0.1`、`localhost`、`192.168.0.0/16` 等局域网段直连

### macOS 专用：防休眠与 launchd

如果不使用 Docker、直接用 Mac 本机跑服务：

```bash
# 防休眠
sudo pmset -a sleep 0 disksleep 0 displaysleep 10 womp 1
```

复制 `deploy/com.homeslate.app.plist.example` 到 `~/Library/LaunchAgents/com.homeslate.app.plist`，把 `YOUR_USER` 替换为本机用户名，并创建日志目录：

```bash
mkdir -p logs
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.homeslate.app.plist
```

常用管理命令：

```bash
# 重启
launchctl kickstart -k gui/$(id -u)/com.homeslate.app

# 停止并卸载
launchctl bootout gui/$(id -u)/com.homeslate.app

# 查看运行状态与日志
launchctl print gui/$(id -u)/com.homeslate.app
tail -f logs/homeslate.err.log
```

实际 plist 含本机路径，已在 `.gitignore` 中排除；不要提交。

### 远程访问

外部访问 `/admin` 或 H5 智能录入时，建议通过 Tailscale 等私有组网访问服务器的局域网地址；不要把 `8000` 端口直接暴露到公网。

### 平板电池

长期插电时开启澎湃 OS 电池保护限制充电上限，并通过智能插座安排充放电（例如维持 30%–80%）。这属于硬件侧配置。

## 隐私隔离与开源检查

以下本地文件已加入 `.gitignore`，不会进入版本库或 Docker 镜像：

- `.env`、`.env.*`（保留 `.env.example`）
- `family_profile.yaml`、`family_profile.*.yaml`（保留脱敏模板 `family_profile.example.yaml`）
- `data/`、`uploads/`、相册照片、`backups/`、`logs/`
- `*.db`、`*.db-*`、`*.sqlite*`
- `secrets/`、`cookies.json`、`*.pem`、`*.key`、`*.token`、`*.secret`、`*.plist`
- `.venv/`、`frontend/node_modules/`、`frontend/dist/`

实际部署中的 launchd plist、Token、家庭地址、成员信息、设备 ID、上传截图、SQLite 备份都在忽略范围内。

开源提交前建议执行：

```bash
git status --short
git status --ignored --short | head -50
git ls-files --cached --others --exclude-standard \
  | rg -v '(^|/)[^/]*\.example(\.|$)|^README\.md$|^requirements\.md$|^uv\.lock$|^frontend/package-lock\.json$' \
  | xargs rg -n \
    '(sk-[A-Za-z0-9]|Bearer [A-Za-z0-9]|sl_pat_|app_secret[[:space:]]*=|/Users/[A-Za-z0-9._-]+)' || true
```

确认没有把真实 Token、家庭资料、设备 ID 或本机绝对路径写入示例文件后再提交。

## API 摘要

| 方法     | 路径                       | 用途                                                          |
| -------- | -------------------------- | ------------------------------------------------------------- |
| `GET`    | `/api/board`               | 看板聚合数据（强提醒、纪念日、日程、清单）                    |
| `GET`    | `/api/weather`             | UAPI 天气缓存快照（只读本地缓存，不消耗积分）                 |
| `GET`    | `/api/songloft/webhooks`   | 查询 Songloft 已注册的小爱语音 Webhook                        |
| `POST`   | `/api/songloft/webhooks`   | 幂等一键注册 Songloft 小爱语音 Webhook                        |
| `GET`    | `/api/items`               | 事项列表，支持 `status` / `include_done` / `include_archived` |
| `POST`   | `/api/items`               | 新建事项                                                      |
| `PATCH`  | `/api/items/{id}`          | 修改事项或状态                                                |
| `DELETE` | `/api/items/{id}`          | 默认归档；`?hard=true` 永久删除                               |
| `POST`   | `/api/items/{id}/complete` | 完成一次并返回撤销 Token                                      |
| `POST`   | `/api/undo/{token}`        | 撤销完成/归档                                                 |
| `GET`    | `/api/events`              | SSE：心跳、重连提示、事项变更                                 |
| `POST`   | `/api/xiaoai/webhook`      | Songloft 小爱语音 Webhook                                     |
| `POST`   | `/api/ingest`              | H5/飞书文字或图片智能录入                                     |
| `GET`    | `/api/album/settings`      | 家庭相册照片和轮换间隔                                        |
| `PUT`    | `/api/album/settings`      | 修改相册轮换间隔                                              |
| `POST`   | `/api/album/photos`        | 批量导入本地图片                                              |
| `DELETE` | `/api/album/photos/{id}`   | 删除一张相册照片                                              |
| `GET`    | `/api/calendar.ics`        | 只读日历订阅                                                  |
| `GET`    | `/api/health`              | 服务、调度器、LLM、Songloft、飞书状态                         |

## 测试

```bash
uv run pytest -q
cd frontend && npm run build
```

当前测试覆盖：周期/农历/倒计时计算、每日轮转、API CRUD、SSE 状态、语音触发词与去重、`complete_once`/`delete_rule` 护栏、撤销、TTS 回执、定时播报、备份、ICS、飞书事件解析。

## 目录结构

```text
app/
  api/               FastAPI 路由
  domain/            周期、农历、倒计时确定性逻辑
  services/          LLM、Songloft、语音、调度、备份、飞书、SSE
  config.py          pydantic-settings 配置
  database.py        SQLite 单表与备份
  repository.py      数据访问
  schemas.py         Pydantic Schema
  main.py            应用工厂、生命周期、静态页面
frontend/
  src/components/    Board / Admin / Icons
  src/hooks/         SSE 防假死与重连
  src/api.ts         API 客户端
  src/styles.css     看板与后台样式
tests/               pytest 测试
deploy/              launchd 示例
```

## 演进方向

> 以下是规划中的方向，欢迎提 Issue 讨论：

- **已销项留痕与时间戳视图**：为用药、喂奶等高频看护事项保留当日已完成记录与具体时间，彻底避免漏喂或重复喂。
- **天气突变主动关怀**：当检测到大幅降温（如超 6°C）或降雨时，早间通过小爱主动播报添衣带伞提醒。
- **采购清单与长周期模板**：为厨房缺货接力、滤芯更换 / 疫苗 / 车险等高频家庭场景提供更顺手的内置模板。
- **更多家庭生态联动**：探索与 Home Assistant、米家传感器（如人在感应唤醒）的更深集成。

## 已知边界

- 农历支持每年纪念日/生日；不支持农历按月或闰月自定义重复。
- Songloft TTS 路径已按本机 `58091` 的 MIoT 插件实际路由配置为 `/api/v1/jsplugin/miot/mina/tts`，升级插件后如路径变化改 `SONGLOFT_TTS_PATH`。
- LLM 使用 OpenAI-compatible `chat/completions`，优先请求 `json_schema`，服务端拒绝时回退到 `json_object`。
- 智能清单和语音解析以常见中文口令为主；复杂口语建议配置 LLM。
- 智能插座充放电策略、Fully Kiosk 摄像头检测、系统代理直连属于设备/系统侧配置，不在应用代码内。
