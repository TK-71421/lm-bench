/*
 * RunsPage (exercise F2): start a benchmark sweep and watch it live.
 *
 * Data flow:
 *   form -> POST /api/runs (202, returns {id}) -> setRunId(id)
 *        -> useEventStream(`/api/runs/${id}/events`) streams status/sample/config_done
 *        -> when `done` arrives, GET /api/runs/{id} gives the stored per-config summaries
 *
 * The server does the work in a background task, so the POST returns right away and the
 * browser watches progress over Server-Sent Events instead of waiting on one request.
 */
import { useState } from 'react';
import { api } from '../api/client.js';
import { useEventStream } from '../api/events.js';
import { useApi } from '../hooks/useApi.js';
import styles from './RunsPage.module.scss';

const SWEEP_PARAMS = {
  '': { label: 'Nothing (one configuration)', numeric: false },
  quant: { label: 'Quantization', numeric: false, example: 'Q8_0, Q4_K_M' },
  threads: { label: 'Threads', numeric: true, example: '1, 2' },
  ctx_size: { label: 'Context size', numeric: true, example: '512, 2048, 8192' },
  cache_type: { label: 'KV-cache type', numeric: false, example: 'f16, q8_0' },
  prompt: { label: 'Prompt length', numeric: false, example: 'short, long' },
  n_predict: { label: 'Tokens to generate', numeric: true, example: '64, 128, 256' },
};

const INITIAL_FORM = {
  model_id: '',
  quant: '',
  prompt: 'short',
  n_predict: '128',
  repeats: '3',
  warmup: '1',
  ctx_size: '2048',
  threads: '2',
  cache_type: 'f16',
  sweepParam: '',
  sweepValues: '',
};

