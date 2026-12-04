/** 容器层：按 mode×layout 解析 schema 并渲染 panel 与组件实例（FR-018）。 */

import { useEffect, useState } from 'react';
import { Group, Image as KonvaImage, Layer, Rect, Stage } from 'react-konva';

import { ComponentPlaceholder } from '../schema/placeholder';
import { getComponent } from '../schema/registry';
import { findUser, type RenderContext } from '../schema/render_context';
import type { TransitionSpec, UiSchema } from '../schema/types';
import { resolveInstances } from './resolve';
import { easeValue } from './transitions';

function useTransitionProgress(spec: TransitionSpec | null): number {
  const [progress, setProgress] = useState(1);

  useEffect(() => {
    if (!spec || spec.duration <= 0) {
      setProgress(1);
      return;
    }
    let frame = 0;
    const start = performance.now();
    const step = (now: number): void => {
      const t = Math.min(1, (now - start) / spec.duration);
      setProgress(easeValue(spec.easing, t));
      if (t < 1) {
        frame = requestAnimationFrame(step);
      }
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [spec]);

  return progress;
}

function useBackgroundImage(asset?: string): HTMLImageElement | null {
  const [image, setImage] = useState<HTMLImageElement | null>(null);

  useEffect(() => {
    if (!asset) {
      setImage(null);
      return;
    }
    const element = new window.Image();
    element.src = asset;
    element.onload = () => setImage(element);
    return () => {
      element.onload = null;
    };
  }, [asset]);

  return image;
}

export interface ContainerProps {
  schema: UiSchema;
  context: RenderContext;
}

export function Container({ schema, context }: ContainerProps) {
  const { width, height } = schema.definition.viewport;
  const background = schema.definition.background;
  const backgroundImage = useBackgroundImage(
    background.type === 'image' ? background.asset : undefined,
  );
  const BackgroundRenderer =
    background.type === 'component' && background.component
      ? getComponent(background.component)
      : undefined;
  const progress = useTransitionProgress(context.transition);
  const positioned = resolveInstances(schema, context);

  return (
    <Stage width={width} height={height} listening={false}>
      <Layer opacity={0.35 + 0.65 * progress}>
        {BackgroundRenderer ? (
          <BackgroundRenderer
            instance={{
              id: 'background',
              component: background.component ?? 'background',
              bounds: [0, 0, width, height],
            }}
            context={context}
            width={width}
            height={height}
            theme={context.theme}
          />
        ) : background.type === 'image' && backgroundImage ? (
          <KonvaImage image={backgroundImage} width={width} height={height} />
        ) : (
          <Rect
            width={width}
            height={height}
            fill={background.color ?? context.theme.colors.background}
          />
        )}

        {positioned.map((item) => {
          const Renderer = getComponent(item.instance.component);
          const user = findUser(context, item.instance.user);
          return (
            <Group key={item.instance.id} x={item.rect.x} y={item.rect.y}>
              {Renderer ? (
                <Renderer
                  instance={item.instance}
                  context={context}
                  user={user}
                  width={item.rect.width}
                  height={item.rect.height}
                  theme={context.theme}
                />
              ) : (
                <ComponentPlaceholder
                  name={item.instance.component}
                  width={item.rect.width}
                  height={item.rect.height}
                  colors={context.theme.colors}
                />
              )}
            </Group>
          );
        })}
      </Layer>
    </Stage>
  );
}
