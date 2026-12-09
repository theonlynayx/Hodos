import { regionalLocale } from './preferences';
import { useEffect, useRef, useState } from 'react';
import { Film, ImageIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { projectRequest, type ProjectMedia } from './ProjectWorkspace';

export const isVideoMedia = (item: ProjectMedia) => /\.(mp4|mov|avi|webm|ogv)$/i.test(item.name);

export function useMediaPreview(item: ProjectMedia | undefined, thumbnail = false) {
  const [preview, setPreview] = useState<{ id: string; sha256: string; url: string }>();
  useEffect(() => {
    if (!item || item.state !== 'verified') return;
    const controller = new AbortController();
    let url: string | undefined;
    const path = `current/media/${item.id}/${thumbnail ? 'thumbnail' : 'content'}`;
    void projectRequest<Blob>(path, controller.signal, undefined, 'blob')
      .then((blob) => {
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(blob);
        setPreview({ id: item.id, sha256: item.sha256, url });
      })
      .catch(() => undefined);
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [item, thumbnail]);
  return item &&
    item.state === 'verified' &&
    preview?.id === item.id &&
    preview.sha256 === item.sha256
    ? preview.url
    : undefined;
}

export function MediaThumbnail({ item }: { item: ProjectMedia }) {
  const { t } = useTranslation();
  const container = useRef<HTMLSpanElement>(null);
  const [visible, setVisible] = useState(typeof IntersectionObserver !== 'function');
  const url = useMediaPreview(visible ? item : undefined, true);
  const video = isVideoMedia(item);
  const Icon = video ? Film : ImageIcon;
  useEffect(() => {
    if (visible || !container.current) return;
    const observer = new IntersectionObserver((items) => {
      if (items.some((entry) => entry.isIntersecting)) setVisible(true);
    });
    observer.observe(container.current);
    return () => observer.disconnect();
  }, [visible]);

  return (
    <span ref={container} className="media-thumbnail">
      {url ? <img src={url} alt="" /> : <Icon size={24} aria-hidden="true" />}
      {video && <span className="media-kind">{t('studio_video')}</span>}
    </span>
  );
}

export type MediaDetails = {
  width?: number;
  height?: number;
  fps?: number;
  duration_seconds?: number;
  capture_time?: string;
  gps?: [number, number] | null;
};

export function useMediaDetails(item?: ProjectMedia) {
  const [value, setValue] = useState<MediaDetails & { id: string }>();
  useEffect(() => {
    if (item?.state !== 'verified') return;
    const controller = new AbortController();
    void projectRequest<MediaDetails>(`current/media/${item.id}/details`, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setValue({ ...data, id: item.id });
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [item?.id, item?.state]);
  return item?.state === 'verified' && value?.id === item.id ? value : undefined;
}

export function MediaMetadata({ value }: { value: MediaDetails | undefined }) {
  const { t, i18n } = useTranslation();
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  return (
    <dl className="media-metadata">
      <div>
        <dt>{t('mediaResolution')}</dt>
        <dd>
          {value?.width && value.height
            ? `${value.width} × ${value.height}`
            : t('analyticsUnavailable')}
        </dd>
      </div>
      <div>
        <dt>{t('mediaFrameRate')}</dt>
        <dd>{value?.fps ? number.format(value.fps) : t('analyticsUnavailable')}</dd>
      </div>
      <div>
        <dt>{t('coverage_media_seconds_estimate')}</dt>
        <dd>
          {value?.duration_seconds
            ? `${number.format(value.duration_seconds)} s`
            : t('analyticsUnavailable')}
        </dd>
      </div>
      <div>
        <dt>{t('mediaCaptureTime')}</dt>
        <dd>{value?.capture_time || t('analyticsUnavailable')}</dd>
      </div>
    </dl>
  );
}
