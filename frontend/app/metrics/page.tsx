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

type LangfuseResult = {
  status: "ok" | "skipped" | "error";
  reason?: string;
  error?: string;
  experiment_url?: string | null;
  run_metrics?: Record<string, number>;
};

type Metrics = {
  k: number;
  n_questions: number;
  hit_rate: number;
  mrr: number;
  precision: number;
  rows: Row[];
  langfuse?: LangfuseResult;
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

  /** Выгружает датасет и запускает experiment в Langfuse (нужны ключи). */
  async function syncLangfuse() {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/metrics/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ k: data?.k ?? 5 }),
      });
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
    <div className="page-fill">
      <h1>Метрики векторного поиска</h1>
      <p className="subtitle">
        Прогон eval-датасета (25 вопросов с gold-карточками) против базы идей:
        hit-rate@k, MRR, precision@k. Тот же датасет выгружается в Langfuse
        как dataset для экспериментов.
      </p>

      {error && <p className="miss">{error}</p>}
      {busy && <p className="empty">Считаю метрики (эмбеддинг 25 вопросов)…</p>}

      <p>
        <button className="btn" onClick={syncLangfuse} disabled={busy}>
          Выгрузить датасет и прогнать experiment в Langfuse
        </button>
      </p>

      {data?.langfuse && <LangfuseStatus result={data.langfuse} />}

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

          <div className="card table-card">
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

/** Статус выгрузки датасета и experiment в Langfuse. */
function LangfuseStatus({ result }: { result: LangfuseResult }) {
  if (result.status === "ok") {
    return (
      <p className="subtitle">
        Langfuse: датасет и experiment отправлены.{" "}
        {result.experiment_url ? (
          <a href={result.experiment_url} target="_blank" rel="noreferrer">
            открыть experiment
          </a>
        ) : null}
      </p>
    );
  }
  if (result.status === "skipped") {
    return <p className="empty">Langfuse пропущен: {result.reason}</p>;
  }
  return <p className="miss">Langfuse: ошибка — {result.error}</p>;
}
