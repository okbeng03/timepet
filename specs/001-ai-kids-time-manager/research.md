# Research: 儿童 AI 时间管理器（TimePet）

**Date**: 2026-11-06 | **输入**: `spec.md`（6 条 Clarifications）+ 用户技术选型（React 19、FastAPI 0.162、双 SQLite、uv/venv）

> 所有 NEEDS CLARIFICATION 已在此解决；用户指定的选型直接采纳并登记于文末。

## D1 语言与类型策略

- **Decision**: 前端全部 TypeScript（strict）；后端 Pydantic v2 模型作为接口契约唯一来源（FastAPI 自动导出 OpenAPI）。
- **Rationale**: 宪法原则 I 要求公共接口类型化与文档化；strict 类型在语音管线/调度器等状态密集模块中消除歧义。
- **Alternatives considered**: JavaScript（弱类型，无法满足原则 I）→ 拒绝。

## D2 测试栈与覆盖率方案

- **Decision**: 后端 pytest + pytest-asyncio + httpx（ASGI 内存级集成测试）；前端 Vitest + @testing-library/react；设备端 UI 另加 Playwright kiosk 冒烟（800×480 视口截图比对关键界面）。
- **Rationale**: 宪法原则 II（不可协商）要求测试先行与覆盖率门禁：总体行 ≥80%，关键模块（scheduler、points、sync、safety、usage_limit）分支 ≥90%；Vitest 与 Vite/React 19 生态契合、启动快。
- **Alternatives considered**: unittest（夹具与参数化表达力弱）；Jest（Vite 项目下配置冗余）→ 拒绝。

## D3 本地语音链路（FR-026 本地部分）

- **Decision**: Vosk（中文小模型）承担唤醒关键词检测与流式 ASR；意图识别采用本地规则模板引擎（正则 + 槽位填充，覆盖全部时间管理指令：查时/设闹钟/建任务/取消/确认/改期/延期/番茄钟）；TTS 采用 piper 中文音色，可选云端 TTS 增强音质，离线自动回退本地。AI 回答采用流式 TTS：LLM 流式输出按句切分送入 TTS 边合成边播报（知识问答优先），首字延迟满足 SC-005；播报期打断需二次确认（FR-035，CHK028 决议）。
- **Rationale**: 三者均可在 Pi 5 算力内实时运行且完全离线（FR-024）；流式识别满足唤醒 ≤2s 预算（SC-001）；唤醒词由家长在管理端录入文本（CHK033 决议），设备端动态生成 Vosk 关键词表（发音/拼音生成），无需预设词库；识别效果以 WakeAttempt 持续评估。
- **Alternatives considered**: whisper.cpp（离线精度更高，但内存/延迟不满足 2s 唤醒预算）；Porcupine（自定义唤醒词需商业授权）；云端 ASR（违反 FR-026 本地要求）→ 拒绝。
- **唤醒词校验（CHK009 决议）**: 不设静态相似度阈值；待机期记录疑似唤起与成功/失败判定（WakeAttempt，FR-030），经管理端评估误/漏唤醒并调整唤醒词。
- **已知风险（CHK035 决议 B）**: Vosk/piper 中文模型在 Pi 5 上的实时性与精度未设发布门禁（quickstart 仅核验唤醒 ≤2s、AI 首答 ≤5s 两项预算）；缓解：优先官方小模型、以 profiling 驱动优化；实测不达标时降级为更小模型或云端 TTS，风险后移由实测数据决定。**附加风险（CHK033 决议）**：家长任意录入文本 → 动态关键词表的识别精度低于预置词表，需以 WakeAttempt 数据验证；若实测偏低，可回退"推荐词提示"降低生僻字/多音字概率（不恢复词库硬约束）。

## D4 云端 LLM 与联网检索（FR-026 云端部分）

- **Decision**: harness 定义 `LLMProvider` 抽象（OpenAI 兼容 Chat Completions 协议），具体供应商经管理后台配置（base_url/model/api_key）；支持按场景分别绑定模型（意图理解/任务拆分用轻量模型、知识问答用大模型，FR-036，CHK034 决议）；检索定义 `SearchProvider` 抽象（默认支持 Bing Web Search / Tavily 二选一配置），检索结果先经域名白名单与安全过滤，再交 LLM 摘要为适龄回答。
- **Rationale**: 用户未指定供应商；抽象层避免供应商锁定，并为 FR-023 双层过滤提供统一卡点；闲聊/知识问答/任务拆分共用同一 Provider 与记忆注入。
- **Alternatives considered**: 硬编码单一供应商（锁定 + 违反宪法可维护性）→ 拒绝。

