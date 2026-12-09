import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Map as LibreMap,
  Marker,
  NavigationControl,
  ScaleControl,
  setWorkerUrl,
  type ExpressionSpecification,
  type GeoJSONSource,
} from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-csp-worker.js?url';
import 'maplibre-gl/dist/maplibre-gl.css';

export type Position = [number, number];
type Geometry =
  | { type: 'Point'; coordinates: Position }
  | { type: 'LineString'; coordinates: Position[] }
  | { type: 'Polygon'; coordinates: Position[][] };
export type Collection = {
  type: 'FeatureCollection';
  features: Array<{
    type: 'Feature';
    id?: string;
    geometry: Geometry;
    properties: Record<string, unknown>;
  }>;
};
export type Layer = 'srri' | 'dqi' | 'completeness' | 'coverage' | 'unobserved' | 'metadata';
type Props = {
  site?: {
    id: string;
    label?: string;
    coordinates: Position;
    bbox: [number, number, number, number];
  };
  area: Collection;
  context?: Collection;
  roads: Collection;
  layer: Layer;
  selected: string;
  choosing: boolean;
  simulated?: boolean;
  recommendationMarkers?: boolean;
  roadOpacity?: number;
  onPoint?: (point: Position) => void;
  onSegment: (key: string) => void;
  onObservation?: (key: string) => void;
};

const empty: Collection = { type: 'FeatureCollection', features: [] };
const backgrounds = {
  light: {
    ground: '#e5edf1',
    water: '#a8d3e5',
    green: '#b9d8b4',
    buildings: '#b9bcc0',
    stream: '#78adca',
    contextRoad: '#a4aeb8',
    boundary: '#437d95',
    halo: '#ffffff',
    school: '#24465e',
  },
  dark: {
    ground: '#102932',
    water: '#104859',
    green: '#214636',
    buildings: '#244450',
    stream: '#277289',
    contextRoad: '#54707a',
    boundary: '#43e7d7',
    halo: '#193641',
    school: '#2bcbbb',
  },
};
const palette = {
  missing: '#8896a5',
  incomplete: '#8b4466',
  observed: '#6370ab',
  lower: '#7fa9bd',
  upper: '#26326e',
  selected: '#f3a448',
  simulated: '#ac92ff',
};

export function roadColor(layer: Layer, row: Record<string, unknown>) {
  const available = row[layer];
  if (layer === 'unobserved') return row.state === 'unobserved' ? '#526481' : '#b5c5d5';
  if (layer === 'metadata') return row.osm_sidewalk_reported ? palette.observed : palette.missing;
  if (typeof available === 'number') {
    const fraction = Math.min(
      1,
      Math.max(0, available / (layer === 'srri' || layer === 'dqi' ? 100 : 1)),
    );
    const start = [95, 188, 186];
    const end = [41, 90, 179];
    return `rgb(${start.map((value, index) => Math.round(value + fraction * (end[index] - value))).join(',')})`;
  }
  const assessment = row.assessment as
    | { simulated?: boolean; srri_bounds?: unknown; dqi_bounds?: unknown }
    | undefined;
  if (layer === 'srri' || layer === 'dqi') {
    if (!assessment?.[`${layer}_bounds`]) return palette.missing;
  }
  if (row.state === 'partial' || row.state === 'complete')
    return (row.assessment as { simulated?: boolean } | undefined)?.simulated
      ? palette.simulated
      : palette.incomplete;
  return palette.missing;
}

