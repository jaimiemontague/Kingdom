# WK157 / W5 — Hitch hunt preparation

Status: preparation only. W2 validation remains active, followed by W3 and W4. This document releases no source edits or measurements. Scope comes from the entertainment roadmap; default AI stays active and provider integration is deferred by Jaimie's latest instruction.

## Outcome

Reduce frame spikes and draw calls at FAST, maximum zoom-out and the 80-enemy workload. Preserve tree and grass density, visible content, simulation timing and deterministic behavior. Measure each claimed improvement on compatible before/after sources and fixtures.

## Workload and evidence

Agent12 first extends existing telemetry with one-second scene-graph counts, instanced building/unit/label stage timings and per-system simulation costs. Agent10 reviews measurement definitions and quiet-run conditions. Preserve raw frame times, sample counts, warm-up exclusions, spike definitions, actual entity/building populations and workload interventions.

Use two explicitly labeled workloads. The accepted W1 short combat fixture starts with 24 active buildings but normal destruction leaves only 4–5 active in the measurement window; its raw p10 is 57.8 FPS with VFX and 59.0 without. Reuse that fixture for continuity, without calling it a sustained late kingdom. Add a separate sustained 24-active-building workload, with damage, repair and any replenishment declared before measurement. Record active, POI/lair and total building counts independently. Do not silently change invulnerability or construction workload to improve a score.

The roadmap gate is p10 at least 40 FPS with fewer spikes than the compatible baseline. If the historical W0 CSV cannot support a controlled comparison, state that limit and collect an immediately preceding accepted-wave reference; do not fabricate a W0 speedup. Run performance jobs with one GPU process and no competing heavy tests or captures. Correctness runs with CPU overlap make no performance claim.

## Owner sequence

1. Agent12 adds telemetry and a reproducible FAST/max-zoom/80-enemy preset. Agent11 verifies the workload, counters and source identities. Establish the baseline before optimization.
2. Agent09 caches parsed prefab data and resolved paths, then builds pristine detached templates per prefab and construction stage. Apply tint/texture overrides before flattening, and copy the resulting template per instance. W2 proved that shared Ursina model geometry can already contain transforms baked by another instance: test that flattening cannot mutate the source template, another instance or a later rebuild. Inspect native images of every building type and stage, including runtime placement/destruction/reconstruction.
3. Agent09 adds atlas edge gutters and mip filtering with nearest magnification, plus ground-texture mip filtering/anisotropy. Inspect near/far zoom, animation frames, alpha edges and the W2 foot/depth/interior cases. Any WK128 fixture update must correspond to the authorized texture layout, not conceal a pixel regression.
4. Agent09 stages prewarming through a loading overlay, including prefab instantiation, override textures, shader preparation and first terrain build. Move the existing one-time collect/freeze into completed loading. Preserve the accumulator clamp and dirty HUD/pointer paths. Measure startup and first gameplay hitches separately.
5. Agent03 reuses one FrameContext per frame and updates UI metrics once per tick. Preserve displayed state under zero/multiple ticks, pause, forced relocation and session reset. Verify the exact pinned WK67 digest rather than assuming a renderer-adjacent change is inert.
6. Agent12 cleans the frozen-exe spec, excludes raw asset downloads, sets UPX off and resolves the unused BAM prewarm tool deliberately. Build and boot the actual executable and record its frame probe; source-only startup is insufficient. Keep the existing LLM SDKs until the separately deferred single-provider work is authorized and verified.
7. Agent10 may compare the optional Windows timer-resolution and Panda Cull/Draw switches. Keep them default-off unless the measured gain meets the roadmap's at-least-five-FPS rule with no native artifacts. Restore OS timer state on exit and exercise failure cleanup.

The shared spatial index and larger data-layout changes remain deferred unless measured per-system costs justify a separately scoped ticket. No GeoMipTerrain rewrite or content-density reduction is included.

## Dependency work allowed alongside this wave

The safe dependency subset is a small environment-file loader that preserves supported syntax and existing environment precedence, a runtime/development/build requirements split, and a byte-parity investigation of noise. A pure Python noise replacement ships only with byte-identical heightmaps/world hashes across the fixed seed matrix and unchanged digests; otherwise retain the C library. Do not replace Panda3D, pygame, NumPy, Pillow or Ursina.

Provider migration, SDK removal and live API calls remain deferred. When Jaimie is ready, choose one provider using then-current official pricing and a representative quality/cost check. The original four-provider live-smoke requirement does not justify requesting keys or making calls now.

## Acceptance and dispatch

At release, write exact owner prompts and allowed files in the PM hub, roll logs at the actual boundary and archive the accepted preceding source. Preserve prior dirty work and release metadata. Final acceptance requires measured compatible frame/draw results, native inspection, executable boot proof, quick QA, asset validation for changed assets/manifests and exact WK67. Record limitations and failed experiments alongside the chosen implementation.
