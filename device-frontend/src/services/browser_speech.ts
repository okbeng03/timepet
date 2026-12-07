/** 浏览器语音播报：消费后端 voice_speak / voice_control 事件，替代本机 piper。 */

function supported(): boolean {
  return typeof window !== 'undefined' && 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;
}

/** 按中文标点切句，规避部分浏览器长文本被截断。 */
function splitText(text: string): string[] {
  const parts = text.match(/[^。！？!?；;\n]+[。！？!?；;\n]?/g) ?? [text];
  return parts.map((part) => part.trim()).filter(Boolean);
}

export class BrowserSpeechPlayer {
  /** 调试面板的「朗读回复」开关；关闭后不发声。 */
  enabled = true;

  private voice: SpeechSynthesisVoice | null = null;
  private currentText = '';
  private pausedText: string | null = null;
  private parts: string[] = [];

  constructor() {
    if (!supported()) {
      return;
    }
    this.pickVoice();
    window.speechSynthesis.addEventListener?.('voiceschanged', this.pickVoice);
    // 首次用户手势解锁：部分桌面浏览器会拦截无交互的首次语音。
    window.addEventListener('pointerdown', this.unlock, { once: true });
    window.addEventListener('keydown', this.unlock, { once: true });
  }

  speak(text: string, prompt = false, phase = 'speaking'): void {
    if (!this.enabled || !supported() || !text.trim()) {
      return;
    }
    // 打断提示必须立刻发声；普通文案（含「我在听」「我想一想」）排队播完，不被后一句截断。
    if (prompt) {
      window.speechSynthesis.cancel();
      this.pausedText = null;
      this.parts = [];
      this.currentText = '';
    }
    if (!prompt && phase === 'speaking') {
      this.currentText = text;
      this.parts = splitText(text);
    }
    for (const part of splitText(text)) {
      this.enqueue(part);
    }
  }

  /** 流式片段逐句入队；首片会取消「我想一想」提示。 */
  speakPart(
    text: string,
    prompt = false,
    phase = 'speaking',
    seq = 0,
    final = false,
  ): void {
    if (!this.enabled || !supported() || !text.trim()) {
      return;
    }
    if (prompt || seq === 0) {
      window.speechSynthesis.cancel();
      this.pausedText = null;
      this.parts = [];
      this.currentText = '';
    }
    this.parts.push(text);
    if (!prompt && phase === 'speaking') {
      this.currentText += text;
    }
    this.enqueue(text);
    if (final) {
      this.pausedText = null;
    }
  }

  private enqueue(part: string): void {
    const utterance = new SpeechSynthesisUtterance(part);
    utterance.lang = 'zh-CN';
    if (this.voice) {
      utterance.voice = this.voice;
    }
    utterance.rate = 1.15;
    window.speechSynthesis.speak(utterance);
  }

  pause(): void {
    if (!supported()) {
      return;
    }
    if (this.currentText && !this.pausedText) {
      this.pausedText = this.currentText;
    }
    window.speechSynthesis.cancel();
  }

  resume(): void {
    const text = this.pausedText;
    this.pausedText = null;
    if (text) {
      window.speechSynthesis.cancel();
      this.parts = [];
      this.currentText = '';
      this.speak(text);
    }
  }

  interrupt(): void {
    this.pausedText = null;
    this.currentText = '';
    this.parts = [];
    if (supported()) {
      window.speechSynthesis.cancel();
    }
  }

  control(action: string): void {
    if (action === 'pause') {
      this.pause();
    } else if (action === 'resume') {
      this.resume();
    } else if (action === 'interrupt') {
      this.interrupt();
    }
  }

  private pickVoice = (): void => {
    if (!supported()) {
      return;
    }
    const chineseVoices = window
      .speechSynthesis
      .getVoices()
      .filter((item) => item.lang.toLowerCase().startsWith('zh'));
    // console.log('chineseVoices', chineseVoices);
    this.voice = chineseVoices.find((item) => item.localService) ?? chineseVoices[0] ?? null;
  };

  private unlock = (): void => {
    if (supported()) {
      window.speechSynthesis.resume();
    }
  };
}

export const browserSpeechPlayer = new BrowserSpeechPlayer();
