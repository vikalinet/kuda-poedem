"use client";

import { useEffect, useState } from "react";

type Row = {
  q: string;
  gold: number[];
  found: number[];
  hit: number;
  rr: number;
  precision: number;
};

type Metrics = {
  k: number;
  n_questions: number;
  hit_rate: number;
  mrr: number;
  precision: number;
  rows: Row[];
};

/** Метрики векторного поиска на eval-датасете. */
export default function MetricsPage() {
  const [data, setData] = useState<Metrics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/metrics");
      setData(await res.json());
    } catch {
      setError("Бэкенд недоступен");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <div>
      <h1>Метрики векторного поиска</h1>
      <p className="subtitle">
        Прогон eval-датасета (25 вопросов с gold-карточками) против базы идей:
        hit-rate@k, MRR, precision@k. Тот же датасет выгружается в Langfuse
        как dataset для экспериментов.
      </p>

      {error && <p className="miss">{error}</p>}
      {busy && <p className="empty">Считаю метрики (эмбеддинг 25 вопросов)…</p>}

      {data && !busy && (
        <>
          <div className="metric-big">
            <div className="metric-box">
              <div className="value">{(data.hit_rate * 100).toFixed(0)}%</div>
              <div className="label">hit-rate@{data.k}</div>
            </div>
            <div className="metric-box">
              <div className="value">{data.mrr.toFixed(2)}</div>
              <div className="label">MRR</div>
            </div>
            <div className="metric-box">
              <div className="value">{data.precision.toFixed(2)}</div>
              <div className="label">precision@{data.k}</div>
            </div>
            <div className="metric-box">
              <div className="value">{data.n_questions}</div>
              <div className="label">вопросов в датасете</div>
            </div>
          </div>

          <div className="card">
            <table>
              <thead>
                <tr>
                  <th>Вопрос</th>
                  <th>Gold (id)</th>
                  <th>Найдено (top-{data.k})</th>
                  <th>hit@{data.k}</th>
                  <th>RR</th>
                  <th>P@{data.k}</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map((r, i) => (
                  <tr key={i}>
                    <td>{r.q}</td>
                    <td>
                      <code>{r.gold.join(", ")}</code>
                    </td>
                    <td>
                      <code>{r.found.join(", ")}</code>
                    </td>
                    <td>{r.hit ? "✔" : <span className="miss">✘</span>}</td>
                    <td>{r.rr.toFixed(2)}</td>
                    <td>{r.precision.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