## D5 Harness 编排与记忆/评估（FR-013、FR-021）

- **Decision**: harness 为 device-backend 内 Python 模块，管线：意图路由 → 记忆注入（Memory 表按用户）→ Provider 调用 → 输出双层安全过滤（系统提示约束 + 关键词表/LLM 审查）→ LlmRecord 落库（模型/延迟/用量/安全判定）→ 评估钩子（管理端标注，不回写设备）。记忆条目按用户设上限（默认 50 条），超限做摘要压缩。
- **Rationale**: FR-013 要求统一 harness 支持记忆与评估优化；LlmRecord 支撑 FR-021 后台按用户/时间查看与评估标注；单设备规模下进程内模块优于独立网关。
- **Alternatives considered**: 独立 AI 网关服务（当前规模过度设计，违反宪法复杂度论证要求）→ 拒绝；规模扩大时再拆分。
- **评估闭环（CHK005 决议：业界方案 2+5+3 组合）**: 管理端标注沉淀为回归测试集（方案 2，业界参照 OpenAI Evals/promptfoo）；测试集评估由管理员手动确认执行、不自动跑批（控制 token 消耗）；prompt 版本化并记录前后版本与对应评估结果供对比（FR-031）；安全类负面标注更新过滤词库/严格度并下发自动生效（方案 5，业界参照内容安全平台通行做法）；个性化记忆由对话内容与用户显式反馈驱动（方案 3，业界参照 ChatGPT Memory/Mem0），家长评估标注不直接生成记忆。
- **效果评估方法（CHK017/018 决议）**: 以会话记录抽样人工筛查 + 反馈信号（"听不懂""你这样说不对"）驱动；审查反馈案例时同步标记是否含不当内容；样例沉淀回归测试集维护。会话上下文按会话窗口组织（FR-034，间隔 ≤5 分钟且话题一致为同一会话，关闭时摘要压缩），支撑 SC-010 高强度量化。
- **失败处理（CHK001 决议）**: 云端调用失败与超时（默认 10s，可配）统一按失败处理并友好告知；任务拆分失败回退不拆分；本地时间管理功能不受影响。

## D6 设备端渲染（FR-017/FR-018/FR-038，CHK021 后 UI schema 分层决议）

- **Decision**: react-konva（Canvas 2D 场景图，MIT）作为渲染宿主，三层结构——**容器层**解析 UI schema 实例：按 `mode`（normal/focus，由"任一用户是否有进行中倒计时"判定）与 `layout`（single/dual，由用户数量判定）选取四种 `mode×layout` 组合之一，按 panel `bounds`（viewport 内互斥区域）+ 实例 `bounds`（相对 panel 左上角）+ `show` 以绑定用户 userState 过滤 + `zIndex` 渲染；**主题层**将 theme 令牌（colors/font/spacing/sizes）注入渲染上下文，组件禁止硬编码样式；**组件层**由注册表按 `path` 查找到构建期已注册的组件（`path` 仅为引用键，组件代码随构建发布，不做运行时加载），调用 `render(context)`，context 含 mode/layout/各用户 userState（normal/focus）与实时状态（pet_state/voice/countdown/pomodoro/points/usage_limit）/transition。场景切换按 `transitions`（from→to 规则优先于 default）做属性插值过渡（duration/easing），过渡不阻塞音频管线。宠物按 `key`+`points` 在同 key 注册项中解析等级组件（FR-015），积分跨阈值自动切换实例 `id`。
- **Rationale**: canvas 是用户指定约束；宠物动画与倒计时圆弧需高频绘制；四组合布局 + 过渡动画可让"单人/双人 × 时钟/专注"呈现完全不同场景，而容器只做解析、组件只做渲染，职责边界清晰且便于后台可视化设计；react-konva 成熟稳定，避免自研渲染器成本（宪法复杂度论证）。
- **Alternatives considered**: 自研 Canvas 渲染器（成本高收益低）；DOM/CSS 方案（违反用户指定 canvas 约束）；单一布局按组件 `show` 就地显隐（无法表达四组合的差异化 panel 区域与过渡动画）→ 拒绝。
- **原型先行（tasks 顺序调整）**: 在 Setup/Foundational 后**先实现 UI schema 渲染原型**——800×480 逻辑视口（桌面浏览器 letterbox 居中）+ 默认组件集（date/status/time/countdown/pet 卡皮巴拉像素风/voice）+ 四组合默认布局 + dev 调试面板（切换 single/dual × normal/focus、模拟倒计时）；time/countdown/pet 以矢量绘制随 bounds 自适应；countdown 圆环按蓝/绿/黄/红四档（阈值主题可配），番茄模式用 icon 区分工作/休息。原型经人工确认后移除调试代码，再进入语音与业务故事。

