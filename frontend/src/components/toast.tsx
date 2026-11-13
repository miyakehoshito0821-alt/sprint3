"use client";

// 04-screens.md §1 共通レイアウト: 画面下中央に 2.2 秒出る短い通知（モックの toast() と同じ見た目）
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

const ToastContext = createContext<(message: string) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [messages, setMessages] = useState<{ id: number; text: string }[]>([]);
  const show = useCallback((text: string) => {
    const id = Date.now() + Math.random();
    setMessages((current) => [...current, { id, text }]);
    setTimeout(() => setMessages((current) => current.filter((m) => m.id !== id)), 2200);
  }, []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      {messages.map((m) => (
        <div
          key={m.id}
          role="status"
          className="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 rounded-md bg-foreground px-4 py-2 text-sm text-background shadow-lg"
        >
          {m.text}
        </div>
      ))}
    </ToastContext.Provider>
  );
}

export function useToast(): (message: string) => void {
  return useContext(ToastContext);
}
