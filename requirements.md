# 家庭看板 Agent（HomeSlate）需求与技术方案文档

## 1. 项目概述与产品定位

本项目旨在基于家庭现有硬件与局域网环境，构建一套低维护成本的**家庭公告栏与智能提醒系统**。

- **产品定位：** 单人维护、全家只读（Single-Writer, Multi-Reader）的客厅信息中心。仅由维护者一人负责内容录入与管理，其他家庭成员只需看屏幕提醒或听语音播报，无需学习或安装任何 App。
- **设计原则：** 极简单体、确定性代码控状态、AI 仅做非结构化数据清洗与意图路由；绝不让大模型直接计算日期、换算农历或编造数据库 ID。
- **运行边界：** 服务端与现有音乐服务（Songloft）同驻本地 Mac，与平板、小爱音箱处于同一家庭局域网，无需公网域名与云服务器。

---

## 2. 功能需求规格（PRD）

### 2.1 录入与管理通道

- **在家语音录入/销项（主力）：** 对小爱音箱说专属触发词，支持自然语言新增日程、设定周期重复、记录公/农历纪念日、口语销项以及撤销上一条误识别记录。
- **在外远程录入（补充）：** 支持在公司或外出时通过飞书机器人（长连接）或私有组网访问轻量 H5，发送文字或拍照（预约单、快递、通知截图）完成异步录入。
- **后台兜底管理：** 提供自用 `/admin` 网页后台，支持 10 秒内快速增删改查，处理复杂编辑或语音识别异常。

### 2.2 核心业务类型

| 类型                            | 业务说明                                                                            | 典型场景                                            |
| ------------------------------- | ----------------------------------------------------------------------------------- | --------------------------------------------------- |
| **强提醒（Highlight）**         | 当日必须知晓的高优先级信息，顶部大字高亮展示                                        | 停水停电、快递预约、天气骤降提示                    |
| **近期日程（Event）**           | 带具体日期或时间的一次性安排，按时间轴展示                                          | 带娃体检、周末聚餐、维修上门                        |
| **常驻清单（List）**            | 无严格截止时间的待办或采购项，支持双端勾选                                          | 家里缺牛奶/纸尿裤、待办家务                         |
| **周期重复（Recurring）**       | 支持日重复、周重复（如周一三五）、月重复、年重复及自定义间隔天数                    | 每日吃维生素、每周末换床单、每月交水电、每 3 天浇花 |
| **纪念日与倒计时（Countdown）** | 支持公历与农历双历法，支持倒数（还有 X 天）与正数（已过去 X 天），支持提前 N 天预警 | 家人农历/公历生日、结婚纪念日、旅行出发倒计时       |

### 2.3 展示、交互与主动提醒

- **3 区横屏公告栏（安卓平板）：** 放弃“按家庭成员分列”的重协作布局，改为“顶部强提醒 + 倒计时胶囊”、“左侧 3–7 天日程轴”、“右侧常驻清单”的公告栏布局，路过扫一眼 2 秒获取重点。
- **双端销项与防误触：** 平板端支持长按 0.5 秒完成勾选并弹出 5 秒撤销条；语音端支持对小爱说“划掉/完成了某某事项”，两处操作状态实时同步。
- **定时主动播报：** 对配置了 `remind_at` 或进入纪念日提前预警期的事项，到点由小爱音箱主动语音播报，避免家人未路过屏幕而漏看。
- **自动清理与轮转：** 每天凌晨自动归档已过期的一次性日程，自动重置当天命中的周期性任务状态，保持主屏长期清爽。

---

## 3. 系统总体架构与技术选型

