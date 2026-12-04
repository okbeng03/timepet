# 发布说明（T145）

## 当前版本能力

- 设备端：800×480 kiosk、四组合 canvas 渲染、语音指令本地执行、AI 陪伴 SSE 流式播报、积分等级与 schema 升级派生。
- 管理端：登录鉴权、用户/数据/积分/限额管理、LLM 记录与评估、Provider 与场景路由、UI schema/主题/组件配置、同步状态。
- 同步：设备出站 `SyncQueue`（指数退避 + 死信）、管理端 `pull` 下发版本化配置。
- 资源与隐私：CPU/内存/温度降级序列、录音仅本地 7 天滚动删除且不上行。

## 质量状态

- `scripts/ci.sh`：CI OK（四模块 lint / 类型 / 测试 / 覆盖率）。
- 设备后端行覆盖率 82%，关键模块分支覆盖率 points 90% / scheduler 94% / sync 97% / safety 94% / usage_limit 95%。
- 前端 E2E：`tests/e2e/schema_sync.spec.ts` 通过。

## 调试残留（T041 有意不执行）

项目所有者明确要求**保留调试代码**：

- `device-frontend/src/dev/debug_panel.tsx` 保留。
- `device-frontend/src/App.tsx` 保留 `import { DebugPanel }` 与 `<DebugPanel />`。

因此 quickstart S0 中「无调试面板残留」检查项标记为不适用；详见 `docs/quickstart-report.md` 与 `docs/contract-check.md`。生产部署如需去除，按 README「调试代码说明」操作。

## 尚未完成 / 需真机验证

- SC-002 语音指令成功率 150 次采样：`docs/intent-accuracy-report.md` 仅有方案，未执行。
- 树莓派 5 上的唤醒延迟、AI 首片、长稳测试：见 `docs/perf-report.md`。
- 云端 Provider 需在管理端配置后才能真正回答；未配置时按设计给出儿童可读的失败提示。
