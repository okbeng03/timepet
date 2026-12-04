# Implementation Plan: 儿童 AI 时间管理器（TimePet）

**Branch**: `001-ai-kids-time-manager` | **Date**: 2026-11-06 | **Spec**: [specs/001-ai-kids-time-manager/spec.md](./spec.md)

**Input**: 功能规格 `specs/001-ai-kids-time-manager/spec.md`（含 7 条 Clarifications）

**Note**: 本文件由 `/speckit.plan` 命令填充；其结构描述执行工作流。

## Summary

为 6–12 岁儿童打造运行于树莓派 5 的语音优先 AI 时间管理器：纯语音交互（唤醒词 + 本地识别与意图），屏幕常驻时钟，任务"到达提醒→确认→自动倒计时"流程，番茄工作法，宠物多态（idle/listening/thinking/speaking/happy/sad）canvas 界面（UI schema 驱动、组件注册式），云端 AI（闲聊/知识问答/联网检索，统一 harness 编排，记忆与评估），积分成长与每日聊天限额。设备端 SQLite 保证离线可用，联网时与管理后台（FastAPI + SQLite，React 19 + Ant Design 6 管理端）双向同步。

## Technical Context

**Language/Version**: 后端均为 Python 3.12 + FastAPI 0.162（Pydantic v2 类型契约）；前端均为 React 19 + TypeScript（strict）+ Vite + axios；管理端 UI 组件库 Ant Design 6

**Primary Dependencies**: react-konva（设备端 Canvas 场景渲染）；SQLAlchemy 2.x + SQLite、uvicorn、httpx、Vosk（本地唤醒词/ASR）、piper（本地 TTS）、bcrypt/PyJWT（管理端鉴权）

**Storage**: 设备端 SQLite（`device.db`，本地权威数据 + 同步出站队列）；后台 SQLite（`admin.db`，镜像数据 + 评估 + 配置下发源）

**Testing**: pytest + pytest-asyncio + httpx（两个后端）；Vitest + Testing Library（两个前端）；Playwright（设备端 kiosk 冒烟）。覆盖率目标：核心业务模块分支 ≥90%，总体行 ≥80%

**Target Platform**: 设备端 = 树莓派 5（Pi OS，Chromium `--kiosk` 800×480 全屏，USB 麦克风/扬声器，PipeWire/ALSA）；管理端 = 家长电脑桌面浏览器（局域网）

**Project Type**: 单体仓库四模块 —— 设备端（`device-frontend` + `device-backend`）与后台管理（`admin-frontend` + `admin-backend`）

**Performance Goals**: 交互/状态变化可见反馈 ≤0.1s（SC-004，canvas 按需重绘）；唤醒→聆听 ≤2s（SC-001）；AI 首答开始 ≤5s（SC-005）；闹钟/倒计时触发偏差 ≤5s（SC-003）

**Constraints**: 纯语音交互、屏幕仅展示（FR-017）；≤2 用户（FR-001）；本地：唤醒/ASR/简单意图，云端：闲聊/知识文档/联网检索（FR-026）；断网本地功能可用（FR-024）；儿童内容双层安全过滤（FR-023）；SQLite 无外部数据库服务；本地开发 uv、树莓派 venv+pip

**Resource Budgets**（行业标准，CHK031 决议）: CPU 使用率 ≤80%、内存占用 ≤80%（10 分钟滑动均值）；SoC 温度 soft limit 80°C / hard limit 85°C（树莓派官方降频阈值）。超限降级序列：暂停云端 AI 与 TTS 预热 → 降低 ASR 采样率/并发 → 仅保留本地时间管理功能；回落至 75°C / 70% 后逐级恢复。录音文件本地 7 天滚动删除（CHK030），避免磁盘增长。

**Scale/Scope**: 1 台设备、≤2 用户、家庭局域网；本期无移动端 App/多设备同步（spec 假设）

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

**Gates** (from `.specify/memory/constitution.md`; mark each PASS/FAIL with evidence):

- **I. 代码质量**: PASS — 公共接口全量类型化（Pydantic v2 模式 / TS strict）；新依赖（react-konva、Vosk、piper）经 research.md D1/D3/D6 替代方案论证后引入；公共模块带文档注释；无死代码
- **II. 测试标准（不可协商）**: PASS — 每用户故事先写失败测试再实现；调度器/积分/同步引擎/安全过滤四类关键模块分支覆盖 ≥90%；总体行覆盖 ≥80%；tasks.md 将把测试任务置于实现任务之前
- **III. 用户体验一致性**: PASS — 全部设备界面由 UI schema + Theme 设计令牌 + 组件注册表渲染（宪法设计令牌要求的落地机制）；宠物状态（初始五态，可扩展 sad）与加载/空/错误/成功态在 schema 层统一定义；错误提示儿童可读（FR-023）
- **IV. 性能要求**: PASS — 预算量化于 spec（SC-001..005/010）；canvas 仅状态变更触发重绘，**UI schema transitions 过渡期间按 duration/easing 逐帧插值（属状态变更驱动的受控渲染，动画期间 profiling 纳入预算核验）**；云端 AI 经 harness 超时/降级策略保障首答预算；优化须以 profiling 数据为准

