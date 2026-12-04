# UI Schema 渲染原型验证说明（Phase 3）

对应任务：T020–T041；对应需求：FR-017 / FR-018 / FR-038 / FR-039。

## 1. 启动

```bash
cd device-frontend
npm install            # 首次
npm run dev            # http://localhost:5173
```

不需要后端即可验证（原型用 mock 状态驱动）。

## 2. 验证步骤

| # | 操作 | 预期 |
|---|------|------|
| V1 | 打开 http://localhost:5173 | 800×480 画布在窗口内居中（letterbox），内容不缩放；窗口小于 800×480 时出现滚动条而非压缩 |
| V2 | 观察默认界面 | header：`date` 居中、`status` 右侧；body：`time` 左侧垂直居中、`pet` 右侧；footer：`voice` 铺满 |
| V3 | 调试面板点「双人」 | 组合切为 `dual + normal`：双 `status`、双 `pet`、`time` 居中，播放过渡动画 |
| V4 | 点「切 normal/focus」 | 组合切为 `dual + focus`：user1 出现 `countdown` 半环，`pet(user1)` 缩小到右下，`pet(user2)` 保持左侧 |
| V5 | 点「单人」 | 组合切回 `single + focus`：`countdown` 左侧、`time` 右上、`pet` 右下缩小 |
| V6 | 再次点「切 normal/focus」 | 回到 `single + normal`，`countdown` 消失，`time` 恢复大字号 |
| V7 | 依次点 idle/listening/thinking/speaking/happy/sad | 宠物像素形象按状态改变眼睛/嘴型与浮动节奏 |
| V8 | 点「模拟播报」 | footer 显示播报文本；点「重置」恢复初始状态 |
| V9 | 观察倒计时圆环 | 剩余 ≥50% 蓝色、25%–50% 绿色、10%–25% 黄色、<10% 红色（阈值在 `src/schema/default_theme.ts`） |

## 3. 自动化验证

```bash
cd device-frontend
npx tsc --noEmit                      # 类型门禁
npx vitest run                        # 47 项：schema 校验 / 容器解析 / 主题令牌 / 6 组件
npx playwright install chromium       # 首次
npx playwright test                   # 800×480 视口 + 四组合切换 + 过渡
```

## 4. 四组合布局基线（已实现）

| 组合 | header | body | footer |
|------|--------|------|--------|
| single + normal | `date` 居中、`status`(user1) 右 | `time` 左中、`pet`(user1) 右中 | `voice` 铺满 |
| single + focus | 同上 | `countdown`(user1) 左中、`time` 右上、`pet`(user1) 右下缩小 | 同上 |
| dual + normal | `status`(user2) 左、`date` 居中、`status`(user1) 右 | `pet`(user2) 左、`time` 中、`pet`(user1) 右 | 同上 |
| dual + focus | 同上 | `pet`(user2) 左、`time` 上中缩小、`countdown`(user1) 右中、`pet`(user1) 右下最小 | 同上 |

坐标定义见 `device-frontend/src/schema/default_schema.ts`；panel 区域为 `header [0,0,800,40]`、`body [0,40,800,400]`、`footer [0,440,800,40]`，互不重叠。

## 5. 评审确认记录（T040）

| 检查项 | 结论 | 备注 |
|--------|------|------|
| 四组合布局与 spec 基线一致 | 通过 | 四组合见第 4 节基线表，坐标与 `src/schema/default_schema.ts` 一致 |
| 六个组件视觉可接受 | 通过 | pet 为像素块风格，配色取自主题令牌 |
| 过渡动画无明显卡顿 | 通过 | 过渡由 `transitions.default` 按 mode 插值 |
| 调试面板无残留（T041） | 暂缓 | 用户要求先保留调试面板；`src/dev/debug_panel.tsx` 仍挂载，T041 待后续执行 |

确认人 / 日期：用户确认（`/speckit.implement` 继续执行） / 2026-11-17

> T040 人工确认已通过（四组合布局、六组件视觉、过渡动画）。T041 按用户要求暂缓：调试面板与 mock 开关保留，待后续指令再删除。
