/*
 * ArenaPage (exercise F4): one prompt, two models, a blind vote.
 *
 *   POST /api/arena/matches          -> {id}
 *   GET  /api/arena/matches/{id}/events (SSE): status, token {side, text},
 *                                       side_done {side, text, metrics}, done, error
 *   POST /api/arena/matches/{id}/vote -> {winner, models}   (the reveal)
 *   GET  /api/arena/leaderboard       -> Elo ratings
 *
 * The page never learns which model is A or B before the vote: the backend only sends
 * `models` after a vote exists, so the blind part can't be bypassed from the browser.
 */
import { useEffect, useState } from 'react';
import { api } from '../api/client.js';
import { openEventStream } from '../api/events.js';
import { useApi } from '../hooks/useApi.js';
import styles from './ArenaPage.module.scss';

const SIDES = ['a', 'b'];

function emptyMatch(matchId) {
  return {
    matchId,
    state: matchId ? 'queued' : null,
    currentSide: null,
    text: { a: '', b: '' },
    metrics: { a: null, b: null },
    // Live counters while a side is writing: token count, and the browser's clock at
    // the first and latest token. The final, server-measured metrics replace them.
    live: { a: null, b: null },
    done: false,
    error: null,
  };
}

/**
 * Subscribe to one match's stream. Same idea as useEventStream for runs, but with the
 * arena's own events. State is tagged with matchId: until the first event of a new
 * match arrives, the hook returns an empty match instead of the previous one.
 */
function useMatchStream(matchId) {
  const [match, setMatch] = useState(() => emptyMatch(matchId));

  useEffect(() => {
    if (!matchId) return undefined;
    const update = (fn) =>
      setMatch((prev) => fn(prev.matchId === matchId ? prev : emptyMatch(matchId)));

    const close = openEventStream(`/api/arena/matches/${matchId}/events`, {
      status: (d) =>
        update((m) => ({ ...m, state: d.state, currentSide: d.current_side })),
      // Append each piece of text to its side. Always build a new object: never mutate.
      token: (d) =>
        update((m) => {
          const now = performance.now();
          const prev = m.live[d.side];
          const live = prev
            ? { ...prev, tokens: prev.tokens + 1, lastAt: now }
            : { tokens: 1, firstAt: now, lastAt: now };
          return {
            ...m,
            text: { ...m.text, [d.side]: m.text[d.side] + d.text },
            live: { ...m.live, [d.side]: live },
          };
        }),
      side_done: (d) =>
        update((m) => ({
          ...m,
          text: { ...m.text, [d.side]: d.text },
          metrics: { ...m.metrics, [d.side]: d.metrics },
        })),
      done: (d) =>
        update((m) => ({ ...m, state: d.state, done: true, currentSide: null })),
      error: (d) =>
        update((m) => ({ ...m, error: d.detail ?? 'Match failed', done: true })),
      onConnectionError: (_e, source) => {
        if (source.readyState === EventSource.CLOSED) {
          update((m) => ({
            ...m,
            error: 'Lost the connection to the server.',
            done: true,
          }));
        }
      },
    });
    // Cleanup: leaving the page (or starting a new match) closes the old stream.
    return close;
  }, [matchId]);

  return match.matchId === matchId ? match : emptyMatch(matchId);
}

