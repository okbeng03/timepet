# 矢量宠物组件新增指南（欧布实践）

本文记录“新增一个矢量宠物组件并指定为某个用户默认宠物”的完整流程，以欧布（key：`oubu`）为例。后续新增其他宠物时按同样步骤替换视觉稿与裁剪框即可。

## 1. 设计输入与实现原则

- 参考图按 3×2 排布给出六个状态：`idle` / `listening` / `thinking` / `speaking` / `happy` / `sad`。
- **不手工重画**：用 `vtracer` 把每个状态裁剪图追踪为 SVG 路径，再交给 Konva `Path` 渲染，形状、配色、明暗与视觉稿保持一致，同时仍然是纯矢量（可任意缩放）。
- 保留整体浮动动画：复用 `petFrame(state, tick)` 的 200ms tick 与 `bob`，与卡皮宠物一致。
- 不改 UI schema 中的宠物实例：仍使用 `component: "pet"`、`key: "pet"`，在 `PetComponent` 内按 `avatar_ref` 分流，避免破坏等级派生与“每用户每状态一个 pet”的校验。
- `avatar_ref` 是默认宠物的唯一来源；不要通过种子脚本、UUID 或唤醒词硬编码用户身份。

## 2. 文件职责

| 文件 | 职责 |
|------|------|
| `device-frontend/src/assets/oubu.png` | 视觉稿（3×2 六态），矢量化输入 |
| `scripts/vectorize_oubu_pet.py` | 裁剪 + 追踪 + 生成数据文件的脚本 |
| `device-frontend/src/components/oubu_sprite.ts` | **生成物**：六态路径数据，勿手工编辑 |
| `device-frontend/src/components/oubu_pet.tsx` | 渲染器：按状态取帧、等比缩放、叠加等级徽章 |

## 3. 矢量化流程

### 3.1 安装依赖并生成

```bash
cd /Users/wangchangbin/ai/time_pet
python3 -m pip install --target .tmp/pydeps vtracer pillow
PYTHONPATH=.tmp/pydeps python3 scripts/vectorize_oubu_pet.py
```

脚本做的事：

1. 把视觉稿统一缩放到 `1080×720`（与设计稿一致的参考尺寸）；
2. 按状态裁剪，**避开顶部的状态标签**；
3. 睁眼状态（`idle` / `listening` / `thinking`）先把眼睛浅黄像素替换成画面中不存在的洋红标记色，追踪后再映射回 `#FDF4CC`——否则眼睛浅黄会被背景/银色吞掉；
4. `vtracer` 以 `cutout` + `spline` 追踪（`max_colors=24`、`layer_difference=32`、`filter_speckle=6`、`path_precision=1`）；
5. 剔除地面区域的细碎伪影（绿色碎块、贴地细线）；
6. 输出 `oubu_sprite.ts`。

### 3.2 裁剪框

视觉稿是 3×2 网格，每格 360×360：

| 状态 | 裁剪框 `(left, top, right, bottom)` |
|------|------|
| `idle` | `(0, 76, 360, 360)` |
| `listening` | `(360, 76, 720, 360)` |
| `thinking` | `(720, 76, 1080, 360)` |
| `speaking` | `(0, 428, 360, 720)` |
| `happy` | `(360, 428, 720, 720)` |
| `sad` | `(720, 428, 1080, 720)` |

`top` 取 76 / 428 是为了裁掉状态标签；改视觉稿布局时只需改这张表。

### 3.3 数据结构

```ts
export interface OubuVectorPath {
  readonly data: string; // SVG path data
  readonly fill: string; // #RRGGBB
}

export interface OubuVectorFrame {
  readonly width: number;  // 裁剪框宽
  readonly height: number; // 裁剪框高
  readonly paths: readonly OubuVectorPath[];
}

export const OUBU_FRAMES: Record<PetState, OubuVectorFrame> = { /* ... */ };
```

### 3.4 渲染器

```tsx
const frame = OUBU_FRAMES[state];
const scale = Math.min(width / frame.width, height / frame.height);
const offsetX = Math.round((width - frame.width * scale) / 2);
const offsetY = Math.round((height - frame.height * scale) / 2);

<Group x={offsetX} y={offsetY + bob} scaleX={scale} scaleY={scale} listening={false}>
  {frame.paths.map((path, index) => (
    <Path key={`${state}-${index}`} data={path.data} fill={path.fill} />
  ))}
</Group>
```

每帧约 110–160 条路径，绘制顺序即追踪顺序（背景 → 角色 → 装饰）。整体随 `bob` 浮动，与卡皮宠物一致（阴影与草一起浮动）。

## 4. 接线步骤

### 4.1 注册组件

修改 `device-frontend/src/components/index.ts`：