## D7 双库与双向同步（FR-024 + 后台需求）

- **Decision**: `device.db`（设备权威：Task/Countdown/Pomodoro/PointsRecord/Memory/LlmRecord/用量计数）与 `admin.db`（管理权威：用户档案/唤醒词/限额配置/积分规则/UiSchema/Theme/ComponentRegistration/评估结果）双向同步。上行：设备出站队列（SyncQueue 表）+ 指数退避重试；下发：管理端配置版本单调递增，设备联网即拉取增量。冲突裁决：权威方字段优先，非权威字段按 updated_at LWW；幂等键 = entity_type/entity_id/updated_at。
- **Rationale**: FR-024 要求断网自治（必须本地库）；家长远程配置与 LLM 评估在管理端（必须下发通道）；单向同步无法同时满足两侧写入口。
- **Alternatives considered**: 管理端直连设备库（设备必须常在线，违反离线约束）；仅单向同步（家长无法远程改配置/唤醒词）→ 拒绝。
- **下发简化（CHK006 决议）**: 设备端仅应用最新版本配置，不做多版本协商；同一时刻界面只应用一个版本。

## D8 设备架构边界（音频与调度归属）

- **Decision**: 麦克风采集、扬声器播放、闹钟/任务提醒/倒计时调度全部位于 device-backend 进程；浏览器仅渲染 schema 与订阅 WS 事件。屏幕常驻时钟由前端本地渲染（FR-005），经 REST 获取校时基准。
- **Rationale**: Chromium 后台/节流会破坏提醒精度（SC-003 ±5s）；Python 音频栈（PipeWire/ALSA + Vosk/piper）成熟；唤醒词检测常驻后台进程才能保证 idle 态低功耗监听。
- **Alternatives considered**: 浏览器 WebAudio 采集 + 前端识别（kiosk 节流风险、模型加载受限）→ 拒绝。

## D9 鉴权与安全（FR-019）

- **Decision**: 管理端 JWT（FastAPI OAuth2 Password Flow + bcrypt 哈希），全接口除登录外要求 Bearer；同步接口使用设备长期令牌（X-Device-Token）；设备端本地 API 仅绑定内网，无儿童侧鉴权（语音唤醒即身份）。
- **Rationale**: FR-019 仅要求管理端鉴权；6 岁儿童无法完成账号密码交互（纯语音约束 FR-017）。
- **Alternatives considered**: 设备端也加登录（儿童不可用）→ 拒绝。

## D10 时钟与提醒精度（SC-003）

- **Decision**: 联网时 NTP 校时；调度器每秒 tick，触发时刻以单调时钟基准计算；断电重启后调度状态从 device.db 恢复（FR-025）。短时离线时钟漂移远小于 5s 预算。设备端不提供时钟修改入口，不处理时区变更；测试通过 mock 系统时钟进行（CHK026 决议）。
- **Alternatives considered**: 外接 RTC 硬件模块（超出本期范围）→ 不做，记入假设。

## 儿童安全过滤细则（FR-023，支撑 SC-008）

- 输入侧：系统提示层强制"6–12 岁适龄、正面引导"角色约束。
- 输出侧：关键词阻断表 + LLM 审查（可配置严格度）；联网检索结果域名白名单；命中即拦截并转正面引导话术。
- 全部判定写入 LlmRecord.safety_verdict（pass/filtered/blocked），供后台评估与规则调优。

## 用户指定选型登记（直接采纳）

- 设备前端：React 19 + canvas（react-konva 承载）+ axios；后台前端：React 19 + Ant Design 6 + axios
- 两个后端：Python 3.12 + FastAPI 0.162
- 本地开发 uv 管理虚拟环境；树莓派 venv + pip
- 设备 SQLite 离线自治，联网同步至后台 SQLite
