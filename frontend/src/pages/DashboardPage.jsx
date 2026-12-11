/*
 * DashboardPage (exercise F3): charts over GET /api/results/summary (backend R6) plus
 * the reference data the project collected with llama.cpp's own tools.
 *
 * The pattern on this page: fetch rows -> reshape them with a plain function during
 * render (derived state) -> hand the reshaped rows to Recharts. Every chart sits in a
 * <figure> with a caption and a table of the same numbers, because a chart is just an
 * image to a screen reader.
 */
import { useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useApi } from '../hooks/useApi.js';
import styles from './DashboardPage.module.scss';

const FAMILIES = ['MHA', 'GQA', 'SSM', 'Hybrid'];
const QUANT_ORDER = ['F16', 'Q8_0', 'Q4_K_M', 'Q4_0', 'QAD-Q4_0'];

// One colour per architecture family, so every chart groups results the same way.
const FAMILY_COLOR = {
  MHA: 'var(--color-family-mha)',
  GQA: 'var(--color-family-gqa)',
  SSM: 'var(--color-family-ssm)',
  Hybrid: 'var(--color-family-hybrid)',
};
// Models of the same family share a colour and differ by line dash / bar opacity.
const DASHES = ['', '6 3', '2 3'];
const OPACITY = [1, 0.6, 0.35];

// The settings a sweep can change (the part of each row's label before "=").
const SETTINGS = [
  { param: 'ctx_size', name: 'Context length', numeric: true },
  { param: 'threads', name: 'Threads', numeric: true },
  { param: 'cache_type', name: 'KV cache type', order: ['f16', 'q8_0'] },
  { param: 'quant', name: 'Quantization', order: QUANT_ORDER },
  { param: 'prompt', name: 'Prompt length', order: ['short', 'long'] },
];
const METRICS = [
  { key: 'peak_rss_mb', name: 'Peak RAM', unit: ' MB' },
  { key: 'decode_tok_s', name: 'Decode speed', unit: ' t/s' },
  { key: 'prefill_tok_s', name: 'Prefill speed', unit: ' t/s' },
  { key: 'ttft_ms', name: 'Time to first token', unit: ' ms' },
  { key: 'text_bytes_s', name: 'Text rate', unit: ' B/s' },
];
const SETTING_HINTS = {
  ctx_size:
    'Attention models reserve a KV cache that grows with the context; Mamba keeps a fixed-size state, so its line should stay flat (Experiment 2).',
  threads:
    'Two vCPUs on a t3.micro are two hyper-threads of one core, so the second thread helps less than 2× (Experiment 4).',
  cache_type:
    'A q8_0 KV cache stores each number in about 1 byte instead of 2: less memory, at some cost in precision.',
  quant:
    'Smaller weights mean less to read per token, but more unpacking work (Experiment 3a).',
  prompt: 'A longer prompt means more prefill work before the first token appears.',
};
const SERIES = [
  'var(--color-series-1)',
  'var(--color-series-2)',
  'var(--color-series-3)',
  'var(--color-series-4)',
];

// ----- reshaping helpers (plain functions, easy to test and to reason about) -------

const median = (xs) => {
  const s = xs.filter((x) => x != null).sort((a, b) => a - b);
  if (s.length === 0) return null;
  const mid = Math.floor(s.length / 2);
  return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
};

const round = (x, digits = 1) => (x == null ? null : Number(x.toFixed(digits)));

/** Group rows by a key function, keeping first-seen order. */
function groupBy(rows, keyFn) {
  const groups = new Map();
  for (const row of rows) {
    const key = keyFn(row);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(row);
  }
  return groups;
}

/**
 * One object per model, one key per quant: what a grouped BarChart wants.
 *   [{ model: 'smollm2-135m', Q8_0: 58.4, Q4_K_M: 53.6 }, ...]
 * A model/quant measured several times (several runs or sweep values) gets the
 * median of its configurations' medians.
 */
