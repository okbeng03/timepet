import { describe, expect, it } from 'vitest';

import {
  downsampleTo16k,
  floatToPcm16,
  getSpeechRecognitionCtor,
  resolveWsUrl,
} from '../src/services/mic_debug';

describe('浏览器麦克风调试工具（T0xx）', () => {
  it('resolveWsUrl 按当前页面协议生成 ws 地址', () => {
    expect(resolveWsUrl('/ws/debug/mic')).toBe('ws://localhost:3000/ws/debug/mic');
    expect(resolveWsUrl('ws://example.com/a')).toBe('ws://example.com/a');
  });

  it('floatToPcm16 做饱和裁剪', () => {
    const pcm = floatToPcm16(new Float32Array([0, 1, -1, 0.5, -0.5]));

    expect(Array.from(pcm)).toEqual([0, 32767, -32768, 16384, -16384]);
  });

  it('48k 降采样到 16k 后长度约为三分之一', () => {
    const input = new Float32Array(4800).fill(0.25);
    const output = downsampleTo16k(input, 48000);

    expect(output.length).toBe(1600);
    expect(output[0]).toBeCloseTo(0.25);
  });

  it('非整数采样比走线性插值', () => {
    const input = new Float32Array([0, 1, 0, -1, 0, 1]);
    const output = downsampleTo16k(input, 44100);

    expect(output.length).toBe(Math.floor(6 / (44100 / 16000)));
    expect(output.length).toBeGreaterThan(0);
  });

  it('源采样率不高于 16k 时原样返回', () => {
    const input = new Float32Array([0.1, 0.2]);
    expect(downsampleTo16k(input, 16000)).toBe(input);
  });

  it('没有 Web Speech 支持时返回 null', () => {
    expect(getSpeechRecognitionCtor()).toBeNull();
  });

  it('优先使用标准 SpeechRecognition 构造器', () => {
    class FakeRecognition {}
    Object.defineProperty(window, 'SpeechRecognition', {
      value: FakeRecognition,
      configurable: true,
    });

    expect(getSpeechRecognitionCtor()).toBe(FakeRecognition);

    Reflect.deleteProperty(window, 'SpeechRecognition');
  });
});
