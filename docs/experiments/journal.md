# Research journal

## 2026-12-02 · Detector rate control

- Freeze the existing 5,000/857 COCO split, YOLO11n initialization, FP32, batch 16, two workers and seed 42. Change AdamW's initial learning rate from 0.001 to 0.00025 under a new run ID.
- Use the same development comparison protocol as the accepted detector. Retain the independent KITTI result as prior evidence for its original checkpoint.

## 2026-12-03 · Scene evidence and label coverage

- On licensed public media, the instance model supplied the same five masks on the Paris still with and without a second object pass. The supplemental detector contributed additional boxes, ambiguous overlaps and one cross-class conflict. Keep the single object pass as the default until an annotated multimodal benchmark supports accuracy or workload claims.
- Mapillary Vistas is a potential source of explicit crosswalk, curb and barrier labels. The original annotation supplement distinguishes plain and zebra crossings, raised curbs and curb cuts. The publisher's download page requests sign-in. Acquisition was deferred during Phase F. [Publisher portal](https://www.mapillary.com/dataset/vistas) · [Primary label definitions](https://openaccess.thecvf.com/content_ICCV_2017/supplemental/Neuhold_The_Mapillary_Vistas_ICCV_2017_supplemental.pdf)
- The full control completed 30 CUDA epochs and improved COCO mAP50–95 from 0.3496 to 0.4025. The selection weighs gains for people and signals against recall losses for cars, buses and trucks. The [experiment record](yolo11n-v05-rate-control.md) preserves class support, comparable metrics and both verified checkpoint fingerprints.
