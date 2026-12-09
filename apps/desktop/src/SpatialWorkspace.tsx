import { regionalLocale } from './preferences';
import { projectRequest, type ProjectMedia, type SegmentContext } from './ProjectWorkspace';
import { isVideoMedia, MediaThumbnail } from './MediaThumbnail';
import { Action, Badge, SplitPane } from './Foundation';
import { ViewTabs } from './WorkspaceUI';
import type { Recommendation } from './RecommendationsWorkspace';
import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AnalysisRequestError, readEngine } from './engine';
import { StudyMap, type Collection, type Layer, type Position } from './StudyMap';
import type { AnalysisJob } from './analysis-types';
import { readDefaults } from './preferences';

type Site = {
  id: string;
  label: string;
  country: string | null;
  coordinates: Position;
  bbox: [number, number, number, number];
  radius_m: number;
  area_m2: number;
  source: string;
  method: string;
  metric_crs: string;
  geographic_demo: boolean;
  confirmed_at: string;
};
type Candidate = {
  id: string;
  label: string;
  country: string;
  coordinates: Position;
  source: string;
  osm_ref: string | null;
};
type Segment = {
  segment_id: string;
  state: string;
  observations: string[];
  illustrative_observations: string[];
  simulated_observations?: string[];
  excluded_observations: string[];
  srri: number | null;
  srri_bounds: [number, number] | null;
  dqi: number | null;
  dqi_bounds: [number, number] | null;
  eligible_seconds: number | null;
  coverage: number | null;
  completeness: number | null;
  reasons: string[];
  missing_indicators: string[];
  capture_dates: string[];
  camera_modes: string[];
  pooled: Record<string, { value: number; numerator: number; denominator: number; unit: string }>;
};
type Observation = {
  id: string;
  source_sha256: string;
  method: string;
  point: Position | null;
  reference: string;
  confirmed: boolean;
  segment_ids: string[];
  snapshot_id: string | null;
  location_quality: string;
  context: string | null;
  captured_at: string | null;
  assessment: {
    source_analysis_id: string;
    methodology: string;
    srri: { lower: number; upper: number };
    dqi: { lower: number | null; upper: number | null; state: string };
    models: Record<string, { id: string; checkpoint_sha256: string }>;
  };
};
export type GeographicStudy = {
  project_kind?: string;
  site: Site;
  network: {
    id: string;
    source: string;
    osm_timestamp: string | null;
    acquired_at: string;
    raw_sha256: string;
  } | null;
  snapshots: Array<{ id: string; acquired_at: string; segments: number }>;
  observations: Observation[];
  crossings: Array<{ osm_node_id: number; osm_tags: Record<string, string> }>;
  area: Collection;
  context: (Collection & { source: string; acquired_at: string; raw_sha256: string }) | null;
  roads: Collection;
  assessments: Collection;
  segments: Segment[];
};
type Project = GeographicStudy;
type Fields = {
  label: string;
  country: string;
  lon: string;
  lat: string;
  radius: string;
  source: string;
  confirmed: boolean;
  method: string;
  candidate: string;
};
type ObservationFields = {
  analysis: string;
  method: string;
  lon: string;
  lat: string;
  reference: string;
  context: string;
  captured: string;
  confirmed: boolean;
};
const empty: Collection = { type: 'FeatureCollection', features: [] };
const defaults: Fields = {
  label: '',
  country: 'KR',
  lon: '',
  lat: '',
  radius: '500',
  source: '',
  confirmed: false,
  method: 'manual',
  candidate: '',
};
const observationDefaults: ObservationFields = {
  analysis: '',
  method: 'unknown',
  lon: '',
  lat: '',
  reference: '',
  context: '',
  captured: '',
  confirmed: false,
};
const layers: Layer[] = ['srri', 'dqi', 'completeness', 'coverage', 'unobserved', 'metadata'];
const cutoff = () => AbortSignal.timeout(65000);
async function query<T>(path: string, signal: AbortSignal, body?: unknown, plain = false) {
  const engine = await readEngine();
  if (!engine) throw new Error();
  return engine.geography<T>(
    path,
    signal,
    body === undefined
      ? undefined
      : {
          method: 'POST',
          body: body instanceof File ? body : JSON.stringify(body),
          headers: {
            'Content-Type': body instanceof File ? 'application/octet-stream' : 'application/json',
          },
        },
    plain,
  );
}