// MongoDB hands back UTC datetimes without a time zone, so FastAPI sends
// "2026-12-06T10:00:00". Without a "Z", JavaScript would read it as local time.
function formatTime(iso) {
  const utc = /[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`;
  return new Date(utc).toLocaleString();
}

function fmt(value, digits = 1) {
  return value == null ? '–' : Number(value).toFixed(digits);
}

/** Form values -> the SweepSpec body that POST /api/runs validates. */
function toSpec(form) {
  const spec = {
    model_id: form.model_id,
    quant: form.quant,
    prompt: form.prompt,
    n_predict: Number(form.n_predict),
    repeats: Number(form.repeats),
    warmup: Number(form.warmup),
    settings: {
      ctx_size: Number(form.ctx_size),
      threads: Number(form.threads),
      cache_type: form.cache_type,
    },
  };
  if (form.sweepParam) {
    const { numeric } = SWEEP_PARAMS[form.sweepParam];
    const values = form.sweepValues
      .split(',')
      .map((v) => v.trim())
      .filter(Boolean)
      .map((v) => (numeric ? Number(v) : v));
    spec.sweep = { param: form.sweepParam, values };
  }
  return spec;
}

export default function RunsPage() {
  const models = useApi('/models');
  const runs = useApi('/runs');

  const [form, setForm] = useState(INITIAL_FORM);
  const [runId, setRunId] = useState(null);
  const [starting, setStarting] = useState(false);
  const [formError, setFormError] = useState(null);

  // One line subscribes to the live stream. The hook closes the EventSource when the
  // run ends, when runId changes, and when the user leaves the page (effect cleanup).
  const live = useEventStream(runId ? `/api/runs/${runId}/events` : null);

  // Stored results for the selected run. The `done` state is part of the key, so the
  // detail is fetched again once the run finishes (and its summaries exist).
  const finished = live.done?.state ?? 'live';
  const detail = useApi(runId ? `/runs/${runId}?view=${finished}` : null);

  // Derived: the selected model's quantizations, for the quant <select>.
  const selectedModel = (models.data ?? []).find((m) => m.id === form.model_id);
  const quants = selectedModel?.variants.map((v) => v.quant) ?? [];

  function handleChange(event) {
    const { name, value } = event.target;
    const next = { ...form, [name]: value };
    // Picking another model resets the quant to that model's first file.
    if (name === 'model_id') {
      const m = (models.data ?? []).find((x) => x.id === value);
      next.quant = m?.variants[0]?.quant ?? '';
    }
    setForm(next);
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setStarting(true);
    setFormError(null);
    try {
      const run = await api.post('/runs', toSpec(form));
      setRunId(run.id);
      runs.reload();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setStarting(false);
    }
  }

  async function handleCancel() {
    try {
      await api.post(`/runs/${runId}/cancel`);
    } catch (err) {
      setFormError(err.message);
    }
  }

  const status = live.status;
  const active = status && ['queued', 'running'].includes(status.state) && !live.done;
  const sweepInfo = SWEEP_PARAMS[form.sweepParam];

  return (
    <>
      <h1>Benchmark runs</h1>
      <p className="page-intro">
        A run measures one model file under one or more configurations. Only one setting
        varies per sweep, so any difference in speed comes from that setting. Every
        configuration gets warm-up runs (shown in grey) and then the timed repeats.
      </p>

      <form className="panel" onSubmit={handleSubmit} aria-labelledby="new-run-title">
        <h2 id="new-run-title">Start a run</h2>
        {formError && (
          <p className="alert" role="alert">
            {formError}
          </p>
        )}
        {models.error && (
          <p className="alert" role="alert">
            Could not load models: {models.error.message}
          </p>
        )}

        <div className="form-grid">
          <div className="field">
            <label htmlFor="run-model">Model</label>
            <select
              id="run-model"
              name="model_id"
              value={form.model_id}
              onChange={handleChange}
              required
            >
              <option value="">Choose…</option>
              {(models.data ?? []).map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} ({m.family})
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="run-quant">Quantization</label>
            <select
              id="run-quant"
              name="quant"
              value={form.quant}
              onChange={handleChange}
              required
              disabled={quants.length === 0}
            >
              {quants.length === 0 && <option value="">Pick a model first</option>}
              {quants.map((q) => (
                <option key={q} value={q}>
                  {q}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="run-prompt">Prompt</label>
            <select
              id="run-prompt"
              name="prompt"
              value={form.prompt}
              onChange={handleChange}
            >
              <option value="short">short</option>
              <option value="long">long</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="run-npredict">Tokens to generate</label>
            <input
              id="run-npredict"
              name="n_predict"
              type="number"
              min="1"
              max="512"
              value={form.n_predict}
              onChange={handleChange}
            />
          </div>
          <div className="field">
            <label htmlFor="run-repeats">Timed repeats</label>
            <input
              id="run-repeats"
              name="repeats"
              type="number"
              min="1"
              max="20"
              value={form.repeats}
              onChange={handleChange}
            />
          </div>
          <div className="field">
            <label htmlFor="run-warmup">Warm-up runs</label>
            <input
              id="run-warmup"
              name="warmup"
              type="number"
              min="0"
              max="3"
              value={form.warmup}
              onChange={handleChange}
            />
          </div>
          <div className="field">
            <label htmlFor="run-ctx">Context size</label>
            <input
              id="run-ctx"
              name="ctx_size"
              type="number"
              min="128"
              max="8192"
              value={form.ctx_size}
              onChange={handleChange}
            />
          </div>
          <div className="field">
            <label htmlFor="run-threads">Threads</label>
            <input
              id="run-threads"
              name="threads"
              type="number"
              min="1"
              max="8"
              value={form.threads}
              onChange={handleChange}
            />
          </div>
          <div className="field">
            <label htmlFor="run-cache">KV-cache type</label>
            <select
              id="run-cache"
              name="cache_type"
              value={form.cache_type}
              onChange={handleChange}
            >
              <option value="f16">f16</option>
              <option value="q8_0">q8_0</option>
              <option value="q4_0">q4_0</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="run-sweep">Vary</label>
            <select
              id="run-sweep"
              name="sweepParam"
              value={form.sweepParam}
              onChange={handleChange}
            >
              {Object.entries(SWEEP_PARAMS).map(([value, { label }]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          {form.sweepParam && (
            <div className="field field--wide">
              <label htmlFor="run-values">Values, separated by commas</label>
              <input
                type="text"
                id="run-values"
                name="sweepValues"
                value={form.sweepValues}
                onChange={handleChange}
                placeholder={sweepInfo.example}
                aria-describedby="run-values-hint"
                required
              />
              <span id="run-values-hint" className="field__hint">
                For example {sweepInfo.example}. Each value becomes one configuration.
              </span>
            </div>
          )}
        </div>

        <div className="form-actions">
          <button type="submit" className="btn" disabled={starting || !form.quant}>
            {starting ? 'Starting…' : 'Start run'}
          </button>
        </div>
      </form>

      {runId && (
        <section className="panel" aria-labelledby="live-title">
          <h2 id="live-title">
            Run <code>{runId.slice(-6)}</code>
          </h2>
          <LiveProgress live={live} />
          {active && (
            <div className="form-actions">
              <button type="button" className="btn btn--danger" onClick={handleCancel}>
                Cancel run
              </button>
            </div>
          )}
          <SampleTable samples={live.samples} />
          <ConfigSummaries run={detail.data?.id === runId ? detail.data : null} />
        </section>
      )}

      <section className="panel" aria-labelledby="history-title">
        <h2 id="history-title">Past runs</h2>
        <RunHistory runs={runs} selectedId={runId} onSelect={setRunId} />
      </section>
    </>
  );
}

function LiveProgress({ live }) {
  const { status, done, error } = live;
  if (!status) {
    return (
      <p className="status-line" role="status">
        Connecting…
      </p>
    );
  }
  const state = done?.state ?? status.state;
  return (
    <div className={styles.progress}>
      <p>
        <span className="state-badge" data-state={state}>
          {state}
        </span>{' '}
        {status.current && !done && (
          <>
            now measuring <code>{status.current}</code>
          </>
        )}
      </p>
      <label htmlFor="run-progress">
        {status.done} / {status.total} configurations
      </label>
      <progress id="run-progress" value={status.done} max={status.total || 1} />
      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

function SampleTable({ samples }) {
  if (samples.length === 0) return null;
  return (
    <div className="table-scroll">
      <table className="data-table">
        <caption className="visually-hidden">Samples as they arrive</caption>
        <thead>
          <tr>
            <th scope="col">Config</th>
            <th scope="col">Repeat</th>
            <th scope="col" className="num">
              TTFT ms
            </th>
            <th scope="col" className="num">
              Prefill tok/s
            </th>
            <th scope="col" className="num">
              Decode tok/s
            </th>
            <th scope="col" className="num">
              Peak RSS MB
            </th>
            <th scope="col" className="num">
              Steal %
            </th>
            <th scope="col">Flags</th>
          </tr>
        </thead>
        <tbody>
          {samples.map((s) => {
            // The runner already flags each sample (stats.sample_flags: steal > 5 %,
            // > 100 major page faults, swap growth > 1 MB), so the UI and the stored
            // summary use the same rule. The row style is derived from it during render.
            const flags = s.metrics.flags ?? [];
            const className = s.warmup
              ? 'is-warmup'
              : flags.length
                ? 'is-flagged'
                : undefined;
            return (
              // config_index + repeat (+ warmup) is unique within a run: a stable key.
              <tr
                key={`${s.config_index}-${s.warmup ? 'w' : 't'}-${s.repeat}`}
                className={className}
              >
                <td>{s.config_index}</td>
                <td>{s.warmup ? `warm-up ${s.repeat}` : s.repeat}</td>
                <td className="num">{fmt(s.metrics.ttft_ms, 0)}</td>
                <td className="num">{fmt(s.metrics.prefill_tok_s)}</td>
                <td className="num">{fmt(s.metrics.decode_tok_s)}</td>
                <td className="num">{fmt(s.metrics.peak_rss_mb, 0)}</td>
                <td className="num">{fmt(s.metrics.steal_pct)}</td>
                <td>{flags.join(', ') || '–'}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function ConfigSummaries({ run }) {
  if (!run || run.results.length === 0) return null;
  return (
    <>
      <h3 className={styles.subhead}>Per-configuration medians (stored)</h3>
      <div className="table-scroll">
        <table className="data-table">
          <caption className="visually-hidden">Median per configuration</caption>
          <thead>
            <tr>
              <th scope="col">Configuration</th>
              <th scope="col" className="num">
                Decode tok/s
              </th>
              <th scope="col" className="num">
                Prefill tok/s
              </th>
              <th scope="col" className="num">
                TTFT ms (p95)
              </th>
              <th scope="col" className="num">
                $ / 1M tokens
              </th>
              <th scope="col">Flagged</th>
            </tr>
          </thead>
          <tbody>
            {run.results.map((r) => {
              const m = r.summary.metrics;
              return (
                <tr
                  key={r.config_index}
                  className={r.summary.flagged ? 'is-flagged' : undefined}
                >
                  <td>
                    <code>{r.label}</code>
                  </td>
                  <td className="num">{fmt(m.decode_tok_s?.median)}</td>
                  <td className="num">{fmt(m.prefill_tok_s?.median)}</td>
                  <td className="num">
                    {fmt(m.ttft_ms?.median, 0)} ({fmt(m.ttft_ms?.p95, 0)})
                  </td>
                  <td className="num">{fmt(r.summary.cost?.usd_per_1m_tokens, 4)}</td>
                  <td>{r.summary.flagged ? 'yes' : 'no'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

function RunHistory({ runs, selectedId, onSelect }) {
  if (runs.error) {
    return (
      <p className="alert" role="alert">
        Could not load runs: {runs.error.message}
      </p>
    );
  }
  if (!runs.data) return <p className="status-line">Loading runs…</p>;
  if (runs.data.length === 0) return <p className="muted">No runs yet.</p>;
  return (
    <div className="table-scroll">
      <table className="data-table">
        <caption className="visually-hidden">Past runs, newest first</caption>
        <thead>
          <tr>
            <th scope="col">Started</th>
            <th scope="col">Model</th>
            <th scope="col">State</th>
            <th scope="col" className="num">
              Configs
            </th>
            <th scope="col">
              <span className="visually-hidden">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {runs.data.map((run) => (
            <tr
              key={run.id}
              className={run.id === selectedId ? 'is-selected' : undefined}
            >
              <td>{formatTime(run.created_at)}</td>
              <td>{run.model_id}</td>
              <td>
                <span className="state-badge" data-state={run.state}>
                  {run.state}
                </span>
              </td>
              <td className="num">
                {run.done} / {run.total}
              </td>
              <td>
                <button
                  type="button"
                  className="btn btn--ghost btn--small"
                  onClick={() => onSelect(run.id)}
                >
                  View
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
