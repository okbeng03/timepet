# Tasks: 儿童 AI 时间管理器（TimePet）

**Input**: Design documents from `specs/001-ai-kids-time-manager/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/, quickstart.md, `.specify/memory/constitution.md`

**Tests**: MANDATORY per Constitution Principle II (测试标准, NON-NEGOTIABLE) — 每个阶段的测试任务 MUST 先编写并确认失败，再进入实现。

**Priority Adjustment（2026-11-06）**: 应用初始化完成后，**先实现 UI schema 渲染原型**（Phase 3），在桌面浏览器 800×480 逻辑视口（letterbox 居中）验证三层渲染、四组合布局与 6 个默认组件；原型确认（T040）后再进入语音与业务故事，并移除调试代码（T041）。

**Organization**: 先技术原型（Phase 3），再按用户故事分组（Phase 4–9），保证每个故事可独立实现与测试。

## Format: `[ID] [P?] [Story] Description`

- **[P]**: 可并行执行（不同文件、无未完成依赖）
- **[Story]**: 所属用户故事（US1–US6）；Setup / Foundational / UI 原型 / Polish 无标签
- 每个任务描述包含精确文件路径

## Path Conventions

```text
device-backend/   src/app/{api,ws,core,models,services,voice,tts,harness,ui_schema} + tests/{unit,contract,integration}
device-frontend/  src/{canvas,components,schema,services,state} + src/dev (临时调试) + tests/
admin-backend/    src/app/{api,core,models,services,security} + tests/{unit,contract,integration}
admin-frontend/   src/{pages,services,components} + tests/
```

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 四模块工程脚手架与质量门禁

- [X] T001 创建单体仓库骨架：四个模块目录、根 README、`.gitignore`（Python `__pycache__`/`.venv`、Node `node_modules`/`dist`）与 `docs/` 目录，按 plan.md Project Structure
- [X] T002 初始化 `device-backend`：`pyproject.toml`（Python 3.12、FastAPI 0.162、SQLAlchemy 2.x、uvicorn、httpx、Vosk、piper、pydantic-settings；ruff + mypy strict；pytest + pytest-asyncio + pytest-cov），`src/app/__init__.py` 包结构
- [X] T003 [P] 初始化 `admin-backend`：`pyproject.toml`（FastAPI、SQLAlchemy、bcrypt、PyJWT、ruff/mypy/pytest-cov），`src/app/__init__.py` 包结构
- [X] T004 [P] 初始化 `device-frontend`：Vite + React 19 + TS strict + react-konva + axios + Zustand；Vitest + Testing Library；Playwright（800×480 viewport），`package.json`/`tsconfig.json`/`vite.config.ts`/`playwright.config.ts`
- [X] T005 [P] 初始化 `admin-frontend`：Vite + React 19 + TS strict + Ant Design 6 + axios + 路由；Vitest + Testing Library，`package.json`/`tsconfig.json`/`vite.config.ts`
- [X] T006 [P] 质量门禁脚本 `scripts/ci.sh`：lint + 类型检查 + 全部测试 + 覆盖率阈值（总体行 ≥80%，scheduler/points/sync/safety/usage_limit 分支 ≥90%）；`.github/workflows/ci.yml` 引用该脚本
- [X] T007 [P] 环境与开发脚本：`device-backend/.env.example`、`admin-backend/.env.example`、`scripts/dev.sh`（四服务启动）、`scripts/kiosk.sh`（Chromium `--kiosk` 800×480）

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 两库基座、统一响应与错误、鉴权、WS 通道、同步协议基座、前端基座

**⚠️ CRITICAL**: 本阶段完成前不得开始任何后续阶段

- [X] T008 设备库基座：SQLAlchemy 2.x `Base` + `AuditMixin` + engine/session + `create_all` 启动引导，`device-backend/src/app/models/base.py`、`src/app/models/db.py`
- [X] T009 [P] 管理库基座：同上，`admin-backend/src/app/models/base.py`、`src/app/models/db.py`
- [X] T010 设备端 core：`pydantic-settings` 配置 + 统一响应包装 `{code,data,msg}`（msg 儿童可读）+ 结构化日志，`device-backend/src/app/core/config.py`、`core/response.py`、`core/errors.py`、`core/logging.py`
- [X] T011 [P] 管理端 core + 安全模块（bcrypt、JWT 1 天、密码策略、失败仅记日志；FR-019），`admin-backend/src/app/core/*`、`src/app/security/auth.py`、`security/password.py`
- [X] T012 [P] 设备端路由骨架：`/healthz` + 路由注册 + 依赖注入，`device-backend/src/app/api/router.py`、`src/app/main.py`
- [X] T013 [P] 管理端路由骨架：`/admin/api/healthz` + 路由注册 + JWT 依赖，`admin-backend/src/app/api/router.py`、`src/app/main.py`
- [X] T014 设备端 WS 基座：连接管理器 + 事件信封 + 广播 API，`device-backend/src/app/ws/hub.py`、`ws/events.py`
- [X] T015 [P] 同步协议契约测试（先失败），`device-backend/tests/contract/test_sync_protocol.py`、`admin-backend/tests/contract/test_sync_protocol.py`
- [X] T016 同步协议基座（两后端）：全局 `version`、`/sync/upsert`、`/sync/pull`、设备 Token、SyncQueue 模型，`admin-backend/src/app/api/sync.py`、`src/app/services/versioning.py`、`device-backend/src/app/services/sync_queue.py`、`src/app/models/sync_queue.py`
- [X] T017 [P] 设备前端基座：axios 解包与儿童可读错误、WS 客户端（重连重拉快照）、宠物状态 store，`device-frontend/src/services/http.ts`、`src/services/ws.ts`、`src/state/pet_store.ts`
- [X] T018 [P] 管理前端基座：axios（JWT + 401 跳登录）、AntD 布局路由、登录页与守卫，`admin-frontend/src/services/http.ts`、`src/App.tsx`、`src/pages/login.tsx`
- [X] T019 测试夹具：内存 SQLite、可控假时钟、Fake LLM/SearchProvider、WS 测试客户端，`device-backend/tests/conftest.py`、`admin-backend/tests/conftest.py`
- [X] T125 （原 US6，前移以解除 US5 阻塞）管理端同步端点（upsert 应用、pull 下发、status），`admin-backend/src/app/api/sync.py`
- [X] T126 （原 US6，前移以解除 US5 阻塞）设备端同步引擎（出站队列/退避/死信、静默同步），`device-backend/src/app/services/sync.py`

**Checkpoint**: 基座就绪 — 进入 UI 原型阶段

---

## Phase 3: UI Schema 渲染原型（优先，非用户故事）

**Goal**: 在桌面浏览器 800×480 逻辑视口（letterbox 居中）验证三层渲染（容器/主题/组件）、四组合布局与 6 个默认组件；用 dev 调试面板切换 `single/dual × normal/focus` 查看效果与过渡；经人工确认后移除调试代码。

**Independent Test**: `npm run dev` 打开浏览器 → 画布居中 → 调试面板切换四种组合 → 各组件按基线渲染；确认后无调试面板残留。

### Tests for UI Prototype (MANDATORY) ⚠️

- [X] T020 [P] 单元测试：schema 校验（四组合齐全、panel 互斥、实例 bounds 基于 panel 且不越界、`show`/userState、每用户至多 1 pet/1 countdown、`date`/`time` 各至多 1 个、pet `key` 必填、未绑定实例按 (panel, component) 唯一），`device-frontend/tests/schema_validate.test.ts`
- [X] T021 [P] 单元测试：容器解析（mode×layout 选择、bounds/align/verticalAlign/zIndex、userState 过滤、未绑定实例按全局 mode），`device-frontend/tests/container.test.ts`
- [X] T022 [P] 单元测试：主题令牌应用（colors/font/spacing/sizes/countdown 阈值，无硬编码）+ 注册表查找与未注册占位，`device-frontend/tests/theme_tokens.test.ts`、`tests/registry.test.ts`
- [X] T023 [P] 组件测试：date（年月日）/status（闹钟+待办数）/time（HH:mm）/countdown（四档配色 + 番茄 icon）/pet（像素风六态帧）/voice（文本），`device-frontend/tests/components/*.test.tsx`
- [X] T024 [P] E2E 测试：800×480 视口居中 + 四组合切换 + 过渡动画 + 调试面板切换，`device-frontend/tests/e2e/prototype.spec.ts`

### Implementation for UI Prototype

- [X] T025 视口基座：800×480 逻辑画布在浏览器窗口内 letterbox 居中（不缩放内容），`device-frontend/src/canvas/viewport.tsx`
- [X] T026 默认 UI schema 实例：四组合 mode×layout 布局（header `date`、body `time`，按 spec「默认组件与四种 mode×layout 组合布局」坐标；panel 互斥、实例 bounds 相对 panel；transitions 以 mode 为键），`device-frontend/src/schema/default_schema.ts`
- [X] T027 默认主题 `default`：colors/font/spacing/sizes + countdown 四档阈值（0.5/0.25/0.1），`device-frontend/src/schema/default_theme.ts`
- [X] T028 组件注册表 + `render(context)` 契约 + 构建期 `path` 映射 + 未注册占位，`device-frontend/src/schema/registry.tsx`、`src/schema/render_context.ts`、`src/schema/placeholder.tsx`
- [X] T029 运行时状态 store（原型期 mock 驱动，**临时，T041 删除 mock 开关**）：users/userState/pet_state/voice/countdown/pomodoro/usage_limit/mode/layout，`device-frontend/src/state/runtime_store.ts`
- [X] T030 容器解析器：按 mode/layout 选组合、panel/实例坐标计算、align/verticalAlign/zIndex、userState 过滤、date/time 唯一校验，`device-frontend/src/canvas/container.tsx`
- [X] T031 过渡播放器：`transitions.default` + 按 mode 的 `from→to` 规则（single↔dual 用 default，duration/easing 插值），`device-frontend/src/canvas/transitions.ts`
- [X] T032 [P] `date` 组件（年月日），`device-frontend/src/components/date.tsx`
- [X] T033 [P] `status` 组件（是否有启用闹钟 + 今日待办数量；今日 = `start_at` 当日且状态 ∈ {pending, reminder_unconfirmed, in_progress}），`device-frontend/src/components/status.tsx`
- [X] T034 [P] `time` 组件（HH:mm 24 小时制，矢量随 bounds 自适应），`device-frontend/src/components/time.tsx`
- [X] T035 [P] `countdown` 组件（中心时间 + 矢量圆环，按当前阶段剩余比例四档着色；番茄模式 work/break icon；专注段/休息段各自独立 countdown 时长），`device-frontend/src/components/countdown.tsx`
- [X] T036 [P] `pet` 组件（卡皮巴拉像素风、idle/listening/thinking/speaking/happy/sad 帧动画、矢量自适应），`device-frontend/src/components/pet.tsx`
- [X] T037 [P] `voice` 组件（当前语音文本，footer 铺满），`device-frontend/src/components/voice.tsx`
- [X] T038 原型调试面板（**临时，T041 删除**）：切换 single/dual × normal/focus、模拟 user1/user2 倒计时与语音状态、触发过渡，`device-frontend/src/dev/debug_panel.tsx`
- [X] T039 原型验证说明：浏览器 800×480 验证步骤与四组合截图清单，`docs/ui-prototype.md`
- [X] T040 原型评审确认（人工）：逐组合核对布局基线、组件效果与过渡，记录确认/变更项到 `docs/ui-prototype.md`（**确认前不进入 Phase 4**）
- [ ] T041 移除调试代码（确认后）：删除 `src/dev/debug_panel.tsx` 与调试开关，保留正式 mode/layout 切换逻辑

**Checkpoint**: UI 原型确认 — 可继续用户故事

---

## Phase 4: User Story 1 - 语音唤醒与宠物状态交互 (Priority: P1) 🎯 MVP

**Goal**: 唤醒词识别（家长录入的任意 2–4 字文本动态生成关键词表）→ 2s 内 listening → thinking → speaking 问候；双用户识别；非唤醒词不误触发；并发唤醒互斥提示；播报期打断二次确认；WakeAttempt 记录；原型 pet/voice 组件接入实时状态。覆盖 FR-001~FR-004、FR-030；SC-001、SC-004。

**Independent Test**: 说出各用户唤醒词验证状态切换与用户识别；说日常语句保持 idle；同时说两个唤醒词得到"一个一个来"提示。不依赖时间管理与聊天功能。

### Tests for User Story 1 (MANDATORY) ⚠️

- [X] T042 [P] [US1] 契约测试：`GET /api/state`、`GET /api/users`、WS `pet_state`，`device-backend/tests/contract/test_state_users.py`、`tests/contract/test_ws_pet_state.py`
- [X] T043 [P] [US1] 单元测试：宠物状态机迁移 + 打断确认超时（默认 5s 继续播报），`device-backend/tests/unit/test_pet_state.py`
- [X] T044 [P] [US1] 单元测试：唤醒词校验与动态关键词表、WakeAttempt（含并发歧义），`device-backend/tests/unit/test_wakeword.py`、`tests/unit/test_wake_attempt.py`
- [X] T045 [P] [US1] 集成测试：唤醒 A ≤2s、唤醒 B 加载 B 数据、非唤醒词 idle、并发唤醒提示、打断确认，`device-backend/tests/integration/test_wake_flow.py`
- [X] T046 [P] [US1] 前端测试：WS 事件驱动 pet 六态动画与 voice 文本更新，`device-frontend/tests/pet_ws.test.tsx`

### Implementation for User Story 1

- [X] T047 [P] [US1] User 模型与仓储（≤2 用户），`device-backend/src/app/models/user.py`、`src/app/services/users.py`
- [X] T048 [P] [US1] WakeAttempt 模型与记录服务，`device-backend/src/app/models/wake_attempt.py`、`src/app/services/wake_attempt.py`
- [X] T049 [US1] 音频采集与 Vosk 流式 ASR 管线（PipeWire/ALSA、端点检测、模型常驻），`device-backend/src/app/voice/pipeline.py`
- [X] T050 [US1] 动态唤醒词检测（文本→关键词表、并发互斥、耗时打点），`device-backend/src/app/voice/wakeword.py`
- [X] T051 [US1] 宠物状态机服务 + WS 广播，`device-backend/src/app/services/pet_state.py`
- [X] T052 [US1] piper TTS 封装（流式合成、可中断、离线回退），`device-backend/src/app/tts/piper_engine.py`
- [X] T053 [US1] 打断二次确认流程，`device-backend/src/app/services/interrupt.py`
- [X] T054 [US1] 最小意图路由与问候，`device-backend/src/app/voice/intent.py`
- [X] T055 [US1] `GET /api/state`、`GET /api/users` 实现，`device-backend/src/app/api/state.py`、`src/app/api/users.py`
- [X] T056 [US1] 前端接入实时状态：WS pet_state/voice_text 驱动 pet/voice 组件（重连拉 `/api/state` 对齐），`device-frontend/src/state/runtime_store.ts`、`src/services/ws.ts`、`src/App.tsx`

**Checkpoint**: US1 可独立演示（唤醒→状态→问候）

---

## Phase 5: User Story 2 - 语音时间管理 (Priority: P1)

**Goal**: 查时、闹钟（重复/贪睡）、任务九态、番茄钟（独立与拆分）、提醒排队、FR-029 过期任务提醒；`time`/`countdown`/`status` 组件接真实数据与 `ui_mode` 切场。覆盖 FR-005~FR-009、FR-014、FR-025、FR-029、FR-032、FR-033；SC-002、SC-003、SC-006。

**Independent Test**: 唤醒后依次说查时/设闹钟/建任务/确认开始/开启番茄钟，逐项验证结果与界面表现。

### Tests for User Story 2 (MANDATORY) ⚠️

- [X] T057 [P] [US2] 契约测试：tasks/alarms/pomodoro 与 WS `countdown`/`task_reminder`/`alarm_fired`/`pomodoro`，`device-backend/tests/contract/test_tasks.py`、`test_alarms.py`、`test_pomodoro.py`
- [X] T058 [P] [US2] 单元测试：Task 九态状态机（非法迁移、time_ended 超时→ended_unconfirmed），`device-backend/tests/unit/test_task_state.py`
- [X] T059 [P] [US2] 单元测试：调度器（tick/恢复/重复规则/贪睡/跨午夜/±5s），`device-backend/tests/unit/test_scheduler.py`
- [X] T060 [P] [US2] 单元测试：改期/延期复制、remark 问答、取消参与分，`device-backend/tests/unit/test_task_actions.py`
- [X] T061 [P] [US2] 单元测试：番茄钟（独立/拆分静默切换），`device-backend/tests/unit/test_pomodoro.py`
- [X] T062 [P] [US2] 集成测试：语音时间管理全链路 + **断网（无云端）下唤醒/查时/闹钟/倒计时/番茄钟本地可用**（FR-024），`device-backend/tests/integration/test_time_management.py`
- [X] T063 [P] [US2] 前端测试：time/countdown/status 真实数据渲染、圆环阈值档位、pomodoro icon，`device-frontend/tests/components/time_real.test.tsx`

### Implementation for User Story 2

- [X] T064 [P] [US2] Alarm 模型 + 调度器核心，`device-backend/src/app/models/alarm.py`、`src/app/services/scheduler.py`
- [X] T065 [P] [US2] Task 九态 + Countdown 模型（`task_id`/`pomodoro_session_id`/`phase`，专注/休息各一 countdown），`device-backend/src/app/models/task.py`、`src/app/models/countdown.py`
- [X] T066 [P] [US2] PomodoroSession 模型，`device-backend/src/app/models/pomodoro.py`
- [X] T067 [US2] Task 服务（创建/预提醒/确认起算/取消/改期/延期/补确认 + remark 询问），`device-backend/src/app/services/tasks.py`
- [X] T068 [US2] Countdown 服务：任务/番茄阶段倒计时、归零确认、工作段时长累计 + `ui_mode` 广播，`device-backend/src/app/services/countdown.py`
- [X] T069 [US2] Pomodoro 服务：每个专注/休息段启动独立 countdown（phase 标识）、拆分任务静默切换、工作段累计供任务参与时长结算，`device-backend/src/app/services/pomodoro.py`
- [X] T070 [US2] 完整意图模板引擎 + 中文时间槽位，`device-backend/src/app/voice/intent.py`
- [X] T071 [US2] 提醒队列与播报编排 + FR-029 过期任务提醒，`device-backend/src/app/services/reminder_queue.py`
- [X] T072 [US2] Task REST 端点 + `GET /api/status-summary`，`device-backend/src/app/api/tasks.py`
- [X] T073 [US2] Alarm 与 Pomodoro REST 端点，`device-backend/src/app/api/alarms.py`、`src/app/api/pomodoro.py`
- [X] T074 [US2] 前端 time/countdown/status 接真实数据（圆环四档阈值来自主题），`device-frontend/src/components/countdown.tsx`、`src/state/runtime_store.ts`
- [X] T075 [US2] 前端番茄 icon 工作/休息态 + countdown 剩余时间显示，`device-frontend/src/components/countdown.tsx`
- [X] T076 [US2] 前端 `ui_mode` 切场接线（倒计时开始/结束触发组合切换与过渡），`device-frontend/src/state/runtime_store.ts`、`src/App.tsx`
- [X] T155 [US2] 闹钟语音控制（FR-006）：运行时响铃标记（`runtime_state`）、结束/贪睡/删除意图与分发、删除二次确认（`voice/confirmer.py`）；单元测试 `tests/unit/test_confirmer.py`、`test_executor.py`
- [X] T154 [US2] 语音意图最小执行分发：本地识别的时间管理意图接入现有 REST 端点执行并沿用其 WS 广播；未识别保持兜底提示，单元测试 `device-backend/tests/unit/test_executor.py`，实现 `device-backend/src/app/voice/executor.py`
- [X] T152 [P] [US2] 时间管理意图槽位补全（FR-040）：识别缺参意图→儿童友好追问→同一会话窗口内填充→补全后执行；超时/放弃取消。单元测试 `device-backend/tests/unit/test_slot_filler.py`，实现 `device-backend/src/app/voice/slot_filler.py`

**Checkpoint**: US1+US2 = 产品核心 MVP

---

## Phase 6: User Story 3 - AI 陪伴聊天与知识问答 (Priority: P2)

**Goal**: 统一 harness（场景路由/超时失败/双层安全过滤/记忆/会话窗口/任务拆分）、流式 TTS + 打断确认、限额收尾、联网检索；voice 组件展示流式文本。覆盖 FR-010~FR-013、FR-026~FR-028、FR-034~FR-037；SC-005、SC-008。

**Independent Test**: 唤醒后闲聊/问答/检索，验证回答、安全拦截、限额收尾、失败提示。

### Tests for User Story 3 (MANDATORY) ⚠️

- [X] T077 [P] [US3] 契约测试：`/api/chat` SSE、`safety_verdict`、`chat_limit_reached`，`device-backend/tests/contract/test_chat.py`
- [X] T078 [P] [US3] 单元测试：harness 管线（路由/10s 超时=失败/拆分失败不拆分/失败必提示），`device-backend/tests/unit/test_harness.py`
- [X] T079 [P] [US3] 单元测试：双层安全过滤（blocked 不下发前端），`device-backend/tests/unit/test_safety.py`
- [X] T080 [P] [US3] 单元测试：记忆 50 条压缩、会话窗口（5 分钟+话题）、评估不生成记忆，`device-backend/tests/unit/test_memory.py`、`tests/unit/test_conversation.py`
- [X] T081 [P] [US3] 单元测试：限额（时长/次数、零点重置、默认话术、时间管理不受限），`device-backend/tests/unit/test_usage_limit.py`
- [X] T082 [P] [US3] 集成测试：闲聊/问答/检索/限额/失败提示 + **网络不可用时 AI 提示"暂时不可用"、恢复后同步水位推进**（FR-024），`device-backend/tests/integration/test_ai_chat.py`
- [X] T083 [P] [US3] 前端测试：thinking 提示、流式播报中 voice 文本与打断确认，`device-frontend/tests/chat_state.test.tsx`

### Implementation for User Story 3

- [X] T084 [P] [US3] ProviderConfig/SceneModelRoute 模型 + 场景解析，`device-backend/src/app/models/provider.py`、`src/app/harness/routing.py`
- [X] T085 [P] [US3] LlmRecord 模型与落库服务，`device-backend/src/app/models/llm_record.py`、`src/app/services/llm_log.py`
- [X] T086 [P] [US3] Conversation 模型与会话窗口服务，`device-backend/src/app/models/conversation.py`、`src/app/services/conversation.py`
- [X] T087 [P] [US3] Memory 模型与服务，`device-backend/src/app/models/memory.py`、`src/app/services/memory.py`
- [X] T088 [P] [US3] UsageLimit 模型与服务，`device-backend/src/app/models/usage_limit.py`、`src/app/services/usage_limit.py`
- [X] T089 [US3] LLM/Search Provider 抽象 + 场景路由 + 超时失败回退（FR-037），`device-backend/src/app/harness/providers.py`、`src/app/harness/pipeline.py`
- [X] T090 [US3] 双层安全过滤（消费 `safety_filter` 下发），`device-backend/src/app/harness/safety.py`
- [X] T091 [US3] 流式管线（LLM→按句→piper 流式播报 + PromptVersion 注入 + LlmRecord），`device-backend/src/app/harness/stream.py`、`src/app/harness/prompts.py`
- [X] T092 [US3] 检索（白名单、"我去查了一下"、适龄摘要），`device-backend/src/app/harness/search.py`
- [X] T093 [US3] `POST /api/chat` SSE 端点（capability 路由、限额拒绝码），`device-backend/src/app/api/chat.py`
- [X] T094 [US3] 前端 chat 接线：SSE 流式文本经 `voice_text` 展示、thinking/speaking 状态，`device-frontend/src/services/chat.ts`、`src/state/chat_store.ts`
- [X] T148 [US3] 任务拆分与超长任务建议（FR-013）：按记忆与经验评估子任务时长，拆分建议经用户确认后生效，失败回退不拆分，`device-backend/src/app/harness/task_split.py`、`src/app/services/tasks.py`
- [X] T153 [P] [US3] unknown 兜底路由（FR-041）：本地规则未命中转 harness 场景路由，按 capability 走云端能力，遵守限额/安全过滤/失败提示；测试 `device-backend/tests/unit/test_unknown_routing.py`

**Checkpoint**: US3 可独立演示

---

## Phase 7: User Story 4 - 积分奖励与成长升级 (Priority: P2)

**Goal**: 满分/参与分/补足、时长→分值映射、宠物等级（key+level+points）自动换装、升级触发 schema 派生副本与 active 切换、升级庆祝、双用户隔离、管理员扣分。覆盖 FR-014~FR-016；SC-007。

**Independent Test**: 完成任务查看积分、等级与升级动画；用户 B 不受影响；管理员扣分后等级回退。

### Tests for User Story 4 (MANDATORY) ⚠️

- [X] T095 [P] [US4] 单元测试：积分规则（满分/参与分/补足/连续奖励/无难度/隔离/admin_adjust 负数），`device-backend/tests/unit/test_points.py`
- [X] T096 [P] [US4] 契约测试：`GET /api/points`、WS `points`、complete 返回，`device-backend/tests/contract/test_points.py`
- [X] T097 [P] [US4] 集成测试：完成→到账→happy→升级→宠物换装；B 不受影响，`device-backend/tests/integration/test_points_flow.py`

### Implementation for User Story 4

- [X] T098 [P] [US4] PointsRecord + PointsRule（时长→分值映射）模型，`device-backend/src/app/models/points.py`
- [X] T099 [US4] 积分服务（发放/补足/调整、幂等、余额校验），`device-backend/src/app/services/points.py`
- [X] T100 [US4] 等级推导与 schema 派生服务：积分达升级条件 → 解析新 pet 组件 id → 复制当前激活 UI schema 生成新版本并替换 pet 实例 id → 旧版本 `active=false`、新版本 `active=true` → 经 sync 上行派生版本，`device-backend/src/app/services/level.py`、`src/app/services/ui_schema/derive.py`
- [X] T101 [US4] WS `points` + happy 与升级庆祝触发，`device-backend/src/app/services/pet_state.py`
- [X] T102 [US4] `GET /api/points` 实现，`device-backend/src/app/api/points.py`
- [X] T103 [US4] 前端等级徽章、升级庆祝与宠物换装动画，`device-frontend/src/components/level.tsx`

**Checkpoint**: 激励闭环可独立验证

---

## Phase 8: User Story 5 - UI Schema 后端集成与下发 (Priority: P2)

**Goal**: 将原型内置 schema/主题/注册表切换为后端下发版本，支持版本应用、配置变更刷新、正式占位与错误上报。覆盖 FR-017/FR-018/FR-022/FR-038；SC-004、SC-009。

**Independent Test**: 管理端改 schema/主题 → 设备刷新生效；未注册组件占位不崩溃；重连后版本对齐。

### Tests for User Story 5 (MANDATORY) ⚠️

- [X] T104 [P] [US5] 契约测试：`GET /api/ui-schema`、`GET /api/status-summary`、WS `ui_mode`/`theme_changed`/`schema_changed`，`device-backend/tests/contract/test_ui_schema.py`
- [X] T105 [P] [US5] E2E 测试：管理端改 schema/主题后设备渲染变更、版本号推进，`device-frontend/tests/e2e/schema_sync.spec.ts`

### Implementation for User Story 5

- [X] T106 [P] [US5] UiSchema/Theme/ComponentRegistration 设备镜像模型（仅 `UiSchema.active` 全库唯一；Theme 无 active，生效主题由 schema.themes 引用决定；UiSchema 增 `origin`(admin/device_upgrade) 与 `parent_version`；version 单调递增），`device-backend/src/app/models/ui.py`
- [X] T107 [US5] ui_schema 模块：激活版本解析、四组合校验、panels 白名单、path 映射校验、占位与错误日志，`device-backend/src/app/ui_schema/loader.py`
- [X] T108 [US5] `GET /api/ui-schema` + 配置变更 WS 广播，`device-backend/src/app/api/ui_schema.py`
- [X] T109 [US5] 前端改为加载后端 schema/主题（替换内置默认，重连对齐版本），`device-frontend/src/services/schema.ts`、`src/schema/registry.tsx`
- [X] T110 [US5] 前端注册表对齐后端注册项（path/enabled/level seeds），`device-frontend/src/schema/registry.tsx`
- [X] T111 [US5] 正式占位与错误上报（含日志采集），`device-frontend/src/schema/placeholder.tsx`
- [X] T149 [US5] 内置种子数据：默认主题、6 个内置注册项（date/status/time/countdown/pet L1/voice）、默认积分规则、`persona`/`safety`/`search_summary` 默认提示词版本（FR-039/FR-031），`device-backend/src/app/core/seed.py`、`admin-backend/src/app/core/seed.py`

**Checkpoint**: 界面配置可后台驱动

---

## Phase 9: User Story 6 - 后台管理系统 (Priority: P3)

**Goal**: 管理端登录、用户/任务/闹钟/积分/限额管理（含扣分）、LLM 记录与评估闭环、Provider 场景路由、四组合界面设计器、同步状态（同步端点/引擎已在 Phase 2 交付：T125/T126）。覆盖 FR-019~FR-022、FR-028、FR-031、FR-036；SC-009。

**Independent Test**: 登录后台完成用户编辑、LLM 标注→沉淀样例→手动评估、四组合界面配置下发，不依赖设备在线。

### Tests for User Story 6 (MANDATORY) ⚠️

- [X] T112 [P] [US6] 契约测试：auth/users/tasks/alarms/points（含 adjust）/usage-limits/wake-attempts（明细与统计，FR-030），`admin-backend/tests/contract/test_auth_users.py`、`test_admin_data.py`
- [X] T113 [P] [US6] 契约测试：llm records/eval/prompts/providers/scene-routes，`admin-backend/tests/contract/test_llm_admin.py`、`test_providers.py`
- [X] T114 [P] [US6] 契约测试：ui schema（含 validate）/themes/components/sync status，`admin-backend/tests/contract/test_ui_sync.py`
- [X] T115 [P] [US6] 前端测试：登录、用户编辑、LLM 评估、四组合设计器与主题/组件页（MSW），`admin-frontend/tests/*.test.tsx`
- [X] T146 [P] [US6] 集成测试：LLM 标注 → 沉淀样例 → 手动执行评估 → 查看结果（含中断续跑），`admin-backend/tests/integration/test_eval_flow.py`
- [X] T147 [P] [US6] 集成测试：设备 upsert 上行 + 管理端配置 pull 下发 → 设备生效（依赖 T125/T126），`admin-backend/tests/integration/test_sync_flow.py`

### Implementation for User Story 6

- [X] T116 [P] [US6] 管理端模型（镜像 + 评估 + 提示词版本 + Provider + UI 配置），`admin-backend/src/app/models/*.py`
- [X] T150 [US6] 安全回归样例种子集（初始 ≥50 例，覆盖聊天/问答/检索/任务拆分，SC-008），`admin-backend/src/app/core/seed_safety_cases.py`
- [X] T117 [P] [US6] 管理端鉴权（1 天 JWT、bcrypt、密码策略、失败日志），`admin-backend/src/app/api/auth.py`、`src/app/security/auth.py`
- [X] T118 [US6] 用户管理端点（唤醒词录入校验与相近提示），`admin-backend/src/app/api/users.py`
- [X] T119 [US6] 数据管理端点（任务/闹钟/积分/限额/扣分/过期任务统计）+ `/wake-attempts`、`/wake-attempts/stats`（误唤醒率/漏唤醒率，基于用户自身唤起词，FR-030），`admin-backend/src/app/api/data.py`
- [X] T120 [US6] LLM 记录与评估标注端点（含沉淀样例），`admin-backend/src/app/api/llm_records.py`
- [X] T121 [US6] 评估执行端点（手动触发、结果、中断续跑），`admin-backend/src/app/api/llm_eval.py`
- [X] T122 [US6] 提示词版本端点（激活/对比），`admin-backend/src/app/api/prompts.py`
- [X] T123 [US6] Provider 与场景路由端点（api_key 加密、admin 专属），`admin-backend/src/app/api/providers.py`
- [X] T124 [US6] 界面配置端点（schema 四组合/validate、多主题、分级组件注册；接受设备升级派生 schema 版本并置为激活），`admin-backend/src/app/api/ui_admin.py`
- [X] T127 [US6] 上行钩子（llm_record 回执、wake_attempt、usage_usage、user_points、upgrade_schema），`device-backend/src/app/services/sync_hooks.py`
- [X] T128 [US6] 管理前端登录接线，`admin-frontend/src/pages/login.tsx`、`src/services/auth.ts`
- [X] T129 [US6] 用户管理页（含唤醒词效果卡：误唤醒/漏唤醒率与趋势，FR-030），`admin-frontend/src/pages/users.tsx`
- [X] T130 [US6] 数据页（任务/闹钟/积分/限额/扣分），`admin-frontend/src/pages/data.tsx`
- [X] T131 [US6] LLM 记录与评估页，`admin-frontend/src/pages/llm_records.tsx`
- [X] T132 [US6] 评估与提示词版本页（手动执行、对比），`admin-frontend/src/pages/eval.tsx`
- [X] T133 [US6] Provider 与场景路由页，`admin-frontend/src/pages/providers.tsx`
- [X] T134 [US6] 界面设计器（四组合 Tab、panel/实例编辑、过渡配置、主题、组件注册），`admin-frontend/src/pages/ui.tsx`
- [X] T135 [US6] 同步状态页，`admin-frontend/src/pages/sync.tsx`

**Checkpoint**: 全部用户故事可独立运行

---

## Phase 10: Polish & Cross-Cutting Concerns

**覆盖**: SC-002、SC-006、SC-009、SC-010（场景与预算验证）

- [X] T136 [P] 资源守卫（CPU/内存/温度 + 降级序列），`device-backend/src/app/services/resource_guard.py`
- [X] T137 [P] 录音留存（本地 7 天滚动删除、不上行），`device-backend/src/app/services/audio_retention.py`
- [X] T138 [P] Kiosk 运行保障（自启、崩溃重启、可选熄屏仍可唤醒），`scripts/kiosk.sh`、`scripts/systemd/timepet-kiosk.service`
- [X] T139 [P] UX 一致性走查（设计令牌、空/加载/错误/成功态、儿童可读文案），`docs/ux-review.md`
- [X] T140 [P] 覆盖率补口（scheduler/points/sync/safety/usage_limit 分支 ≥90%、总体行 ≥80%），`device-backend/tests/unit/`、`admin-backend/tests/unit/`
- [X] T141 [P] 性能预算验证（唤醒 ≤2s、反馈 ≤0.1s、AI 首片 ≤5s、触发 ≤5s），`docs/perf-report.md`
- [X] T142 安全加固复核（api_key 加密/日志脱敏、JWT、blocked 不下发、音频不上行），`docs/security-review.md`
- [X] T143 执行 quickstart S0–S15 + 资源预算检查，修复问题，`docs/quickstart-report.md`
- [X] T144 [P] 契约一致性核对（device/admin/sync 三契约 vs 实现），`docs/contract-check.md`
- [X] T145 发布说明与调试残留确认：确认 `src/dev/` 无调试代码、README 含启动/验证步骤，`README.md`、`docs/release-notes.md`
- [ ] T151 [P] SC-002 语音指令成功率抽样验证：查时/设闹钟/添加任务/开始倒计时/开启番茄钟各 ≥30 次（安静环境），输出一次执行成功率报表，`docs/intent-accuracy-report.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: 无依赖
- **Foundational (Phase 2)**: 依赖 Setup — 阻塞后续全部阶段
- **UI 原型 (Phase 3)**: 依赖 Foundational（前端基座与测试夹具）
- **User Stories (Phase 4–9)**: 依赖 **Phase 3 确认（T040）**；US1/US2 后端任务可与原型并行开发，但交付顺序以原型确认为准
- **Polish (Phase 10)**: 依赖所需故事完成

### User Story Dependencies

| 故事 | 优先级 | 依赖 |
|------|--------|------|
| UI 原型 | P0（临时提升） | Foundational |
| US1 唤醒与宠物状态 | P1 | 原型确认（pet/voice 组件已就绪） |
| US2 语音时间管理 | P1 | US1（音频/意图/状态机）、原型 time/countdown/status |
| US3 AI 聊天/问答/检索 | P2 | US1（音频/TTS/打断）、原型 voice |
| US4 积分与升级 | P2 | US2（任务完成事件）、原型 pet（换装） |
| US5 UI 后端集成 | P2 | 原型确认 + Foundational 同步基座（含 T125/T126） |
| US6 后台管理 | P3 | Foundational + 各故事数据模型镜像 |

### Within Each Phase

- 测试先写并确认 FAIL → 模型 → 服务 → 端点/组件 → 接线
- [P] 任务可并行（不同文件、无相互依赖）
- 每个 Checkpoint 独立验收后再进入下一阶段

### Parallel Opportunities

- Setup：T003–T007 并行
- Foundational：T009/T011/T012/T013/T015/T017/T018 并行
- **原型**：T020–T024 测试并行；**T032–T037 六个组件并行**；T025→T026/T027 并行→T028→T029（runtime store）→T030（容器）→T031（过渡）→T038
- US2：T057–T063 并行；T064–T066 并行；T072/T073 并行
- US6：T112–T115 并行；T128–T135 八个页面并行

---

## Parallel Example: Phase 3（UI 原型）

```bash
# 组件并行开发（不同文件）
Task: "date 组件 device-frontend/src/components/date.tsx"
Task: "status 组件 device-frontend/src/components/status.tsx"
Task: "time 组件 device-frontend/src/components/time.tsx"
Task: "countdown 组件 device-frontend/src/components/countdown.tsx"
Task: "pet 组件 device-frontend/src/components/pet.tsx"
Task: "voice 组件 device-frontend/src/components/voice.tsx"
```

## Parallel Example: User Story 2

```bash
Task: "device-backend/tests/contract/test_tasks.py"
Task: "device-backend/tests/unit/test_task_state.py"
Task: "device-backend/tests/unit/test_scheduler.py"
Task: "device-backend/tests/unit/test_task_actions.py"
Task: "device-backend/tests/unit/test_pomodoro.py"
```

---

## Implementation Strategy

### Prototype First（本次调整）

1. Setup + Foundational
2. **Phase 3 UI 原型**：默认 schema/主题/组件 + 四组合 + 调试面板 → 浏览器 800×480 验证
3. **T040 人工确认** → **T041 移除调试代码**
4. 进入 US1 → US2 → 其余故事

### MVP First

- 原型通过即具备可演示界面（无语音）
- 产品 MVP = US1 + US2（唤醒 + 时间管理闭环）

### Incremental Delivery

1. 基座 → 原型确认 → 界面可交付
2. US1 → 语音唤醒演示
3. US2 → 时间管理核心价值
4. US3/US4/US5 → AI、激励、配置下发
5. US6 → 家长后台
6. Polish → 资源/隐私/kiosk/quickstart S0–S15

---

## Notes

- [P] = 不同文件、无未完成依赖
- 原型阶段 mock 状态仅用于验证渲染与切场，T041 必须删除调试代码与 mock 开关
- 测试未先失败不得进入实现（宪法 II）
- 性能预算以 profiling 数据为准（宪法 IV）
- 提交粒度：每任务或每逻辑组一次提交；Checkpoint 打 tag
- 任务 ID 按创建顺序分配，与阶段执行顺序无必然对应（T125/T126 前移至 Phase 2，T146–T155 为阶段内补录）

## Format Validation

- 全部任务 `- [ ]` 开头，唯一 `Txxx` ID
- Setup / Foundational / UI 原型 / Polish 无 [Story] 标签；US1–US6 均带标签（例外：T125/T126 前移至 Foundational，保留"原 US6"文字标记但不带 [Story] 标签）
- 每条任务含精确文件路径
- 测试任务位于同阶段实现任务之前

**Total Tasks**: 151（Setup 7 · Foundational 14 · UI 原型 22 · US1 15 · US2 20 · US3 19 · US4 9 · US5 9 · US6 25 · Polish 11）