```text
[ 多端录入 ]
  ├── 小爱音箱（语音：记事 / 销项 / 撤销）──▶ Songloft (MIoT 插件 Webhook)
  ├── 远程异步入口（飞书 Bot 长连接 / Tailscale 访问 H5）──────────┐
  └── 自用 /admin 后台 & 安卓平板 触摸操作 ──────────────────────┤
                                                                   ▼
[ 本地 Mac 后端：FastAPI 单体服务（同局域网） ]
  ├── 1. Webhook 入口：触发词过滤 + 去重 ──▶ 秒回 200 OK ──▶ BackgroundTasks
  ├── 2. Agent 路由层：多模态 LLM + Pydantic 强 Schema 校验
  ├── 3. 确定性引擎：周期规则解析 + 农历/倒计时换算（lunar-python）+ 定时调度
  ├── 4. 存储层：SQLite 单文件 + family_profile.yaml（家庭常识文本）
  └── 5. 输出层：SSE 实时推送平板 + 调 Songloft API 发小爱 TTS 播报
                                                                   │
                                                                   ▼
[ 展示终端：安卓平板（11 寸横屏）+ Fully Kiosk Browser ]
  └── React / Vue 单页公告栏（SSE 心跳重连 + 前摄人来亮屏 + 夜间定时息屏）

```

| 层级           | 选型方案                              | 选型理由                                                                                          |
| -------------- | ------------------------------------- | ------------------------------------------------------------------------------------------------- |
| **语音网关**   | **Songloft（现有）**                  | 复用已运行的 MIoT 智能音箱插件，避免多程序同时轮询小米账号触发风控，听歌与看板指令共享同一通道    |
| **后端框架**   | **Python + FastAPI**                  | 原生 `asyncio` 支撑异步 Webhook、SSE 长连接与定时任务，与 Pydantic 生态无缝配合                   |
| **AI 与护栏**  | **多模态 LLM + Pydantic**             | 强制 Structured Outputs 输出 JSON Schema，配合纯文本 `family_profile` 注入常识，免去 RAG 维护成本 |
| **农历与日期** | **lunar-python / APScheduler**        | 确定性完成公农历转换、倒计时天数计算、凌晨轮转及到点播报调度                                      |
| **数据存储**   | **SQLite**                            | 单文件零运维，家庭场景数据量极小，备份只需定时拷贝 `.db` 文件                                     |
| **前端展示**   | **React / Vue + Fully Kiosk Browser** | 安卓平板（骁龙 870 + 11 寸 2.8K LCD）性能充裕且不烧屏，Kiosk 容器提供人来亮屏与防误退出           |

---

## 4. 核心模块技术设计

### 4.1 语音网关集成（Songloft Webhook + TTS）

- **Webhook 注册：** 在 Songloft 的 MIoT 插件开启“对话监听”并勾选受管小爱设备，注册内网接收地址（`POST /api/v1/jsplugin/miot/conversation/webhooks`）。因 Webhook 不带签名且推送失败不重试，须走本机或同内网直连。
- **触发词隔离：** 避开 Songloft 点歌口令（“播放/歌单”）和小米原生提醒词（“提醒我”），固定专属前缀：
- 新增：`小黑板记一下…` / `家里记一下…`
- 销项：`小黑板完成了…` / `划掉…`
- 撤销：`小黑板撤销上一条`

- **异步处理与去重：** 接口提取 `messages[].message.response.answer[].question` 后，基于 `(device_id, timestamp_ms)` 做幂等去重；Webhook 立即返回 `200 OK`，将大模型解析和数据库写入放入 `BackgroundTasks`。
- **语音回执：** 处理完成后，使用 Songloft 永久访问 Token 调用其 MIoT 插件 TTS 接口（路径以本地 Songloft Swagger 文档为准），将 30 字以内的简短回执精准播报回原 `device_id`。

### 4.2 数据模型设计（SQLite 单表）