export default function ArenaPage() {
  const models = useApi('/models?chat=true');
  const leaderboard = useApi('/arena/leaderboard');

  const [prompt, setPrompt] = useState('');
  const [system, setSystem] = useState('');
  const [sides, setSides] = useState({
    a: { model_id: '', quant: '' },
    b: { model_id: '', quant: '' },
  });
  const [matchId, setMatchId] = useState(null);
  const [starting, setStarting] = useState(false);
  const [formError, setFormError] = useState(null);
  // The vote, tagged with its match so a new match starts unvoted.
  const [vote, setVote] = useState({
    matchId: null,
    winner: null,
    models: null,
    error: null,
  });

  const match = useMatchStream(matchId);
  const myVote =
    vote.matchId === matchId ? vote : { winner: null, models: null, error: null };

  const chatModels = models.data ?? [];
  const nameOf = (id) => chatModels.find((m) => m.id === id)?.name ?? id;

  function pickSide(side, field, value) {
    const next = { ...sides[side], [field]: value };
    if (field === 'model_id') {
      next.quant = chatModels.find((m) => m.id === value)?.variants[0]?.quant ?? '';
    }
    setSides({ ...sides, [side]: next });
  }

  async function handleStart(event) {
    event.preventDefault();
    setStarting(true);
    setFormError(null);
    try {
      const body = { prompt, a: sides.a, b: sides.b };
      if (system.trim()) body.system = system.trim();
      const created = await api.post('/arena/matches', body);
      setMatchId(created.id);
    } catch (err) {
      setFormError(err.message);
    } finally {
      setStarting(false);
    }
  }

  async function handleVote(winner) {
    // Optimistic UI: show the vote immediately, then confirm (or roll back) when the
    // server answers.
    setVote({ matchId, winner, models: null, error: null });
    try {
      const result = await api.post(`/arena/matches/${matchId}/vote`, { winner });
      setVote({ matchId, winner: result.winner, models: result.models, error: null });
      leaderboard.reload();
    } catch (err) {
      setVote({ matchId, winner: null, models: null, error: err.message });
    }
  }

  const canVote = match.done && match.state === 'done' && !myVote.winner;

  return (
    <>
      <h1>Arena</h1>
      <p className="page-intro">
        Ask two instruct models the same question. Their names stay hidden until you vote,
        so the vote judges the answers, not the names. Only one model fits in the
        instance&apos;s memory, so side A answers first, then side B.
      </p>

      <form className="panel" onSubmit={handleStart} aria-labelledby="arena-form-title">
        <h2 id="arena-form-title">New match</h2>
        {formError && (
          <p className="alert" role="alert">
            {formError}
          </p>
        )}
        <div className="form-grid">
          <div className="field field--wide">
            <label htmlFor="arena-prompt">Prompt</label>
            <textarea
              id="arena-prompt"
              rows={3}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              required
              maxLength={2000}
            />
          </div>
          <div className="field field--wide">
            <label htmlFor="arena-system">System message (optional)</label>
            <input
              id="arena-system"
              type="text"
              value={system}
              onChange={(e) => setSystem(e.target.value)}
              maxLength={1000}
            />
          </div>
          {SIDES.map((side) => (
            <SidePicker
              key={side}
              side={side}
              value={sides[side]}
              models={chatModels}
              onChange={pickSide}
            />
          ))}
        </div>
        <div className="form-actions">
          <button
            type="submit"
            className="btn"
            disabled={
              starting || !sides.a.quant || !sides.b.quant || (matchId && !match.done)
            }
          >
            {starting ? 'Starting…' : 'Start match'}
          </button>
        </div>
      </form>

      {matchId && (
        <section className="panel" aria-labelledby="match-title">
          <h2 id="match-title">Answers</h2>
          {match.error && (
            <p className="alert" role="alert">
              {match.error}
            </p>
          )}
          <div className={styles.panes}>
            {SIDES.map((side) => (
              <ResponsePane
                key={side}
                side={side}
                text={match.text[side]}
                metrics={match.metrics[side]}
                live={match.live[side]}
                generating={match.currentSide === side}
                revealed={myVote.models?.[side]}
                revealedName={myVote.models ? nameOf(myVote.models[side].model_id) : null}
              />
            ))}
          </div>

          <div className={styles.vote} role="group" aria-label="Vote">
            <button
              type="button"
              className="btn"
              disabled={!canVote}
              onClick={() => handleVote('a')}
            >
              A is better
            </button>
            <button
              type="button"
              className="btn"
              disabled={!canVote}
              onClick={() => handleVote('tie')}
            >
              Tie
            </button>
            <button
              type="button"
              className="btn"
              disabled={!canVote}
              onClick={() => handleVote('b')}
            >
              B is better
            </button>
            <p aria-live="polite" className="muted">
              {myVote.winner
                ? `You voted: ${myVote.winner === 'tie' ? 'tie' : myVote.winner.toUpperCase()}${myVote.models ? '' : ' (saving…)'}`
                : match.done
                  ? 'Both answers are in. Which is better?'
                  : 'Waiting for both answers…'}
            </p>
          </div>
          {myVote.error && (
            <p className="alert" role="alert">
              Your vote wasn&apos;t saved: {myVote.error}
            </p>
          )}
        </section>
      )}

      <section className="panel" aria-labelledby="board-title">
        <h2 id="board-title">Leaderboard</h2>
        <Leaderboard board={leaderboard} />
      </section>
    </>
  );
}

