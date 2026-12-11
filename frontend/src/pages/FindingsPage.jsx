/**
 * Findings: predict-then-measure, one section per experiment.
 *
 * The written half (predictions, explanations, "what I learned") lives in
 * src/data/findings.js. The measured half is fetched live:
 *   /models                         tokenizer.bytes_per_token          (Experiment 1)
 *   /results/summary                decode tok/s per configuration     (Experiment 4)
 *   /runs/{id}                      summary.load.model_info.kv_cache_mib for the
 *                                   ctx_size and cache_type sweeps     (Experiment 2)
 *   /reference/llama-bench?hardware=ec2   pp512 / tg128 baseline       (Experiment 3)
 */
import { useEffect, useMemo, useState } from 'react';
import { api } from '../api/client.js';
import { exp1, exp2, exp2q8, exp3, exp4 } from '../data/findings.js';
import { useApi } from '../hooks/useApi.js';
import styles from './FindingsPage.module.scss';

const CTX_SIZES = [512, 2048, 8192];
const THREAD_MODELS = ['smollm2-135m', 'smollm2-360m', 'lfm2.5-350m', 'mamba-370m'];

function fmt(value, digits = 1) {
  return value == null ? '—' : Number(value).toFixed(digits);
}

// Predicted vs measured: a check mark within 10%, otherwise the signed % difference.
function Verdict({ predicted, measured }) {
  if (predicted == null || measured == null) return <span className="muted">—</span>;
  if (predicted === 0) {
    return measured === 0 ? (
      <span className={styles.good}>✓ exact</span>
    ) : (
      <span className={styles.off}>expected 0</span>
    );
  }
  const pct = ((measured - predicted) / predicted) * 100;
  if (Math.abs(pct) <= 10) {
    return (
      <span className={styles.good}>
        ✓ {Math.abs(pct) < 0.5 ? 'exact' : `${pct.toFixed(0)}%`}
      </span>
    );
  }
  return (
    <span className={styles.off}>
      {pct > 0 ? '+' : ''}
      {pct.toFixed(0)}%
    </span>
  );
}

function Written({ text, empty }) {
  return text ? <p className={styles.quote}>{text}</p> : <p className="muted">{empty}</p>;
}

function Learned({ text }) {
  return (
    <div className={styles.learned}>
      <h3>What I learned</h3>
      <Written text={text} empty="To be written." />
    </div>
  );
}

// The ctx_size and cache_type sweeps keep kv_cache_mib inside each run's results, so fetch
// those runs (only those) in parallel. Same effect + abort + ignore pattern as useApi.
function useRunDetails(runIds) {
  const key = runIds.join(',');
  const [result, setResult] = useState({ key: null, runs: [], error: null });

  useEffect(() => {
    if (!key) return undefined;
    const controller = new AbortController();
    let ignore = false;
    Promise.all(
      key.split(',').map((id) => api.get(`/runs/${id}`, { signal: controller.signal })),
    )
      .then((runs) => {
        if (!ignore) setResult({ key, runs, error: null });
      })
      .catch((error) => {
        if (!ignore && error.name !== 'AbortError') setResult({ key, runs: [], error });
      });
    return () => {
      ignore = true;
      controller.abort();
    };
  }, [key]);

  return {
    runs: result.key === key ? result.runs : [],
    error: result.error,
    loading: !!key && result.key !== key,
  };
}

// All per-configuration results of the fetched runs, flattened with the memory numbers.
function memoryRows(runs) {
  return runs.flatMap((run) =>
    run.results.map((r) => ({
      modelId: run.model_id,
      label: r.label,
      server: r.config.server,
      // Pure SSMs have no KV cache, so llama.cpp doesn't report one: that's a real 0.
      kvMib: r.summary.load?.model_info?.kv_cache_mib ?? 0,
      recurrentMib: r.summary.load?.model_info?.recurrent_state_mib ?? null,
      peakRssMb: r.summary.metrics.peak_rss_mb?.median ?? null,
    })),
  );
}

