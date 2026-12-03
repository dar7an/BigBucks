import '@fontsource/geist/latin-400.css';
import '@fontsource/geist/latin-500.css';
import '@fontsource/geist/latin-600.css';
import '@fontsource/geist-mono/latin-400.css';
import '@fontsource/geist-mono/latin-500.css';
import '@fontsource/geist-mono/latin-600.css';
import {StrictMode} from 'react';
import {createRoot} from 'react-dom/client';
import App from './App';
import {installReducedMotionWorkaround} from './lib/reduced-motion';
import './styles.css';

installReducedMotionWorkaround();


createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