function SidePicker({ side, value, models, onChange }) {
  const label = side.toUpperCase();
  const chosen = models.find((m) => m.id === value.model_id);
  return (
    <>
      <div className="field">
        <label htmlFor={`arena-${side}-model`}>Side {label}: model</label>
        <select
          id={`arena-${side}-model`}
          value={value.model_id}
          onChange={(e) => onChange(side, 'model_id', e.target.value)}
          required
        >
          <option value="">Choose…</option>
          {models.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor={`arena-${side}-quant`}>Side {label}: quantization</label>
        <select
          id={`arena-${side}-quant`}
          value={value.quant}
          onChange={(e) => onChange(side, 'quant', e.target.value)}
          required
          disabled={!chosen}
        >
          {!chosen && <option value="">Pick a model first</option>}
          {chosen?.variants.map((v) => (
            <option key={v.quant} value={v.quant}>
              {v.quant}
            </option>
          ))}
        </select>
      </div>
    </>
  );
}

/** One side's answer. Rendered twice: the same component, different props. */
/** Tokens per second seen by the browser so far (derived from the live counters). */
function liveRate(live) {
  const seconds = (live.lastAt - live.firstAt) / 1000;
  return live.tokens > 1 && seconds > 0 ? (live.tokens - 1) / seconds : null;
}

function ResponsePane({ side, text, metrics, live, generating, revealed, revealedName }) {
  const rate = live ? liveRate(live) : null;
  return (
    <article className={styles.pane} aria-busy={generating}>
      <header className={styles.paneHeader}>
        <h3>Answer {side.toUpperCase()}</h3>
        {generating && (
          <span className="state-badge" data-state="running">
            writing
          </span>
        )}
      </header>
      <p className={styles.answer}>{text || (generating ? '' : '…')}</p>
      {!metrics && live && (
        <p className={styles.metrics} aria-live="off">
          {live.tokens} tokens{rate !== null && ` · ${rate.toFixed(1)} tok/s live`}
        </p>
      )}
      {metrics && (
        <p className={styles.metrics}>
          {metrics.decode_tok_s?.toFixed(1)} tok/s · TTFT{' '}
          {Math.round(metrics.ttft_ms ?? 0)} ms
        </p>
      )}
      {revealed && (
        <p className={styles.reveal}>
          {revealedName} <code>{revealed.quant}</code>
        </p>
      )}
    </article>
  );
}

function Leaderboard({ board }) {
  if (board.error) {
    return (
      <p className="alert" role="alert">
        Could not load the leaderboard: {board.error.message}
      </p>
    );
  }
  if (!board.data) return <p className="status-line">Loading…</p>;
  if (board.data.length === 0) return <p className="muted">No votes yet.</p>;
  return (
    <div className="table-scroll">
      <table className="data-table">
        <caption className="visually-hidden">Elo ratings, highest first</caption>
        <thead>
          <tr>
            <th scope="col">Model</th>
            <th scope="col" className="num">
              Rating
            </th>
            <th scope="col" className="num">
              Matches
            </th>
            <th scope="col" className="num">
              W / L / T
            </th>
          </tr>
        </thead>
        <tbody>
          {board.data.map((row) => (
            <tr key={row.model}>
              <th scope="row">
                <code>{row.model}</code>
              </th>
              <td className="num">{Math.round(row.rating)}</td>
              <td className="num">{row.matches}</td>
              <td className="num">
                {row.wins} / {row.losses} / {row.ties}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
