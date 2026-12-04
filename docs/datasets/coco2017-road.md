# COCO 2017 road-object dataset card

COCO 2017 was acquired on December 2, 2026 Korea time as the documented fallback for BDD100K Detection 2020. The maintainer's ETH host failed DNS resolution, the Berkeley portal presented an expired TLS certificate, an alternate S3 candidate returned 404, and the legacy Berkeley archive labelled as Detection 2020 contained JPEGs instead of the documented label JSON paths. See the [acquisition review](index.md) and [maintainer download documentation](https://github.com/bdd100k/bdd100k/blob/master/doc/source/download.rst).

## Provenance and rights

- [Publisher archive](https://s3.amazonaws.com/images.cocodataset.org/annotations/annotations_trainval2017.zip). The downloaded ZIP is 252,907,541 bytes and its integrity check passed. SHA-256 `113a836d90195ee1f884e704da6304dfaaecff1f023f49b6ca93c4aaae470268`.
- 489,773,314 bytes extracted for the two official instance JSON members. Selected images were retrieved individually from the publisher bucket. Full train and validation image archives were not downloaded.
- The COCO Consortium publishes annotations under CC BY 4.0. The subset selects image-license ID 4 (CC BY 2.0). The local manifest retains each image's upstream Flickr link, image ID, license ID and SHA-256. These files and labels remain local. Follow the [COCO terms](https://cocodataset.org/dataset/termsofuse.htm) and individual image attribution obligations.
- Seed 42 orders eligible images by SHA-256. Per-class quotas favor rare classes, a small quota preserves true annotated negatives, and the remainder follows that order. COCO scene, weather and time-of-day strata are unavailable in this metadata.
- Keep official train and validation assignments. Reject repeated source IDs and drop duplicate image content before recording the split. Links share file contents with the source image store.

## Taxonomy and pilot counts

| Canonical ID | Name | COCO source ID | YOLO model ID | Train boxes | Validation boxes |
| --- | --- | --- | --- | ---: | ---: |
| 2 | bicycle | 2 | 0 | 14 | 6 |
| 3 | motorcycle | 4 | 1 | 32 | 9 |
| 4 | car | 3 | 2 | 98 | 51 |
| 5 | bus | 6 | 3 | 13 | 6 |
| 6 | truck | 8 | 4 | 25 | 15 |
| 7 | traffic_light | 10 | 5 | 25 | 19 |
| 9 | person | 1 | 6 | 611 | 248 |
| 10 | stop_sign | 13 | 7 | 10 | 4 |

Canonical IDs 0 (pedestrian), 1 (rider), and 8 (traffic_sign) remain available for BDD100K. COCO person and stop sign retain their wider and narrower meanings respectively. Bicycle and motorcycle labels identify the vehicle. Rider labels in BDD100K represent a separate human class. Other COCO categories and labelled crowd regions are counted as exclusions.

The pilot contains 256 training and 128 validation images, 1,186 boxes and 143 empty label files, with zero clipped boxes or corrupt images reported. Selected image bytes total 64,614,597. Pilot manifest SHA-256 `828912ca28639d1517334e78fcc341b52494cfca99a6b41a4307ea58c868e93f`. The local summary and registry retain per-class image counts, box counts, exclusions, and linked source identifiers.

## Main training subset

The prepared main subset has 5,000 train images and 857 validation images. The official validation records provided 857 images with the selected CC BY 2.0 license ID, so preparation kept the license criterion when the target of 1,000 could not be reached. The pilot images were reused through hard links. Main manifest SHA-256 `d8ad180605160694fec8f78cff018736546ab36c02d1090113a93bee19f62bcf`.

| Class | Train boxes | Validation boxes | Train images with class | Validation images with class |
| --- | ---: | ---: | ---: | ---: |
| bicycle | 368 | 39 | 167 | 26 |
| motorcycle | 421 | 56 | 176 | 23 |
| car | 2,073 | 348 | 559 | 91 |
| bus | 354 | 66 | 238 | 34 |
| truck | 521 | 71 | 307 | 43 |
| traffic_light | 672 | 110 | 213 | 34 |
| person | 11,017 | 1,870 | 2,655 | 479 |
| stop_sign | 188 | 12 | 156 | 12 |

The main preparation retained 2,274 empty label files and produced 18,186 boxes. The trainer's validation group remains distinct from the main training group by ID and exact image SHA-256. The verified images total 977,699,727 bytes, including the pilot's reused sources. The two extracted annotations and combined datasets occupy 1,724,110,205 logical bytes with hard-link deduplication. Preparation reported zero clipped boxes. Counts of image licenses and excluded source classes describe the scanned source annotations.

The provider validation split is independent of Hodos's selected train split by image ID and exact content hash. Upstream pretraining may overlap this validation data. Geographic transfer to Jinju and near-duplicate scenes are separate validation questions.

## Fixed-size enrichment control

The v0.10.1 development contrast preserves the validated 857-image set and adds 450 CC BY 2.0 COCO training images under the existing attribution policy. The [dataset and experiment record](../experiments/yolo11n-v0101-enrichment.md) provides the parent and enriched manifest fingerprints, audited composition and size distributions.
