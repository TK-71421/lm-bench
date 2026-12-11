import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App.jsx';
import './styles/main.scss';

// StrictMode runs effects twice in development (mount -> cleanup -> mount) to help you
// spot effects that forget to clean up. That is why you may see two /api/models
// requests in the Network tab during `npm run dev`; the first one is aborted.
createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
