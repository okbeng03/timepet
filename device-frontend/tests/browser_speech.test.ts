import { beforeEach, describe, expect, it, vi } from 'vitest';

import { BrowserSpeechPlayer } from '../src/services/browser_speech';

class FakeUtterance {
  lang = '';
  voice: SpeechSynthesisVoice | null = null;

  constructor(public text: string) {}
}

interface FakeSynth {
  cancel: ReturnType<typeof vi.fn>;
  resume: ReturnType<typeof vi.fn>;
  speak: ReturnType<typeof vi.fn>;
  getVoices: ReturnType<typeof vi.fn>;
  addEventListener: ReturnType<typeof vi.fn>;
}

function installSpeech(): FakeSynth {
  const synth: FakeSynth = {
    cancel: vi.fn(),
    resume: vi.fn(),
    speak: vi.fn(),
    getVoices: vi.fn(() => []),
    addEventListener: vi.fn(),
  };
  Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
  Object.defineProperty(window, 'SpeechSynthesisUtterance', {
    value: FakeUtterance,
    configurable: true,
  });
  return synth;
}

describe('BrowserSpeechPlayer', () => {
  let synth: FakeSynth;
  let player: BrowserSpeechPlayer;

  beforeEach(() => {
    synth = installSpeech();
    player = new BrowserSpeechPlayer();
  });

  it('从中文音色中优先选本地 zh-CN', () => {
    synth.getVoices.mockReturnValue([
      { lang: 'en-US', localService: true, name: 'English', voiceURI: 'en' },
      { lang: 'zh-CN', localService: false, name: 'Online Chinese', voiceURI: 'zh-online' },
      { lang: 'zh-CN', localService: true, name: 'Ting-Ting', voiceURI: 'zh-local' },
    ] as SpeechSynthesisVoice[]);
    const selected = new BrowserSpeechPlayer();

    selected.speak('你好');

    const utterance = synth.speak.mock.calls[0]?.[0] as FakeUtterance | undefined;
    expect(utterance?.voice?.name).toBe('Ting-Ting');
  });

  it('按句朗读且不打断已有队列', () => {
    player.speak('我在听', false, 'listening');
    player.speak('我想一想…', false, 'thinking');
    player.speak('你好。再见！');

    const first = synth.speak.mock.calls[0]?.[0] as FakeUtterance | undefined;
    expect(synth.cancel).not.toHaveBeenCalled();
    expect(synth.speak).toHaveBeenCalledTimes(4);
    expect(first?.text).toBe('我在听');
    expect((synth.speak.mock.calls[1]?.[0] as FakeUtterance).text).toBe('我想一想…');
  });

  it('流式片段逐句入队且首片取消思考提示', () => {
    player.speak('我想一想…', false, 'thinking');
    player.speakPart('巴黎', false, 'speaking', 0, false);
    player.speakPart('是法国首都。', false, 'speaking', 1, true);

    expect(synth.cancel).toHaveBeenCalledTimes(1);
    expect(synth.speak).toHaveBeenCalledTimes(3);
    expect((synth.speak.mock.calls[1]?.[0] as FakeUtterance).text).toBe('巴黎');
    expect((synth.speak.mock.calls[2]?.[0] as FakeUtterance).text).toBe('是法国首都。');
  });

  it('打断提示立即覆盖队列', () => {
    player.speak('正在播报的长文案。');
    player.speak('还没讲完，要打断吗？', true);

    expect(synth.cancel).toHaveBeenCalledTimes(1);
    expect((synth.speak.mock.calls[1]?.[0] as FakeUtterance).text).toBe('还没讲完，要打断吗？');
  });

  it('过渡文案不覆盖恢复用的正文', () => {
    player.speak('第一句话。');
    player.speak('我想一想…', false, 'thinking');
    player.pause();
    player.resume();

    const replayed = synth.speak.mock.calls[synth.speak.mock.calls.length - 1]?.[0] as
      | FakeUtterance
      | undefined;
    expect(replayed?.text).toBe('第一句话。');
  });

  it('打断后不再恢复旧文案', () => {
    player.speak('第一句话。');
    player.interrupt();
    player.resume();

    expect(synth.speak).toHaveBeenCalledTimes(1);
  });

  it('关闭开关后不发声', () => {
    player.enabled = false;
    player.speak('静音');
    expect(synth.speak).not.toHaveBeenCalled();
  });

  it('control 分发 pause/resume/interrupt', () => {
    const pause = vi.spyOn(player, 'pause');
    const resume = vi.spyOn(player, 'resume');
    const interrupt = vi.spyOn(player, 'interrupt');

    player.control('pause');
    player.control('resume');
    player.control('interrupt');
    player.control('unknown');

    expect(pause).toHaveBeenCalledTimes(1);
    expect(resume).toHaveBeenCalledTimes(1);
    expect(interrupt).toHaveBeenCalledTimes(1);
  });
});