function byModelAndQuant(rows, metric) {
  const quants = new Set();
  const data = [];
  for (const [model, modelRows] of groupBy(rows, (r) => r.model_id)) {
    const point = { model, family: modelRows[0].family };
    for (const [quant, qRows] of groupBy(modelRows, (r) => r.quant)) {
      quants.add(quant);
      point[quant] = round(median(qRows.map((r) => r[metric])), 2);
    }
    data.push(point);
  }
  const ordered = [...quants].sort(
    (a, b) => (QUANT_ORDER.indexOf(a) + 1 || 99) - (QUANT_ORDER.indexOf(b) + 1 || 99),
  );
  return { data, quants: ordered };
}

/** Median of one metric per model, keeping the model's family (for colouring). */
function perModel(rows, metric) {
  return [...groupBy(rows, (r) => r.model_id)].map(([model, group]) => ({
    model,
    family: group[0].family,
    [metric]: round(median(group.map((r) => r[metric])), 1),
  }));
}

/** Median of each metric per architecture family: the "by architecture" view. */
function perFamily(rows, metrics) {
  return FAMILIES.map((family) => {
    const group = rows.filter((r) => r.family === family);
    if (group.length === 0) return null;
    const point = { family };
    for (const m of metrics) point[m] = round(median(group.map((r) => r[m])), 1);
    return point;
  }).filter(Boolean);
}

/**
 * Rows from one kind of sweep, reshaped for "metric vs. setting value":
 *   [{ value: '512', 'smollm2-135m': 160.2, 'mamba-130m': 180.0 }, ...]
 * plus the models present (with their families, for colours).
 */
function bySetting(rows, setting, metric) {
  const prefix = `${setting.param}=`;
  const swept = rows.filter((r) => r.label.startsWith(prefix));
  const models = [...groupBy(swept, (r) => r.model_id)].map(([id, g]) => ({
    id,
    family: g[0].family,
  }));
  const data = [...groupBy(swept, (r) => r.label.slice(prefix.length))].map(
    ([value, group]) => {
      const point = { value };
      for (const [model, mRows] of groupBy(group, (r) => r.model_id)) {
        point[model] = round(median(mRows.map((r) => r[metric])), 1);
      }
      return point;
    },
  );
  const rank = (v) =>
    setting.numeric ? Number(v) : (setting.order.indexOf(v) + 1 || 99) * 1;
  data.sort((a, b) => rank(a.value) - rank(b.value));
  return { data, models };
}

/** Colour, dash and opacity for each model: family colour, varied within a family. */
function modelStyles(models) {
  const seen = {};
  return models.map((m) => {
    const i = (seen[m.family] = (seen[m.family] ?? -1) + 1);
    return {
      ...m,
      color: FAMILY_COLOR[m.family] ?? SERIES[0],
      dash: DASHES[i % DASHES.length],
      opacity: OPACITY[i % OPACITY.length],
    };
  });
}

/** One object per model/quant with several metrics side by side. */
function perFile(rows, metrics) {
  const out = [];
  for (const [key, group] of groupBy(rows, (r) => `${r.model_id}/${r.quant}`)) {
    const point = { file: key };
    for (const m of metrics) point[m] = round(median(group.map((r) => r[m])), 4);
    out.push(point);
  }
  return out;
}

