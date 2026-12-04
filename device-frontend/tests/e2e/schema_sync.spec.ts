import { expect, test } from '@playwright/test';

const SCHEMA = {
  viewport: { width: 800, height: 480, orientation: 'landscape', pixelRatio: 1 },
  background: { type: 'color', color: '#101820' },
  definitions: {},
  layouts: [
    {
      mode: 'normal',
      layout: 'single',
      panels: {
        header: { bounds: [0, 0, 800, 40], children: [] },
        body: { bounds: [0, 40, 800, 400], children: [] },
        footer: { bounds: [0, 440, 800, 40], children: [] },
      },
    },
  ],
  transitions: { default: { duration: 200, easing: 'ease-in-out' }, rules: [] },
};

const THEME = {
  name: 'night',
  tokens: {
    colors: {
      primary: '#9ad1ff',
      secondary: '#7f8fa6',
      background: '#101820',
      accent: '#ffd166',
      success: '#8ce99a',
      warning: '#ffa94d',
    },
    font: { family: 'sans-serif', size: 24, weight: 600 },
    spacing: { xs: 2, sm: 4, md: 8, lg: 16 },
    sizes: { small: 16, medium: 24, large: 36 },
    countdown: { blueAbove: 0.5, greenAbove: 0.25, yellowAbove: 0.1 },
  },
};

test('后端下发 schema/主题后设备渲染并按版本对齐', async ({ page }) => {
  await page.route('**/api/ui-schema', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        code: 0,
        msg: '',
        data: { schema: SCHEMA, theme: THEME, components: [], version: 7 },
      }),
    }),
  );

  await page.goto('/');

  const stage = page.locator('.viewport-stage');
  await expect(stage).toHaveAttribute('data-schema-version', '7');
  await expect(page.locator('canvas')).toHaveCount(1);
});
