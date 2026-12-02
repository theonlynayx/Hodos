# ADR 0004 · Scene synchronization and evidence states

Accepted for Phase F. Decode a media frame once and run its requested adapters serially under the existing resource lease. Bind every output to source SHA-256, decoded index, presentation time, time source and displayed dimensions. Separate video passes and joins by array position risk mixing times, camera viewpoints and resize transforms.

Use the trained instance segmenter's boxes and masks as the default object source. An optional compatible trained detector contributes candidates. Same-class overlaps merge under deterministic rules. Competing candidates and cross-class conflicts remain visible in evidence. Track the fused objects once. Keep the supplementary detector optional because functional evidence supports the single-pass path and quantitative comparison of fused masks and trajectories requires an annotated multimodal set.

Allow bounded semantic reuse on fixed-camera video with origin, age and a weaker evidence state. A failed scheduled inference discards the cache. Mobile and unknown-camera analyses require an exact current mask. Preserve independent measurements for model reliability and use qualitative evidence states for geometric observations.
