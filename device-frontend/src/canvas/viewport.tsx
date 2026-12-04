/** 800×480 逻辑视口：窗口内 letterbox 居中，不缩放内容（FR-017）。 */

import type { ReactNode } from 'react';

export const VIEWPORT_WIDTH = 800;
export const VIEWPORT_HEIGHT = 480;

export interface ViewportProps {
  children: ReactNode;
  schemaVersion?: number;
}

export function Viewport({ children, schemaVersion }: ViewportProps) {
  return (
    <div className="viewport-letterbox">
      <div
        className="viewport-stage"
        data-schema-version={schemaVersion}
        style={{ width: VIEWPORT_WIDTH, height: VIEWPORT_HEIGHT }}
      >
        {children}
      </div>
    </div>
  );
}
