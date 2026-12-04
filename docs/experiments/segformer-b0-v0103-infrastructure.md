# SegFormer B0 infrastructure refinement

## Controls and provenance

S1 compares the original seeded random SegFormer B0 with an ImageNet-1k encoder transfer under the original class weighting. S2 removes the weighting while keeping the same transferred encoder, fresh decoder, training data and optimization controls. The 145 training, 35 development validation and 20 reserved KITTI scenes retain their original membership and near-duplicate groups. Each arm uses 384 × 160 inputs, AdamW at 0.0006, batch eight, FP32, seed 42, 30 epochs and a paired random horizontal flip. RGB uses bilinear resizing and the mask uses nearest-neighbor. Void remains 255. Best checkpoints are selected by development mIoU.

The NVIDIA model card identifies the ImageNet-1k classification encoder. The pinned publisher revision is `80983a413c30d36a39c20203974ae7807835e2b4`. The publisher supplied a 14,380,029-byte PyTorch archive whose published SHA-256 was verified. Hodos inspected its serialized globals, loaded it on CPU with `weights_only=True`, checked exact key and shape compatibility, and wrote only the finite FP32 encoder tensors to safetensors. The trainer accepts the verified, digest-addressed safetensors artifact. The 192 encoder tensors carry 3,319,392 parameters. The segmentation head initializes 399,635 parameters from seed 42 and all 3,719,027 parameters are trainable. NVIDIA permits noncommercial research and evaluation. KITTI data and NVIDIA terms constrain further use and checkpoint distribution. [NVIDIA model card](https://huggingface.co/nvidia/mit-b0) · [SegFormer license](https://github.com/NVlabs/SegFormer/blob/master/LICENSE)

The weighted experiment applies cross-entropy with weight min(8, (max class count / class count)^0.35) from valid resized training pixels. Road had 2,081,057 pixels and weight 1.0801. Sidewalk had 353,599 and weight 2.0086. Vegetation, the largest class, had 2,593,670. Motorcycle had 1,145 pixels and reached the cap along with other very sparse classes. The unweighted run removes this single factor and retains the ignore label. Both run logs were configured to warn about nondeterministic CUDA kernels, so these settings do not imply bit-identical repeats.

| Arm | Best epoch | Updates | elapsed (s) | peak sampled GPU memory (MiB) |
| --- | ---: | ---: | ---: | ---: |
| Random weighted incumbent | 30 | 570 | 114.96 | 1,392 |
| Transfer weighted | 19 | 570 | 116.55 | 1,392 |
| Transfer unweighted | 30 | 570 | 111.46 | 1,392 |

All 180 source masks in train and development were checked against the existing indexed conversion, dimensions and fingerprints. Unsupported geometry retains the research taxonomy's separate types. Runtime capabilities for crossing area, crossing paint, curb and protective barrier remain unavailable. The fixed training grid was retained throughout the contrasts. A larger grid and extended-class training were deferred to avoid additional changes to the controlled comparison.

## Evaluation and selection

All arms score the same 384 × 160 reference grid by bilinearly interpolating logits, then taking argmax. Pixel accuracy uses valid labelled pixels only. IoU, precision and recall use counts pooled across the split. Class mIoU averages classes with positive ground-truth support. A zero prediction denominator yields unavailable precision. Road and sidewalk are distinct classes throughout. Exact historical baseline matrix counts were recovered.

Boundary precision and recall match one-pixel inner boundaries within two grid pixels in both directions. Edges against void or the image border are excluded. The directional interface statistic counts road-to-sidewalk and sidewalk-to-road substitutions within two pixels of the opposite annotated surface on the same grid. The interior statistic counts the remaining substitutions. Small support is the set of pixels belonging to up-to-128-pixel eight-connected ground-truth components. Narrow support is the set of pixels in ground-truth horizontal runs up to eight pixels wide. Both are conditional recall measures. Size in this resized image grid carries no physical units.

The planned development margin is +0.05 sidewalk IoU and road IoU loss no more than 0.02. The comparison uses 2,000 paired resamples with seed 42 at the connected image-group level, using the manifest perceptual groups. Provider route IDs are unavailable. The top eligible development candidate is then scored once alongside the incumbent on the reserved test set. The lock records the checkpoint SHAs, split, IDs, manifest, grid and development report digest. The existing production approval requirement applies separately.

| Panel and arm | Road IoU | Sidewalk IoU | mIoU | Pixel accuracy | Sidewalk boundary F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development, incumbent | 0.7321 | 0.1880 | 0.2403 | 0.7667 | 0.2410 |
| Development, transfer weighted | 0.8882 | 0.4958 | 0.4046 | 0.8990 | 0.5609 |
| Development, transfer unweighted | 0.8886 | 0.4743 | 0.3718 | 0.9019 | 0.5020 |
| Reserved KITTI, incumbent | 0.7607 | 0.2675 | 0.2783 | 0.7732 | 0.2243 |
| Reserved KITTI, transfer weighted | 0.8923 | 0.4896 | 0.4449 | 0.8916 | 0.4989 |

The weighted transfer was selected on development. The sidewalk IoU gain over weighted random initialization was 0.3078 with a paired 95% interval of [0.2094, 0.4211]. Weighting added 0.0215 sidewalk IoU over unweighted transfer with interval [−0.0292, 0.0682]. The class-imbalance effect is directionally favorable with uncertain magnitude. Road IoU was nearly unchanged between transfer arms. On reserved KITTI, sidewalk IoU improved by 0.2221 [0.0242, 0.3935] and road IoU by 0.1316 [0.0677, 0.1949]. The weighted transfer is the nominated research checkpoint. The application preference remains the incumbent pending owner approval for runtime promotion.

### Directional confusion and narrow features

| Error direction | Development incumbent | Development transfer | Reserved incumbent | Reserved transfer |
| --- | ---: | ---: | ---: | ---: |
| Sidewalk classified as road | 21,957 / 70,207 | 15,066 / 70,207 | 8,578 / 46,849 | 14,636 / 46,849 |
| Road classified as sidewalk | 62,254 / 481,399 | 14,668 / 481,399 | 39,589 / 275,201 | 4,025 / 275,201 |

Development sidewalk-to-road substitutions fell from 31.27% to 21.46%. At the annotated interface they rose from 3,388 to 4,199 out of 7,824. Away from the interface they fell from 18,569 to 10,867 out of 62,383. On reserved KITTI, the same error direction increased from 18.31% to 31.24%, including both interface and interior. Reductions in road-to-sidewalk substitutions and other false positives can improve sidewalk IoU even when sidewalk is more often labeled as road. This held-out failure matters for pedestrian-to-surface interpretation and warrants a broader independently reviewed panel before operational reliance.

On development, narrow sidewalk recall was 0.255 incumbent, 0.237 weighted and 0.327 unweighted. Small-component sidewalk recall was 0.246, 0.211 and 0.192. On confirmation the weighted checkpoint improved narrow recall from 0.281 to 0.345. Scale, annotation edges and the finite common grid can all affect these proxies. Low support and provider raster geometry limit the fence and thin-feature findings. Neither the architecture capacity nor domain shift was isolated in these contrasts. The development case `000024_10` had 3,181 of 4,180 sidewalk pixels labeled road by the nominee. The reserved case `000083_10` had 4,494 of 7,142. Images, masks and scene-specific counts remain in protected storage.

### Scene and assessment effects

The two semantic sources were used in the same 70-frame CUDA scene run of the licensed stationary Shibuya clip. The YOLO11n-seg and box-detector checkpoint, frame sampling and region geometry were fixed. Both produced 46 ByteTrack identities with 14 fresh semantic masks and 56 bounded reuses. In fresh masks, predicted road coverage rose from 20.57% to 32.02%, sidewalk coverage from 1.76% to 4.34% and the conditional sidewalk continuity proxy from 0.295 to 0.491. Observed person-on-sidewalk count stayed at one while uncertain cases rose from 15 to 27. Observed person-on-road reports rose from five to 21. Uncertain possible-obstruction observations rose from 14 to 102.

With identical assessment settings, the SRRI infrastructure dimension changed from 70.54 to 50.89 and the interaction dimension remained unavailable. Overall SRRI remained partial at 0.30 available weight, with an illustrative scenario value of 56.16 versus 50.27. DQI remained partial with the same 70.00 known points and 78.33 scenario value. The clip supplies descriptive evidence only and has no human pedestrian-surface or obstruction ground truth. Crosswalk, curb and barrier indicators remained unsupported throughout.

These sequential runs have different startup and warm-up costs. The protected inference timings verify feasibility on the laptop and are unsuitable for a relative speed claim. The new arms use the same architecture and runtime grid.

## Reproduction and fingerprints

Use `python -m hodos.semantic_initialization` to reconstruct the tensor-only initialization from the pinned local publisher files. Run each `configs/segformer-b0-v0103-*.json` with `python -m hodos.semantic_training CONFIG`. Run `python -m hodos.semantic_refinement development` followed by `python -m hodos.semantic_refinement confirmation` once. The scene comparison is `python tests/semantic-refinement-scene.py`. Results, member digests, compressed predictions, model hashes, failure cases, logs and resource samples are under protected `artifacts/refinement/v0.10.3/` and `artifacts/experiments/`.

| Identity | SHA-256 |
| --- | --- |
| KITTI semantic manifest | `0af5ad470cfa0203692eb19bdcb6a9c60283b545d9cb124956fda7b89793571c` |
| Publisher weight archive | `4af8348c2a802bf76115d34797ff5ce1d9f110bb8593c22d9b66d8bd7fa227fc` |
| Derived encoder safetensors | `6618d4242d4809ad0eb72e036293ed70c776a847565119defb66c84c293afa6a` |
| Random weighted incumbent | `f6d6f7dc05f79c4a6c1b19feabd65c4fc94a3783703a2f3a98a3aa4277679b31` |
| Transfer weighted best | `d504802bac71016f0ec718b88cde8626f138d924c0ecc19277296f68543bb472` |
| Transfer unweighted best | `2b574ebb5323f858e77e6e2023ade96007047adfec88d99b4c2d64dcf6ccde02` |

## Per-class results

The development columns give IoU for all three arms. The reserved columns give IoU, precision and recall in that order. The raw matrices and all development precision and recall denominators are preserved in the protected reports.

| Class | Development pixels | Incumbent IoU | Weighted IoU | Unweighted IoU | Reserved pixels | Incumbent IoU / P / R | Weighted IoU / P / R |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| bicycle | 1,176 | 0.000 | 0.182 | 0.000 | 690 | 0.000 / — / 0.000 | 0.000 / 0.000 / 0.000 |
| building | 167,000 | 0.481 | 0.773 | 0.760 | 146,708 | 0.547 / 0.568 / 0.937 | 0.784 / 0.842 / 0.919 |
| bus | 22 | 0.000 | 0.000 | 0.000 | 112 | 0.000 / 0.000 / 0.000 | 0.000 / — / 0.000 |
| car | 127,834 | 0.333 | 0.797 | 0.782 | 77,238 | 0.343 / 0.698 / 0.403 | 0.789 / 0.833 / 0.937 |
| fence | 8,037 | 0.014 | 0.166 | 0.130 | 2,322 | 0.026 / 0.069 / 0.040 | 0.126 / 0.165 / 0.347 |
| motorcycle | 2 | 0.000 | 0.000 | 0.000 | 0 | — / — / — | — / — / — |
| person | 1,931 | 0.000 | 0.210 | 0.042 | 249 | 0.000 / — / 0.000 | 0.157 / 0.217 / 0.361 |
| pole | 23,884 | 0.053 | 0.278 | 0.268 | 11,933 | 0.114 / 0.290 / 0.158 | 0.307 / 0.396 / 0.577 |
| rider | 417 | 0.000 | 0.000 | 0.000 | 39 | 0.000 / — / 0.000 | 0.000 / — / 0.000 |
| road | 481,399 | 0.732 | 0.888 | 0.889 | 275,201 | 0.761 / 0.908 / 0.824 | 0.892 / 0.925 / 0.962 |
| sidewalk | 70,207 | 0.188 | 0.496 | 0.474 | 46,849 | 0.268 / 0.312 / 0.653 | 0.490 / 0.753 / 0.583 |
| sky | 197,042 | 0.869 | 0.924 | 0.929 | 90,297 | 0.888 / 0.925 / 0.957 | 0.929 / 0.950 / 0.976 |
| terrain | 227,987 | 0.647 | 0.748 | 0.760 | 107,783 | 0.637 / 0.763 / 0.795 | 0.739 / 0.865 / 0.836 |
| traffic_light | 2,888 | 0.016 | 0.251 | 0.227 | 2,743 | 0.274 / 0.524 / 0.365 | 0.506 / 0.624 / 0.727 |
| traffic_sign | 11,235 | 0.063 | 0.427 | 0.315 | 3,953 | 0.083 / 0.205 / 0.121 | 0.322 / 0.457 / 0.522 |
| train | 538 | 0.000 | 0.006 | 0.000 | 0 | — / — / — | — / 0.000 / — |
| truck | 354 | 0.027 | 0.067 | 0.036 | 2,203 | 0.000 / 0.000 / 0.000 | 0.140 / 0.836 / 0.144 |
| vegetation | 739,252 | 0.753 | 0.882 | 0.889 | 393,566 | 0.765 / 0.948 / 0.799 | 0.857 / 0.947 / 0.900 |
| wall | 21,603 | 0.391 | 0.593 | 0.563 | 23,231 | 0.026 / 0.584 / 0.027 | 0.526 / 0.942 / 0.544 |
