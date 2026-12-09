import { regionalLocale } from './preferences';
import { isVideoMedia, MediaThumbnail } from './MediaThumbnail';
import { projectRequest, sceneLabel, type ProjectMedia } from './ProjectWorkspace';
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Download,
  Film,
  FolderOpen,
  Image as ImageIcon,
  Maximize2,
  PanelLeft,
  PanelRight,
  Pause,
  Play,
  RefreshCw,
  SkipBack,
  SkipForward,
  Square,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { readDefaults } from './preferences';
import { AnalysisRequestError, readEngine } from './engine';
import { GeometryControls, type GeometryDraft } from './CountingGeometry';
import { SceneEvidence } from './SceneEvidence';
import { SceneFilmstrip } from './SceneFilmstrip';
import { Action, Badge, IconAction, SplitPane, Toolbar } from './Foundation';
import { ViewTabs } from './WorkspaceUI';
import { StudioSummary, studioClassColor } from './StudioSummary';
import { StudioMediaDuration } from './StudioMediaDuration';
import { alignedStudioFrame } from './studio-timing';
import type {
  AnalysisConfig,
  AnalysisJob,
  AnalysisResult,
  AnalysisTask,
  CameraMode,
  CountingLine,
  CountingRegion,
  DetectionFrame,
  ModelChoice,
  SceneObservation,
  ScenePoint,
  Track,
} from './analysis-types';

const terminal = new Set(['completed', 'failed', 'cancelled', 'interrupted']);
const imageExtensions = new Set(['jpg', 'jpeg', 'png', 'webp']);
const videoExtensions = new Set(['mp4', 'mov', 'avi', 'webm', 'ogv']);
const tasks: AnalysisTask[] = [
  'detect',
  'track',
  'instance',
  'track_instance',
  'semantic',
  'scene',
];
const trackingTasks = new Set<AnalysisTask>(['track', 'track_instance']);

async function connection() {
  const engine = await readEngine();
  if (!engine) throw new Error('engine_starting');
  return engine;
}

async function fileDigest(file: Blob) {
  const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer());
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('');
}

function useMediaUrl(file: File | null) {
  const [preview, setPreview] = useState<{ file: File; url: string }>();
  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setPreview({ file, url });
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return preview?.file === file ? preview.url : '';
}