function MapLegend({
  layer,
  context,
  simulated,
  recommendationMarkers,
}: {
  layer: Layer;
  context: boolean;
  simulated?: boolean;
  recommendationMarkers?: boolean;
}) {
  const { t } = useTranslation();
  const values =
    layer === 'unobserved'
      ? [
          ['geoState_unobserved', roadColor(layer, { state: 'unobserved' })],
          ['geoLegendOtherSegments', roadColor(layer, { state: 'complete' })],
        ]
      : layer === 'metadata'
        ? [
            ['geoLegendReportedSidewalk', palette.observed],
            ['geoLegendUnknown', palette.missing],
          ]
        : [
            ['territoryLegendLow', '#5fbcba'],
            ['territoryLegendHigh', '#295ab3'],
            ['geoLegendPartial', palette.incomplete],
            ['geoLegendUnknown', palette.missing],
          ];
  return (
    <div className="map-legend" aria-label={t('geoLegendTitle')}>
      <strong>{t(`geoLayer_${layer}`)}</strong>
      <ul>
        {recommendationMarkers && (
          <li>
            <span
              className="legend-point"
              style={{ backgroundColor: palette.selected }}
              aria-hidden="true"
            />
            {t('recommendations')}
          </li>
        )}
        {simulated && (
          <li>
            <span
              className="legend-point"
              style={{ backgroundColor: palette.simulated }}
              aria-hidden="true"
            />
            {t('geoMethod_simulated')}
          </li>
        )}
        {[...values, ['geoLegendSelected', palette.selected]].map(([label, color]) => (
          <li key={label}>
            <span className="legend-line" style={{ backgroundColor: color }} aria-hidden="true" />
            {t(label, { max: layer === 'srri' || layer === 'dqi' ? '100' : '1' })}
          </li>
        ))}
        <li>
          <span
            className="legend-point"
            style={{ backgroundColor: '#4556a0' }}
            aria-hidden="true"
          />
          {t('geoLegendConfirmedPoint')}
        </li>
        <li>
          <span
            className="legend-point"
            style={{ backgroundColor: '#b77638' }}
            aria-hidden="true"
          />
          {t('geoLegendIllustrativePoint')}
        </li>
        {layer === 'metadata' && (
          <li>
            <span
              className="legend-point"
              style={{ backgroundColor: '#674e93' }}
              aria-hidden="true"
            />
            {t('geoCrossingNodes')}
          </li>
        )}
        {context && <li>{t('geoContextLegend')}</li>}
      </ul>
    </div>
  );
}

function rendered(collection: Collection, layer: Layer, selected: string): Collection {
  return {
    ...collection,
    features: collection.features
      .filter((feature) => feature.properties.kind !== 'crossing' || layer === 'metadata')
      .map((feature) => ({
        ...feature,
        properties: {
          ...feature.properties,
          color: feature.id === selected ? palette.selected : roadColor(layer, feature.properties),
          highlight: feature.id === selected,
          hierarchy:
            ['motorway', 'trunk', 'primary', 'secondary', 'tertiary'].indexOf(
              String((feature.properties.osm_tags as Record<string, unknown> | undefined)?.highway),
            ) + 1,
        },
      })),
  };
}

setWorkerUrl(workerUrl);
const kind = (value: string): ExpressionSpecification => ['==', ['get', 'kind'], value];