```sql
CREATE TABLE items (
    id                 TEXT PRIMARY KEY,
    type               TEXT NOT NULL,          -- 'highlight' | 'event' | 'list' | 'countdown'
    title              TEXT NOT NULL,          -- 展示标题
    due_at             DATETIME,               -- 下一次触发/展示的公历时间
    remind_at          DATETIME,               -- 触发小爱主动 TTS 播报的时间
    recurrence_type    TEXT DEFAULT 'none',    -- 'none' | 'daily' | 'weekly' | 'monthly' | 'yearly' | 'interval_days'
    recurrence_val     TEXT,                   -- weekly:'1,3,5' | monthly:'15' | yearly:'05-20' | interval_days:'3'
    is_lunar           INTEGER DEFAULT 0,      -- 1 表示按农历计算
    countdown_mode     TEXT DEFAULT 'down',    -- 'down'(倒数) | 'up'(正数)
    remind_before_days INTEGER DEFAULT 0,      -- 纪念日提前几天上屏高亮与播报
    status             TEXT DEFAULT 'active',  -- 'active' | 'done' | 'archived'
    source_raw         TEXT,                   -- 原始语音/文本/图片路径，用于溯源纠错
    created_at         DATETIME DEFAULT CURRENT_TIMESTAMP
);

```

### 4.3 Agent 意图路由与确定性护栏

- **全量活跃上下文注入：** 触发语音销项时，从 SQLite 查出当前所有 `status='active'` 的 `{id, title, recurrence_type}`（通常 5–20 条）注入 Prompt，要求模型严格匹配真实 `target_item_id`，禁止编造。
- **区分“本次完成”与“删除规则”：** 防止口语说“今天浇花搞定了”误删周期任务。`complete_once` 仅将 `status` 置为 `done`（保留规则等待下次自动重置），只有明确说“取消/删除某重复提醒”触发 `delete_rule` 时才置为 `archived`。
- **Pydantic Schema 定义：**

```python
from typing import Literal, Optional
from pydantic import BaseModel, Field

class NewItemSchema(BaseModel):
    type: Literal["highlight", "event", "list", "countdown"]
    title: str
    due_at: Optional[str] = Field(None, description="公历 ISO 时间，如 2026-05-20T20:00:00")
    remind_at: Optional[str] = Field(None, description="需要小爱播报的具体时间")
    recurrence_type: Literal["none", "daily", "weekly", "monthly", "yearly", "interval_days"] = "none"
    recurrence_val: Optional[str] = Field(
        None,
        description="weekly填1-7逗号分隔如'1,3,5'；monthly填日期如'15'；yearly填'MM-DD'；interval_days填天数"
    )
    is_lunar: bool = Field(False, description="用户明确提到农历/阴历时为 true")
    countdown_mode: Literal["down", "up"] = "down"
    remind_before_days: int = Field(0, description="提前几天提醒，纪念日默认可给 3")

class VoiceAction(BaseModel):
    intent: Literal["create", "complete_once", "delete_rule", "undo", "ambiguous", "not_found"]
    new_item: Optional[NewItemSchema] = None
    target_item_id: Optional[str] = None
    candidates: list[str] = Field(default_factory=list, description="模糊匹配到多条时返回候选标题")
    tts_reply: str = Field(..., max_length=30)

```

- **定时调度引擎（确定性逻辑）：**
- **每日 00:05 轮转任务：** 归档已过期的一次性日程；扫描 `recurrence_type != 'none'` 且未归档记录，命中当天规则的重置 `status='active'` 并刷新 `due_at`/`remind_at`；调用 `lunar-python` 重算所有 `countdown` 条目的剩余/已过天数，进入 `remind_before_days` 窗口的自动提升为顶部强提醒并安排当日早间 TTS 播报。
- **每分钟播报扫描：** 扫描到达 `remind_at` 且未播报的事项，调用 Songloft TTS 接口播报。

### 4.4 展示端交互与稳定性设计（安卓平板）

