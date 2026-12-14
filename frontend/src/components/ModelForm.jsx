/*
 * ModelForm (exercise F1): create a model, or edit one.
 *
 * - One state object holds every field (a "controlled form"): each input shows
 *   form.x and writes back with setForm({ ...form, x: value }).
 * - Submitting is an event handler, not an effect, so calling the API and setting
 *   state directly here is fine.
 * - The parent owns the model list. After a save we call onSaved() and the parent
 *   refetches ("lifting state up"), so the table is always what the server has.
 * - The parent renders <ModelForm key={editing?.id ?? 'new'} />. A new key makes React
 *   throw away the old form and mount a fresh one, so useState(initial) re-runs.
 */
import { useState } from 'react';
import { ApiError, api } from '../api/client.js';

const FAMILIES = ['MHA', 'GQA', 'SSM', 'Hybrid'];
const TIERS = ['130M', '350M', '0.5B', '1.5B'];

const EMPTY = {
  id: '',
  name: '',
  tier: '130M',
  family: 'GQA',
  arch_notes: '',
  params_m: '',
  chat: false,
  repo: '',
};

// Model from the API -> form values (inputs want strings, never null).
function toForm(model) {
  if (!model) return EMPTY;
  return {
    ...EMPTY,
    ...model,
    params_m: String(model.params_m),
    arch_notes: model.arch_notes ?? '',
    repo: model.repo ?? '',
  };
}

// Form values -> request body (numbers as numbers, empty repo as null).
function toBody(form) {
  return {
    name: form.name.trim(),
    tier: form.tier,
    family: form.family,
    arch_notes: form.arch_notes,
    params_m: Number(form.params_m),
    chat: form.chat,
    repo: form.repo.trim() === '' ? null : form.repo.trim(),
  };
}

export default function ModelForm({ model, onSaved, onCancel }) {
  const editing = model != null;
  const initial = toForm(model);
  const [form, setForm] = useState(initial);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  // One change handler for every input: copy the object with one field replaced.
  // Never mutate state (form.name = ...): React wouldn't notice and wouldn't re-render.
  function handleChange(event) {
    const { name, type, value, checked } = event.target;
    setForm({ ...form, [name]: type === 'checkbox' ? checked : value });
  }

  async function handleSubmit(event) {
    event.preventDefault(); // otherwise the browser reloads the page
    setSaving(true);
    setError(null);
    try {
      const body = toBody(form);
      if (editing) {
        // PATCH sends only what changed; the backend's exclude_unset leaves the rest alone.
        const before = toBody(initial);
        const changes = Object.fromEntries(
          Object.entries(body).filter(([k, v]) => v !== before[k]),
        );
        if (Object.keys(changes).length > 0) {
          await api.patch(`/models/${model.id}`, changes);
        }
      } else {
        await api.post('/models', { id: form.id.trim(), ...body, variants: [] });
      }
      onSaved();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
      setSaving(false);
    }
  }

  const prefix = editing ? 'edit' : 'new';

  return (
    <form className="panel" onSubmit={handleSubmit} aria-labelledby={`${prefix}-title`}>
      <h2 id={`${prefix}-title`}>{editing ? `Edit ${model.name}` : 'Add a model'}</h2>

      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}

      <div className="form-grid">
        <div className="field">
          <label htmlFor={`${prefix}-id`}>Id (slug)</label>
          <input
            type="text"
            id={`${prefix}-id`}
            name="id"
            value={form.id}
            onChange={handleChange}
            readOnly={editing}
            required
            placeholder="smollm2-135m"
          />
        </div>
        <div className="field">
          <label htmlFor={`${prefix}-name`}>Name</label>
          <input
            type="text"
            id={`${prefix}-name`}
            name="name"
            value={form.name}
            onChange={handleChange}
            required
          />
        </div>
        <div className="field">
          <label htmlFor={`${prefix}-family`}>Family</label>
          <select
            id={`${prefix}-family`}
            name="family"
            value={form.family}
            onChange={handleChange}
          >
            {FAMILIES.map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${prefix}-tier`}>Tier</label>
          <select
            id={`${prefix}-tier`}
            name="tier"
            value={form.tier}
            onChange={handleChange}
          >
            {TIERS.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${prefix}-params`}>Parameters (millions)</label>
          {/* type="number" still gives a string; toBody() converts it. */}
          <input
            id={`${prefix}-params`}
            name="params_m"
            type="number"
            inputMode="numeric"
            value={form.params_m}
            onChange={handleChange}
            required
          />
        </div>
        <div className="field">
          <label htmlFor={`${prefix}-repo`}>Hugging Face repo</label>
          <input
            type="text"
            id={`${prefix}-repo`}
            name="repo"
            value={form.repo}
            onChange={handleChange}
            placeholder="optional"
          />
        </div>
        <div className="field field--wide">
          <label htmlFor={`${prefix}-notes`}>Architecture notes</label>
          <input
            type="text"
            id={`${prefix}-notes`}
            name="arch_notes"
            value={form.arch_notes}
            onChange={handleChange}
          />
        </div>
        <div className="field field--check">
          {/* Checkboxes use `checked` and event.target.checked instead of value. */}
          <input
            id={`${prefix}-chat`}
            name="chat"
            type="checkbox"
            checked={form.chat}
            onChange={handleChange}
          />
          <label htmlFor={`${prefix}-chat`}>Chat / instruct model</label>
        </div>
      </div>

      <div className="form-actions">
        <button type="submit" className="btn" disabled={saving}>
          {saving ? 'Saving…' : editing ? 'Save changes' : 'Add model'}
        </button>
        {onCancel && (
          <button type="button" className="btn btn--ghost" onClick={onCancel}>
            Cancel
          </button>
        )}
      </div>
    </form>
  );
}
