# Frontend exercises: React

These exercises build the user interface on top of the backend you wrote. The plumbing is done for you: routing, the app shell, SCSS tokens and mixins, the API client ([src/api/client.js](src/api/client.js)) and the live-progress client ([src/api/events.js](src/api/events.js)). One page is fully worked: [src/pages/ModelsPage.jsx](src/pages/ModelsPage.jsx). The other pages are stubs that you replace.

There are no automated tests here. Each exercise ends with a **Check** list that you go through in the browser.

## Setup (once)

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
```

Keep the backend running in another terminal (`uvicorn app.main:app --reload` in `backend/`, with MongoDB up). The dev server forwards every `/api/...` request to `http://127.0.0.1:8000`, so in React code you always write paths like `/models`, and `api.get` adds the `/api` prefix.

Open the browser DevTools (F12) and keep two tabs handy: **Console** for errors and **Network** to watch the requests your code makes.

## Read these first (15 min)

Read [ModelsPage.jsx](src/pages/ModelsPage.jsx) top to bottom. The numbered comments match this table:

| Idea                      | Where in ModelsPage                                        | What it does                                                                                                                       |
| ------------------------- | ---------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| **State**                 | `useState('')` for `family`                                | Component memory. Calling the setter stores a new value and re-renders the component.                                              |
| **Controlled input**      | the `<select>` with `value` and `onChange`                 | The input always shows what's in state, and every change goes through state. Forms in F1 work the same way.                        |
| **Effect**                | `useEffect(() => { api.get(...) }, [family, reloadCount])` | Runs side effects (like fetching) after render, and again when a dependency changes.                                               |
| **Cleanup**               | the function returned from the effect                      | Aborts the old request and sets `ignore`, so a slow, stale response can't overwrite newer data. Also runs when you leave the page. |
| **Derived state**         | `loading`, `sortedModels`, `measuredCount`                 | Computed during render from existing state, instead of being stored separately. It can't get out of sync.                          |
| **Conditional rendering** | `let content; if (loading) ... else if ...`                | Shows exactly one of loading / error / empty / data.                                                                               |
| **Lists and keys**        | `models.map((model) => <ModelRow key={model.id} ... />)`   | `key` lets React match rows between renders. Use an id from the data, not the array index.                                         |
| **Props**                 | `ModelTable`, `ModelRow`, `FamilyBadge`                    | Small components that receive data from their parent.                                                                              |

Then skim:

