import React from 'react';
import ReactDOM from 'react-dom/client';
import '@fontsource-variable/instrument-sans';
import '@fontsource/doto/800.css';
import './styles/app.css';
import './styles/auth.css';
import App from './App';

// Chrome fires this when the app can be installed; keep it so the gym's sign-in page can offer "Add to home screen".
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  window.__veltrixInstall = e;
  window.dispatchEvent(new Event('veltrix:installable'));
});
if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
