import type { Collection, Position } from './StudyMap';

export type OverviewGeography = {
  site: { label: string; coordinates: Position; bbox: [number, number, number, number] };
  area: Collection;
  context?: Collection | null;
  roads: Collection;
};

export function StudyOverviewMap({
  data,
  selected,
}: {
  data: OverviewGeography;
  selected?: string;
}) {
  const [west, south, east, north] = data.site.bbox;
  const longitudeScale = Math.cos(((south + north) / 2) * (Math.PI / 180));
  const width = (east - west) * longitudeScale;
  const height = north - south;
  const scale = Math.min(560 / width, 290 / height);
  const point = ([lon, lat]: Position) => [
    360 + (lon - (west + east) / 2) * longitudeScale * scale,
    190 - (lat - (south + north) / 2) * scale,
  ];
  const points = (coordinates: Position[]) =>
    coordinates.map((row) => point(row).join(',')).join(' ');
  const [cx, cy] = point(data.site.coordinates);
  const boundary = data.area.features.find(({ geometry }) => geometry.type === 'Polygon')?.geometry;
  return (
    <figure className="study-overview-map">
      <svg role="img" aria-label={data.site.label} viewBox="0 0 720 380">
        {data.context?.features.map(({ id, geometry, properties }) =>
          geometry.type === 'Polygon' ? (
            <polygon
              key={id}
              points={points(geometry.coordinates[0])}
              className={String(properties.kind)}
            />
          ) : geometry.type === 'LineString' ? (
            <polyline
              key={id}
              points={points(geometry.coordinates)}
              className="overview-background-road"
            />
          ) : null,
        )}
        {boundary?.type === 'Polygon' && (
          <polygon points={points(boundary.coordinates[0])} className="overview-boundary" />
        )}
        {data.roads.features.map(
          ({ id, geometry }) =>
            geometry.type === 'LineString' && (
              <polyline
                key={id}
                points={points(geometry.coordinates)}
                className={selected === id ? 'overview-road selected' : 'overview-road'}
              />
            ),
        )}
        <circle cx={cx} cy={cy} r="6" className="overview-school" />
      </svg>
      <figcaption>
        {data.site.label}{' '}
        <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
          © OpenStreetMap contributors
        </a>
      </figcaption>
    </figure>
  );
}