export default function DashboardPage() {
  const [family, setFamily] = useState('');
  const [hideFlagged, setHideFlagged] = useState(false);

  // The filters become query parameters; changing one changes the path, and useApi
  // refetches. The backend does the filtering (R6's $match stages).
  const params = new URLSearchParams();
  if (family) params.set('family', family);
  if (hideFlagged) params.set('exclude_flagged', 'true');
  const query = params.toString();
  const summary = useApi(`/results/summary${query ? `?${query}` : ''}`);

  const rows = summary.data ?? [];

  return (
    <>
      <h1>Dashboard</h1>
      <p className="page-intro">
        Medians from your benchmark runs on the EC2 t3.micro, one row per measured
        configuration. Costs are imputed from the instance price ($0.0104/h) divided by
        throughput.
      </p>

      <div className={`panel ${styles.filters}`}>
        <div className="field">
          <label htmlFor="dash-family">Architecture family</label>
          <select
            id="dash-family"
            value={family}
            onChange={(e) => setFamily(e.target.value)}
          >
            <option value="">All families</option>
            {FAMILIES.map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>
        </div>
        <div className="field field--check">
          <input
            id="dash-flagged"
            type="checkbox"
            checked={hideFlagged}
            onChange={(e) => setHideFlagged(e.target.checked)}
          />
          <label htmlFor="dash-flagged">Hide throttled / paging / swapping runs</label>
        </div>
        <p className="muted" aria-live="polite">
          {summary.loading
            ? 'Loading…'
            : `${rows.length} configuration${rows.length === 1 ? '' : 's'}`}
        </p>
      </div>

      {summary.error && (
        <p className="alert" role="alert">
          Could not load results: {summary.error.message}
        </p>
      )}

      {!summary.error && summary.data && rows.length === 0 && (
        <p className="panel">
          No measured configurations
          {family || hideFlagged ? ' match these filters' : ' yet'}. Start a run on the
          Runs page.
        </p>
      )}

      {rows.length > 0 && <RunCharts rows={rows} />}

      <ReferenceCharts rows={rows} />
    </>
  );
}

// ----- charts from your runs ---------------------------------------------------------

function RunCharts({ rows }) {
  // Derived during render from the fetched rows: nothing extra in state.
  const decode = byModelAndQuant(rows, 'decode_tok_s');
  const latency = perFile(rows, ['ttft_ms', 'ttft_ms_p95']);
  const textRate = perFile(rows, ['decode_tok_s', 'text_bytes_s']);
  const cost = perFile(rows, ['usd_per_1m_tokens', 'usd_per_1m_bytes']);
  const prefill = perModel(rows, 'prefill_tok_s');
  const families = perFamily(rows, ['decode_tok_s', 'prefill_tok_s', 'text_bytes_s']);

  return (
    <div className={styles.grid}>
      <ChartFigure
        title="By architecture"
        caption="Median over every configuration measured for each family. A family's models differ in size, so read this as a summary and check the per-model charts."
        table={{
          rows: families,
          rowKey: 'family',
          columns: ['decode_tok_s', 'prefill_tok_s', 'text_bytes_s'],
        }}
      >
        <BarChart data={families}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="family" />
          <YAxis unit=" /s" />
          <Tooltip />
          <Legend />
          <Bar dataKey="decode_tok_s" name="decode tok/s" fill={SERIES[0]} />
          <Bar dataKey="prefill_tok_s" name="prefill tok/s" fill={SERIES[1]} />
          <Bar dataKey="text_bytes_s" name="text bytes/s" fill={SERIES[2]} />
        </BarChart>
      </ChartFigure>

      <ChartFigure
        title="Prefill speed by model"
        caption="Median prompt tokens processed per second, coloured by architecture family. Prefill handles the whole prompt at once, so it runs much faster than decode."
        table={{ rows: prefill, rowKey: 'model', columns: ['family', 'prefill_tok_s'] }}
        legend={<FamilyLegend />}
      >
        <BarChart data={prefill}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis
            dataKey="model"
            tick={{ fontSize: 11 }}
            interval={0}
            angle={-20}
            dy={8}
          />
          <YAxis unit=" t/s" />
          <Tooltip />
          <Bar dataKey="prefill_tok_s" name="prefill tok/s">
            {prefill.map((p) => (
              <Cell key={p.model} fill={FAMILY_COLOR[p.family] ?? SERIES[0]} />
            ))}
          </Bar>
        </BarChart>
      </ChartFigure>

      <SettingExplorer rows={rows} />
      <ChartFigure
        title="Decode speed by model and quantization"
        caption="Median tokens per second while generating. Higher is better."
        table={{ rows: decode.data, rowKey: 'model', columns: decode.quants }}
      >
        <BarChart data={decode.data}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis
            dataKey="model"
            tick={{ fontSize: 11 }}
            interval={0}
            angle={-20}
            dy={8}
          />
          <YAxis unit=" t/s" />
          <Tooltip />
          <Legend />
          {decode.quants.map((q, i) => (
            <Bar key={q} dataKey={q} fill={SERIES[i % SERIES.length]} />
          ))}
        </BarChart>
      </ChartFigure>

      <ChartFigure
        title="Time to first token"
        caption="Median and 95th-percentile TTFT per model file. Lower is better; the gap between them is the latency tail."
        table={{ rows: latency, rowKey: 'file', columns: ['ttft_ms', 'ttft_ms_p95'] }}
      >
        <BarChart data={latency}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis
            dataKey="file"
            tick={{ fontSize: 10 }}
            interval={0}
            angle={-20}
            dy={10}
          />
          <YAxis unit=" ms" />
          <Tooltip />
          <Legend />
          <Bar dataKey="ttft_ms" name="median" fill={SERIES[0]} />
          <Bar dataKey="ttft_ms_p95" name="p95" fill={SERIES[1]} />
        </BarChart>
      </ChartFigure>

      <ChartFigure
        title="Tokens per second vs. text per second"
        caption="Tokens differ between tokenizers, bytes don't. A model with a bigger vocabulary can lose on tok/s and still win on bytes/s."
        table={{
          rows: textRate,
          rowKey: 'file',
          columns: ['decode_tok_s', 'text_bytes_s'],
        }}
      >
        <BarChart data={textRate}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis
            dataKey="file"
            tick={{ fontSize: 10 }}
            interval={0}
            angle={-20}
            dy={10}
          />
          <YAxis yAxisId="tok" unit=" t/s" />
          <YAxis yAxisId="bytes" orientation="right" unit=" B/s" />
          <Tooltip />
          <Legend />
          <Bar yAxisId="tok" dataKey="decode_tok_s" name="tokens/s" fill={SERIES[0]} />
          <Bar yAxisId="bytes" dataKey="text_bytes_s" name="bytes/s" fill={SERIES[2]} />
        </BarChart>
      </ChartFigure>

      <ChartFigure
        title="Imputed cost"
        caption="Dollars per million generated tokens and per million bytes of text, from the t3.micro hourly price. Lower is better."
        table={{
          rows: cost,
          rowKey: 'file',
          columns: ['usd_per_1m_tokens', 'usd_per_1m_bytes'],
        }}
      >
        <BarChart data={cost}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis
            dataKey="file"
            tick={{ fontSize: 10 }}
            interval={0}
            angle={-20}
            dy={10}
          />
          <YAxis unit=" $" />
          <Tooltip />
          <Legend />
          <Bar dataKey="usd_per_1m_tokens" name="$ / 1M tokens" fill={SERIES[3]} />
          <Bar dataKey="usd_per_1m_bytes" name="$ / 1M bytes" fill={SERIES[1]} />
        </BarChart>
      </ChartFigure>
    </div>
  );
}

// ----- one setting at a time --------------------------------------------------------

/**
 * Each sweep changed ONE setting and kept everything else at the defaults, so plotting
 * a metric against that setting's values shows the setting's effect alone. The two
 * selects are controlled inputs; the chart is derived from them during render.
 */
function SettingExplorer({ rows }) {
  const [param, setParam] = useState('ctx_size');
  const [metricKey, setMetricKey] = useState('peak_rss_mb');
  const setting = SETTINGS.find((s) => s.param === param);
  const metric = METRICS.find((m) => m.key === metricKey);
  const { data, models } = bySetting(rows, setting, metricKey);
  const styled = modelStyles(models);

  const controls = (
    <div className={styles.controls}>
      <div className="field">
        <label htmlFor="setting-param">Setting</label>
        <select
          id="setting-param"
          value={param}
          onChange={(e) => setParam(e.target.value)}
        >
          {SETTINGS.map((s) => (
            <option key={s.param} value={s.param}>
              {s.name}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor="setting-metric">Metric</label>
        <select
          id="setting-metric"
          value={metricKey}
          onChange={(e) => setMetricKey(e.target.value)}
        >
          {METRICS.map((m) => (
            <option key={m.key} value={m.key}>
              {m.name}
            </option>
          ))}
        </select>
      </div>
    </div>
  );

  // Numeric settings (context, threads) read naturally as lines; categories as bars.
  const chart = setting.numeric ? (
    <LineChart data={data}>
      <CartesianGrid strokeDasharray="3 3" />
      <XAxis dataKey="value" />
      <YAxis unit={metric.unit} />
      <Tooltip />
      <Legend />
      {styled.map((m) => (
        <Line
          key={m.id}
          dataKey={m.id}
          stroke={m.color}
          strokeDasharray={m.dash}
          strokeWidth={2}
          connectNulls
        />
      ))}
    </LineChart>
  ) : (
    <BarChart data={data}>
      <CartesianGrid strokeDasharray="3 3" />
      <XAxis dataKey="value" />
      <YAxis unit={metric.unit} />
      <Tooltip />
      <Legend />
      {styled.map((m) => (
        <Bar key={m.id} dataKey={m.id} fill={m.color} fillOpacity={m.opacity} />
      ))}
    </BarChart>
  );

  return (
    <ChartFigure
      wide
      title={`${metric.name} vs. ${setting.name.toLowerCase()}`}
      caption={`One line or bar group per model, coloured by architecture family. ${SETTING_HINTS[param]}`}
      table={{ rows: data, rowKey: 'value', columns: models.map((m) => m.id) }}
      controls={controls}
      empty={data.length === 0 ? 'No runs swept this setting yet.' : null}
    >
      {chart}
    </ChartFigure>
  );
}

/** Colour key for charts coloured by family. */
function FamilyLegend() {
  return (
    <ul className={styles.familyLegend} aria-label="Architecture families">
      {FAMILIES.map((f) => (
        <li key={f}>
          <span className={styles.swatch} style={{ background: FAMILY_COLOR[f] }} />
          {f}
        </li>
      ))}
    </ul>
  );
}

// ----- charts from the reference data (llama-perplexity, llama-bench) ---------------

function ReferenceCharts({ rows }) {
  const perplexity = useApi('/reference/perplexity');
  const ec2 = useApi('/reference/llama-bench?hardware=ec2');
  const gpu = useApi('/reference/llama-bench?hardware=laptop-gpu');

  // Quality vs. speed. LFM2.5's perplexity numbers are marked suspect (see
  // results/perplexity/README.md), so they're left out rather than plotted as if real.
  const pplRows = (perplexity.data ?? []).filter(
    (r) => !r.suspect && r.decode_tok_s != null && r.model_id,
  );
  const pplSeries = [...groupBy(pplRows, (r) => r.model_id)];

  // Same files, two machines: decode speed (tg128) on the EC2 CPU vs. the laptop GPU.
  const decodeOf = (rows) =>
    new Map(
      (rows ?? [])
        .filter((r) => r.test === 'tg128' && r.model_id)
        .map((r) => [`${r.model_id}/${r.quant}`, r.tok_s]),
    );
  const ec2Decode = decodeOf(ec2.data);
  const gpuDecode = decodeOf(gpu.data);
  const hardware = [...ec2Decode.keys()]
    .filter((k) => gpuDecode.has(k))
    .map((k) => ({ file: k, ec2: ec2Decode.get(k), laptop_gpu: gpuDecode.get(k) }));

  // Validation: the runner's decode speed against llama-bench's tg128 for the same file.
  // The quant sweeps use the default settings (ctx 2048, 2 threads, f16 cache, short
  // prompt, 128 tokens), the closest match to llama-bench's own test.
  const runnerDecode = new Map(
    [
      ...groupBy(
        rows.filter((r) => r.label.startsWith('quant=')),
        (r) => `${r.model_id}/${r.quant}`,
      ),
    ].map(([k, group]) => [k, median(group.map((r) => r.decode_tok_s))]),
  );
  const validation = [...runnerDecode.keys()]
    .filter((k) => ec2Decode.has(k))
    .map((k) => ({
      file: k,
      runner: round(runnerDecode.get(k), 1),
      llama_bench: ec2Decode.get(k),
      ratio: round(runnerDecode.get(k) / ec2Decode.get(k), 2),
    }));

  return (
    <>
      <h2 className={styles.sectionTitle}>Reference measurements</h2>
      <p className="page-intro">
        Collected with llama.cpp&apos;s own tools on the same files: llama-bench (to
        validate the runner, and on a second machine) and perplexity on a fixed text
        (quality).
      </p>
      <div className={styles.grid}>
        <ChartFigure
          title="Runner vs. llama-bench"
          caption="Validation: decode speed measured by this app's runner (median of the quant sweeps, default settings) next to llama.cpp's own llama-bench (tg128) for the same file on the same instance. The runner lands within about 12%, usually a little lower, because each token also streams over HTTP from llama-server to the worker; the gap is largest for the fastest models, where that fixed per-token cost is a bigger share."
          table={{
            rows: validation,
            rowKey: 'file',
            columns: ['runner', 'llama_bench', 'ratio'],
          }}
          error={ec2.error}
          empty={validation.length === 0 ? 'No quant sweeps measured yet.' : null}
          wide
        >
          <BarChart data={validation}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis
              dataKey="file"
              tick={{ fontSize: 10 }}
              interval={0}
              angle={-30}
              textAnchor="end"
              height={80}
            />
            <YAxis unit=" t/s" />
            <Tooltip />
            <Legend />
            <Bar dataKey="runner" name="this app's runner" fill={SERIES[0]} />
            <Bar dataKey="llama_bench" name="llama-bench tg128" fill={SERIES[1]} />
          </BarChart>
        </ChartFigure>

        <ChartFigure
          title="Quality vs. speed"
          caption="Perplexity (lower = better predictions) against decode speed, one point per quantization. Compare points within one model only: each tokenizer counts tokens differently. LFM2.5 is left out (suspect perplexity values)."
          table={{
            rows: pplRows.map((r) => ({ ...r, file: `${r.model_id}/${r.quant}` })),
            rowKey: 'file',
            columns: ['decode_tok_s', 'ppl'],
          }}
          error={perplexity.error}
        >
          <ScatterChart>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis type="number" dataKey="decode_tok_s" name="decode" unit=" t/s" />
            <YAxis
              type="number"
              dataKey="ppl"
              name="perplexity"
              scale="log"
              domain={['auto', 'auto']}
            />
            <Tooltip cursor={{ strokeDasharray: '3 3' }} />
            <Legend />
            {pplSeries.map(([model, points], i) => (
              <Scatter
                key={model}
                name={model}
                data={points}
                fill={SERIES[i % SERIES.length]}
                shape={i < SERIES.length ? 'circle' : 'triangle'}
              />
            ))}
          </ScatterChart>
        </ChartFigure>

        <ChartFigure
          title="Second hardware data point"
          caption="llama-bench decode speed (tg128) for the same GGUF files on the EC2 t3.micro CPU and a laptop GTX 1650 Ti."
          table={{ rows: hardware, rowKey: 'file', columns: ['ec2', 'laptop_gpu'] }}
          error={ec2.error ?? gpu.error}
        >
          <BarChart data={hardware}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis
              dataKey="file"
              tick={{ fontSize: 10 }}
              interval={0}
              angle={-30}
              textAnchor="end"
              height={80}
            />
            <YAxis unit=" t/s" />
            <Tooltip />
            <Legend />
            <Bar dataKey="ec2" name="EC2 t3.micro (CPU)" fill={SERIES[0]} />
            <Bar dataKey="laptop_gpu" name="GTX 1650 Ti" fill={SERIES[1]} />
          </BarChart>
        </ChartFigure>
      </div>
    </>
  );
}

// ----- shared figure wrapper -------------------------------------------------------

/**
 * A chart with a caption and an accessible table of the same numbers. `children` is
 * the Recharts chart; ResponsiveContainer makes it follow the figure's width.
 */
function ChartFigure({
  title,
  caption,
  table,
  error,
  children,
  legend,
  controls,
  empty,
  wide,
}) {
  return (
    <figure className={`panel ${styles.figure} ${wide ? styles.wide : ''}`}>
      <figcaption>
        <strong>{title}.</strong> {caption}
      </figcaption>
      {controls}
      {legend}
      {error ? (
        <p className="alert" role="alert">
          {error.message}
        </p>
      ) : empty ? (
        <p className="muted">{empty}</p>
      ) : (
        <div className={styles.chart}>
          <ResponsiveContainer width="100%" height={300}>
            {children}
          </ResponsiveContainer>
        </div>
      )}
      <details>
        <summary>Show the numbers</summary>
        <div className="table-scroll">
          <table className="data-table">
            <caption className="visually-hidden">{title}</caption>
            <thead>
              <tr>
                <th scope="col">{table.rowKey}</th>
                {table.columns.map((c) => (
                  <th key={c} scope="col" className="num">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {table.rows.map((row) => (
                <tr key={row[table.rowKey]}>
                  <th scope="row">{row[table.rowKey]}</th>
                  {table.columns.map((c) => (
                    <td key={c} className="num">
                      {row[c] ?? '–'}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
