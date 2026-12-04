/**
 * 开发调试：浏览器麦克风 → `/ws/debug/mic`（后端 TIMEPET_DEBUG_BROWSER_MIC=true 时可用）。
 * 音频为 16k 单声道 Int16 PCM；树莓派正式运行仍由 arecord 采集。
 */

export const TARGET_SAMPLE_RATE = 16000;
/** 100ms 一帧，和后端 UtteranceEndpointer 的 3200 字节块对齐。 */
const CHUNK_SAMPLES = 1600;

export type MicStatus = 'idle' | 'connecting' | 'ready' | 'error' | 'closed';

export interface WakeResultMessage {
  type: 'wake_result';
  status: string;
  user_id?: string | null;
  matched_phrase?: string;
}

export interface MicDebugHandlers {
  onStatus?: (status: MicStatus, message?: string) => void;
  onAsr?: (text: string) => void;
  onWake?: (result: WakeResultMessage) => void;
}

export function resolveWsUrl(path: string): string {
  if (/^wss?:\/\//.test(path)) {
    return path;
  }
  const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
  return `${protocol}://${window.location.host}${path}`;
}

/** 浏览器采样率通常是 44.1k/48k，这里先降采样到 16k 再送后端。 */
export function downsampleTo16k(input: Float32Array, sourceRate: number): Float32Array {
  if (sourceRate <= TARGET_SAMPLE_RATE) {
    return input;
  }
  const ratio = sourceRate / TARGET_SAMPLE_RATE;
  const outputLength = Math.floor(input.length / ratio);
  const output = new Float32Array(outputLength);
  for (let index = 0; index < outputLength; index += 1) {
    const position = index * ratio;
    const left = Math.floor(position);
    const fraction = position - left;
    const current = input[left] ?? 0;
    const next = input[left + 1] ?? current;
    output[index] = current + (next - current) * fraction;
  }
  return output;
}

export function floatToPcm16(samples: Float32Array): Int16Array {
  const pcm = new Int16Array(samples.length);
  for (let index = 0; index < samples.length; index += 1) {
    const sample = samples[index] ?? 0;
    const clamped = Math.max(-1, Math.min(1, sample));
    pcm[index] = Math.round(clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff);
  }
  return pcm;
}

export class BrowserMicDebug {
  private ws: WebSocket | null = null;

  private context: AudioContext | null = null;

  private stream: MediaStream | null = null;

  private node: ScriptProcessorNode | null = null;

  private source: MediaStreamAudioSourceNode | null = null;

  private silence: GainNode | null = null;

  private buffer: number[] = [];

  private handlers: MicDebugHandlers = {};

  private readyResolve: (() => void) | null = null;

  private readyReject: ((error: Error) => void) | null = null;

  private stoppedByUser = false;

  get active(): boolean {
    return this.ws !== null;
  }

  async start(handlers: MicDebugHandlers = {}): Promise<void> {
    this.handlers = handlers;
    this.stoppedByUser = false;
    handlers.onStatus?.('connecting');

    const websocket = new WebSocket(resolveWsUrl('/ws/debug/mic'));
    websocket.binaryType = 'arraybuffer';
    this.ws = websocket;

    const ready = new Promise<void>((resolve, reject) => {
      this.readyResolve = resolve;
      this.readyReject = reject;
    });

    websocket.onmessage = (event) => this.handleMessage(event);
    websocket.onerror = () => {
      this.rejectReady(new Error('麦克风调试连接失败'));
      handlers.onStatus?.('error', '麦克风调试连接失败');
    };
    websocket.onclose = (event) => {
      this.stopCapture();
      this.ws = null;
      if (this.stoppedByUser) {
        return;
      }
      const message =
        event.code === 4404
          ? '后端未开启浏览器麦克风调试（TIMEPET_DEBUG_BROWSER_MIC=true）'
          : '麦克风调试连接已断开';
      this.rejectReady(new Error(message));
      handlers.onStatus?.('closed', message);
    };

    await ready;
    try {
      await this.startCapture();
    } catch (error) {
      this.stop();
      throw error;
    }
  }

  stop(): void {
    this.stoppedByUser = true;
    this.stopCapture();
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: 'stop' }));
    }
    this.ws?.close();
    this.ws = null;
    this.buffer = [];
    this.handlers.onStatus?.('idle');
  }

  private handleMessage(event: MessageEvent): void {
    if (typeof event.data !== 'string') {
      return;
    }
    let message: { type?: string; text?: string; message?: string; [key: string]: unknown };
    try {
      message = JSON.parse(event.data) as typeof message;
    } catch {
      return;
    }

    if (message.type === 'ready') {
      this.readyResolve?.();
      this.readyResolve = null;
      this.readyReject = null;
      this.handlers.onStatus?.('ready');
      return;
    }
    if (message.type === 'error') {
      const text = message.message ?? '语音识别模型未就绪';
      this.rejectReady(new Error(text));
      this.handlers.onStatus?.('error', text);
      return;
    }
    if (message.type === 'asr_final') {
      this.handlers.onAsr?.(message.text ?? '');
      return;
    }
    if (message.type === 'wake_result' && typeof message.status === 'string') {
      this.handlers.onWake?.({
        type: 'wake_result',
        status: message.status,
        user_id: typeof message.user_id === 'string' ? message.user_id : null,
        matched_phrase:
          typeof message.matched_phrase === 'string' ? message.matched_phrase : undefined,
      });
    }
  }

  private async startCapture(): Promise<void> {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });
    this.stream = stream;

    const context = new AudioContext();
    this.context = context;
    await context.resume();

    const source = context.createMediaStreamSource(stream);
    const node = context.createScriptProcessor(4096, 1, 1);
    const silence = context.createGain();
    silence.gain.value = 0;

    source.connect(node);
    node.connect(silence);
    silence.connect(context.destination);
    this.source = source;
    this.node = node;
    this.silence = silence;

    node.onaudioprocess = (event) => {
      const channel = event.inputBuffer.getChannelData(0);
      const downsampled = downsampleTo16k(channel, context.sampleRate);
      for (const sample of downsampled) {
        this.buffer.push(sample);
      }
      while (this.buffer.length >= CHUNK_SAMPLES) {
        const chunk = new Float32Array(this.buffer.slice(0, CHUNK_SAMPLES));
        this.buffer.splice(0, CHUNK_SAMPLES);
        if (this.ws?.readyState === WebSocket.OPEN) {
          this.ws.send(floatToPcm16(chunk).buffer);
        }
      }
    };
  }

  private stopCapture(): void {
    if (this.node) {
      this.node.onaudioprocess = null;
      this.node.disconnect();
      this.node = null;
    }
    this.source?.disconnect();
    this.source = null;
    this.silence?.disconnect();
    this.silence = null;
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
    if (this.context) {
      void this.context.close();
      this.context = null;
    }
    this.buffer = [];
  }

  private rejectReady(error: Error): void {
    this.readyReject?.(error);
    this.readyResolve = null;
    this.readyReject = null;
  }
}