- [src/api/client.js](src/api/client.js): `api.get/post/patch/del`. Errors are thrown as `ApiError`, whose `message` is already readable (FastAPI's 422 list is turned into `"params_m: Input should be ..."`), and `status` is the HTTP code.
- [src/api/events.js](src/api/events.js): `useEventStream(url)` for live run progress. The JSDoc at the top lists every event and its payload.
- [src/pages/ModelsPage.module.scss](src/pages/ModelsPage.module.scss): CSS Modules, the `respond(md)` mixin, and the table-to-cards trick.

Reference: [react.dev/learn](https://react.dev/learn) (especially "Managing State" and "Escape Hatches → Synchronizing with Effects" and "You Might Not Need an Effect") · [React Router](https://reactrouter.com/) · [Recharts](https://recharts.org/) · [Sass modules](https://sass-lang.com/documentation/at-rules/use/)

---

## Exercise F1: create, edit and delete models (Models page)

**Concepts:** controlled forms, submit handlers, async event handlers, showing validation errors, lifting state up, refetching after a change

Requires backend exercises 2 (PATCH) and 3 (DELETE). `POST /api/models` already works.

1. **Make a `ModelForm` component** (new file, e.g. `src/components/ModelForm.jsx`).
   - One `useState` holding an object with every field: `id`, `name`, `tier`, `family`, `arch_notes`, `params_m`, `chat`, `repo`. Each input gets `value={form.x}` and an `onChange` that copies the object with one field changed: `setForm({ ...form, name: event.target.value })`.
   - Checkbox inputs use `checked` and `event.target.checked` instead of `value`.
   - `<input type="number">` still gives you a string. Convert it with `Number(...)` before sending.
   - Every input needs a `<label htmlFor=...>` with a matching `id`. The HTML validator and screen readers both check this.
2. **Submit.** Put the inputs in a `<form onSubmit={handleSubmit}>`.
   - Start `handleSubmit` with `event.preventDefault()`, or the browser reloads the page.
   - `handleSubmit` can be `async`. This is an event handler, not an effect, so calling the API and setting state here is fine.
   - Disable the submit button while the request is in flight (a `saving` state).
   - Send `repo: null` when the field is empty.
3. **Show server errors.** Wrap the call in `try/catch`. If you catch an `ApiError`, show `error.message` above the form in an element with `role="alert"`. Try submitting `params_m = 0`, or an `id` with capital letters, and look at what FastAPI sends back. A duplicate `id` gives a 409.
4. **Lift state up.** After a successful save, the table must show the new model. The list lives in `ModelsPage`, so pass a callback prop down: `<ModelForm onSaved={() => setReloadCount((n) => n + 1)} />`. Bumping `reloadCount` re-runs the fetch effect. (Alternative: insert the returned model into the list yourself. Which one is simpler? Which one is always correct?)
5. **Edit.** Add an "Edit" button per row. Clicking it stores that model in an `editing` state in `ModelsPage`, which passes it to the form as a prop to pre-fill the fields. When editing, the form calls `api.patch('/models/' + id, changes)` and the `id` input is read-only.
   - Hint: give the form `key={editing?.id ?? 'new'}`. A new key makes React create a fresh form, so `useState(initialValues)` runs again with the new model.
6. **Delete.** Add a "Delete" button per row. Ask first with `window.confirm(...)`, then `api.del(...)`, then refetch. A 204 resolves to `null`.

Question to think about: why does the PATCH request only need the fields that changed? (Think back to `exclude_unset` in backend exercise 2.)

**Check:** create, edit and delete a model; the table updates each time without a page reload. A 422 shows a readable message. The form is usable on a phone-width window (DevTools device toolbar, Ctrl+Shift+M).

## Exercise F2: start a sweep and watch it live (Runs page)

**Concepts:** forms that build a request body, `useEventStream`, rendering a growing list, progress UI, derived flags

Replace [src/pages/RunsPage.jsx](src/pages/RunsPage.jsx). Requires the backend runner phase (`POST /api/runs` and `GET /api/runs/{id}/events`).

1. **Sweep form.** The body of `POST /api/runs` is whatever your runner's Pydantic schema says (for example: which models, which quantizations, thread counts, prompt lengths, repetitions). Build a controlled form for it.
   - For "pick several models", fetch `/api/models` (copy the effect from ModelsPage) and render a checkbox per model. Keep the selected ids in an array in state.
   - Submitting returns the new run. Store its id in state: `const [runId, setRunId] = useState(null)`.
2. **Live progress.** One line does the connection:
   ```js
   const { status, samples, configs, done, error } = useEventStream(
     runId ? `/api/runs/${runId}/events` : null,
   );
   ```
   - The hook closes the stream for you when the run ends, when `runId` changes, and when you leave the page.
   - A `<progress value={status.done} max={status.total}>` element, with a visible label like "3 / 12 configs". Show `status.current` (the config running now) and `status.state`.
   - A table of `samples`, newest at the bottom: config index, repeat, TTFT, prefill tok/s, decode tok/s, peak RSS. Mark warm-up samples (`sample.warmup`) visually, e.g. greyed out.
   - **Flagged rows:** highlight a sample if `metrics.steal_pct` is above a threshold, or `major_faults > 0`, or `swap_delta_mb > 0`. Those are the noisy-neighbour and memory-pressure signals from your experiments. Compute the flag during render (derived state); don't store it.
   - When `done` arrives, show the final state. If `error` is set, show it with `role="alert"`.
3. **Run history (optional).** List past runs (`GET /api/runs`, if you wrote it) and let the user click one to set `runId` and view it.

Hint: for the samples table, `config_index` and `repeat` together are unique within a run, so they make a good key: ``key={`${s.config_index}-${s.repeat}`}``.

**Check:** start a small sweep (one model, one quant, two reps) and watch rows appear without refreshing. Stop the backend mid-run: the page shows an error instead of crashing. In the Network tab the `events` request shows type `eventsource`.

## Exercise F3: the dashboard (Recharts)

**Concepts:** fetching aggregated data, reshaping data for a chart, responsive charts, accessible chart alternatives

Replace [src/pages/DashboardPage.jsx](src/pages/DashboardPage.jsx). Data: `GET /api/results/summary` (backend exercise R6), with optional `?family=` and `?exclude_flagged=true`. It returns one row per measured configuration:

```json
{
  "model_id": "smollm2-135m",
  "family": "GQA",
  "tier": "130M",
  "quant": "Q4_K_M",
  "label": "ctx_size=512",
  "decode_tok_s": 53.6,
  "prefill_tok_s": 188.0,
  "ttft_ms": 61.0,
  "ttft_ms_p95": 70.2,
  "text_bytes_s": 214.4,
  "peak_rss_mb": 170.1,
  "usd_per_1m_tokens": 0.0539,
  "usd_per_1m_bytes": 0.0135,
  "flagged": false
}
```

The backend already computes the bytes/s and the $ per 1M values, so you only chart them.

1. Fetch the summary with the ModelsPage effect pattern (loading, error, empty).
2. **Reshape** the rows into what Recharts wants: one object per x-axis group, one key per bar series. For "decode tok/s by architecture, one bar per quant":
   ```js
   [
     { family: 'GQA', Q8_0: 41.2, Q4_K_M: 55.0 },
     { family: 'SSM', Q8_0: 38.9, Q4_K_M: 47.1 },
   ];
   ```
   Do it in a plain function (`toChartRows(summary)`) and call it during render. That's derived state again.
3. **Charts** (`import { BarChart, Bar, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer } from 'recharts'`):
   - grouped bars: median decode tok/s by architecture and quant
   - TTFT (ms) by model, lower is better
   - `text_bytes_s` (text per second) next to `decode_tok_s`. Bytes/s compares models with different tokenizers fairly, and tok/s doesn't. Does the ranking change?
   - `usd_per_1m_tokens` and `usd_per_1m_bytes`: imputed cost, from the instance price per hour ÷ throughput.
   - A checkbox "Hide throttled/swapping runs" that adds `exclude_flagged=true`. This is the creative-pool item _constraint-aware results_.
   - Wrap each chart in `<ResponsiveContainer width="100%" height={300}>` so it resizes with the window.
   - Reuse the family colors: `fill="var(--color-family-gqa)"` works in Recharts.
4. **Optional charts from reference data** (already served, no backend work):
   - `GET /api/reference/perplexity`: rows `{model_id, quant, ppl, decode_tok_s}`. Leave out rows with `suspect: true` (LFM2.5; see results/perplexity/README.md). Draw a scatter (`ScatterChart`) of decode speed (x) against perplexity (y, lower is better), one series per model. This is the creative-pool item **quality vs. speed**. Compare points only _within_ a model: each tokenizer counts "tokens" differently.
   - `GET /api/reference/llama-bench?hardware=ec2` (and `laptop-gpu`): llama.cpp's own numbers per file and test (`pp512` prefill, `tg128` decode). Plot them next to your runner's medians (validation), or EC2 vs. laptop GPU (creative item **second hardware data point**).
5. **Accessibility:** a chart is an image to a screen reader. Put each chart in a `<figure>` with a `<figcaption>`, and add a small `<table>` (or a `<details>` with one) that shows the same numbers.

**Check:** the charts resize when you narrow the window, and dark mode stays readable. The numbers match what `/docs` returns for the summary endpoint.

## Exercise F4: the arena

**Concepts:** two independent streams at once, component reuse, optimistic UI, sorting derived data

Replace [src/pages/ArenaPage.jsx](src/pages/ArenaPage.jsx). It uses the backend arena endpoints from backend exercises A2–A5:

| Call                                                                          | Returns                                                                                                  |
| ----------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| `POST /api/arena/matches` `{prompt, system?, a: {model_id, quant}, b: {...}}` | `{id, state}`                                                                                            |
| `GET /api/arena/matches/{id}/events` (SSE)                                    | `status {state, current_side}`, `token {side, text}`, `side_done {side, text, metrics}`, `done`, `error` |
| `POST /api/arena/matches/{id}/vote` `{winner: "a"\|"b"\|"tie"}`               | `{winner, models}`: the reveal                                                                           |
| `GET /api/arena/leaderboard`                                                  | `[{model, rating, matches, wins, losses, ties}]`                                                         |

1. **The form:** a prompt box, plus two pickers, each choosing a chat model (`chat: true`) and one of its quantizations. Fetch the models once, then filter during render.
2. **The answers:** one SSE stream carries both answers. Side A streams first, then side B (only one model fits in RAM).
   - Call `openEventStream(url, { token, side_done, status, done, error })`. It listens for any handler name you pass.
   - Append each `token.text` to the right side's text.
   - Write a `ResponsePane` component (label "A" or "B", the streaming text, the metrics once `side_done` arrives) and render it twice.
   - Lay the two out side by side on wide screens and stacked on phones (`respond(md)`).
   - Show which side is generating from `status.current_side`.
   - Close the stream in the effect cleanup, like ModelsPage does.
3. **The vote:** buttons for "A is better", "B is better" and "Tie".
   - Disable them until `done`, and again after voting.
   - Show the vote right away (optimistic), then roll back with a message if the POST fails.
   - The response reveals the models. Show their names under each pane.
4. **The leaderboard:** a table, refetched after each vote. Use the `reloadCount` trick from ModelsPage.

The models stay hidden until after the vote. The backend enforces that, so don't fetch the match document to learn them early.

**Check:**

- the text streams in live
- voting reveals the models and updates the leaderboard
- leaving the page mid-stream closes the connection (DevTools Network tab)

---

## When you're done (every exercise)

1. `npm run lint` and `npm run format:check` are both clean (run `npm run format` to fix formatting).
2. `npm run build` succeeds, and `npm run validate:html` passes.
3. Validate the **rendered** page with the W3C validator (see [README.md](README.md)): one `<h1>`, every input has a label, no errors.
4. Check the page at phone width (Ctrl+Shift+M in DevTools) and in dark mode.
5. Tell me, and I'll review your code.
