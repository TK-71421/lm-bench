/*
 * ModelsPage: the worked example for the React exercises.
 *
 * It lists the models in the registry (GET /api/models), with a family filter.
 * Read it top to bottom once before starting EXERCISES.md. Every pattern you need for
 * the exercises appears here at least once:
 *
 *   1. useState             component memory (the selected family, the fetched data)
 *   2. Controlled input     the <select> shows state and writes back to state
 *   3. useEffect            fetch data when the component appears or the filter changes
 *   4. Effect cleanup       AbortController + an `ignore` flag, so a slow old response
 *                           can never overwrite a newer one
 *   5. Derived state        values computed from state during render (loading, sorted
 *                           list, counts) instead of being stored in more state
 *   6. Conditional render   loading / error / empty / data, one at a time
 *   7. Lists and keys       models.map(...) with a stable `key`
 *   8. Props                small components (FamilyBadge, VariantList, ModelRow)
 *                           that get their data from their parent
 */

import { useEffect, useState } from 'react';
import { api } from '../api/client.js';
import ModelForm from '../components/ModelForm.jsx';
import styles from './ModelsPage.module.scss';

// Constants that never change live outside the component, so they aren't recreated
// on every render and don't need to be listed as effect dependencies.
const FAMILIES = ['MHA', 'GQA', 'SSM', 'Hybrid'];
const TIER_ORDER = { '130M': 0, '350M': 1, '0.5B': 2, '1.5B': 3 };

