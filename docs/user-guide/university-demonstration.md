# University demonstration walkthrough

Use the existing local projects. Their source and portable paths are recorded in the [Jinju simulation](../development/v012-jinju-simulation.md), [urban demonstration](../development/v012-urban-demonstration.md), and [Jinju field guide](jinju-field-session.md). The demonstration uses previously saved analysis results and can run without a map service.

| Step | Hodos action | What to show |
| --- | --- | --- |
| 1 | Open Jinju School Safety Simulation and select Project. | Distinct analyzed media, confirmed observations and simulated placement counts. Keep the simulation warning in view. |
| 2 | In Media, find `shibuya-stationary.mp4` and open it in Analysis Studio. | Select the saved scene and inspect detection boxes, semantic surfaces, trajectories and the filmstrip. The clip depicts Tokyo. Its placement on the Jinju map is simulated. |
| 3 | Open Analytics for the same saved scene. | Compare the aggregate heatmap with the recording and explain eligible time. A measured zero passage count applies to the configured geometry and observed intervals. Frame detections and tracks use different denominators. |
| 4 | Open Risk Assessment, then switch between Observation and Site overview. | Read the observation's SRRI scenario bounds and separate DQI. The saved site snapshot has 370 segments, including 48 partial and 322 unavailable assessments. It has zero confirmed field observations. |
| 5 | Open Spatial Map, select a video marker, and follow its segment into Recommendations. | Read the simulated association and thumbnail, screen the entire site, inspect an evidence request and export GeoJSON. The saved simulated evaluation contains 372 further-study items and five inspection items, with zero intervention candidates. |
| 6 | Open Model Lab and select Comparison. | Review the COCO size panels and the separate KITTI development and reserved panels. Show both gains and regressions. Treat the prediction preview as qualitative evidence. |
| 7 | Reopen the project and saved scene. | Verify that the saved analysis and its source still load. The geographic GeoJSON export retains simulation provenance and unavailable assessments. |

Use the Urban Road Safety Demonstration to browse the full 106-media public portfolio. The Public Road Scenes Benchmark is a separate compact software demonstration. Open the genuine Jinju study to show the real school and cached road network with independent provenance. Use the separate **Synthetic verification** project only to demonstrate the intervention rule activating on an explicit engineering fixture.

For scientific interpretation, compare the saved Tokyo scene with an independently documented failure. The KITTI sidewalk refinement journal records a reserved case in which 4,494 of 7,142 annotated sidewalk pixels were classified as road. The controlled analyses and their panel sizes limit what can be generalized to other roads or cameras. [SegFormer evaluation and failure cases](../experiments/segformer-b0-v0103-infrastructure.md)

## Welcome banner attribution

The app bundles a display crop from approximately 6.5 seconds into the existing Shibuya clip excerpt. Hodos extracted a frame from the credited, re-encoded excerpt and applied a display crop. The frame serves as product imagery. [Shibuya Crossing by Emran Kassim](https://commons.wikimedia.org/wiki/File:Shibuya_Crossing.ogv) · [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/)

The source excerpt SHA-256 is `872210bb3bd71b9a332abcc48f374633c71ad77c3878ed026e2b3189999d24bf`. The derived WebP SHA-256 is `72ad0acc351f162171b5275071a266bd57ebc125daee817ad644d73c6291a751`.