export default function SpatialWorkspace({
  initial,
  initialAnalysis,
  onContextChange,
  onRecommend,
  onInspect,
  onRisk,
  onAnalytics,
  onMedia,
}: {
  initial?: SegmentContext;
  initialAnalysis?: string;
  onContextChange?: (selection: SegmentContext) => void;
  onRecommend?: (selection: SegmentContext) => void;
  onInspect?: (id: string) => void;
  onRisk?: (context: SegmentContext, id?: string) => void;
  onAnalytics?: (id: string) => void;
  onMedia?: (media: ProjectMedia) => void;
}) {
  const { t, i18n } = useTranslation();
  const [sites, setSites] = useState<Site[]>([]);
  const [project, setProject] = useState<Project>();
  const [site, setSite] = useState(initial?.site ?? '');
  const [snapshot, setSnapshot] = useState(initial?.snapshot ?? '');
  const [fields, setFields] = useState<Fields>(() => ({
    ...defaults,
    radius: String(readDefaults().radius),
  }));
  const [observation, setObservation] = useState<ObservationFields>({
    ...observationDefaults,
    analysis: initialAnalysis ?? '',
  });
  const [gpsCandidate, setGpsCandidate] = useState<{ analysis: string; point: Position }>();
  const [jobs, setJobs] = useState<AnalysisJob[]>([]);
  const [search, setSearch] = useState('');
  const [searchCountry, setSearchCountry] = useState('');
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [geocoder, setGeocoder] = useState(false);
  const [geocoderPolicy, setGeocoderPolicy] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [layer, setLayer] = useState<Layer>(() => readDefaults().layer);
  const [selected, setSelected] = useState(initial?.segment ?? '');
  const [roadSearch, setRoadSearch] = useState('');
  const [observationId, setObservationId] = useState(initial?.observation ?? '');
  const [media, setMedia] = useState<ProjectMedia[]>([]);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [dataTab, setDataTab] = useState<'roads' | 'observations' | 'recommendations' | 'site'>(
    'roads',
  );
  const [joined, setJoined] = useState<string[]>([]);
  const [pick, setPick] = useState<'site' | 'observation' | null>(null);
  const [targetSite, setTargetSite] = useState('');
  const [targetSegment, setTargetSegment] = useState('');
  const [target, setTarget] = useState<Project>();
  const [comparison, setComparison] = useState('');
  const [config, setConfig] = useState<object>();
  const format = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  const coordinate = new Intl.NumberFormat(regionalLocale(i18n.language), {
    maximumFractionDigits: 7,
  });
  const num = (value: number | null | undefined) =>
    value == null ? t('analyticsUnavailable') : format.format(value);
  const span = (value: [number, number] | null) =>
    value ? value.map(num).join('–') : t('analyticsUnavailable');
  const label = (id: string) => {
    const row = project?.roads.features.find((item) => item.id === id);
    const tags = row?.properties.osm_tags as Record<string, string> | undefined;
    return (
      (tags?.name ?? tags?.highway ?? '') +
      ' · ' +
      (row?.properties.osm_way_id ?? '') +
      ' · ' +
      id.slice(0, 6)
    );
  };

  function fail(problem: unknown) {
    setError(problem instanceof AnalysisRequestError ? problem.code : 'request_failed');
  }

  useEffect(() => {
    const controller = new AbortController();
    void (async () => {
      try {
        const engine = await readEngine();
        if (!engine) throw new Error();
        const [values, available] = await Promise.all([
          engine.geography<{
            sites: Site[];
            geocoder_enabled: boolean;
            geocoder_policy: string | null;
          }>('sites', controller.signal),
          engine.analysisJobs(controller.signal),
        ]);
        if (controller.signal.aborted) return;
        setSites(values.sites);
        setGeocoder(values.geocoder_enabled);
        setGeocoderPolicy(values.geocoder_policy);
        setSite((current) =>
          values.sites.some(({ id }) => id === current) ? current : (values.sites[0]?.id ?? ''),
        );
        setJobs(
          available
            .filter((item) => item.configuration.task === 'scene' && item.result_available)
            .reverse(),
        );
      } catch {
        if (!controller.signal.aborted) setError('request_failed');
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    })();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    if (site)
      void query<Project>(
        'sites/' + site + (snapshot ? '?snapshot=' + snapshot : ''),
        controller.signal,
      )
        .then((value) => {
          if (!controller.signal.aborted) setProject(value);
        })
        .catch(() => {
          if (!controller.signal.aborted) setError('request_failed');
        });
    return () => controller.abort();
  }, [site, snapshot]);

  useEffect(() => {
    const controller = new AbortController();
    if (targetSite)
      void query<Project>('sites/' + targetSite, controller.signal)
        .then((value) => {
          if (!controller.signal.aborted) setTarget(value);
        })
        .catch(() => {
          if (!controller.signal.aborted) setError('request_failed');
        });
    return () => controller.abort();
  }, [targetSite]);

  function selectSegment(id: string) {
    setSelected(id);
    setObservationId('');
    setComparison('');
    onContextChange?.({ site, snapshot: project?.network?.id ?? snapshot, segment: id });
  }

  function selectObservation(id: string) {
    const row = project?.observations.find((item) => item.id === id);
    const segment = row?.segment_ids.includes(selected) ? selected : (row?.segment_ids[0] ?? '');
    setSelected(segment);
    setObservationId(id);
    onContextChange?.({
      site,
      snapshot: project?.network?.id ?? snapshot,
      segment,
      observation: id,
    });
  }

  function chooseSite(key: string) {
    if (key === site) return;
    onContextChange?.({ site: key, snapshot: '', segment: '' });
    setSite(key);
    setSnapshot('');
    setSelected('');
    setObservationId('');
    setJoined([]);
    setProject(undefined);
    setComparison('');
    setObservation((current) => ({ ...observationDefaults, analysis: current.analysis }));
    setConfig(undefined);
  }
  async function action(operation: () => Promise<void>) {
    setError('');
    setBusy(true);
    try {
      await operation();
    } catch (problem) {
      fail(problem);
    } finally {
      setBusy(false);
    }
  }
  const clientPoint = (kind: 'site' | 'observation', [x, y]: Position) => {
    if (kind === 'site')
      setFields((old) => ({
        ...old,
        lon: x.toFixed(7),
        lat: y.toFixed(7),
        method: 'map',
        candidate: '',
        confirmed: false,
      }));
    else
      setObservation((old) => ({ ...old, lon: x.toFixed(7), lat: y.toFixed(7), confirmed: false }));
    setPick(null);
  };
  const save = () =>
    action(async () => {
      const saved = await query<Site>('sites', cutoff(), {
        label: fields.label,
        country: searchCountry.trim().toUpperCase() || null,
        coordinates: [Number(fields.lon), Number(fields.lat)],
        radius_m: Number(fields.radius),
        source: fields.source,
        method: fields.method,
        candidate_id: fields.candidate || null,
        confirmed: fields.confirmed,
      });
      setSites((old) => [saved, ...old.filter((item) => item.id !== saved.id)]);
      chooseSite(saved.id);
      setFields({ ...defaults, radius: String(readDefaults().radius) });
      setNotice('site_saved');
    });
  const lookup = () =>
    action(async () => {
      setCandidates([]);
      const result = await query<{ state: string; candidates: Candidate[] }>('search', cutoff(), {
        query: search,
        country: fields.country || null,
      });
      setCandidates(result.candidates);
      setNotice(result.state);
    });
  const acquire = (refresh: boolean) =>
    action(async () => {
      const result = await query<{ outcome: string; snapshot_id: string }>(
        'sites/' + site + '/network?refresh=' + refresh,
        cutoff(),
        {},
      );
      setSelected('');
      setJoined([]);
      setSnapshot('');
      setProject(await query<Project>('sites/' + site, cutoff()));
      setNotice(result.outcome);
    });
  const acquireContext = () =>
    action(async () => {
      await query('sites/' + site + '/context', cutoff(), {});
      const selection = snapshot ? '?snapshot=' + snapshot : '';
      setProject(await query<Project>('sites/' + site + selection, cutoff()));
      setNotice('context_saved');
    });
  const associate = () =>
    action(async () => {
      const knownPoint = !['unknown', 'metadata'].includes(observation.method);
      const simulated = observation.method === 'simulated';
      const date =
        observation.captured && !simulated ? new Date(observation.captured).toISOString() : null;
      await query<Observation>('sites/' + site + '/observations', cutoff(), {
        analysis_id: observation.analysis,
        snapshot_id: project?.network?.id ?? null,
        segment_ids:
          observation.method === 'unknown'
            ? []
            : joined.length && !simulated
              ? joined
              : selected
                ? [selected]
                : [],
        point: knownPoint ? [Number(observation.lon), Number(observation.lat)] : null,
        method: observation.method,
        reference: observation.reference,
        context: observation.context || null,
        captured_at: date,
        confirmed: observation.confirmed,
        ...(config ? { configuration: config } : {}),
      });
      setProject(
        await query<Project>('sites/' + site + (snapshot ? '?snapshot=' + snapshot : ''), cutoff()),
      );
      setNotice('observation_saved');
    });
  const inspectPhoto = (file?: File) =>
    action(async () => {
      const analysis = observation.analysis;
      const result = await query<{ point: Position | null }>(
        file ? 'photo-gps' : `analyses/${analysis}/photo-gps`,
        cutoff(),
        file ?? {},
      );
      setObservation((current) =>
        current.analysis === analysis
          ? { ...current, method: result.point ? 'metadata' : current.method, confirmed: false }
          : current,
      );
      setGpsCandidate(result.point ? { analysis, point: result.point } : undefined);
      setNotice(result.point ? 'gps_found' : 'gps_missing');
    });
  const download = (kind: string) =>
    action(async () => {
      const data = await query<string>(
        'sites/' + site + '/export?format=' + kind + (snapshot ? '&snapshot=' + snapshot : ''),
        cutoff(),
        undefined,
        true,
      );
      const extension = kind === 'project' ? 'json' : kind === 'csv' ? 'csv' : 'geojson';
      const url = URL.createObjectURL(
        new Blob([data], { type: kind === 'csv' ? 'text/csv' : 'application/json' }),
      );
      const anchor = document.createElement('a');
      anchor.download = 'hodos-' + site + '-' + kind + '.' + extension;
      anchor.href = url;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    });
  const compare = () =>
    action(async () => {
      if (!project?.network || !target?.network) return;
      const result = await query<{ outcome: string }>('compare', cutoff(), {
        left: { site, snapshot: project.network.id, segment: selected },
        right: { site: targetSite, snapshot: target.network.id, segment: targetSegment },
      });
      setComparison(result.outcome);
    });
  const segment = project?.segments.find((row) => row.segment_id === selected);
  const road = project?.roads.features.find((row) => row.id === selected);
  const selectedObservations = project?.observations.filter(
    (row) =>
      segment?.observations.includes(row.id) ||
      segment?.simulated_observations?.includes(row.id) ||
      segment?.illustrative_observations.includes(row.id) ||
      segment?.excluded_observations.includes(row.id),
  );
  const inspected = project?.observations.find((row) => row.id === observationId);
  useEffect(() => {
    const controller = new AbortController();
    void projectRequest<ProjectMedia[]>('current/media', controller.signal)
      .then((items) => {
        if (!controller.signal.aborted) setMedia(items);
      })
      .catch(() => undefined);
    void projectRequest<Recommendation[]>('current/recommendations', controller.signal)
      .then((items) => {
        if (!controller.signal.aborted) setRecommendations(items);
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, []);
  const observationMedia = media.find(({ sha256 }) => sha256 === inspected?.source_sha256);
  const located = !['unknown', 'metadata'].includes(observation.method);
  const simulation = project?.project_kind === 'simulation';
  const [showContext, setShowContext] = useState(() => readDefaults().offlineContext);
  const [showBoundary, setShowBoundary] = useState(true);
  const [showRoads, setShowRoads] = useState(true);
  const [showConfirmed, setShowConfirmed] = useState(true);
  const [showSimulated, setShowSimulated] = useState(true);
  const [showIllustrative, setShowIllustrative] = useState(true);
  const [showRecommendations, setShowRecommendations] = useState(false);
  const [showLayers, setShowLayers] = useState(true);
  const [opacity, setOpacity] = useState(100);
  const [expanded, setExpanded] = useState(false);
  const mapFeatures = project?.assessments ?? empty;
  const networkId = project?.network?.id;
  const currentRecommendations = useMemo(
    () => recommendations.filter((row) => row.site_id === site && row.snapshot_id === networkId),
    [recommendations, site, networkId],
  );
  const pointType = mapFeatures.features.filter((row) => row.properties.kind === 'observation');
  const roads = project?.roads;
  const visibleFeatures = useMemo<Collection>(() => {
    const markers = new Map(media.map((item) => [item.id, isVideoMedia(item) ? 'video' : 'photo']));
    const collection: Collection = {
      ...mapFeatures,
      features: mapFeatures.features
        .filter(({ properties: props }) => {
          if (props.kind === 'observation') {
            return props.method === 'simulated'
              ? showSimulated
              : props.confirmed
                ? showConfirmed
                : showIllustrative;
          }
          return showRoads;
        })
        .map((row) =>
          row.properties.kind === 'observation'
            ? {
                ...row,
                properties: {
                  ...row.properties,
                  marker: markers.get(String(row.properties.media_id)),
                },
              }
            : row,
        ),
    };
    if (showRecommendations) {
      const segmentRows = new Map(roads?.features.map((row) => [row.id, row]));
      const records = new Map(
        currentRecommendations
          .filter((row) => row.category !== 'further_study')
          .map((row) => [row.segment_id, row]),
      );
      for (const [id, row] of records) {
        const geometry = segmentRows.get(id)?.geometry;
        if (geometry?.type !== 'LineString' || !geometry.coordinates.length) continue;
        const point = geometry.coordinates[Math.floor(geometry.coordinates.length / 2)];
        collection.features.push({
          type: 'Feature',
          id: row.id,
          geometry: { type: 'Point', coordinates: point },
          properties: {
            kind: 'observation',
            method: 'recommendation',
            segment_id: id,
            marker: 'recommendation',
          },
        });
      }
    }
    return collection;
  }, [
    mapFeatures,
    media,
    roads,
    currentRecommendations,
    showSimulated,
    showConfirmed,
    showIllustrative,
    showRoads,
    showRecommendations,
  ]);
  const searchTerm = roadSearch.trim().toLocaleLowerCase(i18n.language);
  const matches = (value: string) => value.toLocaleLowerCase(i18n.language).includes(searchTerm);
  const selection = {
    site,
    snapshot: project?.network?.id ?? '',
    segment: selected,
    observation: observationId || undefined,
  };
  const layerControls = (
    <section className="panel spatial-layers" data-spatial-layers>
      <h2>{t('geoLayers')}</h2>
      {[
        [Boolean(project?.context), showContext, setShowContext, 'geoOfflineContext'],
        [Boolean(project), showBoundary, setShowBoundary, 'territoryBoundary'],
        [Boolean(project?.network), showRoads, setShowRoads, 'territoryRoadNetwork'],
        [
          pointType.some(
            (row) => row.properties.confirmed && row.properties.method !== 'simulated',
          ),
          showConfirmed,
          setShowConfirmed,
          'territoryConfirmed',
        ],
        [
          pointType.some((row) => row.properties.method === 'simulated'),
          showSimulated,
          setShowSimulated,
          'geoMethod_simulated',
        ],
        [
          pointType.some(
            (row) => !row.properties.confirmed && row.properties.method !== 'simulated',
          ),
          showIllustrative,
          setShowIllustrative,
          'geoLegendIllustrativePoint',
        ],
        [
          currentRecommendations.some((row) => row.category !== 'further_study'),
          showRecommendations,
          setShowRecommendations,
          'recommendations',
        ],
      ].map(
        ([available, checked, toggle, key]) =>
          available && (
            <label className="studio-check" key={String(key)}>
              <input
                type="checkbox"
                checked={Boolean(checked)}
                onChange={(event) => (toggle as (value: boolean) => void)(event.target.checked)}
              />
              {t(String(key))}
            </label>
          ),
      )}
      {project?.network && (
        <label className="studio-field">
          {t('territoryRoadOpacity')}
          <input
            type="range"
            min={15}
            max={100}
            value={opacity}
            onChange={(event) => setOpacity(Number(event.target.value))}
          />
        </label>
      )}
    </section>
  );

  return (
    <div
      className="analytics-workspace geo-workspace spatial-workspace"
      data-geo-state={loading ? 'loading' : project ? 'ready' : 'empty'}
    >
      <section className="panel analytics-controls geo-toolbar">
        <Action aria-pressed={showLayers} onClick={() => setShowLayers((value) => !value)}>
          {t('geoLayers')}
        </Action>
        <Action aria-pressed={expanded} onClick={() => setExpanded((value) => !value)}>
          {t(expanded ? 'territoryRestoreMap' : 'territoryExpandMap')}
        </Action>
        <label className="studio-field">
          {t('geoSite')}
          <select data-geo-site value={site} onChange={(event) => chooseSite(event.target.value)}>
            <option value="">{t('geoChoose')}</option>
            {sites.map((value) => (
              <option key={value.id} value={value.id}>
                {value.label}
              </option>
            ))}
          </select>
        </label>
        <label className="studio-field">
          {t('geoLayer')}
          <select
            data-geo-layer
            value={layer}
            onChange={(event) => setLayer(event.target.value as Layer)}
          >
            {layers.map((key) => (
              <option key={key} value={key}>
                {t('geoLayer_' + key)}
              </option>
            ))}
          </select>
        </label>
        {project && (
          <button
            type="button"
            className="geo-action"
            data-geo-acquire
            disabled={busy}
            onClick={() => void acquire(false)}
          >
            {t('geoAcquire')}
          </button>
        )}
        {project && !project.context && (
          <button
            type="button"
            className="geo-action"
            disabled={busy}
            onClick={() => void acquireContext()}
          >
            {t('geoAcquireContext')}
          </button>
        )}
        {project?.network && (
          <>
            <label className="studio-field">
              {t('geoSnapshot')}
              <select
                value={snapshot || project.network.id}
                onChange={(event) => {
                  onContextChange?.({ site, snapshot: event.target.value, segment: '' });
                  setSnapshot(event.target.value);
                  setSelected('');
                  setObservationId('');
                  setJoined([]);
                }}
              >
                {project.snapshots.map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.acquired_at.slice(0, 16)} · {row.segments}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className="geo-action"
              disabled={busy}
              onClick={() => void acquire(true)}
            >
              {t('geoRefresh')}
            </button>
          </>
        )}
      </section>
      {loading && <p role="status">{t('geoLoading')}</p>}
      {busy && <p role="status">{t('geoWorking')}</p>}
      {notice && (
        <p role="status" data-geo-notice={notice}>
          {t('geoNotice_' + notice)}
        </p>
      )}
      {error && (
        <p role="alert">{t('geoError_' + error, { defaultValue: t('geoError_request_failed') })}</p>
      )}
      <details className="panel" data-geo-create>
        <summary>{t('geoCreate')}</summary>
        <form
          className="analytics-controls"
          onSubmit={(event) => {
            event.preventDefault();
            void lookup();
          }}
        >
          <label className="studio-field">
            {t('geoSearch')}
            <input
              minLength={3}
              maxLength={160}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              required
            />
          </label>
          <label className="studio-field">
            {t('geoSearchCountry')}
            <input
              value={searchCountry}
              onChange={(event) => setSearchCountry(event.target.value)}
              pattern="[A-Za-z]{2}"
              maxLength={2}
              placeholder="KR"
            />
          </label>
          <button className="geo-action" type="submit" disabled={!geocoder || busy}>
            {t('geoFind')}
          </button>
          {!geocoder && <p className="muted">{t('geoGeocoderDisabled')}</p>}
          {geocoder && <p className="muted">{t('geoSearchPrivacy')}</p>}
          {geocoderPolicy && (
            <>
              <a href={geocoderPolicy} target="_blank" rel="noreferrer">
                {t('geoProviderTerms')}
              </a>
              <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
                © OpenStreetMap contributors
              </a>
            </>
          )}
        </form>
        {candidates.map((candidate) => (
          <button
            type="button"
            className="geo-action"
            key={candidate.id}
            onClick={() =>
              setFields((old) => ({
                ...old,
                label: old.label || candidate.label.slice(0, 150),
                country: candidate.country,
                lon: String(candidate.coordinates[0]),
                lat: String(candidate.coordinates[1]),
                source: candidate.source,
                method: 'geocoder',
                candidate: candidate.id,
                confirmed: false,
              }))
            }
          >
            {candidate.label}
          </button>
        ))}
        <form
          className="analytics-controls"
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          <label className="studio-field">
            {t('geoSchool')}
            <input
              data-geo-field="label"
              required
              maxLength={150}
              value={fields.label}
              onChange={(event) => setFields({ ...fields, label: event.target.value })}
            />
          </label>
          <label className="studio-field">
            {t('geoCountry')}
            <input
              data-geo-field="country"
              maxLength={2}
              pattern="[A-Z]{2}"
              value={fields.country}
              onChange={(event) =>
                setFields({
                  ...fields,
                  country: event.target.value.toUpperCase(),
                  confirmed: false,
                })
              }
            />
          </label>
          {(['lon', 'lat'] as const).map((axis) => (
            <label className="studio-field" key={axis}>
              {t('geo_' + axis)}
              <input
                data-geo-field={axis}
                type="number"
                step="any"
                min={axis === 'lat' ? -85 : -180}
                max={axis === 'lat' ? 85 : 180}
                required
                value={fields[axis]}
                onChange={(event) =>
                  setFields({
                    ...fields,
                    [axis]: event.target.value,
                    confirmed: false,
                    method: 'manual',
                    candidate: '',
                  })
                }
              />
            </label>
          ))}
          <label className="studio-field">
            {t('geoRadius')}
            <input
              data-geo-field="radius"
              type="number"
              min="50"
              max="2000"
              step="any"
              required
              value={fields.radius}
              onChange={(event) => setFields({ ...fields, radius: event.target.value })}
            />
          </label>
          <label className="studio-field">
            {t('geoSource')}
            <input
              data-geo-field="source"
              required
              maxLength={500}
              value={fields.source}
              onChange={(event) => setFields({ ...fields, source: event.target.value })}
            />
          </label>
          <button type="button" className="geo-action" onClick={() => setPick('site')}>
            {t('geoPickPoint')}
          </button>
          <label className="studio-check">
            <input
              data-geo-confirm
              type="checkbox"
              checked={fields.confirmed}
              required
              onChange={(event) => setFields({ ...fields, confirmed: event.target.checked })}
            />
            {t('geoConfirmSchool')}
          </label>
          <button type="submit" className="geo-action" data-geo-save disabled={busy}>
            {t('geoSaveSite')}
          </button>
        </form>
      </details>
      {pick && <p role="status">{t('geoPickHint')}</p>}
      <SplitPane
        className="spatial-split"
        label={t('territoryInspector')}
        initial={74}
        max={82}
        hiddenPane={expanded ? 'second' : undefined}
        first={
          <div className="spatial-canvas" data-spatial-expanded={expanded}>
            <StudyMap
              site={project?.site}
              area={showBoundary ? (project?.area ?? empty) : empty}
              context={showContext ? (project?.context ?? undefined) : undefined}
              roads={visibleFeatures}
              simulated={simulation}
              recommendationMarkers={showRecommendations}
              roadOpacity={opacity / 100}
              layer={layer}
              selected={selected}
              choosing={Boolean(pick)}
              onPoint={(point) => {
                if (pick) clientPoint(pick, point);
              }}
              onSegment={selectSegment}
              onObservation={selectObservation}
            />
            {showLayers && !expanded && layerControls}
          </div>
        }
        second={
          <div className="geo-inspector">
            {inspected && (
              <section className="panel" data-geo-observation-inspector>
                <h2>{t('geoObservationInspector')}</h2>
                {observationMedia && (
                  <div className="media-title">
                    <MediaThumbnail item={observationMedia} />
                    <span>{observationMedia.name}</span>
                  </div>
                )}
                <p>
                  <Badge
                    tone={
                      inspected.method === 'simulated'
                        ? 'simulation'
                        : inspected.confirmed
                          ? 'success'
                          : 'neutral'
                    }
                  >
                    {t('geoMethod_' + inspected.method)}
                  </Badge>{' '}
                  · {inspected.reference}
                </p>
                <p>
                  {inspected.context || t('unknown')} · {inspected.captured_at || t('unknown')}
                </p>
                {observationMedia && <p className="geo-source">{observationMedia.source}</p>}
                <p>
                  SRRI · {span([inspected.assessment.srri.lower, inspected.assessment.srri.upper])}
                </p>
                <p>
                  DQI ·{' '}
                  {inspected.assessment.dqi?.lower != null && inspected.assessment.dqi.upper != null
                    ? span([inspected.assessment.dqi.lower, inspected.assessment.dqi.upper])
                    : t('analyticsUnavailable')}
                </p>
                {selected && (
                  <p>
                    {t('geoSegment')} · {label(selected)}
                  </p>
                )}
                <p>
                  {t('geoLocation_' + inspected.location_quality, {
                    defaultValue: inspected.location_quality,
                  })}
                </p>
                <button
                  type="button"
                  className="geo-action"
                  onClick={() => selectSegment(selected)}
                >
                  {t('geoCloseObservation')}
                </button>
                {onInspect && (
                  <button
                    type="button"
                    className="geo-action"
                    onClick={() => onInspect(inspected.assessment.source_analysis_id)}
                  >
                    {t('studio')}
                  </button>
                )}
                {onMedia && observationMedia && (
                  <Action onClick={() => onMedia(observationMedia)}>{t('media')}</Action>
                )}
                {onAnalytics && (
                  <Action onClick={() => onAnalytics(inspected.assessment.source_analysis_id)}>
                    {t('analytics')}
                  </Action>
                )}
                {onRisk && (
                  <Action
                    onClick={() => onRisk(selection, inspected.assessment.source_analysis_id)}
                  >
                    {t('territoryMode_observation')}
                  </Action>
                )}
              </section>
            )}
            {project && (
              <>
                <section className="panel" data-geo-summary>
                  <h2>{project.site.label}</h2>
                  <dl className="analytics-metrics geo-overview-metrics">
                    {simulation && (
                      <div>
                        <dt>{t('recommendationCoverage_simulated')}</dt>
                        <dd>
                          {num(
                            project.segments.filter((row) => row.simulated_observations?.length)
                              .length,
                          )}{' '}
                          / {num(project.segments.length)}
                        </dd>
                      </div>
                    )}
                    <div>
                      <dt>{t('geoSegment')}</dt>
                      <dd>{num(project.segments.length)}</dd>
                    </div>
                    <div>
                      <dt>{t('geoLayer_coverage')}</dt>
                      <dd>
                        {project.segments.length
                          ? new Intl.NumberFormat(regionalLocale(i18n.language), {
                              style: 'percent',
                              maximumFractionDigits: 1,
                            }).format(
                              project.segments.filter(({ observations }) => observations.length > 0)
                                .length / project.segments.length,
                            )
                          : t('unknown')}
                      </dd>
                    </div>
                  </dl>
                  <p className="muted">{t('geoResearchBuffer')}</p>
                  <p>
                    {project.site.coordinates.map((value) => coordinate.format(value)).join(', ')} ·{' '}
                    {project.site.metric_crs} · {num(project.site.radius_m)} m ·{' '}
                    {num(project.site.area_m2)} m²
                  </p>
                  {project.site.geographic_demo && <p>{t('geoDemoSite')}</p>}
                  {project.context && <p>{t('geoOfflineContext')}</p>}
                  <details>
                    <summary>{t('geoSource')}</summary>
                    <p>
                      {project.site.source} · {project.site.confirmed_at}
                    </p>
                    {project.context && (
                      <p data-geo-context>
                        {t('geoOfflineContext')} · {project.context.source} ·{' '}
                        {project.context.acquired_at} · {project.context.raw_sha256}
                      </p>
                    )}
                    {project.network && (
                      <p>
                        {t('geoNetwork')} · {project.network.source} · {project.network.acquired_at}{' '}
                        · {project.network.osm_timestamp} · {project.network.raw_sha256}
                      </p>
                    )}
                  </details>
                  {layer === 'metadata' && project.crossings.length > 0 && (
                    <details>
                      <summary>
                        {t('geoCrossingNodes')} · {project.crossings.length}
                      </summary>
                      {project.crossings.map(({ osm_node_id, osm_tags }) => (
                        <p key={osm_node_id}>
                          OSM {osm_node_id} ·{' '}
                          {Object.entries(osm_tags)
                            .map(([name, value]) => name + '=' + value)
                            .join(' · ')}
                        </p>
                      ))}
                    </details>
                  )}
                  {!project.network && <p>{t('geoNoRoads')}</p>}
                  <details className="geo-export-menu">
                    <summary>{t('polishExportGeography')}</summary>
                    <div className="analytics-controls">
                      {['area', 'roads', 'assessments', 'project', 'csv'].map((kind) => (
                        <button
                          type="button"
                          className="geo-action"
                          data-geo-export={kind}
                          key={kind}
                          disabled={busy}
                          onClick={() => void download(kind)}
                        >
                          {t('geoExport_' + kind)}
                        </button>
                      ))}
                    </div>
                  </details>
                </section>
                {!!project.segments.length && (
                  <section className="panel">
                    <h2>{t('geoSegment')}</h2>
                    <label className="studio-field">
                      {t('geoSegment')}
                      <select
                        data-geo-segment
                        value={selected}
                        onChange={(event) => selectSegment(event.target.value)}
                      >
                        <option value="">{t('geoChoose')}</option>
                        {project.segments.map((row) => (
                          <option value={row.segment_id} key={row.segment_id}>
                            {label(row.segment_id)}
                          </option>
                        ))}
                      </select>
                    </label>
                    {segment && (
                      <div data-geo-inspect>
                        {onRisk && (
                          <Action onClick={() => onRisk(selection)}>
                            {t('territoryMode_segment')}
                          </Action>
                        )}
                        {onRecommend && project.network && (
                          <button
                            type="button"
                            className="geo-action"
                            onClick={() =>
                              onRecommend({
                                site,
                                snapshot: project.network!.id,
                                segment: selected,
                              })
                            }
                          >
                            {t('recommendations')}
                          </button>
                        )}
                        <p>
                          {t('geoState_' + segment.state)} ·{' '}
                          {num(road?.properties.length_m as number)} m
                        </p>
                        <p>
                          SRRI {num(segment.srri)} · {t('riskBounds')} {span(segment.srri_bounds)} ·
                          DQI {num(segment.dqi)} · {t('riskBounds')} {span(segment.dqi_bounds)}
                        </p>
                        <p>
                          {t('analyticsEligible')} {num(segment.eligible_seconds)} ·{' '}
                          {t('analyticsCoverage')}{' '}
                          {num(segment.coverage == null ? null : segment.coverage * 100)} % ·{' '}
                          {t('riskAvailableWeight')}{' '}
                          {num(segment.completeness == null ? null : segment.completeness * 100)} %
                        </p>
                        {segment.reasons.map((key) => (
                          <p key={key}>{t('geoReason_' + key)}</p>
                        ))}
                        {!!segment.missing_indicators.length && (
                          <p>
                            {t('riskMissing')} ·{' '}
                            {segment.missing_indicators
                              .map((key) =>
                                t('riskIndicator_' + key, {
                                  defaultValue: t('metric_' + key, { defaultValue: key }),
                                }),
                              )
                              .join(', ')}
                          </p>
                        )}
                        <details>
                          <summary>{t('geoMetadata')}</summary>
                          {Object.entries(
                            (road?.properties.osm_tags ?? {}) as Record<string, string>,
                          ).map(([key, value]) => (
                            <p key={key}>
                              {key} = {value}
                            </p>
                          ))}
                          <p>{t('geoMetadataLimit')}</p>
                        </details>
                        {Object.entries(segment.pooled).map(([key, value]) => (
                          <p key={key}>
                            {t('riskIndicator_' + key)} · {num(value.value)} ·{' '}
                            {num(value.numerator)} / {num(value.denominator)}
                          </p>
                        ))}
                        {selectedObservations?.map((row) => (
                          <details key={row.id}>
                            <summary>
                              {t('geoMethod_' + row.method)} · {row.assessment.source_analysis_id}
                            </summary>
                            <p>
                              {row.reference} · {row.captured_at ?? t('analyticsUnavailable')} ·{' '}
                              {row.context ?? t('analyticsUnavailable')}
                            </p>
                            <p>
                              {row.assessment.methodology} · {t('riskBounds')}{' '}
                              {num(row.assessment.srri.lower)}–{num(row.assessment.srri.upper)}
                            </p>
                            {Object.values(row.assessment.models).map((model) => (
                              <p key={model.id}>
                                {model.id} · {model.checkpoint_sha256}
                              </p>
                            ))}
                          </details>
                        ))}
                        <div className="analytics-controls">
                          <label className="studio-field">
                            {t('geoCompareSite')}
                            <select
                              value={targetSite}
                              onChange={(event) => {
                                setTargetSite(event.target.value);
                                setTarget(undefined);
                                setTargetSegment('');
                                setComparison('');
                              }}
                            >
                              <option value="">{t('geoChoose')}</option>
                              {sites.map((row) => (
                                <option key={row.id} value={row.id}>
                                  {row.label}
                                </option>
                              ))}
                            </select>
                          </label>
                          {!!target?.segments.length && (
                            <label className="studio-field">
                              {t('geoCompareSegment')}
                              <select
                                value={targetSegment}
                                onChange={(event) => {
                                  setTargetSegment(event.target.value);
                                  setComparison('');
                                }}
                              >
                                <option value="">{t('geoChoose')}</option>
                                {target.segments
                                  .filter((row) => row.segment_id !== selected)
                                  .map((row) => (
                                    <option key={row.segment_id} value={row.segment_id}>
                                      {String(
                                        (
                                          target.roads.features.find(
                                            (item) => item.id === row.segment_id,
                                          )?.properties.osm_tags as
                                            | Record<string, string>
                                            | undefined
                                        )?.name ?? row.segment_id.slice(0, 10),
                                      )}
                                    </option>
                                  ))}
                              </select>
                            </label>
                          )}
                          <button
                            type="button"
                            className="geo-action"
                            disabled={busy || !targetSegment}
                            onClick={() => void compare()}
                          >
                            {t('geoCompare')}
                          </button>
                        </div>
                        {comparison && (
                          <p data-geo-comparison={comparison}>{t('geoComparison_' + comparison)}</p>
                        )}
                      </div>
                    )}
                  </section>
                )}
                <details
                  className="panel"
                  data-geo-observation
                  open={initialAnalysis ? true : undefined}
                >
                  <summary>{t('geoObservation')}</summary>
                  <form
                    className="analytics-controls"
                    onSubmit={(event) => {
                      event.preventDefault();
                      void associate();
                    }}
                  >
                    <label className="studio-field">
                      {t('analyticsAnalysis')}
                      <select
                        data-geo-analysis
                        value={observation.analysis}
                        required
                        onChange={(event) =>
                          setObservation({
                            ...observation,
                            analysis: event.target.value,
                            confirmed: false,
                          })
                        }
                      >
                        <option value="">{t('geoChoose')}</option>
                        {jobs.map((row) => (
                          <option key={row.id} value={row.id}>
                            {row.media_name || row.id}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="studio-field">
                      {t('geoMethod')}
                      <select
                        data-geo-method
                        value={observation.method}
                        onChange={(event) =>
                          setObservation({
                            ...observation,
                            method: event.target.value,
                            confirmed: false,
                          })
                        }
                      >
                        {(simulation
                          ? ['unknown', 'simulated', 'illustrative']
                          : ['unknown', 'manual', 'metadata', 'approximate', 'illustrative']
                        ).map((key) => (
                          <option key={key} value={key}>
                            {t('geoMethod_' + key)}
                          </option>
                        ))}
                      </select>
                    </label>
                    {located && (
                      <>
                        {(['lon', 'lat'] as const).map((axis) => (
                          <label className="studio-field" key={axis}>
                            {t('geo_' + axis)}
                            <input
                              data-geo-observation-point={axis}
                              type="number"
                              step="any"
                              min={axis === 'lat' ? -85 : -180}
                              max={axis === 'lat' ? 85 : 180}
                              required
                              value={observation[axis]}
                              onChange={(event) =>
                                setObservation({
                                  ...observation,
                                  [axis]: event.target.value,
                                  confirmed: false,
                                })
                              }
                            />
                          </label>
                        ))}
                        <button
                          type="button"
                          className="geo-action"
                          onClick={() => setPick('observation')}
                        >
                          {t('geoPickPoint')}
                        </button>
                      </>
                    )}
                    {onRecommend && observation.analysis && (
                      <button
                        type="button"
                        className="geo-action"
                        disabled={busy}
                        onClick={() => void inspectPhoto()}
                      >
                        {t('geoInspectPhoto')}
                      </button>
                    )}
                    {observation.method === 'metadata' &&
                      gpsCandidate?.analysis === observation.analysis && (
                        <output>
                          {gpsCandidate.point.map((value) => coordinate.format(value)).join(', ')}
                        </output>
                      )}
                    {!onRecommend && observation.method === 'metadata' && (
                      <label className="studio-field">
                        {t('geoInspectPhoto')}
                        <input
                          type="file"
                          accept="image/jpeg,image/png,image/webp"
                          onChange={(event) => {
                            const file = event.target.files?.[0];
                            if (file) void inspectPhoto(file);
                          }}
                        />
                      </label>
                    )}
                    <label className="studio-field">
                      {t('geoSource')}
                      <input
                        data-geo-observation-source
                        required
                        maxLength={500}
                        value={observation.reference}
                        onChange={(event) =>
                          setObservation({ ...observation, reference: event.target.value })
                        }
                      />
                    </label>
                    <label className="studio-field">
                      {t('geoContext')}
                      <input
                        maxLength={500}
                        value={observation.context}
                        onChange={(event) =>
                          setObservation({ ...observation, context: event.target.value })
                        }
                      />
                    </label>
                    {observation.method !== 'simulated' && (
                      <label className="studio-field">
                        {t('geoCapture')}
                        <input
                          type="datetime-local"
                          value={observation.captured}
                          onChange={(event) =>
                            setObservation({ ...observation, captured: event.target.value })
                          }
                        />
                      </label>
                    )}
                    <label className="studio-field">
                      {t('geoAssessmentConfig')}
                      <input
                        type="file"
                        accept=".json,application/json"
                        onChange={(event) => {
                          const file = event.target.files?.[0];
                          if (file)
                            void action(async () => {
                              if (file.size > 2000000) throw new Error();
                              const parsed = JSON.parse(await file.text());
                              setConfig(parsed.configuration ?? parsed);
                              setNotice('config_loaded');
                            });
                          else setConfig(undefined);
                        }}
                      />
                    </label>
                    {['manual', 'metadata'].includes(observation.method) && (
                      <label className="studio-check">
                        <input
                          type="checkbox"
                          checked={observation.confirmed}
                          required={observation.method === 'manual'}
                          onChange={(event) =>
                            setObservation({ ...observation, confirmed: event.target.checked })
                          }
                        />
                        {t('geoConfirmObservation')}
                      </label>
                    )}
                    {selected && observation.method !== 'unknown' && (
                      <button
                        type="button"
                        className="geo-action"
                        onClick={() =>
                          setJoined((items) =>
                            items.includes(selected)
                              ? items.filter((id) => id !== selected)
                              : [...items, selected].slice(0, 8),
                          )
                        }
                      >
                        {t(joined.includes(selected) ? 'geoRemoveSegment' : 'geoAddSegment')}
                      </button>
                    )}
                    <button
                      data-geo-link
                      type="submit"
                      className="geo-action"
                      disabled={busy || !jobs.length}
                    >
                      {t('geoSaveObservation')}
                    </button>
                  </form>
                  {observation.method !== 'unknown' && (
                    <p className="muted">
                      {t('geoLinkedSegments')} ·{' '}
                      {(joined.length ? joined : selected ? [selected] : []).map(label).join(', ')}
                    </p>
                  )}
                  {project.observations.map((row) => (
                    <p key={row.id} data-geo-observation-method={row.method}>
                      <button
                        type="button"
                        className="geo-action"
                        onClick={() => selectObservation(row.id)}
                      >
                        {t('geoMethod_' + row.method)} · {row.reference}
                      </button>
                    </p>
                  ))}
                </details>
              </>
            )}
          </div>
        }
      />
      {project && (
        <details className="panel geo-road-list" data-spatial-data>
          <summary>{t('territoryData')}</summary>
          <ViewTabs
            tabs={(['roads', 'observations', 'recommendations', 'site'] as const).map((value) => ({
              value,
              label: t('territoryData_' + value),
            }))}
            value={dataTab}
            onChange={setDataTab}
            label={t('territoryData')}
            panel="geographic-data"
          />
          <div id="geographic-data" role="tabpanel" aria-labelledby={`geographic-data-${dataTab}`}>
            {dataTab !== 'site' && (
              <label className="studio-field">
                {t('territorySearchData')}
                <input
                  data-spatial-search
                  type="search"
                  value={roadSearch}
                  onChange={(event) => setRoadSearch(event.target.value)}
                />
              </label>
            )}
            {dataTab === 'roads' && (
              <div className="table-scroll">
                <table className="analytics-table">
                  <thead>
                    <tr>
                      <th>{t('geoSegment')}</th>
                      <th>SRRI</th>
                      <th>DQI</th>
                      <th>{t('geoLayer_coverage')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {project.segments
                      .filter(({ segment_id }) => matches(label(segment_id) + ' ' + segment_id))
                      .map((row) => (
                        <tr key={row.segment_id} aria-selected={row.segment_id === selected}>
                          <td>
                            <button
                              className="geo-action"
                              type="button"
                              onClick={() => selectSegment(row.segment_id)}
                            >
                              {label(row.segment_id)}
                            </button>
                          </td>
                          <td>
                            {row.srri == null && row.srri_bounds
                              ? row.srri_bounds.map(num).join('–')
                              : num(row.srri)}
                          </td>
                          <td>
                            {row.dqi == null && row.dqi_bounds
                              ? row.dqi_bounds.map(num).join('–')
                              : num(row.dqi)}
                          </td>
                          <td>{t('geoState_' + row.state)}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            )}
            {dataTab === 'observations' && (
              <div className="table-scroll">
                <table className="analytics-table">
                  <thead>
                    <tr>
                      <th>{t('geoObservation')}</th>
                      <th>{t('geoMethod')}</th>
                      <th>{t('geoSegment')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {project.observations
                      .filter(
                        (row) =>
                          (!row.snapshot_id || row.snapshot_id === project.network?.id) &&
                          matches(
                            `${row.reference} ${media.find((asset) => asset.sha256 === row.source_sha256)?.name ?? ''}`,
                          ),
                      )
                      .map((row) => (
                        <tr key={row.id} aria-selected={row.id === observationId}>
                          <td>
                            <Action onClick={() => selectObservation(row.id)}>
                              {media.find((asset) => asset.sha256 === row.source_sha256)?.name ??
                                row.reference}
                            </Action>
                          </td>
                          <td>{t('geoMethod_' + row.method)}</td>
                          <td>
                            {row.segment_ids.map(label).join(', ') || t('analyticsUnavailable')}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            )}
            {dataTab === 'recommendations' && (
              <div className="table-scroll">
                <table className="analytics-table">
                  <thead>
                    <tr>
                      <th>{t('recommendations')}</th>
                      <th>{t('geoSegment')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {currentRecommendations
                      .filter((row) =>
                        matches(
                          `${t('rec_' + row.rule)} ${label(row.segment_id)} ${row.segment_id}`,
                        ),
                      )
                      .map((row) => (
                        <tr key={row.id} aria-selected={row.segment_id === selected}>
                          <td>
                            <Action onClick={() => selectSegment(row.segment_id)}>
                              {t('rec_' + row.rule)}
                            </Action>
                          </td>
                          <td>{label(row.segment_id)}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            )}
            {dataTab === 'site' && (
              <dl className="analytics-metrics">
                <div>
                  <dt>{t('geoSite')}</dt>
                  <dd>{project.site.label}</dd>
                </div>
                <div>
                  <dt>{t('recommendationCoverage_total')}</dt>
                  <dd>{num(project.segments.length)}</dd>
                </div>
                <div>
                  <dt>{t('territoryConfirmed')}</dt>
                  <dd>{num(project.segments.filter((row) => row.observations.length).length)}</dd>
                </div>
                {simulation && (
                  <div>
                    <dt>{t('recommendationCoverage_simulated')}</dt>
                    <dd>
                      {num(
                        project.segments.filter((row) => row.simulated_observations?.length).length,
                      )}
                    </dd>
                  </div>
                )}
                <div>
                  <dt>{t('recommendations')}</dt>
                  <dd>{num(currentRecommendations.length)}</dd>
                </div>
              </dl>
            )}
          </div>
        </details>
      )}
    </div>
  );
}