export default function ModelsPage() {
  // ---------------------------------------------------------------------------------
  // 1. STATE
  //
  // useState(initial) returns [currentValue, setterFunction]. Calling the setter
  // stores the new value and tells React to re-render this component, i.e. to call
  // ModelsPage() again. On that next call, useState returns the new value.
  //
  // A plain `let family = ''` would not work: it would be reset on every render, and
  // changing it would not trigger a re-render.
  // ---------------------------------------------------------------------------------

  // The value of the filter <select>. '' means "all families".
  const [family, setFamily] = useState('');

  // Bumped by the "Try again" button to re-run the fetch with the same filter.
  const [reloadCount, setReloadCount] = useState(0);

  // The outcome of the most recent finished request, together with the inputs that
  // produced it. We keep `family` and `reloadCount` in here so we can tell below
  // whether this result is still current (see "derived state").
  // F1: which model the form is editing (null = the form adds a new one), and whether
  // the form is open at all.
  const [editing, setEditing] = useState(null);
  const [formOpen, setFormOpen] = useState(false);
  const [actionError, setActionError] = useState(null);

  const [result, setResult] = useState({
    family: null, // null = no request has finished yet
    reloadCount: 0,
    models: [],
    error: null,
  });

  // ---------------------------------------------------------------------------------
  // 3. EFFECT: fetch the models
  //
  // Rendering must be "pure": compute JSX from props and state, nothing else. Talking
  // to a server is a side effect, so it goes in useEffect. React runs the effect
  // after the component is on screen, and runs it again whenever a value in the
  // dependency array ([family, reloadCount]) changes.
  //
  // Notice there is no setLoading(true) at the top of the effect. Setting state
  // synchronously inside an effect causes an extra render, and the React lint rules
  // flag it. "Loading" is derived further down instead.
  // ---------------------------------------------------------------------------------
  useEffect(() => {
    // 4. CLEANUP, part 1: two guards against stale responses.
    //
    // Say the user picks "SSM" and then quickly "GQA". Two requests are in flight.
    // If the SSM response arrives last, it must not replace the GQA list.
    //  - AbortController cancels the old HTTP request (saves bandwidth, and fetch
    //    rejects with an AbortError that we ignore).
    //  - `ignore` is the general-purpose version of the same idea: it works for any
    //    async work, even things you can't cancel.
    const controller = new AbortController();
    let ignore = false;

    // URLSearchParams escapes the value for us (safer than string concatenation).
    const query = family ? `?${new URLSearchParams({ family })}` : '';

    api
      .get(`/models${query}`, { signal: controller.signal })
      .then((models) => {
        if (!ignore) setResult({ family, reloadCount, models, error: null });
      })
      .catch((error) => {
        if (ignore || error.name === 'AbortError') return;
        setResult({ family, reloadCount, models: [], error });
      });

    // 4. CLEANUP, part 2: the function returned from an effect is the cleanup.
    // React calls it before running the effect again (filter changed) and when the
    // component leaves the screen (user navigated to another page).
    return () => {
      ignore = true;
      controller.abort();
    };
  }, [family, reloadCount]);

  // ---------------------------------------------------------------------------------
  // 5. DERIVED STATE
  //
  // Anything you can compute from existing state should be computed here, during
  // render, not stored in another useState. Then it can never get out of sync.
  // ---------------------------------------------------------------------------------

  // We're loading if the latest result was produced by different inputs than the
  // ones on screen now (or nothing has finished yet).
  const loading = result.family !== family || result.reloadCount !== reloadCount;
  const error = loading ? null : result.error;
  const models = loading ? [] : result.models;

  // Sort smallest tier first, then by parameter count. Copy before sorting:
  // .sort() changes the array in place, and state must never be mutated directly.
  const sortedModels = [...models].sort(
    (a, b) => TIER_ORDER[a.tier] - TIER_ORDER[b.tier] || a.params_m - b.params_m,
  );
  const measuredCount = models.filter((m) => m.tokenizer !== null).length;

  // F1 event handlers. Each change goes to the server, then bumps reloadCount so the
  // fetch effect runs again and the table shows exactly what the server has.
  const refetch = () => setReloadCount((n) => n + 1);

  // Which model's tokenizer is being measured right now (null = none). Loading a model
  // on EC2 takes a few seconds, so the row's button shows progress meanwhile.
  const [measuringId, setMeasuringId] = useState(null);

  async function handleMeasure(model) {
    setActionError(null);
    setMeasuringId(model.id);
    try {
      // The backend loads the smallest file on EC2 and tokenizes the reference text.
      await api.post(`/models/${model.id}/tokenizer`);
      refetch();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setMeasuringId(null);
    }
  }

  function startEdit(model) {
    setEditing(model);
    setFormOpen(true);
    setActionError(null);
  }

  function closeForm() {
    setEditing(null);
    setFormOpen(false);
  }

  async function handleDelete(model) {
    if (
      !window.confirm(`Delete ${model.name}? Its benchmark results stay in the database.`)
    ) {
      return;
    }
    setActionError(null);
    try {
      await api.del(`/models/${model.id}`); // 204 -> null
      if (editing?.id === model.id) closeForm();
      refetch();
    } catch (err) {
      setActionError(err.message);
    }
  }

  // ---------------------------------------------------------------------------------
  // 6. CONDITIONAL RENDERING
  //
  // Exactly one of four things is shown under the filter. A variable holding JSX
  // keeps the return statement below readable. (Inline alternatives you'll also see:
  // `{cond && <X />}` and `{cond ? <X /> : <Y />}`.)
  // ---------------------------------------------------------------------------------
  let content;
  if (loading) {
    // role="status" makes screen readers announce the text politely.
    content = (
      <p className={styles.loading} role="status">
        <span className={styles.spinner} aria-hidden="true" />
        Loading models…
      </p>
    );
  } else if (error) {
    // role="alert" is announced immediately. error.message is the readable text
    // that ApiError built from FastAPI's {"detail": ...} body.
    content = (
      <div className={styles.error} role="alert">
        <p>
          <strong>Could not load models.</strong> {error.message}
        </p>
        <p>
          Check that MongoDB (<code>docker compose up -d</code>) and the backend (
          <code>uvicorn app.main:app --reload</code>) are running.
        </p>
        <button
          type="button"
          className="btn"
          onClick={() => setReloadCount((n) => n + 1)}
        >
          Try again
        </button>
      </div>
    );
  } else if (models.length === 0) {
    content = family ? (
      <p className={styles.empty}>No {family} models are registered.</p>
    ) : (
      <div className={styles.empty}>
        <p>The registry is empty.</p>
        <p>
          Load the model lineup with <code>POST /api/models/import</code> (backend
          exercise 4), for example from <code>http://localhost:8000/docs</code>, then
          reload this page.
        </p>
      </div>
    );
  } else {
    content = (
      <ModelTable
        models={sortedModels}
        onEdit={startEdit}
        onDelete={handleDelete}
        onMeasure={handleMeasure}
        measuringId={measuringId}
      />
    );
  }

  return (
    <>
      <h1>Models</h1>
      <p className={styles.intro}>
        Every model in the registry, smallest first. Bytes per token comes from the
        tokenizer profile, measured on EC2 over a fixed reference text: more bytes per
        token means each generated token carries more text.
      </p>

      {formOpen ? (
        <ModelForm
          key={editing?.id ?? 'new'}
          model={editing}
          onSaved={() => {
            closeForm();
            refetch();
          }}
          onCancel={closeForm}
        />
      ) : (
        <p>
          <button type="button" className="btn" onClick={() => startEdit(null)}>
            Add a model
          </button>
        </p>
      )}

      {actionError && (
        <p className="alert" role="alert">
          {actionError}
        </p>
      )}

      <div className={styles.toolbar}>
        {/*
          2. CONTROLLED INPUT
          `value` comes from state and `onChange` writes back to state, so React state
          is the single source of truth for what the <select> shows. The <label>'s
          htmlFor (React's name for the HTML `for` attribute) links it to the id.
        */}
        <label htmlFor="family-filter">Architecture family</label>
        <select
          id="family-filter"
          value={family}
          onChange={(event) => setFamily(event.target.value)}
        >
          <option value="">All families</option>
          {FAMILIES.map((f) => (
            <option key={f} value={f}>
              {f}
            </option>
          ))}
        </select>

        {/* aria-live: screen readers read this out when the count changes. */}
        <p className={styles.count} aria-live="polite">
          {!loading &&
            !error &&
            `${models.length} model${models.length === 1 ? '' : 's'}, ${measuredCount} with a tokenizer profile`}
        </p>
      </div>

      {content}
    </>
  );
}

