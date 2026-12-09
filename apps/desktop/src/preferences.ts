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

export const analysisDefaults = {
  task: 'detect' as 'detect' | 'instance' | 'semantic' | 'scene',
  model: '',
  device: 'cuda' as 'cuda' | 'cpu',
  confidence: 0.25,
  sampling: 1,
  semanticInterval: 1,
};
export const defaults = {
  density: 'normal' as 'normal' | 'compact',
  locale: 'interface' as 'interface' | Language,
  startup: 'home' as 'home' | 'project',
  layer: 'srri' as 'srri' | 'dqi' | 'coverage' | 'metadata',
  radius: 500,
  offlineContext: true,
  projectFolder: '',
  embedded: false,
  recentSort: 'recent' as 'recent' | 'name',
  analysis: analysisDefaults,
};
export type AppDefaults = typeof defaults;

export function readDefaults(): AppDefaults {
  try {
    const value = JSON.parse(localStorage.getItem('hodos.defaults') ?? '{}');
    const analysis = value?.analysis ?? {};
    const range = (candidate: unknown, min: number, max: number, fallback: number) =>
      typeof candidate === 'number' &&
      Number.isFinite(candidate) &&
      candidate >= min &&
      candidate <= max
        ? candidate
        : fallback;
    return {
      density: value?.density === 'compact' ? 'compact' : 'normal',
      locale: languages.includes(value?.locale) ? value.locale : 'interface',
      startup: value?.startup === 'project' ? 'project' : 'home',
      layer: ['srri', 'dqi', 'coverage', 'metadata'].includes(value?.layer) ? value.layer : 'srri',
      radius: range(value?.radius, 50, 2000, defaults.radius),
      offlineContext: value?.offlineContext !== false,
      projectFolder: typeof value?.projectFolder === 'string' ? value.projectFolder : '',
      embedded: value?.embedded === true,
      recentSort: value?.recentSort === 'name' ? 'name' : 'recent',
      analysis: {
        task: ['detect', 'instance', 'semantic', 'scene'].includes(analysis.task)
          ? analysis.task
          : 'detect',
        model: typeof analysis.model === 'string' ? analysis.model : '',
        device: analysis.device === 'cpu' ? 'cpu' : 'cuda',
        confidence: range(analysis.confidence, 0.01, 1, 0.25),
        sampling: range(analysis.sampling, 0.1, 30, 1),
        semanticInterval: range(analysis.semanticInterval, 0, 30, 1),
      },
    };
  } catch {
    return defaults;
  }
}
export function writeDefaults(value: AppDefaults) {
  localStorage.setItem('hodos.defaults', JSON.stringify(value));
  document.documentElement.dataset.density = value.density;
}
export function regionalLocale(language: string) {
  const choice = readDefaults().locale;
  return choice === 'interface' ? language : choice;
}
