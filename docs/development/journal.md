# Engineering journal

## 2026-12-02 · Scene understanding

- Started from accepted `0bebc3c` on `dev`. Reuse the local analysis queue, authenticated transport, trained model registry, timestamp reader and display-coordinate conventions.
- Keep milestone acceptance and reproducible checks in the validation reports. This journal records decisions, implementation changes and recoveries that affect future engineering.

## 2026-12-03 · Fusion implementation

- Bound adapters to one decoded frame and recorded semantic mask age and failures. Reuse instance detections by default. Reject model, media and timestamp mismatches. Added state-aware overlays and scene export to Analysis Studio.
- Tested a missing instance adapter with a working supplementary detector. The remaining observation stays uncertain. A mobile sequence withheld masks between semantic samples. Rejected a proposed persistent event when a participant lacked a stable track ID.
- Verified Windows native scene inspection, exact-time playback overlays, three checkpoint identities, version 3 export, progress and cancellation on licensed media. Preserved the native export and an overlay screenshot in local verification storage.
- The RTX 5070 rerun checked the new detector's checkpoint in the three-model scene path. It preserved mask age and camera restrictions. The [Phase F report](../validation/phase-f.md) links the training comparison and records the verification commands and retained evidence.
