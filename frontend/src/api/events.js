/**
 * Live progress of a benchmark run, via Server-Sent Events (SSE).
 *
 * The backend keeps GET /api/runs/{id}/events open and writes one event per update.
 * Each event has a name and a JSON `data` payload:
 *
 * @typedef {"queued"|"running"|"done"|"failed"|"cancelled"} RunState
 *
 * @typedef {Object} StatusEvent      event: status
 * @property {string} run_id
 * @property {RunState} state
 * @property {number} done            configs finished so far
 * @property {number} total           configs in the sweep
 * @property {string|null} current    label of the config running now
 *
 * @typedef {Object} SampleEvent      event: sample  (one repetition of one config)
 * @property {number} config_index
 * @property {number} repeat
 * @property {boolean} warmup
 * @property {{ttft_ms: number, prefill_tok_s: number, decode_tok_s: number,
 *             peak_rss_mb: number, steal_pct: number, major_faults: number,
 *             swap_delta_mb: number, [key: string]: unknown}} metrics
 *
 * @typedef {Object} ConfigDoneEvent  event: config_done
 * @property {number} config_index
 * @property {Object} config
 * @property {Object} summary
 *
 * @typedef {Object} DoneEvent        event: done   (the stream ends after this)
 * @property {RunState} state
 *
 * @typedef {Object} ErrorEvent       event: error  (sent BY THE SERVER; the stream ends)
 * @property {string} detail
 *
 * In short:
 *   status:      {run_id, state: "queued"|"running"|"done"|"failed"|"cancelled", done: number, total: number, current: string|null}
 *   sample:      {config_index, repeat, warmup: boolean, metrics: {ttft_ms, prefill_tok_s, decode_tok_s, peak_rss_mb, steal_pct, major_faults, swap_delta_mb, ...}}
 *   config_done: {config_index, config: object, summary: object}
 *   done:        {state}
 *   error:       {detail}
 */

import { useEffect, useState } from 'react';

/**
 * Open an SSE stream and call a handler for each named event.
 *
 *   const close = openEventStream('/api/runs/abc/events', {
 *     status: (data) => ...,
 *     sample: (data) => ...,
 *     done: (data) => ...,
 *     error: (data) => ...,              // the server reported a failure: data.detail
 *     onConnectionError: (event, source) => ...,  // network/HTTP problem
 *   });
 *   // later: close();
 *
 * Two different things are both called "error" in the browser:
 *   1. The server's own `event: error` message. It is a MessageEvent with `data`.
 *   2. A transport failure (server down, 404, connection dropped). EventSource fires a
 *      plain Event named "error" with no data, then retries on its own unless
 *      `source.readyState` is CLOSED.
 * This function tells them apart and routes them to `error` and `onConnectionError`.
 *
 * The stream is closed automatically after `done` or a server `error`; otherwise
 * EventSource would see the server hang up and reconnect forever.
 *
 * @param {string} url
 * @param {Object<string, Function>} handlers
 * @returns {() => void} close
 */
export function openEventStream(url, handlers = {}) {
  const source = new EventSource(url);
  const close = () => source.close();

  // Listen for every event that has a handler (so the arena's `token` / `side_done` work too),
  // plus `done`, which always closes the stream, even without a handler: otherwise the
  // browser would reconnect when the server ends the response and replay everything again.
  const names = new Set([...Object.keys(handlers), 'done']);
  names.delete('error'); // handled below
  names.delete('onConnectionError');
  for (const name of names) {
    source.addEventListener(name, (event) => {
      handlers[name]?.(parse(event.data));
      if (name === 'done') close();
    });
  }

  source.addEventListener('error', (event) => {
    const fromServer = event instanceof MessageEvent && event.data != null;
    if (fromServer) {
      handlers.error?.(parse(event.data));
      close();
    } else {
      handlers.onConnectionError?.(event, source);
    }
  });

  return close;
}

function parse(raw) {
  try {
    return JSON.parse(raw);
  } catch {
    return { raw };
  }
}

function initialState(url) {
  return { url, status: null, samples: [], configs: [], done: null, error: null };
}

/**
 * React hook: subscribe to a run's event stream and accumulate what arrives.
 *
 *   const { status, samples, configs, done, error } = useEventStream(
 *     runId ? `/api/runs/${runId}/events` : null,
 *   );
 *
 * - url === null means "not watching anything" (idle).
 * - status:  the latest status event (or null)
 * - samples: every sample event so far, in arrival order
 * - configs: every config_done event so far
 * - done:    the done event once it arrives (or null)
 * - error:   a string if the server reported an error or the connection failed
 *
 * The stream is closed when the component unmounts or the url changes.
 */
export function useEventStream(url) {
  const [state, setState] = useState(() => initialState(url));

  useEffect(() => {
    if (!url) return undefined;

    // Every update starts from a fresh state if the url changed since the last event.
    const update = (fn) =>
      setState((prev) => fn(prev.url === url ? prev : initialState(url)));

    const close = openEventStream(url, {
      status: (data) => update((s) => ({ ...s, status: data })),
      sample: (data) => update((s) => ({ ...s, samples: [...s.samples, data] })),
      config_done: (data) => update((s) => ({ ...s, configs: [...s.configs, data] })),
      done: (data) => update((s) => ({ ...s, done: data })),
      error: (data) => update((s) => ({ ...s, error: data?.detail ?? 'Run failed' })),
      onConnectionError: (_event, source) => {
        // While readyState is CONNECTING the browser is already retrying; only a
        // CLOSED stream (e.g. a 404 for an unknown run) is a real failure.
        if (source.readyState === EventSource.CLOSED) {
          update((s) => ({ ...s, error: 'Could not connect to the progress stream.' }));
        }
      },
    });

    return close;
  }, [url]);

  // Until the first event for a new url arrives, `state` still belongs to the old
  // url; show an empty state instead of stale data.
  const current = state.url === url ? state : initialState(url);
  const { status, samples, configs, done, error } = current;
  return { status, samples, configs, done, error };
}