// ---------------- 浏览器语音识别（Chrome/Edge，调试期最省事的路径） ----------------

export interface SpeechRecognitionResultLike {
  readonly isFinal: boolean;
  readonly 0: { transcript: string };
}

export interface SpeechRecognitionResultListLike {
  readonly length: number;
  readonly [index: number]: SpeechRecognitionResultLike;
}

export interface SpeechRecognitionEventLike {
  readonly resultIndex: number;
  readonly results: SpeechRecognitionResultListLike;
}

export interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  start: () => void;
  stop: () => void;
  onstart: (() => void) | null;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: { error?: string }) => void) | null;
  onend: (() => void) | null;
}

export type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

export interface BrowserSpeechHandlers {
  onStatus?: (status: MicStatus, message?: string) => void;
  /** 中间结果：用来判断识别是否真的在工作（final 之前能先看到字）。 */
  onInterim?: (text: string) => void;
  onFinal?: (text: string) => void;
}

export function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  const scope = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return scope.SpeechRecognition ?? scope.webkitSpeechRecognition ?? null;
}

/**
 * 不可恢复：权限、无麦克风、服务不可用，以及 network。
 * Web Speech 依赖浏览器的在线语音服务，`network` 时重试只会空转，直接停下并提示。
 */
const FATAL_SPEECH_ERRORS = new Set([
  'not-allowed',
  'audio-capture',
  'service-not-allowed',
  'network',
]);

/** 连续识别；每句 final 文本交给后端 `/api/debug/asr`。 */
export class BrowserSpeechDebug {
  private recognition: SpeechRecognitionLike | null = null;

  private stopped = false;

  constructor(private readonly ctor: SpeechRecognitionCtor) {}

  start(handlers: BrowserSpeechHandlers = {}): void {
    // 先释放旧实例，避免两个识别器同时抢占麦克风导致都不出结果
    this.stop();
    this.stopped = false;
    const recognition = new this.ctor();
    recognition.lang = 'zh-CN';
    recognition.continuous = true;
    recognition.interimResults = true;

    recognition.onstart = () => {
      if (this.recognition !== recognition) {
        return;
      }
      handlers.onStatus?.('ready');
    };
    recognition.onresult = (event) => {
      if (this.recognition !== recognition) {
        return;
      }
      let finalText = '';
      let interimText = '';
      for (let index = event.resultIndex; index < event.results.length; index += 1) {
        const result = event.results[index];
        const transcript = result?.[0]?.transcript ?? '';
        if (result?.isFinal) {
          finalText += transcript;
        } else {
          interimText += transcript;
        }
      }
      const partial = interimText.trim();
      if (partial) {
        handlers.onInterim?.(partial);
      }
      const text = finalText.trim();
      if (text) {
        handlers.onInterim?.('');
        handlers.onFinal?.(text);
      }
    };
    recognition.onerror = (event) => {
      if (this.recognition !== recognition) {
        return;
      }
      const code = event.error ?? '';
      // 主动 stop() 时 Chrome 也会回 aborted，不算错误
      if (code === 'aborted') {
        return;
      }
      const message = speechErrorMessage(code);
      if (FATAL_SPEECH_ERRORS.has(code)) {
        handlers.onStatus?.('error', message);
        this.stop();
        return;
      }
      // 非致命（如 no-speech）：自动重启期间保持“聆听中”，只更新提示
      handlers.onStatus?.('ready', message);
    };
    recognition.onend = () => {
      if (this.stopped || this.recognition !== recognition) {
        return;
      }
      try {
        recognition.start();
      } catch {
        this.recognition = null;
        handlers.onStatus?.('error', '浏览器语音识别已停止，请重新开始');
      }
    };

    this.recognition = recognition;
    try {
      recognition.start();
    } catch {
      this.recognition = null;
      handlers.onStatus?.('error', '浏览器语音识别启动失败');
    }
  }

  stop(): void {
    this.stopped = true;
    this.recognition?.stop();
    this.recognition = null;
  }
}

function speechErrorMessage(error?: string): string {
  switch (error) {
    case 'not-allowed':
    case 'service-not-allowed':
      return '麦克风权限被拒绝，请允许后重试';
    case 'no-speech':
      return '没有听到声音，再说一次吧';
    case 'network':
      return '浏览器语音识别需要联网';
    case 'audio-capture':
      return '没有找到麦克风';
    default:
      return '浏览器语音识别出错';
  }
}
