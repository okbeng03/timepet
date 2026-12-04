/** 组件注册表（FR-018）：按 `component` 名称查找 renderer，未注册走占位。 */

import type { ComponentType } from 'react';

import type { RenderContext, UserContext } from './render_context';
import type { ComponentInstance, ThemeTokens } from './types';

export interface ComponentRenderProps {
  instance: ComponentInstance;
  context: RenderContext;
  user?: UserContext;
  width: number;
  height: number;
  theme: ThemeTokens;
}

/**
 * 注册项是组件类型而非调用结果：由 React 以元素方式渲染，
 * 保证每个实例拥有独立的 hooks 链（避免容器内 hooks 顺序错乱）。
 */
export type ComponentRenderer = ComponentType<ComponentRenderProps>;

const registry = new Map<string, ComponentRenderer>();

export function registerComponent(name: string, renderer: ComponentRenderer): void {
  registry.set(name, renderer);
}

export function getComponent(name: string): ComponentRenderer | undefined {
  return registry.get(name);
}

export function registeredComponentNames(): string[] {
  return [...registry.keys()];
}

/** 后端注册项元数据（path 为稳定引用键，不做运行时加载）。 */
const componentInfo = new Map<string, { enabled: boolean; path: string; level: number }>();

export function configureRegistry(items: readonly { name: string; enabled: boolean; path: string; level: number }[]): void {
  componentInfo.clear();
  for (const item of items) {
    componentInfo.set(item.name, { enabled: item.enabled, path: item.path, level: item.level });
  }
}

export function isComponentEnabled(name: string): boolean {
  return componentInfo.get(name)?.enabled ?? true;
}

/** 发现注册项 path 与构建期键不一致时上报，不尝试动态 import。 */
export function invalidComponentPaths(
  items: readonly { name: string; path: string }[],
): string[] {
  return items.filter((item) => item.path !== item.name).map((item) => item.name);
}

export function registeredLevel(name: string): number {
  return componentInfo.get(name)?.level ?? 1;
}

/** 仅测试使用：清空注册表。 */
export function clearRegistry(): void {
  registry.clear();
  componentInfo.clear();
}
