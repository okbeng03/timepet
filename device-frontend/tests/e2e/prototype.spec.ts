import { expect, test } from '@playwright/test';

test.describe('UI schema 渲染原型', () => {
  test('800×480 画布在窗口内居中且按 schema 渲染', async ({ page }) => {
    await page.goto('/');

    const stage = page.locator('.viewport-stage');
    await expect(stage).toHaveCount(1);

    const box = await stage.boundingBox();
    expect(box?.width).toBe(800);
    expect(box?.height).toBe(480);

    await expect(page.locator('canvas')).toHaveCount(1);
    await expect(page.getByTestId('debug-panel')).toContainText('single');
    await expect(page.getByTestId('debug-panel')).toContainText('normal');
  });

  test('调试面板切换四种 mode×layout 组合', async ({ page }) => {
    await page.goto('/');
    const panel = page.getByTestId('debug-panel');

    await page.getByRole('button', { name: '双人' }).click();
    await expect(panel).toContainText('dual');
    await expect(panel).toContainText('normal');

    await page.getByRole('button', { name: '切 normal/focus' }).click();
    await expect(panel).toContainText('focus');

    await page.getByRole('button', { name: '单人' }).click();
    await expect(panel).toContainText('single');
  });

  test('切换组合时播放过渡动画且画布不重建', async ({ page }) => {
    await page.goto('/');
    const canvasCount = await page.locator('canvas').count();
    expect(canvasCount).toBe(1);

    await page.getByRole('button', { name: '切 normal/focus' }).click();
    await page.waitForTimeout(600);

    expect(await page.locator('canvas').count()).toBe(1);
  });
});
