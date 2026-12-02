# Dataset acquisition

Reviewed December 2, 2026. BDD100K Detection 2020 is the preferred first fine-tuning candidate, subject to matched archive access and terms review. The download and expanded sizes below distinguish provider figures from working estimates. Reserve space for inputs, extracted files, and checkpoints. Use one canonical copy of each image, either selectively extracted or linked from controlled storage.

For Phase C, Hodos acquired and validated [COCO 2017 road-object subsets](coco2017-road.md) after BDD100K Detection 2020 access failed. Use the [research workflow](../artificial-intelligence/training-workflow.md) for exact acquisition, deterministic preparation, evaluation and training commands.

For Phase D, use the [public road-scene collections](public-road-scenes.md). KITTI provides independent published annotations. A separate Wikimedia Commons collection supplies qualitative demos. Jinju observations are for the future academic case study.

| Candidate | Access and terms | Download and local working allowance | Relevant annotation classes |
| --- | --- | --- | --- |
| COCO128 | Public [official ZIP](https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip) and [configuration](https://github.com/ultralytics/ultralytics/blob/main/ultralytics/cfg/datasets/coco128.yaml). Check [COCO terms](https://cocodataset.org/#termsofuse) for annotation and image rights. The published training and validation paths overlap. | Publisher size 7 MB, reserve under 30 MB for archive and extraction. | Person, bicycle, motorcycle, car, bus, truck, traffic light, stop sign. Use the full published config for smoke testing. |
| BDD100K Detection 2020 | [Maintainer download documentation](https://github.com/bdd100k/bdd100k/blob/master/doc/source/download.rst) links to [ETH archive index](https://dl.cv.ethz.ch/bdd100k/data/) and [Berkeley portal](https://bdd-data.berkeley.edu/). The public ETH host did not resolve during verification. Verify availability and an exact matched release before acquiring. [Dataset terms](https://github.com/bdd100k/bdd100k/blob/master/doc/source/license.rst) include educational, research and nonprofit use with notice conditions. | Provider figures 5.3 GB for still images and 53 MB for Detection 2020 labels. Reserve 12 GB if retaining the archive and extracting all stills, or 7 GB if retaining the archive and selectively extracting. Request the labels first. | Pedestrian, rider, bicycle, motorcycle, car, bus, truck, train, traffic light, traffic sign. Verify exact category strings in the selected release. |
| BDD100K Instance Segmentation | Same published provider and data terms. Use the 10K still-image archive and instance labels as specified in the [maintainer instructions](https://github.com/SysCV/bdd100k-models/blob/main/doc/PREPARE_DATASET.md). Verify overlap across BDD tasks before evaluation. | Provider figures 1.1 GB for images and 111 MB for labels. Reserve 3 GB for archive and working extraction. | Road-user and vehicle masks. Audit each exact source label before mapping. |
| Mapillary Vistas | [Official download portal](https://www.mapillary.com/dataset/vistas) requires sign-in. The [dataset authors’ Research Edition overview](https://presentations.cocodataset.org/ECCV18/Mapillary18-Overview.pdf) describes noncommercial research access. Confirm the downloaded version’s terms and distribution rights. | Authenticated file and expanded size unverified. Obtain size before budget approval. Full Vistas is deferred. | Road, sidewalk, crosswalk, curb, people, bicycles, vehicles and signs. Verify exact categories against the release config. |
| Cityscapes | [Download portal](https://www.cityscapes-dataset.com/downloads/) requires an account and [provider terms](https://www.cityscapes-dataset.com/license/) limit access and use. Use fine annotations for initial comparison. | Indicative 11 GB for standard images and 241 MB for fine labels from [NVIDIA’s setup guide](https://github.com/NVIDIA/semantic-segmentation/blob/main/PREPARE_DATASETS.md). Allow approximately 24 GB for both archives and full extraction. Confirm sizes as listed after sign-in. | [Provider class inventory](https://www.cityscapes-dataset.com/dataset-overview/) includes road, sidewalk, people, riders, vehicles, traffic lights and signs. |
| Korean AI Hub | [Lane and crosswalk recognition](https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&dataSetSn=197&topMenu=100) publishes a lightweight sample and limits full-data applications to Korean nationals. [Provider dataset 522](https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&dataSetSn=522&topMenu=100) provides traffic and pedestrian annotations. Confirm eligibility and file-specific terms in the account before acquisition. | Sample and working sizes unverified. Use the file inventory to size a requested subset before approving a download. | Crosswalk polygons, lane and stop-line polylines, road vehicles and pedestrian types. Keep geometry formats explicit. |
| KITTI object detection | Official research dataset, CC BY-NC-SA 3.0. Per-image provenance and published annotations in the local [test manifest](public-road-scenes.md). | 79.2 MB of selected images. The downloader reads ZIP ranges. | Car and Truck in the current independent test panel. |

Archive allowances are rounded planning estimates. Before acquisition, verify available storage, archive size, expanded bytes, rights, version, and checksums. Save the exact source and hash in the dataset card. Record any failed provider lookup. A fallback copy needs verified identity and distribution authority. Full BDD100K video acquisition is outside the initial budget.

The Berkeley portal presented an expired TLS certificate. Its legacy HTTP host returned 200 for a [5,669,071,832-byte image archive](http://128.32.162.150/bdd100k/bdd100k_images_100k.zip). The legacy file named as a 2020 detection label archive reported 231,196,019 bytes and sampled entries from its trailing ZIP directory were JPEGs. Require the documented JSON label paths and provider checksum before selecting an archive. The COCO128 official release returned 200 and 6,983,030 bytes.

The selected [COCO 2017](https://github.com/cocodataset/cocodataset.github.io/blob/master/dataset/download.htm) release publishes 18 GB of training images, 1 GB of validation images, and 241 MB of annotations. Prefer selecting records from the official annotations and retrieving only selected images. Confirm image-level licenses and actual storage before acquisition. Document possible overlap with upstream pretraining and use a separate public panel to measure domain shift.

## Proposed canonical mapping

| IDs and classes | Source mapping |
| --- | --- |
| 0 pedestrian, 1 rider | BDD pedestrian and rider map separately. For COCO128 smoke tests keep the upstream class IDs. Cityscapes person and rider can map when a separate benchmark is approved. |
| 2 bicycle, 3 motorcycle, 4 car, 5 bus, 6 truck | Map equivalent BDD or Cityscapes categories after inspecting source names. Avoid collapsing riders into bicycles, and retain cross-dataset size and subtype differences in the evidence. |
| 7 traffic_light, 8 traffic_sign | Map BDD and Cityscapes coarse classes. Maintain sign subtype and regulatory interpretation separately. A COCO stop sign is a narrower label. |
| Deferred | BDD train, ambiguous instances and project-irrelevant labels remain recorded as excluded. Segmentation uses a separate versioned map for road, sidewalk, lane markings, crossings and other classes supported by the chosen source. |

Canonical IDs 9 and 10 are COCO's person and stop sign. They remain distinct from BDD pedestrian and traffic sign. The operational COCO mapping uses dense model IDs linked to these canonical IDs in each dataset and model record.

## Segmentation acquisition priority

Start with the smallest rights-cleared image group containing the infrastructure under study. Mapillary Vistas is the first semantic candidate for pavement, curbs and marked crossings after reviewing its release taxonomy, gated research terms, and archive size. Cityscapes fine annotations cover roads, sidewalks, poles, lights and signs. BDD100K instance masks cover traffic actors. The separate BDD lane marking, drivable area and semantic tasks serve different infrastructure needs. For crossing and lane geometry in Korea, use the lightweight sample from AI Hub dataset 197 if its access and terms permit it.

Secondary datasets were researched only. Prioritize one source and one target mask taxonomy after documenting rights and reviewing a small sample. Full video and multi-task archives remain deferred.

## Deterministic subset and conversion

1. Acquire versioned annotations and verify format, source checksums and class frequencies before selecting images. Register the raw path in local state and use the [storage and privacy policy](../project/storage-privacy.md).
2. Preserve provider train/validation assignment. Group by originating drive or session and detect overlap across sets and tasks. Lock independent public test groups before threshold or model selection.
3. Create a sorted candidate manifest. Use a recorded seed with SHA-256 of seed and stable group ID for ranking. Stratify using declared scene, time of day and weather bins. Reserve examples of the underrepresented mapped classes before filling remaining quotas. Target approximately 5,000 train and 1,000 validation images and document actual counts, exclusions and distribution.
4. Selectively extract JPEGs and convert source boxes to normalized YOLO center-width-height labels. Validate dimensions, clamp coordinates with an audit trail, and reject non-finite, inverted or zero-area boxes. Preserve fully annotated negatives and distinguish frames with unknown coverage. Avoid mixing polygon data into the detection conversion.
5. Emit an immutable source and split manifest, converter revision, class mapping, hashes and conversion report. Test using small fixtures before building the production subset. Estimate local runtime from a timed smoke run.

## Proposed YOLO11 training

After licensing review, lock a compatible Ultralytics version and torchvision variant against the verified PyTorch/CUDA stack. Stage the reviewed initialization checkpoint locally, verify its SHA-256 and record its source. Use a project-local Ultralytics configuration, disable synchronization and integrations, and verify offline behavior. Keep experiment logs and weights in protected research storage.

```text
yolo detect train model=artifacts/models/yolo11n.pt data=data/coco128-smoke/dataset.yaml epochs=1 imgsz=320 batch=4 device=0 seed=42 deterministic=True workers=0 amp=False project=artifacts/training name=smoke-yolo11n
yolo detect train model=artifacts/models/yolo11n.pt data=data/bdd100k-subset/dataset.yaml epochs=50 imgsz=640 batch=-1 device=0 seed=42 deterministic=True workers=2 patience=10 amp=True project=artifacts/training name=bdd100k-yolo11n
```

These commands are proposals. Confirm AMP behavior and any assets required by the selected Ultralytics version. Replace epoch and batch proposals with observed fit and throughput. Use `model=yolo11n.yaml pretrained=False` only for a separately recorded comparison trained from scratch. Record every completed or interrupted run and keep the independent test split outside training and tuning.