// -----------------------------------------------------------------------------------
// 8. SMALL COMPONENTS WITH PROPS
//
// A component is a function that takes one object (its props) and returns JSX.
// `{ models }` destructures the prop passed as <ModelTable models={...} />.
// These aren't exported: they're only used on this page.
// -----------------------------------------------------------------------------------

function ModelTable({ models, onEdit, onDelete, onMeasure, measuringId }) {
  // One <table> for all screen sizes. On narrow screens ModelsPage.module.scss turns
  // every row into a card and shows each cell's data-label in front of its value.
  return (
    <table className={styles.table}>
      <caption className="visually-hidden">Registered models</caption>
      <thead>
        <tr>
          <th scope="col">Model</th>
          <th scope="col">Family</th>
          <th scope="col">Tier</th>
          <th scope="col">Params</th>
          <th scope="col">Chat</th>
          <th scope="col">Variants</th>
          <th scope="col">Bytes / token</th>
          <th scope="col">Actions</th>
        </tr>
      </thead>
      <tbody>
        {/*
          7. LISTS AND KEYS
          `key` tells React which row is which between renders, so it can update,
          add or remove only the rows that changed. Use a stable, unique id from
          the data. The array index is a poor key: it changes when rows are
          filtered or re-sorted.
        */}
        {models.map((model) => (
          <ModelRow
            key={model.id}
            model={model}
            onEdit={onEdit}
            onDelete={onDelete}
            onMeasure={onMeasure}
            measuring={measuringId === model.id}
            busy={measuringId !== null}
          />
        ))}
      </tbody>
    </table>
  );
}

function ModelRow({ model, onEdit, onDelete, onMeasure, measuring, busy }) {
  return (
    <tr>
      <th scope="row" data-label="Model">
        <span className={styles.name}>{model.name}</span>
        <code className={styles.id}>{model.id}</code>
        {model.arch_notes && <span className={styles.notes}>{model.arch_notes}</span>}
        {model.repo && (
          <a
            className={styles.repo}
            href={`https://huggingface.co/${model.repo}`}
            target="_blank"
            rel="noreferrer"
          >
            {model.repo}
          </a>
        )}
      </th>
      <td data-label="Family">
        <FamilyBadge family={model.family} />
      </td>
      <td data-label="Tier">{model.tier}</td>
      <td data-label="Params">{model.params_m}M</td>
      <td data-label="Chat">{model.chat ? 'Yes' : 'No'}</td>
      <td data-label="Variants">
        <VariantList variants={model.variants} />
      </td>
      <td data-label="Bytes / token">
        {model.tokenizer ? (
          model.tokenizer.bytes_per_token.toFixed(2)
        ) : (
          <span className={styles.muted}>not measured</span>
        )}
      </td>
      <td data-label="Actions">
        <span className={styles.actions}>
          <button
            type="button"
            className="btn btn--ghost btn--small"
            onClick={() => onMeasure(model)}
            disabled={busy || model.variants.length === 0}
            aria-label={`Measure the tokenizer of ${model.name}`}
          >
            {measuring ? 'Measuring…' : model.tokenizer ? 'Re-measure' : 'Measure'}
          </button>
          <button
            type="button"
            className="btn btn--ghost btn--small"
            onClick={() => onEdit(model)}
            aria-label={`Edit ${model.name}`}
          >
            Edit
          </button>
          <button
            type="button"
            className="btn btn--danger btn--small"
            onClick={() => onDelete(model)}
            aria-label={`Delete ${model.name}`}
          >
            Delete
          </button>
        </span>
      </td>
    </tr>
  );
}

function FamilyBadge({ family }) {
  // The color comes from CSS: the SCSS picks it based on the data-family attribute.
  return (
    <span className={styles.family} data-family={family}>
      {family}
    </span>
  );
}

function VariantList({ variants }) {
  if (variants.length === 0) {
    return <span className={styles.muted}>no files yet</span>;
  }
  return (
    <ul className={styles.badges}>
      {variants.map((v) => (
        <li key={v.quant} className={styles.badge}>
          {v.quant}
          {v.size_mb != null && (
            <span className={styles.size}> {Math.round(v.size_mb)} MB</span>
          )}
        </li>
      ))}
    </ul>
  );
}
