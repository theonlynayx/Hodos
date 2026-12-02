export const themes = ['system', 'light', 'dark'] as const;
export const languages = ['en', 'fr', 'ko'] as const;
export type Theme = (typeof themes)[number];
export type Language = (typeof languages)[number];

function readChoice<T extends string>(name: string, options: readonly T[]): T | undefined {
  const stored = localStorage.getItem(`hodos.${name}`);
  return options.find((option) => option === stored);
}

export function getTheme(): Theme {
  return readChoice('theme', themes) ?? 'system';
}

export function getLanguage(): Language {
  const preferred = navigator.language.split('-')[0];
  return (
    readChoice('language', languages) ??
    languages.find((language) => language === preferred) ??
    'en'
  );
}

export function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem('hodos.theme', theme);
}

export function applyLanguage(language: Language) {
  document.documentElement.lang = language;
  localStorage.setItem('hodos.language', language);
}
