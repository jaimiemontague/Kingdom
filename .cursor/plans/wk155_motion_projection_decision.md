# WK155 — actual latest-step presentation window

PM decision, before W3 behavior or after results. Source basis: evidence/wk155_engine_preparation/r1l_multitick_contract/review.md. This settles the later DTO/render handoff; game source stays frozen until the full before baseline and threshold lock are accepted.

Select latest actual fixed-step window alignment for frames draining multiple ticks. Current renderers retain the last observed snapshot endpoint. The seven proposed DTO additions cannot reconstruct a previous ground endpoint from own motion because separation is absent from own motion. Add one optional primitive timestamped previous completed ground XY sample alongside the seven approved projections. The current DTO XY is the other endpoint. Exact field spelling may follow03 conventions; semantics are fixed here.

Both endpoints must belong to the same retained actor incarnation, motion epoch/layer and consecutive actual simulation steps. Publish the real completed-step timestamp, not tick*50ms. Initial/missing/invalid history is None, never a speed estimate or inferred ground coordinate. Transfer, recovery, relocation, interior/layer/capture transitions, reuse/new session and clock regression invalidate stale history; same-tick paused placement keeps the accepted immediate W2 snap.

Use this actual ground window and the matching own-total window for one shared blend fraction in each renderer. The latest own sample can recover the previous own total only for that same valid epoch/window. Body, overlays, bars and picking use the same computed ground pose. No second trailing filter, fabricated separation delta, smoothing mean or projection into a future collision position is authorized. The optional reversing-heading filter remains off unless later evidence specifically justifies it.

Controlled2/4-tick schedules must verify the actual latest-step endpoint timestamps and consistent own/ground phase denominator, plus pause/transfer/reset controls. Existing DTO callers without the new optional field retain their declared fallback and capability limitation; they are not silently treated as measured own movement. The R0 BEFORE data remains the old actual renderer behavior and is not rewritten to pretend this field existed.

03 implements the additive bookkeeping/projections first and proves unchanged ordinary gameplay/state/events/RNG/digest before09 consumes them.05 owns the already-agreed metadata-only Guard strike seam. No path/separation behavior is released by this decision.
