# Analytics

Open **Source playback** to play and seek within the verified video. The adjacent heatmap summarizes eligible analyzed intervals. For frame-aligned detection and segmentation overlays, open the saved scene in Analysis Studio. The configured-zone table uses the analysis report's stored entry, exit, occupancy and eligible-duration values when available.

Open **Analytics** from the Studio result inspector or choose a saved scene in the workspace. Search by the saved analysis label. The analysis toolbar always retains the selected analysis while you search. The dashboard identifies the source and the recorded camera mode. If the preview is unavailable, the analysis and its evidence remain inspectable.

## Video evidence

The summary separates frame-level detections, observed track identifiers, directional passage events, and eligible observation time. One road user can contribute multiple frame detections or multiple track identifiers. Passage counts can be zero when the engine observed eligible time. A missing count means the recording offered insufficient or inapplicable evidence.

- **Image plane.** The source preview underlays the stored grid. The legend is track-seconds per cell. Use opacity to inspect the underlying view. Class and track filters change trajectories while preserving the aggregate grid. Position and density in the image plane have no calibrated geographic units.
- **Timing.** Change the interval duration and inspect a histogram bar with the mouse or keyboard. The occupancy plot shows the mean over supported pieces of each interval and leaves gaps where the source provides no eligible object observation. The technical table provides every stored bin.
- **Coverage and counts.** Switch among object, passage and usable semantic time. The mask panel separates fresh, reused and unavailable masks. Direction and class filters select existing directional evidence. Zone entries, exits and dwell require the corresponding geometry and supported tracks.

Mobile scenes retain time-based evidence that their recorded camera mode supports. Use a compatible stationary scene with reviewed geometry for image-plane heatmaps and eligible directional flow.

## Photograph evidence

Photographs show the verified image, saved object predictions, semantic surfaces, class counts and available spatial indicators. Road and sidewalk proportions describe the visible image surface. Temporal metrics have no applicable duration on a photograph.

## Inspect and export

Choose a metric in the indicator inspector for its evidence state, numerator, denominator, units, eligibility and source references. Expand technical details for formulas, scope and model checkpoints. JSON includes the complete report, and CSV provides the existing analysis table. A coverage or model limitation remains attached to the scientific result.