export default function FindingsPage() {
  const models = useApi('/models');
  const summary = useApi('/results/summary');
  const bench = useApi('/reference/llama-bench?hardware=ec2');

  const summaryRows = useMemo(() => summary.data ?? [], [summary.data]);
  const memoryRunIds = useMemo(
    () =>
      [
        ...new Set(
          summaryRows
            .filter(
              (r) => r.label.startsWith('ctx_size=') || r.label.startsWith('cache_type='),
            )
            .map((r) => r.run_id),
        ),
      ].sort(),
    [summaryRows],
  );
  const details = useRunDetails(memoryRunIds);
  const memory = useMemo(() => memoryRows(details.runs), [details.runs]);

  const error = models.error ?? summary.error ?? bench.error ?? details.error;

  return (
    <>
      <h1>Findings</h1>
      <p className="page-intro">
        Each experiment: the question, what's going on inside the model, what I predicted
        before measuring, and what the EC2 instance actually measured. Predicted vs
        measured is marked ✓ when within 10%.
      </p>

      {error && (
        <p className="alert" role="alert">
          Couldn't load measurements: {error.message}
        </p>
      )}

      <Experiment1 models={models.data} loading={models.loading && !models.data} />
      <Experiment2
        memory={memory}
        loading={details.loading || (summary.loading && !summary.data)}
      />
      <Experiment3 bench={bench.data} loading={bench.loading && !bench.data} />
      <Experiment4 rows={summaryRows} loading={summary.loading && !summary.data} />
    </>
  );
}

function Section({ id, title, question, mechanism, children }) {
  return (
    <section className="panel" aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      <p className={styles.question}>{question}</p>
      <p className={styles.mechanism}>{mechanism}</p>
      {children}
    </section>
  );
}

function SideBySide({ prediction, pendingLabel = 'Prediction pending.', children }) {
  return (
    <div className={styles.compare}>
      <div className={styles.card}>
        <h3>Prediction</h3>
        <Written text={prediction} empty={pendingLabel} />
      </div>
      <div className={styles.card}>
        <h3>Measured</h3>
        {children}
      </div>
    </div>
  );
}

function MeasuredRank({ span: [first, last], predicted }) {
  const hit = predicted >= first && predicted <= last;
  return (
    <>
      {first === last ? first : `${first}–${last} (tie)`}{' '}
      {hit ? (
        <span className={styles.good}>✓</span>
      ) : (
        <span className={styles.off}>✗</span>
      )}
    </>
  );
}