1. `import { OubuPetComponent } from './oubu_pet';`
2. `registerComponent('oubu', OubuPetComponent);`
3. 在文件底部导出 `OubuPetComponent`。

`registerComponent` 的名称必须与组件元数据中的 `key` / `name` / `path` 完全一致，`App.tsx` 会通过 `invalidComponentPaths()` 报警。

在 `device-frontend/src/schema/default_components.json` 增加：

```json
{
  "key": "oubu",
  "name": "oubu",
  "label": "欧布宠物",
  "path": "oubu",
  "panels": ["body"],
  "level": 1,
  "points": 0
}
```

### 4.2 在 pet 插槽内分流

`device-frontend/src/components/pet.tsx` 用无 hook 的包装函数按 `avatar_ref` 分流：

```tsx
export function PetComponent(props: ComponentRenderProps) {
  if (isOubuPetUser(props.user)) {
    return <OubuPetComponent {...props} />;
  }
  return <CapybaraPetComponent {...props} />;
}
```

匹配函数位于 `oubu_pet.tsx`：

```ts
export const OBU_PET_KEY = 'oubu';

export function isOubuPetUser(user?: UserContext): boolean {
  return user?.avatarRef === OBU_PET_KEY;
}
```

原卡皮实现改名为内部函数 `CapybaraPetComponent`，逻辑不变。`petFrame`、`petPixels` 等原有导出保持向后兼容。

### 4.3 后端下发 avatar_ref

设备端用户模型已有 `avatar_ref` 字段，但此前没有进入运行时快照。修改 `device-backend/src/app/api/state.py`：

```python
entry["wake_word"] = user.wake_word
entry["avatar_ref"] = user.avatar_ref
```

前端链路：

1. `runtime_store.ts` 的 `StateSnapshotUser` 增加可选 `avatar_ref`；
2. `UserRuntime.avatarRef` 默认 `'pet'`，`hydrate()` 时读取快照值；
3. `App.tsx` 构造 `RenderContext` 时传入 `avatarRef`；
4. `render_context.ts` 的 `UserContext` 增加可选 `avatarRef?: string`。

字段设为可选，可避免旧测试与 mock 上下文因缺少该字段而编译失败。

## 5. 指定用户的默认宠物

**不要改种子配置。** 种子脚本只用于初始化测试用户，运行时应更新实际用户记录。

本次目标是用户：

- UUID：`589263c8-82d8-4fde-a110-5b05acade09a`
- 姓名：烁烁
- 唤醒词：欧布
- 默认宠物：`oubu`

执行：

```bash
cd /Users/wangchangbin/ai/time_pet
python3 -c "import sqlite3; c=sqlite3.connect('device-backend/device.db'); c.execute('UPDATE users SET avatar_ref=? WHERE id=?', ('oubu','589263c8-82d8-4fde-a110-5b05acade09a')); c.commit()"
```

验证：

```bash
python3 -c "import sqlite3; c=sqlite3.connect('device-backend/device.db'); c.row_factory=sqlite3.Row; print(dict(c.execute('SELECT id,name,wake_word,avatar_ref FROM users WHERE id=?', ('589263c8-82d8-4fde-a110-5b05acade09a',)).fetchone()))"
```

预期：`avatar_ref` 为 `oubu`。

> 管理端 → 设备端同步只更新 `name` / `wake_word`，不会覆盖 `avatar_ref`，因此已写入的偏好会在同步后保留。若用户被删除后重新创建，需要重新指定。

## 6. 测试调整

- `tests/registry.test.ts`：内置组件集合加入 `'oubu'`。
- `tests/components/builtin.test.tsx`：
  - `react-konva` mock 增加 `Path`；
  - 增加用例：用户 `avatarRef: 'oubu'` 时渲染出大量 `path`，且不渲染卡皮的 `rect` 像素块。

验证命令：

```bash
cd device-frontend
npm run typecheck
npm test -- --run
```

## 7. 后续新增宠物的检查清单

1. 把视觉稿放到 `device-frontend/src/assets/`，并新增对应的 `scripts/vectorize_<pet>.py`（复制欧布脚本改裁剪框与输出路径）。
2. 睁眼状态先标记眼睛填充色再追踪，避免浅色被合并。
3. 生成 `<pet>_sprite.ts`，在渲染器里按状态取帧并等比缩放。
4. 注册组件 key，元数据 `key/name/path` 保持一致。
5. 在 `PetComponent` 中按 `avatar_ref` 增加分流分支；不要硬编码 UUID 或唤醒词。
6. 后端 `/api/state` 已下发 `avatar_ref`，无需为每个宠物新增接口。
7. 更新目标用户实际数据库记录的 `avatar_ref`。
8. 更新注册表测试，并新增分流渲染测试。
9. 运行前端 `typecheck` 与前端测试。
