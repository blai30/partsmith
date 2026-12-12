# W2-2B-6: Modeled threads take an annulus and translated copies

Status: Accepted (owner's rule of 2026-11-05); needs human review at the M2 gate: it changes `modeled_thread`'s signature and the meaning of `ThreadKind::Internal`, a public API change under [ADR 0026](0026-kernel-facade-additions-for-errors.md)'s rule, and kernel.md tests 232, 233 and 235 of stage 1 change by spec first. It amends [ADR 0084](0084-wrap-curves-and-modeled-threads-in-the-kernel.md) decision 4, whose call joined an internal tooth by the cut and took no placement, and decision 6, whose join's history inputs were [base, tooth]. It specifies [ADR W2-2B-3](W2-2B-3-threads-cut-the-base-to-the-root-and-fuse-the-tooth.md)'s base preparation and tapped-hole tool in the kernel facade (kernel.md sections 2.15 and 3.4.14), before features/thread.md and features/hole.md (m2-plan.md items 20 and 21, stage 3). It changes no file format, protocol schema, naming algorithm, license or dependency.

## Context

- **Stage 1's call.** `modeled_thread(base, tooth, kind)` fused an external tooth to its base and cut an internal one, a groove, from it ([ADR 0084](0084-wrap-curves-and-modeled-threads-in-the-kernel.md)). The base had to lie at the root already.
- **Spike 8.9's (b).** The user's cylinder or the tap-drill bore is cut back to the root by an annulus over the threaded length, then the tooth is fused, for internal threads too: an internal tooth is the material between two grooves, P/4 wide at its crest and 7P/8 at its root on section 8.2's profile: its inner side is the narrower. The plate's four holes took one tooth and one annulus, translated to each point and joined in one cut and one fuse. Every face, edge and vertex of the results had an OCCT history, the fuse adding one vertex per turn where a root helix crosses the annulus's seam.
- **What the kernel knows.** The annulus runs from the tooth's root out to the user's cylinder, or from the bore's wall out to the root. The kernel knows the root from the tooth, and neither the cylinder's radius nor the bore's.

## Decision

1. **A placement.** `modeled_thread` takes a `ThreadPlacement`: an optional `ThreadAnnulus` (two radii and two heights in the tooth's frame, given by the feature) and one or more offsets. With an annulus, its copies are cut from the base in one call, then the tooth's copies fused in one call. Without one, the base lies at the root and only the fuse runs.
2. **Both kinds fuse.** `ThreadKind::Internal` fuses a tooth whose inner side, the crest, is the narrower. The widths check follows the kind, and stage 1's cut of an internal groove goes. This amends ADR 0084 decision 4, which joined an internal tooth by the cut.
3. **History of the copies.** The result's history inputs are the base, the annuli and the teeth, in offset order. A translated copy keeps its shape's indices: the roles of the untranslated tooth and annulus (`ThreadAnnulusFace`) give every copy's. This amends ADR 0084 decision 6's inputs [base, tooth].
4. **Both arguments kept, per boolean.** kernel.md section 3.4.14 item 8's checks run on the cut and on the fuse, each with its own messages.
5. **Only what section 8.9 ran.** An annulus takes a tooth on a cylinder, whose root lies on the annulus's wall, within the annulus's heights. A thread on a cone takes no annulus.

## Alternatives considered

Every option is open source, built on OCCT. The first criterion of the rule picks none of them. The rule then takes the safest, then the industry standard, then the recommendation of this work. Each choice is Accepted (owner's rule of 2026-11-05).

1. *Where the annulus comes from.* Options: (i) the feature gives it; (ii) the kernel derives it from the base's cylinder face. The rule takes (i), the safest: the feature already resolves the face and the bore, and the kernel would otherwise have to find and measure a face it was not told of.
2. *The internal tooth.* Options: (i) fused, the material between two grooves, as section 8.9 built it; (ii) stage 1's groove, cut. The rule takes (i), the safest: it is the construction that passed every internal input, and a groove after an annulus cut would remove the thread's material twice.
3. *Several holes.* Options: (i) one call with offsets; (ii) one call per hole. The rule takes (i), the safest: section 8.9 measured one cut and one fuse for the plate's four holes, and one call per hole would cut and fuse a growing body four times.

## Consequences

- kernel.md sections 2.15 and 3.4.14 specify the placement, sections 4.2 and 4.3 its messages, and tests 247 to 255 and 272 its behavior. Tests 232, 233 and 235 change by spec first: the internal tooth `M8I` is section 8.9's, the left-hand case of test 232 takes section 8.9's left-hand input `M8L` (its tooth ends at the angle `pi / 4`, and the fuse gave 63 faces, where stage 1's left-hand `M8E`, never run, asked 64), and `the thread's cut dropped its tooth` is no longer a message.
- features/thread.md and features/hole.md (stage 3, track 3A) pass the annulus and the offsets and name a copy's elements by its input history. They check the annulus against [ADR W2-2D-3](W2-2D-3-the-modeled-thread-profile.md)'s profile.
- kernel.md section 8.9's Results and ADR W2-2B-3 point here for the call.
