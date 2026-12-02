# Product specification

Hodos supports evidence-based urban planning through repeatable road environment observation. The reference study is **YOLO-Based Traffic Risk Assessment and Improvement Priority Analysis Around Middle and High Schools in Jinju, South Korea**. Project fields and model classes must also support studies elsewhere.

The planned workflow creates or opens a portable project, geocodes and confirms a school address, obtains roads within a fixed 500 m study buffer, and imports images or videos. Stationary-camera mode analyzes tracks, counts, and interactions. Mobile-camera mode records simplified visual observations. Detection, instance segmentation where useful, and semantic segmentation produce auditable evidence. GIS, analytics, recommendations, and structured exports connect observations to intervention priorities. Manual corrections are optional and provenance is preserved.

The buffer is a research boundary. Infrastructure observations distinguish detected, manually confirmed, and unknown. Speed and physical distance require adequate calibration. Behavioral observations describe what the evidence supports, with no legal determination. Recommendations link to evidence, observation quality, and uncertainty.

See [requirements](REQUIREMENTS.md) for IDs and gates, [status](STATUS.md) for current availability, and [methodology](docs/scientific-methodology/index.md) for research decisions.