export function StudyMap(props: Props) {
  const { t } = useTranslation();
  const element = useRef<HTMLDivElement>(null);
  const instance = useRef<LibreMap | null>(null);
  const state = useRef(props);
  const [ready, setReady] = useState(false);
  const [fallback, setFallback] = useState(false);
  const [fallbackZoom, setFallbackZoom] = useState(1);
  const [systemDark, setSystemDark] = useState(
    () => window.matchMedia?.('(prefers-color-scheme: dark)')?.matches ?? false,
  );
  const explicitTheme = document.documentElement.dataset.theme;
  const colors =
    backgrounds[
      explicitTheme === 'dark' || (explicitTheme !== 'light' && systemDark) ? 'dark' : 'light'
    ];
  useEffect(() => {
    const media = window.matchMedia?.('(prefers-color-scheme: dark)');
    const update = () => setSystemDark(Boolean(media?.matches));
    media?.addEventListener('change', update);
    return () => media?.removeEventListener('change', update);
  }, []);
  useEffect(() => {
    state.current = props;
  }, [props]);

  useEffect(() => {
    if (!element.current) return;
    let map: LibreMap | undefined;
    try {
      map = new LibreMap({
        container: element.current,
        center: [127.8, 36.3],
        zoom: 6.5,
        maxZoom: 20,
        attributionControl: false,
        renderWorldCopies: false,
        style: {
          version: 8,
          sources: {
            context: { type: 'geojson', data: empty },
            area: { type: 'geojson', data: empty },
            roads: { type: 'geojson', data: empty },
          },
          layers: [
            { id: 'ground', type: 'background', paint: { 'background-color': '#e5edf1' } },
            {
              id: 'context-areas',
              type: 'fill',
              source: 'context',
              filter: ['==', ['geometry-type'], 'Polygon'],
              paint: {
                'fill-color': [
                  'match',
                  ['get', 'kind'],
                  'context_water',
                  '#a8d3e5',
                  'context_green',
                  '#b9d8b4',
                  '#b9bcc0',
                ],
                'fill-opacity': 0.75,
              },
            },
            {
              id: 'context-lines',
              type: 'line',
              source: 'context',
              filter: ['==', ['geometry-type'], 'LineString'],
              paint: {
                'line-color': ['case', kind('context_water'), '#78adca', '#a4aeb8'],
                'line-width': 1.5,
              },
            },
            {
              id: 'study-fill',
              type: 'fill',
              source: 'area',
              filter: kind('study_area'),
              paint: { 'fill-color': '#4e9fbd', 'fill-opacity': 0.19 },
            },
            {
              id: 'study-boundary',
              type: 'line',
              source: 'area',
              filter: kind('study_area'),
              paint: { 'line-color': '#437d95', 'line-width': 2, 'line-dasharray': [2, 1] },
            },
            {
              id: 'road-outline',
              type: 'line',
              source: 'roads',
              filter: kind('road'),
              layout: { 'line-cap': 'round', 'line-join': 'round' },
              paint: {
                'line-color': '#ffffff',
                'line-width': [
                  'case',
                  ['==', ['get', 'highlight'], true],
                  8,
                  ['>', ['get', 'hierarchy'], 0],
                  5.5,
                  3.2,
                ],
              },
            },
            {
              id: 'road-lines',
              type: 'line',
              source: 'roads',
              filter: kind('road'),
              layout: { 'line-cap': 'round', 'line-join': 'round' },
              paint: {
                'line-color': ['get', 'color'],
                'line-width': [
                  'case',
                  ['==', ['get', 'highlight'], true],
                  5,
                  ['>', ['get', 'hierarchy'], 0],
                  ['match', ['get', 'hierarchy'], [1, 2, 3], 4, 3],
                  1.9,
                ],
              },
            },
            {
              id: 'observation-symbol',
              type: 'symbol',
              source: 'roads',
              filter: kind('observation'),
              layout: {
                'icon-image': [
                  'match',
                  ['get', 'marker'],
                  'photo',
                  'photo',
                  'video',
                  'video',
                  'recommendation',
                  'recommendation',
                  'observation-dot',
                ],
                'icon-allow-overlap': true,
              },
            },
            {
              id: 'school',
              type: 'circle',
              source: 'area',
              filter: kind('school'),
              paint: {
                'circle-color': '#24465e',
                'circle-radius': 8,
                'circle-stroke-width': 2,
                'circle-stroke-color': '#fff',
              },
            },
            {
              id: 'crossings',
              type: 'circle',
              source: 'roads',
              filter: kind('crossing'),
              paint: {
                'circle-radius': 3.5,
                'circle-color': '#674e93',
                'circle-stroke-width': 1,
                'circle-stroke-color': '#fff',
              },
            },
            {
              id: 'observation',
              type: 'circle',
              source: 'roads',
              filter: kind('observation'),
              paint: {
                'circle-radius': ['case', ['==', ['get', 'method'], 'simulated'], 7, 6],
                'circle-color': [
                  'case',
                  ['==', ['get', 'method'], 'recommendation'],
                  palette.selected,
                  ['==', ['get', 'method'], 'simulated'],
                  palette.simulated,
                  ['==', ['get', 'confirmed'], true],
                  '#4556a0',
                  '#b77638',
                ],
                'circle-stroke-width': 2,
                'circle-stroke-color': '#fff',
              },
            },
          ],
        },
      });
      const current = map;
      instance.current = current;
      current.addControl(new NavigationControl());
      current.addControl(new ScaleControl({ unit: 'metric' }));
      current.on('load', () => {
        current.moveLayer('observation-symbol');
        for (const marker of ['photo', 'video', 'recommendation', 'observation-dot']) {
          const canvas = document.createElement('canvas');
          canvas.width = canvas.height = 28;
          const context = canvas.getContext('2d');
          if (!context) continue;
          context.scale(2, 2);
          context.lineWidth = 1.3;
          context.strokeStyle = context.fillStyle = '#142239';
          if (marker === 'photo') {
            context.strokeRect(3, 4, 8, 6);
            context.beginPath();
            context.arc(7, 7, 1.4, 0, Math.PI * 2);
            context.stroke();
          } else if (marker === 'video') {
            context.beginPath();
            context.moveTo(5, 3);
            context.lineTo(11, 7);
            context.lineTo(5, 11);
            context.fill();
          } else if (marker === 'recommendation') {
            context.fillRect(6.3, 3, 1.4, 5);
            context.fillRect(6.3, 9.5, 1.4, 1.4);
          } else {
            context.fillRect(6, 6, 2, 2);
          }
          current.addImage(marker, context.getImageData(0, 0, 28, 28), { pixelRatio: 2 });
        }
        setReady(true);
      });
      current.on('error', () => {
        if (!current.isStyleLoaded()) setFallback(true);
      });
      current.on('webglcontextlost', () => setFallback(true));
      current.on('click', (event) => {
        if (state.current.choosing) {
          const point = event.lngLat.wrap();
          state.current.onPoint?.([point.lng, point.lat]);
          return;
        }
        const hit = current.queryRenderedFeatures(event.point, { layers: ['observation'] })[0];
        if (hit?.properties.segment_id && hit.properties.method === 'recommendation') {
          state.current.onSegment(String(hit.properties.segment_id));
          return;
        }
        const observationId = hit?.properties.observation_id ?? hit?.id;
        if (observationId && state.current.onObservation) {
          state.current.onObservation(String(observationId));
          return;
        }
        const found = current.queryRenderedFeatures(event.point, { layers: ['road-outline'] })[0];
        if (found) state.current.onSegment(String(found.properties.segment_id ?? found.id));
      });
    } catch {
      setFallback(true);
    }
    return () => {
      map?.remove();
      instance.current = null;
    };
  }, []);

  useEffect(() => {
    if (!ready || !instance.current) return;
    (instance.current.getSource('context') as GeoJSONSource).setData(props.context ?? empty);
    (instance.current.getSource('area') as GeoJSONSource).setData(props.area);
    (instance.current.getSource('roads') as GeoJSONSource).setData(
      rendered(props.roads, props.layer, props.selected),
    );
  }, [ready, props.context, props.area, props.roads, props.layer, props.selected]);
  useEffect(() => {
    const map = instance.current;
    if (!ready || !map) return;
    for (const layer of ['road-lines', 'road-outline']) {
      map.setPaintProperty(layer, 'line-opacity', props.roadOpacity ?? 1);
    }
  }, [ready, props.roadOpacity]);
  const { context: contextFeatures, site: labelSite, roads: labelRoads } = props;
  useEffect(() => {
    const map = instance.current;
    if (!ready || !map || !labelSite) return;
    const candidates: { name: string; point: Position; school?: boolean }[] = [];
    if (labelSite.label)
      candidates.push({ name: labelSite.label, point: labelSite.coordinates, school: true });
    for (const feature of [...labelRoads.features, ...(contextFeatures?.features ?? [])]) {
      const name =
        feature.properties.name ??
        (feature.properties.osm_tags as Record<string, unknown> | undefined)?.name;
      if (typeof name !== 'string' || !name.trim() || feature.geometry.type === 'Point') continue;
      const coordinates =
        feature.geometry.type === 'Polygon'
          ? feature.geometry.coordinates[0]
          : feature.geometry.coordinates;
      const point = coordinates?.[Math.floor(coordinates.length / 2)];
      if (point) candidates.push({ name, point });
    }
    let labels: Marker[] = [];
    const renderLabels = () => {
      labels.forEach((marker) => marker.remove());
      labels = [];
      const names = new Set<string>();
      const cells = new Set<string>();
      const { clientWidth, clientHeight } = map.getContainer();
      for (const candidate of candidates) {
        if (labels.length >= 20) break;
        if (names.has(candidate.name) || (!candidate.school && map.getZoom() < 14)) continue;
        const { x, y } = map.project(candidate.point);
        if (x < 38 || x > clientWidth - 38 || y < 30 || y > clientHeight - 25) continue;
        const cell = `${Math.floor(x / 150)}/${Math.floor(y / 42)}`;
        if (cells.has(cell)) continue;
        const element = document.createElement('span');
        element.className = candidate.school ? 'offline-map-label school' : 'offline-map-label';
        element.textContent = candidate.name;
        labels.push(
          new Marker({ element, anchor: 'bottom', offset: [0, -9] })
            .setLngLat(candidate.point)
            .addTo(map),
        );
        names.add(candidate.name);
        cells.add(cell);
      }
    };
    renderLabels();
    map.on('moveend', renderLabels);
    map.on('resize', renderLabels);
    return () => {
      map.off('moveend', renderLabels);
      map.off('resize', renderLabels);
      labels.forEach((marker) => marker.remove());
    };
  }, [ready, labelRoads, contextFeatures, labelSite]);
  const { roads: markerRoads, choosing: placementMode } = props;
  useEffect(() => {
    const map = instance.current;
    if (!ready || !map || !state.current.onObservation || placementMode) return;
    const markerCoordinates = new Map<string, Collection['features']>();
    for (const row of markerRoads.features) {
      if (
        row.geometry.type !== 'Point' ||
        row.properties.kind !== 'observation' ||
        !['photo', 'video'].includes(String(row.properties.marker))
      )
        continue;
      const key = row.geometry.coordinates.join(',');
      const group = markerCoordinates.get(key) ?? [];
      group.push(row);
      markerCoordinates.set(key, group);
    }
    const markers: Marker[] = [];
    for (const group of markerCoordinates.values()) {
      const first = group[0];
      if (first.geometry.type !== 'Point') continue;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'geo-marker-target';
      const kind = first.properties.marker === 'video' ? 'studio_video' : 'studio_image';
      const provenance =
        first.properties.method === 'simulated'
          ? t('geoMethod_simulated')
          : t(
              first.properties.confirmed ? 'geoLegendConfirmedPoint' : 'geoLegendIllustrativePoint',
            );
      let active = 0;
      function activateMarker(event: MouseEvent) {
        event.stopPropagation();
        const row = group[active];
        const id = row.properties.observation_id ?? row.id;
        if (id) state.current.onObservation?.(String(id));
        active = (active + 1) % group.length;
      }
      const label =
        group.length > 1 ? t('territoryStackedMarkers', { count: group.length }) : t(kind);
      const matchingProvenance = group.every(
        ({ properties }) =>
          properties.method === first.properties.method &&
          properties.confirmed === first.properties.confirmed,
      );
      button.title = matchingProvenance ? `${label} · ${provenance}` : label;
      button.setAttribute('aria-label', button.title);
      button.dataset.geoMarker = String(first.properties.marker);
      button.dataset.provenance = matchingProvenance
        ? first.properties.method === 'simulated'
          ? 'simulated'
          : first.properties.confirmed
            ? 'confirmed'
            : 'illustrative'
        : 'mixed';
      if (group.length > 1) button.textContent = String(group.length);
      button.addEventListener('click', activateMarker);
      markers.push(
        new Marker({ element: button }).setLngLat(first.geometry.coordinates).addTo(map),
      );
    }
    return () => markers.forEach((marker) => marker.remove());
  }, [ready, markerRoads, placementMode, t]);
  useEffect(() => {
    const map = instance.current;
    if (!ready || !map) return;
    map.setPaintProperty('ground', 'background-color', colors.ground);
    map.setPaintProperty('context-areas', 'fill-color', [
      'match',
      ['get', 'kind'],
      'context_water',
      colors.water,
      'context_green',
      colors.green,
      colors.buildings,
    ]);
    map.setPaintProperty('context-lines', 'line-color', [
      'case',
      kind('context_water'),
      colors.stream,
      colors.contextRoad,
    ]);
    map.setPaintProperty('study-boundary', 'line-color', colors.boundary);
    map.setPaintProperty('road-outline', 'line-color', colors.halo);
    map.setPaintProperty('school', 'circle-color', colors.school);
  }, [ready, colors]);

  useEffect(() => {
    if (ready && instance.current && props.site) {
      instance.current.fitBounds(props.site.bbox, { padding: 38, animate: false, maxZoom: 19 });
    }
  }, [ready, props.site]);
  useEffect(() => {
    if (!element.current || typeof ResizeObserver !== 'function') return;
    const observer = new ResizeObserver(() => instance.current?.resize());
    observer.observe(element.current);
    return () => observer.disconnect();
  }, []);

  const [west, south, east, north] = props.site?.bbox ?? [124, 33, 132, 39];
  const centerX = (west + east) / 2;
  const centerY = (south + north) / 2;
  const inset = 32;
  const scaleX = (656 * fallbackZoom) / (east - west);
  const scaleY = (356 * fallbackZoom) / (north - south);
  const xy = ([x, y]: Position) => [360 + (x - centerX) * scaleX, 210 - (y - centerY) * scaleY];
  const svgFeatures = [
    ...(props.context?.features ?? []),
    ...props.area.features,
    ...rendered(props.roads, props.layer, props.selected).features,
  ];

  return (
    <section className="geo-map-panel" data-selected-segment={props.selected}>
      <div
        data-geo-map={fallback ? 'svg' : ready ? 'maplibre' : 'loading'}
        className={'geo-map' + (props.choosing ? ' geo-picking' : '')}
        ref={element}
        hidden={fallback}
        aria-label={t('geoMap')}
      />
      {props.site && (
        <div className="geo-viewport-actions">
          <button
            type="button"
            className="geo-action"
            onClick={() => {
              if (fallback) setFallbackZoom(1);
              else if (props.site)
                instance.current?.fitBounds(props.site.bbox, { padding: 38, animate: false });
            }}
          >
            {t('territoryFit')}
          </button>
          {!fallback && (
            <button
              type="button"
              className="geo-action"
              onClick={() => {
                if (props.site) instance.current?.setCenter(props.site.coordinates);
              }}
            >
              {t('territoryCenter')}
            </button>
          )}
        </div>
      )}
      {fallback && (
        <>
          <svg
            className="geo-map geo-svg-map"
            viewBox="0 0 720 420"
            aria-label={t('geoMap')}
            onClick={(event) => {
              if (!props.choosing) return;
              const matrix = event.currentTarget.getScreenCTM();
              if (!matrix) return;
              const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(
                matrix.inverse(),
              );
              props.onPoint?.([
                centerX + (point.x - 360) / scaleX,
                centerY - (point.y - 210) / scaleY,
              ]);
            }}
          >
            <rect width="720" height="420" fill="#e5edf1" />
            {svgFeatures.map(({ geometry, properties, id }, index) => {
              const contextual = String(properties.kind).startsWith('context_');
              if (geometry.type === 'Polygon')
                return (
                  <polygon
                    key={index}
                    points={geometry.coordinates[0].map((point) => xy(point).join(',')).join(' ')}
                    fill={
                      properties.kind === 'context_water'
                        ? '#a8d3e5'
                        : properties.kind === 'context_green'
                          ? '#b9d8b4'
                          : contextual
                            ? '#b9bcc0'
                            : '#4e9fbd'
                    }
                    fillOpacity={contextual ? 0.75 : 0.19}
                    stroke={contextual ? 'none' : '#437d95'}
                    strokeDasharray={contextual ? undefined : '4 2'}
                  />
                );
              if (geometry.type === 'LineString')
                return (
                  <polyline
                    key={id}
                    points={geometry.coordinates.map((point) => xy(point).join(',')).join(' ')}
                    stroke={
                      contextual
                        ? properties.kind === 'context_water'
                          ? '#78adca'
                          : '#a4aeb8'
                        : String(properties.color)
                    }
                    fill="none"
                    strokeLinecap="round"
                    strokeWidth={contextual ? 1.5 : id === props.selected ? 6 : 3.5}
                    onClick={() => {
                      if (!contextual && !props.choosing && id) props.onSegment(id);
                    }}
                  />
                );
              const [x, y] = xy(geometry.coordinates);
              return (
                <circle
                  key={id ?? index}
                  cx={x}
                  cy={y}
                  r={properties.kind === 'school' ? 8 : properties.kind === 'crossing' ? 3.5 : 6}
                  fill={
                    properties.kind === 'school'
                      ? '#24465e'
                      : properties.kind === 'crossing'
                        ? '#674e93'
                        : properties.method === 'recommendation'
                          ? palette.selected
                          : properties.method === 'simulated'
                            ? palette.simulated
                            : properties.confirmed
                              ? '#4556a0'
                              : '#b77638'
                  }
                  stroke="white"
                  strokeWidth={2}
                  onClick={() => {
                    if (
                      !props.choosing &&
                      properties.method === 'recommendation' &&
                      properties.segment_id
                    )
                      props.onSegment(String(properties.segment_id));
                    else if (!props.choosing && properties.kind === 'observation' && id)
                      props.onObservation?.(id);
                  }}
                />
              );
            })}
            <text x={inset} y="400" fill="#24465e">
              {t('geoFallback')}
            </text>
          </svg>
          <button
            type="button"
            aria-label={t('geoZoomIn')}
            onClick={() => setFallbackZoom((value) => Math.min(8, value * 1.4))}
          >
            +
          </button>{' '}
          <button
            type="button"
            aria-label={t('geoZoomOut')}
            onClick={() => setFallbackZoom((value) => Math.max(0.5, value / 1.4))}
          >
            −
          </button>
        </>
      )}
      <a
        className="geo-attribution"
        href="https://www.openstreetmap.org/copyright"
        target="_blank"
        rel="noreferrer"
      >
        © OpenStreetMap contributors · ODbL
      </a>
      <MapLegend
        layer={props.layer}
        context={Boolean(props.context)}
        simulated={props.simulated}
        recommendationMarkers={props.recommendationMarkers}
      />
    </section>
  );
}
