# HomeSlate

单人维护、全家只读的家庭公告栏与智能提醒系统。

后端使用 FastAPI + SQLite，平板端是 React 横屏看板，支持 `/admin` 后台、SSE 实时同步、日/周/月/年/间隔重复、公农历倒计时、小爱语音录入与销项、Songloft TTS 回执、定时播报、飞书长连接、每日备份与 `.ics` 订阅。

## 已实现功能

- 3 区横屏公告栏：顶部强提醒 + 倒计时胶囊、左侧 7 天日程轴、右侧常驻清单
- 平板长按 0.5 秒销项，5 秒内可撤销；后台、平板、语音状态通过 SSE 实时同步
- `/admin` 快速增删改查、文字/拍照智能录入、状态筛选与恢复
- SQLite 单表数据模型，周期规则与农历/倒计时计算全部走确定性代码
- 小爱 Webhook 触发词过滤、`(device_id, timestamp_ms)` 去重、后台异步处理
- Pydantic `VoiceAction` Schema；LLM 不可用时回退到确定性文本解析
- `complete_once` 与 `delete_rule` 分离，语音销项不会误删重复规则
- 语音撤销上一条误识别记录；可撤销创建、完成、取消重复规则
- 每日 00:05 轮转：归档过期一次性日程、重置命中周期任务、安排纪念日早间播报
- 每分钟扫描到点的 `remind_at`，通过 Songloft 小爱 TTS 主动播报
- 每日 03:00 SQLite 压缩备份，每日 09:00 Songloft/小米登录态巡检
- 飞书机器人 WebSocket 长连接（可选），支持文字与图片消息
- 标准 `.ics` 只读订阅：`/api/calendar.ics`
- 家庭相册：常驻清单清空后自动展示本机相册，默认 10 秒轮换；后台可修改间隔，支持选择本地文件夹或多张图片导入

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

- 平板看板：`http://<Mac局域网IP>:8000/`
- 管理后台：`http://<Mac局域网IP>:8000/admin`
- API 文档：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/api/health`

需要关闭终端后继续运行，使用下面的 [launchd](#launchd) 方式。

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

### Songloft

本机 Songloft 默认监听 `58091`，默认配置为：

```dotenv
SONGLOFT_BASE_URL=http://127.0.0.1:58091
SONGLOFT_TOKEN=
SONGLOFT_TTS_PATH=/api/v1/jsplugin/miot/mina/tts
SONGLOFT_HEALTH_PATH=/api/v1/jsplugin/miot/mina/devices
SONGLOFT_ACCOUNT_ID=
SONGLOFT_DEVICE_ID=
```

在 Songloft 中生成 Personal Access Token 填入 `SONGLOFT_TOKEN`。如果 `SONGLOFT_ACCOUNT_ID` / `SONGLOFT_DEVICE_ID` 留空，HomeSlate 会通过 `mina/devices` 自动选择最近选中的小爱设备；语音即时回执会优先回原 Webhook 的 `account_id` / `device_id`。

在 Songloft 的 MIoT 插件“对话监听”中开启受管设备，并注册 Webhook：

```bash
curl -X POST 'http://127.0.0.1:58091/api/v1/jsplugin/miot/conversation/webhooks' \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <SONGLOFT_TOKEN>' \
  -d '{"url":"http://127.0.0.1:8000/api/xiaoai/webhook","name":"HomeSlate"}'
```

容器部署时，Webhook 地址改成 `http://host.docker.internal:8000/api/xiaoai/webhook`（或同一 compose 网络中的服务名），`.env` 中把 `SONGLOFT_BASE_URL` 改成 `http://host.docker.internal:58091`。

## 小爱语音口令

固定触发词与实现：

| 意图 | 触发词 | 行为 |
| --- | --- | --- |
| 新增 | `小黑板记一下…` / `家里记一下…` | 解析并创建事项 |
| 销项 | `小黑板完成了…` / `划掉…` | 仅本次 `complete_once`，周期规则保留 |
| 撤销 | `小黑板撤销上一条` | 撤销该设备上一条记录 |
| 取消规则 | `小黑板取消…` / `小黑板删除…` / `家里取消…` | 只有明确说取消/删除才 `delete_rule`，归档规则 |

为方便短口令，上述“小黑板”前缀也兼容“看板”别名。

支持示例：

- `小黑板记一下明天下午3点带娃体检`
- `小黑板记一下每周一三五吃维生素`
- `小黑板记一下每3天浇花`
- `小黑板记一下农历八月十五妈妈生日`
- `小黑板完成了浇花`
- `小黑板取消浇花`
- `小黑板撤销上一条`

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

