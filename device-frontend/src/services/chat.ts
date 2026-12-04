/** `/api/chat` SSE 客户端：逐句回调，错误转儿童可读文案。 */

export type ChatCapability = 'chat' | 'qa' | 'search' | 'task_split';

export interface ChatRequest {
  user_id: string;
  text: string;
  capability?: ChatCapability;
  session_id?: string | null;
  location?: string | null;
}

export interface ChatEvent {
  type?: string;
  text?: string;
  code?: string;
  msg?: string;
  safety_verdict?: 'pass' | 'filtered' | 'blocked';
  failed?: boolean;
  session_id?: string;
  record_id?: string;
}

export interface ChatHandlers {
  onDelta: (text: string) => void;
  onEvent: (event: ChatEvent) => void;
  onError?: (message: string) => void;
}

/** 以 fetch 读取流式响应；非 2xx 或网络断开均交给 onError。 */
export async function streamChat(
  request: ChatRequest,
  handlers: ChatHandlers,
  signal?: AbortSignal,
): Promise<void> {
  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ capability: 'chat', ...request }),
      signal,
    });
    if (!response.ok || !response.body) {
      handlers.onError?.('我有点累了，等一下再试试');
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        break;
      }
      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split('\n\n');
      buffer = frames.pop() ?? '';
      for (const frame of frames) {
        const line = frame.split('\n').find((item) => item.startsWith('data: '));
        if (!line) {
          continue;
        }
        const event = JSON.parse(line.slice(6)) as ChatEvent;
        if (event.type === 'delta' && event.text) {
          handlers.onDelta(event.text);
        }
        handlers.onEvent(event);
      }
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return;
    }
    handlers.onError?.('网络好像断开了，等一下再试试');
  }
}
