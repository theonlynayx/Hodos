# Hodos development instructions

- Follow the requirements and evidence gates in `REQUIREMENTS.md`. Keep status, acceptance records, and the changelog aligned with observed results.
- Use English for code and technical documentation. Add all user-facing text to the English, French, and Korean locale resources.
- Preserve the local-first architecture. Bind engine services to loopback, require a per-session credential, and validate origins and inputs. Keep SQLite behind the engine.
- Keep observations, credentials, raw logs, datasets, weights, and local projects out of Git. Protect permanent scientific evidence from cache cleanup. Leave LUMEN alone.
- Prioritize YOLO11. Document real training and validation. Pretrained weights are initialization or explicitly labeled baselines. Treat external serialized checkpoints as untrusted.
- Preserve missingness, calibration limits, and provenance. SRRI measures relative intervention priority. DQI is independent. Describe model observations in scientific terms.
- Write scoped, reproducible tests and report failed or untested gates. Build the docs in strict mode. Confirm graphical and CUDA claims with an actual run.
- Develop on `dev` and reserve `main` for stable milestones. Commit accepted milestones after reviewing staged files. Tag only when acceptance passes. Push only with explicit owner authorization.
