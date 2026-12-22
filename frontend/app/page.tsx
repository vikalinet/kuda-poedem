"use client";

import { useEffect, useRef, useState } from "react";

/** Типы ответа POST /chat */
type Chunk = {
  id: number;
  score?: number;
  title?: string;
  category?: string;
  weather?: string;
  ages?: number[];
  prices?: number[];
};

type ToolCall = {
  tool: string;
  args: Record<string, unknown>;
  result: string;
  chunks: Chunk[];
  ts: string;
};

type Msg = { role: "user" | "bot"; text: string; toolCalls?: ToolCall[] };

const DEMO_PROMPTS = [
  "Нас двое взрослых, дочка 6 лет, интересуется космосом. Живём в Москве, бюджет 5000 ₽. Куда сходить в выходные?",
  "А если в субботу будет дождь, что тогда?",
  "Сколько будет стоить планетарий на всю семью?",
  "Найди реальный планетарий в Москве: адрес и сайт",
];

/** Чат с агентом + правая панель «какие инструменты выбрал агент». */
export default function ChatPage() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [toolCalls, setToolCalls] = useState<ToolCall[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [restored, setRestored] = useState(false);
  const messagesRef = useRef<HTMLDivElement>(null);

  // Стабильная сессия в localStorage = персистентная память агента (thread_id)
  useEffect(() => {
    let sid = localStorage.getItem("planner_session");
    if (!sid) {
      sid = crypto.randomUUID();
      localStorage.setItem("planner_session", sid);
    }
    setSessionId(sid);
  }, []);

  // Восстанавливаем отображаемую историю чата и панель тулов после перехода
  // между вкладками (чат размонтируется) или перезагрузки страницы.
  useEffect(() => {
    if (!sessionId) return;
    try {
      const raw = localStorage.getItem(`planner_history_${sessionId}`);
      if (raw) {
        const saved = JSON.parse(raw) as { messages?: Msg[]; toolCalls?: ToolCall[] };
        if (Array.isArray(saved.messages)) setMessages(saved.messages);
        if (Array.isArray(saved.toolCalls)) setToolCalls(saved.toolCalls);
      }
    } catch {
      // повреждённое/недоступное localStorage — просто начинаем с пустого чата
    }
    setRestored(true);
  }, [sessionId]);

  useEffect(() => {
    if (!sessionId || !restored) return;
    try {
      localStorage.setItem(
        `planner_history_${sessionId}`,
        JSON.stringify({
          messages: messages.slice(-200),
          toolCalls: toolCalls.slice(0, 100),
        }),
      );
    } catch {
      // квота localStorage не критична для работы чата
    }
  }, [sessionId, restored, messages, toolCalls]);

  useEffect(() => {
    // Прокручиваем только контейнер сообщений (scrollIntoView дёргал страницу).
    if (messages.length === 0 && !busy) return;
    const el = messagesRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [messages, busy]);

  async function send(text?: string) {
    const message = (text ?? input).trim();
    if (!message || busy || !sessionId) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", text: message }]);
    setBusy(true);
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, session_id: sessionId }),
      });
      const data = await res.json();
      setMessages((m) => [...m, { role: "bot", text: data.answer }]);
      setToolCalls((t) => [...(data.tool_calls ?? []), ...t]);
    } catch {
      setMessages((m) => [
        ...m,
        {
          role: "bot",
          text: "Не удалось связаться с сервером. Бэкенд запущен? (uvicorn app.api:app)",
        },
      ]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="chat-grid">
      <div className="card chat-panel">
        <h1>Планировщик выходных</h1>
        <p className="subtitle">
          Расскажите про семью и интересы — агент подберёт идеи с ценами,
          учтёт погоду и бюджет.
        </p>

        <div className="messages" ref={messagesRef}>
          {messages.length === 0 && (
            <div className="empty">
              Например:
              <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 10 }}>
                {DEMO_PROMPTS.map((p) => (
                  <button
                    key={p}
                    className="chunk"
                    style={{ border: "none", cursor: "pointer", textAlign: "left", font: "inherit" }}
                    onClick={() => send(p)}
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <div key={i} className={`msg ${m.role}`}>
              {m.text}
            </div>
          ))}
          {busy && <div className="msg bot">Агент думает и вызывает инструменты…</div>}
        </div>

        <div className="chat-input">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && send()}
            placeholder="Сообщение для агента…"
            disabled={busy}
          />
          <button onClick={() => send()} disabled={busy || !input.trim()}>
            {busy ? "…" : "Отправить"}
          </button>
        </div>
        <p className="hint">
          Сессия сохраняется: агент помнит вашу семью между сообщениями и
          перезапусками (SqliteSaver, thread_id = {sessionId?.slice(0, 8) ?? "…"}).
        </p>
      </div>

      <div className="card tools-panel">
        <h2>🛠 Выбор инструментов</h2>
        {toolCalls.length === 0 && (
          <div className="empty">
            Здесь появится, какие инструменты вызвал агент, с аргументами,
            результатами и найденными чанками базы идей.
          </div>
        )}
        {toolCalls.map((tc, i) => (
          <div key={i} className="tool-call">
            <div className="tname">{tc.tool}</div>
            <div className="targs">{JSON.stringify(tc.args)}</div>
            {tc.chunks?.map((c) => (
              <div key={c.id} className="chunk">
                <span>
                  #{c.id} {c.title ?? ""}
                  {c.prices ? ` · ${c.prices[0]}–${c.prices[1]} ₽` : ""}
                </span>
                {c.score !== undefined && <span className="score">{c.score}</span>}
              </div>
            ))}
            <details>
              <summary style={{ color: "var(--muted)", cursor: "pointer", fontSize: 12.5 }}>
                результат
              </summary>
              <div style={{ whiteSpace: "pre-wrap", fontSize: 12.5 }}>{tc.result}</div>
            </details>
          </div>
        ))}
      </div>
    </div>
  );
}
