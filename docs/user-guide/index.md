# User guide

The foundation opens on Home. The connection badge and Local engine card report live engine health, version, and system capabilities. Use the card's refresh button to check again. If Hodos reports an unavailable engine, follow the displayed diagnostic and relaunch after resolving the setup issue.

Use the navigation to explore the planned workspaces. Fold the sidebar using the button at the bottom. Settings stores your language and appearance preferences locally. English, French, and Korean are available, along with light, dark, and system appearance.

Model Lab shows registered local datasets, model lifecycle states, experiments, recorded metrics and GPU diagnostics. Use its refresh button after a CLI run to read the latest records.

## Analyze an image or video

Open Analysis Studio and select a registered detector. For an experimental checkpoint, read and confirm the acknowledgment. Choose a local image or video and configure the confidence threshold and optional class filters. For videos, choose the sample rate. Use explicit CPU analysis when another Hodos task owns the GPU or CUDA is unavailable.

Start the job and check progress, frame counts and errors in the job list. Cancel a pending or running job when needed. Inspect image overlays directly. For video, move the playhead through analyzed timestamps to inspect sampled frames. If you reopen the app, select the job to inspect its result and reselect the same local file to recover the preview. Export the [versioned JSON result](../architecture/detection.md) to retain the observations.

## Track and segment

Choose local media and an analysis task. The model menu shows checkpoints compatible with the task. Choose a camera mode for video tracking. For a fixed camera, add a counting line by clicking two endpoints, or add a region by clicking three or more vertices in order. Save the geometry before starting. Edit a shape by replacing its points, or remove it. The order of the line endpoints defines its two signed sides. Use a sample rate that preserves motion between observations.

The result shows unique track IDs separately from directional passages. Select a track to inspect duration, average confidence and observed time in regions. Change the mask opacity or hide mask, box or trajectory layers as needed. Semantic results list classes predicted in the selected frame and classes outside the model taxonomy. Treat unobserved classes as unknown when interpreting infrastructure. See the [tracking and segmentation contract](../architecture/tracking-and-segmentation.md).

Project storage, fused infrastructure analysis, GIS and recommendations are planned. See [development](../development/index.md) for startup and [storage and privacy](../project/storage-privacy.md) before collecting observations.

## Inspect a scene

Choose Scene understanding, a trained instance model and a semantic model. The instance boxes supply objects by default. Select an additional trained detector when you want visible comparison evidence. For a video, set the camera mode and semantic interval. Aged masks can support fixed-camera review with an age label. Mobile and unknown modes only use semantic masks from the sampled frame.

Inspect a relationship to highlight its source patch or choose a persistent observation to seek to its start. The models and limitations panel documents provenance and interpretation limits. Export scene analysis as version 3 JSON.
## Analytics

Open Analytics after completing a scene job in Analysis Studio. Choose a saved scene and a time interval. For directional passage rates, draw a counting line on a fixed-camera video before analysis. Use the indicator inspector to review elapsed coverage, the denominator, evidence and limitations. The image-plane view shows continuous observed track segments and, for a fixed camera, an exposure-weighted heatmap. Export JSON for complete provenance or CSV for indicator rows. See the [analytics contract](../architecture/analytics.md) for definitions.
## Assess intervention priorities

Open Risk, choose a saved scene, and calculate the experimental assessment. Expand the configuration to select a counting line, enter reviewed visibility evidence, or adjust the research weights. Read the SRRI available weight and bounds with the dimension contributions. The separate DQI lists the evidence components. Choose a scenario to inspect changes, and export JSON or CSV to retain the configuration and source references. The use and limitations are defined in the [assessment methodology](../scientific-methodology/assessment.md).
## Explore a geographic study

Open Spatial Map, create a study site with verified coordinates, and confirm the location. Use a configured geocoder to review candidates or pick a point on the map. Load roads once to create the cached snapshot. Select a theme and segment to inspect the available measurements and source attributes, or add an explicitly located observation with a capture time and reference. For a demonstration clip, choose Illustrative location to keep it out of segment assessment. Export the area, road and assessment layers in GeoJSON, or save the geographic data in JSON or CSV. See the [geographic contract](../architecture/geography.md).
