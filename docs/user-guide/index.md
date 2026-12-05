# User guide

The foundation opens on Home. The connection badge and Local engine card report live engine health, version, and system capabilities. Use the card's refresh button to check again. If Hodos reports an unavailable engine, follow the displayed diagnostic and relaunch after resolving the setup issue.

Use the navigation to explore the planned workspaces. Fold the sidebar using the button at the bottom. Settings stores your language and appearance preferences locally. English, French, and Korean are available, along with light, dark, and system appearance.

Model Lab shows registered local datasets, model lifecycle states, experiments, recorded metrics and GPU diagnostics. Use its refresh button after a CLI run to read the latest records.

The shell shows the current workspace and active project. When navigating with the keyboard, use Skip to workspace to reach the current content. An explicit scene selection in Analytics or Risk carries between those views when the same project remains active. Switching projects clears the previous selection.

## Analyze an image or video

Open Analysis Studio and select a registered detector. For an experimental checkpoint, read and confirm the acknowledgment. Choose a local image or video and configure the confidence threshold and optional class filters. For videos, choose the sample rate. Use explicit CPU analysis when another Hodos task owns the GPU or CUDA is unavailable.

Start the job and check the persistent Analysis job bar for state, progress, frame counts and errors. Use Cancel there for an upload, queued job or running job. Inspect image overlays directly. For video, move the playhead through analyzed timestamps to inspect sampled frames. Open a saved project run from Project History. Studio restores the linked or embedded preview when its size and SHA-256 match the result. If the file was moved or modified, open Media and relink the original by hash. A scratch run can be reviewed by selecting the matching original file manually. Export the [versioned JSON result](../architecture/detection.md) to retain the observations.

## Track and segment

Choose local media and an analysis task. The model menu shows checkpoints compatible with the task. Choose a camera mode for video tracking. For a fixed camera, add a counting line by clicking two endpoints, or add a region by clicking three or more vertices in order. Save the geometry before starting. Edit a shape by replacing its points, or remove it. The order of the line endpoints defines its two signed sides. Use a sample rate that preserves motion between observations.

The result shows unique track IDs separately from directional passages. Select a track to inspect duration, average confidence and observed time in regions. Change the mask opacity or hide mask, box or trajectory layers as needed. Semantic results list classes predicted in the selected frame and classes outside the model taxonomy. Treat unobserved classes as unknown when interpreting infrastructure. See the [tracking and segmentation contract](../architecture/tracking-and-segmentation.md).

See [development](../development/index.md) for startup and [storage and privacy](../project/storage-privacy.md) before collecting observations.

## Inspect a scene

Choose Scene understanding, a trained instance model and a semantic model. The instance boxes supply objects by default. Select an additional trained detector when you want visible comparison evidence. For a video, set the camera mode and semantic interval. Aged masks can support fixed-camera review with an age label. Mobile and unknown modes only use semantic masks from the sampled frame.

Inspect a relationship to highlight its source patch or choose a persistent observation to seek to its start. The models and limitations panel documents provenance and interpretation limits. Export scene analysis as version 3 JSON.
## Analytics

Open Analytics after completing a scene job in Analysis Studio. Choose a saved scene and a time interval. For directional passage rates, draw a counting line on a fixed-camera video before analysis. Use the indicator inspector to review elapsed coverage, the denominator, evidence and limitations. The image-plane view shows continuous observed track segments and, for a fixed camera, an exposure-weighted heatmap. Export JSON for complete provenance or CSV for indicator rows. See the [analytics contract](../architecture/analytics.md) for definitions.
## Assess intervention priorities

Open Risk, choose a saved scene, and calculate the experimental assessment. Expand the configuration to select a counting line, enter reviewed visibility evidence, or adjust the research weights. Read SRRI available weight and bounds alongside dimension state and observed weighted contributions. A complete score of zero and a missing measurement have separate labels. The separate DQI lists the evidence components. Choose a scenario to inspect changes, and export JSON or CSV to retain the configuration and source references. The use and limitations are defined in the [assessment methodology](../scientific-methodology/assessment.md).
## Explore a geographic study

Open Spatial Map, create a study site with verified coordinates, and confirm the location. Use a configured geocoder to review candidates or pick a point on the map. Load roads once to create the cached snapshot. Select a theme and segment to inspect the available measurements and source attributes, or add an explicitly located observation with a capture time and reference. For a demonstration clip, choose Illustrative location to keep it out of segment assessment. Export the area, road and assessment layers in GeoJSON, or save the geographic data in JSON or CSV. See the [geographic contract](../architecture/geography.md).

## Integrated project workflow

1. Open **Project** to create a named research project. Confirm the active name in the shared application header.
2. In **Spatial Map**, confirm an academic study site and load the road network. In the Project workspace, reuse a previously cached study site when its provenance fits your study.
3. In **Media**, use the Windows file picker, choose a folder or drop supported files from Windows Explorer. A linked file stays in its current directory. Enable embedding when the project needs a local copy. Enter source and rights before or after import. Select a verified asset from the library or directly in **Analysis Studio**.
4. Save a scene result in **Analysis Studio**, or explicitly adopt a saved local scene from **Project**. Review the indicators in **Analytics** and the experimental SRRI, independent DQI, contribution data and scenarios in **Risk Assessment**.
5. Associate the saved analysis to the site and segment in **Spatial Map**. Use an illustrative association for unmatched demonstration media and a confirmed method for documented local observations.
6. Open **Recommendations** from the selected road segment in **Spatial Map** to carry over the site, snapshot and segment. You can also select those fields in Recommendations. Evaluate the rules and open the supporting evidence for each result. Project-level JSON includes the retained recommendations.
7. Save project metadata and export JSON, CSV or Markdown in **Project**. Close the project before physically moving its folder, then open the new `project.hodos` path. If media were moved, enter the new file path and relink against the recorded hash.
8. Export a portable archive or create a recovery backup. Include embedded media only when redistribution is permitted. Open archives through **Import or restore to a new folder**. Project IDs and scene evidence are preserved on restore. Use **Duplicate project** to create a new project identity.

See [project storage and portability](../architecture/projects.md) and [recommendation screening](../scientific-methodology/recommendations.md).

For a short visit to Jinju Middle School, use the [field session guide](jinju-field-session.md).

## Annotation workspace

See the [annotation instructions](annotations.md) for prepared panels, independent work, adjudication and export.
