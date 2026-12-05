import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { readEngine } from './engine';
import { body } from './ProjectWorkspace';

type Provider = {
  geocoder_enabled: boolean;
  geocoder_configured: boolean;
  geocoder_kind: string;
  geocoder_policy: string | null;
};

export function GeographySettings() {
  const { t } = useTranslation();
  const [provider, setProvider] = useState<Provider>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    void readEngine()
      .then((engine) => {
        if (!engine) throw new Error();
        return engine.geography<Provider>('provider', controller.signal);
      })
      .then((value) => {
        if (!controller.signal.aborted) setProvider(value);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, []);

  async function save(enabled: boolean) {
    setBusy(true);
    setFailed(false);
    try {
      const engine = await readEngine();
      if (!engine) throw new Error();
      setProvider(
        await engine.geography<Provider>(
          'provider',
          new AbortController().signal,
          body({ online_search: enabled }),
        ),
      );
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="preference">
      <div>
        <label htmlFor="online-geocoding">{t('geoSettingsOnline')}</label>
        {provider && (
          <p className="muted">
            {provider.geocoder_configured
              ? provider.geocoder_kind === 'photon'
                ? 'Photon'
                : t('geoSettingsCustom')
              : t('geoGeocoderDisabled')}
          </p>
        )}
        {provider?.geocoder_policy && (
          <a href={provider.geocoder_policy} target="_blank" rel="noreferrer">
            {t('geoProviderTerms')}
          </a>
        )}
        {failed && <p role="alert">{t('request_failed')}</p>}
      </div>
      <input
        type="checkbox"
        id="online-geocoding"
        checked={provider?.geocoder_enabled ?? false}
        disabled={!provider?.geocoder_configured || busy}
        onChange={(event) => void save(event.target.checked)}
      />
    </div>
  );
}