function Overlay({
  frame,
  tracks,
  lines,
  regions,
  draft,
  boxes,
  masks,
  trajectories,
  opacity,
  evidence,
}: {
  frame: DetectionFrame | undefined;
  tracks: Track[];
  lines: CountingLine[];
  regions: CountingRegion[];
  draft: GeometryDraft | null;
  boxes: boolean;
  masks: boolean;
  trajectories: boolean;
  opacity: number;
  evidence: SceneObservation | undefined;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { t } = useTranslation();
  useEffect(() => {
    const element = canvas.current;
    const ctx = element?.getContext('2d');
    if (!element || !ctx) return;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, element.width, element.height);
    const width = frame?.width ?? 1000;
    const height = frame?.height ?? 1000;
    const scale = Math.min(1, 2000 / Math.max(width, height));
    element.width = Math.max(1, Math.round(width * scale));
    element.height = Math.max(1, Math.round(height * scale));
    ctx.setTransform(element.width / width, 0, 0, element.height / height, 0, 0);
    const unit = Math.max(1, width / 500);
    ctx.lineWidth = 2 * unit;
    ctx.font = `${13 * unit}px sans-serif`;
    function drawPath(points: ScenePoint[], closed: boolean, color: string) {
      if (!ctx || points.length === 0) return;
      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.beginPath();
      points.forEach(([x, y], index) =>
        index === 0 ? ctx.moveTo(x * width, y * height) : ctx.lineTo(x * width, y * height),
      );
      if (closed) ctx.closePath();
      ctx.stroke();
      for (const [x, y] of points) {
        ctx.beginPath();
        ctx.arc(x * width, y * height, 2.8 * unit, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    lines.forEach((line) => drawPath([line.start, line.end], false, '#ffcc65'));
    regions.forEach((region) => drawPath(region.points, true, '#69b7ff'));
    if (draft) drawPath(draft.points, draft.kind === 'region', '#fff1bb');
    if (frame && trajectories) {
      for (const track of tracks) {
        ctx.beginPath();
        for (const point of track.trajectory) {
          if (point.frame_index > frame.frame_index) break;
          const [x, y] = point.anchor;
          if (point.continuous) ctx.lineTo(x * width, y * height);
          else ctx.moveTo(x * width, y * height);
        }
        ctx.strokeStyle = '#ff8fb6';
        ctx.stroke();
      }
    }
    for (const item of frame?.detections ?? []) {
      if (masks && (item.mask_raster || item.mask)) {
        ctx.globalAlpha = opacity;
        ctx.fillStyle = studioClassColor(item.label);
        const raster = item.mask_raster;
        if (raster) {
          const dx = width / raster.width;
          const dy = height / raster.height;
          let offset = 0;
          ctx.beginPath();
          raster.counts.forEach((length, run) => {
            const end = offset + length;
            if (run % 2 === 1) {
              while (offset < end) {
                const x = offset % raster.width;
                const count = Math.min(end - offset, raster.width - x);
                ctx.rect(x * dx, Math.floor(offset / raster.width) * dy, count * dx, dy);
                offset += count;
              }
            }
            offset = end;
          });
          ctx.fill();
        } else {
          for (const ring of item.mask ?? []) {
            ctx.beginPath();
            ring.forEach(([x, y], index) => (index === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
            ctx.closePath();
            ctx.fill();
          }
        }
        ctx.globalAlpha = 1;
      }
      if (!boxes) continue;
      const { x1, y1, x2, y2 } = item.box;
      ctx.strokeStyle = studioClassColor(item.label);
      ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
      const identity = item.track_id ? `#${item.track_id} ` : '';
      const label = `${identity}${t(`class_${item.label}`)} ${Math.round(item.confidence * 100)}%`;
      const y = Math.max(15 * unit, y1);
      ctx.fillStyle = '#08272e';
      ctx.fillRect(x1, y - 15 * unit, ctx.measureText(label).width + 8 * unit, 15 * unit);
      ctx.fillStyle = '#eafffa';
      ctx.fillText(label, x1 + 4 * unit, y - 3 * unit);
    }
    if (evidence?.surface && frame) {
      const {
        sample_box: [x1, y1, x2, y2],
        anchor: [x, y],
      } = evidence.surface;
      ctx.strokeStyle = '#ffda75';
      ctx.setLineDash([4 * unit, 3 * unit]);
      ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
      ctx.setLineDash([]);
      ctx.beginPath();
      ctx.arc(x, y, 4 * unit, 0, Math.PI * 2);
      ctx.stroke();
    }
  }, [frame, t, tracks, lines, regions, draft, boxes, masks, trajectories, opacity, evidence]);
  return <canvas ref={canvas} aria-hidden="true" className="studio-overlay" />;
}

export function AnalysisStudio({
  projectMedia,
  initialJob,
  initialBatch,
  projectId,
  onRelink,
  onMediaSelect,
  onReview,
  onLocate,
}: {
  projectMedia?: ProjectMedia;
  initialJob?: string;
  initialBatch?: string[];
  projectId?: string;
  onRelink?: () => void;
  onMediaSelect?: (media: ProjectMedia) => void;
  onReview?: (id: string, page: 'analytics' | 'risk') => void;
  onLocate?: (id: string) => void;
} = {}) {
  const { t, i18n } = useTranslation();
  const [prepareReport, setPrepareReport] = useState(true);
  const [initialDefaults] = useState(() => readDefaults().analysis);
  const [batchSelection, setBatchSelection] = useState<string[]>(initialBatch ?? []);
  const [batchJobs, setBatchJobs] = useState<AnalysisJob[]>([]);
  const batchRequest = useRef<{ key: string; id: string } | undefined>(undefined);
  const [zoom, setZoom] = useState(100);
  const [actualSize, setActualSize] = useState(false);
  const [inspector, setInspector] = useState<'configuration' | 'results' | 'history'>(
    'configuration',
  );
  const [libraryVisible, setLibraryVisible] = useState(true);
  const [inspectorVisible, setInspectorVisible] = useState(true);
  const [expanded, setExpanded] = useState(false);
  const [geometryLayer, setGeometryLayer] = useState(true);
  const [projectLibrary, setProjectLibrary] = useState<ProjectMedia[]>([]);
  const [mediaQuery, setMediaQuery] = useState('');
  const [mediaKind, setMediaKind] = useState('all');
  const [libraryFailed, setLibraryFailed] = useState(false);
  const [libraryLoaded, setLibraryLoaded] = useState(false);
  const [models, setModels] = useState<ModelChoice[]>([]);
  const [modelId, setModelId] = useState(initialDefaults.model);
  const [recent, setRecent] = useState<AnalysisJob[]>([]);
  const [historyQuery, setHistoryQuery] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [verifiedMediaId, setVerifiedMediaId] = useState<string>();
  const [confidence, setConfidence] = useState(initialDefaults.confidence);
  const [sampleHz, setSampleHz] = useState(initialDefaults.sampling);
  const [task, setTask] = useState<AnalysisTask>(initialDefaults.task);
  const [camera, setCamera] = useState<CameraMode>('unknown');
  const [lines, setLines] = useState<CountingLine[]>([]);
  const [regions, setRegions] = useState<CountingRegion[]>([]);
  const [draft, setDraft] = useState<GeometryDraft | null>(null);
  const [lostSeconds, setLostSeconds] = useState(1);
  const [trackId, setTrackId] = useState<number | null>(null);
  const [boxLayer, setBoxLayer] = useState(true);
  const [maskLayer, setMaskLayer] = useState(true);
  const [semanticLayer, setSemanticLayer] = useState(true);
  const [pathLayer, setPathLayer] = useState(true);
  const [opacity, setOpacity] = useState(0.55);
  const [semanticModelId, setSemanticModelId] = useState('');
  const [detectorModelId, setDetectorModelId] = useState('');
  const [semanticInterval, setSemanticInterval] = useState(initialDefaults.semanticInterval);
  const [evidenceId, setEvidenceId] = useState('');
  const [device, setDevice] = useState<'cuda' | 'cpu'>(initialDefaults.device);
  const [acknowledged, setAcknowledged] = useState(false);
  const [classes, setClasses] = useState<number[]>([]);
  const [job, setJob] = useState<AnalysisJob | null>(null);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [coverage, setCoverage] = useState<{ id: string; seconds: number | null }>();
  const [previewJobId, setPreviewJobId] = useState('');
  const [fingerprint, setFingerprint] = useState<{ file: File; sha256: string } | null>(null);
  const [videoTime, setVideoTime] = useState(0);
  const [seeking, setSeeking] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [mediaSize, setMediaSize] = useState<{
    url: string;
    width: number;
    height: number;
    duration?: number;
  }>();
  const [viewportSize, setViewportSize] = useState({ width: 0, height: 0 });
  const [error, setError] = useState('');
  const [restoreError, setRestoreError] = useState('');
  const [restoring, setRestoring] = useState(false);
  const manualPreview = useRef(false);
  const [uploading, setUploading] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const video = useRef<HTMLVideoElement>(null);
  const viewport = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; left: number; top: number } | null>(null);
  const upload = useRef<AbortController | null>(null);
  const url = useMediaUrl(file);
  const dimensions = mediaSize?.url === url ? mediaSize : undefined;
  const duration = dimensions?.duration;
  const fittedWidth =
    dimensions && viewportSize.width && viewportSize.height
      ? Math.min(viewportSize.width, (viewportSize.height * dimensions.width) / dimensions.height)
      : undefined;
  const displayWidth = actualSize ? dimensions?.width : fittedWidth && (fittedWidth * zoom) / 100;

  useEffect(() => {
    if (!url || !viewport.current || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry)
        setViewportSize({
          width: entry.contentRect.width - 4,
          height: entry.contentRect.height - 4,
        });
    });
    observer.observe(viewport.current);
    return () => observer.disconnect();
  }, [url]);

  useEffect(() => {
    const element = video.current;
    if (!url || !element || !element.requestVideoFrameCallback) return;
    let next: number;
    const update: VideoFrameRequestCallback = (_, metadata) => {
      if (!element.seeking && !element.paused) setVideoTime(metadata.mediaTime);
      next = element.requestVideoFrameCallback(update);
    };
    next = element.requestVideoFrameCallback(update);
    return () => element.cancelVideoFrameCallback(next);
  }, [url]);
  const compatible = models.filter((option) => option.tasks.includes(task));
  const chosen =
    compatible.find((option) => option.model.id === modelId) ??
    compatible.find((option) => option.preferred) ??
    compatible.find((option) =>
      ['production_approved', 'evaluated', 'trained'].includes(option.model.lifecycle),
    ) ??
    compatible[0];
  const jobId = job?.id;
  const running = job !== null && !terminal.has(job.status);
  const reportStatus = job?.downstream;
  const activeBatch = batchJobs.some((item) => !terminal.has(item.status));
  const extension = file?.name.split('.').at(-1)?.toLowerCase() ?? '';
  const kind = videoExtensions.has(extension) ? 'video' : 'image';
  const sceneAnalysis = task === 'scene';
  const tracking = trackingTasks.has(task) || (sceneAnalysis && kind === 'video');
  const secondary = models.filter(
    ({ model }) => !['pretrained_reference', 'pilot_trained', 'rejected'].includes(model.lifecycle),
  );
  const semanticOptions = secondary.filter((option) => option.tasks.includes('semantic'));
  const detectorOptions = secondary
    .filter((option) => option.tasks.includes('detect'))
    .sort((first, second) => Number(!!second.preferred) - Number(!!first.preferred));
  const sceneSemantic =
    semanticOptions.find(({ model }) => model.id === semanticModelId) ?? semanticOptions[0];
  const experimental =
    chosen?.model.lifecycle !== 'production_approved' ||
    (sceneAnalysis &&
      (sceneSemantic?.model.lifecycle !== 'production_approved' ||
        detectorOptions.some(
          ({ model }) => model.id === detectorModelId && model.lifecycle !== 'production_approved',
        )));
  const source = result?.source;
  const activeMediaId = verifiedMediaId ?? projectMedia?.id;
  const compatibleResults = activeMediaId
    ? recent.filter((entry) => entry.media_id === activeMediaId && entry.result_available)
    : [];
  const fromCurrentRun = result !== null && result.id === previewJobId;
  const currentRestore = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!result?.scene || result.configuration?.kind !== 'video') return;
    const controller = new AbortController();
    const id = result.id;
    void connection()
      .then((engine) =>
        engine.analytics<{ coverage: { objects_seconds?: number | null } }>(
          id,
          5,
          controller.signal,
        ),
      )
      .then(({ coverage }) => {
        if (!controller.signal.aborted)
          setCoverage({ id, seconds: coverage.objects_seconds ?? null });
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [result]);

  const visibleMedia = projectLibrary
    .filter((item) => {
      const video = isVideoMedia(item);
      return (
        (mediaKind === 'all' || (mediaKind === 'video') === video) &&
        item.name
          .toLocaleLowerCase(i18n.language)
          .includes(mediaQuery.trim().toLocaleLowerCase(i18n.language))
      );
    })
    .sort(
      (first, second) => Number(second.id === activeMediaId) - Number(first.id === activeMediaId),
    );

  useEffect(() => {
    if (!projectId) return;
    const controller = new AbortController();
    void projectRequest<ProjectMedia[]>('current/media', controller.signal)
      .then((list) => {
        if (!controller.signal.aborted) {
          setProjectLibrary(list);
          setLibraryLoaded(true);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setLibraryFailed(true);
      });
    return () => controller.abort();
  }, [projectId]);

  const openJob = useCallback((entry: AnalysisJob) => {
    const config = entry.configuration;
    currentRestore.current?.abort();
    setRestoring(false);
    setRestoreError('');
    setZoom(100);
    setActualSize(false);
    setInspector(entry.result_available ? 'results' : 'configuration');
    setResult(null);
    setPreviewJobId('');
    setJob(entry);
    setTask(config.task ?? 'detect');
    setModelId(entry.model.id);
    setConfidence(config.confidence ?? 0.25);
    setSampleHz(config.sample_hz ?? 1);
    setClasses(config.classes ?? []);
    setDevice(config.device ?? 'cuda');
    setCamera(config.camera_mode ?? 'unknown');
    setLines(config.tracking?.lines ?? []);
    setRegions(config.tracking?.regions ?? []);
    setLostSeconds(config.tracking?.lost_seconds ?? 1);
    setSemanticModelId(config.scene?.semantic_model_id ?? '');
    setDetectorModelId(config.scene?.detector_model_id ?? '');
    setSemanticInterval(config.scene?.semantic_interval_seconds ?? 1);
    setAcknowledged(false);
    setDraft(null);
    setTrackId(null);
    setEvidenceId('');
    if (video.current) {
      video.current.pause();
      video.current.currentTime = 0;
    }
    setVideoTime(0);
  }, []);

  function restoreJob(entry: AnalysisJob) {
    if (entry.id === jobId && result) {
      setInspector('results');
      return;
    }
    if (projectId && entry.media_id !== activeMediaId) {
      manualPreview.current = false;
      setFile(null);
      setFingerprint(null);
      setVerifiedMediaId(undefined);
    }
    setError('');
    openJob(entry);
  }

  useEffect(() => {
    if (!projectMedia) return;
    const controller = new AbortController();
    projectRequest<Blob>(
      `current/media/${projectMedia.id}/content`,
      controller.signal,
      undefined,
      'blob',
    )
      .then((blob) => {
        if (!controller.signal.aborted) {
          setFile(new File([blob], projectMedia.name, { type: blob.type }));
          setVerifiedMediaId(projectMedia.id);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setError('media_missing');
      });
    return () => controller.abort();
  }, [projectMedia]);

  useEffect(() => {
    if (!initialJob) return;
    const controller = new AbortController();
    void connection()
      .then((engine) => engine.analysisJobs(controller.signal))
      .then((jobs) => {
        const match = jobs.find((entry) => entry.id === initialJob);
        if (!controller.signal.aborted) {
          if (match) openJob(match);
          else setError('result_unavailable');
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setError('result_unavailable');
      });
    return () => controller.abort();
  }, [initialJob, openJob]);

  useEffect(() => {
    if (!projectId || !result || !source || file || manualPreview.current) return;
    const controller = new AbortController();
    currentRestore.current = controller;
    setRestoring(true);
    setRestoreError('');
    const { id } = result;
    const expected = source;
    async function restore() {
      try {
        const media = await projectRequest<ProjectMedia>(
          `current/analyses/${id}/media`,
          controller.signal,
        );
        if (media.sha256 !== expected.sha256 || media.size !== expected.bytes) {
          throw new AnalysisRequestError('media_changed');
        }
        const suffix = media.name.split('.').at(-1)?.toLowerCase() ?? '';
        if (!videoExtensions.has(suffix) && !imageExtensions.has(suffix)) {
          throw new AnalysisRequestError('image_unsupported');
        }
        const content = await projectRequest<Blob>(
          `current/media/${media.id}/content`,
          controller.signal,
          undefined,
          'blob',
        );
        if (controller.signal.aborted || manualPreview.current) return;
        const sha256 = await fileDigest(content);
        if (content.size !== expected.bytes || sha256 !== expected.sha256) {
          throw new AnalysisRequestError('media_changed');
        }
        if (controller.signal.aborted || manualPreview.current) return;
        const restored = new File([content], media.name, { type: content.type });
        setFingerprint({ file: restored, sha256 });
        setVerifiedMediaId(media.id);
        setFile(restored);
      } catch (failure) {
        if (!controller.signal.aborted && !manualPreview.current) {
          const code = failure instanceof AnalysisRequestError ? failure.code : 'request_failed';
          setRestoreError(code === 'project_record_unknown' ? 'media_missing' : code);
        }
      } finally {
        if (!controller.signal.aborted) setRestoring(false);
      }
    }
    void restore();
    return () => controller.abort();
  }, [projectId, result, source, file]);

  useEffect(() => {
    if (
      !file ||
      !source ||
      fromCurrentRun ||
      file.size !== source.bytes ||
      fingerprint?.file === file
    )
      return;
    let active = true;
    async function hashFile(selected: File) {
      const sha256 = await fileDigest(selected);
      if (active) setFingerprint({ file: selected, sha256 });
    }
    void hashFile(file).catch(() => {
      if (active) setError('preview_unverified');
    });
    return () => {
      active = false;
    };
  }, [file, source, fromCurrentRun, fingerprint]);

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
        setRecent(jobs.slice(projectId ? 0 : -8).reverse());
        const batchId = jobs.findLast((entry) => entry.batch_id)?.batch_id;
        if (batchId) setBatchJobs(jobs.filter((entry) => entry.batch_id === batchId));
        if (!initialJob && !projectMedia) {
          const active = jobs.findLast((entry) => !terminal.has(entry.status));
          if (active) setJob((previous) => previous ?? active);
        }
      } catch {
        if (!controller.signal.aborted) setError('request_failed');
      }
    }
    void load();
    return () => controller.abort();
  }, [refresh, initialJob, projectMedia, projectId]);

  useEffect(() => () => upload.current?.abort(), []);

  useEffect(() => {
    if (!activeBatch) return;
    const controller = new AbortController();
    const timer = setInterval(() => {
      void connection()
        .then((engine) => engine.analysisJobs(controller.signal))
        .then((jobs) => {
          if (!controller.signal.aborted) {
            setBatchJobs((current) =>
              jobs.filter((entry) => entry.batch_id === current[0]?.batch_id),
            );
            setRecent(jobs.slice(projectId ? 0 : -8).reverse());
          }
        })
        .catch(() => undefined);
    }, 1000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [activeBatch, projectId]);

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
              if (!controller.signal.aborted && id === previewJobId) setInspector('results');
              if (controller.signal.aborted) return;
            }
            setRecent((previous) => {
              const next = [latest, ...previous.filter((entry) => entry.id !== id)];
              return projectId ? next : next.slice(0, 8);
            });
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
  }, [jobId, refresh, projectId, previewJobId]);

  async function start(batch = false) {
    if (!file || !chosen || (sceneAnalysis && !sceneSemantic)) return;
    const controller = new AbortController();
    upload.current = controller;
    setError('');
    currentRestore.current?.abort();
    setRestoring(false);
    setRestoreError('');
    setUploading(true);
    setResult(null);
    try {
      const engine = await connection();
      const configuration: AnalysisConfig = {
        model_id: chosen.model.id,
        kind,
        extension,
        confidence,
        classes,
        sample_hz: sampleHz,
        device,
        allow_experimental: acknowledged,
        image_size: task === 'instance' || task === 'track_instance' || sceneAnalysis ? 512 : 640,
        task,
        camera_mode: camera,
        tracking: tracking
          ? {
              lines: camera === 'stationary' ? lines : [],
              regions: camera === 'stationary' ? regions : [],
              lost_seconds: lostSeconds,
            }
          : undefined,
        scene:
          sceneAnalysis && sceneSemantic
            ? {
                semantic_model_id: sceneSemantic.model.id,
                detector_model_id: detectorModelId || undefined,
                semantic_interval_seconds: semanticInterval,
                semantic_max_age_seconds: 1,
              }
            : undefined,
      };
      const downstream = Boolean(prepareReport && sceneAnalysis && projectId);
      if (batch) {
        const key = JSON.stringify([batchSelection, configuration, downstream]);
        if (batchRequest.current?.key !== key)
          batchRequest.current = { key, id: crypto.randomUUID().replaceAll('-', '') };
        const queued = await engine.startBatch(
          batchRequest.current.id,
          batchSelection,
          configuration,
          downstream,
          controller.signal,
        );
        setBatchJobs(
          queued.map((item, index) => ({
            ...item,
            media_name: projectLibrary.find((entry) => entry.id === batchSelection[index])?.name,
          })),
        );
        setBatchSelection([]);
        batchRequest.current = undefined;
        return;
      }
      const started = await engine.startAnalysis(
        file,
        configuration,
        controller.signal,
        verifiedMediaId,
        downstream,
      );
      setJob(started);
      setPreviewJobId(started.id);
      setTrackId(null);
      setEvidenceId('');
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(failure instanceof AnalysisRequestError ? failure.code : 'request_failed');
      }
    } finally {
      setUploading(false);
      upload.current = null;
    }
  }

  async function cancel(id = jobId) {
    if (uploading && id === jobId) {
      upload.current?.abort();
      return;
    }
    if (!id) return;
    try {
      const engine = await connection();
      const view = await engine.cancelAnalysis(id, AbortSignal.timeout(5000));
      setJob((current) => (current?.id === id ? view : current));
      setBatchJobs((rows) =>
        rows.map((row) => (row.id === id ? { ...view, media_name: row.media_name } : row)),
      );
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

  const format = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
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
  const historySearch = historyQuery.trim().toLocaleLowerCase(i18n.language);
  const visibleHistory = recent.filter(
    (entry) =>
      entry.id === jobId ||
      `${entry.media_name ?? ''} ${entry.id} ${entry.model.id}`
        .toLocaleLowerCase(i18n.language)
        .includes(historySearch),
  );
  const frame = frames.reduce<DetectionFrame | undefined>((best, candidate) => {
    const delta = Math.abs((candidate.timestamp_seconds ?? 0) - videoTime);
    return !best || delta < Math.abs((best.timestamp_seconds ?? 0) - videoTime) ? candidate : best;
  }, undefined);
  const timeTolerance = result?.scene
    ? 0.5 / (source?.fps ?? 30) + 0.002
    : 0.55 / (job?.configuration.sample_hz ?? 1);
  const overlayFrame = alignedStudioFrame(frame, videoTime, timeTolerance, {
    video: kind === 'video',
    verified: Boolean(previewMatches),
    seeking,
  });
  const inspectedFrame = url ? overlayFrame : frame;
  const alert = error || job?.error;
  const showsBoxLayer = result?.configuration?.task !== 'semantic';
  const showsMaskLayer = ['instance', 'track_instance', 'semantic', 'scene'].includes(
    result?.configuration?.task ?? 'detect',
  );
  const selectedTrack = result?.tracking?.tracks.find((track) => track.id === trackId);
  const selectedEvidence = overlayFrame?.scene?.observations.find(({ id }) => id === evidenceId);
  const editable = inspector === 'configuration' && tracking && camera === 'stationary' && !!url;
  const resultGeometry = previewMatches ? result?.configuration?.tracking : undefined;
  const shownLines = editable ? lines : (resultGeometry?.lines ?? []);
  const shownRegions = editable ? regions : (resultGeometry?.regions ?? []);
  const activeTracks =
    previewMatches && result?.tracking && result.tracking.camera_mode === 'stationary'
      ? selectedTrack
        ? [selectedTrack]
        : result.tracking.tracks
      : [];

  function seek(seconds: number) {
    if (video.current && Math.abs(video.current.currentTime - seconds) > 0.001) {
      video.current.pause();
      setSeeking(true);
      video.current.currentTime = seconds;
    } else if (video.current && !video.current.seeking) {
      setSeeking(false);
    }
    setVideoTime(seconds);
  }

  function stepFrame(direction: -1 | 1) {
    if (!previewMatches) return;
    const timed = frames.filter((row) => row.timestamp_seconds !== null);
    const eligible =
      direction < 0
        ? timed.findLast((row) => (row.timestamp_seconds ?? 0) < videoTime - 0.001)
        : timed.find((row) => (row.timestamp_seconds ?? 0) > videoTime + 0.001);
    if (eligible?.timestamp_seconds != null) seek(eligible.timestamp_seconds);
  }

  const playbackTime = (seconds: number) =>
    `${Math.floor(seconds / 60)}:${format.format(seconds % 60).padStart(2, '0')}`;

  function saveGeometry() {
    if (!draft) return;
    if (draft.kind === 'line' && draft.points.length === 2) {
      const [start, end] = draft.points;
      if (start[0] === end[0] && start[1] === end[1]) return;
      setLines((items) => [
        ...items.filter((item) => item.id !== draft.id),
        { id: draft.id, start, end },
      ]);
    } else if (draft.kind === 'region' && draft.points.length >= 3) {
      setRegions((items) => [
        ...items.filter((item) => item.id !== draft.id),
        { id: draft.id, points: draft.points },
      ]);
    }
    setDraft(null);
  }

  const localMedia = (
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
          currentRestore.current?.abort();
          manualPreview.current = true;
          setRestoring(false);
          setRestoreError('');
          setError('');
          setFile(next);
          setVerifiedMediaId(undefined);
          setFingerprint(null);
          setPreviewJobId('');
          setVideoTime(0);
          setDraft(null);
          setLines([]);
          setRegions([]);
          if (!videoExtensions.has(suffix) && trackingTasks.has(task)) {
            setTask('detect');
            setAcknowledged(false);
            setClasses([]);
          }
        }}
      />
    </label>
  );

  const jobToolbar = (
    <section className="studio-jobbar" aria-label={t('studioJob')} data-studio-jobbar>
      <div className="studio-job-state" role="status">
        <strong>{t('studioJob')}</strong>
        {uploading ? (
          <span>{t('studioImporting')}</span>
        ) : job ? (
          <>
            <strong data-analysis-status={job.status}>{t(`labState_${job.status}`)}</strong>
            {job.waiting_for_gpu && <span>{t('studioGpuWait')}</span>}
            {job.status === 'running' && !job.waiting_for_gpu && (
              <span>
                {t(
                  job.configuration.kind === 'video' ? 'studioProcessVideo' : 'studioProcessImage',
                )}
              </span>
            )}
            <span>
              {t('studioCounts', {
                frames: job.progress.analyzed_frames,
                detections: job.progress.detections,
              })}
            </span>
          </>
        ) : (
          <span>{t('studioJobIdle')}</span>
        )}
      </div>
      {running && job && (
        <progress
          aria-label={t('studioProgress')}
          value={
            job.progress.total_frames
              ? Math.min(job.progress.decoded_frames, job.progress.total_frames)
              : undefined
          }
          max={job.progress.total_frames ?? undefined}
        />
      )}
      <button
        type="button"
        className="studio-action"
        data-analysis-cancel
        onClick={() => void cancel()}
        disabled={!uploading && (!running || job?.status === 'cancelling')}
      >
        <Square size={15} /> {t('studioCancel')}
      </button>
      {alert && (
        <p className="studio-error" role="alert">
          {t(`studioError_${alert}`, { defaultValue: t('studioError_request_failed') })}
        </p>
      )}
    </section>
  );
  const library = projectId && onMediaSelect && (
    <section className="panel studio-library" aria-label={t('studioProjectMedia')}>
      <div className="panel-heading">
        <h2>{t('studioProjectMedia')}</h2>
      </div>
      <div className="analytics-controls">
        <label className="studio-field">
          {t('mediaSearch')}
          <input
            type="search"
            value={mediaQuery}
            onChange={(event) => setMediaQuery(event.target.value)}
          />
        </label>
        <label className="studio-field">
          {t('mediaKind')}
          <select value={mediaKind} onChange={(event) => setMediaKind(event.target.value)}>
            <option value="all">{t('mediaAll')}</option>
            <option value="image">{t('studio_image')}</option>
            <option value="video">{t('studio_video')}</option>
          </select>
        </label>
        {onRelink && (
          <button
            type="button"
            className="geo-action"
            disabled={running || uploading}
            onClick={onRelink}
          >
            {t('media')}
          </button>
        )}
      </div>
      {libraryFailed && <p role="alert">{t('studioError_request_failed')}</p>}
      {!libraryFailed && !libraryLoaded && <p role="status">{t('studioRestoreLoading')}</p>}
      {libraryLoaded && !visibleMedia.length && <p>{t('mediaNoMatches')}</p>}
      {visibleMedia.length > 0 && (
        <ul className="studio-library-items">
          {visibleMedia.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className="media-select"
                data-studio-project-media={item.id}
                aria-pressed={item.id === (verifiedMediaId ?? projectMedia?.id)}
                disabled={running || uploading || item.state !== 'verified'}
                onClick={() => onMediaSelect(item)}
              >
                <span className="studio-card-preview">
                  <MediaThumbnail item={item} />
                  {isVideoMedia(item) && <StudioMediaDuration item={item} />}
                </span>
                <span className="studio-card-name">
                  {isVideoMedia(item) ? (
                    <Film size={13} aria-hidden="true" />
                  ) : (
                    <ImageIcon size={13} aria-hidden="true" />
                  )}
                  <strong className="ui-file-name" title={item.name}>
                    {item.name}
                  </strong>
                </span>
                <small>
                  {t(
                    item.analysis_states?.includes('completed')
                      ? 'labState_completed'
                      : 'mediaWithoutComplete',
                  )}
                </small>
                {item.state !== 'verified' && <small>{t(`media_${item.state}`)}</small>}
              </button>
              {file && (
                <label className="studio-check">
                  <input
                    type="checkbox"
                    data-studio-batch-media={item.id}
                    aria-label={t('studioBatchInclude', { name: item.name })}
                    checked={batchSelection.includes(item.id)}
                    disabled={
                      uploading ||
                      item.state !== 'verified' ||
                      (kind === 'video') !== isVideoMedia(item) ||
                      (!batchSelection.includes(item.id) && batchSelection.length >= 12)
                    }
                    onChange={(event) =>
                      setBatchSelection((previous) =>
                        event.target.checked
                          ? [...previous, item.id]
                          : previous.filter((id) => id !== item.id),
                      )
                    }
                  />
                  {t('studioQueueSelection')}
                </label>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
  const configuration = (
    <section className="studio-configuration" aria-labelledby="studio-input">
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
      {projectId ? (
        <details>
          <summary>{t('studioChoose')}</summary>
          {localMedia}
        </details>
      ) : (
        localMedia
      )}

      <label className="studio-field">
        {t('studioTask')}
        <select
          data-analysis-task
          value={task}
          disabled={running || uploading}
          onChange={(event) => {
            setTask(event.target.value as AnalysisTask);
            setModelId('');
            setAcknowledged(false);
            setClasses([]);
            setDraft(null);
          }}
        >
          {tasks
            .filter((item) => kind === 'video' || !trackingTasks.has(item))
            .map((item) => (
              <option key={item} value={item}>
                {t(`studioTask_${item}`)}
              </option>
            ))}
        </select>
      </label>
      <label className="studio-field">
        {t('studioModel')}
        <select
          data-analysis-model
          value={chosen?.model.id ?? ''}
          disabled={running || uploading}
          onChange={(event) => {
            setModelId(event.target.value);
            setClasses([]);
            setAcknowledged(false);
          }}
        >
          {compatible.length === 0 && <option value="">{t('labEmpty')}</option>}
          {compatible.map(({ model }) => (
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
      {sceneAnalysis && (
        <>
          <label className="studio-field">
            {t('sceneRole_semantic')}
            <select
              data-scene-semantic
              value={sceneSemantic?.model.id ?? ''}
              disabled={running || uploading}
              onChange={(event) => {
                setSemanticModelId(event.target.value);
                setAcknowledged(false);
              }}
            >
              {!sceneSemantic && <option value="">{t('labEmpty')}</option>}
              {semanticOptions.map(({ model }) => (
                <option key={model.id}>{model.id}</option>
              ))}
            </select>
          </label>
          <label className="studio-field">
            {t('sceneOptionalDetector')}
            <select
              data-scene-detector
              value={detectorModelId}
              disabled={running || uploading}
              onChange={(event) => {
                setDetectorModelId(event.target.value);
                setAcknowledged(false);
              }}
            >
              <option value="">{t('sceneSingleObjectPass')}</option>
              {detectorOptions.map(({ model }) => (
                <option key={model.id}>{model.id}</option>
              ))}
            </select>
          </label>
          {kind === 'video' && (
            <label className="studio-field">
              {t('sceneMaskInterval')}
              <input
                type="number"
                min="0"
                max="30"
                step="0.1"
                value={semanticInterval}
                disabled={running || uploading}
                onChange={(event) => setSemanticInterval(Number(event.target.value))}
              />
            </label>
          )}
        </>
      )}
      {chosen && experimental && (
        <label className="studio-check">
          <input
            type="checkbox"
            checked={acknowledged}
            disabled={running || uploading}
            onChange={(event) => setAcknowledged(event.target.checked)}
          />
          {t(sceneAnalysis ? 'sceneAcknowledge' : 'studioExperimental')}
        </label>
      )}
      <details>
        <summary>{t('studioAdvanced')}</summary>
        <div className="studio-options">
          {task !== 'semantic' && (
            <label className="studio-field">
              {t('studioConfidence')}
              <input
                type="number"
                data-analysis-confidence
                min="0.01"
                max="1"
                step="0.05"
                value={confidence}
                disabled={running || uploading}
                onChange={(event) => setConfidence(Number(event.target.value))}
              />
            </label>
          )}
          <label className="studio-field">
            {t('studioDevice')}
            <select
              data-analysis-device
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
                data-analysis-sample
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
        {tracking && (
          <>
            <div className="studio-options">
              <label className="studio-field">
                {t('studioCamera')}
                <select
                  data-analysis-camera
                  value={camera}
                  disabled={running || uploading}
                  onChange={(event) => {
                    setCamera(event.target.value as CameraMode);
                    setDraft(null);
                  }}
                >
                  {(['unknown', 'stationary', 'mobile'] as const).map((mode) => (
                    <option key={mode} value={mode}>
                      {t(`studioCamera_${mode}`)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="studio-field">
                {t('studioTrackGap')}
                <input
                  type="number"
                  min="0.1"
                  max="10"
                  step="0.1"
                  value={lostSeconds}
                  disabled={running || uploading}
                  onChange={(event) => setLostSeconds(Number(event.target.value))}
                />
              </label>
            </div>
            {camera !== 'stationary' && <p className="muted">{t('studioCameraLimits')}</p>}
            <GeometryControls
              lines={lines}
              regions={regions}
              draft={draft}
              disabled={running || uploading}
              disabledReason={!editable}
              onDraft={setDraft}
              onSave={saveGeometry}
              onRemove={(id) => {
                setLines((items) => items.filter((item) => item.id !== id));
                setRegions((items) => items.filter((item) => item.id !== id));
                setDraft(null);
              }}
            />
          </>
        )}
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
      </details>
      {sceneAnalysis && projectId && (
        <label className="studio-check">
          <input
            type="checkbox"
            checked={prepareReport}
            disabled={running || uploading}
            onChange={(event) => setPrepareReport(event.target.checked)}
          />
          {t('studioPrepareAssessment')}
        </label>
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
            sampleHz > 30 ||
            (tracking && (lostSeconds <= 0 || lostSeconds > 10)) ||
            (sceneAnalysis && (!sceneSemantic || semanticInterval < 0 || semanticInterval > 30)) ||
            draft !== null
          }
        >
          <Play size={16} />
          {t('studioStart')}
        </button>
        {projectId && batchSelection.length > 0 && (
          <button
            type="button"
            className="studio-action"
            data-studio-queue-batch
            onClick={() => void start(true)}
            disabled={
              !file ||
              !chosen ||
              uploading ||
              activeBatch ||
              lines.length > 0 ||
              regions.length > 0 ||
              (experimental && !acknowledged) ||
              confidence <= 0 ||
              confidence > 1 ||
              sampleHz < 0.1 ||
              sampleHz > 30 ||
              draft !== null ||
              (trackingTasks.has(task) && kind !== 'video') ||
              (tracking && (lostSeconds <= 0 || lostSeconds > 10)) ||
              (sceneAnalysis &&
                (!sceneSemantic || semanticInterval < 0 || semanticInterval > 30)) ||
              batchSelection.some((id) => {
                const item = projectLibrary.find((entry) => entry.id === id);
                return !item || (kind === 'video') !== isVideoMedia(item);
              })
            }
          >
            {t('studioBatchQueue', { count: batchSelection.length })}
          </button>
        )}
      </div>
    </section>
  );
  const queue = batchJobs.length > 0 && (
    <section data-studio-batch className="panel">
      <h3>{t('studioBatchTitle')}</h3>
      <p role="status">
        {t('studioBatchStatus', {
          done: batchJobs.filter((item) => terminal.has(item.status)).length,
          total: batchJobs.length,
        })}
      </p>
      <ul className="studio-actions">
        {batchJobs.map((item) => (
          <li key={item.id} data-studio-batch-job={item.id} data-job-status={item.status}>
            <button type="button" className="studio-action" onClick={() => restoreJob(item)}>
              {item.media_name || item.id.slice(0, 8)} · {t(`labState_${item.status}`)}
            </button>
            {(item.status === 'pending' || item.status === 'running') && (
              <button
                type="button"
                className="geo-action"
                data-studio-batch-cancel
                aria-label={t('studioCancelMedia', { name: item.media_name || item.id })}
                onClick={() => void cancel(item.id)}
              >
                {t('studioCancel')}
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
  const history = recent.length > 0 && (
    <div className="studio-history">
      {projectId && (
        <input
          type="search"
          value={historyQuery}
          onChange={(event) => setHistoryQuery(event.target.value)}
          aria-label={t('studioSearchHistory')}
          placeholder={t('studioSearchHistory')}
        />
      )}
      <label className="studio-field">
        {t('studioHistory')}
        <select
          value={recent.some((entry) => entry.id === jobId) ? jobId : ''}
          disabled={running || uploading}
          onChange={(event) => {
            setRestoreError('');
            const item = recent.find((entry) => entry.id === event.target.value);
            if (item) {
              setError('');
              restoreJob(item);
            }
          }}
        >
          <option value="">—</option>
          {visibleHistory.map((entry) => (
            <option key={entry.id} value={entry.id}>
              {sceneLabel(entry, i18n.language)}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
  const viewer = (
    <section className="panel studio-review" aria-labelledby="studio-preview">
      <div className="panel-heading">
        <h2 id="studio-preview" className="ui-file-name" title={file?.name}>
          {file?.name ?? t('studioPreview')}
        </h2>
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
      {result?.source && (
        <p className="muted studio-provenance">
          {result.source.width} × {result.source.height} · {result.source.format}
          {result.source.duration_seconds
            ? ` · ${format.format(result.source.duration_seconds)} s`
            : ''}
        </p>
      )}
      {!result?.source && dimensions && (
        <p className="muted studio-provenance">
          {dimensions.width} × {dimensions.height}
          {duration === undefined ? '' : ` · ${format.format(duration)} s`}
        </p>
      )}
      {previewMismatch && <p className="muted">{t('studioPreviewMismatch')}</p>}
      {result?.warnings.includes('timestamps_nominal_fps') && (
        <p className="muted">{t('studioNominalTime')}</p>
      )}
      {restoring && !previewMatches && (
        <p role="status" data-studio-restore="loading">
          {t('studioRestoreLoading')}
        </p>
      )}
      {restoreError && (
        <div role="status" data-studio-restore={restoreError}>
          <p>
            {t(`studioError_${restoreError}`, {
              defaultValue: t('studioError_request_failed'),
            })}
          </p>
          {onRelink && ['media_missing', 'media_changed'].includes(restoreError) && (
            <button type="button" className="studio-action" onClick={onRelink}>
              {t('studioOpenMedia')}
            </button>
          )}
        </div>
      )}
      {file && verifiedMediaId && result && previewMatches && !fromCurrentRun && !restoreError && (
        <p className="muted" data-studio-restore="verified">
          {t('media_verified')} · {file.name}
        </p>
      )}
      {result?.scene && (
        <p className="muted">
          {t('studioExperimentalResult')} ·{' '}
          {t('sceneMask_' + (overlayFrame?.scene?.semantic.status ?? 'unavailable'), {
            seconds: format.format(overlayFrame?.scene?.semantic.age_seconds ?? 0),
            defaultValue: t('analyticsUnavailable'),
          })}
        </p>
      )}
      {result && (
        <div className="studio-layer-controls">
          {showsBoxLayer && (
            <label className="studio-check">
              <input
                type="checkbox"
                checked={boxLayer}
                onChange={(event) => setBoxLayer(event.target.checked)}
              />
              {t('studioBoxes')}
            </label>
          )}
          {showsMaskLayer && (
            <label className="studio-check">
              <input
                type="checkbox"
                checked={maskLayer}
                onChange={(event) => setMaskLayer(event.target.checked)}
              />
              {t('studioMasks')}
            </label>
          )}
          {result.scene && (
            <label className="studio-check">
              <input
                type="checkbox"
                checked={semanticLayer}
                onChange={(event) => setSemanticLayer(event.target.checked)}
              />
              {t('sceneSurfaceLayer')}
            </label>
          )}
          {result.tracking?.camera_mode === 'stationary' && (
            <label className="studio-check">
              <input
                type="checkbox"
                checked={pathLayer}
                onChange={(event) => setPathLayer(event.target.checked)}
              />
              {t('studioTrajectories')}
            </label>
          )}
          {(shownLines.length > 0 || shownRegions.length > 0) && (
            <label className="studio-check">
              <input
                type="checkbox"
                checked={geometryLayer}
                onChange={(event) => setGeometryLayer(event.target.checked)}
              />
              {t('studioGeometry')}
            </label>
          )}
          {showsMaskLayer && (
            <label className="studio-check">
              {t('studioOpacity')}
              <input
                type="range"
                min="0.1"
                max="1"
                step="0.05"
                value={opacity}
                onChange={(event) => setOpacity(Number(event.target.value))}
              />
            </label>
          )}
        </div>
      )}
      {url ? (
        <>
          <Toolbar label={t('studioPreview')}>
            <Action
              variant="ghost"
              onClick={() => {
                setActualSize(false);
                setZoom(100);
              }}
            >
              {t('studioFitPreview')}
            </Action>
            <Action
              variant="ghost"
              aria-pressed={actualSize}
              onClick={() => setActualSize(!actualSize)}
              disabled={!dimensions}
            >
              {t('studioActualSize')}
            </Action>
            <label className="studio-field">
              {t('studioPreviewZoom', { zoom })}
              <input
                type="range"
                min="100"
                max="250"
                step="10"
                value={zoom}
                onChange={(event) => {
                  setActualSize(false);
                  setZoom(Number(event.target.value));
                }}
              />
            </label>
          </Toolbar>
          <div
            className="studio-preview-scroll"
            ref={viewport}
            data-studio-viewport
            tabIndex={0}
            aria-label={t('studioPreview')}
            data-pannable={Boolean(
              displayWidth &&
              (displayWidth > viewportSize.width ||
                (dimensions &&
                  (displayWidth * dimensions.height) / dimensions.width > viewportSize.height)) &&
              !draft,
            )}
            onPointerDown={(event) => {
              const element = event.currentTarget;
              if (event.button !== 0 || draft || element.dataset.pannable !== 'true') return;
              drag.current = {
                x: event.clientX,
                y: event.clientY,
                left: element.scrollLeft,
                top: element.scrollTop,
              };
              element.setPointerCapture(event.pointerId);
            }}
            onPointerMove={(event) => {
              if (!drag.current || !event.buttons) return;
              event.currentTarget.scrollLeft = drag.current.left + drag.current.x - event.clientX;
              event.currentTarget.scrollTop = drag.current.top + drag.current.y - event.clientY;
            }}
            onPointerUp={() => {
              drag.current = null;
            }}
            onPointerCancel={() => {
              drag.current = null;
            }}
          >
            <div
              className="studio-media"
              data-overlay-frame={overlayFrame?.frame_index}
              style={displayWidth ? { width: `${displayWidth}px` } : undefined}
            >
              {kind === 'image' ? (
                <img
                  src={url}
                  draggable={false}
                  alt={t('studioPreview')}
                  onLoad={(event) =>
                    setMediaSize({
                      url,
                      width: event.currentTarget.naturalWidth,
                      height: event.currentTarget.naturalHeight,
                    })
                  }
                  onError={() => setRestoreError('image_decode')}
                />
              ) : (
                <video
                  ref={video}
                  src={url}
                  preload="metadata"
                  playsInline
                  onLoadedMetadata={(event) => {
                    const item = event.currentTarget;
                    item.playbackRate = speed;
                    setMediaSize({
                      url,
                      width: item.videoWidth,
                      height: item.videoHeight,
                      duration: Number.isFinite(item.duration) ? item.duration : undefined,
                    });
                  }}
                  onError={() => setRestoreError('video_decode')}
                  onPlay={() => setPlaying(true)}
                  onPause={() => setPlaying(false)}
                  onEnded={() => setPlaying(false)}
                  onSeeking={() => setSeeking(true)}
                  onTimeUpdate={(event) => {
                    if (
                      !event.currentTarget.seeking &&
                      (event.currentTarget.paused || !event.currentTarget.requestVideoFrameCallback)
                    )
                      setVideoTime(event.currentTarget.currentTime);
                  }}
                  onSeeked={(event) => {
                    setSeeking(false);
                    setVideoTime(event.currentTarget.currentTime);
                  }}
                />
              )}
              {overlayFrame?.semantic && (result?.scene ? semanticLayer : maskLayer) && (
                <img
                  className="studio-semantic-overlay"
                  alt=""
                  aria-hidden="true"
                  style={{ opacity }}
                  src={`data:image/png;base64,${overlayFrame.semantic.data}`}
                />
              )}
              <Overlay
                frame={overlayFrame}
                tracks={activeTracks}
                lines={geometryLayer ? shownLines : []}
                regions={geometryLayer ? shownRegions : []}
                draft={draft}
                boxes={boxLayer}
                masks={maskLayer}
                trajectories={pathLayer}
                opacity={opacity}
                evidence={selectedEvidence}
              />
              {draft && editable && (
                <button
                  type="button"
                  className="studio-geometry-capture"
                  aria-label={t('studioGeometry')}
                  onClick={(event) => {
                    const rect = event.currentTarget.getBoundingClientRect();
                    const point: ScenePoint = [
                      Number(
                        Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)).toFixed(
                          5,
                        ),
                      ),
                      Number(
                        Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height)).toFixed(
                          5,
                        ),
                      ),
                    ];
                    setDraft(
                      (entry) =>
                        entry && {
                          ...entry,
                          points:
                            entry.points.length >= (entry.kind === 'line' ? 2 : 24)
                              ? [point]
                              : [...entry.points, point],
                        },
                    );
                  }}
                />
              )}
            </div>
          </div>
          {kind === 'video' && (
            <div className="studio-player" aria-label={t('studioPlayback')} role="group">
              <IconAction
                label={t(playing ? 'studioPause' : 'studioPlay')}
                icon={playing ? <Pause aria-hidden="true" /> : <Play aria-hidden="true" />}
                onClick={() => {
                  const element = video.current;
                  if (!element) return;
                  if (!element.paused) element.pause();
                  else void element.play().catch(() => setRestoreError('video_decode'));
                }}
              />
              <IconAction
                label={t('studioPreviousFrame')}
                icon={<SkipBack aria-hidden="true" />}
                disabled={!previewMatches || frames.length < 2}
                onClick={() => stepFrame(-1)}
              />
              <IconAction
                label={t('studioNextFrame')}
                icon={<SkipForward aria-hidden="true" />}
                disabled={!previewMatches || frames.length < 2}
                onClick={() => stepFrame(1)}
              />
              <span className="studio-player-time">
                {playbackTime(videoTime)} / {duration === undefined ? '—' : playbackTime(duration)}
              </span>
              <input
                type="range"
                aria-label={t('studioSeek')}
                min="0"
                max={duration ?? 0}
                step="0.01"
                value={Math.min(videoTime, duration ?? 0)}
                disabled={!duration}
                onChange={(event) => seek(Number(event.target.value))}
              />
              <select
                aria-label={t('studioPlaybackSpeed')}
                value={speed}
                onChange={(event) => {
                  const rate = Number(event.target.value);
                  setSpeed(rate);
                  if (video.current) video.current.playbackRate = rate;
                }}
              >
                {[0.5, 1, 1.5, 2].map((rate) => (
                  <option key={rate} value={rate}>
                    {format.format(rate)}×
                  </option>
                ))}
              </select>
            </div>
          )}
          {result && kind === 'video' && previewMatches && (
            <SceneFilmstrip
              url={url}
              frames={result.frames}
              current={overlayFrame?.frame_index}
              onSeek={seek}
            />
          )}
        </>
      ) : (
        <p className="muted">{t('studioNoPreview')}</p>
      )}
      {result && <StudioSummary result={result} compact />}
    </section>
  );
  const results = result ? (
    <section className="studio-result-detail">
      <h2>{t('studioResults')}</h2>
      <StudioSummary
        result={result}
        objectCoverage={coverage?.id === result.id ? coverage.seconds : null}
      />
      {result?.scene && onReview && (
        <div className="analytics-controls">
          <button
            type="button"
            className="geo-action"
            onClick={() => onReview(result.id, 'analytics')}
          >
            {t('analytics')}
          </button>
          <button type="button" className="geo-action" onClick={() => onReview(result.id, 'risk')}>
            {t('risk')}
          </button>
          {onLocate && (
            <button type="button" className="geo-action" onClick={() => onLocate(result.id)}>
              {t('geoObservation')}
            </button>
          )}
          {reportStatus && <p role="status">{t(`studioReport_${reportStatus}`)}</p>}
        </div>
      )}
      {result?.scene && (
        <SceneEvidence
          scene={result.scene}
          frame={inspectedFrame?.scene}
          selected={selectedEvidence}
          onSelect={setEvidenceId}
          onSeek={seek}
        />
      )}
      {result?.semantic_taxonomy && inspectedFrame?.semantic && (
        <div className="muted" data-semantic-observed>
          <div>{t('studioObserved')}</div>
          <ul className="studio-semantic-legend">
            {inspectedFrame.semantic.observed_canonical_ids.map((id) => {
              const category = result.semantic_taxonomy?.classes?.find((item) => item.id === id);
              return (
                <li key={id}>
                  {category?.color && (
                    <span style={{ backgroundColor: category.color }} aria-hidden="true" />
                  )}
                  {category ? t(`class_${category.name}`) : String(id)}
                </li>
              );
            })}
          </ul>
          <div>
            {t('studioUnsupported')}{' '}
            {result.semantic_taxonomy.unsupported.map((name) => t(`class_${name}`)).join(' · ')}
          </div>
        </div>
      )}
      {result?.tracking && (
        <div className="studio-track-details" data-tracking-result>
          <h3>{t('studioTracks', { count: result.tracking.tracks.length })}</h3>
          <p className="muted">
            {Object.entries(result.tracking.unique_tracks)
              .map(([id, count]) => {
                const label = result.tracking?.tracks.find(
                  (track) => track.canonical_id === Number(id),
                )?.label;
                return label ? `${t(`class_${label}`)} ${count}` : '';
              })
              .join(' · ')}
          </p>
          {result.tracking.tracks.length > 0 && (
            <label className="studio-field">
              {t('studioInspectTrack')}
              <select
                value={trackId ?? ''}
                onChange={(event) =>
                  setTrackId(event.target.value ? Number(event.target.value) : null)
                }
              >
                <option value="">—</option>
                {result.tracking.tracks.map((track) => (
                  <option key={track.id} value={track.id}>
                    #{track.id} · {t(`class_${track.label}`)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {selectedTrack && (
            <p className="muted">
              {t('studioTrackSummary', {
                seconds: format.format(selectedTrack.duration_seconds),
                confidence: format.format(selectedTrack.mean_confidence * 100),
              })}
              <br />
              {Object.entries(selectedTrack.dwell_seconds)
                .map(
                  ([id, seconds]) =>
                    `${id} · ${t('studioDwell', { seconds: format.format(seconds) })}`,
                )
                .join(' · ')}
            </p>
          )}
          {result.tracking.counting_enabled && (
            <div>
              <h3>{t('studioPassages')}</h3>
              {Object.entries(result.tracking.passage_counts).flatMap(([id, directions]) =>
                Object.entries(directions).map(([direction, classes]) => (
                  <p key={`${id}-${direction}`}>
                    {id} · {t(`studioDirection_${direction}`)} ·{' '}
                    {Object.entries(classes)
                      .map(([category, count]) => {
                        const label = result.tracking?.tracks.find(
                          (track) => track.canonical_id === Number(category),
                        )?.label;
                        return label ? `${t(`class_${label}`)} ${count}` : String(count);
                      })
                      .join(' · ')}
                  </p>
                )),
              )}
              <p className="muted">
                {t('studioRegionEvents', {
                  count: result.tracking.events.filter((item) => item.kind !== 'crossing').length,
                })}
              </p>
            </div>
          )}
        </div>
      )}
      {frames.length > 1 && (
        <label className="studio-field">
          {t('studioFrame')}
          <select
            data-analysis-frame
            value={frame?.frame_index}
            onChange={(event) => {
              const time =
                frames.find((entry) => entry.frame_index === Number(event.target.value))
                  ?.timestamp_seconds ?? 0;
              seek(time);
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
      {inspectedFrame && showsBoxLayer && (
        <div className="studio-detections">
          <h3>{t('studioFrameDetections', { count: inspectedFrame.detections.length })}</h3>
          {inspectedFrame.detections.map((item, index) => (
            <div className="lab-record" key={index}>
              <strong>{t(`class_${item.label}`)}</strong>
              <span>
                {item.track_id ? `#${item.track_id} · ` : ''}
                {format.format(item.confidence * 100)}%
              </span>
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
  ) : (
    <p className="muted">{t('studioNoResult')}</p>
  );

  const contextualInspector = (
    <section className="panel studio-controls" aria-label={t('studioInspector')}>
      <ViewTabs
        tabs={[
          { value: 'configuration', label: t('studioConfigure') },
          { value: 'results', label: t('studioResultTab') },
          { value: 'history', label: t('studioHistory') },
        ]}
        value={inspector}
        onChange={setInspector}
        label={t('studioInspector')}
        panel="studio-inspector"
      />
      {compatibleResults.length > 1 && (
        <label className="studio-field">
          {t('studioSavedResult')}
          <select
            data-studio-media-results
            value={jobId ?? ''}
            disabled={running || uploading}
            onChange={(event) => {
              const entry = compatibleResults.find(({ id }) => id === event.target.value);
              if (entry) restoreJob(entry);
            }}
          >
            <option value="">—</option>
            {compatibleResults.map((entry) => (
              <option key={entry.id} value={entry.id}>
                {sceneLabel(entry, i18n.language)}
              </option>
            ))}
          </select>
        </label>
      )}
      <div id="studio-inspector" role="tabpanel" aria-labelledby={`studio-inspector-${inspector}`}>
        <div hidden={inspector !== 'configuration'}>{configuration}</div>
        {inspector === 'results' && results}
        {queue}
        {inspector === 'history' && (history || <p className="muted">{t('studioNoResult')}</p>)}
      </div>
    </section>
  );
  return (
    <div className="studio-workspace">
      <Toolbar label={t('studioInspector')}>
        {library && (
          <IconAction
            icon={<PanelLeft aria-hidden="true" />}
            label={t('studioProjectMedia')}
            aria-pressed={libraryVisible && !expanded}
            onClick={() => {
              setExpanded(false);
              setLibraryVisible((value) => !value || expanded);
            }}
          />
        )}
        <IconAction
          icon={<PanelRight aria-hidden="true" />}
          label={t('studioInspector')}
          aria-pressed={inspectorVisible && !expanded}
          onClick={() => {
            setExpanded(false);
            setInspectorVisible((value) => !value || expanded);
          }}
        />
        <IconAction
          icon={<Maximize2 aria-hidden="true" />}
          label={t('studioExpandViewer')}
          aria-pressed={expanded}
          onClick={() => setExpanded((value) => !value)}
        />
        <Badge tone={result ? 'success' : 'neutral'}>
          {t(result ? 'studioSavedResult' : 'studioConfigure')}
        </Badge>
      </Toolbar>
      {jobToolbar}
      <SplitPane
        className="studio-outer-split"
        label={t('studioResizeLibrary')}
        initial={21}
        min={14}
        max={34}
        hiddenPane={!library || !libraryVisible || expanded ? 'first' : undefined}
        first={library}
        second={
          <SplitPane
            className="studio-inner-split"
            label={t('dsResize')}
            initial={70}
            min={48}
            max={82}
            hiddenPane={!inspectorVisible || expanded ? 'second' : undefined}
            first={viewer}
            second={contextualInspector}
          />
        }
      />
    </div>
  );
}
