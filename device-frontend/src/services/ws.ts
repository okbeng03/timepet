/** WS 事件信封（与 contracts/device-api.md 对齐）。 */
export interface WsEvent {
  type: string;
  payload: Record<string, unknown>;
}

export type WsListener = (event: WsEvent) => void;
/** 重连成功回调：用于重拉 /api/state 与 /api/ui-schema 对齐快照。 */
export type ReconnectListener = () => void;

const MAX_BACKOFF_MS = 15_000;

/** 设备端 WS 客户端：自动重连 + 指数退避。 */
export class WsClient {
  private socket: WebSocket | null = null;
  private closedByUser = false;
  private attempts = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor(
    private readonly url: string,
    private readonly onEvent: WsListener,
    private readonly onReconnect?: ReconnectListener,
  ) {}

  connect(): void {
    this.closedByUser = false;
    this.open();
  }

  disconnect(): void {
    this.closedByUser = true;
    if (this.timer !== null) {
      clearTimeout(this.timer);
      this.timer = null;
    }
    this.socket?.close();
    this.socket = null;
  }

  private open(): void {
    const socket = new WebSocket(this.url);
    this.socket = socket;

    socket.onopen = () => {
      const reconnected = this.attempts > 0;
      this.attempts = 0;
      if (reconnected) {
        this.onReconnect?.();
      }
    };

    socket.onmessage = (message: MessageEvent<string>) => {
      try {
        const event = JSON.parse(message.data) as WsEvent;
        this.onEvent(event);
      } catch {
        // 非法事件忽略，不打断界面
      }
    };

    socket.onclose = () => {
      this.socket = null;
      if (!this.closedByUser) {
        this.scheduleReconnect();
      }
    };

    socket.onerror = () => {
      socket.close();
    };
  }

  private scheduleReconnect(): void {
    this.attempts += 1;
    const delay = Math.min(1000 * 2 ** (this.attempts - 1), MAX_BACKOFF_MS);
    this.timer = setTimeout(() => {
      this.timer = null;
      if (!this.closedByUser) {
        this.open();
      }
    }, delay);
  }
}

/** 默认地址：同源 /ws（Vite 开发代理到 8100）。 */
export function createDeviceWsClient(
  onEvent: WsListener,
  onReconnect?: ReconnectListener,
): WsClient {
  const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
  return new WsClient(`${protocol}://${window.location.host}/ws`, onEvent, onReconnect);
}