Any FAIL MUST be justified in Complexity Tracking below or the plan MUST be revised.

## Project Structure

### Documentation (this feature)

```text
specs/001-ai-kids-time-manager/
├── plan.md              # 本文件（/speckit.plan 输出）
├── research.md          # Phase 0 输出（技术决策与替代方案论证）
├── data-model.md        # Phase 1 输出（实体、状态机、校验规则、同步权威矩阵）
├── quickstart.md        # Phase 1 输出（端到端验证指南）
├── contracts/           # Phase 1 输出（接口契约）
│   ├── device-api.md    # 设备前端 ↔ 设备后端（REST + WebSocket 事件）
│   ├── admin-api.md     # 管理前端 ↔ 管理后端（REST）
│   └── sync-api.md      # 设备后端 ↔ 管理后端（双向同步）
└── tasks.md             # Phase 2 输出（/speckit.tasks 已生成，151 项）
```

### Source Code (repository root)

```text
device-backend/            # 树莓派设备端 FastAPI 服务（音频链路、调度、harness、同步）
├── src/
│   └── app/
│       ├── api/          # REST 路由（state/users/tasks/alarms/pomodoro/points/chat/ui-schema）
│       ├── ws/           # WebSocket 事件推送（宠物状态/倒计时/提醒/积分/主题变更）
│       ├── core/         # 配置、错误定义（儿童可读文案）、日志
│       ├── models/       # SQLAlchemy 实体 + Pydantic 模式（device.db）
│       ├── services/     # 调度器（闹钟/任务提醒/倒计时）、积分、使用限额、同步引擎
│       ├── voice/        # 唤醒词检测、流式 ASR、意图模板引擎（本地，Vosk）
│       ├── tts/          # piper 本地 TTS（可选云端增强，离线自动回退）
│       ├── harness/      # LLMProvider/SearchProvider 抽象、记忆、双层安全过滤、评估记录
│       └── ui_schema/    # schema/主题/组件注册表解析、版本与下发
└── tests/
    ├── unit/
    ├── contract/
    └── integration/

device-frontend/           # 设备端 React 19 + canvas 界面（800×480 kiosk，纯展示无触摸）
├── src/
│   ├── canvas/           # react-konva 舞台、场景图、按需重绘调度
│   ├── components/       # 注册式渲染组件：date/status/time/countdown/pet/voice（FR-039）
│   ├── schema/           # UI schema 解析器、主题令牌应用、组件注册表
│   ├── services/         # axios REST 客户端、WebSocket 订阅
│   └── state/            # 宠物状态机、倒计时/番茄钟订阅、限额状态
└── tests/                # Vitest + Testing Library（schema 解析与组件逻辑为纯函数）

admin-backend/             # 后台管理 FastAPI 服务（鉴权、数据管理、评估、配置下发）
├── src/
│   └── app/
│       ├── api/          # /admin/api/*（auth/users/tasks/alarms/points/llm/ui/sync）
│       ├── core/
│       ├── models/       # SQLAlchemy 实体 + Pydantic 模式（admin.db）
│       ├── services/     # 同步接收/下发（版本递增）、评估、积分规则配置
│       └── security/     # OAuth2 Password + JWT + bcrypt
└── tests/

admin-frontend/            # 后台管理 React 19 + Ant Design 6 界面
├── src/
│   ├── pages/            # 用户/任务/闹钟/积分/LLM 记录与评估/界面设计/主题设计/组件注册/同步状态
│   ├── services/         # axios 客户端（JWT 注入）
│   └── components/
└── tests/
```

**Structure Decision**: 四模块单体仓库。音频与调度独占于 device-backend（浏览器后台节流会破坏 ±5s 触发精度，见 research.md D8）；device-frontend 仅渲染 schema 并订阅 WS；两库 SQLite 各自独立满足 FR-024 离线约束；管理端写配置经 sync-api 版本化下发，设备用户数据经出站队列上行（research.md D7）。

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|

（无违反项。三项新依赖与双向同步的必要性论证：react-konva/Vosk/piper 见 research.md D3/D6，双向同步见 D7 —— 均为满足用户指定约束（canvas、离线、双库）的最小代价方案，未构成宪法原则违反。）
