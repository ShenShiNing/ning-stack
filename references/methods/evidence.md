# Evidence

Read the needed section: Tests, Ladder, Blast radius, Reuse, Numbers, or Verification harness. Risk classes and routine proof live in [Delivery](../flows/delivery.md).

## Tests

- Test observable behavior through public interfaces at the highest existing seam reproducing the risk. For behavior changes, observe a meaningful failure first and work red-to-green vertical slices.
- One distinct current risk per test; group related assertions. Prefer literal/worked/spec expectations over recomputing implementation logic.
- Mock external boundaries (network, provider, clock), not private collaborators. Report a gap if no honest seam exists.
- Visual-only changes use captures. Stateful UI/multi-surface changes must exercise out-of-order async responses, permission/scope revocation clearing stale state and disabled actions, and narrow + wide viewports on a real running surface (not mocked DOM alone).
- Mechanical changes may use existing tests when project rules allow. Delete tests only when dead, tautological, or duplicated at a higher seam; keep unique edge/regression tests on doubt.
- **Zero-work guard:** confirm the runner executed `> 0` relevant cases with no silent skips; `fast_only`, filtered-to-zero, or mocked-away runs are not proof.
- Skip `%` coverage vanity metrics; for high-risk invariants (auth, billing, state machines, parsers), run fault-injection/mutation proof in a disposable copy to confirm the planted fault breaks the suite.

## Ladder

Levels: **1** assertion, **2** source pointer, **3** traced path, **4** executed check, **5** real running surface. Record where proof stops. Mocked tests never prove UX. Never check off whole-repo or multi-platform items from samples/mocks; record unavailable environments/devices as open gaps.

## Blast radius

For R2 or uncertain changes, name the load-bearing safety fact and inspect hidden diff surface: downstream callers, schemas/wire formats, dependency source/patches, resource lifetime, timing, and shared setup. Prove the safety fact at level 4 (level 5 for UX); record confirmed risks and cleared cases with evidence.

## Reuse

Record head, base, and patch identity; link existing output instead of copying it.

1. Inspect the old-to-new base delta: patch files, dependencies, public contracts, lockfiles, build/type config, shared fixtures, resources, and CI inputs. Clean application alone does not prove compatibility.
2. Rebase for conflicts, interactions, or project gates—not unrelated base changes.
3. Carry review and local proof only when the patch is identical (range-diff/patch-id) and no base interaction breaks its assumptions. Changed behavior gets incremental review; changed inputs get affected checks.
4. CI is per head: earlier green runs never substitute for required checks on a new head.

## Numbers

- Before claiming a speedup, inspect measurement code, production settings, machine load, and end-to-end path. Count errors and completed work, confirm work ran inside the timed region, and identify the limiter.
- Compare equally tuned cases using **interleaved ABBA blocks** (`>= 4` blocks / `8` runs per side); report median, spread, unit, count, and peak memory/RSS where relevant. Overlapping spread, unknown limiter, or mismatched settings is inconclusive. A requested ballpark may use one explicitly labelled run.
- Sustained optimization: reproduce, freeze harness + correctness gate, record baseline, test one mechanism per iteration. Keep changes exceeding noise with correctness intact; revert failures with notes; change hypothesis on plateaus.

## Verification harness

- Build a project-local helper only when agents repeatedly improvise the same real-surface verification; reuse existing launch/test infra first.
- Launch safely, check readiness, drive stable handles, capture real outcomes, and clean up only what it started.
- Keep a small feature map and run the helper end to end before relying on it; when the app changes, check the map against source and run affected journeys. Report product regressions instead of hiding them in harness updates, and respect project browser/infra limits.
