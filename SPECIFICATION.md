# Product specification

Hodos supports evidence-based urban planning through repeatable road environment observation across locations. Current milestones use licensed public data for development, genuinely train or fine-tune production model candidates within Hodos, and prioritize YOLO11. Scientific evaluation uses an independently held-out public road-scene dataset with verified annotations and documented overlap checks. Functional demonstrations use a separate media collection. Preserve source, author, license, acquisition date, SHA-256, intended use, and redistribution conditions for every acquired asset.

The future academic case study is **YOLO-Based Traffic Risk Assessment and Improvement Priority Analysis Around Middle and High Schools in Jinju, South Korea**. Data collection in Jinju is outside the current milestone scope. Any claim about local performance requires appropriate evidence from that case study.

The workflow creates or opens a portable project, confirms a study location, obtains roads within the selected research boundary, and imports images or videos. School-road studies use a fixed 500 m buffer. Stationary-camera mode analyzes tracks, counts, and interactions. Mobile-camera mode records simplified visual observations. Detection, instance segmentation where useful, and semantic segmentation produce auditable evidence. GIS, analytics, recommendations, and structured exports connect observations to intervention priorities. Manual corrections are optional and provenance is preserved.

The buffer is a research boundary. Infrastructure observations distinguish detected, manually confirmed, and unknown. Speed and physical distance require adequate calibration. Behavioral observations describe what the evidence supports, with no legal determination. Recommendations link to evidence, observation quality, and uncertainty.

Analysis Studio supports detection, video tracking, instance masks, joint instance masks and tracking, and semantic masks. Session-local IDs support visual observation. Fixed-camera analyses can use normalized counting lines and regions. Mobile and unknown camera modes support image-space tracking and withhold flow and dwell indicators. Semantic labels distinguish supported classes, observed predictions, unknown evidence and areas outside coverage.

Versioned local projects preserve analysis and model provenance, assessment states and bounds, network snapshots and source references across relocation and portable export. Recommendation screening records the rule, supporting observations, uncertainty and evidence gaps. Portable projects support linked media by default and optional embedding for media whose inclusion is authorized.

See [requirements](REQUIREMENTS.md) for IDs and gates, [status](STATUS.md) for current availability, and [methodology](docs/scientific-methodology/index.md) for research decisions.
