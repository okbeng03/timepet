/** AI 聊天运行时状态：thinking/speaking/二次打断确认（FR-035）。 */

import { create } from 'zustand';

export type ChatPhase = 'idle' | 'thinking' | 'speaking' | 'confirm_interrupt';
export type SafetyVerdict = 'pass' | 'filtered' | 'blocked' | null;

export interface ChatState {
  phase: ChatPhase;
  text: string;
  verdict: SafetyVerdict;
  interrupted: boolean;
  limitReached: boolean;
  start: () => void;
  push: (piece: string) => void;
  finish: (verdict: Exclude<SafetyVerdict, null>, text?: string) => void;
  requestInterrupt: () => void;
  confirmInterrupt: () => void;
  cancelInterrupt: () => void;
  setLimitReached: (reached: boolean) => void;
  reset: () => void;
}

const INITIAL = {
  phase: 'idle' as ChatPhase,
  text: '',
  verdict: null as SafetyVerdict,
  interrupted: false,
  limitReached: false,
};

export const useChatStore = create<ChatState>((set) => ({
  ...INITIAL,

  start: () => set({ phase: 'thinking', text: '', verdict: null, interrupted: false }),

  push: (piece) =>
    set((state) => ({
      phase: state.phase === 'confirm_interrupt' ? state.phase : 'speaking',
      text: state.text + piece,
    })),

  finish: (verdict, text) =>
    set((state) => ({
      phase: 'idle',
      verdict,
      text: text ?? state.text,
    })),

  requestInterrupt: () => set((state) =>
    state.phase === 'speaking' ? { phase: 'confirm_interrupt' } : state,
  ),

  confirmInterrupt: () => set({ phase: 'idle', interrupted: true }),

  cancelInterrupt: () => set({ phase: 'speaking' }),

  setLimitReached: (limitReached) => set({ limitReached }),

  reset: () => set({ ...INITIAL }),
}));