- **SSE 防假死与状态对齐：** 后端每 30 秒发送 `: ping\n\n` 心跳，前端超 60 秒未收到心跳强制重建 `EventSource`；同时监听 `visibilitychange` 与 `online` 事件，每次亮屏或断网重连自动请求 `GET /api/items` 全量同步。
- **防光污染与屏幕管理：** 在 `Fully Kiosk Browser` 中启用前置摄像头移动侦测（人来亮屏、无人息屏），配置夜间免打扰时段（如 23:00–07:00 彻底关闭亮屏检测）及自动暗黑主题；闲置 10 分钟可切换家庭相册屏保。
- **长期插电电池保护：** 开启澎湃 OS 电池保护限制充电上限，同时配合智能插座做定时充放电（或 30%–80% 电量联动），防止长期满电鼓包。

---

## 5. 本地 Mac 局域网部署与运维方案

### 5.1 局域网通信配置

- **Songloft ↔ FastAPI：** 同跑在宿主机时 Webhook 填 `[http://127.0.0.1:8000/api/xiaoai/webhook](http://127.0.0.1:8000/api/xiaoai/webhook)`；使用容器编排时置于同一 `docker-compose` 网络，通过服务名互通（如 `http://family-agent:8000/api/xiaoai/webhook`）。
- **安卓平板 ↔ Mac：** 直接访问 `http://<Mac固定局域网IP>:8000`。

### 5.2 Mac 7×24 小时运行必配清单

1. **固定内网 IP：** 在路由器 DHCP 静态分配中将 Mac 的 MAC 地址与固定 IP 绑定，防止重启换 IP 导致平板断连。
2. **禁用系统休眠：** 仅允许关闭显示器，防止半夜断网或定时播报失效：

```bash
sudo pmset -a sleep 0 disksleep 0 displaysleep 10 womp 1

```

3. **监听全网卡与防火墙放行：** 启动命令绑定 `--host 0.0.0.0`，并在 macOS 防火墙中放行对应进程或容器端口。
4. **进程守护与开机自启：** 采用容器 `restart: unless-stopped` 或 macOS `launchd`（`~/Library/LaunchAgents/*.plist`）托管进程。
5. **代理工具内网绕过：** 若 Mac 开启了代理（尤其是 TUN 模式），须将 `127.0.0.1`、`localhost` 及局域网段（如 `192.168.0.0/16`）加入直连/Bypass 规则。

### 5.3 远程录入与运维兜底

- **零公网暴露远程访问：** 飞书机器人采用 WebSocket 长连接模式（本地主动外连，无需公网入口）；外部管理后台通过 Tailscale 等私有组网直连 Mac 内网地址。
- **静默断连告警与备份：** 每日定时巡检 Songloft 接口与小米登录态（异常时推送告警至手机），每日凌晨定时压缩备份 SQLite `.db` 文件；按需提供标准 `.ics` 只读日历订阅链接供手机系统日历同步。

---

## 6. 分阶段实施路线（Roadmap）

| 阶段                              | 核心目标                       | 交付物与验收标准                                                                                                                     |
| --------------------------------- | ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------ |
| **Phase 1：确定性看板 MVP**       | 跑通展示、后台管理与局域网部署 | FastAPI + SQLite + SSE 后端、3 区公告栏前端、`/admin` 后台；Mac 配置好固定 IP/防休眠，安卓平板 全屏运行，后台改动 1 秒内无刷新同步。 |
| **Phase 2：打通小爱语音闭环**     | 跑通“说出来就上屏/销项/撤销”   | 对接 Songloft Webhook 与 TTS 接口、上线 Pydantic 意图路由与去重逻辑；实测触发词在 3 秒内完成上屏并播报语音回执。                     |
| **Phase 3：周期、倒计时与自动化** | 补齐高频家庭规则并降低维护负担 | 上线日/周/月/间隔重复引擎、`lunar-python` 公农历倒计时、到点小爱主动播报与凌晨自动归档。                                             |
| **Phase 4：远程录入与长效运维**   | 完善外出录入与长期稳定性保障   | 接入飞书 Bot（长连接、上线 Songloft 健康巡检告警、SQLite 每日自动备份及平板智能插座充放电策略。                                      |
