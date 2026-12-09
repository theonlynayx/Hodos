import { lazy, StrictMode, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import './i18n';
import { App } from './App';
import { applyLanguage, applyTheme, getLanguage, getTheme, readDefaults } from './preferences';
import './styles.css';
import './reference-layout.css';
import './tokens.css';
import './foundation.css';
import './studio-layout.css';
import './dashboard-layout.css';
import './territorial-layout.css';
import './library-layout.css';
import './laboratory-layout.css';
import './product-polish.css';

applyTheme(getTheme());
applyLanguage(getLanguage());
document.documentElement.dataset.density = readDefaults().density;
const Showcase =
  import.meta.env.DEV && new URLSearchParams(location.search).has('design-system')
    ? lazy(() =>
        import('./DesignShowcase').then(({ DesignShowcase }) => ({ default: DesignShowcase })),
      )
    : null;
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {Showcase ? (
      <Suspense>
        <Showcase />
      </Suspense>
    ) : (
      <App />
    )}
  </StrictMode>,
);
