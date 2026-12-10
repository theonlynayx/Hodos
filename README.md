# Hodos

**Spatial Intelligence for Safer Roads.**

Hodos is a local-first desktop research application combining computer vision, geographic information systems and experimental road safety assessment.

Developed as a university Spatial AI Engineering project in December 2026 at Gyeongsang National University, South Korea.

Hodos takes its name from the Ancient Greek word for road, path or way.

## Features

- Image and video analysis using locally trained neural networks.
- YOLO11 object detection and instance segmentation.
- SegFormer semantic segmentation.
- Anonymous multi-object tracking using ByteTrack.
- Directional passage counting and observation zones.
- Traffic analytics, occupancy and image-plane heatmaps.
- Experimental road safety risk assessment.
- Independent evidence quality indicators.
- Geographic studies using OpenStreetMap.
- Evidence-linked infrastructure recommendations.
- Portable research projects and persistent analysis records.
- Model training and evaluation laboratory.
- English, French and Korean interfaces.
- Light, dark and system appearance.
- Local processing without mandatory cloud services.

## Research application

The academic project investigates methods for assessing road safety around schools in Jinju, South Korea.

The demonstration includes public road scenes and a geographic simulation based on the Jinju road network.

The simulation does not constitute a field survey or establish actual traffic conditions in Jinju.

Hodos is experimental research software. Its indicators are not validated collision probabilities, regulatory assessments or certified infrastructure design recommendations.

## Technology

| Component | Technology |
| --- | --- |
| Desktop | Tauri, Rust |
| Interface | React, TypeScript, Vite |
| Local engine | Python, FastAPI |
| Machine learning | PyTorch, YOLO11, SegFormer |
| Tracking | ByteTrack |
| Geographic interface | MapLibre, OpenStreetMap |
| Project storage | SQLite |
| Documentation | MkDocs Material |

## Release v1.0.0

The Windows release-candidate package has been verified on the development machine, including installed CUDA image and video inference, portable project restoration and clean application shutdown.

167 automated tests passed during release-candidate acceptance.

The installer requires separately provisioned Python dependencies, WebView2 and approved model checkpoints.

Clean-machine verification remains outstanding.

See the [Windows installation guide](docs/user-guide/windows-installation.md) and [release-candidate validation](docs/validation/release-candidates.md).

## Development

Install the prerequisites described in the [development guide](docs/development/index.md).

    node scripts/hodos.mjs setup
    node scripts/hodos.mjs dev

## Documentation

- [Project specification](SPECIFICATION.md)
- [Requirements](REQUIREMENTS.md)
- [Architecture](ARCHITECTURE.md)
- [Development history](docs/development/index.md)
- [User guide](docs/user-guide/index.md)
- [Scientific methodology](docs/scientific-methodology/index.md)
- [Artificial intelligence](docs/artificial-intelligence/index.md)
- [Datasets](docs/datasets/index.md)
- [Experiments](docs/experiments/index.md)
- [Validation](docs/validation/index.md)
- [Current status](STATUS.md)
- [Changelog](CHANGELOG.md)
- [Roadmap](ROADMAP.md)
- [Security](SECURITY.md)
- [Contributing](CONTRIBUTING.md)

## Licensing and attribution

Hodos source code is licensed under GNU AGPL-3.0. See the [licensing decision](docs/decisions/0003-licensing.md).

Third-party software, datasets, geographic information, model weights and demonstration media retain their applicable terms.

## Citation

See [CITATION.cff](CITATION.cff).

## Maintenance

Hodos is a university research and portfolio project.

No long-term maintenance, commercial support or fitness for operational road safety decisions is promised.
