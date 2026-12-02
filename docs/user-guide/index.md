# User guide

The foundation opens on Home. The connection badge and Local engine card report live engine health, version, and system capabilities. Use the card's refresh button to check again. If Hodos reports an unavailable engine, follow the displayed diagnostic and relaunch after resolving the setup issue.

Use the navigation to explore the planned workspaces. Fold the sidebar using the button at the bottom. Settings stores your language and appearance preferences locally. English, French, and Korean are available, along with light, dark, and system appearance.

Model Lab shows registered local datasets, model lifecycle states, experiments, recorded metrics and GPU diagnostics. Use its refresh button after a CLI run to read the latest records.

## Analyze an image or video

Open Analysis Studio and select a registered detector. For an experimental checkpoint, read and confirm the acknowledgment. Choose a local image or video and configure the confidence threshold and optional class filters. For videos, choose the sample rate. Use explicit CPU analysis when another Hodos task owns the GPU or CUDA is unavailable.

Start the job and check progress, frame counts and errors in the job list. Cancel a pending or running job when needed. Inspect image overlays directly. For video, move the playhead through analyzed timestamps to inspect sampled frames. If you reopen the app, select the job to inspect its result and reselect the same local file to recover the preview. Export the [versioned JSON result](../architecture/detection.md) to retain the observations.

Project storage, tracking, infrastructure analysis, GIS and recommendations are planned. See [development](../development/index.md) for startup and [storage and privacy](../project/storage-privacy.md) before collecting observations.
