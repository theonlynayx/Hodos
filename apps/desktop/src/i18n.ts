import i18next from 'i18next';
import { initReactI18next } from 'react-i18next';
import en from './locales/en';
import fr from './locales/fr';
import ko from './locales/ko';
import { getLanguage } from './preferences';

export default i18next.use(initReactI18next);
void i18next.init({
  lng: getLanguage(),
  fallbackLng: 'en',
  resources: { en: { translation: en }, fr: { translation: fr }, ko: { translation: ko } },
  interpolation: { escapeValue: false },
});
