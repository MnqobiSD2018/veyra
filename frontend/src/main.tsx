import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource/bodoni-moda/400.css';
import '@fontsource-variable/instrument-sans';
import './index.css';
import { App } from './App';
import { reportApiStatus } from './services/health';

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);

if (import.meta.env.DEV) reportApiStatus();
