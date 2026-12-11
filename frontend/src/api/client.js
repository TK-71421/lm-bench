/**
 * Tiny wrapper around fetch() for the FastAPI backend.
 *
 *   const models = await api.get('/models?family=SSM');
 *   const created = await api.post('/models', { id: 'x', ... });
 *   await api.patch('/models/x', { name: 'New name' });
 *   await api.del('/models/x');                 // 204 -> resolves to null
 *
 * Every path is relative to /api (the Vite dev server proxies /api to FastAPI).
 * Any non-2xx response is thrown as an ApiError, so callers only need one try/catch.
 * Pass { signal } from an AbortController as the last argument to make a request
 * cancellable (see ModelsPage.jsx for why you want that).
 */

const BASE = '/api';

/** An HTTP error from the backend (or a network failure, with status 0). */
export class ApiError extends Error {
  /**
   * @param {number} status HTTP status code, or 0 if the server couldn't be reached
   * @param {string} message readable text, safe to show to the user
   * @param {unknown} [detail] the raw `detail` from FastAPI's error body
   */
  constructor(status, message, detail) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

/**
 * Turn FastAPI's `detail` into one readable string.
 * - HTTPException: detail is a string, e.g. "model not found".
 * - Validation error (422): detail is a list like
 *   [{ loc: ["body", "params_m"], msg: "Input should be greater than or equal to 1" }]
 *   which becomes "params_m: Input should be greater than or equal to 1".
 */
export function formatDetail(detail) {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        const loc = Array.isArray(item?.loc)
          ? item.loc.filter((part) => part !== 'body').join('.')
          : '';
        const msg = item?.msg ?? JSON.stringify(item);
        return loc ? `${loc}: ${msg}` : msg;
      })
      .join('; ');
  }
  if (detail == null) return '';
  return JSON.stringify(detail);
}

async function request(method, path, body, { signal } = {}) {
  const init = { method, signal, headers: { Accept: 'application/json' } };
  if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(BASE + path, init);
  } catch (err) {
    // Aborts are not errors from the user's point of view: let the caller ignore them.
    if (err.name === 'AbortError') throw err;
    throw new ApiError(0, `Network error: could not reach the server (${err.message})`);
  }

  // 204 No Content (e.g. DELETE): there is no body to parse.
  if (response.status === 204) return null;

  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text; // not JSON (e.g. a proxy error page)
    }
  }

  if (!response.ok) {
    const detail =
      data && typeof data === 'object' && 'detail' in data ? data.detail : data;
    const message =
      formatDetail(detail) ||
      (response.status >= 500
        ? `Server error ${response.status}: is the backend running on port 8000?`
        : `Request failed with status ${response.status}`);
    throw new ApiError(response.status, message, detail);
  }

  return data;
}

export const api = {
  get: (path, options) => request('GET', path, undefined, options),
  post: (path, body, options) => request('POST', path, body, options),
  patch: (path, body, options) => request('PATCH', path, body, options),
  del: (path, options) => request('DELETE', path, undefined, options),
};
