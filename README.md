<div align="center">

<img src="apps/desktop/public/hodos-mark.svg" width="100" alt="Hodos logo">

# Hodos

### Spatial Intelligence for Safer Roads.

AI-powered road safety assessment and spatial intelligence software.

[![Release](https://img.shields.io/badge/Release-v1.0.0-0891b2)](https://github.com/theonlynayx/Hodos/releases)
[![License](https://img.shields.io/badge/License-AGPL--3.0-16a34a)](LICENSE)
![Platform](https://img.shields.io/badge/Platform-Windows-2563eb)
![CI](https://github.com/theonlynayx/Hodos/actions/workflows/quality.yml/badge.svg)
[![Documentation](https://img.shields.io/badge/Documentation-Online-0891b2)](https://theonlynayx.github.io/Hodos/)

[Documentation](https://theonlynayx.github.io/Hodos/) |
[Release](https://github.com/theonlynayx/Hodos/releases) |
[Scientific methodology](docs/scientific-methodology/index.md)

<br>

[![Hodos product showcase](https://github.com/theonlynayx/Hodos/releases/download/v1.0.0/brag.jpg)](https://github.com/theonlynayx/Hodos/releases/download/v1.0.0/brag.mp4)

*Discover Hodos in our 85-second product showcase.*

[Media and music attribution](assets/ATTRIBUTION.md)

</div>

---

## Overview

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


## Project in numbers

| Metric | Value |
| --- | ---: |
| Application workspaces | 10 |
| Interface languages | 3 |
| Registered models | 19 |
| Locally trained checkpoint records | 17 |
| Datasets | 9 |
| Scientific experiments | 32 |
| Automated tests passed during RC validation | 167 |

## Technology stack

![Rust](https://img.shields.io/badge/Rust-000000?logo=rust&logoColor=white)
![Tauri](https://img.shields.io/badge/Tauri-24C8DB?logo=tauri&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?logo=pytorch&logoColor=white)
![CUDA](https://img.shields.io/badge/CUDA-76B900?logo=nvidia&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![OpenStreetMap](https://img.shields.io/badge/OpenStreetMap-7EBC6F?logo=openstreetmap&logoColor=white)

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
