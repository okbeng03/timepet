# TimePet — 儿童 AI 时间管理器

树莓派 5 上的语音优先儿童时间管理器：唤醒词唤醒宠物 → 语音查时/设闹钟/建任务/番茄钟 → 积分与等级成长；家长通过管理后台配置界面、主题、组件与 AI 能力。

## 模块

| 模块 | 技术栈 | 端口 |
|------|--------|------|
| `device-backend` | Python 3.12 + FastAPI 0.162 + SQLAlchemy 2 + SQLite | 8100 |
| `device-frontend` | React 19 + TypeScript + react-konva + Vite | 5173 |
| `admin-backend` | Python 3.12 + FastAPI + SQLAlchemy 2 + SQLite | 8200 |
| `admin-frontend` | React 19 + Ant Design 6 + Vite | 5174 |

规格与设计文档见 `specs/001-ai-kids-time-manager/`。

## 快速开始

```bash
# 依赖
cd device-backend && uv sync && cd ..
cd admin-backend && uv sync && cd ..
cd device-frontend && npm install && cd ..
cd admin-frontend && npm install && cd ..

# 四服务
./scripts/dev.sh
```

设备端界面：<http://localhost:5173>（800×480 逻辑视口，letterbox 居中）。
管理端：<http://localhost:5174>（默认账号见 `admin-backend/.env.example`）。

树莓派 kiosk 启动：`./scripts/kiosk.sh`。

## 质量门禁

```bash
./scripts/ci.sh
```

- lint + 静态类型检查（ruff / mypy strict / tsc strict）
- 全部测试 + 覆盖率：总体行 ≥80%，scheduler/points/sync/safety/usage_limit/task_state 分支 ≥90%

## 语音链路依赖

Vosk 与 piper 为可选依赖（Phase 4 起使用），安装方式：

```bash
cd device-backend && uv sync --extra voice
```

基础安装不含语音包，保证 UI 原型与业务逻辑可在无音频设备的开发机上运行。

## 验证报告

- `docs/quickstart-report.md`：S0–S15 执行状态（真机项待采样）
- `docs/perf-report.md`：性能预算核对
- `docs/security-review.md`：安全加固复核
- `docs/contract-check.md`：三份契约与实现核对
- `docs/intent-accuracy-report.md`：SC-002 语音采样方案（未执行）
- `docs/release-notes.md`：发布说明与调试残留说明
- `docs/pet-component-guide.md`：新增矢量宠物组件与 `avatar_ref` 绑定流程

## 调试代码说明

按项目所有者要求，`device-frontend/src/dev/debug_panel.tsx` 与 `App.tsx` 中的调试面板挂载**予以保留**（T041 不执行）。生产 kiosk 部署如需隐藏，可在构建前移除该 import 与 `<DebugPanel />`。

## 目录

```text
device-backend/   设备端后端（音频、调度、harness、同步）
device-frontend/  设备端界面（canvas 三层渲染）
admin-backend/    管理端后端（鉴权、配置下发、评估）
admin-frontend/   管理端界面
docs/             原型说明、性能报告、评审记录
scripts/          开发与部署脚本
specs/            Spec Kit 规格包
```
