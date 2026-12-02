import { useEffect, useRef, useState } from 'react';
import { Download, FolderOpen, Play, RefreshCw, Square } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { AnalysisRequestError, readEngine } from './engine';
import type {
  AnalysisConfig,
  AnalysisJob,
  AnalysisResult,
  DetectionFrame,
  ModelChoice,
} from './analysis-types';

const terminal = new Set(['completed', 'failed', 'cancelled', 'interrupted']);
const imageExtensions = new Set(['jpg', 'jpeg', 'png', 'webp']);
const videoExtensions = new Set(['mp4', 'mov', 'avi', 'webm', 'ogv']);

async function connection() {
  const engine = await readEngine();
  if (!engine) throw new Error('engine_starting');
  return engine;
}

function useMediaUrl(file: File | null) {
  const [value, setValue] = useState('');
  useEffect(() => {
    if (!file) {
      setValue('');
      return;
    }
    const url = URL.createObjectURL(file);
    setValue(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return value;
}

function Overlay({ frame }: { frame: DetectionFrame | undefined }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { t } = useTranslation();
  useEffect(() => {
    const element = canvas.current;
    const ctx = element?.getContext('2d');
    if (!element || !ctx) return;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, element.width, element.height);
    if (!frame) return;
    const scale = Math.min(1, 2000 / Math.max(frame.width, frame.height));
    element.width = Math.max(1, Math.round(frame.width * scale));
    element.height = Math.max(1, Math.round(frame.height * scale));
    ctx.setTransform(element.width / frame.width, 0, 0, element.height / frame.height, 0, 0);
    const unit = Math.max(1, frame.width / 500);
    ctx.lineWidth = 2 * unit;
    ctx.font = `${13 * unit}px sans-serif`;
    for (const item of frame.detections) {
      const { x1, y1, x2, y2 } = item.box;
      ctx.strokeStyle = '#48efcd';
      ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
      const label = `${t(`class_${item.label}`)} ${Math.round(item.confidence * 100)}%`;
      const y = Math.max(15 * unit, y1);
      ctx.fillStyle = '#08272e';
      ctx.fillRect(x1, y - 15 * unit, ctx.measureText(label).width + 8 * unit, 15 * unit);
      ctx.fillStyle = '#eafffa';
      ctx.fillText(label, x1 + 4 * unit, y - 3 * unit);
    }
  }, [frame, t]);
  return <canvas ref={canvas} aria-hidden="true" className="studio-overlay" />;
}

export function AnalysisStudio() {
  const { t, i18n } = useTranslation();
  const [models, setModels] = useState<ModelChoice[]>([]);
  const [modelId, setModelId] = useState('');
  const [recent, setRecent] = useState<AnalysisJob[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [confidence, setConfidence] = useState(0.25);
  const [sampleHz, setSampleHz] = useState(1);
  const [device, setDevice] = useState<'cuda' | 'cpu'>('cuda');
  const [acknowledged, setAcknowledged] = useState(false);
  const [classes, setClasses] = useState<number[]>([]);
  const [job, setJob] = useState<AnalysisJob | null>(null);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [previewJobId, setPreviewJobId] = useState('');
  const [fingerprint, setFingerprint] = useState<{ file: File; sha256: string } | null>(null);
  const [videoTime, setVideoTime] = useState(0);
  const [error, setError] = useState('');
  const [uploading, setUploading] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const video = useRef<HTMLVideoElement>(null);
  const upload = useRef<AbortController | null>(null);
  const url = useMediaUrl(file);
  const chosen = models.find((option) => option.model.id === modelId);
  const jobId = job?.id;
  const running = job !== null && !terminal.has(job.status);
  const extension = file?.name.split('.').at(-1)?.toLowerCase() ?? '';
  const kind = videoExtensions.has(extension) ? 'video' : 'image';
  const experimental = chosen?.model.lifecycle !== 'production_approved';
  const source = result?.source;
  const fromCurrentRun = result !== null && result.id === previewJobId;

  useEffect(() => {
    if (!file || !source || fromCurrentRun || file.size !== source.bytes) return;
    let active = true;
    async function hashFile(selected: File) {
      const digest = await crypto.subtle.digest('SHA-256', await selected.arrayBuffer());
      if (active) {
        setFingerprint({
          file: selected,
          sha256: Array.from(new Uint8Array(digest), (byte) =>
            byte.toString(16).padStart(2, '0'),
          ).join(''),
        });
      }
    }
    void hashFile(file).catch(() => {
      if (active) setError('preview_unverified');
    });
    return () => {
      active = false;
    };
  }, [file, source, fromCurrentRun]);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const engine = await connection();
        const [list, jobs] = await Promise.all([
          engine.detectionModels(controller.signal),
          engine.analysisJobs(controller.signal),
        ]);
        if (controller.signal.aborted) return;
        setModels(list);
        setRecent(jobs.slice(-8).reverse());
        const preferred =
          list.find((option) =>
            ['production_approved', 'evaluated', 'trained'].includes(option.model.lifecycle),
          ) ??
          list.find((option) => option.model.lifecycle === 'pretrained_reference') ??
          list[0];
        setModelId((current) => current || preferred?.model.id || '');
      } catch {
        if (!controller.signal.aborted) setError('request_failed');
      }
    }
    void load();
    return () => controller.abort();
  }, [refresh]);

  useEffect(() => () => upload.current?.abort(), []);

  useEffect(() => {
    if (!jobId) return;
    const id = jobId;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let revision = -1;
    async function watch() {
      try {
        const engine = await connection();
        const events = await engine.analysisEvents(id, revision, controller.signal);
        if (controller.signal.aborted) return;
        const latest = events.at(-1);
        if (latest) {
          revision = latest.progress.sequence;
          setJob(latest);
          if (terminal.has(latest.status)) {
            if (latest.result_available) {
              const outcome = await engine.analysisResult(id, controller.signal);
              if (!controller.signal.aborted) setResult(outcome);
            }
            setRecent((previous) =>
              [latest, ...previous.filter((entry) => entry.id !== id)].slice(0, 8),
            );
            return;
          }
        }
        timer = setTimeout(() => void watch(), 400);
      } catch {
        if (!controller.signal.aborted) setError('request_failed');
      }
    }
    void watch();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [jobId, refresh]);

  async function start() {
    if (!file || !chosen) return;
    const controller = new AbortController();
    upload.current = controller;
    setError('');
    setUploading(true);
    setResult(null);
    try {
      const engine = await connection();
      const configuration: AnalysisConfig = {
        model_id: modelId,
        kind,
        extension,
        confidence,
        classes,
        sample_hz: sampleHz,
        device,
        allow_experimental: acknowledged,
      };
      const started = await engine.startAnalysis(file, configuration, controller.signal);
      setJob(started);
      setPreviewJobId(started.id);
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(failure instanceof AnalysisRequestError ? failure.code : 'request_failed');
      }
    } finally {
      setUploading(false);
      upload.current = null;
    }
  }

  async function cancel() {
    if (uploading) {
      upload.current?.abort();
      return;
    }
    if (!jobId) return;
    try {
      const engine = await connection();
      const view = await engine.cancelAnalysis(jobId, AbortSignal.timeout(5000));
      setJob(view);
    } catch {
      setError('request_failed');
    }
  }

  function exportResult() {
    if (!result) return;
    const blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' });
    const address = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = address;
    anchor.download = `hodos-${result.id}.json`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(address), 1000);
  }

  const format = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 2 });
  const previewMatches =
    fromCurrentRun ||
    (source && fingerprint && fingerprint.file === file && fingerprint.sha256 === source.sha256);
  const previewMismatch =
    source &&
    file &&
    !fromCurrentRun &&
    (file.size !== source.bytes ||
      (fingerprint?.file === file && fingerprint.sha256 !== source.sha256));
  const frames = result?.frames ?? [];
  const frame = frames.reduce<DetectionFrame | undefined>((best, candidate) => {
    const delta = Math.abs((candidate.timestamp_seconds ?? 0) - videoTime);
    return !best || delta < Math.abs((best.timestamp_seconds ?? 0) - videoTime) ? candidate : best;
  }, undefined);
  const overlayFrame =
    previewMatches &&
    (kind === 'image' ||
      (frame?.timestamp_seconds != null &&
        Math.abs(frame.timestamp_seconds - videoTime) <=
          0.55 / (job?.configuration.sample_hz ?? 1)))
      ? frame
      : undefined;
  const alert = error || job?.error;

  return (
    <div className="studio-grid">
      <section className="panel studio-controls" aria-labelledby="studio-input">
        <div className="panel-heading">
          <h2 id="studio-input">{t('studioConfigure')}</h2>
          <button
            className="icon-button"
            type="button"
            aria-label={t('labRefresh')}
            onClick={() => {
              setError('');
              setRefresh((value) => value + 1);
            }}
          >
            <RefreshCw size={16} />
          </button>
        </div>
        <label className="studio-file">
          <FolderOpen size={17} />
          <span>{file?.name ?? t('studioChoose')}</span>
          <input
            type="file"
            aria-label={t('studioChoose')}
            accept=".jpg,.jpeg,.png,.webp,.mp4,.mov,.avi,.webm,.ogv"
            disabled={running || uploading}
            onChange={(event) => {
              const next = event.target.files?.[0] ?? null;
              const suffix = next?.name.split('.').at(-1)?.toLowerCase() ?? '';
              if (next && !imageExtensions.has(suffix) && !videoExtensions.has(suffix)) {
                setError('image_unsupported');
                return;
              }
              setError('');
              setFile(next);
              setFingerprint(null);
              setPreviewJobId('');
              setVideoTime(0);
            }}
          />
        </label>
        <label className="studio-field">
          {t('studioModel')}
          <select
            value={modelId}
            disabled={running || uploading}
            onChange={(event) => {
              setModelId(event.target.value);
              setClasses([]);
              setAcknowledged(false);
            }}
          >
            {models.length === 0 && <option value="">{t('labEmpty')}</option>}
            {models.map(({ model }) => (
              <option key={model.id} value={model.id}>
                {model.id} · {t(`labState_${model.lifecycle}`)}
              </option>
            ))}
          </select>
        </label>
        {chosen && (
          <p className="muted studio-provenance" title={chosen.model.checkpoint_sha256}>
            {chosen.model.architecture} · {chosen.model.version} · SHA-256{' '}
            {chosen.model.checkpoint_sha256.slice(0, 12)}
          </p>
        )}
        {chosen && experimental && (
          <label className="studio-check">
            <input
              type="checkbox"
              checked={acknowledged}
              disabled={running || uploading}
              onChange={(event) => setAcknowledged(event.target.checked)}
            />
            {t('studioExperimental')}
          </label>
        )}
        <div className="studio-options">
          <label className="studio-field">
            {t('studioConfidence')}
            <input
              type="number"
              min="0.01"
              max="1"
              step="0.05"
              value={confidence}
              disabled={running || uploading}
              onChange={(event) => setConfidence(Number(event.target.value))}
            />
          </label>
          <label className="studio-field">
            {t('studioDevice')}
            <select
              value={device}
              disabled={running || uploading}
              onChange={(event) => setDevice(event.target.value as 'cuda' | 'cpu')}
            >
              <option value="cuda">CUDA</option>
              <option value="cpu">CPU</option>
            </select>
          </label>
          {kind === 'video' && (
            <label className="studio-field">
              {t('studioSample')}
              <input
                type="number"
                min="0.1"
                max="30"
                step="0.1"
                value={sampleHz}
                disabled={running || uploading}
                onChange={(event) => setSampleHz(Number(event.target.value))}
              />
            </label>
          )}
        </div>
        {chosen && (
          <fieldset className="studio-classes" disabled={running || uploading}>
            <legend>{t('studioClasses')}</legend>
            {chosen.classes.map((entry) => (
              <label key={entry.id} className="studio-check">
                <input
                  type="checkbox"
                  checked={classes.includes(entry.id)}
                  onChange={(event) =>
                    setClasses((old) =>
                      event.target.checked
                        ? [...old, entry.id]
                        : old.filter((id) => id !== entry.id),
                    )
                  }
                />
                {t(`class_${entry.name}`)}
              </label>
            ))}
          </fieldset>
        )}
        <div className="studio-actions">
          <button
            type="button"
            className="studio-action primary"
            onClick={() => void start()}
            disabled={
              !file ||
              !chosen ||
              running ||
              uploading ||
              (experimental && !acknowledged) ||
              confidence <= 0 ||
              confidence > 1 ||
              sampleHz < 0.1 ||
              sampleHz > 30
            }
          >
            <Play size={16} />
            {t('studioStart')}
          </button>
          <button
            type="button"
            className="studio-action"
            onClick={() => void cancel()}
            disabled={!running && !uploading}
          >
            <Square size={15} />
            {t('studioCancel')}
          </button>
        </div>
        {uploading && <p role="status">{t('studioImporting')}</p>}
        {job && (
          <div className="studio-progress" role="status">
            <strong data-analysis-status={job.status}>{t(`labState_${job.status}`)}</strong>
            {job.waiting_for_gpu && <p>{t('studioGpuWait')}</p>}
            {running &&
              (job.progress.total_frames ? (
                <progress
                  value={Math.min(job.progress.decoded_frames, job.progress.total_frames)}
                  max={job.progress.total_frames}
                />
              ) : (
                <progress />
              ))}
            <p>
              {t('studioCounts', {
                frames: job.progress.analyzed_frames,
                detections: job.progress.detections,
              })}
            </p>
          </div>
        )}
        {alert && (
          <p className="studio-error" role="alert">
            {t(`studioError_${alert}`, { defaultValue: t('studioError_request_failed') })}
          </p>
        )}
        {recent.length > 0 && (
          <label className="studio-field">
            {t('studioHistory')}
            <select
              value={recent.some((entry) => entry.id === jobId) ? jobId : ''}
              disabled={running || uploading}
              onChange={(event) => {
                const item = recent.find((entry) => entry.id === event.target.value);
                if (item) {
                  setError('');
                  setResult(null);
                  setJob(item);
                }
              }}
            >
              <option value="">—</option>
              {recent.map((entry) => (
                <option key={entry.id} value={entry.id}>
                  {entry.id.slice(0, 8)} · {entry.model.id} · {t(`labState_${entry.status}`)}
                </option>
              ))}
            </select>
          </label>
        )}
      </section>
      <section className="panel studio-review" aria-labelledby="studio-preview">
        <div className="panel-heading">
          <h2 id="studio-preview">{t('studioResults')}</h2>
          <button
            className="icon-button"
            aria-label={t('studioExport')}
            title={t('studioExport')}
            type="button"
            disabled={!result}
            onClick={exportResult}
          >
            <Download size={17} />
          </button>
        </div>
        {url ? (
          <div className="studio-media">
            {kind === 'image' ? (
              <img src={url} alt={t('studioPreview')} />
            ) : (
              <video
                ref={video}
                src={url}
                controls
                preload="metadata"
                onTimeUpdate={(event) => setVideoTime(event.currentTarget.currentTime)}
              />
            )}
            <Overlay frame={overlayFrame} />
          </div>
        ) : (
          <p className="muted">{t('studioNoPreview')}</p>
        )}
        {result?.source && (
          <p className="muted studio-provenance">
            {result.source.width} × {result.source.height} · {result.source.format}
            {result.source.duration_seconds
              ? ` · ${format.format(result.source.duration_seconds)} s`
              : ''}
          </p>
        )}
        {previewMismatch && <p className="muted">{t('studioPreviewMismatch')}</p>}
        {result?.warnings.includes('timestamps_nominal_fps') && (
          <p className="muted">{t('studioNominalTime')}</p>
        )}
        {frames.length > 1 && (
          <label className="studio-field">
            {t('studioFrame')}
            <select
              value={frame?.frame_index}
              onChange={(event) => {
                const time =
                  frames.find((entry) => entry.frame_index === Number(event.target.value))
                    ?.timestamp_seconds ?? 0;
                if (video.current && previewMatches) {
                  video.current.pause();
                  video.current.currentTime = time;
                }
                setVideoTime(time);
              }}
            >
              {frames.map((entry) => (
                <option key={entry.frame_index} value={entry.frame_index}>
                  {entry.frame_index} · {format.format(entry.timestamp_seconds ?? 0)} s
                </option>
              ))}
            </select>
          </label>
        )}
        {frame && (
          <div className="studio-detections">
            <h3>{t('studioFrameDetections', { count: frame.detections.length })}</h3>
            {frame.detections.map((item, index) => (
              <div className="lab-record" key={index}>
                <strong>{t(`class_${item.label}`)}</strong>
                <span>{format.format(item.confidence * 100)}%</span>
                <small>
                  {[item.box.x1, item.box.y1, item.box.x2, item.box.y2]
                    .map((n) => format.format(n))
                    .join(' · ')}{' '}
                  px
                </small>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