function Experiment1({ models, loading }) {
  const byId = new Map((models ?? []).map((m) => [m.id, m]));
  const measured = exp1.rows.map((row) => ({
    ...row,
    bpt: byId.get(row.modelId)?.tokenizer?.bytes_per_token ?? null,
  }));
  // Derived: measured rank. Values within 0.01 bytes/token count as a tie (they print the
  // same), so a tie spans several ranks and a prediction anywhere in that span counts.
  const values = measured.map((r) => r.bpt).filter((v) => v != null);
  const allMeasured = values.length === measured.length;
  const rankSpan = (bpt) => {
    const first = 1 + values.filter((v) => v > bpt + 0.005).length;
    const tied = values.filter((v) => Math.abs(v - bpt) <= 0.005).length;
    return [first, first + tied - 1];
  };

  return (
    <Section
      id="exp1"
      title="1. How much text is a token?"
      question="Does a bigger vocabulary mean each token covers more text (bytes per token)?"
      mechanism="A tokenizer chops text into pieces from a fixed list (the vocabulary), built by repeatedly gluing together the most common pairs of characters. A longer list has room for longer pieces, so the same text takes fewer tokens. The catch: to pick each next token, the model scores every entry in the list, so a big vocabulary makes every step more expensive."
    >
      <SideBySide prediction={exp1.prediction}>
        {loading ? (
          <p className="status-line">Loading…</p>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <caption className={styles.caption}>
                Bytes per token on the reference text
              </caption>
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col" className="num">
                    n_vocab
                  </th>
                  <th scope="col" className="num">
                    Predicted rank
                  </th>
                  <th scope="col" className="num">
                    Bytes/token
                  </th>
                  <th scope="col" className="num">
                    Measured rank
                  </th>
                </tr>
              </thead>
              <tbody>
                {measured.map((r) => (
                  <tr key={r.modelId}>
                    <th scope="row">{r.name}</th>
                    <td className="num">{r.nVocab.toLocaleString()}</td>
                    <td className="num">{r.predictedRank}</td>
                    <td className="num">
                      {r.bpt == null ? 'not measured yet' : fmt(r.bpt, 2)}
                    </td>
                    <td className="num">
                      {allMeasured ? (
                        <MeasuredRank
                          span={rankSpan(r.bpt)}
                          predicted={r.predictedRank}
                        />
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SideBySide>
      <p className={styles.note}>
        <strong>Cost side (follow-up 2):</strong> {exp1.outputLayer}
      </p>
      <Learned text={exp1.learned} />
    </Section>
  );
}

function Experiment2({ memory, loading }) {
  const kvAt = (modelId, ctx) =>
    memory.find((m) => m.modelId === modelId && m.label === `ctx_size=${ctx}`) ?? null;
  const cacheAt = (modelId, type) =>
    memory.find((m) => m.modelId === modelId && m.label === `cache_type=${type}`) ?? null;
  const cacheModels = [
    ...new Set(
      memory.filter((m) => m.label.startsWith('cache_type=')).map((m) => m.modelId),
    ),
  ].sort();

  return (
    <Section
      id="exp2"
      title="2. What does context length cost in memory?"
      question="How much memory does each model's KV cache take as the context grows?"
      mechanism="Attention layers keep two short notes (a key and a value) for every earlier token, so they don't have to re-read the whole conversation at each step. That store is the KV cache, and it grows in a straight line with context length. Grouped-query attention shares notes between heads, hybrids only keep notes in their few attention layers, and Mamba keeps a fixed-size running summary instead."
    >
      <SideBySide prediction={exp2.prediction}>
        {loading ? (
          <p className="status-line">Loading…</p>
        ) : memory.length === 0 ? (
          <p className="muted">No context-length sweep has been run yet.</p>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <caption className={styles.caption}>
                KV cache in MiB: predicted / measured
              </caption>
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col">Attention layers</th>
                  {CTX_SIZES.map((ctx) => (
                    <th key={ctx} scope="col" className="num">
                      ctx {ctx}
                    </th>
                  ))}
                  <th scope="col" className="num">
                    Peak RSS at 8192
                  </th>
                </tr>
              </thead>
              <tbody>
                {exp2.rows.map((row) => (
                  <tr key={row.modelId}>
                    <th scope="row">{row.name}</th>
                    <td>{row.layers}</td>
                    {CTX_SIZES.map((ctx) => {
                      const m = kvAt(row.modelId, ctx);
                      return (
                        <td key={ctx} className="num">
                          {row.predicted[ctx]} / {m ? fmt(m.kvMib, 2) : '—'}{' '}
                          <Verdict
                            predicted={row.predicted[ctx]}
                            measured={m?.kvMib ?? null}
                          />
                        </td>
                      );
                    })}
                    <td className="num">
                      {kvAt(row.modelId, 8192)?.peakRssMb == null
                        ? '—'
                        : `${fmt(kvAt(row.modelId, 8192).peakRssMb, 0)} MB`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SideBySide>
      <p className={styles.note}>
        <strong>Why hybrids suit small devices (follow-up 3):</strong> {exp2.hybridAnswer}
      </p>
      <Learned text={exp2.learned} />

      <h3 className={styles.subhead}>
        Follow-up: a q8_0 KV cache instead of f16 (ctx 2048)
      </h3>
      <SideBySide prediction={exp2q8.prediction}>
        {loading ? (
          <p className="status-line">Loading…</p>
        ) : cacheModels.length === 0 ? (
          <p className="muted">No KV-cache sweep has been run yet.</p>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <caption className={styles.caption}>KV cache in MiB by cache type</caption>
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col" className="num">
                    f16
                  </th>
                  <th scope="col" className="num">
                    q8_0
                  </th>
                  <th scope="col" className="num">
                    q8_0 ÷ f16
                  </th>
                </tr>
              </thead>
              <tbody>
                {cacheModels.map((modelId) => {
                  const f16 = cacheAt(modelId, 'f16')?.kvMib ?? null;
                  const q8 = cacheAt(modelId, 'q8_0')?.kvMib ?? null;
                  return (
                    <tr key={modelId}>
                      <th scope="row">{modelId}</th>
                      <td className="num">{fmt(f16, 2)}</td>
                      <td className="num">{fmt(q8, 2)}</td>
                      <td className="num">
                        {f16 && q8 != null ? fmt(q8 / f16, 3) : '—'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </SideBySide>
      <Learned text={exp2q8.learned} />
    </Section>
  );
}

function Experiment3({ bench, loading }) {
  const tok = (modelId, quant, test) =>
    bench?.find((r) => r.model_id === modelId && r.quant === quant && r.test === test)
      ?.tok_s ?? null;
  const ratio = (a, b) => (a != null && b ? `${(a / b).toFixed(2)}×` : '—');

  const evidence = {
    '3a': [
      ['SmolLM2-135M decode, Q8_0', fmt(tok('smollm2-135m', 'Q8_0', 'tg128'))],
      ['SmolLM2-135M decode, Q4_K_M', fmt(tok('smollm2-135m', 'Q4_K_M', 'tg128'))],
    ],
    '3b': [
      ['LFM2.5-350M decode (Q4_K_M)', fmt(tok('lfm2.5-350m', 'Q4_K_M', 'tg128'))],
      ['SmolLM2-360M decode (Q4_K_M)', fmt(tok('smollm2-360m', 'Q4_K_M', 'tg128'))],
      [
        'Granite-4.0-H-350M decode (Q4_K_M)',
        fmt(tok('granite-4.0-h-350m', 'Q4_K_M', 'tg128')),
      ],
      [
        'LFM2.5 ÷ SmolLM2-360M',
        ratio(
          tok('lfm2.5-350m', 'Q4_K_M', 'tg128'),
          tok('smollm2-360m', 'Q4_K_M', 'tg128'),
        ),
      ],
    ],
    '3c': [
      ['Mamba-370M prefill (pp512)', fmt(tok('mamba-370m', 'Q4_K_M', 'pp512'))],
      ['SmolLM2-360M prefill (pp512)', fmt(tok('smollm2-360m', 'Q4_K_M', 'pp512'))],
      ['Mamba-370M decode (tg128)', fmt(tok('mamba-370m', 'Q4_K_M', 'tg128'))],
      ['SmolLM2-360M decode (tg128)', fmt(tok('smollm2-360m', 'Q4_K_M', 'tg128'))],
    ],
  };

  return (
    <Section
      id="exp3"
      title="3. Explain the baseline"
      question="Three surprising results from llama-bench on EC2. What explains each one?"
      mechanism="Reading the prompt (prefill) processes all tokens at once and is limited by arithmetic. Writing the answer (decode) produces one token per step, and every step reads all the weights, so it is usually limited by memory speed. Quantization shrinks the weights (less to read) but each weight has to be unpacked before use (more arithmetic). Whichever is the bottleneck sets the speed."
    >
      {exp3.map((obs) => (
        <div key={obs.id} className={styles.observation}>
          <h3>
            {obs.id}. {obs.title}
          </h3>
          <SideBySide prediction={obs.explanation} pendingLabel="Explanation pending.">
            {loading ? (
              <p className="status-line">Loading…</p>
            ) : (
              <dl className={styles.facts}>
                {evidence[obs.id].map(([label, value]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>
                      {value.endsWith('×') || value === '—' ? value : `${value} tok/s`}
                    </dd>
                  </div>
                ))}
              </dl>
            )}
          </SideBySide>
          <Learned text={obs.learned} />
        </div>
      ))}
    </Section>
  );
}

function Experiment4({ rows, loading }) {
  const decode = (modelId, threads) => {
    const matches = rows.filter(
      (r) => r.model_id === modelId && r.label === `threads=${threads}`,
    );
    return matches.length ? matches[0].decode_tok_s : null;
  };
  const measured = THREAD_MODELS.map((modelId) => ({
    modelId,
    one: decode(modelId, 1),
    two: decode(modelId, 2),
  }));
  const anyData = measured.some((m) => m.one != null || m.two != null);

  return (
    <Section
      id="exp4"
      title="4. Does a second thread double the speed?"
      question="Decode speed with 1 thread vs 2 threads on the t3.micro."
      mechanism="The instance's two vCPUs are two hyper-threads sharing one physical core: like two cooks sharing one stove and one fridge. A second cook helps when the first is waiting, but not when both need the same stove. Decode mostly waits on memory, which both threads share."
    >
      <SideBySide prediction={exp4.prediction}>
        {loading ? (
          <p className="status-line">Loading…</p>
        ) : !anyData ? (
          <p className="muted">No threads sweep has been run yet.</p>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <caption className={styles.caption}>Decode tok/s (median)</caption>
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col" className="num">
                    1 thread
                  </th>
                  <th scope="col" className="num">
                    2 threads
                  </th>
                  <th scope="col" className="num">
                    Speedup
                  </th>
                </tr>
              </thead>
              <tbody>
                {measured.map((m) => (
                  <tr key={m.modelId}>
                    <th scope="row">{m.modelId}</th>
                    <td className="num">{fmt(m.one)}</td>
                    <td className="num">{fmt(m.two)}</td>
                    <td className="num">
                      {m.one && m.two != null ? `${(m.two / m.one).toFixed(2)}×` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SideBySide>
      <Learned text={exp4.learned} />
    </Section>
  );
}
