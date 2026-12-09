import { regionalLocale } from './preferences';
import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Film } from 'lucide-react';
import type { DetectionFrame } from './analysis-types';

function videoEvent(video: HTMLVideoElement, name: string, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    const cleanup = () => {
      clearTimeout(timer);
      signal.removeEventListener('abort', fail);
      video.removeEventListener(name, done);
      video.removeEventListener('error', fail);
    };
    const done = () => {
      cleanup();
      resolve();
    };
    const fail = () => {
      cleanup();
      reject(new Error(name));
    };
    const timer = window.setTimeout(fail, 3500);
    video.addEventListener(name, done, { once: true });
    video.addEventListener('error', fail, { once: true });
    signal.addEventListener('abort', fail, { once: true });
  });
}

export function SceneFilmstrip({
  url,
  frames,
  current,
  onSeek,
}: {
  url: string;
  frames: DetectionFrame[];
  current?: number;
  onSeek: (seconds: number) => void;
}) {
  const { t, i18n } = useTranslation();
  const [thumbnails, setThumbnails] = useState<{ url: string; images: Record<number, string> }>();
  const format = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  const samples = useMemo(() => {
    const timed = frames.filter((row) => row.timestamp_seconds != null);
    if (timed.length < 2) return [];
    const size = Math.min(8, timed.length);
    return Array.from(
      { length: size },
      (_, index) => timed[Math.round((index * (timed.length - 1)) / (size - 1))],
    );
  }, [frames]);

  useEffect(() => {
    if (!samples.length) return;
    const controller = new AbortController();
    const decoder = document.createElement('video');
    decoder.preload = 'auto';
    decoder.muted = true;
    const canvas = document.createElement('canvas');
    async function capture() {
      const loaded = videoEvent(decoder, 'loadeddata', controller.signal);
      decoder.src = url;
      await loaded;
      if (decoder.videoWidth <= 0) return;
      canvas.width = 176;
      canvas.height = Math.max(
        1,
        Math.round((canvas.width * decoder.videoHeight) / decoder.videoWidth),
      );
      const context = canvas.getContext('2d');
      if (!context) return;
      const images: Record<number, string> = {};
      for (const sample of samples) {
        if (controller.signal.aborted) return;
        const seconds = sample.timestamp_seconds ?? 0;
        if (Math.abs(decoder.currentTime - seconds) > 0.001) {
          const sought = videoEvent(decoder, 'seeked', controller.signal);
          decoder.currentTime = seconds;
          await sought;
        }
        context.drawImage(decoder, 0, 0, canvas.width, canvas.height);
        images[sample.frame_index] = canvas.toDataURL('image/jpeg', 0.72);
      }
      if (!controller.signal.aborted) setThumbnails({ url, images });
    }
    void capture().catch(() => undefined);
    return () => {
      controller.abort();
      decoder.removeAttribute('src');
      decoder.load();
    };
  }, [samples, url]);

  if (!samples.length) return null;
  return (
    <div
      className="studio-filmstrip"
      data-studio-filmstrip
      role="group"
      aria-label={t('studioFilmstrip')}
    >
      {samples.map(({ frame_index, timestamp_seconds }) => {
        const seconds = timestamp_seconds ?? 0;
        const label = t('studioSeekFrame', { time: format.format(seconds) });
        const preview = thumbnails?.url === url ? thumbnails.images[frame_index] : undefined;
        return (
          <button
            key={frame_index}
            type="button"
            aria-label={label}
            aria-pressed={current === frame_index}
            onClick={() => onSeek(seconds)}
          >
            {preview ? <img src={preview} alt="" /> : <Film aria-hidden="true" size={19} />}
            <span>{format.format(seconds)} s</span>
          </button>
        );
      })}
    </div>
  );
}