| 时间 | 任务 |
| --- | --- |
| 每日 00:05 | 归档过期一次性日程、轮转周期任务、安排纪念日预警播报 |
| 每 60 秒 | 扫描到点的 `remind_at` 并调用 Songloft TTS |
| 每日 03:00 | SQLite 压缩备份到 `BACKUP_DIR`，默认保留 14 天 |
| 每日 09:00 | 巡检 Songloft 设备/登录态，异常时 POST 到 `HEALTH_ALERT_WEBHOOK` |

`HEALTH_ALERT_WEBHOOK` 可以是飞书机器人 Webhook，也可以是任意接收 `{"text": ..., "message": ...}` 的 Webhook。

## 平板与 Fully Kiosk Browser

1. 平板与 Mac 连接同一局域网，访问 `http://<Mac固定IP>:8000`。
2. Fully Kiosk 中启用前置摄像头移动侦测、无人息屏、防误退出。
3. 看板在 23:00–07:00 自动切换暗色主题，也可用 `?theme=dark` / `?theme=light` 临时指定。
4. 常驻清单需要长按 0.5 秒；完成底部会出现 5 秒撤销条。
5. 看板每 30 秒收到服务端心跳，超过 60 秒无心跳会主动重建 `EventSource`；亮屏、恢复网络时自动全量拉取 `/api/items`。
6. 夜间彻底关闭亮屏检测、闲置 10 分钟进入相册屏保，在 Fully Kiosk 本体中配置。

## Mac 7×24 运行

### 防休眠

```bash
sudo pmset -a sleep 0 disksleep 0 displaysleep 10 womp 1
```

### 固定内网 IP

在路由器 DHCP 中把 Mac 的 MAC 地址绑定到固定 IP。

### 防火墙与代理

- macOS 防火墙放行 `8000` 端口或对应 Python/uvicorn 进程
- 路由器/本机防火墙只允许家庭局域网访问
- 如果 Mac 开启代理或 TUN，确保 `127.0.0.1`、`localhost`、`192.168.0.0/16` 等局域网段直连

### launchd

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

### Docker

```bash
cp .env.example .env
docker compose up -d --build
```

容器通过 `./data:/data` 持久化数据库、上传图片、家庭相册和备份，`.env`、`data/` 都不会进入镜像。

### 远程访问

外部访问 `/admin` 或 H5 智能录入时，建议通过 Tailscale 等私有组网访问 Mac 的局域网地址；不要把 `8000` 端口直接暴露到公网。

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

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/api/board` | 看板 3 区聚合数据 |
| `GET` | `/api/items` | 事项列表，支持 `status` / `include_done` / `include_archived` |
| `POST` | `/api/items` | 新建事项 |
| `PATCH` | `/api/items/{id}` | 修改事项或状态 |
| `DELETE` | `/api/items/{id}` | 默认归档；`?hard=true` 永久删除 |
| `POST` | `/api/items/{id}/complete` | 完成一次并返回撤销 Token |
| `POST` | `/api/undo/{token}` | 撤销完成/归档 |
| `GET` | `/api/events` | SSE：心跳、重连提示、事项变更 |
| `POST` | `/api/xiaoai/webhook` | Songloft 小爱语音 Webhook |
| `POST` | `/api/ingest` | H5/飞书文字或图片智能录入 |
| `GET` | `/api/album/settings` | 家庭相册照片和轮换间隔 |
| `PUT` | `/api/album/settings` | 修改相册轮换间隔 |
| `POST` | `/api/album/photos` | 批量导入本地图片 |
| `DELETE` | `/api/album/photos/{id}` | 删除一张相册照片 |
| `GET` | `/api/calendar.ics` | 只读日历订阅 |
| `GET` | `/api/health` | 服务、调度器、LLM、Songloft、飞书状态 |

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

## 已知边界

- 农历支持每年纪念日/生日；不支持农历按月或闰月自定义重复。
- Songloft TTS 路径已按本机 `58091` 的 MIoT 插件实际路由配置为 `/api/v1/jsplugin/miot/mina/tts`，升级插件后如路径变化改 `SONGLOFT_TTS_PATH`。
- LLM 使用 OpenAI-compatible `chat/completions`，优先请求 `json_schema`，服务端拒绝时回退到 `json_object`。
- 智能清单和语音解析以常见中文口令为主；复杂口语建议配置 LLM。
- 智能插座充放电策略、Fully Kiosk 摄像头检测、系统代理直连属于设备/系统侧配置，不在应用代码内。
