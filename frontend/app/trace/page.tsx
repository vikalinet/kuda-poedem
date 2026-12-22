"use client";

import { useCallback, useEffect, useState } from "react";

type Chunk = { id: number; score?: number; title?: string };
type ToolCall = {
  tool: string;
  args: Record<string, unknown>;
  result: string;
  chunks: Chunk[];
  ts: string;
};

/** Журнал вызовов инструментов: какой тул агент выбрал и что вернул. */
export default function TracePage() {
  const [calls, setCalls] = useState<ToolCall[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await fetch("/api/trace");
      const data = await res.json();
      setCalls(data.tool_calls ?? []);
      setError(null);
    } catch {
      setError("Бэкенд недоступен");
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);

  return (
    <div className="page-fill">
      <h1>Лог вызовов инструментов</h1>
      <p className="subtitle">
        Журнал с момента запуска бэкенда. Это то, что логирует middleware
        <code>@wrap_tool_call</code> — видно, какой инструмент выбрал агент.
      </p>
      {error && <p className="miss">{error}</p>}
      <div className="card table-card">
        {calls.length === 0 && <p className="empty">Пока пусто — напишите что-нибудь в чат.</p>}
        {calls.length > 0 && (
          <table>
            <thead>
              <tr>
                <th>Время</th>
                <th>Инструмент</th>
                <th>Аргументы</th>
                <th>Результат</th>
              </tr>
            </thead>
            <tbody>
              {calls
                .slice()
                .reverse()
                .map((c, i) => (
                  <tr key={i}>
                    <td>{c.ts}</td>
                    <td>{c.tool}</td>
                    <td>
                      <code>{JSON.stringify(c.args)}</code>
                    </td>
                    <td>
                      {c.chunks.length > 0 && (
                        <div style={{ marginBottom: 6 }}>
                          чанков: {c.chunks.length} (top: #{c.chunks[0].id}{" "}
                          {c.chunks[0].score})
                        </div>
                      )}
                      <code>{c.result.slice(0, 140)}…</code>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
