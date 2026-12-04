/**
 * 默认 UI schema 实例：四种 mode×layout 组合基线（spec「默认组件与四种组合布局」）。
 * panel 坐标为 viewport 坐标且互斥；实例 bounds 相对所属 panel 左上角。
 * 背景走 `scene` 组件：远景/中景/近景三层像素城堡，底部约 1/3 屏。
 * dual+focus 左右对称：每个用户各有一套 normal（大宠物）与 focus（倒计时环 + 环内宠物），
 * 由 show 白名单按各自 userState 决定显隐，不假设固定某一个用户在专注。
 *
 * definition 抽到同目录 JSON，由 admin-backend / device-backend 共同读取，避免三份默认值漂移。
 */

import definition from './default_schema.definition.json';
import type { UiSchema, UiSchemaDefinition } from './types';

export const DEFAULT_SCHEMA: UiSchema = {
  id: 'ui-schema-default',
  version: 1,
  name: 'default',
  active: true,
  definition: definition as unknown as UiSchemaDefinition,
};
