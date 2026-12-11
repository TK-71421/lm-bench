# Frontend

React (Vite, JavaScript) + SCSS. No CSS framework.

## Commands

Run these from `frontend/`:

| Command                 | What it does                                           |
| ----------------------- | ------------------------------------------------------ |
| `npm install`           | Install the exact versions pinned in `package.json`    |
| `npm run dev`           | Dev server with hot reload on http://localhost:5173    |
| `npm run build`         | Production build into `dist/`                          |
| `npm run preview`       | Serve the built `dist/` on http://localhost:4173       |
| `npm run lint`          | ESLint (React hooks rules included)                    |
| `npm run format`        | Prettier: rewrite files in place                       |
| `npm run format:check`  | Prettier: only report files that need formatting       |
| `npm run validate:html` | Build, then check `dist/index.html` with html-validate |

## The /api proxy

The browser only talks to the Vite server. Vite forwards every request whose path starts with `/api` to FastAPI on `http://127.0.0.1:8000` (see `vite.config.js`), so there is no CORS setup and no hard-coded backend URL in the code. Streaming responses (the Server-Sent Events progress stream) pass straight through.

If the backend isn't running, API calls fail with a 502 and the pages show their error state.

`npm run preview` uses the same proxy (Vite's `preview.proxy` defaults to `server.proxy`).

## Code layout

```
src/
  api/client.js       fetch wrapper: api.get/post/patch/del, ApiError
  api/events.js       Server-Sent Events: openEventStream(), useEventStream()
  components/Layout.jsx   header, nav (collapses on phones), <main>
  pages/              one component per route; ModelsPage is the worked example
  styles/             _tokens, _mixins (respond()), _base, _layout, main.scss
```

Exercises: [EXERCISES.md](EXERCISES.md).

## HTML validation (rubric: "All pages pass the HTML validator")

This is a single-page app: `index.html` is only an empty shell, and React builds each page in the browser. `npm run validate:html` checks the shell. To check what a page actually looks like, validate the rendered HTML:

1. Start the app (`npm run dev`, or `npm run build && npm run preview` for the exact production markup) with the backend running, so pages show real data.
2. Open a route (`/`, `/runs`, `/dashboard`, `/arena`) and wait for it to load.
3. DevTools → Elements → right-click the `<html>` element → Copy → **Copy outerHTML**.
4. Open https://validator.w3.org/nu/#textarea, paste, and add `<!doctype html>` as the first line (outerHTML leaves it out).
5. Check. Repeat for each route, and for interesting states (error, empty, a form with errors).

In dev mode Vite adds a few `<script>` tags to `<head>`; they are valid, but the preview build gives the cleanest markup to submit.
