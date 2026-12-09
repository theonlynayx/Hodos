import { regionalLocale } from './preferences';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { projectRequest, type ProjectMedia } from './ProjectWorkspace';

export function StudioMediaDuration({ item }: { item: ProjectMedia }) {
  const { i18n } = useTranslation();
  const anchor = useRef<HTMLSpanElement>(null);
  const [visible, setVisible] = useState(false);
  const [duration, setDuration] = useState<number>();
  useEffect(() => {
    if (visible || !anchor.current) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry?.isIntersecting) setVisible(true);
    });
    observer.observe(anchor.current);
    return () => observer.disconnect();
  }, [visible]);
  useEffect(() => {
    if (!visible || item.state !== 'verified') return;
    const controller = new AbortController();
    void projectRequest<{ duration_seconds?: number }>(
      `current/media/${item.id}/details`,
      controller.signal,
    )
      .then((data) => {
        if (!controller.signal.aborted && typeof data.duration_seconds === 'number')
          setDuration(data.duration_seconds);
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [item.id, item.state, visible]);
  return (
    <span ref={anchor} className="studio-duration" data-studio-duration={duration}>
      {duration === undefined
        ? ''
        : `${new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 1 }).format(duration)} s`}
    </span>
  );
}
