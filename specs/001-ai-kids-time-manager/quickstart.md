# Quickstart: 端到端验证指南（TimePet）

**Date**: 2026-11-06 | **对应规格**: `../spec.md`（SC-001..010）| **契约**: `contracts/device-api.md`、`contracts/admin-api.md`、`contracts/sync-api.md`

## 前置条件

- 硬件：树莓派 5 + Pi OS、USB 麦克风与扬声器、800×480 屏幕；本地开发可用 macOS/Linux 开发机替代（无音频时跳过语音类场景）
- 运行时：Python 3.12；Node 22 LTS；本地开发用 uv，树莓派用 venv + pip
- 云端配置：先在管理后台录入 LLM Provider（OpenAI 兼容 base_url/model/api_key）与 SearchProvider（D4）；未配置时 AI 场景按离线路径验证

## 启动命令（本地开发）

```bash
# 1) 设备后端（device.db 自动创建）
cd device-backend && uv sync && uv run uvicorn app.main:app --port 8100

# 2) 设备前端（800×480 视口验证）
cd device-frontend && npm install && npm run dev   # http://localhost:5173

# 3) 管理后端（admin.db 自动创建）
cd admin-backend && uv sync && uv run uvicorn app.main:app --port 8200

# 4) 管理前端
cd admin-frontend && npm install && npm run dev    # http://localhost:5174
```

树莓派部署（venv + pip）：`python3.12 -m venv .venv && .venv/bin/pip install -e .`；前端 `npm run build` 产物由 device-backend 静态托管；Chromium `--kiosk http://localhost:8100` 全屏运行。

## 验证场景（先执行质量门，再跑场景）

### 质量门（宪法原则 II/IV）

```bash
cd device-backend && uv run pytest --cov=src --cov-branch   # 行 ≥80%；scheduler/points/sync/safety/usage_limit 分支 ≥90%
cd device-frontend && npm run test -- --coverage            # Vitest 覆盖率门禁
cd admin-backend && uv run pytest --cov=src --cov-branch
cd device-frontend && npm run e2e                            # Playwright kiosk 800×480 冒烟
```

测试先行：`tasks.md` 中每个用户故事的测试任务先于实现任务并确认失败后再实现。

### 功能场景

| # | 步骤 | 预期（对应标准） |
|---|------|------------------|
| S0 | 浏览器打开设备前端（800×480 逻辑视口）观察渲染与布局切换 | 画布在窗口内居中（letterbox）；single+normal / single+focus / dual+normal / dual+focus 四组合按基线呈现，切换有过渡动画，无调试面板残留（FR-017/018/038/039） |
| S1 | 对设备说用户 A 唤醒词，再说用户 B 唤醒词；随后说非唤醒语句 | A/B 各自 ≤2s 进入 listening 并加载各自数据（SC-001）；非唤醒词保持 idle（FR-002 误唤醒抑制） |
| S2 | 观察 idle 待机屏幕，再说"现在几点了" | 时间常驻屏显（FR-005）；语音播报时间 |
| S3 | "明早七点叫我起床"；到点观察 | 创建成功并有复述确认；触发偏差 ≤5s；语音可关闭（FR-006/SC-003） |
| S4 | "添加任务：写作业 30 分钟，马上开始" → 确认 | 系统语音提示"当前时间，计划要开始的写作业任务即将开始"→ 确认后倒计时自确认时刻起算并屏显剩余（FR-007/008） |
| S5 | "明天下午四点提醒我练琴 30 分钟"；次日到点 | 到点主动提醒 → 确认后启动（US2 AC4） |
| S6 | "开始番茄钟" | 25/5 循环，阶段切换语音 + 界面提示（FR-009） |
| S7 | 确认完成任务 / 说"不做了" / 事后补确认 | 满分 + happy 动画；参与分 + 鼓励；补足差额；达阈值触发升级动画（FR-014/015，US4） |
| S8 | 闲聊"今天好无聊"；问"为什么天空是蓝色的"；问"今天天气怎么样"；说不当内容请求 | 自然对话；适龄解释；先告知"我去查了一下"再给适龄总结；不当请求被拦截并正面引导（FR-010~012，SC-005/008） |
| S9 | 管理端配置每日聊天限额 5 次 → 儿童聊满 5 次再发起 | 第 6 次被礼貌收尾并引导做任务；"现在几点"仍可用；次日恢复（FR-027） |
| S10 | 断开网络 → 依次试唤醒/查时/闹钟/倒计时/番茄钟与 AI 聊天；恢复网络 | 本地功能全部正常；AI 提示"暂时不可用"；恢复后 `/admin/api/sync/status` 水位推进（FR-024） |
| S11 | 管理端登录 → 修改用户档案/换主题/查看 LLM 记录并评估标注 | 全程 ≤2 分钟且设备生效（SC-009，FR-019~021） |
| S12 | 管理端把某组件实例的 component 改为未注册名称 | 该区域显示占位 + 错误日志，其余正常不崩溃（US5 AC3，FR-018） |
| S13 | 连续 30 分钟语音交互；部署后连续 7 天观察闹钟 | 无崩溃无卡死（SC-010）；闹钟零漏报（SC-006，长期项） |
| S14 | 启动用户 A 倒计时（单人）→ 用户 B 加入任务 → 结束倒计时 | 容器按 `ui_mode` 切换 normal↔focus 并选 single/dual 对应组合，切换播放 transitions 动画且语音交互不中断（FR-038） |
| S15 | 调整用户 A 积分跨过宠物等级阈值 | 宠物切换为新 `level` 组件；自动复制生成新 UI schema 版本并替换 pet 实例 id，旧版本 `active=false`、新版本 `active=true` 并下发；升级动画与称号呈现（FR-015） |

### 性能预算核验（宪法原则 IV，profiling 依据）

- 唤醒→listening：后端语音管线日志时间戳差 ≤2s（SC-001）
- 状态变化→canvas 重绘：Playwright 追踪 `pet_state` 事件到帧更新 ≤0.1s（SC-004）
- AI 首答：`/api/chat` 首个 SSE 分片 ≤5s（SC-005，含 thinking 态提示）
- 优化改动必须附前后 profiling 对比，禁止无测量优化
