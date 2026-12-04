/** 从设备后端加载激活 schema/主题/组件注册（FR-018，US5）。 */

import type { ThemeTokens, UiSchemaDefinition } from '../schema/types';
import { apiGet } from './http';

export interface UiComponentInfo {
  id?: string;
  key: string;
  name: string;
  label: string;
  level: number;
  points: number;
  path: string;
  panels: string[];
  version: string;
  enabled: boolean;
}

export interface UiBundle {
  schema: UiSchemaDefinition;
  theme: { name: string; tokens: ThemeTokens };
  components: UiComponentInfo[];
  version: number;
  validation_errors?: string[];
}

/** 后端不可用时返回 null，由调用方回退内置 schema（不中断儿童使用）。 */
export async function fetchUiSchema(): Promise<UiBundle | null> {
  try {
    return await apiGet<UiBundle>('/api/ui-schema');
  } catch {
    return null;
  }
}
