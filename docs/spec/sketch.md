# Sketch (`partsmith-sketch`)

Behavior spec for the M1 sketcher: the typed params of the `sketch` feature, the native constraint solver (ADR 0004), degrees-of-freedom diagnosis, drag solving, profile regions and region matching, and the sketch's messages. This file is the definition of done for `crates/partsmith-sketch`. Read `docs/design/architecture.md` (section "Sketches") and ADR 0004 first. Region matching by boundary, with coverage of split regions and successions, is decided in [ADR 0022](../adr/0022-split-regions-keep-their-area.md); the frame marker of face sketch fallbacks in [ADR 0023](../adr/0023-frames-live-on-the-model.md); both fields this adds to documents (`outline`, `fallback_frame`) are part of file format version 2 ([ADR 0025](../adr/0025-file-format-version-2.md)); the rank tolerance of the Gauss-Newton step and the second solve of a drag frame in [ADR 0052](../adr/0052-step-rank-tolerance-and-unweighted-drag-retry.md); the trust region's exact step in [ADR 0058](../adr/0058-exact-trust-region-step.md); the curve chains that paths and open profiles use, and the region union moved here from `partsmith-features`, in [ADR 0059](../adr/0059-curve-chains-and-the-region-union-in-the-sketch-crate.md); the entity records of format version 3, the recipe and operation contracts and the display polylines in [ADR 0066](../adr/0066-sketch-entities-of-format-version-3-operations-and-display-polylines.md); the curves of M2 item 14 in [ADR 0077](../adr/0077-solver-rows-of-conics-and-splines.md) (their solver rows and hidden curve parameters), [ADR 0078](../adr/0078-fit-spline-interpolation-and-spline-tool-defaults.md) (the fit spline interpolation and the spline tool's defaults), [ADR 0079](../adr/0079-conic-and-spline-pieces-intersections-areas-and-lengths.md) (their pieces, intersections, areas and lengths), [ADR 0080](../adr/0080-conic-and-spline-tools-reach-the-core-in-wave-2.md) (their tools' recipes in wave 2) and [ADR 0081](../adr/0081-axis-roles-of-ellipses-and-hyperbolas.md) (the axis roles); the constraints of M2 item 15 in [ADR W2-2A-1](../adr/W2-2A-1-constraint-records-of-the-remaining-sketch-constraints.md) (their records), [ADR W2-2A-2](../adr/W2-2A-2-knot-points-and-pole-weights.md) (knot points and pole weights), [ADR W2-2A-3](../adr/W2-2A-3-rows-of-the-remaining-constraints-and-the-scalar-value-kind.md) (their rows and the scalar value kind) and [ADR W2-2A-4](../adr/W2-2A-4-block-angle-to-an-axis-and-line-distances-need-no-new-type.md) (block, the angle of a line to an axis and the distance between lines, which need no new type). Messages follow [the error guidelines](../guidelines/errors.md).

Conventions in this document:

- Lengths are millimeters and angles are radians, both `f64`, as everywhere in the core. Sketch coordinates are `(u, v)` in the sketch plane; the JSON fields call them `[x, y]` pairs.
- "Bitwise equal" means equal `f64::to_bits`. "Within t" means an absolute difference of at most `t` in mm (or rad for angles) unless a relative tolerance is stated.
- Formulas use ASCII: `norm(v)` is the Euclidean length, `cross(u, v) = u.x * v.y - u.y * v.x`, `dot(u, v) = u.x * v.x + u.y * v.y`.
- "Document order" means the order of the `entities` and `constraints` arrays, which is creation order.

## 1. Purpose and scope

`partsmith-sketch` is pure Rust with no kernel dependency. It depends on `partsmith-model` (`Id`, `Expr`, `LINEAR_TOLERANCE`) and `partsmith-naming` (`Reference`), plus `serde`, `schemars` and `thiserror`. Its sparse rank-revealing QR is its own code (ADR 0015). It does not evaluate expressions, resolve face references, read datum results, build kernel profiles, record edits or define protocol messages; those belong to `partsmith-features`, `partsmith-engine` and `partsmith-protocol`, which call the API below.

### 1.1 In M1

- `SketchParams` (plane, entities, constraints) with its exact JSON form, JSON Schema derive and validation.
- Sketch planes: origin plane, datum feature, a body's face reference (naming's `Reference`) with a fallback placement and the frame it is in (`fallback_frame`); the `Placement` frame and the rule that places a sketch on a resolved face.
- Entities: point, line, circle, arc, each with a construction flag.
- `PointRef` strings and point roles.
- Reserved references `origin`, `x_axis` and `y_axis` for the sketch's own origin and axes, usable in constraints as fixed constants.
- Constraints: coincident, point_on_object, horizontal, vertical, parallel, perpendicular, tangent, collinear, concentric, equal, symmetric, midpoint, fix, distance (point-point, line length, point-line), horizontal_distance, vertical_distance, radius, diameter, angle. Driving and reference dimensions.
- The native solver behind a `Solver` trait: flat parameter vector, component decomposition, substitution of trivial equalities, a trust region with a Levenberg-Marquardt fallback (dog-leg in M1; the exact step since ADR 0058, section 3.7.4), convergence at `1e-10`, warm start from the stored geometry, deterministic results.
- Diagnosis by rank-revealing QR: degrees of freedom, redundant and conflicting constraint ids, per-entity constraint state.
- Drag solving with a weakly pinned target.
- Measured values of all dimensions (driving and reference).
- Profiles: planar arrangement of the non-construction curves, closed regions with holes, `RegionKey`, region outline and region fingerprint, region matching by boundary with coverage of split regions, successions and loss reasons, profile check findings with the connect-ends fix, and the oriented exact-curve loops that features turn into kernel profiles.
- Messages that name entities and constraints by kind, position and value instead of ids, with one-click fixes and a technical detail (section 4).
- The mirrored drawing of a sketch, with its constraints, point references and region references rewritten to hold on it (section 3.17).
- Performance budgets with a defined benchmark, and property tests.

### 1.2 Later (explicitly not in M1)

- Entities: ellipse, elliptical arc, parabola, hyperbola, conic (rho), B-spline by control points, B-spline by fit points (periodic option). Since M2's wave 1 their records are fixed in section 2.12 ([ADR 0066](../adr/0066-sketch-entities-of-format-version-3-operations-and-display-polylines.md)). M2 item 14 (wave 2) builds them.
- Sketch text (TrueType, along path), canvas image for tracing, DXF and SVG import into sketches, DXF and SVG export. The text entity's record is fixed in section 2.12. M2 item 27 (wave 3) builds it.
- Drawing tools as entity types: rectangles, polygons, slots, 3-point and tangent arcs. In M1 the UI emits these as lines, arcs and constraints. From M2 they are recipes of this crate that emit the same entities and constraints (section 2.13, M2 item 24, wave 3, the M2 plan's choice 4). No entity type is added for them.
- Modify tools: trim, extend, split or break, 2D fillet, 2D chamfer, offset, sketch mirror, sketch patterns, move, copy, rotate, scale. From M2 they are operations of this crate that return the changed sketch (section 2.13, M2 item 25, wave 3, the M2 plan's choice 5).
- Projected and reference geometry: project edges, faces and bodies, intersect body with plane, silhouette, include from another sketch (carbon copy), break link. Since M2's wave 1 an entity's `link` is fixed in section 2.12. M2 item 26 (wave 3) builds it.
- Constraints: smooth (G2), block, arc length, angle of a line to an axis, refraction (Snell's law), B-spline knot and weight, symmetric curves (two lines or circles about a line), midpoint of an arc, distance point-circle, circle-circle and line-line. M2 item 15 (wave 2) brings them (section 1.3).
- An explicit tangent-at-endpoint mode in JSON (M1 detects touch points automatically, section 3.6.4). M3 (m2-plan.md section 5.1, the row on canvas images).
- Fix with stored target coordinates (M1 fix freezes the current stored geometry). M3 (m2-plan.md section 5.1, note of 2026-11-23).
- Auto-constraint inference and dimension-as-you-draw (UI and engine features that emit M1 constraints).
- Ranked removal suggestions for redundant and conflicting constraints.
- Alternative solver backends (for example PlaneGCS) behind the `Solver` trait, and user-visible solver options.
- Open-profile consumers (rib, web), text profiles, a region-union helper. M2's wave 1 brings the chain API that open-profile consumers read and the region union (section 1.3). The consumers come with their own feature specs, and text profiles with sketch text (M2 item 27).
- Sketch attachment options beyond plane and face (offset, angle, flip, attachment modes).
- A guarantee of bit-identical solver results across compilation targets (section 3.12).

### 1.3 In M2

M2's wave 1 adds, by [ADR 0059](../adr/0059-curve-chains-and-the-region-union-in-the-sketch-crate.md) (the M2 plan's item 3):

- Curve chains (sections 2.10 and 3.18): lines and arcs in order, each ending where the next starts, or one circle, which a feature uses as a path or as an open profile. A stored chain is a `ChainRef`: the ids of its entities in chain order with their directions, a fingerprint, and whether it was closed. `build_chain` checks and orients a chain, `match_chain` finds a stored chain again, `chain_through` gives the chain a pick stands for, and `SketchParams::mirrored_chain` writes a chain for the mirrored drawing (section 3.17). Sweep paths (M2 item 18, wave 2), ribs and webs (item 28, wave 3) and thin-wall extrudes (item 29, wave 3) read chains through features.md section 3.16. What each of them does with a chain is set by its own spec.
- The region union (sections 2.11 and 3.19), moved here from `partsmith-features` with no change in behavior. features.md section 3.7 builds its kernel faces from it.

M2's wave 1 also fixes, by [ADR 0066](../adr/0066-sketch-entities-of-format-version-3-operations-and-display-polylines.md), the contracts that waves 2 and 3 build on. No code of them lands in wave 1. Each item's spec step fills in what these sections leave to it, before its code:

- The entity records of format version 3 (sections 2.12 and 3.20): ellipse, elliptical arc, parabola, hyperbola, conic, the three B-spline kinds and text, and the `link` that makes an entity follow a model element or an entity of another sketch. M2 item 14 (wave 2) builds the curves, item 26 (wave 3) the links and item 27 (wave 3) the text.
- The point roles `vertex`, `focus` and `control` (section 2.4), with item 14.
- The display polylines of every entity whose kind is not point, line, circle or arc (section 3.20.9), with item 14. The protocol's `sketch_solved` carries them (protocol.md section 2.6), as ADR 0066 amends spec README decision D15.
- Recipes and operations (sections 2.13 and 3.21): the drawing and modify tools as functions of this crate that return the changed sketch. Item 14 (wave 2) brings the first recipes, and items 24 and 25 (wave 3) the rest.

M2's wave 2 builds item 14, the curves of format version 3, by [ADR 0077](../adr/0077-solver-rows-of-conics-and-splines.md) to [ADR 0081](../adr/0081-axis-roles-of-ellipses-and-hyperbolas.md):

- The eight curve kinds of section 2.12 (`ellipse`, `elliptical_arc`, `parabola`, `hyperbola`, `conic`, `bspline`, `fit_spline` and `fixed_spline`) with the roles of section 2.4, the axis roles `major` and `minor` included (ADR 0081), and the constraints of section 3.4 that take them.
- Their solver parameters, internal rows and hidden curve parameters (section 3.20.3, ADR 0077), and the fit spline interpolation (section 3.20.5, ADR 0078).
- Their part in profiles, region matching, mirrored drawings, chains and the region union (sections 3.13 to 3.19, ADR 0079), and their display polylines (section 3.20.9).
- The recipes of the conic and spline tools, with `apply_recipe`, protocol.md command 39 and the error code `sketch_operation_failed` (sections 2.13 and 3.21.1, ADR 0080 and ADR 0078).

M2's wave 2 also builds item 15, the remaining constraints of technical design section 7, by [ADR W2-2A-1](../adr/W2-2A-1-constraint-records-of-the-remaining-sketch-constraints.md) to [ADR W2-2A-4](../adr/W2-2A-4-block-angle-to-an-axis-and-line-distances-need-no-new-type.md) (section 3.22):

- Eight constraint types of format version 3 (section 2.5): `smooth` (G2 at a junction), `arc_length`, `circle_distance` (from a point to a circle and between two circles), `symmetric_curves` (two lines, circles or arcs about a line), `arc_midpoint`, `refraction` (Snell's law), `knot_point` and `weight` (the knot and weight constraints of B-splines).
- Their catalog rows, value checks, solver rows, measured values, mirrored forms and words (sections 3.4, 3.5, 3.10, 3.17 and 3.22), and the value kind `Scalar` of a weight and a refraction ratio (section 2.2).
- A driving `weight` makes the weight of the pole it names a solver parameter. Knots stay constants of the solve (sections 3.20.3 and 3.22.4, ADR W2-2A-2).
- Block, the angle of a line to an axis and the distance between two lines take M1's records: `fix` on each entity of a selection, `angle` with `x_axis` or `y_axis`, and a point-line `distance` between parallel lines (section 3.22.8, ADR W2-2A-4).
- `refraction`, `knot_point` and `weight` are fourth in the M2 plan's cut order (risk 11). Their tests are a group of their own (tests 450 to 469). A cut ADR moves the group and takes the other places section 6.27 lists.

## 2. Public API

Everything below is public in `partsmith_sketch`. Types that appear in documents or protocol messages derive `Clone, Debug, PartialEq, serde::Serialize, serde::Deserialize, schemars::JsonSchema`; enums with only unit variants also derive `Copy, Eq, Hash`. Every public item has a doc comment; the one-line comments below are those doc comments. Tags follow architecture.md "Serialization": records (sketch entities, sketch constraints, profile findings) are tagged with `type`; value enums nested in records or messages (`SketchPlane`, `DragTarget`, `ProfileCurve`, `RegionMatch`, `RegionLoss`, `ChainMatch`, `ChainLoss`) are tagged with `kind`.

### 2.1 Constants and re-exports

```rust
pub use partsmith_model::{Expr, Id};

/// Largest absolute residual (mm) at which the solver considers a row satisfied.
pub const SOLVER_TOLERANCE: f64 = 1e-10;
/// Iteration limit for each of the trust-region and Levenberg-Marquardt passes on one component.
pub const MAX_ITERATIONS: u32 = 100;
/// Relative norm below which a Jacobian row counts as dependent on earlier rows in the diagnosis
/// (section 3.8) and in the second trust-region pass; the first pass uses 1e-6 (section 3.7.4).
pub const RANK_TOLERANCE: f64 = 1e-8;
/// Inconsistency (mm) above which a dependent row counts as conflicting rather than redundant.
pub const CONFLICT_TOLERANCE: f64 = 1e-9;
/// Weight that weakly pins dragged parameters to their targets.
pub const DRAG_WEIGHT: f64 = 100.0;
/// Distance (mm) within which profile vertices merge; equals `partsmith_model::LINEAR_TOLERANCE`.
pub const PROFILE_TOLERANCE: f64 = partsmith_model::LINEAR_TOLERANCE;
/// Largest gap (mm) between two open ends of different curves that a profile finding offers to connect (section 3.13.3).
pub const CONNECT_DISTANCE: f64 = 2.0;
/// Reserved point reference to the sketch origin, the point (0, 0) (section 3.16).
pub const ORIGIN: &str = "origin";
/// Reserved line reference to the sketch x axis, the infinite line through the origin along +u (section 3.16).
pub const X_AXIS: &str = "x_axis";
/// Reserved line reference to the sketch y axis, the infinite line through the origin along +v (section 3.16).
pub const Y_AXIS: &str = "y_axis";
```

### 2.2 Sketch params and planes

```rust
/// Params of a `sketch` feature; flattened into its feature record after the record's own fields (`id`, `type`, `name`, `suppressed`).
pub struct SketchParams {
    /// Where the sketch lies in model space.
    pub plane: SketchPlane,
    /// Geometry in creation order; always written, a missing key loads as empty.
    #[serde(default)]
    pub entities: Vec<SketchEntity>,
    /// Constraints in creation order; always written, a missing key loads as empty.
    #[serde(default)]
    pub constraints: Vec<SketchConstraint>,
}

impl SketchParams {
    /// Checks ids, the plane, geometry and references; returns the first problem in the order of section 3.4.
    pub fn validate(&self) -> Result<(), SketchError>;
    /// The entity with this id.
    pub fn entity(&self, id: &Id) -> Option<&SketchEntity>;
    /// The constraint with this id.
    pub fn constraint(&self, id: &Id) -> Option<&SketchConstraint>;
    /// Stored coordinates of a point reference (`[0.0, 0.0]` for `origin`), or `None` if it does not resolve to a point.
    pub fn point(&self, point: &PointRef) -> Option<[f64; 2]>;
    /// Driving dimensional constraints in document order, with the kind of value each expects.
    pub fn driving_dimensions(&self) -> Vec<DimensionInput<'_>>;
    /// The same sketch mirrored across its x axis, every constraint rewritten to hold on the mirrored geometry
    /// (section 3.17). Ids, order, expressions, flags and the plane are unchanged.
    pub fn mirrored(&self) -> SketchParams;
    /// What a point reference of this sketch names in `mirrored()`: the start and end of an arc swap, every other
    /// reference is unchanged (section 3.17).
    pub fn mirrored_point(&self, point: &PointRef) -> PointRef;
    /// A region reference of this sketch as it reads on `mirrored()` (section 3.17).
    pub fn mirrored_region(&self, region: &RegionRef) -> RegionRef;
    /// A chain reference of this sketch as it reads on `mirrored()` (section 3.17).
    pub fn mirrored_chain(&self, chain: &ChainRef) -> ChainRef;
}

/// A driving dimension whose expression the caller evaluates before solving.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct DimensionInput<'a> {
    /// The dimensional constraint's id.
    pub constraint: &'a Id,
    /// Its unevaluated expression.
    pub expr: &'a Expr,
    /// Whether the value is a length (mm), an angle (rad) or, since M2 item 15, a plain number.
    pub kind: ValueKind,
}

/// What a dimension measures.
#[serde(rename_all = "snake_case")]
pub enum ValueKind {
    /// A length in mm.
    Length,
    /// An angle in radians.
    Angle,
    /// Since M2 item 15: a plain number with no unit, the value of a `weight` or a `refraction` (section 3.22.2).
    Scalar,
}

/// Resolved values of driving dimensions in internal units (mm, rad or, for `Scalar`, the plain number), keyed by constraint id.
pub type DimensionValues = std::collections::BTreeMap<Id, f64>;

/// Where a sketch lies.
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum SketchPlane {
    /// One of the three origin planes.
    Origin { plane: OriginPlane },
    /// The plane produced by a datum feature, for example a `datum_plane`.
    Datum { feature: Id },
    /// A planar face of `body`, plus the placement used when the face cannot be resolved and the coordinates it is in.
    Face {
        body: Id,
        face: partsmith_naming::Reference,
        fallback: Placement,
        /// Omitted from JSON when `World`.
        #[serde(default, skip_serializing_if = "HintFrame::is_world")]
        fallback_frame: HintFrame,
    },
}

/// Which coordinates a face sketch's `fallback` is in (section 3.1, features.md section 3.6).
#[serde(rename_all = "snake_case")]
pub enum HintFrame {
    /// World coordinates: the default, and the meaning of every fallback written before file format version 2.
    #[default]
    World,
    /// The coordinates of the face's own feature, before any later Move body or copy transform.
    Body,
}

impl HintFrame {
    /// True for `World`; used to omit the default when saving.
    pub fn is_world(&self) -> bool;
}

/// An origin plane, serialized as "XY", "XZ" or "YZ".
pub enum OriginPlane {
    /// Normal +Z, x axis +X.
    #[serde(rename = "XY")]
    Xy,
    /// Normal -Y, x axis +X, so sketch up is +Z.
    #[serde(rename = "XZ")]
    Xz,
    /// Normal +X, x axis +Y, so sketch up is +Z.
    #[serde(rename = "YZ")]
    Yz,
}

impl OriginPlane {
    /// The fixed placement of this plane (section 3.1).
    pub fn placement(self) -> Placement;
}

/// A right-handed frame that places sketch coordinates in model space.
pub struct Placement {
    /// Model-space position (mm) of sketch point (0, 0).
    pub origin: [f64; 3],
    /// Unit model-space direction of sketch +u.
    pub x_axis: [f64; 3],
    /// Unit normal of the sketch plane; sketch +v is `normal x x_axis`.
    pub normal: [f64; 3],
}

impl Placement {
    /// Unit direction of sketch +v, `normal x x_axis`.
    pub fn y_axis(&self) -> [f64; 3];
    /// Model-space point of sketch coordinates `(u, v)`: `origin + u * x_axis + v * y_axis`.
    pub fn to_world(&self, point: [f64; 2]) -> [f64; 3];
    /// Checks that all values are finite and the axes are unit length and perpendicular within 1e-9.
    pub fn validate(&self) -> Result<(), SketchError>;
    /// The placement on a resolved plane, keeping origin and x axis as close to `hint` as possible (section 3.1).
    pub fn on_plane(plane_point: [f64; 3], plane_normal: [f64; 3], hint: &Placement) -> Result<Placement, SketchError>;
}
```

JSON examples:

```json
{"kind": "origin", "plane": "XY"}
```

```json
{"kind": "datum", "feature": "f-dp1"}
```

```json
{"kind": "face", "body": "b-1", "face": {"q": "f-ext1/end-cap", "fp": "plane|n=0,0,1|c=40,25,30|a=4000|adj=4,4"}, "fallback": {"origin": [0, 0, 30], "x_axis": [1, 0, 0], "normal": [0, 0, 1]}}
```

The same plane attached since file format version 2, with its fallback in body coordinates:

```json
{"kind": "face", "body": "b-1", "face": {"q": "f-ext1/end-cap", "fp": "plane|n=0,0,1|c=40,25,30|a=4000|adj=4,4"}, "fallback": {"origin": [0, 0, 30], "x_axis": [1, 0, 0], "normal": [0, 0, 1]}, "fallback_frame": "body"}
```

A `Placement` alone: `{"origin": [0, 0, 30], "x_axis": [1, 0, 0], "normal": [0, 0, 1]}`. The `face` field is a `partsmith_naming::Reference` (with `nb` and `merged` when the pick stored them), and `body` names the body it is resolved in, as for every stored reference (naming.md section 2.4). `HintFrame` serializes as `"world"` or `"body"`; `partsmith-features` uses the same type for its placement helpers (features.md section 3.6).

### 2.3 Entities

```rust
/// One sketch entity: `{"id", "type", geometry fields, "construction"}`.
pub struct SketchEntity {
    /// Permanent id; generated ids are "e-" plus 12 lowercase hex characters.
    pub id: Id,
    /// Kind and geometry; the `type` tag and fields are flattened into the record.
    #[serde(flatten)]
    pub geometry: Geometry,
    /// Construction geometry is solved but never part of a profile; omitted from JSON when false.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub construction: bool,
}

/// Geometry of an entity in sketch coordinates.
#[serde(tag = "type", rename_all = "snake_case")]
pub enum Geometry {
    /// A point.
    Point { position: [f64; 2] },
    /// A segment from `start` to `end`; its direction is start to end.
    Line { start: [f64; 2], end: [f64; 2] },
    /// A full circle; its direction is counterclockwise.
    Circle { center: [f64; 2], radius: f64 },
    /// An arc running counterclockwise from `start_angle` to `end_angle` (radians from +u).
    Arc { center: [f64; 2], radius: f64, start_angle: f64, end_angle: f64 },
}

/// The kind of an entity.
#[serde(rename_all = "snake_case")]
pub enum EntityKind { Point, Line, Circle, Arc }

impl SketchEntity {
    /// The kind of this entity.
    pub fn kind(&self) -> EntityKind;
    /// Coordinates of one of this entity's points, or `None` when the role does not apply to its kind.
    pub fn point(&self, role: PointRole) -> Option<[f64; 2]>;
}

impl Geometry {
    /// Counterclockwise sweep of an arc in [0, 2*pi): `(end_angle - start_angle).rem_euclid(2*pi)`; `None` for other kinds.
    pub fn arc_sweep(&self) -> Option<f64>;
}
```

JSON examples (one per kind):

```json
{"id": "e-7", "type": "point", "position": [40, 25]}
{"id": "e-1", "type": "line", "start": [0, 0], "end": [80, 0]}
{"id": "e-6", "type": "line", "start": [40, 0], "end": [40, 50], "construction": true}
{"id": "e-5", "type": "circle", "center": [40, 25], "radius": 5}
{"id": "e-9", "type": "arc", "center": [20, 0], "radius": 5, "start_angle": 4.71238898038469, "end_angle": 1.5707963267948966}
```

The arc `e-9` runs counterclockwise from (20, -5) through (25, 0) to (20, 5).

### 2.4 Point references

```rust
/// A point of an entity, written "<entity-id>" for a point entity or "<entity-id>.<role>".
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct PointRef {
    /// The entity that owns the point.
    pub entity: Id,
    /// Which of its points.
    pub role: PointRole,
}

/// A point role. Derives `PartialOrd, Ord` in declaration order, besides the common derives.
pub enum PointRole {
    /// Written as the bare entity id: the point entity itself, or, in `fix` only, the whole entity of any kind.
    Point,
    /// Start of a line or arc; written ".start".
    Start,
    /// End of a line or arc; written ".end".
    End,
    /// Center of a circle or arc; written ".center".
    Center,
}

impl std::str::FromStr for PointRef { type Err = SketchError; }
impl std::fmt::Display for PointRef {}
```

`PointRef` serializes as its string form. Its JSON Schema is `{"type": "string", "pattern": "^[A-Za-z0-9_-]{1,64}(\\.(start|end|center))?$"}`. Examples: `"e-1.start"`, `"e-5.center"`, `"e-7"`. The reserved reference `"origin"` (section 3.16) parses as `PointRef { entity: origin, role: Point }`.

Since format version 3 (section 2.12, ADR 0066), three roles follow `Center` in declaration order: `Vertex`, written `.vertex`, the vertex of a parabola; `Focus`, written `.focus`, the focus of a parabola; and `Control`, written `.control`, the control point of a conic. M2 item 14 adds them. Item 14 also adds two roles after `Control` ([ADR 0081](../adr/0081-axis-roles-of-ellipses-and-hyperbolas.md), which amends ADR 0066 decision 2): `Major`, written `.major`, the end of the major semi-axis of an ellipse or elliptical arc (`center + major`), and `Minor`, written `.minor`, the end of its minor semi-axis on the left of `major` (`center + minor_radius * n`, section 3.20.1). A hyperbola takes `Vertex`, the vertex of its branch (`center + major`). Item 14's pattern is `"^[A-Za-z0-9_-]{1,64}(\\.(start|end|center|vertex|focus|control|major|minor))?$"`, and section 3.3's grammar takes the same eight roles. Until item 14 `"e-1.vertex"` fails with `InvalidPointRef`, as test 10 checks for `e-1.mid`.

### 2.5 Constraints

```rust
/// One constraint: `{"id", "type", reference fields, "expr", "driving"}`.
pub struct SketchConstraint {
    /// Permanent id; generated ids are "c-" plus 12 lowercase hex characters.
    pub id: Id,
    /// Kind and references; the `type` tag and fields are flattened into the record.
    #[serde(flatten)]
    pub kind: ConstraintKind,
}

/// Every sketch constraint type. JSON field order is the declaration order below.
#[serde(tag = "type", rename_all = "snake_case")]
pub enum ConstraintKind {
    /// Two points are the same point.
    Coincident { points: [PointRef; 2] },
    /// A point lies on a line (its infinite extension), a circle, or an arc's circle.
    PointOnObject { point: PointRef, curve: Id },
    /// A line, or the segment between two points, is parallel to +u.
    Horizontal(Alignment),
    /// A line, or the segment between two points, is parallel to +v.
    Vertical(Alignment),
    /// Two lines are parallel.
    Parallel { lines: [Id; 2] },
    /// Two lines are perpendicular.
    Perpendicular { lines: [Id; 2] },
    /// A line and a circle or arc, or two circles or arcs, touch tangentially.
    Tangent { curves: [Id; 2] },
    /// Two lines lie on one infinite line.
    Collinear { lines: [Id; 2] },
    /// Two circles or arcs share a center.
    Concentric { curves: [Id; 2] },
    /// Two lines have equal length, or two circles or arcs have equal radius.
    Equal { curves: [Id; 2] },
    /// Two points are mirror images about a line.
    Symmetric { points: [PointRef; 2], line: Id },
    /// A point is the midpoint of a line.
    Midpoint { point: PointRef, line: Id },
    /// A point, or a whole entity when the reference is a bare id, keeps its stored position.
    Fix { target: PointRef },
    /// Distance between two points, length of a line, or distance from a point to a line.
    Distance {
        #[serde(flatten)]
        target: DistanceTarget,
        #[serde(flatten)]
        dimension: DimensionExpr,
    },
    /// Signed u-extent: `u(second) - u(first)`, or `u(end) - u(start)` of a line.
    HorizontalDistance {
        #[serde(flatten)]
        target: Alignment,
        #[serde(flatten)]
        dimension: DimensionExpr,
    },
    /// Signed v-extent: `v(second) - v(first)`, or `v(end) - v(start)` of a line.
    VerticalDistance {
        #[serde(flatten)]
        target: Alignment,
        #[serde(flatten)]
        dimension: DimensionExpr,
    },
    /// Radius of a circle or arc.
    Radius {
        curve: Id,
        #[serde(flatten)]
        dimension: DimensionExpr,
    },
    /// Diameter of a circle or arc.
    Diameter {
        curve: Id,
        #[serde(flatten)]
        dimension: DimensionExpr,
    },
    /// Counterclockwise angle from the first line to the second, modulo pi.
    Angle {
        lines: [Id; 2],
        #[serde(flatten)]
        dimension: DimensionExpr,
    },
}

/// A line, or an ordered pair of points; serialized as `{"line": ..}` or `{"points": [..]}`.
#[serde(untagged)]
pub enum Alignment {
    Line { line: Id },
    Points { points: [PointRef; 2] },
}

/// What a distance measures; serialized as `{"points": [..]}`, `{"point": .., "line": ..}` or `{"line": ..}`.
#[serde(untagged)]
pub enum DistanceTarget {
    /// Distance between two points.
    Points { points: [PointRef; 2] },
    /// Perpendicular distance from a point to a line's infinite extension.
    PointLine { point: PointRef, line: Id },
    /// Length of a line.
    Line { line: Id },
}

/// The value part of a dimensional constraint.
pub struct DimensionExpr {
    /// The dimension's expression, evaluated by the caller (section 3.5).
    pub expr: Expr,
    /// False makes a reference dimension that only reports; omitted from JSON when true.
    #[serde(default = "default_true", skip_serializing_if = "is_true")]
    pub driving: bool,
}

impl SketchConstraint {
    /// The JSON type name, for example "point_on_object".
    pub fn type_name(&self) -> &'static str;
    /// The expression and driving flag of a dimensional constraint.
    pub fn dimension(&self) -> Option<&DimensionExpr>;
    /// Length or angle, for dimensional constraints, and since M2 item 15 scalar for `refraction` and `weight`.
    pub fn value_kind(&self) -> Option<ValueKind>;
    /// Every entity id this constraint references, in field order, without duplicates; reserved references (section 3.16) are not entities and are left out.
    pub fn referenced_entities(&self) -> Vec<&Id>;
}
```

The `#[serde(...)]` attributes describe the JSON shape; serde's `flatten`, `untagged` and `deny_unknown_fields` do not combine, so implementations may write `Serialize` and `Deserialize` by hand as long as the JSON and the schema match this section and section 3.3.

JSON example for every constraint type and form:

```json
{"id": "c-1", "type": "coincident", "points": ["e-1.end", "e-2.start"]}
{"id": "c-2", "type": "point_on_object", "point": "e-7", "curve": "e-5"}
{"id": "c-3", "type": "horizontal", "line": "e-1"}
{"id": "c-4", "type": "horizontal", "points": ["e-5.center", "e-11.center"]}
{"id": "c-5", "type": "vertical", "line": "e-2"}
{"id": "c-6", "type": "vertical", "points": ["e-7", "e-5.center"]}
{"id": "c-7", "type": "parallel", "lines": ["e-1", "e-3"]}
{"id": "c-8", "type": "perpendicular", "lines": ["e-1", "e-2"]}
{"id": "c-9", "type": "tangent", "curves": ["e-3", "e-9"]}
{"id": "c-10", "type": "collinear", "lines": ["e-1", "e-12"]}
{"id": "c-11", "type": "concentric", "curves": ["e-5", "e-11"]}
{"id": "c-12", "type": "equal", "curves": ["e-1", "e-3"]}
{"id": "c-13", "type": "symmetric", "points": ["e-9.start", "e-9.end"], "line": "e-6"}
{"id": "c-14", "type": "midpoint", "point": "e-7", "line": "e-1"}
{"id": "c-15", "type": "fix", "target": "e-1.start"}
{"id": "c-16", "type": "fix", "target": "e-5"}
{"id": "c-17", "type": "distance", "points": ["e-1.start", "e-7"], "expr": "12.5 mm"}
{"id": "c-18", "type": "distance", "line": "e-1", "expr": "width"}
{"id": "c-19", "type": "distance", "point": "e-7", "line": "e-3", "expr": "wall + 1 mm", "driving": false}
{"id": "c-20", "type": "horizontal_distance", "points": ["e-1.start", "e-5.center"], "expr": "20 mm"}
{"id": "c-21", "type": "horizontal_distance", "line": "e-1", "expr": "80 mm"}
{"id": "c-22", "type": "vertical_distance", "points": ["e-1.start", "e-5.center"], "expr": "15 mm"}
{"id": "c-23", "type": "vertical_distance", "line": "e-2", "expr": "50 mm"}
{"id": "c-24", "type": "radius", "curve": "e-9", "expr": "3 mm"}
{"id": "c-25", "type": "diameter", "curve": "e-5", "expr": "hole_d"}
{"id": "c-26", "type": "angle", "lines": ["e-1", "e-12"], "expr": "30 deg"}
```

Constraints that use the reserved references of section 3.16:

```json
{"id": "c-27", "type": "coincident", "points": ["e-1.start", "origin"]}
{"id": "c-28", "type": "point_on_object", "point": "e-5.center", "curve": "y_axis"}
{"id": "c-29", "type": "angle", "lines": ["x_axis", "e-12"], "expr": "30 deg"}
{"id": "c-30", "type": "symmetric", "points": ["e-9.start", "e-9.end"], "line": "x_axis"}
```

Since format version 3 (M2 item 15, [ADR W2-2A-1](../adr/W2-2A-1-constraint-records-of-the-remaining-sketch-constraints.md)), eight types follow `Angle` in `ConstraintKind`, in this order. JSON field order is the declaration order. Section 3.22 gives their catalog rows, values, rows and words. A build writes one of these records only once item 15 has landed. From then on its shape and meaning are fixed until the M2 gate (file-format.md section 3.9, version 3 rule 2).

```rust
pub enum ConstraintKind {
    // The 19 types above, then:
    /// Two curves meet at an end of each with one tangent and one curvature (G2).
    Smooth { curves: [Id; 2] },
    /// Length of a circular arc along the arc.
    ArcLength {
        curve: Id,
        #[serde(flatten)]
        dimension: DimensionExpr,
    },
    /// Distance from a point to a circle or arc's circle, or between two of them, on the side the geometry starts on.
    CircleDistance {
        #[serde(flatten)]
        target: CircleDistanceTarget,
        #[serde(flatten)]
        dimension: DimensionExpr,
    },
    /// Two lines, two circles or two arcs are mirror images about a line.
    SymmetricCurves { curves: [Id; 2], line: Id },
    /// A point is the midpoint of an arc.
    ArcMidpoint { point: PointRef, curve: Id },
    /// Snell's law where a ray ending at the first point meets a boundary curve and a ray starting at the second point leaves it; the value is the ratio n2 / n1 of the refractive indices.
    Refraction {
        points: [PointRef; 2],
        curve: Id,
        #[serde(flatten)]
        dimension: DimensionExpr,
    },
    /// A point lies on a spline at one of its knot values.
    KnotPoint { point: PointRef, curve: Id, knot: f64 },
    /// The weight of one pole of a `bspline`, the pole named by its point entity.
    Weight {
        pole: Id,
        curve: Id,
        #[serde(flatten)]
        dimension: DimensionExpr,
    },
}

/// What a circle distance measures; serialized as `{"point": .., "curve": ..}` or `{"curves": [..]}`.
#[serde(untagged)]
pub enum CircleDistanceTarget {
    /// From a point to a circle or arc's circle.
    PointCurve { point: PointRef, curve: Id },
    /// Between two circles or arcs' circles.
    Curves { curves: [Id; 2] },
}
```

JSON examples, one per type and form. The ids name entities as the M1 examples above do: `e-1`, `e-2` and `e-3` are lines, `e-5` and `e-11` circles, `e-7` a point, `e-9` an arc, and `e-20` the `bspline` `E-20` of section 2.12, whose poles are `e-21` to `e-24`:

```json
{"id": "c-31", "type": "smooth", "curves": ["e-9", "e-20"]}
{"id": "c-32", "type": "arc_length", "curve": "e-9", "expr": "15.707963 mm"}
{"id": "c-33", "type": "circle_distance", "point": "e-7", "curve": "e-5", "expr": "2 mm"}
{"id": "c-34", "type": "circle_distance", "curves": ["e-5", "e-11"], "expr": "4 mm", "driving": false}
{"id": "c-35", "type": "symmetric_curves", "curves": ["e-1", "e-3"], "line": "y_axis"}
{"id": "c-36", "type": "arc_midpoint", "point": "e-7", "curve": "e-9"}
{"id": "c-37", "type": "refraction", "points": ["e-1.end", "e-2.start"], "curve": "x_axis", "expr": "1.5"}
{"id": "c-38", "type": "knot_point", "point": "e-7", "curve": "e-20", "knot": 0}
{"id": "c-39", "type": "weight", "pole": "e-22", "curve": "e-20", "expr": "n_weight"}
```

`knot` is a JSON number at full `f64` precision, never an integer index (file-format.md test 73). Its value names a knot: it must equal one of the curve's `knots` (section 3.22.1).

### 2.6 Solver

```rust
/// A sketch solver backend. `NativeSolver` is the only M1 implementation.
pub trait Solver {
    /// The interactive drag state this backend returns.
    type Drag: DragSession;
    /// Solves the sketch from its stored geometry and diagnoses it.
    fn solve(&self, sketch: &SketchParams, values: &DimensionValues) -> Result<SolveResult, SketchError>;
    /// Solves and diagnoses once, then prepares fast repeated solves that pull `target` toward a cursor.
    fn begin_drag(&self, sketch: &SketchParams, values: &DimensionValues, target: &DragTarget) -> Result<Self::Drag, SketchError>;
}

/// An interactive drag. Owned by the caller's session; holds no global state.
pub trait DragSession: Send {
    /// The result of the full solve performed when the drag began.
    fn initial(&self) -> &SolveResult;
    /// Solves one frame with the target weakly pinned to `cursor` (sketch coordinates).
    fn update(&mut self, cursor: [f64; 2]) -> Result<SolveResult, SketchError>;
}

/// The native Rust solver of ADR 0004. Stateless; `Send + Sync`.
#[derive(Clone, Copy, Debug, Default)]
pub struct NativeSolver;

impl Solver for NativeSolver {
    type Drag = NativeDragSession;
}

/// Drag state of `NativeSolver`: the prepared system and the previous frame's geometry.
pub struct NativeDragSession { /* private */ }

/// What the user drags.
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum DragTarget {
    /// A point, moved to the cursor.
    Point { point: PointRef },
    /// A whole entity grabbed at `grab` (sketch coordinates at drag start).
    Entity { entity: Id, grab: [f64; 2] },
}

/// Outcome of a solve or a drag frame.
pub struct SolveResult {
    /// Constraint state of the whole sketch.
    pub status: SketchStatus,
    /// True when some component did not reach `SOLVER_TOLERANCE`; those components keep their input geometry.
    pub failed: bool,
    /// Solved entities: same order, ids and construction flags as the input.
    pub entities: Vec<SketchEntity>,
    /// Remaining degrees of freedom.
    pub dof: u32,
    /// Constraints that only repeat what earlier constraints determine, in document order.
    pub redundant: Vec<Id>,
    /// Constraints that take part in an unsatisfiable combination, in document order.
    pub conflicting: Vec<Id>,
    /// Constraint state of every entity, keyed by entity id.
    pub entity_states: std::collections::BTreeMap<Id, EntityState>,
    /// Measured value of every dimensional constraint (driving and reference), mm or rad.
    pub measured: std::collections::BTreeMap<Id, f64>,
}

impl SolveResult {
    /// User-facing issues in display order: conflicts, then redundancies, then non-convergence.
    pub fn issues(&self, sketch: &SketchParams) -> Vec<SolveIssue>;
}

/// Constraint state of a sketch.
#[serde(rename_all = "snake_case")]
pub enum SketchStatus { UnderConstrained, FullyConstrained, Redundant, Conflicting }

/// Constraint state of one entity, used for coloring.
#[serde(rename_all = "snake_case")]
pub enum EntityState { UnderConstrained, FullyConstrained, Conflicting }

/// A user-facing solver finding. `render` gives the message of section 4.2 and `Display` the detail of section 4.4.
pub enum SolveIssue {
    /// These constraints cannot all hold.
    Conflicting { constraints: Vec<Id> },
    /// This constraint repeats what others already determine.
    Redundant { constraint: Id, type_name: &'static str, dimension: bool },
    /// Some component did not converge and no conflict explains it.
    NotConverged,
}
```

JSON examples:

```json
{"kind": "point", "point": "e-1.start"}
{"kind": "entity", "entity": "e-2", "grab": [5, 0]}
```

```json
{
  "status": "fully_constrained",
  "failed": false,
  "entities": [
    {"id": "e-1", "type": "line", "start": [0, 0], "end": [80, 0]}
  ],
  "dof": 0,
  "redundant": [],
  "conflicting": [],
  "entity_states": {"e-1": "fully_constrained"},
  "measured": {"c-10": 80}
}
```

(The `entities` array of a real result holds every entity of the sketch.) All `SolveResult` fields are always present in JSON, including empty lists and maps; `SketchStatus` values are `under_constrained`, `fully_constrained`, `redundant`, `conflicting`; `EntityState` values are `under_constrained`, `fully_constrained`, `conflicting`.

### 2.7 Profiles

```rust
/// Builds the profile of a sketch from solved entities (section 3.13).
pub fn build_profile(entities: &[SketchEntity]) -> Profile;

/// Closed regions and check findings of a sketch.
pub struct Profile {
    /// Closed regions, sorted as in section 3.13.7.
    pub regions: Vec<Region>,
    /// Profile check findings, sorted as in section 3.13.7.
    pub findings: Vec<ProfileFinding>,
}

/// A bounded face of the arrangement: an outer loop minus hole loops.
pub struct Region {
    /// Stable key built from the boundary entity ids.
    pub key: RegionKey,
    /// Outer boundary, counterclockwise.
    pub outer: ProfileLoop,
    /// Hole boundaries, each clockwise, sorted by their key text.
    pub holes: Vec<ProfileLoop>,
    /// Enclosed area in mm^2, holes subtracted; always positive.
    pub area: f64,
    /// Area centroid in sketch coordinates.
    pub centroid: [f64; 2],
}

impl Region {
    /// The fingerprint of this region (area and centroid).
    pub fn fingerprint(&self) -> RegionFingerprint;
    /// The outer loop's entries in traversal order (section 3.13.8).
    pub fn outline(&self) -> RegionLoop;
    /// A stored reference to this region: its key, its fingerprint and its outline.
    pub fn reference(&self) -> RegionRef;
}

/// A closed chain of edges with the region on its left.
pub struct ProfileLoop {
    /// Edges in traversal order; each edge ends exactly (bitwise) where the next one starts.
    pub edges: Vec<ProfileEdge>,
}

impl ProfileLoop {
    /// Signed enclosed area: positive for counterclockwise loops.
    pub fn signed_area(&self) -> f64;
}

/// One piece of a sketch curve, oriented in loop traversal direction.
pub struct ProfileEdge {
    /// The sketch entity this piece comes from.
    pub entity: Id,
    /// True when traversal runs against the entity's own direction.
    pub reversed: bool,
    /// Exact geometry in traversal direction.
    pub curve: ProfileCurve,
}

/// Exact 2D curve geometry for kernel profiles.
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum ProfileCurve {
    /// A segment from `start` to `end`.
    Line { start: [f64; 2], end: [f64; 2] },
    /// An arc of the circle (center, radius) from `start` to `end`, counterclockwise when `ccw`.
    Arc { center: [f64; 2], radius: f64, start: [f64; 2], end: [f64; 2], ccw: bool },
    /// A full circle, traversed counterclockwise when `ccw`.
    Circle { center: [f64; 2], radius: f64, ccw: bool },
    // Since M2 item 14 (section 3.20.10, ADR 0079), in this order:
    /// A full ellipse (section 3.20.1), traversed with increasing eccentric angle (counterclockwise) when `ccw`.
    Ellipse { center: [f64; 2], major: [f64; 2], minor_radius: f64, ccw: bool },
    /// The arc of that ellipse from `start` to `end`, with increasing eccentric angle when `ccw`.
    EllipticalArc { center: [f64; 2], major: [f64; 2], minor_radius: f64, start: [f64; 2], end: [f64; 2], ccw: bool },
    /// The arc of the parabola (`vertex`, `focus`) from `start` to `end`.
    Parabola { vertex: [f64; 2], focus: [f64; 2], start: [f64; 2], end: [f64; 2] },
    /// The arc of the branch of the hyperbola (`center`, `major`, `minor_radius`) that opens along `major`, from
    /// `start` to `end`.
    Hyperbola { center: [f64; 2], major: [f64; 2], minor_radius: f64, start: [f64; 2], end: [f64; 2] },
    /// A B-spline (a `bspline` or a `fixed_spline`, or the B-spline form of a `conic` or a `fit_spline`), or a piece
    /// of one, from `start` to `end`.
    Bspline {
        /// The degree, 1 to `MAX_SPLINE_DEGREE`.
        degree: u32,
        /// The control points, in the curve's own order.
        poles: Vec<[f64; 2]>,
        /// One weight per pole. `None` stands for every weight 1. A conic's form always carries its three
        /// weights `[1, rho / (1 - rho), 1]`, all 1 when `rho` is 0.5; a `bspline` or `fixed_spline` carries its
        /// stored `weights` as they are, all 1 or not; a fit spline's form has `None`.
        weights: Option<Vec<f64>>,
        /// The knots in the form of section 3.20.5, one value per knot with its repeats.
        knots: Vec<f64>,
        /// True for a periodic B-spline.
        periodic: bool,
        /// The piece's parameter interval `[low, high]` with `low < high`; `None` for the whole curve. On a periodic
        /// curve `high - low` is less than a period, and `high` may pass the last knot (section 3.13.2).
        range: Option<[f64; 2]>,
        /// Where traversal starts: an arrangement vertex (section 3.13.2), a chain's junction or end (section 3.18.2),
        /// or for a closed edge the curve's point at its first knot.
        start: [f64; 2],
        /// Where traversal ends, likewise; equal to `start` for a closed edge.
        end: [f64; 2],
        /// True when traversal runs with increasing parameter.
        forward: bool,
    },
}

/// A profile check finding. `render` gives the message of section 4.3 and `Display` the detail of section 4.4.
#[serde(tag = "type", rename_all = "snake_case")]
pub enum ProfileFinding {
    /// A curve end that touches no other non-construction curve. With `connect`, the finding stands for two open ends
    /// that one coincident constraint would join (section 3.13.3); `connect` is omitted from JSON when `None`.
    OpenEndpoint { entity: Id, point: [f64; 2], connect: Option<Connection> },
    /// Two curves share a stretch of positive length.
    Overlap { entities: [Id; 2], start: [f64; 2], end: [f64; 2] },
    /// Two curves of one connected chain cross at a point inside both; since M2 item 14 also a B-spline kind that
    /// crosses itself, named twice.
    SelfIntersection { entities: [Id; 2], point: [f64; 2] },
    /// A curve too short to use; it is ignored.
    ZeroLength { entity: Id },
}

/// Two open curve ends within `CONNECT_DISTANCE` of each other.
pub struct Connection {
    /// The open end the finding names.
    pub first: PointRef,
    /// The open end it would be joined to.
    pub second: PointRef,
    /// Distance between the two ends in mm.
    pub gap: f64,
}

/// Canonical region key, written like "e-1,e-2,~e-5;~e-9" (section 3.13.5).
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct RegionKey { /* private: outer and hole entries */ }

impl RegionKey {
    /// Builds a canonical key: sorts and deduplicates each loop's entries and sorts the holes.
    pub fn new(outer: Vec<KeyEdge>, holes: Vec<Vec<KeyEdge>>) -> RegionKey;
    /// Entries of the outer loop, sorted.
    pub fn outer(&self) -> &[KeyEdge];
    /// Entries of each hole loop, holes sorted by text.
    pub fn holes(&self) -> &[Vec<KeyEdge>];
}
impl std::str::FromStr for RegionKey { type Err = SketchError; }
impl std::fmt::Display for RegionKey {}

/// One entry of a region key.
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct KeyEdge {
    /// Boundary entity.
    pub entity: Id,
    /// True when the boundary runs against the entity's direction; written with a "~" prefix.
    pub reversed: bool,
}

/// Area and centroid of a region, written "c=<x>,<y>|a=<area>".
pub struct RegionFingerprint {
    /// Area in mm^2.
    pub area: f64,
    /// Centroid in sketch coordinates.
    pub centroid: [f64; 2],
}
impl std::str::FromStr for RegionFingerprint { type Err = SketchError; }
impl std::fmt::Display for RegionFingerprint {}

/// A stored reference to a region of a sketch.
pub struct RegionRef {
    /// The region's key.
    pub key: RegionKey,
    /// The region's fingerprint when the reference was made.
    pub fp: RegionFingerprint,
    /// The region's outer loop in traversal order when the reference was made (section 3.13.8); `None` in references
    /// written before file format version 2. Omitted from JSON when `None`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub outline: Option<RegionLoop>,
}

/// An outer loop as a cyclic sequence of key entries in traversal order, written like "e-1,e-2,~e-5,e-3" (section 3.13.8).
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct RegionLoop { /* private: entries */ }

impl RegionLoop {
    /// Builds a canonical loop (section 3.13.8); fails with `InvalidRegionKey { text: "" }` when `entries` is empty.
    pub fn new(entries: Vec<KeyEdge>) -> Result<RegionLoop, SketchError>;
    /// The entries in traversal order, starting where the canonical text starts.
    pub fn entries(&self) -> &[KeyEdge];
}
impl std::str::FromStr for RegionLoop { type Err = SketchError; }
impl std::fmt::Display for RegionLoop {}

/// Finds the regions a stored reference means today (section 3.14). `entities` are the ids of every entity of the
/// sketch, construction entities included; their order does not matter.
pub fn match_region(regions: &[Region], entities: &[Id], reference: &RegionRef) -> RegionMatch;

/// Result of region matching.
pub enum RegionMatch {
    /// One or more regions matched; indices into the `regions` slice, ascending.
    Resolved { indices: Vec<usize>, method: MatchMethod, successions: Vec<Succession> },
    /// Several separate sets of regions fit; each candidate is one set with indices ascending, candidates ordered by their first index.
    Ambiguous { candidates: Vec<Vec<usize>> },
    /// No region matches.
    Missing { loss: RegionLoss },
}

/// How regions were matched.
#[serde(rename_all = "snake_case")]
pub enum MatchMethod {
    /// The stored key, unchanged.
    Key,
    /// One region that keeps stored boundary entities on the same side.
    Boundary,
    /// Every piece of a region that new geometry split, connected through that geometry, within the stored boundary.
    Coverage,
    /// Every piece of a region that new geometry split, connected through that geometry, whose union now reaches
    /// beyond the stored boundary; features report it as a warning.
    Grown,
    /// The stored size and place, because no stored boundary entity is left; features report it as a guess.
    Fingerprint,
}

/// A boundary entity of the stored region whose place other entities now carry (section 3.14).
pub struct Succession {
    /// The stored entity.
    pub entity: Id,
    /// The entities that carry its place now: the new entities for a replacement, the entity itself and then the new
    /// ones for an extension, in the order of section 3.14.
    pub now: Vec<Id>,
}

/// Why no region matched.
pub enum RegionLoss {
    /// These entities of the stored outer boundary are no longer in the sketch, sorted by id.
    Deleted { entities: Vec<Id> },
    /// No entity of the stored outer boundary is in the sketch, and no region has the stored size and place: the outline was drawn again.
    Redrawn,
    /// Every entity of the stored outer boundary is still in the sketch, but no closed region lies on its inner side: the outline is open.
    Open,
}
```

`RegionKey`, `RegionLoop` and `RegionFingerprint` serialize as their text forms. `RegionMatch` and `RegionLoss` (each with `#[serde(tag = "kind", rename_all = "snake_case")]`), `MatchMethod` and `Succession` are never stored, and neither a document nor the protocol carries them (features turn them into warnings and repairs, which the engine projects into protocol types, engine.md section 3.4); they derive the serde traits so that tests and reports can write them as JSON, with every field always present:

```json
{"kind": "resolved", "indices": [0], "method": "boundary", "successions": [{"entity": "e-2", "now": ["e-9"]}]}
{"kind": "resolved", "indices": [0, 1], "method": "coverage", "successions": []}
{"kind": "resolved", "indices": [0, 1], "method": "grown", "successions": []}
{"kind": "ambiguous", "candidates": [[0], [1]]}
{"kind": "missing", "loss": {"kind": "deleted", "entities": ["e-2"]}}
{"kind": "missing", "loss": {"kind": "redrawn"}}
```

`ValueKind` serializes as `"length"` or `"angle"`, and since item 15 `"scalar"`, and `EntityKind` as `"point"`, `"line"`, `"circle"` or `"arc"`.

JSON examples. A region reference as `Region::reference()` writes it, then one written before file format version 2:

```json
{"key": "e-1,e-2,e-3,e-4;~e-5", "fp": "c=40,25|a=3921.460184", "outline": "e-1,e-2,e-3,e-4"}
{"key": "e-1,e-2,e-3,e-4;~e-5", "fp": "c=40,25|a=3921.460184"}
```

Profile findings, the first standing for two open ends 0.3 mm apart:

```json
{"type": "open_endpoint", "entity": "e-4", "point": [0, 0.3], "connect": {"first": "e-4.end", "second": "e-1.start", "gap": 0.3}}
{"type": "open_endpoint", "entity": "e-3", "point": [80, 50]}
{"type": "overlap", "entities": ["e-1", "e-5"], "start": [20, 0], "end": [60, 0]}
{"type": "self_intersection", "entities": ["e-1", "e-3"], "point": [5, 5]}
{"type": "zero_length", "entity": "e-7"}
```

```json
{"kind": "line", "start": [0, 0], "end": [80, 0]}
{"kind": "arc", "center": [20, 0], "radius": 5, "start": [20, -5], "end": [20, 5], "ccw": true}
{"kind": "circle", "center": [40, 25], "radius": 5, "ccw": false}
```

Since M2 item 14 ([ADR 0079](../adr/0079-conic-and-spline-pieces-intersections-areas-and-lengths.md)), the variants that section 3.20.10 adds, as tests write them. `ProfileCurve` is never stored and the protocol does not carry it. These JSON forms serve tests only. Every field is always written, `weights` and `range` as `null` when `None`:

```json
{"kind": "ellipse", "center": [40, 25], "major": [20, 0], "minor_radius": 10, "ccw": true}
{"kind": "elliptical_arc", "center": [0, 0], "major": [20, 0], "minor_radius": 10, "start": [20, 0], "end": [0, 10], "ccw": true}
{"kind": "parabola", "vertex": [0, 0], "focus": [0, 5], "start": [10, 5], "end": [-10, 5]}
{"kind": "hyperbola", "center": [0, 0], "major": [10, 0], "minor_radius": 5, "start": [15.430806348152437, -5.8760059682190064], "end": [15.430806348152437, 5.8760059682190064]}
{"kind": "bspline", "degree": 3, "poles": [[0, 0], [10, 20], [30, 20], [40, 0]], "weights": null, "knots": [0, 0, 0, 0, 1, 1, 1, 1], "periodic": false, "range": null, "start": [0, 0], "end": [40, 0], "forward": true}
{"kind": "bspline", "degree": 2, "poles": [[0, 0], [20, 20], [40, 0]], "weights": [1, 1, 1], "knots": [0, 0, 0, 1, 1, 1], "periodic": false, "range": [0, 0.5], "start": [20, 10], "end": [0, 0], "forward": false}
```

The last is the left half of the conic `E-14` of section 2.12 (rho 0.5), traversed from its shoulder back to its start.

A `Profile` for the plate sketch of section 2.9 (the first region's outer loop shortened to its first edge):

```json
{
  "regions": [
    {
      "key": "e-1,e-2,e-3,e-4;~e-5",
      "outer": {"edges": [
        {"entity": "e-1", "reversed": false, "curve": {"kind": "line", "start": [0, 0], "end": [80, 0]}}
      ]},
      "holes": [
        {"edges": [{"entity": "e-5", "reversed": true, "curve": {"kind": "circle", "center": [40, 25], "radius": 5, "ccw": false}}]}
      ],
      "area": 3921.460183660255,
      "centroid": [40, 25]
    },
    {
      "key": "e-5",
      "outer": {"edges": [{"entity": "e-5", "reversed": false, "curve": {"kind": "circle", "center": [40, 25], "radius": 5, "ccw": true}}]},
      "holes": [],
      "area": 78.53981633974483,
      "centroid": [40, 25]
    }
  ],
  "findings": []
}
```

All `Profile`, `Region`, `ProfileLoop` and `ProfileEdge` fields are always present in JSON; of the findings' fields, only `connect` is omitted when absent.

### 2.8 Errors

```rust
/// Every error of this crate. `render` gives the message of section 4.1 and `Display` the detail of section 4.4.
#[derive(Clone, Debug, PartialEq, thiserror::Error)]
pub enum SketchError {
    InvalidPointRef { text: String },
    DuplicateId { id: Id },
    ReservedId { id: Id },
    InvalidPlacement { reason: PlacementProblem },
    NonFiniteGeometry { entity: Id },
    NegativeRadius { entity: Id, kind: EntityKind, radius: f64 },
    UnknownEntity { constraint: Id, entity: Id },
    ReservedMisuse { constraint: Id, type_name: &'static str, reference: String },
    InvalidPointRole { constraint: Id, point: PointRef, kind: EntityKind },
    WrongEntityKind { constraint: Id, type_name: &'static str, entity: Id, found: EntityKind, expected: &'static str },
    SameEntity { constraint: Id, type_name: &'static str, entity: Id },
    SamePoint { constraint: Id, type_name: &'static str, point: PointRef },
    PointOnOwnEntity { constraint: Id, type_name: &'static str, point: PointRef, entity: Id },
    MissingValue { constraint: Id, type_name: &'static str },
    NonFiniteValue { constraint: Id, type_name: &'static str },
    ValueNotPositive { constraint: Id, type_name: &'static str, value: f64, points: bool },
    ValueNegative { constraint: Id, type_name: &'static str, value: f64 },
    UnknownDragTarget { target: String },
    NonFiniteCursor,
    InvalidRegionKey { text: String },
    InvalidFingerprint { text: String },
    InvalidChainKey { text: String },
    InvalidChainFingerprint { text: String },
}

/// Why a placement is invalid.
pub enum PlacementProblem { NonFinite, NormalNotUnit, XAxisNotUnit, NotPerpendicular, ZeroNormal }

/// What a message needs to name entities and constraints the way the user sees them (section 4).
#[derive(Clone, Copy)]
pub struct MessageContext<'a> {
    /// The sketch's label, for example "Sketch 1" (features.md section 3.12).
    pub label: &'a str,
    /// The sketch as stored.
    pub sketch: &'a SketchParams,
    /// The solved entities (`SolveResult::entities`) when a solve ran; entities are described from them when they
    /// have the entity, otherwise from `sketch`.
    pub solved: Option<&'a [SketchEntity]>,
    /// Driving dimension values in internal units, as passed to `solve`; empty when they are not known.
    pub values: &'a DimensionValues,
    /// Measured dimension values (`SolveResult::measured`) when a solve ran; titles of reference dimensions use them.
    pub measured: Option<&'a std::collections::BTreeMap<Id, f64>>,
    /// Document units: coordinates and lengths are written in them.
    pub units: partsmith_model::Units,
}

impl MessageContext<'_> {
    /// The words for an entity or a reserved reference (section 4), or `None` when the sketch has no such entity.
    pub fn entity(&self, id: &Id) -> Option<String>;
    /// The title of a constraint (section 4), or `None` when the sketch has no constraint with this id.
    pub fn title(&self, constraint: &Id) -> Option<String>;
}

impl SketchError {
    /// The message (section 4.1).
    pub fn render(&self, context: &MessageContext<'_>) -> String;
    /// One-click fixes in the order hosts offer them (section 4.1).
    pub fn fixes(&self) -> Vec<SketchFix>;
}

impl SolveIssue {
    /// The message (section 4.2).
    pub fn render(&self, context: &MessageContext<'_>) -> String;
    /// One-click fixes in the order hosts offer them (section 4.2); `sketch` must be the sketch that was solved.
    pub fn fixes(&self, sketch: &SketchParams) -> Vec<SketchFix>;
}

impl ProfileFinding {
    /// The message (section 4.3).
    pub fn render(&self, context: &MessageContext<'_>) -> String;
    /// One-click fixes (section 4.3).
    pub fn fixes(&self) -> Vec<SketchFix>;
}

impl ChainLoss {
    /// The reason clause that a feature message puts after "because" (section 4.5).
    pub fn render(&self, context: &MessageContext<'_>) -> String;
    /// One-click fixes (section 4.5).
    pub fn fixes(&self) -> Vec<SketchFix>;
    /// The entity a host shows for this loss, when it names one (section 4.5).
    pub fn entity(&self) -> Option<&Id>;
}

/// A one-click fix for a sketch message. Features turn it into a feature `Fix` (features.md section 2.8), and the
/// engine labels it (engine.md section 3.22). Not serialized.
#[derive(Clone, Debug, PartialEq)]
pub enum SketchFix {
    /// Delete this constraint.
    DeleteConstraint { constraint: Id },
    /// Make this driving dimension a reference dimension.
    MakeReference { constraint: Id },
    /// Add a coincident constraint joining these two points.
    ConnectEnds { first: PointRef, second: PointRef },
}
```

`ValueNotPositive::points` is true for a point-to-point `distance`, which adds a hint to the message. `ReservedMisuse::reference` is the reference text as written, for example `origin.center` or `x_axis`. `ValueNegative::type_name` is `distance`, and since M2 item 15 also `circle_distance` (section 3.22.2). M1 wrote `ValueNegative { constraint, value }`, when only `distance` could raise it. Its message is unchanged, and its detail gains `type_name` (section 4.4).

Since M2 item 15 ([ADR W2-2A-1](../adr/W2-2A-1-constraint-records-of-the-remaining-sketch-constraints.md), [ADR W2-2A-2](../adr/W2-2A-2-knot-points-and-pole-weights.md)), three variants follow `InvalidToolInput` (section 2.13), in this order:

```rust
pub enum SketchError {
    /// A `smooth` whose curves do not meet at an end of each (section 3.22.1).
    NoJunction { constraint: Id },
    /// A `knot_point` whose `knot` is not a knot value of its curve (section 3.22.1).
    UnknownKnot { constraint: Id, curve: Id, knot: f64 },
    /// A `weight` whose `pole` is not a pole of its curve (section 3.22.1).
    NotAPole { constraint: Id, pole: Id, curve: Id },
}
```

### 2.9 Full example

A fully constrained 80 x 50 plate with a 10 mm hole, as a feature record in a `.ptsm` file (parameters `width = 80 mm` and `hole_d = 10 mm` are defined elsewhere in the document):

```json
{
  "id": "f-sk1",
  "type": "sketch",
  "name": "Plate",
  "plane": {"kind": "origin", "plane": "XY"},
  "entities": [
    {"id": "e-1", "type": "line", "start": [0, 0], "end": [80, 0]},
    {"id": "e-2", "type": "line", "start": [80, 0], "end": [80, 50]},
    {"id": "e-3", "type": "line", "start": [80, 50], "end": [0, 50]},
    {"id": "e-4", "type": "line", "start": [0, 50], "end": [0, 0]},
    {"id": "e-5", "type": "circle", "center": [40, 25], "radius": 5},
    {"id": "e-6", "type": "line", "start": [40, 0], "end": [40, 50], "construction": true}
  ],
  "constraints": [
    {"id": "c-1", "type": "coincident", "points": ["e-1.end", "e-2.start"]},
    {"id": "c-2", "type": "coincident", "points": ["e-2.end", "e-3.start"]},
    {"id": "c-3", "type": "coincident", "points": ["e-3.end", "e-4.start"]},
    {"id": "c-4", "type": "coincident", "points": ["e-4.end", "e-1.start"]},
    {"id": "c-5", "type": "horizontal", "line": "e-1"},
    {"id": "c-6", "type": "horizontal", "line": "e-3"},
    {"id": "c-7", "type": "vertical", "line": "e-2"},
    {"id": "c-8", "type": "vertical", "line": "e-4"},
    {"id": "c-9", "type": "fix", "target": "e-1.start"},
    {"id": "c-10", "type": "distance", "line": "e-1", "expr": "width"},
    {"id": "c-11", "type": "distance", "line": "e-2", "expr": "50 mm"},
    {"id": "c-12", "type": "midpoint", "point": "e-6.start", "line": "e-1"},
    {"id": "c-13", "type": "midpoint", "point": "e-6.end", "line": "e-3"},
    {"id": "c-14", "type": "point_on_object", "point": "e-5.center", "curve": "e-6"},
    {"id": "c-15", "type": "vertical_distance", "points": ["e-1.start", "e-5.center"], "expr": "25 mm"},
    {"id": "c-16", "type": "diameter", "curve": "e-5", "expr": "hole_d"}
  ]
}
```

Solving it with values `{c-10: 80, c-11: 50, c-15: 25, c-16: 10}` returns the same geometry bitwise, `status: fully_constrained`, `dof: 0`, and `measured` `{c-10: 80, c-11: 50, c-15: 25, c-16: 10}`. Its profile has the two regions shown in section 2.7.

### 2.10 Chains (M2)

```rust
/// An ordered chain of sketch curves, written like "e-1,~e-2,e-3" (section 3.18.1).
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct ChainKey { /* private: entries in chain order */ }

impl ChainKey {
    /// A key from entries in chain order; fails with `InvalidChainKey` when `entries` is empty or names an entity twice.
    pub fn new(entries: Vec<KeyEdge>) -> Result<ChainKey, SketchError>;
    /// The entries in chain order.
    pub fn entries(&self) -> &[KeyEdge];
    /// The same curves run the other way: the entries in reverse order, each with its `reversed` flag flipped.
    pub fn reversed(&self) -> ChainKey;
}
impl std::str::FromStr for ChainKey { type Err = SketchError; }
impl std::fmt::Display for ChainKey {}

/// Start, end and length of a chain, written "s=<u>,<v>|e=<u>,<v>|l=<length>" (section 3.18.5).
pub struct ChainFingerprint {
    /// The start in sketch coordinates.
    pub start: [f64; 2],
    /// The end in sketch coordinates; the start for a closed chain.
    pub end: [f64; 2],
    /// The length in mm.
    pub length: f64,
}
impl std::str::FromStr for ChainFingerprint { type Err = SketchError; }
impl std::fmt::Display for ChainFingerprint {}

/// A stored reference to a chain of a sketch (section 3.18.5).
#[serde(deny_unknown_fields)]
pub struct ChainRef {
    /// The chain's key.
    pub key: ChainKey,
    /// The chain's fingerprint when the reference was made.
    pub fp: ChainFingerprint,
    /// True when the chain was closed when the reference was made. Omitted from JSON when false.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub closed: bool,
}

/// A chain built from solved entities (section 3.18.2).
pub struct Chain {
    /// The key it was built from.
    pub key: ChainKey,
    /// One edge per entry, in chain order, each oriented along the chain. Each edge ends exactly (bitwise) where
    /// the next one starts, and the last edge of a closed chain ends where the first starts.
    pub edges: Vec<ProfileEdge>,
    /// True when the chain ends where it starts.
    pub closed: bool,
    /// Where consecutive edges meet, in chain order. A closed chain ends with the junction of its last and first
    /// edges; a chain of one circle has none.
    pub junctions: Vec<Junction>,
    /// The sum of the lengths of its entities in mm.
    pub length: f64,
}

impl Chain {
    /// The start of the first edge; for a chain whose one edge is a circle, the point that section 3.18.2 gives.
    pub fn start(&self) -> [f64; 2];
    /// The end of the last edge; equal to `start()` for a closed chain.
    pub fn end(&self) -> [f64; 2];
    /// The unit tangent at the start, along the chain.
    pub fn start_tangent(&self) -> [f64; 2];
    /// The unit tangent at the end, along the chain.
    pub fn end_tangent(&self) -> [f64; 2];
    /// True when every junction is tangent.
    pub fn is_smooth(&self) -> bool;
    /// The fingerprint of this chain.
    pub fn fingerprint(&self) -> ChainFingerprint;
    /// A stored reference to this chain: its key, its fingerprint and whether it is closed.
    pub fn reference(&self) -> ChainRef;
}

/// Where two consecutive edges of a chain meet (section 3.18.2).
pub struct Junction {
    /// The shared point: the start of the edge that leaves it.
    pub point: [f64; 2],
    /// The signed angle in radians from the arriving edge's tangent to the leaving edge's, in (-pi, pi],
    /// counterclockwise positive.
    pub turn: f64,
}

impl Junction {
    /// True when `abs(turn) <= partsmith_model::ANGULAR_TOLERANCE`: the chain is smooth here.
    pub fn is_tangent(&self) -> bool;
}

/// Builds the chain a key names from solved entities, or says why it cannot (section 3.18.2). The order of
/// `entities` does not matter.
pub fn build_chain(entities: &[SketchEntity], key: &ChainKey) -> Result<Chain, ChainLoss>;

/// Finds the chain a stored reference means today (section 3.18.3).
pub fn match_chain(entities: &[SketchEntity], reference: &ChainRef) -> ChainMatch;

/// The chain a pick of `seed` stands for (section 3.18.4); None when `seed` is not a non-construction curve of
/// `entities` with a length (since item 14 of any kind but text).
pub fn chain_through(entities: &[SketchEntity], seed: &Id) -> Option<ChainKey>;

/// Result of chain matching.
#[non_exhaustive]
pub enum ChainMatch {
    /// The stored chain, built from today's entities. `successions` is always empty until M2 item 25 (section 3.18.3).
    Resolved { chain: Chain, successions: Vec<Succession> },
    /// The stored chain cannot be built.
    Missing { loss: ChainLoss },
}

/// Why a chain cannot be built or matched (sections 3.18.2 and 3.18.3). `render` gives the reason clause of section
/// 4.5 and `Display` the detail of section 4.4.
#[non_exhaustive]
pub enum ChainLoss {
    /// These entities of the key are not in the sketch, sorted by id; `all` is true when no entity of the key is.
    Deleted { entities: Vec<Id>, all: bool },
    /// This entity cannot be an entry here: a point or a text, or a closed curve (a circle, an ellipse or a periodic
    /// spline) in a chain of more than one entry.
    NotCurve { entity: Id, kind: EntityKind },
    /// This entity is construction geometry.
    Construction { entity: Id },
    /// This entity has no length (section 3.13.1).
    ZeroLength { entity: Id },
    /// One entry ends farther than `PROFILE_TOLERANCE` from where the next one starts: `end` and `start` are those
    /// points as point references, `gap` their distance in mm.
    Disconnected { end: PointRef, start: PointRef, gap: f64 },
    /// At this junction the second entity turns back along the first, in chain order.
    TurnsBack { entities: [Id; 2], point: [f64; 2] },
    /// These two entries, in chain order, meet away from the junctions they share; since item 14 one spline entry
    /// that crosses itself names its entity twice.
    Crosses { entities: [Id; 2], point: [f64; 2] },
}
```

`ChainKey` and `ChainFingerprint` serialize as their text forms. `ChainRef` serializes as `{"key": ..., "fp": ...}`, with `"closed": true` after them for a closed chain. `Chain`, `Junction`, `ChainMatch` and `ChainLoss` (the last two with `#[serde(tag = "kind", rename_all = "snake_case")]`) derive the serde traits, with every field always present. `Chain` also writes the tangents of `start_tangent()` and `end_tangent()` as `start_tangent` and `end_tangent` ([ADR 0059](../adr/0059-curve-chains-and-the-region-union-in-the-sketch-crate.md) choice 16). The `kind` field of `NotCurve` is written `entity_kind` (`#[serde(rename = "entity_kind")]`), because `kind` is the tag of `ChainLoss`. Neither a document nor the protocol carries them: tests and reports write them as JSON, as they write `RegionMatch`. JSON examples:

```json
{"key": "e-1,e-2,e-3", "fp": "s=0,0|e=50,40|l=85.707963"}
{"key": "e-1,e-2,e-3,e-4", "fp": "s=0,0|e=0,0|l=260", "closed": true}
{"point": [40, 0], "turn": 1.5707963267948966}
{"kind": "missing", "loss": {"kind": "deleted", "entities": ["e-9"], "all": false}}
{"kind": "missing", "loss": {"kind": "turns_back", "entities": ["e-1", "e-2"], "point": [40, 0]}}
{"kind": "missing", "loss": {"kind": "not_curve", "entity": "e-4", "entity_kind": "point"}}
```

### 2.11 Region union (M2)

```rust
/// The union of regions of one profile (section 3.19): one part per group of regions joined by shared boundary
/// pieces, each with its outer loop and its holes.
pub fn union_regions(regions: &[&Region]) -> Result<Vec<UnionPart>, UnionError>;

/// One connected part of a region union.
#[derive(Clone, Debug, PartialEq)]
pub struct UnionPart {
    /// The outer boundary, counterclockwise.
    pub outer: ProfileLoop,
    /// The hole boundaries, each clockwise, in the order they were traced.
    pub holes: Vec<ProfileLoop>,
}

/// The regions given to `union_regions` are not faces of one arrangement. It is never a message: its `Display` is
/// the detail `the selected profile regions do not form a planar arrangement`.
#[derive(Clone, Copy, Debug, PartialEq, Eq, thiserror::Error)]
pub struct UnionError;
```

`UnionPart` and `UnionError` are not serialized.

### 2.12 Entity records of format version 3 (M2)

These are contracts ([ADR 0066](../adr/0066-sketch-entities-of-format-version-3-operations-and-display-polylines.md)). No code of them lands in M2's wave 1. M2 item 14 (wave 2) builds the curve kinds, item 26 (wave 3) the links and item 27 (wave 3) the text. Section 3.20 gives each kind's meaning, its validation, its solver parameters and what is stored and what is derived. A build writes a record of this section only once the item that builds it has landed. From then on its shape and meaning are fixed until the M2 gate (file-format.md section 3.9, version 3 rule 2).

```rust
/// Geometry of an entity in sketch coordinates: the four kinds of section 2.3, then, since format version 3, the
/// variants below in this order. JSON field order is the declaration order.
pub enum Geometry {
    // Point, Line, Circle and Arc, as in section 2.3.
    /// A full ellipse; its direction is counterclockwise.
    Ellipse { center: [f64; 2], major: [f64; 2], minor_radius: f64 },
    /// An arc of an ellipse, counterclockwise from `start_angle` to `end_angle` (eccentric angles in radians).
    EllipticalArc { center: [f64; 2], major: [f64; 2], minor_radius: f64, start_angle: f64, end_angle: f64 },
    /// An arc of a parabola from `start_parameter` to `end_parameter` (mm along the tangent at the vertex).
    Parabola { vertex: [f64; 2], focus: [f64; 2], start_parameter: f64, end_parameter: f64 },
    /// An arc of one branch of a hyperbola from `start_parameter` to `end_parameter` (no unit).
    Hyperbola { center: [f64; 2], major: [f64; 2], minor_radius: f64, start_parameter: f64, end_parameter: f64 },
    /// A conic from `start` to `end` whose end tangents meet at `control`; `rho` in (0, 1) sets its shape.
    Conic { start: [f64; 2], control: [f64; 2], end: [f64; 2], rho: f64 },
    /// A B-spline whose control points are point entities of this sketch, named by id in order.
    Bspline {
        degree: u32,
        poles: Vec<Id>,
        /// One weight per pole; omitted from JSON when `None`. `None` means every weight is 1.
        #[serde(default, skip_serializing_if = "Option::is_none")]
        weights: Option<Vec<f64>>,
        knots: Vec<f64>,
        /// Omitted from JSON when false.
        #[serde(default, skip_serializing_if = "std::ops::Not::not")]
        periodic: bool,
    },
    /// A cubic spline through point entities of this sketch, named by id in order.
    FitSpline {
        points: Vec<Id>,
        /// Omitted from JSON when false.
        #[serde(default, skip_serializing_if = "std::ops::Not::not")]
        periodic: bool,
    },
    /// A B-spline with control points of its own, which the solver never moves.
    FixedSpline {
        degree: u32,
        poles: Vec<[f64; 2]>,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        weights: Option<Vec<f64>>,
        knots: Vec<f64>,
        #[serde(default, skip_serializing_if = "std::ops::Not::not")]
        periodic: bool,
    },
    /// One line of text set along a curve of this sketch.
    Text {
        /// The characters, as typed.
        text: String,
        /// An asset name or a built-in font name (section 3.20.6).
        font: String,
        /// The font's em size, a length expression the caller evaluates.
        size: Expr,
        /// The curve entity the text runs along.
        path: Id,
        /// Omitted from JSON when `Left`.
        #[serde(default, skip_serializing_if = "HorizontalAlignment::is_left")]
        horizontal_alignment: HorizontalAlignment,
        /// Omitted from JSON when `Baseline`.
        #[serde(default, skip_serializing_if = "VerticalAlignment::is_baseline")]
        vertical_alignment: VerticalAlignment,
    },
}

/// Since format version 3, a sketch entity also has `link`, after its geometry fields and before `construction`.
pub struct SketchEntity {
    pub id: Id,
    #[serde(flatten)]
    pub geometry: Geometry,
    /// What the entity follows (section 3.20.7); omitted from JSON when `None`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub link: Option<SketchLink>,
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub construction: bool,
}

/// The source a linked entity follows. A value enum nested in a record, tagged `kind`.
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum SketchLink {
    /// An edge of `body`, projected onto the sketch plane.
    Edge { body: Id, edge: partsmith_naming::Reference },
    /// A vertex of `body`, projected onto the sketch plane.
    Vertex { body: Id, vertex: partsmith_naming::Reference },
    /// A curve where the sketch plane cuts `face` of `body`.
    Section { body: Id, face: partsmith_naming::Reference },
    /// A curve of the outline of `body` seen along the sketch normal, made by `element`, an edge or a face of it.
    Silhouette { body: Id, element: partsmith_naming::Reference },
    /// The entity `entity` of the sketch feature `feature`, included as it is solved.
    Sketch { feature: Id, entity: Id },
}

/// Where a text sits along its path.
#[serde(rename_all = "snake_case")]
pub enum HorizontalAlignment {
    /// The text starts at the start of its path.
    #[default]
    Left,
    /// The middle of the text sits at the middle of its path, by length.
    Center,
    /// The text ends at the end of its path.
    Right,
}

/// Which line of the font sits on the path.
#[serde(rename_all = "snake_case")]
pub enum VerticalAlignment {
    /// The baseline.
    #[default]
    Baseline,
    /// The font's descender line.
    Bottom,
    /// The line midway between the descender and ascender lines.
    Center,
    /// The font's ascender line.
    Top,
}

/// The kind of an entity: the four of section 2.3, then, since format version 3, in the order of `Geometry`.
pub enum EntityKind {
    Point, Line, Circle, Arc, Ellipse, EllipticalArc, Parabola, Hyperbola, Conic, Bspline, FitSpline, FixedSpline, Text,
}

/// The highest B-spline degree, OCCT's `Geom_BSplineCurve::MaxDegree()`.
pub const MAX_SPLINE_DEGREE: u32 = 25;
/// Largest distance (mm) between a curve and a segment of its display polyline (section 3.20.9).
pub const DISPLAY_TOLERANCE: f64 = 0.01;
/// Largest turn (rad) of a curve's tangent along one segment of its display polyline, 2 * pi / 72 (section 3.20.9).
pub const DISPLAY_TURN: f64 = std::f64::consts::TAU / 72.0;
/// The name of the built-in font (section 3.20.6). M2 item 27 sets its value.
pub const DEFAULT_FONT: &str;

/// Since format version 3, these variants follow those of section 2.8, in this order. `render` gives the message of
/// section 4.1 and `Display` the detail of section 4.4.
pub enum SketchError {
    InvalidRho { entity: Id, rho: f64 },
    InvalidSpline { entity: Id, problem: SplineProblem },
    InvalidPoint { entity: Id, point: Id },
    InvalidFont { entity: Id },
    InvalidPath { entity: Id, path: Id },
    InvalidLink { entity: Id, kind: EntityKind },
    LinkedDragTarget { target: String },
}

/// Why a B-spline or fit spline record cannot be used (section 3.20.5), in the order the checks run.
pub enum SplineProblem { Degree, TooFewPoints, KnotCount, Knots, WeightCount, WeightNotPositive, RepeatedPoint }
```

JSON examples, one per kind, then one linked entity of each link kind:

```json
{"id": "e-10", "type": "ellipse", "center": [40, 25], "major": [20, 0], "minor_radius": 10}
{"id": "e-11", "type": "elliptical_arc", "center": [0, 0], "major": [20, 0], "minor_radius": 10, "start_angle": 0, "end_angle": 1.5707963267948966}
{"id": "e-12", "type": "parabola", "vertex": [0, 0], "focus": [0, 5], "start_parameter": -10, "end_parameter": 10}
{"id": "e-13", "type": "hyperbola", "center": [0, 0], "major": [10, 0], "minor_radius": 5, "start_parameter": -1, "end_parameter": 1}
{"id": "e-14", "type": "conic", "start": [0, 0], "control": [20, 20], "end": [40, 0], "rho": 0.5}
{"id": "e-20", "type": "bspline", "degree": 3, "poles": ["e-21", "e-22", "e-23", "e-24"], "knots": [0, 0, 0, 0, 1, 1, 1, 1]}
{"id": "e-25", "type": "bspline", "degree": 2, "poles": ["e-26", "e-27", "e-28"], "weights": [1, 2, 1], "knots": [0, 1, 2, 3], "periodic": true}
{"id": "e-30", "type": "fit_spline", "points": ["e-31", "e-32", "e-33"]}
{"id": "e-40", "type": "fixed_spline", "degree": 2, "poles": [[0, 0], [10, 10], [20, 0]], "weights": [1, 0.7071067811865476, 1], "knots": [0, 0, 0, 1, 1, 1]}
{"id": "e-50", "type": "text", "text": "LID", "font": "<DEFAULT_FONT>", "size": "6 mm", "path": "e-51", "horizontal_alignment": "center"}
{"id": "e-60", "type": "line", "start": [0, 0], "end": [40, 0], "link": {"kind": "edge", "body": "b-1", "edge": {"q": "edge(f-ext1/end-cap|f-ext1/lateral/e-1)", "fp": "line|n=1,0,0|c=20,0,10|l=40|adj=2,2"}}}
{"id": "e-61", "type": "point", "position": [0, 0], "link": {"kind": "vertex", "body": "b-1", "vertex": {"q": "vertex(f-ext1/end-cap|f-ext1/lateral/e-1|f-ext1/lateral/e-4)", "fp": "point|c=0,0,10"}}}
{"id": "e-62", "type": "circle", "center": [40, 25], "radius": 5, "link": {"kind": "section", "body": "b-1", "face": {"q": "f-cyl1/side", "fp": "cylinder|n=0,0,1|c=40,25,5|a=314.159265|r=5|adj=2,3"}}}
{"id": "e-63", "type": "line", "start": [0, -5], "end": [0, 5], "link": {"kind": "silhouette", "body": "b-2", "element": {"q": "f-cyl2/side", "fp": "cylinder|n=1,0,0|c=20,0,0|a=1256.637061|r=5|adj=2,3"}}, "construction": true}
{"id": "e-64", "type": "arc", "center": [20, 0], "radius": 5, "start_angle": 0, "end_angle": 3.141592653589793, "link": {"kind": "sketch", "feature": "f-sk1", "entity": "e-9"}}
```

`<DEFAULT_FONT>` stands for the value of `DEFAULT_FONT`, which item 27 fixes. The element names and fingerprints in the links are examples of naming.md's forms, not results of a real document. `HorizontalAlignment` serializes as `"left"`, `"center"` or `"right"`, `VerticalAlignment` as `"baseline"`, `"bottom"`, `"center"` or `"top"`, and the new values of `EntityKind` as `"ellipse"`, `"elliptical_arc"`, `"parabola"`, `"hyperbola"`, `"conic"`, `"bspline"`, `"fit_spline"`, `"fixed_spline"` and `"text"`. `SketchLink` is closed to unknown members like every nested record of section 3.3. Its `Reference` members are naming.md's (section 2.4), with `nb` and `merged` when the pick stored them.

### 2.13 Recipes and operations (M2)

These are contracts too ([ADR 0066](../adr/0066-sketch-entities-of-format-version-3-operations-and-display-polylines.md), the M2 plan's choices 4 and 5). Item 14 (wave 2) fills in the first recipes, item 24 (wave 3) the rest, item 25 (wave 3) the operations and item 26 (wave 3) Break link.

```rust
/// A drawing tool's input, in sketch coordinates. A value enum tagged `kind`. Item 24 defines the variants of M1's
/// tools (line, the two rectangles, circle, 3-point arc and point) and of its own; item 14 those of the conic and
/// spline tools; item 27 that of the text tool.
#[non_exhaustive]
pub enum SketchRecipe { /* variants by those items */ }

/// A modify tool's input. A value enum tagged `kind`. Item 25 defines the variants; item 26 adds `BreakLink`.
#[non_exhaustive]
pub enum SketchOperation { /* variants by those items */ }

/// What a recipe or an operation made of a sketch.
pub struct SketchChange {
    /// The sketch params after the change: the input with records added, removed or rewritten.
    pub params: SketchParams,
    /// Ids of the entities the change added, in params order.
    pub entities: Vec<Id>,
    /// Ids of the constraints the change added, in params order.
    pub constraints: Vec<Id>,
}

/// Runs a drawing tool on a sketch (section 3.21). `new_id` gives a fresh id of the kind asked for.
pub fn apply_recipe(sketch: &SketchParams, recipe: &SketchRecipe, new_id: &mut dyn FnMut(partsmith_model::IdKind) -> Id) -> Result<SketchChange, SketchError>;

/// Runs a modify tool on a sketch whose solved entities are `solved` (section 3.21).
pub fn apply_operation(sketch: &SketchParams, solved: &[SketchEntity], operation: &SketchOperation, new_id: &mut dyn FnMut(partsmith_model::IdKind) -> Id) -> Result<SketchChange, SketchError>;
```

`SketchChange` serializes as `{"params": ..., "entities": [...], "constraints": [...]}`, every member always present. The protocol carries it (protocol.md section 2.5, commands 39 to 41). Item 25's ADR, which amends ADR 0022, may add a member for the successions of a trim or a split.

Item 14 (wave 2) defines the variants of the conic and spline tools. With them, `apply_recipe`, `SketchChange`, protocol.md command 39 and the error code `sketch_operation_failed` land in wave 2 ([ADR 0080](../adr/0080-conic-and-spline-tools-reach-the-core-in-wave-2.md), which amends ADR 0066 decision 11). Item 24 (wave 3) adds the variants of M1's tools. Each variant is a value enum variant tagged `kind`, with its fields in declaration order. `construction` is omitted from JSON when false, and `periodic` too. Points are in sketch coordinates (mm). Section 3.21.1 gives what each one adds.

```rust
pub enum SketchRecipe {
    /// An ellipse from its center, the end of its major semi-axis, and a point at the distance of its minor radius
    /// from the major axis.
    Ellipse { center: [f64; 2], major_end: [f64; 2], minor_point: [f64; 2], construction: bool },
    /// An elliptical arc: an ellipse as above, then the points whose eccentric angles start and end the arc, which
    /// runs counterclockwise from `start` to `end`.
    EllipticalArc { center: [f64; 2], major_end: [f64; 2], minor_point: [f64; 2], start: [f64; 2], end: [f64; 2], construction: bool },
    /// An arc of a parabola from its vertex, its focus, and the points whose parameters start and end the arc.
    Parabola { vertex: [f64; 2], focus: [f64; 2], start: [f64; 2], end: [f64; 2], construction: bool },
    /// An arc of a hyperbola's branch from its center, the vertex of the branch (the end of the major semi-axis), a
    /// point at the distance of its minor radius from the major axis, and the points whose parameters start and end
    /// the arc.
    Hyperbola { center: [f64; 2], major_end: [f64; 2], minor_point: [f64; 2], start: [f64; 2], end: [f64; 2], construction: bool },
    /// A conic from `start` to `end` whose end tangents meet at `control`, with `rho`, its fields in the order of the
    /// `conic` record's.
    Conic { start: [f64; 2], control: [f64; 2], end: [f64; 2], rho: f64, construction: bool },
    /// A B-spline through new construction points at `poles`, with the defaults of section 3.21.1.
    ControlPointSpline { poles: Vec<[f64; 2]>, periodic: bool, construction: bool },
    /// A fit spline through new construction points at `points`.
    FitPointSpline { points: Vec<[f64; 2]>, periodic: bool, construction: bool },
}

/// Since item 14, after the variants of section 2.12, in this order.
pub enum SketchError {
    /// A drawing tool cannot use its input (section 3.21.1).
    InvalidToolInput { problem: ToolProblem },
}

/// Why a drawing tool cannot use its input, in the order of section 3.21.1's checks.
pub enum ToolProblem { NonFinite, NoMajorAxis, NoMinorRadius, NoFocus, EndsMeet, Collinear, Rho, TooFewPoints, RepeatedPoint }
```

JSON examples, one per variant:

```json
{"kind": "ellipse", "center": [40, 25], "major_end": [60, 25], "minor_point": [40, 35]}
{"kind": "elliptical_arc", "center": [0, 0], "major_end": [20, 0], "minor_point": [5, 10], "start": [30, 0], "end": [0, 4], "construction": true}
{"kind": "parabola", "vertex": [0, 0], "focus": [0, 5], "start": [10, 3], "end": [-10, 0]}
{"kind": "hyperbola", "center": [0, 0], "major_end": [10, 0], "minor_point": [0, 5], "start": [15, -5], "end": [15, 5]}
{"kind": "conic", "start": [0, 0], "control": [20, 20], "end": [40, 0], "rho": 0.5}
{"kind": "control_point_spline", "poles": [[0, 0], [10, 20], [30, 20], [40, 0]]}
{"kind": "fit_point_spline", "points": [[0, 0], [10, 10], [20, 0], [10, -10]], "periodic": true}
```

`ToolProblem` serializes in snake_case (`no_major_axis`). `SketchRecipe` derives the serde traits and `JsonSchema`, since protocol.md command 39 carries it. It stays `#[non_exhaustive]`: item 24 adds the variants of M1's tools after these seven, and item 27 the text tool's after item 24's. A variant never moves once it has landed, and code outside this crate matches it with a wildcard arm.

## 3. Behavior

### 3.1 Planes and placement

A sketch lives in a 2D coordinate system `(u, v)` in mm. A `Placement` maps it to model space: `to_world([u, v]) = origin + u * x_axis + v * y_axis` with `y_axis = normal x x_axis` (cross product), so the frame is right-handed and the sketch normal points toward the viewer when the sketch is seen with +u to the right and +v up.

Origin planes (architecture.md "Conventions"):

| Name | `origin` | `x_axis` | `normal` | `y_axis` |
| --- | --- | --- | --- | --- |
| `XY` | `[0, 0, 0]` | `[1, 0, 0]` | `[0, 0, 1]` | `[0, 1, 0]` |
| `XZ` | `[0, 0, 0]` | `[1, 0, 0]` | `[0, -1, 0]` | `[0, 0, 1]` |
| `YZ` | `[0, 0, 0]` | `[0, 1, 0]` | `[1, 0, 0]` | `[0, 0, 1]` |

The three `SketchPlane` variants:

- `origin`: the placement is `OriginPlane::placement()`.
- `datum`: the placement is the plane produced by the named datum feature. `partsmith-features` reads it from the build context; this crate only stores the id.
- `face`: `partsmith-features` resolves `face` in the state of `body` just before the sketch and places the sketch by the face placement rule of features.md section 3.6, in the order features/sketch.md section 3.3 states ([ADR 0023](../adr/0023-frames-live-on-the-model.md)). On resolved faces, which must be planar and coplanar, with a point `p` on them and outward unit normal `n`, the placement is `Placement::on_plane(p, n, &h)`, where the hint `h` is `fallback` as stored when `fallback_frame` is `world`, and `fallback` moved by the face's motion since it was built when `fallback_frame` is `body`. The placement is always right-handed: on a face that turned over (its normal points against the hint's), the drawing lies mirrored on the face and the feature warns `sketch_turned_over`. When the face is gone, the sketch is placed where that face was just before the feature that removed it, read from the same run; otherwise at `fallback` (moved by the face's motion for `body`), and the feature reports a warning that says so. Hosts write `fallback` with every attach and committed drag, in body coordinates with `fallback_frame: body` since file format version 2; nothing rewrites a fallback on its own, so a document opened, rebuilt and saved without edits is unchanged.

`Placement::on_plane(plane_point, plane_normal, hint)`:

1. If any input value is not finite, return `InvalidPlacement { reason: NonFinite }`. If `norm(plane_normal) < 1e-12`, return `InvalidPlacement { reason: ZeroNormal }`.
2. `normal = plane_normal / norm(plane_normal)`.
3. `origin = hint.origin - dot(hint.origin - plane_point, normal) * normal` (the hint origin projected onto the plane).
4. For each candidate `w` in order `hint.x_axis`, `hint.y_axis()`, `[1, 0, 0]`, `[0, 1, 0]`: let `w' = w - dot(w, normal) * normal`; take the first with `norm(w') >= 1e-6` and set `x_axis = w' / norm(w')`. One of the last two always qualifies.
5. Return `Placement { origin, x_axis, normal }`.

`Placement::validate` fails with `NonFinite` if any value is not finite, `NormalNotUnit` if `abs(norm(normal) - 1) > 1e-9`, `XAxisNotUnit` if `abs(norm(x_axis) - 1) > 1e-9`, and `NotPerpendicular` if `abs(dot(x_axis, normal)) > 1e-9`, checked in that order.

### 3.2 Entities

| Kind | Fields | Own direction | Points (role) | DOF |
| --- | --- | --- | --- | --- |
| `point` | `position` | none | the point itself (bare id) | 2 |
| `line` | `start`, `end` | start to end | `start`, `end` | 4 |
| `circle` | `center`, `radius` | counterclockwise | `center` | 3 |
| `arc` | `center`, `radius`, `start_angle`, `end_angle` | counterclockwise, start to end | `start`, `end`, `center` | 5 |

- Arc angles are radians measured counterclockwise from +u. The start point is `center + radius * (cos(start_angle), sin(start_angle))`, the end point likewise with `end_angle`. The arc runs counterclockwise from start to end; its sweep is `(end_angle - start_angle).rem_euclid(2 * pi)`, in `[0, 2 * pi)`. A sweep of 0 means a zero-length arc, never a full circle; full circles are `circle` entities.
- Stored angles may be any finite values (for example `-1.57` or `7.0`). The solver normalizes the angles of the arcs it changes (section 3.7.6); it never rewrites arcs it does not change.
- Radii are `>= 0`. A radius of 0 is valid input (the profile check reports it); negative radii are invalid.
- `construction` entities take part in solving exactly like others and are never part of a profile. For point entities the flag has no effect in this crate (features may use it, for example hole placement uses non-construction points).
- `SketchEntity::point(role)` returns the position for `Point` on a point entity, `start`/`end` on lines and arcs, `center` on circles and arcs, and `None` otherwise.
- Since M2 item 14, the curve kinds of section 2.12 extend this table in section 3.20.1, with their fields, directions, roles (`vertex`, `focus`, `control`, `major` and `minor` besides these three, section 2.4) and the points `SketchEntity::point` gives, and section 3.20.3 gives their DOF.

### 3.3 JSON form

- Record field order is the struct and variant declaration order: `id`, `type`, then the geometry or reference fields in the order of section 2, then `expr`, `driving` for dimensions, and `construction` last on entities. `SketchParams` fields follow the feature record's own fields in the order `plane`, `entities`, `constraints`.
- Defaults are omitted: `construction: false`, `driving: true` and `fallback_frame: "world"`. Inputs that spell out a default are accepted. `entities` and `constraints` are always written, even when empty (as file-format.md does for the top-level arrays), and a missing key loads as an empty list.
- Unknown fields inside a plane, placement, face reference, entity or constraint record are a deserialization error that names the field. The face reference's own fields (`q`, `fp`, `nb`, `merged`) and their checks are naming.md's (section 2.4). Unknown `type` values are a deserialization error. A constraint record whose reference fields match none of the shapes of its type (for example a `distance` with both `points` and `line`, or a `horizontal` with neither `line` nor `points`) is a deserialization error.
- `PointRef` grammar: `<id>` or `<id>.<role>` where `<id>` matches `[A-Za-z0-9_-]{1,64}` and `<role>` is `start`, `end` or `center`, and since M2 item 14 also `vertex`, `focus`, `control`, `major` or `minor` (section 2.4). Anything else fails with `InvalidPointRef { text }`. `Display` writes the same form; `PointRole::Point` is the bare id.
- Numbers are stored at full `f64` precision; this crate never rounds stored geometry. The model crate's canonical serializer decides how numbers print.
- Each entity and constraint is a leaf record (no nested arrays of objects), so the canonical layout prints it on one line when it fits.
- `SketchParams` derives `JsonSchema`. The generated schema contains: the `PointRef` pattern of section 2.4 (since item 14 the pattern of its eight roles); for entities, a `oneOf` whose `type` constants are exactly `point`, `line`, `circle`, `arc`, and since item 14 after them the eight curve kinds of section 2.12, `ellipse`, `elliptical_arc`, `parabola`, `hyperbola`, `conic`, `bspline`, `fit_spline` and `fixed_spline` (test 15; `text` comes with item 27); for constraints, `type` constants for exactly the 19 names of section 2.5, and since item 15 after them the eight of its item 15 list, `smooth`, `arc_length`, `circle_distance`, `symmetric_curves`, `arc_midpoint`, `refraction`, `knot_point` and `weight` (test 15), with `knot` a `number`; for planes, a `oneOf` whose `kind` constants are exactly `origin`, `datum`, `face`, the `face` variant with the optional `fallback_frame` as the enum `["world", "body"]`; `OriginPlane` as the enum `["XY", "XZ", "YZ"]`; `expr` as a string; numeric arrays as `minItems`/`maxItems` 2 (or 3 in `Placement`).

### 3.4 Validation

`SketchParams::validate` checks, in this order, and returns the first failure:

1. Ids: walking `entities` then `constraints` in document order, the first id that is a reserved name (`origin`, `x_axis` or `y_axis`, section 3.16) fails with `ReservedId { id }` and the first id seen a second time fails with `DuplicateId { id }`, whichever comes first. Entity and constraint ids share one namespace. (Uniqueness across the whole document is checked by `partsmith-model`.)
2. Plane: for `face`, `fallback.validate()`.
3. Entities in document order: any non-finite number fails with `NonFiniteGeometry`; a negative `radius` fails with `NegativeRadius`.
4. Constraints in document order. Within one constraint, references are checked in field order. A reserved name (section 3.16) must be used where section 3.16 accepts it (`ReservedMisuse`). Any other reference names an entity of this sketch (`UnknownEntity`), a point reference uses a role its entity has (`InvalidPointRole`, where a bare id is only valid for point entities, except in `fix`), and the entity kind is accepted (`WrongEntityKind`). After all references of the constraint pass, the distinctness and ownership rules of the table below apply in the order listed (`SameEntity`, `SamePoint`, `PointOnOwnEntity`); a reserved name counts as its own entity there.

Constraint catalog (what each type accepts):

| Type | Fields | Accepted kinds | Rules |
| --- | --- | --- | --- |
| `coincident` | `points: [P, Q]` | any points | P and Q belong to different entities (`SameEntity`) |
| `point_on_object` | `point: P`, `curve: K` | K: line, circle, arc | P does not belong to K (`PointOnOwnEntity`) |
| `horizontal`, `vertical` | `line: L` or `points: [P, Q]` | L: line | P != Q (`SamePoint`); P and Q may belong to one entity |
| `parallel`, `perpendicular`, `collinear` | `lines: [L1, L2]` | lines | L1 != L2 (`SameEntity`) |
| `tangent` | `curves: [K1, K2]` | a line and a circle or arc (either order), or two of circle and arc | K1 != K2 (`SameEntity`) |
| `concentric` | `curves: [K1, K2]` | circles and arcs | K1 != K2 |
| `equal` | `curves: [K1, K2]` | two lines, or two of circle and arc | K1 != K2 |
| `symmetric` | `points: [P, Q]`, `line: L` | L: line | P != Q; neither P nor Q belongs to L (`PointOnOwnEntity`, first offending point) |
| `midpoint` | `point: P`, `line: L` | L: line | P does not belong to L |
| `fix` | `target: X` | any point; a bare id names the whole entity of any kind | none |
| `distance` | `points: [P, Q]` | any points | P != Q |
| `distance` | `line: L` | L: line | none |
| `distance` | `point: P`, `line: L` | L: line | P does not belong to L |
| `horizontal_distance`, `vertical_distance` | `line: L` or `points: [P, Q]` | L: line | P != Q |
| `radius`, `diameter` | `curve: K` | circle, arc | none |
| `angle` | `lines: [L1, L2]` | lines | L1 != L2 |

`expected` strings for `WrongEntityKind`: `"a line"` (every `line`/`lines` field), `"a circle or arc"` (`concentric`, `radius`, `diameter`; the second `tangent` curve when the first is a line; the second `equal` curve when the first is a circle or arc), `"a line, circle or arc"` (`point_on_object` curve; the first `tangent` and `equal` curve; the second `tangent` curve when the first is a circle or arc), `"a line"` (the second `equal` curve when the first is a line). A point entity in any curve field is a `WrongEntityKind`.

Since M2 item 14 (section 3.20.4, [ADR 0077](../adr/0077-solver-rows-of-conics-and-splines.md)), the rows above change as follows, and every other row is unchanged (the new kinds are rejected where a row names only lines, or only circles and arcs):

| Type | Accepted kinds since item 14 | `expected` for a kind it does not take |
| --- | --- | --- |
| `point_on_object` | K: any kind but `point`, `fit_spline` and `text` | `"a curve"` for a point or a text, `"a curve, not a spline through points"` for a fit spline |
| `tangent` | two of any kind but `point`, `fit_spline` and `text`, not two lines | first curve: as for `point_on_object`; second curve: `"a curve that is not a line"` for a line after a line, otherwise as for `point_on_object` |
| `concentric` | circles, arcs, ellipses, elliptical arcs and hyperbolas | `"a circle, arc, ellipse, elliptical arc or hyperbola"` |
| `equal` | two lines, two of circle and arc, or two of ellipse and elliptical arc | first curve: `"a line, circle, arc, ellipse or elliptical arc"`; second: `"a line"` after a line, `"a circle or arc"` after a circle or arc, `"an ellipse or elliptical arc"` after an ellipse or elliptical arc |
| any point field | the roles of section 3.20.1 for each kind | `InvalidPointRole` for a role the kind does not have |

The reserved axes are accepted as the line of a `tangent` with a curve of any new kind it takes, as with a circle. `fix` with a bare id still takes any entity (section 3.20.4).

Since M2 item 15, the eight types of section 2.5's item 15 list have the rows of section 3.22.1 ([ADR W2-2A-1](../adr/W2-2A-1-constraint-records-of-the-remaining-sketch-constraints.md)). Their references are checked in step 4 as every constraint's are. Their rules then run in the order section 3.22.1 lists them, with three errors of their own: `NoJunction`, `UnknownKnot` and `NotAPole`.

### 3.5 Dimensions and values

- Dimensional types and their value kinds: `distance`, `horizontal_distance`, `vertical_distance`, `radius`, `diameter` are `Length` (mm); `angle` is `Angle` (rad).
- Since M2 item 15: `arc_length` and `circle_distance` are `Length` (mm); `refraction` and `weight` are `Scalar`, a plain number with no unit ([ADR W2-2A-3](../adr/W2-2A-3-rows-of-the-remaining-constraints-and-the-scalar-value-kind.md)). The caller evaluates a `Scalar` expression expecting a plain number and passes it unchanged (features/sketch.md section 3.2).
- Driving dimensions (`driving: true`) add solver rows. The caller evaluates each `DimensionInput::expr` with `partsmith-model`'s evaluator expecting `kind`, converts to internal units, and passes the number in `DimensionValues` under the constraint id. This crate never parses or evaluates expressions.
- Reference dimensions (`driving: false`) add no rows and remove no DOF. Their `expr` is kept so toggling back to driving restores it, but it is not evaluated; a value passed for it is ignored. Their measured value is reported in `SolveResult::measured`.
- `solve` and `begin_drag` validate the sketch, then check values of driving dimensions in document order:
  1. no entry for the id: `MissingValue`;
  2. not finite: `NonFiniteValue`;
  3. `radius`, `diameter`, `distance` with `points`, `distance` with `line`: value `<= 0` fails with `ValueNotPositive` (`points: true` for the point-to-point form);
  4. `distance` with `point` and `line`: value `< 0` fails with `ValueNegative`; 0 is valid;
  5. `horizontal_distance`, `vertical_distance` (signed) and `angle` (any value, interpreted modulo pi): any finite value is valid.
  6. since M2 item 15, the checks of section 3.22.2 for `arc_length`, `circle_distance`, `refraction` and `weight`, in the same pass in document order.
- Entries in `DimensionValues` for ids that are not driving dimensions are ignored.

### 3.6 Solver model

#### 3.6.1 Parameter vector

The solver works on a flat vector `x` of `f64` built from the entities in document order. Every parameter is a length in mm:

| Entity | Parameters, in order |
| --- | --- |
| point | `x, y` |
| line | `start.x, start.y, end.x, end.y` |
| circle | `center.x, center.y, r` |
| arc | `center.x, center.y, s.x, s.y, e.x, e.y` (center, start point, end point) |

An arc's start and end points `s` and `e` are computed from the stored center, radius and angles (section 3.2) when the vector is built. An arc therefore has 6 parameters and one internal row (the arc rule, below), which leaves its 5 DOF. Point references map to parameter pairs: a point entity to its `x, y`, `.start`/`.end` to the line's or arc's start or end pair, `.center` to the center pair. The reserved references of section 3.16 are constants with no parameters.

Since M2 item 14, the curve kinds of section 2.12 add their parameters in document order as section 3.20.3 lists them, and the hidden curve parameters of `point_on_object` and `tangent` follow every entity parameter, in constraint order. Hidden parameters are the only ones that are not lengths: each is a parameter of its curve, an angle or a number (section 3.20.3). Their rows are still lengths. `.major` and `.minor` of an ellipse or elliptical arc and `.vertex` of a hyperbola are derived points, not parameter pairs: their rows use the parameters they are computed from.

Since M2 item 15, a `bspline` named by a driving `weight` has parameters of its own: the weight of each pole such a constraint names, once per pole, in the order of its `poles`, at the spline's place in document order (section 3.22.4, [ADR W2-2A-2](../adr/W2-2A-2-knot-points-and-pole-weights.md)). They are numbers, not lengths, and their rows are lengths. Knots stay constants.

#### 3.6.2 Notation

- `p`, `q`, `t`: coordinates of point references P, Q, T.
- Line L: `a` = start, `b` = end, `d = b - a`. Lines L1, L2 have `a1, b1, d1` and `a2, b2, d2`. For `x_axis` and `y_axis` these are the constants of section 3.16; `origin` is the constant point (0, 0).
- Curve K (circle or arc): `c(K)` = center; `rad(K)` = `r` for a circle and `norm(s - c)` for an arc.
- `unit(w) = w / norm(w)` when `norm(w) >= 1e-12`, else `(1, 0)`.
- `safe(w) = max(norm(w), 1e-12)`.
- `sd(p, L) = cross(d, p - a) / safe(d)`: signed distance from p to L's infinite line, positive on the left of L's direction.
- `v`: the resolved value of a driving dimension (mm, rad or, since M2 item 15, a plain number).
- Derivatives are analytic. The derivative of `norm(w)` is `unit(w)` (so `(1, 0)` at zero length). Where `unit(w)` itself is differentiated and `norm(w) < 1e-12`, its derivative is taken as zero.

#### 3.6.3 Warm-start choices

Some rows depend on choices made once from the warm-start geometry: by `solve` from the stored geometry, and by `begin_drag` from the result of its initial solve (fixed for the whole drag session). These choices are part of the system and do not change during iterations.

- `sigma` (side), for `tangent` without touch point (line L, curve K): `+1` if `sd(c(K), L) >= 0`, else `-1`. For `distance` point-line: `+1` if `sd(p, L) >= 0`, else `-1`. The geometry stays on the side it starts on.
- `S` (angular scale, mm), for `parallel`, `perpendicular`, `angle`, and `tangent` with a touch point: `S = max(1, sqrt(size(X1) * size(X2)))` where X1 and X2 are the two constrained entities and `size` is `norm(d)` for a line and `rad(K)` for a circle or arc. An axis (section 3.16) takes the size of the other entity, or 1 when both are axes. Multiplying an angular condition by S turns it into a length, so its residual is comparable to the others and convergence means endpoint accuracy of about `1e-10` mm. S is a constant, so shrinking lines cannot satisfy an angular row.
- Tangent mode, for `tangent` between two curves without touch point: with `D = norm(c(K2) - c(K1))`, `r1 = rad(K1)`, `r2 = rad(K2)`: external when `abs(D - (r1 + r2)) <= abs(D - abs(r1 - r2))`, else internal with `tau = +1` if `r1 >= r2`, else `-1`.
- Fix values: `fix` freezes the warm-start values (`p0`, `a0`, `b0`, `c0`, `r0`, `s0`, `e0`) of its target's parameters.
- Since M2 item 14, `size(K)` of a curve of a new kind and the scale `g` of its curve function are section 3.20.3's, a `tangent` that names a new kind takes no side or mode, and hidden parameters start at section 3.20.3's warm-start choice, refined there before section 3.7.2's test.
- Since M2 item 15, the sides, modes, pairings, scales and sweeps of section 3.22.3's rows are warm-start choices too, made the same way.

#### 3.6.4 Touch points

A tangency between curves that already meet at a known point must be written as a direction condition at that point. Otherwise the tangent row is dependent on the incidence rows exactly at the solution (the distance from a circle's center to a line through a point of the circle is at most the radius, so the row has a maximum, and a zero gradient, at tangency). That would make every tangent in a typical slot or fillet look redundant and slow convergence.

- Identified points: point references connected through `coincident` constraints (transitively) are identified. Every point reference is identified with itself.
- A point reference is on a curve K when it is identified with an endpoint of K (`.start` or `.end` of a line or arc), or with the `point` of a `point_on_object` constraint whose `curve` is K.
- The touch point of `tangent [K1, K2]` is the first candidate, in this order, that is on both K1 and K2: `K1.start`, `K1.end`, `K2.start`, `K2.end` (only for lines and arcs), then the `point` of each `point_on_object` constraint whose curve is K1 or K2, in document order. If none qualifies there is no touch point. The candidate's own parameters are used for `t` in the rows below.
- Touch points are structural (they depend only on the constraints, never on coordinates).
- Since M2 item 14, the endpoints of a curve, both where a point is on it and among the candidates, are `.start` and `.end` of every kind with ends (section 3.20.1): lines, arcs, elliptical arcs, parabolas, hyperbolas, conics and open splines. The unit tangents at a touch point are section 3.20.3's.

#### 3.6.5 Rows

Every residual is a length in mm. "DOF" is the number of degrees of freedom the constraint removes when independent.

| Constraint | Form | Rows (residuals) | DOF |
| --- | --- | --- | --- |
| arc rule (internal, every arc) | center c, start s, end e | `norm(e - c) - norm(s - c)` | 1 |
| `coincident` | `[P, Q]` | `p.x - q.x`; `p.y - q.y` | 2 |
| `point_on_object` | P on line L | `sd(p, L)` | 1 |
| `point_on_object` | P on circle or arc K | `norm(p - c(K)) - rad(K)` (the arc's angular range is not enforced) | 1 |
| `horizontal` | line L / `[P, Q]` | `b.y - a.y` / `q.y - p.y` | 1 |
| `vertical` | line L / `[P, Q]` | `b.x - a.x` / `q.x - p.x` | 1 |
| `parallel` | `[L1, L2]` | `S * cross(unit(d1), unit(d2))` | 1 |
| `perpendicular` | `[L1, L2]` | `S * dot(unit(d1), unit(d2))` | 1 |
| `tangent` | line L and curve K, touch point T | `S * dot(unit(d), unit(t - c(K)))` | 1 |
| `tangent` | line L and curve K, no touch point | `sigma * sd(c(K), L) - rad(K)` | 1 |
| `tangent` | curves K1, K2, touch point T | `S * cross(unit(t - c(K1)), unit(t - c(K2)))` | 1 |
| `tangent` | curves K1, K2, no touch point, external | `norm(c(K2) - c(K1)) - rad(K1) - rad(K2)` | 1 |
| `tangent` | curves K1, K2, no touch point, internal | `norm(c(K2) - c(K1)) - tau * (rad(K1) - rad(K2))` | 1 |
| `collinear` | `[L1, L2]` | `sd(a2, L1)`; `sd(b2, L1)` | 2 |
| `concentric` | `[K1, K2]` | `c(K1).x - c(K2).x`; `c(K1).y - c(K2).y` | 2 |
| `equal` | two lines | `norm(d1) - norm(d2)` | 1 |
| `equal` | two curves | `rad(K1) - rad(K2)` | 1 |
| `symmetric` | `[P, Q]` about L | `sd((p + q) / 2, L)`; `dot(d, q - p) / safe(d)` | 2 |
| `midpoint` | P of L | `p.x - (a.x + b.x) / 2`; `p.y - (a.y + b.y) / 2` | 2 |
| `fix` | point | `p.x - p0.x`; `p.y - p0.y` | 2 |
| `fix` | line (bare id) | `a.x - a0.x`; `a.y - a0.y`; `b.x - b0.x`; `b.y - b0.y` | 4 |
| `fix` | circle (bare id) | `c.x - c0.x`; `c.y - c0.y`; `r - r0` | 3 |
| `fix` | arc (bare id) | `c.x - c0.x`; `c.y - c0.y`; `s.x - s0.x`; `s.y - s0.y`; `cross(unit(e0 - c0), e - c)` | 5 |
| `distance` | `[P, Q]` | `norm(q - p) - v` | 1 |
| `distance` | line L | `norm(d) - v` | 1 |
| `distance` | P to line L | `sigma * sd(p, L) - v` | 1 |
| `horizontal_distance` | `[P, Q]` / line L | `(q.x - p.x) - v` / `(b.x - a.x) - v` | 1 |
| `vertical_distance` | `[P, Q]` / line L | `(q.y - p.y) - v` / `(b.y - a.y) - v` | 1 |
| `radius` | K | `rad(K) - v` | 1 |
| `diameter` | K | `rad(K) - v / 2` | 1 |
| `angle` | `[L1, L2]` | `S * (cross(u1, u2) * cos(v) - dot(u1, u2) * sin(v))` with `u1 = unit(d1)`, `u2 = unit(d2)` | 1 |

Notes:

- `angle` is `S * sin(theta - v)` where `theta` is the counterclockwise angle from L1's direction to L2's. It is zero for `theta = v` and `theta = v + pi`, so lines act as undirected and the value is taken modulo pi. A UI that shows the obtuse quadrant stores the lines in the other order with the supplementary value; both describe the same geometry.
- `parallel` and `perpendicular` are `angle` with `v = 0` and `v = pi / 2` up to sign.
- `horizontal_distance` and `vertical_distance` are signed: `points: [P, Q]` means `u(Q) - u(P) = v`. A UI orders the points so the value is positive when the dimension is created.
- Row order (used by diagnosis and by the rank test of the Gauss-Newton step): all arc rules in entity order, then every constraint in document order with its rows in the order listed. Reference dimensions have no rows. Since M2 item 14, the first rows are all internal rows, the arc rules and section 3.20.3's, in entity order, each entity's in the order section 3.20.3 lists them. The rows of M1 constraints on the new kinds are section 3.20.3's.
- Since M2 item 15, the rows of the types of section 2.5's item 15 list are section 3.22.3's, in constraint order like every constraint's, each constraint's rows in the order listed there.

### 3.7 Solve

#### 3.7.1 Components

Two entities are linked when one constraint references both. Components are the connected sets of entities under this relation; an entity referenced by no constraint is a component of its own. Each constraint (and each arc rule) belongs to the component of the entities it references. Components are processed in the document order of their first entity. A fixed entity shared by otherwise separate groups joins them into one component. Reserved references (section 3.16) are not entities and link nothing; a constraint that references only reserved names belongs to no component. Since M2 item 14, an entity built on other entities is linked to each of them (section 3.20.3), every internal row belongs to its entity's component, and every hidden parameter to its constraint's. Since M2 item 15, a weight parameter belongs to its spline's component (section 3.22.4).

#### 3.7.2 Untouched components

Before anything else, every row of a component is evaluated at the warm start. If every residual is at most `SOLVER_TOLERANCE`, the component is untouched: its entities are returned bitwise unchanged and it needs no iteration. Consequently, solving a sketch whose constraints all hold returns its input bitwise. Since M2 item 14, a component's hidden parameters are refined first with its entity parameters held (section 3.20.3), and the test runs at their refined values. This holds for constraints on the new kinds too.

#### 3.7.3 Substitution of trivial equalities

For a component that is not untouched, parameters are grouped into classes with union-find, processing its constraints in document order:

- The rows of `coincident` and `concentric` (both rows) and of `horizontal` and `vertical` each state `x_i = x_j` for two parameters; the two classes are merged. A merged class is frozen when either part was, with that part's value; when both parts are frozen it keeps the value of the class that contains the lower parameter index. The merge is skipped (the row stays an ordinary row) when both classes are frozen with values more than `SOLVER_TOLERANCE` apart.
- `fix` freezes the classes of its target's parameters (point 2, line 4, circle 3, arc all 6) at their warm-start values. A class that is already frozen keeps its first frozen value.
- A row of `coincident`, or of `horizontal` or `vertical` in the points form, between a parameter and a coordinate of `origin` states `x_i = 0`: it freezes the parameter's class at exactly 0. When the class is already frozen at a value more than `SOLVER_TOLERANCE` from 0, the row stays an ordinary row; otherwise the class value becomes 0.
- A frozen class takes its frozen value. A free class takes the bitwise common value when all its members' warm-start values are bitwise equal, else their mean (summed in increasing parameter index, divided by the member count).
- Since M2 item 14, `fix` with a bare id freezes all the parameters of an ellipse (5), an elliptical arc (9), a parabola (8), a hyperbola (9) or a conic (6), and on a `bspline` or `fit_spline` those of its point entities (section 3.20.4). A row that names a derived point (`.major`, `.minor`, a hyperbola's `.vertex`) or a hidden parameter never merges or freezes a class: it stays an ordinary row, and `fix` on a derived point adds its two rows and freezes nothing (section 3.20.3).
- Since M2 item 15, the row of a driving `weight` states `wt = v` for its weight parameter `wt`: it freezes the parameter's class at exactly `v`, as a coincidence with `origin` freezes at 0. When the class is already frozen at a value more than `SOLVER_TOLERANCE` from `v`, the row stays an ordinary row. `fix` with a bare id on a `bspline` freezes its poles' parameters and never its weight parameters. No other row of item 15 merges or freezes a class (section 3.22.4).

Every member of a class takes the class value. Rows whose two parameters share a class are identically satisfied and are skipped by the numerical solve (they are still evaluated for convergence and diagnosis). Rows whose parameters are all frozen are constant rows. Free classes that appear in no remaining row keep their value and are excluded from the numerical solve. The remaining free classes are the variables `y` of the component's numerical problem; `r(y)` is the vector of its non-skipped rows.

#### 3.7.4 Trust region with the exact step, then Levenberg-Marquardt

Variables are scaled for dragging: `y = D z` with `D` diagonal, `D_ii = 1 / DRAG_WEIGHT` for classes that contain a dragged parameter (section 3.9) and 1 otherwise; outside a drag, and in the second solve of a drag frame (section 3.9, step 5), `D = I`. `J` is the Jacobian of `r` with respect to `z`. "Converged" always means: every row of the component, including skipped and constant rows, has absolute residual at most `SOLVER_TOLERANCE`.

Gauss-Newton step: apply the sequential rank test of section 3.8 to the rows of `J` in the component's row order, with the step tolerance `1e-6` in place of `RANK_TOLERANCE` (in the first trust-region pass; the second pass below keeps `RANK_TOLERANCE`): a row is dependent for the step when its norm after orthogonalization against the rows accepted before it is at most `1e-6 * max(original norm, 1)`. With `J_a` and `r_a` the accepted rows, `h_gn` is the minimum-norm solution of `J_a h = -r_a`, that is `h_gn = -J_a^T (J_a J_a^T)^-1 r_a`, computed by a QR factorization of `J_a^T` (never by forming the normal equations). Dependent rows are left out of the step; at a consistent point they are satisfied by it to first order. The minimum-norm choice gives no motion to directions the constraints do not determine, which is what keeps unconstrained geometry still.

The step's tolerance is larger than the diagnosis's because of constraints that only repeat others on the solution set. A redundant constraint is usually drawn this way: an `angle` that follows from a `collinear` and another `angle`, the distance from a line's end to a parallel line beside the distance back, a `horizontal_distance` equal to the length of a line perpendicular to a vertical one (test 256). Such a row is not dependent at the warm start. The first step takes it in. After that step its part outside the span of the rows before it is only the error left in the geometry it repeats, of order 1e-8 instead of the 1e-4 of the start. Other residuals can still be as large as at the start. Accepted at that size (with `RANK_TOLERANCE` it was, now and then), the row did two things. The step asked for a correction divided by that part, 1e4 mm and more along a direction the constraints do not determine. Dog-leg followed it out to its trust radius, and the solve slid free geometry: of 97,574 generated cases (section 6.13), 7 moved a coordinate 0.39 mm to 6.6 mm from a warm start within 0.01 mm of the known solution, and test 256 stretched a free line from 25 mm to 38.9 mm. And a reflector built from a part of about 1e-8 leaves rounding noise of about 1e-16 / 1e-8 = 1e-8 in the rows after it, the size of `RANK_TOLERANCE` itself. Whether a later row was accepted depended on the last bits of the coordinates. A translation changes those bits: test 192 failed about once in 50 runs of 4096 cases, with results 1e-6 to 0.04 mm apart, and test 256's sketch moved by (500, -500) solved 5.7e-8 away from its translated result. A row accepted at `1e-6` or more leaves noise under about 1e-10 in the rows after it, far from the threshold. A row within `1e-6` of the span is left to first-order consistency, as every dependent row is. With the step tolerance, those 7 cases move no coordinate more than 0.05 mm, and of the first 19,569 generated cases (none of them among the 7), the results of 7 change by at most 4e-6 (measured 2026-10-31). Seeds 193903, 595598 and 856226 of the generator are three such slides that can be replayed: their solves moved a coordinate 3.65, 0.66 and 1.11 mm with `RANK_TOLERANCE`, and less than 0.1 mm with the step tolerance. Two cases of the sample (their seeds were not kept) still move a coordinate 0.12 and 0.16 mm, the same with either tolerance. In those cases the repeating row's part is about 1e-4 at the warm start. The first step takes it in with either, and the result does not depend on rounding (open issue 21 names five cases that can be replayed). The diagnosis (section 3.8) keeps `RANK_TOLERANCE`: it decides at the result, where such a row is dependent within rounding. Since ADR 0058, the trust region below takes the exact step from a first radius that a damped step sets. That step barely moves along a direction that only such a row sets. Those slides end too (open issue 21, tests 259, 260 and 336).

Trust region with the exact step (ADR 0058): the trust-region framework of Madsen, Nielsen and Tingleff, "Methods for non-linear least squares problems", 2004, section 2.4, with the exact step of Moré, "The Levenberg-Marquardt algorithm: implementation and theory", 1978, the method of MINPACK's `lmder` and `lmpar`. It replaced dog-leg (Powell's method, same reference, section 3.3). Dog-leg's step blended the steepest descent step with `h_gn`. Dog-leg's first radius, `norm(h_gn)`, made its first step the full Gauss-Newton step.

Definitions, at the current point `z`:

- `F(z) = 0.5 * norm(r)^2`, `L(h) = 0.5 * norm(r + J h)^2` and `g = J^T r`, over every non-skipped row of the component, the rows the rank test leaves out of `h_gn` included.
- `d = max(diag(J^T J))`, the largest squared column norm of `J`.
- The damped step: for `mu > 0`, `h(mu) = -(J^T J + mu I)^-1 g`, the minimizer of `L(h) + 0.5 * mu * norm(h)^2`. It is computed as `h(mu) = -J^T y`, with `y` the solution of `(J J^T + mu I) y = r`. The matrix is factored as `J J^T + mu I = C C^T` (`C` lower triangular with a positive diagonal) by a sparse Cholesky factorization that eliminates the rows in the component's row order. The entry `(i, j)` of `J J^T` is the dot product of rows `i` and `j`, summed over their shared variables in increasing variable order. `C` holds only the entries of the pattern that the elimination tree of `J J^T` gives. The pattern and the tree depend only on the sparsity of `J`. They are computed once per pattern and reused. `y` follows from `C w = r` and `C^T y = w`. The damped step comes with `q2(mu) = h(mu)^T (J^T J + mu I)^-1 h(mu)`, computed as `dot(J^T y, J^T v)`, with `v` from `C u = y` and `C^T v = u` (that is, `v = (J J^T + mu I)^-1 y`). The shorter form `norm(y)^2 - mu * norm(C^-1 y)^2` is equal, but it is not used: for a part of `r` that no step reaches, such as the residual of a constant row, both of its terms hold that part squared over `mu^2`. The damped step is never computed through `J^T J`. It steers the iterations only: convergence is judged on the residuals, and the refinement below uses the Gauss-Newton step's QR.
- The damping floor: `mu_min = 1e-10 * d`. In exact arithmetic every squared diagonal entry of `C` is at least `mu`. The floor keeps it far above rounding.

The exact step for a radius `Delta` and a starting damping `hint` (Moré's iteration after MINPACK's `lmpar`, with the floor `mu_min` in place of its lower bound and with the stop rules of step 2.2):

1. If `norm(h_gn) <= 1.1 * Delta`, the step is `h_gn`, with `mu = 0`.
2. Otherwise `upper = norm(g) / Delta` and `lower = min(mu_min, upper)`. `mu` starts at `hint` when `hint > 0`, else at `norm(g) / norm(h_gn)`, and is then clamped to `[lower, upper]`. Then, for `k = 1, 2, ...`:
   1. `h = h(mu)` and `excess = norm(h) - Delta`.
   2. The step is `h`, with this `mu`, when `abs(excess) <= 0.1 * Delta`, when `excess < 0` and `mu <= lower`, when `q2(mu) <= 0`, when `h` is not finite, or when `k = 10`.
   3. If `excess > 0`, `lower = max(lower, mu)`. If `excess < 0`, `upper = min(upper, mu)`.
   4. `mu = max(lower, mu + (excess / Delta) * norm(h)^2 / q2(mu))`, Newton's step on `1 / norm(h(mu)) - 1 / Delta`.

Each pass:

1. At the start point: if converged, stop. `mu0 = 1e-3 * d`, the damping Levenberg-Marquardt starts from below. If `mu0 = 0`, stop as not converged. The initial trust radius is `Delta = max(norm(h(mu0)), 1e-6)`, and `hint = mu0`. When `norm(h_gn) > 1.1 * Delta` and `Delta = norm(h(mu0))`, the first exact step is `h(mu0)` itself. Its factorization can be reused.
2. Each iteration: if converged, stop. If `norm(J g) = 0`, stop as not converged. Take the exact step `h`, with its `mu`, for `Delta` and `hint`.
3. `rho = (F(z) - F(z + h)) / (L(0) - L(h))`, with `L(0) - L(h) = -dot(h, g) - 0.5 * norm(J h)^2`. `rho` is minus infinity when `L(0) - L(h) <= 0` or when a residual at `z + h` is not finite. Accept the step when `rho > 0`: `z` becomes `z + h`, and `h_gn` is computed again there.
4. Radius and hint (MINPACK's rule with its reduction factor fixed at 0.5): if `rho < 0.25`, `Delta = 0.5 * min(Delta, 10 * norm(h))` and `hint = 2 * mu`; else if `mu = 0` or `rho >= 0.75`, `Delta = 2 * norm(h)` and `hint = mu / 2`; else `hint = mu`. A step that is not finite counts as `norm(h) = Delta`.
5. Stop as not converged after `MAX_ITERATIONS` iterations, or when a step with `norm(h) <= 1e-14 * (norm(z) + 1e-14)` has been tried and the point is still not converged (the tiny step is evaluated first, because whether a step is tiny depends on the size of the coordinates).

Why these rules (ADR 0058). Damping scales the part of the step along a direction of singular value `s` by `s / (s^2 + mu)` in place of `1 / s`. A row that only repeats others on the solution set but lies 1e-5 to 1e-4 outside the span of the rows before it at the warm start sets such a direction, with a small `s`. The Gauss-Newton step divides the row's residual by that part. In the generated case of seed 9841460, the first Gauss-Newton step is 742 mm long. A first radius of `norm(h_gn)` lets the first step follow it. The first radius above is the length of the step Levenberg-Marquardt would take first. That step barely moves along such a direction. The radius then follows the length of the steps. The damped step minimizes the model over every row because the gain ratio measures that model. Over only the rows the rank test accepts, a dimension repeated in the sketch would count once in the step and once for each copy in the ratio. Every damped step could then predict an increase (seeds 37618 and 637669, test 262). The floor keeps `mu` far above the `s^2` of a direction within the step tolerance of the span. Without it, the exact step can fill the radius along such a direction with `mu` near its `s^2`. There the band of 10 percent turns rounding into a different path (test 261). The band and the limit of 10 iterations are MINPACK's.

Second pass: when the first pass does not converge, the trust region runs once more from the same start values (not from where it stopped) with `RANK_TOLERANCE` in place of the step tolerance in its Gauss-Newton steps. Every pass ranked rows with `RANK_TOLERANCE` before the step tolerance (ADR 0052). The step tolerance also leaves out a row that is independent at the solution itself but lies within `1e-6` of the span there. This happens next to a fold, where dimensions nearly state a degenerate shape. In the generated case of seed 1947428 (section 6.13; test 258 is the same sketch, rounded), a line's length and the distances from its ends to an arc's end leave a triangle 9.33e-4 mm high. At the solution, the row of the distance from the line's start lies 9.5e-7 outside the span of the rows before it. Steps through the other rows cannot make up the residual it carries: dog-leg with the step tolerance stopped 1.9e-10 off and Levenberg-Marquardt 2.6e-9 off. Dog-leg with `RANK_TOLERANCE` takes the row in and converges. The exact step behaves the same way there: its first pass and Levenberg-Marquardt stop short, and its second pass converges (measured on a prototype, ADR 0058). Until ADR 0058, the second pass and Levenberg-Marquardt after it were the whole solve as it ran before the step tolerance, and every solve that converged before the step tolerance converged with it. Only a solve whose first pass fails pays for the second.

Levenberg-Marquardt (same reference, section 3.2), run only when neither trust-region pass converged, from the same start values (not from where the trust region stopped):

1. `A = J^T J`, `g = J^T r`, `mu = 1e-3 * max(diag(A))`, `nu = 2`. If `mu = 0`, stop as not converged.
2. Each iteration: if converged, stop. Solve `(A + mu I) h = -g`. `rho = (F(z) - F(z + h)) / (0.5 * h^T (mu h - g))`. If `rho > 0`: accept, `mu = mu * max(1/3, 1 - (2 rho - 1)^3)`, `nu = 2`; else `mu = mu * nu`, `nu = 2 nu`.
3. Stop as not converged after `MAX_ITERATIONS` iterations or when a step with `norm(h) <= 1e-14 * (norm(z) + 1e-14)` has been tried and the point is still not converged.

Refinement: after either method converges, up to three Gauss-Newton steps (computed as above, with the rank tolerance of the trust-region pass that converged, and with `RANK_TOLERANCE` after Levenberg-Marquardt) follow; each is kept only when it lowers the largest absolute residual, and refinement stops once every row is at most `1e-12`. This keeps converged results far enough below `SOLVER_TOLERANCE` that the arc conversion of section 3.7.6 cannot push a row back above it.

These constants are part of the contract, so conforming implementations follow the same iteration path. Acceptance tests check outcomes, not iteration paths.

#### 3.7.5 Outcome per component

- Converged (by either trust-region pass or LM): the component's solution is its result.
- Since M2 item 14, a converged component that leaves a parabola's focus on its vertex with an end elsewhere counts as not converged (section 3.20.3).
- Since M2 item 15, a converged component counts as not converged when the sweep `sw(K)` of an `arc_length` row lies outside `(0, 2 * pi)`, where no arc of that radius has that length, or when a `smooth` has its junction where one of its curves has no finite curvature (section 3.22.3).
- Not converged after both: the component failed. Its entities keep their warm-start geometry bitwise, `SolveResult::failed` is true, and the LM end point is discarded.

#### 3.7.6 Output geometry

An entity none of whose parameters changed (bitwise) is returned exactly as given. Otherwise:

- point and line: the solved coordinates.
- circle: `radius = abs(r)`.
- arc: `center = c`; `radius = (norm(s - c) + norm(e - c)) / 2`; `start_angle = atan2(s.y - c.y, s.x - c.x)` and `end_angle` likewise from `e`, each mapped into `[0, 2 * pi)` by adding `2 * pi` to negative values, with `-0.0` written as `0.0` and a sum that rounds to `2 * pi` written as `0.0`.
- since M2 item 14, the curve kinds of section 2.12: as section 3.20.3's output paragraph says. Hidden parameters are not returned.
- since M2 item 15, a `bspline` whose weight parameters changed: `weights` holds every pole's weight in pole order, the stored ones (1 for each pole when `weights` is absent) with each solved weight in its pole's place (section 3.22.4). A `bspline` whose weight parameters did not change keeps its `weights` as given.

Entities keep their order, ids and construction flags. The arc conversion averages the two radii, which can move a row by a few units of rounding. Because refinement (section 3.7.4) leaves converged rows near `1e-12`, every constraint of a converged component holds within `1e-9` when re-evaluated from the output entities, and solving the output again leaves it bitwise unchanged.

### 3.8 Diagnosis

Diagnosis runs after every `solve` (and in `begin_drag`) on the full, unsubstituted system: all `n` entity parameters and all rows in the order of section 3.6.5, evaluated with the warm-start choices at the diagnosis point. The diagnosis point is the result for converged components, and the warm start for untouched and failed components. A failed component is diagnosed where it was given, never at the LM end point: a system that has no solution, such as a triangle whose sides are 30, 40 and 80 mm, ends the iterations near a degenerate shape whose rows are nearly dependent, so whether they count as dependent there would depend on how far the iterations went. At the warm start such a component reports `NotConverged` (test 251), while constraints that conflict at every point, such as two dimensions on one length (test 111), are dependent there too and report `Conflicting`.

Rank-revealing QR: factor `J^T` (columns are rows of `J`) column by column in row order, without pivoting. A row is dependent when its norm after orthogonalization against all accepted rows is at most `RANK_TOLERANCE * max(original norm, 1)` (a zero row is dependent); otherwise it is accepted. The floor of 1 keeps rows whose entries are tiny near a solution from being accepted on rounding noise. Results must equal those of modified Gram-Schmidt with one re-orthogonalization pass up to rounding. The crate implements this with its own sparse Householder QR (ADR 0015).

- `rank` is the number of accepted rows; `dof = n - rank`.
- For each dependent row `j`, let `alpha` be the coefficients that express it in the accepted rows (least squares) and `delta = r_j - sum(alpha_k * r_k)`.
  - If `abs(delta) > CONFLICT_TOLERANCE`, the combination is inconsistent: the constraint owning row `j`, and the constraint owning every accepted row `k` with `abs(alpha_k) > 1e-8 * max(abs(alpha))`, are conflicting.
  - Otherwise the constraint owning row `j` is redundant.
- Arc rules are never reported, and since M2 item 14 neither are the other internal rows of section 3.20.3. A constraint that is conflicting is not also listed as redundant. A constraint with one dependent row is reported even if its other rows are independent. Both lists are in document order without duplicates.
- Because earlier rows win, the constraint added last is the one reported as redundant.

Entity states: parameter `i` is determined when the distance from the unit vector `e_i` to the span of the accepted rows is at most `1e-6`. An entity is `conflicting` when a conflicting constraint references it, else `fully_constrained` when all its parameters are determined, else `under_constrained`.

Since M2 item 14, `n` also counts the hidden parameters of section 3.20.3, at their values at the diagnosis point (the solve's for converged components, their refined warm start for the others). They belong to no entity, and no entity state looks at them. Section 3.20.3 gives the states of entities with no parameters of their own.

Since M2 item 15, `n` also counts the weight parameters of section 3.22.4. They belong to their spline: a `bspline` with weight parameters is `fully_constrained` when each of them is determined and each pole entity is `fully_constrained`. Section 3.22.3's rows are ordinary rows of the diagnosis. A `smooth` that repeats a `tangent` on the same pair has a dependent tangent row and is reported redundant when it comes later, as section 3.8 reports the constraint added last.

Status: `conflicting` if `conflicting` is non-empty; else `redundant` if `redundant` is non-empty; else `fully_constrained` if `dof == 0`; else `under_constrained`. `failed` is independent of status. An empty sketch has `dof: 0` and `status: fully_constrained`.

### 3.9 Drag

`begin_drag(sketch, values, target)` validates the sketch and values, checks the target (a `Point` target must resolve like a constraint point field, an `Entity` target must name an entity and have a finite `grab`, and neither may be a reserved reference of section 3.16; otherwise `UnknownDragTarget { target }` with the target's text: the point reference text or the entity id), runs a full `solve` and keeps its result as `initial()`, computes the warm-start choices of section 3.6.3 from that result, and prepares the component that contains the target's entity.

Each `update(cursor)`:

1. A non-finite `cursor` fails with `NonFiniteCursor` and leaves the session unchanged.
2. The warm start is the previous frame's geometry (the initial result for the first frame).
3. Targets for the dragged parameters:
   - `Point { point }`, or `Entity` on a point entity: the point's parameters, target `cursor`.
   - `Entity` on a line: its four parameters, target `start_at_begin + (cursor - grab)` and `end_at_begin + (cursor - grab)` (translation).
   - `Entity` on a circle: `r`, target `norm(cursor - c)` with `c` the current center.
   - `Entity` on an arc with current radius `rho0 = norm(s - c) > 0`: `s` and `e`, targets `c + (s - c) * k` and `c + (e - c) * k` with `k = norm(cursor - c) / rho0` (radius changes, angles kept). With `rho0 = 0` the arc has no targets.
   - Since M2 item 14, `Entity` on a curve of a new kind, and `Point` on a derived point (`.major`, `.minor`, a hyperbola's `.vertex`): section 3.20.3's drag paragraph, which also says where hidden parameters start in each frame.
   - Since M2 item 15, weight parameters are never drag targets, and the warm-start choices of section 3.22.3 are those of `initial()`, fixed for the session like every other.
4. The component of the dragged entity is solved as in section 3.7 with these differences: it is never treated as untouched; after substitution, each free class that contains a dragged parameter starts at that parameter's target (at the target of its lowest-index dragged parameter when it contains several; frozen classes cannot move); those classes get the drag weight in `D`. Other components are not solved and keep their geometry bitwise.
5. When that solve does not converge, the component is solved once more from the same start (the classes of step 4 at their targets) with `D = I`, without the drag weight. A frame that converges with the weight is unchanged by this step. The second solve runs only in frames whose weighted solve fails, after that solve's iterations. It does not run when the component failed in `initial()` with a conflicting constraint (section 3.8): the weight is not what keeps such a frame from converging. Every frame of a drag in a conflicting component stays one solve (test 143).
6. The frame result has the frame's `entities`, `failed` and `measured`; `status`, `dof`, `redundant`, `conflicting` and `entity_states` are copied from `initial()`. When the component fails both ways, it keeps the previous frame's geometry.

The weight makes the pin weak: the constraints are always satisfied exactly, and the dragged point lands as close to the cursor as they allow while other geometry absorbs most of the motion. When other geometry can absorb all of it, the dragged point ends within about `distance / DRAG_WEIGHT^2` of the cursor.

Step 5 is for a cursor out of reach where the other geometry cannot help. An arc whose radius is set and whose start is fixed reaches at most a diameter from its start. Dragged past that, its end can only lag. The weighted solve heads for the arc turned into a half circle, where the rows of the arc rule and of the radius move its center in the same direction (test 257). An arc's start held at a distance from a fixed point, with its center dragged away from the point, heads the same way for the start, the center and the point in a line. Near such a solution only the dragged parameters can make up the residual the other geometry cannot. The weight makes them `DRAG_WEIGHT^2` times costlier in the step's norm. Dog-leg and Levenberg-Marquardt creep along a curved valley: in the frames of the property test 194 that failed (4 of the 819,200 frames of 200 nightly runs, measured 2026-10-31, and the 3 recorded in the gap list), both stopped after `MAX_ITERATIONS` with residuals of 1e-4 to 1e-2, and the drag stuck at its previous frame. Without the weight the recorded frames converge in two iterations. The trust region's exact step creeps there as dog-leg did: test 257's weighted solve does not converge with it either (measured on a prototype, ADR 0058). The constraints hold in such a frame too, but step 5 promises neither how close the dragged point gets nor how long the frame takes. The dragged point is not always as close to the cursor as they allow, and can end slightly farther from it than in the previous frame: in test 257 the end is 0.0698 mm from the cursor where the arc allows 0.0678 mm. Of 973,842 generated frames of test 194's kind, 8 needed step 5, and one of them left a center dragged by 0.071 mm 3.1e-5 mm farther from the cursor than it started. The chain of section 5.2 dragged to (600, 0) puts `e-24-ar.center` near (439.9, 12.6), 160 mm from the cursor where the chain allows 100, a few mm closer with each further frame, and such a chain frame takes about 1 s against the 16 ms of section 5.1, as it did when it failed (measured 2026-10-31, open issue 22). Drag frames are not recorded; the engine commits the last frame's `entities` as one edit when the drag ends.

### 3.10 Measured values

`measured` holds every dimensional constraint, driving or reference, evaluated on the returned entities:

| Constraint | Measured value |
| --- | --- |
| `distance` points | `norm(q - p)` |
| `distance` line | `norm(d)` |
| `distance` point-line | `abs(sd(p, L))` |
| `horizontal_distance` | `q.x - p.x` or `b.x - a.x` (signed) |
| `vertical_distance` | `q.y - p.y` or `b.y - a.y` (signed) |
| `radius` | `rad(K)` (the stored radius for circles and arcs) |
| `diameter` | `2 * rad(K)` |
| `angle` | `atan2(cross(d1, d2), dot(d1, d2)).rem_euclid(pi)`, in `[0, pi)`; a result equal to pi after rounding is reported as 0 |

Since M2 item 15, `arc_length`, `circle_distance`, `refraction` and `weight` are measured as section 3.22.5 says.

### 3.11 Contract of `solve` in one list

- Input geometry is the warm start; nothing else carries over between calls.
- Unconstrained parameters do not move; constrained geometry moves by a minimum-norm correction (tests 256, 259, 260 and 336).
- Satisfied components are returned bitwise unchanged.
- Failed components are returned bitwise unchanged, flagged by `failed`.
- The result never depends on anything but the arguments.

### 3.12 Determinism

For identical arguments, `solve`, every drag frame of identical session histories, `build_profile` and `match_region` return bitwise identical results within one build, on any thread, in any run. Implementations iterate in document or index order only (no hash-map iteration order reaches a numerical result), sum in a fixed order, and do not parallelize inside one component. Results on x86_64 Linux and on `wasm32-unknown-emscripten`, the two targets CI runs this crate's tests on, agree within `1e-9`: coordinates, radii, lengths, areas and measured values in mm, angles in radians, and an arc's `start_angle` and `end_angle` modulo 2π (since M2 item 14, an elliptical arc's too, and the parameters of a parabola and a hyperbola as numbers; since M2 item 15, the plain-number measured values of `refraction` and `weight` and the `weights` of a returned `bspline`, where a driving weight is its value bitwise by section 3.7.3's freeze); findings are equal in kind, entities and point references, with their points and gaps within `1e-9`; everything else (`failed`, statuses, `dof`, the `redundant` and `conflicting` lists, entity states, issues, region keys and outlines, and match results) is equal. Windows and macOS builds of this crate are not compared; the engine results built on them are held to delivery.md 2.8's tolerance by CI's `rust-platforms` (delivery.md 2.14). Bitwise agreement across targets is not required in M1 because platform `sin`, `cos` and `atan2` may differ in the last bit. For the same reason, an entity whose solved parameters a rounding moved on one target only is returned exactly as given there and rebuilt on the other (section 3.7.6), so an arc whose stored angles lie outside `[0, 2 * pi)` can come back with angles 2π apart: on the chain drag of section 5.2, frames 5 to 16 give `e-0-ar` the start angle `5 * pi / 3` natively and its stored `-pi / 3` under WebAssembly, with every coordinate of every frame within 2e-13 (2026-10-27). The test suite runs on `wasm32-unknown-emscripten` in CI (delivery.md 2.4), and test 255 holds both targets to native values.

### 3.13 Profiles

`build_profile(entities)` works on the given entities as stored (callers pass `SolveResult::entities`). It never fails; problems become findings.

#### 3.13.1 Input curves

- Non-construction curves take part: lines, circles and arcs, and since M2 item 14 the kinds of the last bullet. Points and construction entities are ignored.
- A curve is zero-size, reported as `zero_length` and ignored, when: a line has `norm(end - start) <= PROFILE_TOLERANCE`; a circle has `radius <= PROFILE_TOLERANCE`; an arc has `radius <= PROFILE_TOLERANCE` or `radius * sweep <= PROFILE_TOLERANCE`.
- All distances below use `PROFILE_TOLERANCE` (1e-6 mm). Angular ranges on a circle of radius `r` are extended by `PROFILE_TOLERANCE / r` at each end.
- Since M2 item 14 ([ADR 0079](../adr/0079-conic-and-spline-pieces-intersections-areas-and-lengths.md)), every non-construction curve of a kind of section 2.12 but `text` takes part too, and is zero-size when: an ellipse has `norm(major) <= PROFILE_TOLERANCE` or `minor_radius <= PROFILE_TOLERANCE`; an elliptical arc has either of those, or `max(norm(major), minor_radius) * sweep <= PROFILE_TOLERANCE`; a parabola has its focus within `PROFILE_TOLERANCE` of its vertex (the kernel refuses a focal distance below `LINEAR`, kernel.md section 3.4.2 item 7.1; within `1e-12` it has no curve at all, section 3.20.1), or its start and end points within `PROFILE_TOLERANCE`; a hyperbola has `norm(major) <= PROFILE_TOLERANCE` or `minor_radius <= PROFILE_TOLERANCE`, or its start and end points within `PROFILE_TOLERANCE`; a conic has `norm(end - start) <= PROFILE_TOLERANCE`, or its control point within `PROFILE_TOLERANCE` of the line through its start and end (a flat conic); a `bspline` or `fixed_spline` has every pole within `PROFILE_TOLERANCE` of its first pole; a `fit_spline` has no curve (section 3.20.5) or every point within `PROFILE_TOLERANCE` of its first. A parabola's or hyperbola's chord is zero only when the arc is: along its branch, a parabola's `x` and a hyperbola's `y` (section 3.20.3) are monotone.

#### 3.13.2 Arrangement

1. Intersections, for every pair of curves (i, j) with i before j in entity order:
   - line-line: if the lines are not parallel, the intersection of their infinite lines when it lies within both segments (each extended by the tolerance at both ends). If they are parallel and their distance is at most the tolerance, they are collinear: a shared stretch longer than the tolerance is an overlap; otherwise nothing.
   - line-circle and line-arc: with `h` the distance from the center to the line: none if `h > r + tol`; one point (the foot of the perpendicular) if `abs(h - r) <= tol` (tangent touch); else two points. Points must lie within the segment and, for arcs, within the arc's angular range.
   - circle-circle, circle-arc, arc-arc: with `D` the center distance: if `D <= tol` and `abs(r1 - r2) <= tol` the curves lie on one circle (for arcs, overlapping angular ranges longer than the tolerance are an overlap; two identical circles overlap entirely); none if `D > r1 + r2 + tol` or `D < abs(r1 - r2) - tol`; one point if `abs(D - (r1 + r2)) <= tol` or `abs(D - abs(r1 - r2)) <= tol`; else two. Points must lie within the angular ranges of arcs.
2. Vertices. Candidate points are taken in this order: curve endpoints in entity order (start, then end; circles have none), then intersection points in pair order, each pair's points ordered by their parameter along curve i (distance from start on a line, counterclockwise angle from `start_angle` on an arc, angle in `[0, 2 * pi)` from +u on a circle), then the ends of overlap stretches. Each candidate maps to the first existing vertex within the tolerance; otherwise it creates a new vertex at its own coordinates. Vertex coordinates never change after creation.
3. Edges. Each curve is split at the vertices that lie on it (within the tolerance), sorted along the curve. A line or arc becomes the pieces between consecutive distinct vertices; a circle with k >= 1 vertices becomes k arcs, and a circle with no vertex becomes one closed edge. Piece endpoints are the vertex coordinates; pieces keep the center and radius of their curve.
4. Overlaps. Two pieces with the same end vertices on the same underlying line, or on circles whose centers and radii agree within the tolerance with midpoints within the tolerance, are one edge: the piece of the entity with the smallest id (byte order) is kept and the other is dropped.
5. Degrees. The degree of a vertex counts edge ends at it (a closed edge counts 2). Open endpoints are found here (section 3.13.3).
6. Bridges. Edges that lie on no cycle of the graph (bridges, which include dangling chains) bound no area and are removed, repeatedly, until none is left.
7. Faces. At each vertex, outgoing half-edges are sorted counterclockwise by the angle of their tangent direction at the vertex in `[0, 2 * pi)` from +u; ties within 1e-9 rad are broken by signed curvature ascending (a straight piece is 0, an arc piece traversed counterclockwise is `+1 / r`, clockwise `-1 / r`). For a half-edge `h` arriving at vertex `w`, the next half-edge of its loop is the outgoing half-edge at `w` that comes just before `twin(h)` in this counterclockwise order. Following `next` traces every loop with its face on the left. A closed edge forms a loop on its own. A closed piece of step 3 (a circle with one vertex, or an arc whose ends meet within the tolerance and that sweeps more than half a turn) is traced with the other edges at its vertex, so it joins that vertex's component, and is then split off into a loop of its own: a `Circle` edge is always alone in its loop (kernel.md section 3.4.2). In a bounded face the loop with the largest area is the outer loop and the others are holes. An arc whose ends meet within the tolerance but that sweeps half a turn or less is dropped as degenerate.
8. Loops with positive signed area are outer boundaries of bounded faces; loops with negative signed area are outer boundaries of connected components seen from outside. Each negative loop becomes a hole of the positive loop with the smallest absolute area, among positive loops of other connected components (after step 6), whose interior strictly contains the negative loop's first vertex (winding number test on the exact curves). A negative loop that no positive loop contains bounds the unbounded face and is discarded.
9. Each positive loop with its holes is a region. Regions with area at most `1e-12` mm^2 are dropped.

**New kinds** (item 14, ADR 0079). Pairs of lines, circles and arcs keep the closed forms of step 1. Every pair with a curve of a new kind, and every curve that can cross itself, follows these rules:

- *Spans.* Each curve is cut, in its own direction, into Bezier spans with positive weights: a line one span of degree 1; a circle, arc, ellipse or elliptical arc rational quadratic spans, a full curve the four quarters from its eccentric angle (or angle) 0, an arc the `ceil(sweep / (pi / 2))` equal parts of its sweep, each with middle weight `cos(h / 2)` for its sweep `h` and middle point `center + (P - center) / cos(h / 2)` for the curve's point `P` at the middle angle; a parabola one quadratic span with middle point `V + (t0 * t1 / (4 f)) w + ((t0 + t1) / 2) m` for its parameters `t0` and `t1` (section 3.20.3); a hyperbola the `ceil(abs(t1 - t0))` equal parts of its parameter range, each a rational quadratic span with middle weight `cosh(h / 2)` and middle point `center + (P - center) / cosh(h / 2)` for the branch's point `P` at the middle parameter; a conic its one span; a B-spline (and a fit spline's form) its Bezier spans by knot insertion (Boehm's algorithm) at each interior knot up to multiplicity `degree`, a periodic one over one period from its first knot.
- *Intersections.* For each pair of curves, `i` is the one whose id is smaller in byte order and `j` the other. A pair's points then do not depend on the order of `entities` (test 382). Each span of `i` is subdivided against each span of `j`, in span order. The two spans' boxes (the axis-aligned boxes of their control points, each grown by `PROFILE_TOLERANCE`) are tested. Disjoint boxes give nothing. When both boxes have a diagonal of at most 1e-3 mm, or after 40 levels, the two spans are a *leaf*, with its parameter interval on `i` and on `j`. Otherwise the span with the larger diagonal (the span of `i` on a tie) is halved at its parameter midpoint by de Casteljau's algorithm in homogeneous coordinates, first half first. Two leaves are *neighbors* when their intervals on `i` touch or overlap and their intervals on `j` do too, the end of a span touching the start of the next one and, on a closed curve, the end of its last span touching the start of its first. A *cluster* is a set of leaves joined by neighbors. Clusters are taken in the order of their first leaves. A cluster's *stretch* on each curve is the union of its leaves' intervals there, one interval (modulo the period on a closed curve). Its *start* is its leaf whose parameter midpoints `(s, t)` give the smallest `norm(C_i(s) - C_j(t))`, the first in leaf order on ties. `C_i` and `C_j` are the exact curves of section 3.20.1. The *distance of a point `p` to `j`* from a parameter `t0` is `norm(p - C_j(t))` after at most 8 Newton steps on `dot(p - C_j(t), C_j'(t)) = 0` from `t0`, a step past an end of an open `j` stopping at that end. Each cluster then goes through these steps:
  1. *Shared stretch.* Take `C_i` at the start, the middle and the end of the cluster's stretch on `i`, each with `t0` the midpoint on `j` of the first leaf in leaf order whose interval on `i` holds its parameter. When all three lie within `PROFILE_TOLERANCE` of `j` and the two segments from the first point to the second and from the second to the third are together longer than `2 * PROFILE_TOLERANCE`, the cluster is a shared stretch from `C_i` at the stretch's start to `C_i` at its end (open issue 29), and gives no point.
  2. *Candidates.* Otherwise, first a *touch candidate*: at most 8 Newton steps from the cluster's start on the tangency system `cross(C_i'(s), C_j'(t)) = 0` and `dot(C_i(s) - C_j(t), C_i'(s)) = 0` (parallel tangents on a common normal). It counts when `s` and `t` end within the cluster's stretches, each extended by `PROFILE_TOLERANCE` divided by the tangent's length, with `norm(C_i(s) - C_j(t)) <= PROFILE_TOLERANCE` and `abs(cross(unit(C_i'(s)), unit(C_j'(t)))) <= 1e-6`. Then a *crossing candidate* for each leaf, in leaf order: at most 8 Newton steps from its parameter midpoints on `C_i(s) - C_j(t) = 0`. It counts when its two points end within `PROFILE_TOLERANCE` of each other and its parameters within the stretches, extended as for the touch. Newton's method stops early after a step of zero, and gives no candidate when its Jacobian's determinant is zero or a parameter is not finite.
  3. *Runs.* The counted candidates, in increasing `s` along the stretch on `i` (the touch candidate first on ties), form runs. A candidate joins the run of the one before it when their points lie within `PROFILE_TOLERANCE` of each other, or when `C_i` at the middle of their two `s` along the stretch lies within `PROFILE_TOLERANCE` of `j` from the middle of their two `t` (the shorter way round on a closed curve). Each run gives one point, `C_i(s)` of its touch candidate when it has one, else of its candidate with the smallest `norm(C_i(s) - C_j(t))`, the first on ties. A point within `PROFILE_TOLERANCE` of an earlier point of the same pair is dropped.

  A transversal crossing gives one point, polished to rounding, at any angle. Where two curves come within `PROFILE_TOLERANCE` of each other, whether they touch, stay apart or cross twice inside that distance, they meet at one point, as a line and a circle do in step 1 (tests 358 and 396). The tangency system's Jacobian is regular at a touch of two curves whose curvatures differ, and the touch candidate converges quadratically to the point of contact. At a contact of higher order, such as a spline's inflection on a line along its tangent or a circle that osculates an ellipse at a vertex, the system is singular or nearly so. Its candidates then spread along the stretch where the curves lie within the tolerance and join one run, which gives one point.
- *Overlaps.* Two curves overlap when they lie on one curve within `PROFILE_TOLERANCE`: ellipse kinds with centers, major axis lines and both radii agreeing (an axis pair named the other way round agrees too), parabolas with vertex and focus agreeing, hyperbolas with center, `major` and `minor_radius` agreeing, conics with equal `rho` and equal control points within the tolerance, their start and end equal or swapped, and B-spline kinds with equal degree, knots and weights and poles within the tolerance. Such a pair is not subdivided. Its shared stretch is measured by the curves' parameters, as for arcs. Curves of other kinds that run together reach step 1 of the clusters above (open issue 29).
- *Self-crossings.* A B-spline kind can cross itself, also inside one span (a cubic loop, test 360). Its spans are first cut into *monotone parts*. A part is monotone when every difference `Q_j - Q_i` (`i < j`) of its control points that is longer than `1e-12` has a positive dot product with the difference of the part's end points. Its tangent is a positive combination of those differences (section 3.20.9). Its points therefore move strictly forward along that direction as its parameter grows, and it cannot cross itself. A span that is not monotone is halved at its parameter midpoint by de Casteljau's algorithm in homogeneous coordinates, and each half is treated the same way, first half first, down to 30 levels, where a part is taken as monotone (a part at a cusp, where the tangent turns back, never becomes monotone). Each pair of the curve's monotone parts `(a, b)` with `a` before `b` in parameter order is intersected as above, with `a` as `i` and `b` as `j` and without step 1: a curve that runs back over itself gives crossings only. A point counts when its two curve parameters `s` and `t` differ by more than `2 * PROFILE_TOLERANCE` divided by the length of `C'(s)`, and it does not lie within `PROFILE_TOLERANCE` of an end point of `a` that lies within `PROFILE_TOLERANCE` of an end point of `b` (the point between neighbors, the closing point of a periodic spline, and the meeting ends of an open spline whose ends meet). Each crossing gives the curve two vertices, one at each parameter, and the finding of section 3.13.3.
- *Order along a curve* (step 2) is the curve parameter: the eccentric angle from `start_angle` for an elliptical arc, from 0 in `[0, 2 * pi)` for an ellipse, the distance of the parameter from `start_parameter` for a parabola and a hyperbola, the Bezier parameter for a conic, and the knot parameter from the first knot for a spline.
- *Pieces* (step 3). A curve with ends is cut into the pieces between consecutive distinct vertices on it. An ellipse or a periodic spline with `k >= 1` vertices gives `k` pieces, and with none one closed edge. A piece of an ellipse kind is an `EllipticalArc`, of a parabola a `Parabola`, of a hyperbola a `Hyperbola`, of a conic, B-spline or fit spline a `Bspline` with the curve's B-spline form and `range` the piece's parameter interval, `None` for a whole open curve. On a periodic spline, `range` starts at the parameter of the piece's first vertex in increasing parameter, taken from the first knot to before the last, and spans the parameter distance to the next vertex. The piece that crosses the first knot therefore ends past the last knot. A closed edge is an `Ellipse`, or a `Bspline` with `range: None` whose `start` and `end` are its point at its first knot. The one piece of an ellipse or periodic spline with one vertex takes the same form once step 7 splits it off, as a circle's piece is a `Circle`. Two pieces overlap (step 4) when they have the same end vertices, lie on two curves that share a stretch by the rules above, and their midpoints agree within the tolerance.
- *Faces* (step 7). The tangent direction at a vertex is the exact curve's derivative there, along the traversal. For a half-edge that leaves the start or end of an open spline, it is the unit of the leg from that end pole to the first pole farther than `1e-12` from it, as section 3.20.3 takes it, also where the derivative is zero because poles repeat. At another point where a B-spline kind's derivative is shorter than `1e-12`, it is the first higher derivative `C^(k)` that is not, in the span the half-edge runs into, negated when `k` is odd and the half-edge runs against the parameter. The signed curvature for ties is `cross(C', C'') / norm(C')^3` along the traversal, and 0 where `C'` is shorter than `1e-12`. A closed piece (an ellipse or periodic spline with one vertex, or a piece whose two ends are one vertex) is traced with the other edges at its vertex and split off into a loop of its own, as a circle's is. It is dropped as degenerate when every control point of its spans lies within `2 * PROFILE_TOLERANCE` of its vertex.
- *Containment* (step 8). The winding number of a loop around a point `p` sums, over its edges and their spans in order, the change of the angle of the vector from `p` to the curve, each span halved until its control points' box excludes `p` and then taken as the angle from its start to its end in `(-pi, pi]`.

Each loop starts with the edge whose entity id is smallest (byte order); if that entity has several edges in the loop, with the one whose start vertex was created first. A loop's edges are oriented in traversal direction: `ProfileCurve::Line` from start vertex to end vertex; `ProfileCurve::Arc` with `ccw` true when traversed counterclockwise; `ProfileCurve::Circle` for a closed edge (a circle with at most one vertex on it), with `ccw` true for an outer loop and false for a hole; since item 14, `EllipticalArc` and `Ellipse` with `ccw` true when traversed with increasing eccentric angle, `Parabola` and `Hyperbola` from their start vertex to their end vertex, and `Bspline` with `forward` true when traversed with increasing parameter. `ProfileEdge::reversed` is true when traversal runs against the entity's direction (section 3.2). Consecutive edges share their vertex coordinates bitwise, and every vertex lies within `PROFILE_TOLERANCE` of each curve through it.

#### 3.13.3 Findings

- `zero_length { entity }`: section 3.13.1.
- `open_endpoint { entity, point, connect }`: a vertex of degree 1 (before bridge removal) is an *open end*: the start or the end of the one curve that ends there, at the vertex. A curve end that lies on another curve's interior (a T-junction) is not open. Open ends are paired: take every pair of open ends of different curves whose distance is at most `CONNECT_DISTANCE`, in order of increasing distance (ties by the lower entity id of the pair in byte order, then that end's point u, then v, then the same for the other end), and use a pair when neither of its ends is used yet. A used pair is one finding: `entity` and `point` are the end of the curve whose id is greater in byte order, and `connect` is `Connection { first: that end, second: the other end, gap: their distance }`, with each end as the `PointRef` `<entity>.start` or `<entity>.end`. Like every result of `build_profile`, this does not depend on the order of `entities`. Every open end not in a used pair is a finding of its own with `connect: None`. So a finding with `connect` stands for two open ends, and one coincident constraint joins them (section 4.3).
- `overlap { entities, start, end }`: each pair of curves with a shared stretch; `entities` sorted by id; `start` and `end` are the stretch's end points in the direction of the first entity (counterclockwise for arcs); for two identical circles both are the point at angle 0 of the circle.
- `self_intersection { entities, point }`: a crossing of a B-spline kind with itself is always one, with the entity twice, `entities: [a, a]` (since item 14). Otherwise chains are the connected groups of curves that share endpoint vertices (an endpoint vertex of both curves; T-junctions and crossings do not link chains; a circle is a chain of its own). A self-intersection is an intersection vertex of two curves of the same chain that is not an endpoint vertex of either curve. Crossings between different chains (a line drawn across a closed shape, two overlapping rectangles) are intentional ways to split regions and are not reported. Overlap stretches are reported as overlaps, not here.

Findings never prevent regions from forming.

#### 3.13.4 Area and centroid

Areas and centroids are exact for lines and arcs (Green's theorem with analytic arc integrals, no polygon approximation). Since item 14 (ADR 0079), they are exact for ellipse kinds and hyperbolas (analytic integrals in the curve parameter), and for parabolas and polynomial B-spline spans (Gauss-Legendre with `ceil(3 * degree / 2)` points per span, exact for their polynomial integrands). For rational spans (conics and B-splines with weights), each integral of a span is the sum of 16-point Gauss-Legendre rules over `2^k` equal parts of its parameter interval, for the smallest `k` from 1 for which the sums for `k - 1` and `k` agree within `1e-13` times the same rule's sum for `k` of the integrand's absolute value, at most `k = 12`. The absolute value keeps the stop rule from running to `k = 12` on an integral that is zero by symmetry, such as a first moment about an axis the span is symmetric about. Sums run in span order and part order. A region's `area` is its outer loop's signed area minus the absolute signed areas of its holes. Its `centroid` is the first moment of the outer loop minus those of the holes, divided by `area`. `ProfileLoop::signed_area` is positive for counterclockwise loops.

#### 3.13.5 Region key

A region's key lists the entities that bound it:

```text
key   = loop *( ";" loop )        first loop is the outer boundary, then one loop per hole
loop  = entry *( "," entry )
entry = [ "~" ] id                id matches [A-Za-z0-9_-]{1,64}
```

- Every edge of a loop contributes the entry `(entity, reversed)`, where `reversed` follows section 3.13.2 (outer loops are traversed counterclockwise and holes clockwise, region on the left). `~` marks a reversed entry.
- Each loop's entries are deduplicated and sorted by entity id (byte order), then unreversed before reversed. Hole loops are sorted by their text (byte order) and follow the outer loop.
- Examples: a counterclockwise rectangle `e-1,e-2,e-3,e-4`; the same rectangle drawn clockwise `~e-1,~e-2,~e-3,~e-4`; with a circle `e-5` inside it `e-1,e-2,e-3,e-4;~e-5`; the disc of that circle `e-5`.
- The orientation markers tell apart regions bounded by the same entities on opposite sides, which is common: the two halves of a circle split by a chord (`e-1,e-2` and `e-1,~e-2`), the lens and the two lunes of overlapping circles.
- `RegionKey::from_str` accepts only canonical text: non-empty loops, valid ids, at most one `~` per entry, entries strictly ascending, holes in non-decreasing text order. Anything else fails with `InvalidRegionKey { text }`. `RegionKey::new` canonicalizes its input; `Display` writes the canonical text.
- Keys survive unrelated edits: moving geometry, editing dimensions, and adding or deleting geometry that does not touch the region leave its key unchanged.

#### 3.13.6 Fingerprint

`RegionFingerprint` is `{area, centroid}`. Its text is `c=<x>,<y>|a=<area>` where each number is the value rounded to 6 decimal places (`(value * 1e6).round() / 1e6`) and written with Rust's `Display` for `f64` (shortest round-trip form, no exponent, no trailing `.0`), with a rounded zero written `0`. Examples: area 4000 and centroid (40, 25) give `c=40,25|a=4000`; area `pi` gives `a=3.141593`; centroid `(-0.0, 1e-7)` gives `c=0,0`. `from_str` accepts exactly this shape with any finite numbers and `area >= 0`; otherwise `InvalidFingerprint { text }`. A `RegionRef` serializes as `{"key": "<key text>", "fp": "<fingerprint text>", "outline": "<loop text>"}`, with `outline` omitted when absent; `Region::reference()` always writes it.

#### 3.13.7 Ordering

Regions are sorted by key text (byte order), then centroid u, then centroid v. Findings are sorted by type in the order `zero_length`, `open_endpoint`, `overlap`, `self_intersection`, then by entity ids (byte order), then point u, then point v (for overlaps, `start`).

#### 3.13.8 Region loop

A region's loop text (`Region::outline()`) lists the entries of its outer loop (`[~]id`, as in the key, section 3.13.5) in traversal order, counterclockwise, with consecutive entries of the same entity and the same flag written once (cyclically, so the last and the first are merged too), as a cyclic sequence rotated so that the text is the smallest of all its rotations in byte order. Examples: the counterclockwise rectangle `e-1,e-2,e-3,e-4`; the same rectangle drawn clockwise `~e-1,~e-4,~e-3,~e-2` (its key is `~e-1,~e-2,~e-3,~e-4`); the rectangle with a corner chamfer line `e-6` between `e-1` and `e-2`, `e-1,e-6,e-2,e-3,e-4`; a rectangle whose top line `e-3` is interrupted by an arc `e-5`, `e-1,e-2,e-3,~e-5,e-3,e-4`.

`RegionLoop::new(entries)` and `RegionLoop::from_str` canonicalize: they merge consecutive equal entries cyclically, then rotate. `from_str` accepts any non-empty comma-separated entries with the entry grammar of section 3.13.5; anything else (an empty text or entry, an invalid id, two `~`, a `;`) fails with `InvalidRegionKey { text }`. `Display` writes the canonical text. Like keys, loops survive unrelated edits: moving geometry and editing dimensions keep them.

### 3.14 Region matching

`match_region(regions, entities, reference)` finds the regions a stored `RegionRef` means in a rebuilt profile ([ADR 0022](../adr/0022-split-regions-keep-their-area.md)). It follows the entities that bounded the region; the area is used only when none of them is left, and to break ties. With the stored fingerprint `(A0, c0)`, the score of a region `(A, c)` is `norm(c - c0) / sqrt(A0) + abs(A - A0) / A0` (when `A0 = 0`, `norm(c - c0) + abs(A - A0)`). An entity is *added* when it is in neither the stored key (outer loop and holes) nor the stored `outline`. The steps run in order; the first that produces a result wins.

1. **Key.** The regions whose key equals the stored key. One: `Resolved { indices: [i], method: Key, successions: [] }`. Several: the one with the lowest score; if the lowest two scores differ by at most `1e-12`, `Ambiguous` with each region tied at the lowest score as its own candidate (`[[i], [j]]`).
2. **Boundary.** An entry `(entity, reversed)` of the stored key's outer loop *survives* when it appears with the same `reversed` flag in the outer loop of some region: that region lies on the same side of the entity as the stored one. The *seeds* are the regions whose outer loop has a surviving entry. When there is at least one seed, the *set* starts with the seeds and grows by *filling*: for every hole of a region in the set whose entities are all added (new geometry drawn inside the region), add the regions drawn inside that hole, which are every region whose outer loop runs along a piece of the hole the other way (an edge of the hole traversed the other way, as defined for *connected* below), then, repeatedly, every region whose outer loop shares a boundary piece of an added entity with a region added this way; then fill the holes of the regions added in turn. One region drawn inside a hole runs along all of it (its entries are the hole's entries with every `reversed` flag flipped); shapes that cross inside a hole, such as two overlapping circles, fill it with all their regions. Holes of the stored key stay holes: their entities are not added, so their regions are never filled in. Two regions of the set are *connected* when one fills a hole of the other, or when they share a boundary piece of an added entity: a loop of one has an edge of that entity whose curve is the curve of an edge of a loop of the other traversed the other way (start and end swapped bitwise, and for an `Arc` edge `ccw` flipped; for a `Circle` edge, equal center and radius with `ccw` flipped; since item 14, for an `EllipticalArc` start and end swapped and `ccw` flipped, for an `Ellipse` equal center, `major` and `minor_radius` with `ccw` flipped, for a `Parabola` or `Hyperbola` start and end swapped, and for a `Bspline` start and end swapped and `forward` flipped, every other field equal bitwise). The set splits into connected components.
   - One component of one region: `Resolved { indices: [i], method: Boundary, successions }`, with the successions below.
   - One component of several regions: every piece is used, as a split face resolves to all its pieces (naming.md section 3.9). The edges on the *outer boundary of the component's union* are the edges of the loops (outer and holes) of its regions that no other region of the component traverses the other way (the test of *connected* above). An edge *keeps the stored boundary* when its entity is in the stored key or the stored `outline`, or when it lies on the line or circle of an edge of such an entity in a loop of the component (a line piece whose two end points lie within `PROFILE_TOLERANCE` of that edge's infinite line, an arc piece whose center and radius agree with that edge's within `PROFILE_TOLERANCE`; an edge of a kind of section 2.12 keeps it only through its own entity): a stretch where two collinear lines overlap belongs to the line with the smaller id (section 3.13.2), whichever region it bounds. When every edge on the outer boundary of the union keeps the stored boundary, the result is `Resolved { indices, method: Coverage, successions: [] }`: new geometry only divided the region, whatever its stored entities were dimensioned to since it was picked. Otherwise it is `Resolved { indices, method: Grown, successions: [] }`: the pieces together reach beyond the stored boundary. The method depends on the arrangement alone, never on the stored area, so the same split gives the same method before and after a dimension edit.
   - Several components: `Ambiguous` with each component as a candidate. A region that keeps a stored entity but is not joined to the others through new geometry (a second rectangle drawn on an extended line) is never added silently.
3. **Fingerprint.** When no stored outer entry survives: the regions with `abs(A - A0) <= 1e-3 * A0` and `norm(c - c0) <= 1e-3 * sqrt(A0)`. One: `Resolved { indices: [i], method: Fingerprint, successions: [] }`. Several: the lowest score with the tie rule of step 1. Features report this match as a guess (features.md section 3.7).
4. **Missing**, with the loss, from the distinct entities of the stored key's outer loop and `entities`: `Deleted` with those that are not in `entities`, sorted by id, when some but not all of them are missing; `Redrawn` when none of them is in `entities`; `Open` when all of them are.

**Successions** (step 2 with one region). Let `C` be the matched region's loop (section 3.13.8) and `O` the stored `outline`, each a cyclic sequence of entries compared by entity id. An entity of `O` that is absent from `C` is *removed*; an entity of `C` that is added is *new*; the others *survive*. Replacements are found first, then extensions among the new entities no replacement uses.

- *Replacement.* For two surviving entities `a` and `b` that follow each other among the surviving entities of `C` (`b` the next survivor after `a` in traversal order, cyclically), compare the run of `O` strictly between `a` and `b` with the run of `C` strictly between them. When the old run is exactly one removed entity `m`, and the new run is not empty and made only of new entities, `m` was replaced: `Succession { entity: m, now: the new run in traversal order }`. A removed entity gets one succession: when `m` occurs more than once in `O` (a line another curve interrupted) and several pairs replace its pieces, `now` lists the entities of their runs, each once, the runs ordered by where `a` stands in the text of `C`. When `a` or `b` occurs more than once in `O` or in `C` (a line interrupted by another curve), no replacement is inferred between them, because the runs are not determined.
- *Extension.* A new entity `n` next to a surviving entity `s` in `C` continues `s` when both are lines and both end points of every edge of `n` in the matched region's outer loop lie within `PROFILE_TOLERANCE` of the infinite line through an edge of `s` in that loop, or when both are arcs whose edges' centers and radii agree within `PROFILE_TOLERANCE`. Further new entities chain the same way: next to the last one in the chain, on the same line or circle as `s`. `Succession { entity: s, now: [s, then the chained entities in traversal order of C starting after s] }`; one succession per `s`, with the chains on both of its sides.
- Without a stored `outline` (a reference written before file format version 2), no replacement is inferred: the stored key does not say where a removed entity was, so a deletion plus an unrelated addition (a bevel deleted and a chamfer drawn at another corner, test 232) would read as a replacement and a reference to the deleted entity's face would silently follow to the new one. Such a reference is reported lost instead, with the new face offered as a candidate that keeps a face of the lost element, and Keep these regions stores the outline. Extensions apply as above: the geometry confirms them.

Successions are sorted by `entity`. They exist only while the stored reference is older than the sketch edit: a reference written by `Region::reference()` after the edit matches by key.

Matching uses only the arguments, and treats `entities` as a set. Indices refer to the `regions` slice. Each call builds one map from every edge of every region's loops, keyed by its entity and the bit patterns of its end points (of its center and radius for a `Circle` edge, of its center, `major` and `minor_radius` for an `Ellipse` edge), to its region, and visits regions in index order; the twin of an edge is found by one lookup with the end points swapped, so step 2 is linear in the number of edges (section 5.1).

### 3.15 Contracts with other crates (informative)

- `partsmith-features` (sketch feature): computes the placement (section 3.1), evaluates `driving_dimensions()`, calls `NativeSolver.solve`, then `build_profile(&result.entities)`. Its sketch output carries the placement, the `SolveResult` and the `Profile`. Feature build is pure, so solved geometry is not written back into the document by recompute. It reports `SketchError`, `SolveIssue` and `ProfileFinding` with `render`, `fixes` and the detail of section 4, with a `MessageContext` made of the sketch's label, the sketch, the solve result, the evaluated dimension values and the document units.
- `partsmith-features` (profile consumers such as extrude and revolve): store the `RegionRef`s that `Region::reference()` writes, resolve them with `match_region(regions, entity ids, reference)` (features.md section 3.7), pass the successions of a `Boundary` match to naming as `added_successions` of their lateral faces, which naming keeps apart from merge aliases (naming.md section 3.6.2), build the union of the resolved regions with `union_regions` (section 3.19), and pass the curves of each loop of the union to kernel `make_profile` (kernel.md section 3.4.2) in sketch coordinates, on the kernel `Plane` with the placement's `origin`, `normal` and `x_axis` (kernel plane coordinates `(x, y)` are sketch `(u, v)`). A `ProfileCurve::Line` becomes `PlanarCurve::Line`, a `Circle` becomes `PlanarCurve::Circle`, and an `Arc` becomes `PlanarCurve::Arc` with its `center` and `radius`, passed with `start` and `end` swapped when `ccw` is false (kernel arcs always run counterclockwise). Lines and arcs are exact curves; `ccw` is relative to the sketch normal. Since item 14, each variant of section 3.20.10 becomes the `PlanarCurve` of the same name (kernel.md section 2.5): an `EllipticalArc` with `start` and `end` swapped when `ccw` is false, a `Parabola` and a `Hyperbola` with their points, and a `Bspline` with its degree, poles, weights, knots grouped into distinct values with their multiplicities, `periodic` and `range`, without its `start`, `end` and `forward`, which the kernel takes from its neighbors (features.md section 3.7).
- `partsmith-features` (chain consumers, from M2): store the `ChainRef`s that `Chain::reference()` writes, resolve them with `match_chain(entities, reference)` (features.md section 3.16), and pass each chain's edges to the kernel in sketch coordinates, each curve converted as for profiles above. The kernel call that builds a wire from them comes with the sweep's spec (M2 item 18).
- `partsmith-engine`: owns `NativeDragSession`s per open sketch drag, sends each frame result as an event, and commits the last frame's entities as one edit when the drag ends.
- `partsmith-protocol`: embeds `SketchParams`, `SolveResult`, `DragTarget`, `Profile` and their parts, and inherits their JSON Schema.

### 3.16 Reserved references

Three names refer to the sketch's own origin and axes. They are fixed constants, not stored entities: they never appear in `entities`, have no parameters and take no degrees of freedom.

| Name | Used as | Geometry (constants) |
| --- | --- | --- |
| `origin` | a point reference, bare (no role) | the point (0, 0) |
| `x_axis` | a line | the infinite line through (0, 0) along +u: `a = (0, 0)`, `b = (1, 0)` |
| `y_axis` | a line | the infinite line through (0, 0) along +v: `a = (0, 0)`, `b = (0, 1)` |

1. **Ids.** No entity or constraint id may be `origin`, `x_axis` or `y_axis`; validation fails with `ReservedId` (section 3.4, step 1).
2. **Where they are accepted.** `origin` is accepted in every point field, including the `fix` target (two rows that always hold, so diagnosis reports such a `fix` as redundant). `x_axis` and `y_axis` are accepted in every line field whose rows use only the infinite line: the `point_on_object` curve, the `lines` of `parallel`, `perpendicular`, `collinear` and `angle`, the line of a `tangent` with a circle or arc (since M2 item 14, with a curve of any kind a `tangent` takes, section 3.4), the `symmetric` line, and the line of a point-to-line `distance`. Since M2 item 15 they are also accepted as the `line` of a `symmetric_curves` and the `curve` of a `refraction` (section 3.22.1).
3. **Rejected uses.** Every other use fails validation with `ReservedMisuse { constraint, type_name, reference }`: `origin` with a role (`origin.start`, `origin.end`, `origin.center`); `origin` in a line or curve field; an axis in a point field (including `fix`); an axis where a constraint needs a segment's ends or length (`horizontal` and `vertical` with `line`, `equal`, `midpoint`, `distance` with `line` alone, `horizontal_distance` and `vertical_distance` with `line`); an axis where a circle or arc is needed (`concentric`, `radius`, `diameter`, and the second curve of a `tangent` whose first curve is a line or axis). Since M2 item 15 they are also rejected in: the `points` of a `refraction` (`origin`, which is no line's end); every `curves` and `curve` field of item 15 but `refraction`'s (an axis has no ends, center or knots); and the `pole` of a `weight`. The distinctness rules of section 3.4 treat each reserved name as its own entity: `parallel [x_axis, x_axis]` and `coincident [origin, origin]` fail with `SameEntity`.
4. **Rows.** In the rows of section 3.6.5, `origin` contributes the constant point (0, 0) and an axis its constant `a`, `b` and `d = b - a`. Constants have no Jacobian columns. An axis has no endpoints, so it offers no touch-point candidate of its own (section 3.6.4); `origin` is identified with other point references through `coincident` like any point reference. For the angular scale `S`, an axis takes the size of the other entity, or 1 when both are axes (section 3.6.3).
5. **Components and substitution.** Reserved names link nothing (section 3.7.1) and `referenced_entities()` leaves them out. A constraint that references only reserved names belongs to no component, never moves geometry, and never makes `failed` true. A `coincident` with `origin`, and a `horizontal` or `vertical` in the points form with `origin`, freezes the other point's matching parameter classes at 0 (section 3.7.3).
6. **Diagnosis.** A row without parameters is a zero row and therefore dependent (section 3.8): its constraint is redundant when the row's residual is at most `CONFLICT_TOLERANCE` and conflicting otherwise. So `perpendicular [x_axis, y_axis]` is redundant and `parallel [x_axis, y_axis]` is conflicting. Entity states count entities only.
7. **Measured values.** Section 3.10 applies with the constants; for example `distance e-1 to y_axis` measures `abs(u)` of e-1, and `angle [x_axis, L]` measures the direction of L from +u, modulo pi.
8. **Drag and accessors.** Reserved names are not drag targets (`UnknownDragTarget`, section 3.9). `SketchParams::point` returns `[0.0, 0.0]` for `origin` and `None` for `x_axis` and `y_axis`; `SketchParams::entity` never returns a reserved name.
9. **JSON.** Reserved names are written like any reference: `"origin"` as a `PointRef` string, `"x_axis"` and `"y_axis"` in line fields (examples in section 2.5). The JSON Schema is unchanged: the names already match the `PointRef` pattern and `Id`.

### 3.17 Mirrored drawing

On a face that turned over, a face sketch keeps a right-handed placement, so its drawing lies mirrored across the sketch's x axis; "Turn the drawing back" stores the drawing mirrored (features/sketch.md, [ADR 0023](../adr/0023-frames-live-on-the-model.md)). Negating `v` alone is not enough: signed dimensions and angles, the direction of arcs and the orientation of region entries depend on handedness. These functions give the mirrored sketch, in which every constraint holds exactly when it held before, so solving it gives the mirror of what solving the original gives (tests 248 and 249).

`SketchParams::mirrored()` maps every coordinate `(u, v)` to `(u, -v)` and rewrites what depends on handedness:

- **Points, lines and circles.** A point's `position`, a line's `start` and `end` (a line keeps which end is its start) and a circle's `center` are mirrored; the radius is unchanged.
- **Arcs.** The `center` is mirrored, the radius kept, and `start_angle` and `end_angle` become `-end_angle` and `-start_angle`: the mirrored arc runs counterclockwise again, from the mirror of the old end to the mirror of the old start. So every point reference `<arc>.start` becomes `<arc>.end` and every `<arc>.end` becomes `<arc>.start`, in every field of every constraint (`mirrored_point`).
- **The kinds of section 2.12** (item 14). An ellipse: `center` mirrored, and its axes swapped to keep both axis roles at their points: the new `major` is `minor_radius` times the mirror of `n` (section 3.20.1) and the new `minor_radius` is `norm(major)`. Every `<ellipse>.major` becomes `.minor` and every `.minor` becomes `.major`. An elliptical arc: the same, with `start_angle` and `end_angle` becoming `pi / 2 - end_angle` and `pi / 2 - start_angle`, and `.start` and `.end` swap too. A parabola: `vertex` and `focus` mirrored, `start_parameter` and `end_parameter` negated, roles kept. A hyperbola: `center` and `major` mirrored, `minor_radius` kept, parameters negated, roles kept. A conic: its three points mirrored, `rho` kept. A `fixed_spline`: its poles mirrored. A `bspline` and a `fit_spline` change nothing of their own: their points are mirrored as point entities. Mirroring twice gives an ellipse or elliptical arc back within `1e-12` relative to its size, not bitwise (`norm` rounds).
- **`vertical_distance`.** The points form `[P, Q]` becomes `[Q', P']` (each with `mirrored_point` applied); the line form on `L` becomes the points form `[L.end, L.start]`. The expression and `driving` are kept, so `v(Q) - v(P) = value` holds again.
- **`angle`.** `[L1, L2]` becomes `[L2, L1]`, so the counterclockwise angle from the first line to the second is the value again.
- Since M2 item 15, every type of section 2.5's item 15 list keeps its type, fields, value and order, with `mirrored_point` applied to its point references (section 3.22.6).
- Every other constraint keeps its type, fields and order, with `mirrored_point` applied to its point references. Rows with a side or a sign (`point_on_object` on a line, `parallel`, `tangent`, `collinear`, `symmetric`, `distance` from a point to a line) hold on the mirror because their zero sets are symmetric, and the warm-start choices of section 3.6.3 are taken from the mirrored geometry.

Ids, entity and constraint order, expressions, construction flags and the plane are unchanged. Mirroring twice gives the input, except that a `vertical_distance` in line form comes back in points form on the line's start and end, which means the same, and that an ellipse or elliptical arc comes back within `1e-12` relative to its size (item 14).

`SketchParams::mirrored_point(point)` swaps `.start` and `.end` for an arc of this sketch (since item 14, for an elliptical arc too, and `.major` and `.minor` for an ellipse or elliptical arc) and returns every other point reference (a point entity, a line end, a center, `origin`, an id the sketch does not have) unchanged. Features apply it to the point references they store outside the sketch, such as a hole's `points`.

`SketchParams::mirrored_region(region)` gives the reference of the same region in the mirrored sketch's profile. Mirroring reverses the orientation of every loop, and each loop is traced again counterclockwise (outer) or clockwise (holes):

- **Key.** An entry of a line flips its `~`; an entry of an arc or a circle keeps it (the mirrored arc's own direction is reversed too). Since item 14, an entry of an ellipse or elliptical arc keeps it, as an arc's does, and an entry of a parabola, hyperbola, conic or spline flips it, as a line's does: those keep their own direction under the mirror. Each loop is sorted again and the holes are sorted again (section 3.13.5). An entry whose entity the sketch does not have keeps its flag.
- **Outline.** The entries are flipped the same way and their order reversed, then the loop is rotated to its canonical form (section 3.13.8).
- **Fingerprint.** The area is kept and the centroid's `v` negated.

So `match_region` finds each mirrored reference in the mirrored profile by its key (test 250).

`SketchParams::mirrored_chain(chain)` gives the reference of the same chain in the mirrored sketch (M2, [ADR 0059](../adr/0059-curve-chains-and-the-region-union-in-the-sketch-crate.md)). Mirroring keeps the order in which a chain runs. The mirrored chain starts at the mirror of the old start:

- **Key.** The entries keep their order. An entry of a line keeps its `~`, because a mirrored line keeps which end is its start. An entry of an arc or a circle flips its `~`, because the mirrored arc or circle runs the other way round. Since item 14, an ellipse or elliptical arc entry flips like an arc's, and a parabola, hyperbola, conic or spline entry keeps its `~` like a line's. An entry whose entity the sketch does not have keeps its flag.
- **Fingerprint.** The `v` of the start and of the end is negated. The length is kept.
- **Closed.** Kept.

With these rules, `build_chain` builds each mirrored chain on `mirrored()`'s entities. Its edges are the mirrors of the original's (test 281).

### 3.18 Chains (M2)

A chain holds the curves a feature uses as a path or as an open profile: sweep paths (M2 item 18, wave 2), ribs and webs (item 28, wave 3) and thin-wall extrudes (item 29, wave 3), each through features.md section 3.16 ([ADR 0059](../adr/0059-curve-chains-and-the-region-union-in-the-sketch-crate.md)). A chain is a list of non-construction lines and arcs in order, each ending where the next one starts within `PROFILE_TOLERANCE`, or one circle alone. It is open or closed. Whether a feature takes open chains, closed chains or several, and what it builds from them, is set by that feature's own spec. Since M2 item 14, a chain may hold every curve kind with ends (section 3.20.10, [ADR 0079](../adr/0079-conic-and-spline-pieces-intersections-areas-and-lengths.md)): lines, arcs, elliptical arcs, parabolas, hyperbolas, conics and open splines of the three kinds, in order, or one closed curve alone, a circle, an ellipse or a periodic spline. Whether a feature takes a kind is its own spec's: wave 2's sweep refuses spline and conic paths until wave 4 (track 4A).

#### 3.18.1 Chain key

```text
chain = entry *( "," entry )      entries in chain order, from the start
entry = [ "~" ] id                id matches [A-Za-z0-9_-]{1,64}
```

- Each entry is a `KeyEdge` (section 2.7): the entity, and whether the chain runs against the entity's own direction (section 3.2). A circle's own direction is counterclockwise. `~` runs it clockwise.
- Entries keep the chain's order. They are not sorted, and the text is not rotated, also for a closed chain: a closed chain starts at the start of its first entry. An entity appears at most once.
- `ChainKey::from_str` accepts exactly this grammar with each entity named at most once. Anything else fails with `InvalidChainKey { text }`, with `text` the input: an empty text or entry, an invalid id, two `~`, a `;` or a space, or an entity named twice, with or without `~`. `ChainKey::new` fails with `InvalidChainKey { text: "" }` for no entries, and with `InvalidChainKey { text }` holding the text of its entries for an entity named twice. `Display` writes the entries joined by `,`, each reversed entry with its `~`.
- `ChainKey` serializes as its text, with the JSON Schema `{"type": "string", "pattern": "^~?[A-Za-z0-9_-]{1,64}(,~?[A-Za-z0-9_-]{1,64})*$"}`. The pattern does not check that each entity is named once. `from_str` checks that.
- `reversed()` gives the entries in reverse order, each with its flag flipped: `e-1,~e-2,e-3` gives `~e-3,e-2,~e-1`. Reversing twice gives the key back.
- A key names its curves by their entity ids, never by a position in the arrangement or in a list. It survives every edit that keeps those entities: moving geometry, editing dimensions, and adding or deleting other entities.

#### 3.18.2 Building a chain

`build_chain(entities, key)` works on the entities as given (callers pass `SolveResult::entities`, as for `build_profile`). The result does not depend on their order. An entry names its entity by id. An entry's *traversal start* and *traversal end* are its entity's start and end point (section 3.2: a line's `start` and `end`, an arc's start point and end point; since item 14 the `start` and `end` of section 3.20.1 for the other kinds with ends), swapped when the entry is reversed. These checks run in this order. The first that fails gives the loss:

1. **Deleted.** The entities of the key that `entities` does not have give `Deleted { entities, all }`, sorted by id, with `all` true when it has none of them.
2. **Each entry, in chain order.** A point, or a circle in a key of more than one entry, gives `NotCurve { entity, kind }`. Since item 14, so does an ellipse or a periodic spline in a key of more than one entry, and since item 27 a text. An entity whose `construction` is true gives `Construction { entity }`. A zero-size entity by the rule of section 3.13.1 gives `ZeroLength { entity }`: a line with `norm(end - start) <= PROFILE_TOLERANCE`, a circle or arc with `radius <= PROFILE_TOLERANCE`, or an arc with `radius * sweep <= PROFILE_TOLERANCE`, and since item 14 a curve of another kind that section 3.13.1 calls zero-size. All three checks run on one entry before the next entry.
3. **Connection.** For each two consecutive entries `a` and `b`, the traversal end of `a` must lie within `PROFILE_TOLERANCE` (Euclidean distance) of the traversal start of `b`. The first pair that does not gives `Disconnected { end, start, gap }`: `end` is the point reference of `a`'s traversal end (`<a>.end`, or `<a>.start` when `a` is reversed), `start` that of `b`'s traversal start, and `gap` their distance in mm.
4. **Closed.** A chain of lines and arcs is closed when the traversal end of its last entry lies within `PROFILE_TOLERANCE` of the traversal start of its first entry. One arc alone whose ends meet is closed too. A chain of one circle is closed. Every other chain is open. Being open is not a loss. Since item 14 the same holds for every kind with ends, one curve alone whose ends meet included (an elliptical arc or an open spline), and a chain of one ellipse or periodic spline is closed.
5. **Junctions.** There is one junction for each two consecutive entries in chain order, and for a closed chain of lines and arcs a last one from the last entry to the first (for one closed arc, from the arc to itself). A chain of one circle has none. Since item 14 the same holds for curves of every kind with ends, and a chain of one ellipse or periodic spline has none. The tangents are taken on the entities' own geometry: for a line, `unit(end - start)`; for an arc at its point `p` with center `c` and radius `r`, `(-(p.v - c.v), p.u - c.u) / r`; since item 14, for any other kind the unit of the exact curve's derivative at its start or end, in its own direction (section 3.20.1), and for an open spline the unit of the leg between its end pole and the first pole farther than `1e-12` from it (section 3.20.3), in its own direction, which also holds where poles repeat and the derivative is zero. Each is negated when its entry is reversed. With `t_in` the arriving entry's tangent at its traversal end and `t_out` the leaving entry's tangent at its traversal start, `turn = atan2(cross(t_in, t_out), dot(t_in, t_out))`, in (-pi, pi]. A junction is tangent when `abs(turn) <= ANGULAR_TOLERANCE` (`partsmith_model::ANGULAR_TOLERANCE`, 1e-9 rad).
6. **Turning back.** The first junction in order with `abs(turn) >= pi - ANGULAR_TOLERANCE` gives `TurnsBack { entities: [arriving entity, leaving entity], point }`, with `point` the junction's point.
7. **Crossings.** For each two entries `i` and `j` with `i` before `j` in chain order, their curves meet by the rules of section 3.13.2 step 1, each curve extended by the tolerance at its ends and on its angular range. Shared stretches are measured on the curves as drawn, not extended, as the arrangement measures overlaps (section 3.13.2 step 1). A meeting point counts when it lies farther than `PROFILE_TOLERANCE` from every junction point the two entries share: consecutive entries share one, the last and the first entries of a closed chain share its closing junction, and the two entries of a closed chain of two share both. A shared stretch longer than `PROFILE_TOLERANCE` always counts. Since item 14, a pair with a curve of a new kind meets by section 3.13.2's rules for new kinds (spans, intersections and overlaps, with the curves' ranges extended as there), and each entry of a B-spline kind is also paired with itself (`j = i`, before its pairs with later entries) and meets itself by section 3.13.2's self-crossings, each crossing counting at the lower of its two parameters. The first pair that has one, in order of `i` then `j`, gives `Crosses { entities: [entity i, entity j], point }`. `point` is the first counting point in order of its parameter along entity `i` (section 3.13.2 step 2 orders intersection points the same way), or, for a pair with only a shared stretch, the stretch's start in the direction of entity `i`.

When every check passes, the chain is:

- **Edges.** One `ProfileEdge` per entry, in chain order, with the entry's `entity` and `reversed`, oriented along the chain: a line gives `ProfileCurve::Line` from its traversal start to its traversal end; an arc gives `ProfileCurve::Arc` with the entity's center and radius from its traversal start to its traversal end, with `ccw` true when the entry is not reversed; a circle gives `ProfileCurve::Circle` with its center and radius, with `ccw` true when the entry is not reversed. One arc alone whose ends meet (step 4) gives one `ProfileCurve::Circle` edge with the arc's center and radius, with `ccw` true when the entry is not reversed. Since item 14, the other kinds give the edges of section 3.13.2's pieces for the whole curve: an elliptical arc an `EllipticalArc` and an ellipse an `Ellipse`, with `ccw` true when the entry is not reversed; a parabola a `Parabola` and a hyperbola a `Hyperbola` from the traversal start to the traversal end; a conic or a spline of any kind a `Bspline` with the curve's B-spline form, `range: None` and `forward` true when the entry is not reversed. A periodic spline's `start` and `end` are its point at its first knot. One elliptical arc alone whose ends meet gives one `Ellipse` edge, as an arc gives a circle. Then each edge's end is set to the start of the next edge. The last edge of a closed chain of two or more lines and arcs ends at the first edge's start. Consecutive edges share their coordinates bitwise, as the loops of a profile do (section 3.13.2). The first edge's start, and an open chain's last end, are the entities' own points.
- **Junction points.** Each junction's `point` is the start of its leaving edge. The one junction of a closed arc lies at the arc's traversal start, and since item 14 that of any one closed curve with ends at its traversal start.
- **Length.** The sum of the entities' own lengths: a line's `norm(end - start)`, an arc's `radius * sweep` and a circle's `2 * pi * radius`. Since item 14, every other kind's length is the integral of `norm(C'(t))` over its parameter interval, computed on its spans (section 3.13.2) as section 3.13.4 integrates rational spans: 16-point Gauss-Legendre over `2^k` equal parts, `k` from 1 until two sums agree by section 3.13.4's stop rule, at most `k = 12`. The chain's `length` and the `l=` of its fingerprint use it (ADR 0079, reviewed at the M2 gate).
- **Ends.** `start()` is the first edge's start, and `end()` the last edge's end. A chain of one circle entity starts and ends at `center + (radius, 0)`, of one ellipse at its point at eccentric angle 0, and of one periodic spline at its point at its first knot. A chain of one closed arc starts and ends at the arc's traversal start, and since item 14 so does a chain of one closed curve of another kind with ends. `start_tangent()` and `end_tangent()` are the tangents of step 5 at the chain's start and end. For a circle they are `(0, 1)`, or `(0, -1)` when its entry is reversed. For an ellipse they are its `n` (section 3.20.1). For a periodic spline they are the unit of its derivative at its first knot or, where that derivative is shorter than `1e-12`, the unit of its first higher derivative that is not (section 3.13.2). Each is negated when its entry is reversed.
- `is_smooth()` is true when every junction is tangent, and for a chain without junctions.

The same entities and key give a bitwise equal chain, whatever the order of `entities`.

#### 3.18.3 Matching a stored chain

`match_chain(entities, reference)` runs the checks of section 3.18.2 on `reference.key`, with one more after step 4: when `reference.closed` is true and the chain is not closed, the result is `Missing` with `Disconnected { end, start, gap }`, where `end` is the traversal end of the last entry, `start` the traversal start of the first, and `gap` their distance. Any other failing check gives `Missing` with its loss. Otherwise the result is `Resolved { chain, successions: [] }`. A stored open chain whose ends the user joined resolves as a closed chain.

The fingerprint never chooses curves: a chain one of whose entities is gone is lost, even when other curves now run where it ran ([ADR 0021](../adr/0021-resolve-references-by-meaning.md)). It describes a lost chain in repairs and ghosts: where it started and ended, and how long it was. `successions` stays empty until M2 item 25 (sketch modify tools, wave 3). Item 25's ADR amends ADR 0022 and says how a chain follows an entity that a trim, a split or an extend replaced. Until then a chain whose entity was replaced is `Deleted`.

#### 3.18.4 The chain through a pick

`chain_through(entities, seed)` gives the chain a host stores when the user picks one curve for a chain field. The engine calls it. The protocol route comes with the first chain field (the sweep, M2 item 18, with item 32's path selection kind).

- The *curves* are the non-construction lines, arcs and circles of `entities` that are not zero-size (section 3.13.1), and since item 14 the non-construction curves of every other kind but `text` that are not zero-size. The *ends* are the start and end points of the curves that have ends. An end is *at* a point when it lies within `PROFILE_TOLERANCE` of it. The interior of a curve is never an end. A curve that passes through a point does not count there.
- When `seed` is not one of the curves, the result is None. A circle seed, and since item 14 an ellipse or periodic spline seed, gives the key of that curve alone, not reversed.
- Otherwise the chain starts as the seed, not reversed. **Forward:** at the traversal end of the last entry, list the ends at that point other than the last entry's own traversal end. When exactly one is listed and it is the traversal start of the first entry, the chain is closed and the walk stops. When exactly one is listed and its curve is not in the chain yet, that curve is appended, reversed when the listed end is its own end point, and the walk goes on. Otherwise the walk stops. **Backward**, for a chain that did not close: at the traversal start of the first entry, list the ends at that point other than the first entry's own traversal start. When exactly one is listed and its curve is not in the chain yet, that curve is prepended, reversed when the listed end is its own start point, and the walk goes on. Otherwise it stops.
- The result is the key of the chain in chain order. It runs in the seed's own direction. `build_chain` can still fail on it (`TurnsBack` or `Crosses`). The host then reports the loss instead of storing the chain.

#### 3.18.5 Fingerprint and reference

`ChainFingerprint` is `{start, end, length}`. Its text is `s=<u>,<v>|e=<u>,<v>|l=<length>`, with each number rounded to 6 decimal places and written as section 3.13.6 writes region fingerprints (Rust's `Display` for `f64`, a rounded zero written `0`). Example: the chain of `e-1,e-2,e-3` in test 267 gives `s=0,0|e=50,40|l=85.707963`. `from_str` accepts exactly this shape. Each number is a finite plain decimal `-?[0-9]+(\.[0-9]+)?`, with no exponent and no `+`. The length has no sign. A `-0` reads as 0. Anything else fails with `InvalidChainFingerprint { text }`. `ChainFingerprint` serializes as its text, with the JSON Schema `{"type": "string", "pattern": "^s=-?[0-9]+(\\.[0-9]+)?,-?[0-9]+(\\.[0-9]+)?\\|e=-?[0-9]+(\\.[0-9]+)?,-?[0-9]+(\\.[0-9]+)?\\|l=[0-9]+(\\.[0-9]+)?$"}`. `Chain::fingerprint()` holds the unrounded values, as `Region::fingerprint()` does.

A `ChainRef` serializes as `{"key": "<key text>", "fp": "<fingerprint text>"}`, followed by `"closed": true` for a closed chain. A member it does not know is a deserialization error. `Chain::reference()` writes the chain's key, its fingerprint and its `closed`.

### 3.19 Region union (M2)

`union_regions(regions)` builds the union of regions of one profile. features.md section 3.7 turns it into the kernel faces that extrude and revolve sweep. It moved here from `partsmith-features` with no change in behavior ([ADR 0059](../adr/0059-curve-chains-and-the-region-union-in-the-sketch-crate.md)). These rules are the ones that features.md section 3.7 stated before the move.

The union of the given regions drops the boundary pieces that two of them share. The remaining pieces are chained into the outer loops and holes of the union (for example, a rectangle-with-hole region plus the disc filling the hole is the whole rectangle). Each remaining piece keeps the sketch entity id it came from, which names the face it generates. Consecutive pieces of a loop (the last and the first included) that come from the same entity and continue the same line or circle are then merged into one curve: the pieces of a line become one segment and the pieces of an arc or circle one arc. This applies to every loop of the union, also to a single region whose side other curves split into pieces. Only a loop made of that one entity all the way round becomes the whole circle; otherwise a merged curve never ends where it starts. Where the union's boundary touches itself at a point of a circle (a circle touching another curve, with selected regions around it on both sides), the boundary runs round the circle between two visits to that point. Merging stops before that run would close. The circle keeps two or more arcs there. Pieces of one entity with another piece between them stay separate. The union is built in the sketch plane. No lateral face is then generated from a shared boundary. A union of regions split by a line gives one lateral face per entity, as the single region covering the same area does (naming.md section 3.6.2).

The steps, which the regions of one `build_profile` always pass:

1. **Pieces.** Every edge of every given region's loops, in the order of `regions`, each region's outer loop before its holes, each loop in its edge order. Each piece knows its region's position in `regions` and the piece that follows it in its own loop.
2. **Twins.** A piece's twin is the first piece, in the order of step 1, of the same entity whose curve is the piece's curve run the other way, compared exactly: the bit patterns of every coordinate and radius, with `-0` equal to `0`. For a line, start and end are swapped. For an arc, start and end are swapped and `ccw` is flipped. For a circle, `ccw` is flipped. Since item 14 ([ADR 0079](../adr/0079-conic-and-spline-pieces-intersections-areas-and-lengths.md)), as in section 3.14: for an `EllipticalArc`, start and end are swapped and `ccw` is flipped; for an `Ellipse`, `ccw` is flipped; for a `Parabola` or a `Hyperbola`, start and end are swapped; for a `Bspline`, start and end are swapped and `forward` is flipped, with `range` unchanged. Every other field compares by its bit patterns too. A piece is never its own twin.
3. **Parts.** Regions are joined when a piece of one has its twin in the other. Joined regions form one part. Each part is named by its region with the lowest position.
4. **Tracing.** Each piece without a twin that no loop holds yet starts a loop, in the order of step 1. From a piece, the next piece of the union is its loop successor. While that successor has a twin, the next candidate is the twin's loop successor, at most as many times as there are pieces. The loop closes when it comes back to its starting piece.
5. **Merging.** Each traced loop is merged by the rules above. Two pieces continue each other when they come from the same entity with the same `reversed` flag and the next one starts exactly where the first ends (equal coordinates): two lines, or two arcs with equal center, radius and `ccw`. A run of continuing pieces grows into one line or arc. It never grows to end where it starts. A loop in which every piece continues the one before it is one entity all the way round: when its first piece is an arc, it becomes a `Circle` with that arc's center, radius and `ccw`. The merged loop starts at the first piece that does not continue the piece before it. A loop without merges keeps its order.

   Since item 14 ([ADR 0079](../adr/0079-conic-and-spline-pieces-intersections-areas-and-lengths.md)), pieces of the new kinds continue each other by the same rule: two `EllipticalArc` pieces with equal center, `major`, `minor_radius` and `ccw`, which merge into one from the first's start to the last's end, and all the way round into an `Ellipse` with their `ccw`; two `Parabola` or two `Hyperbola` pieces with equal defining fields; two `Bspline` pieces with equal degree, poles, weights, knots, periodic and `forward`, the next starting exactly where the first ends (equal coordinates, as for lines and arcs), which merge into one piece from the first's start to the next's end. Its range runs from the first's lower end to the next's upper end when `forward`, and from the next's lower end to the first's upper end otherwise, with the next piece's range moved by one period on a periodic curve where that makes it adjoin the first's. It is `range: None` when it is the whole open curve, from the first knot to the last, and a run all the way round becomes one `Bspline` with `range: None` and `start` and `end` the curve's point at its first knot. The union of regions that a line splits out of an ellipse or a spline then still gives one lateral face per entity.
6. **Outer loops and holes.** A merged loop with positive signed area is its part's outer loop. Any other is a hole of its part.
7. **Result.** One `UnionPart` per part, in the order in which the parts' outer loops were traced, each with its holes in the order they were traced.

`union_regions` fails with `UnionError` only for regions that are not faces of one arrangement: a piece that step 4 reaches twice before its loop closes, a successor search that runs out, a second outer loop in one part, or a hole in a part without an outer loop. No list of regions from one `build_profile` fails. An empty list gives no parts.

### 3.20 Entities of format version 3 (M2)

The contracts of section 2.12 ([ADR 0066](../adr/0066-sketch-entities-of-format-version-3-operations-and-display-polylines.md)). Each subsection names the item whose spec step fills in what it leaves open, before that item's code. Until an item lands, a record of its kind fails to deserialize as an unknown `type` (section 3.3, test 5).

#### 3.20.1 Geometry and direction

With `u = unit(major)`, `n = (-u.v, u.u)` (`u` turned counterclockwise by a quarter turn), `a = norm(major)` and `b = minor_radius`:

| Kind | Point at parameter `t` | Own direction | Points (role) |
| --- | --- | --- | --- |
| `ellipse` | `center + a cos(t) u + b sin(t) n`, `t` in `[0, 2 pi)` | counterclockwise (increasing `t`) | `center`, `major`, `minor` |
| `elliptical_arc` | the same, `t` from `start_angle` to `start_angle + sweep`, `sweep = (end_angle - start_angle).rem_euclid(2 * pi)` | start to end | `start`, `end`, `center`, `major`, `minor` |
| `parabola` | `vertex + (t^2 / (4 f)) w + t m`, with `f = norm(focus - vertex)`, `w = unit(focus - vertex)`, `m = (-w.v, w.u)`; `t` from `start_parameter` to `end_parameter` | start to end | `start`, `end`, `vertex`, `focus` |
| `hyperbola` | `center + a cosh(t) u + b sinh(t) n`, `t` from `start_parameter` to `end_parameter` | start to end | `start`, `end`, `center`, `vertex` |
| `conic` | the rational quadratic Bezier with control points `start`, `control`, `end` and weights `1`, `rho / (1 - rho)`, `1` | start to end | `start`, `end`, `control` |
| `bspline` | the B-spline of `degree` over `knots` whose control points are the positions of `poles`, with `weights` | increasing parameter | `start`, `end` (open only) |
| `fit_spline` | the cubic B-spline that interpolates the positions of `points` (section 3.20.5) | increasing parameter | `start`, `end` (open only) |
| `fixed_spline` | the B-spline of `degree` over `knots` with control points `poles` and `weights` | increasing parameter | `start`, `end` (open only) |
| `text` | no curve of its own: its glyphs run along `path` (section 3.20.6) | none | none |

- An elliptical arc's angles are eccentric angles, not polar angles. A sweep of 0 is a zero-length arc, as for `arc` (section 3.2). An elliptical arc's start point is its point at `start_angle`, its end point its point at `end_angle`.
- A parabola's or hyperbola's start and end are its points at `start_parameter` and `end_parameter`. The two may come in either order: the direction runs from start to end. Equal parameters give a zero-length arc.
- For an `ellipse` and an `elliptical_arc`, a `minor_radius` larger than `norm(major)` is valid. The curve is the same formula, with its axes named the other way round. The kernel builds it with its axes swapped (item 14).
- For a `hyperbola`, a `minor_radius` larger than `norm(major)` is valid too. Its axes are never swapped. Its branch always opens along `major`. The kernel builds it with major radius `norm(major)` and minor radius `minor_radius` (item 14).
- A parabola whose `focus` lies within `1e-12` mm of its `vertex` has no curve. Its start and end are its vertex. Its polyline is the vertex alone (section 3.20.9). `build_profile` reports it as `ZeroLength`. Item 14's spec gives its words and its solver rows.
- A conic with `rho = 0.5` is an arc of a parabola. A smaller `rho` gives an arc of an ellipse and a larger one an arc of a hyperbola, as in the classical rho conic. Its shoulder, the point at the middle parameter, lies at the fraction `rho` of the way from the midpoint of `start` and `end` to `control`.
- The `start` and `end` of an open `bspline` or `fixed_spline` are the curve's points at its first and last parameter. Its knots are clamped (section 3.20.5). They are therefore its first and last control points: for a `bspline`, the positions of its first and last pole entities. Those roles and the pole entities name the same solver parameters (section 3.20.3). The `start` and `end` of an open `fit_spline` are its first and last points. A `periodic` spline is closed and has no `start` or `end`, like a circle.
- `major` is `center + major` and `minor` is `center + b n`, the ends of an ellipse's semi-axes, and a hyperbola's `vertex` is `center + major`, the vertex of its branch ([ADR 0081](../adr/0081-axis-roles-of-ellipses-and-hyperbolas.md)).
- `SketchEntity::point(role)` returns these points for the kinds that own their geometry, and `None` for a role the kind does not have. A `bspline` and a `fit_spline` do not own their points: `SketchEntity::point` gives `None` for them, and `SketchParams::point` resolves `.start` and `.end` through their first and last point entities.

#### 3.20.2 Stored and derived

Every field of section 2.12 is user data, written by an edit and never by a build. These are derived on every build and never stored: a fit spline's control points and knots; a conic's B-spline form; the end points of an elliptical arc, parabola and hyperbola; a text's glyph outlines and regions; the display polylines (section 3.20.9); and the live geometry of a linked entity (section 3.20.7). Recompute writes nothing into a sketch, the coordinates of a linked entity included (m2-plan.md gate 4). No field holds a kernel index or the position of a glyph or a character.

#### 3.20.3 Solver parameters

The parameter vector of section 3.6.1 gains, in document order:

| Entity | Parameters, in order | Internal rows | DOF |
| --- | --- | --- | --- |
| `ellipse` | `center.x, center.y, major.x, major.y, b` | none | 5 |
| `elliptical_arc` | `center.x, center.y, major.x, major.y, b, s.x, s.y, e.x, e.y` (start and end point) | 2: each end point lies on the ellipse | 7 |
| `parabola` | `vertex.x, vertex.y, focus.x, focus.y, s.x, s.y, e.x, e.y` | 2: each end point lies on the parabola (4 with its focus on its vertex, below) | 6 (4) |
| `hyperbola` | `center.x, center.y, major.x, major.y, b, s.x, s.y, e.x, e.y` | 2: each end point lies on its branch | 7 |
| `conic` | `start.x, start.y, control.x, control.y, end.x, end.y` | none | 6 |
| `bspline` | none of its own: its control points are the parameters of its pole entities | none | 0 |
| `fit_spline` | none of its own: its fit points are the parameters of its point entities | none | 0 |
| `fixed_spline`, `text` | none | none | 0 |

- `rho`, `degree`, `knots`, `weights`, `periodic` and a text's fields are constants of the solve. Since item 15, the weight of a pole that a driving `weight` names is a parameter of its `bspline` (section 3.22.4, [ADR W2-2A-2](../adr/W2-2A-2-knot-points-and-pole-weights.md)). Knots stay constants.
- Point references map to parameter pairs as in section 3.6.1: `.vertex` and `.focus` to the parabola's pairs, `.control` to the conic's, `.start` and `.end` of an elliptical arc, parabola and hyperbola to `s` and `e`. `.start` and `.end` of an open `bspline` map to the parameters of its first and last pole entities, and of an open `fit_spline` to those of its first and last points. Of an open `fixed_spline` they are constants.
- An entity built on other entities (a `bspline` on its poles, a `fit_spline` on its points, a `text` on its path) is linked to each of them for the components of section 3.7.1.
- Entity states (section 3.8): an entity with no parameters of its own is `conflicting` when a conflicting constraint references it or an entity it is built on, else `fully_constrained` when every entity it is built on is, else `under_constrained`. A `fixed_spline` is `fully_constrained` unless a conflicting constraint references it.
- The rows, warm-start choices and output conversion of the new kinds follow ([ADR 0077](../adr/0077-solver-rows-of-conics-and-splines.md)). An entity none of whose parameters changed is still returned exactly as given (section 3.7.6).

**Notation.** For an ellipse, elliptical arc or hyperbola K: `c` its center pair, `M` its major pair and `b` its minor parameter; `a = safe(M)`, `u = unit(M)`, `n = (-u.y, u.x)`, and `bs = b`, or `1e-12` when `abs(b) < 1e-12`. A point `p` has the local coordinates `x(p) = dot(p - c, u)` and `y(p) = dot(p - c, n)`. For a parabola: `V` its vertex pair, `F` its focus pair, `f = safe(F - V)`, `w = unit(F - V)`, `m = (-w.y, w.x)`, `x(p) = dot(p - V, m)` and `y(p) = dot(p - V, w)`. For a conic: `P0`, `P1` and `P2` its start, control and end pairs, the constant `k = rho / (1 - rho)`, `A = cross(P1 - P0, P2 - P0)`, replaced by `1e-12` with `A`'s sign (`+` for 0) when `abs(A) < 1e-12`, the barycentric coordinates `l0(p) = cross(P1 - p, P2 - p) / A`, `l1(p) = cross(P2 - p, P0 - p) / A` and `l2(p) = cross(P0 - p, P1 - p) / A`, and `L = safe(P2 - P0)`. For a `bspline` or `fixed_spline`, `C(t)` is its curve (section 3.20.1) with its poles at their current parameters; past an open spline's first or last knot it continues as the polynomial (or rational function) of its first or last span, and a periodic spline's `t` is taken modulo its period.

**Curve functions.** Each is zero exactly on the curve and is a length in mm. The ellipse kinds, the hyperbola and the conic reach mm through a scale `g`, a constant of the solve taken at the warm start like `S` (section 3.6.3): `g = sqrt(a * abs(bs))` of an ellipse kind or a hyperbola and `g = L` of a conic, with the warm-start values of its parameters (ADR 0077). A scale that followed the parameters would add `(on(p) / g) * dg/db` to a row's derivative with respect to `b` away from the curve. A solve that moves a point toward an ellipse would then also move its minor radius, even for a point on the major axis line, where the row's own derivative with respect to `b` is zero (test 348). For an ellipse or elliptical arc, `on(p) = g * (sqrt((x(p) / a)^2 + (y(p) / bs)^2) - 1)`, which is `norm(p - c) - r` for a circle whose radius `r` is the warm start's; at `p = c` the derivative of the inner square root is taken as zero. For a parabola, `on(p) = y(p) - x(p)^2 / (4 f)`. For a hyperbola, `on(p) = g * (x(p) / a - sqrt(1 + (y(p) / bs)^2))`, zero only on the branch that opens along `u`. A point it holds never jumps to the other branch. For a conic, `on(p) = g * (l1(p)^2 - 4 * k^2 * l0(p) * l2(p))`, zero on the whole conic through `P0` and `P2`: the conic's arc, its continuation and, for `rho > 0.5`, the other branch of its hyperbola. Splines have no curve function: they take a hidden parameter (below).

**Internal rows**, one per end point, each removing 1 DOF: an elliptical arc `on(s)` and `on(e)` of its ellipse; a parabola and a hyperbola `on(s)` and `on(e)`. With the arc rules, they are the internal rows that come first in section 3.6.5's row order: all of them in entity order, each entity's in this order.

**Derived points.** `.major` of an ellipse or elliptical arc and `.vertex` of a hyperbola are `c + M`, and `.minor` is `c + abs(b) * n`, the end of the minor semi-axis on the left of `major` whatever the sign of `b`, as the output's `c + minor_radius * n` is (section 3.20.1). The derivative of `.minor` with respect to `b` is `sign(b) * n`, with `sign(0) = 1`, as section 3.6.2 takes the derivative of `norm` at zero length. They are not parameter pairs: their rows take their derivatives through `M`, `b` and `unit`, substitution (section 3.7.3) never merges them, and `fix` on one adds the ordinary rows `p.x - p0.x` and `p.y - p0.y` and freezes nothing.

**Hidden parameters.** A `point_on_object` on a `bspline` or `fixed_spline`, and a `tangent` without a touch point (section 3.6.4) that names a curve of a new kind, add one hidden parameter `t` for each such curve it names, in field order: the curve parameter of section 3.20.1 (the eccentric angle of an ellipse or elliptical arc, `t` of a parabola or hyperbola, the Bezier parameter in `[0, 1]` of a conic, the knot parameter of a spline). Hidden parameters follow every entity parameter in the vector of section 3.6.1, in constraint order. They count in `n` of section 3.8: a constraint with two rows and one hidden parameter removes 1 DOF. They belong to no entity. They are never stored or returned. Each starts at the warm-start choice below and is free in every pass. `K(t)` and `K'(t)` are the curve's point and derivative at `t`: `c + cos(t) M + b sin(t) n` for an ellipse kind, `V + t^2 / (4 f) w + t m` for a parabola, `c + cosh(t) M + b sinh(t) n` for a hyperbola, the rational quadratic Bezier with weights 1, `k`, 1 for a conic, and `C(t)` for a spline, with analytic derivatives.

**Unit tangents at a touch point T**, for `tangent` rows, with `tp` the coordinates of T (written `t` in section 3.6.2, here kept apart from hidden parameters): a line `unit(d)`; a circle or arc `unit(perp(tp - c))` with `perp(v) = (-v.y, v.x)`; an ellipse kind `unit(perp(grad))` with `grad = (x(tp) / a^2) u + (y(tp) / bs^2) n`; a parabola `unit(m + (x(tp) / (2 f)) w)`; a hyperbola `unit(perp(grad))` with `grad = u / a - (y(tp) / (bs^2 * sqrt(1 + (y(tp) / bs)^2))) n`; a conic `unit(P1 - P0)` at its start, `unit(P2 - P1)` at its end and `unit(perp(grad on(tp)))` elsewhere; a spline `unit(Q1 - Q0)` at its start with `Q0` its first pole and `Q1` the first later pole farther than `1e-12` from it, the same with its last poles at its end, and `unit(C'(t))` of the hidden parameter of the `point_on_object` that makes T a touch point elsewhere. The sign of a tangent does not matter: the rows use `cross`.

**Rows of M1 constraints on the new kinds.** Section 3.4's catalog says which kinds each constraint takes. Rows with M1 kinds only are those of section 3.6.5. `S` is the angular scale of section 3.6.3, with `size(K)` of a new kind the diagonal of the box of the control points of its spans (section 3.13.2), at least 1.

| Constraint | Form | Rows | DOF |
| --- | --- | --- | --- |
| `point_on_object` | P on an ellipse, elliptical arc, parabola, hyperbola or conic K | `on(p)` of K (an arc's range is not enforced) | 1 |
| `point_on_object` | P on a `bspline` or `fixed_spline` K, hidden `t` | `p.x - C(t).x`; `p.y - C(t).y` | 1 |
| `tangent` | K1 and K2 with a touch point T, one or both of a new kind | `S * cross(t1, t2)` with `t1`, `t2` the unit tangents at T | 1 |
| `tangent` | line L and new kind K, no touch point, hidden `t` | `sd(K(t), L)`; `S * cross(unit(K'(t)), unit(d))` | 1 |
| `tangent` | circle or arc K1 and new kind K2, no touch point, hidden `t` | `norm(K2(t) - c(K1)) - rad(K1)`; `S * dot(unit(K2'(t)), unit(K2(t) - c(K1)))` | 1 |
| `tangent` | two new kinds, no touch point, hidden `t1`, `t2` | `K1(t1).x - K2(t2).x`; `K1(t1).y - K2(t2).y`; `S * cross(unit(K1'(t1)), unit(K2'(t2)))` | 1 |
| `concentric` | centers of circles, arcs, ellipses, elliptical arcs and hyperbolas | as section 3.6.5 | 2 |
| `equal` | two of ellipse and elliptical arc | `norm(M1) - norm(M2)`; `abs(b1) - abs(b2)` | 2 |
| `fix` | ellipse (bare id) | `c.x - c0.x`; `c.y - c0.y`; `M.x - M0.x`; `M.y - M0.y`; `b - b0` | 5 |
| `fix` | elliptical arc (bare id) | the ellipse's five; `cross(unit(s0 - c0), s - c)`; `cross(unit(e0 - c0), e - c)` | 7 |
| `fix` | parabola (bare id) | `V.x - V0.x`; `V.y - V0.y`; `F.x - F0.x`; `F.y - F0.y`; `dot(m0, s - s0)`; `dot(m0, e - e0)` | 6 |
| `fix` | hyperbola (bare id) | the ellipse's five; `dot(n0, s - s0)`; `dot(n0, e - e0)` | 7 |
| `fix` | conic (bare id) | each of its six parameters minus its warm-start value | 6 |

`m0` and `n0` are `m` and `n` at the warm start. Substitution (section 3.7.3) freezes all of a fixed entity's parameters, those of the table above. A parabola whose focus lies within `1e-12` of its vertex at the warm start has no curve, and its start and end are its vertex (section 3.20.1). Its internal rows are then, as a warm-start choice, the four rows `s.x - V.x`, `s.y - V.y`, `e.x - V.x` and `e.y - V.y` instead of `on(s)` and `on(e)`. They hold its ends at its vertex, and it has 4 DOF. A converged component that leaves a parabola's focus within `1e-12` of its vertex with an end farther than `1e-9` from that vertex counts as not converged (section 3.7.5). Its output would put that end at the vertex, where no row held it.

**Warm-start choices** (section 3.6.3). A hidden parameter starts at the sample, among 16 equal steps of the curve parameter over each span of its curve (section 3.13.2, both ends of each step included, spans in order), at which the sum of the absolute values of its constraint's rows is smallest, the first on ties. For two hidden parameters, every pair of samples is tried, `t1` in the outer loop. Then, before section 3.7.2's test, the hidden parameters of the component are refined with every entity parameter held at its warm start: the first trust-region pass of section 3.7.4 runs on the rows that name a hidden parameter, with the hidden parameters as its only variables, and they take the values it ends at, converged or not (it accepts only steps that lower the sum of squares, and they are never worse than the samples). A point that lies on a spline, and a tangency that holds, then leave the component untouched and its entities bitwise unchanged (sections 3.7.2 and 3.11). A `tangent` on a new kind takes no side or mode choice: its rows hold on either side.

**Drag** (section 3.9). `Entity` on an ellipse, elliptical arc, parabola, hyperbola or conic translates it: every point pair among its parameters (center, `s`, `e`, vertex, focus, start, control, end) takes the target `at_begin + (cursor - grab)`; `M` and `b` have none. A `bspline`, `fit_spline` or `fixed_spline` has no targets: a host drags its point entities. `Point` on a derived point moves the axis it ends: `.major` of an ellipse kind, and `.vertex` of a hyperbola, give `M` the target `cursor - c`, and `.minor` gives `b` the target `abs(dot(cursor - c, n))`, the cursor's distance from the major axis line, with `c` and `n` their current values. The handle stays on the left of `major`, as `.minor` always is. In each frame, hidden parameters start at their values at the end of the previous frame (of the initial solve for the first frame), without sampling or refinement; a frame that keeps the previous frame's geometry (section 3.9, step 6) keeps their values too.

**Output geometry** (section 3.7.6). An ellipse: `center = c`, `major = M`, `minor_radius = abs(b)`. An elliptical arc: the same, with `start_angle = atan2(y(s) / abs(bs), x(s) / a)` and `end_angle` likewise from `e`, mapped into `[0, 2 * pi)` as an arc's angles are. A parabola: `vertex = V`, `focus = F`, `start_parameter = x(s)`, `end_parameter = x(e)`. A hyperbola: `center`, `major` and `minor_radius = abs(b)`, with `start_parameter = asinh(y(s) / abs(bs))` and `end_parameter` likewise. A conic: its three points; `rho` is unchanged.

#### 3.20.4 Constraints on the new kinds

Before item 14, every constraint field that names a kind rejected the new kinds with `WrongEntityKind`, and point fields rejected the new roles (they did not parse). Since item 14, section 3.4's catalog says which kinds each M1 constraint takes, and section 3.20.3 gives their rows. A `fit_spline` takes no `point_on_object` and no `tangent` in M2 (open issue 27). `fix` with a bare id accepts any entity. On a `bspline` or a `fit_spline` it freezes the parameters of the point entities the spline is built on, as `fix` on each of them would. On a `fixed_spline`, a `text` or a linked entity, which have no free parameters, it adds no row. Since item 15, section 3.22.1 says which kinds the constraints of item 15 take, and section 3.22.3 gives their rows on them.

#### 3.20.5 Splines

- `bspline` and `fixed_spline`: `1 <= degree <= MAX_SPLINE_DEGREE`. An open spline has at least `degree + 1` poles and exactly `poles + degree + 1` knots. The knots are non-decreasing, their first `degree + 1` values equal, their last `degree + 1` values equal and greater than the first, and every other value repeated at most `degree` times. A periodic spline has at least `degree + 1` poles and exactly `poles + 1` knots, strictly increasing; its period is the last knot minus the first. In both, since item 14, each distinct knot value exceeds the one before it by at least `1e-6` of the knot range (the last knot minus the first) and by more than OCCT's `Epsilon` of that one's absolute value: `f64::MIN_POSITIVE` at 0, and otherwise the distance to the next larger `f64`. The kernel's `Geom2d_BSplineCurve` refuses a smaller gap, and the kernel refuses knots closer than `1e-6` of their range (kernel.md section 3.4.2). `weights`, when present, has one value per pole, each greater than `f64::MIN_POSITIVE`, the smallest weight OCCT takes (kernel.md open issue 24).
- `fit_spline`: an open spline has at least 2 points and a periodic spline at least 3. Its degree is `min(3, points - 1)` when open and 3 when periodic. The interpolation follows ([ADR 0078](../adr/0078-fit-spline-interpolation-and-spline-tool-defaults.md)). It is exact and deterministic, from the points alone.
- Evaluation of a periodic `bspline` or `fixed_spline` of degree `p` with `k` poles and knots `k_1 < ... < k_(k+1)` (period `T = k_(k+1) - k_1`) follows OCCT's convention for a periodic `Geom2d_BSplineCurve` whose knots all have multiplicity 1: its flat knots are the knots extended by `p` values at each end with the period, and the span from `k_j` to `k_(j+1)` uses the poles `j, j + 1, ..., j + p`, counted modulo `k` (1-based). kernel.md's acceptance tests check that the kernel's curve agrees.
- Fit spline interpolation. Let `q_1, ..., q_n` be the positions of the points in order, after dropping each point within `max(PROFILE_TOLERANCE, 1e-6 * L)` of the point kept before it, and for a periodic spline a last point that close to the first, with `L` the length of the polygon through all the points in order (closed when periodic). Its knots then keep the kernel's spacing. With fewer than 2 left (3 when periodic), the fit spline has no curve: its start and end are `q_1`, its polyline is `q_1` alone, and `build_profile` reports it as `ZeroLength`. Otherwise its parameters are `t_1 = 0` and `t_(i+1) = t_i + norm(q_(i+1) - q_i)`, summed in order, and for a periodic spline also `t_(n+1) = t_n + norm(q_1 - q_n)`.
  - Open, `n = 2`: degree 1, poles `q_1`, `q_2`, knots `[t_1, t_1, t_2, t_2]`.
  - Open, `n = 3`: degree 2, knots `[t_1, t_1, t_1, t_3, t_3, t_3]`, poles `q_1`, `P`, `q_3` with `P = (q_2 - (1 - r)^2 q_1 - r^2 q_3) / (2 r (1 - r))` and `r = t_2 / t_3`.
  - Open, `n >= 4`: degree 3, knots `t_1` four times, `t_2` to `t_(n-1)` once each, `t_n` four times, and `n + 2` poles `P_0` to `P_(n+1)`. `P_0 = q_1` and `P_(n+1) = q_n`. `P_1 = q_1 + ((t_2 - t_1) / 3) D_1` and `P_n = q_n - ((t_n - t_(n-1)) / 3) D_n`, where `D_1` is the derivative at `t_1` of the cubic polynomial through `(t_1, q_1)` to `(t_4, q_4)` and `D_n` the derivative at `t_n` of the one through the last four, each written in Lagrange form: `D_1 = sum over j of q_j * L_j'(t_1)`, with `L_1'(t_1) = sum over m != 1 of 1 / (t_1 - t_m)` and, for `j != 1`, `L_j'(t_1) = product over m != 1, j of (t_1 - t_m)`, divided by `product over m != j of (t_j - t_m)`, all over `m` in 1 to 4 (the last four likewise). `P_2` to `P_(n-1)` solve the `n - 2` equations `C(t_i) = q_i` for `i = 2..n-1`, a tridiagonal system in which `C(t_i)` has three nonzero basis values. It is solved by Gaussian elimination without pivoting, forward in increasing `i`, then back, each coordinate separately (the cubic B-spline collocation matrix is totally positive and needs no pivoting). These are the parameters, knots, end derivatives and poles of OCCT's `Geom2dAPI_Interpolate` for the same points.
  - Periodic, `n >= 3`: degree 3, `n` poles and the `n + 1` knots `t_1` to `t_(n+1)`. The period is the closed polygon's length. The poles solve `C(t_i) = q_i` for `i = 1..n`, a cyclic tridiagonal system under the convention above, solved by the Sherman-Morrison form of the same elimination: the system with its corner entries moved into a rank-one correction, two tridiagonal solves in the order above, then the correction. This is the C2 periodic cubic interpolant. Rotating the list of points gives the same curve with its parameter shifted.
- The poles, knots and degree that the interpolation gives are a fit spline's B-spline form. It is derived on every build and never stored (section 3.20.2). The kernel builds the curve from it (m2-plan.md choice 11).
- A `bspline` names each pole, and a `fit_spline` each point, at most once. Every id names a point entity of the same sketch other than the spline itself. The drawing tools of items 14 and 24 make those points construction points. A Hole command places no hole at a construction point (features/hole.md).
- Evaluation is in house (de Boor's algorithm and its rational form, the M2 plan's choice 10). The kernel builds the same B-spline as `Geom_BSplineCurve` from the poles, weights and knots this crate gives it (choice 11).

#### 3.20.6 Text

- `text` is any string of Unicode scalar values. A text of no characters is valid and has no glyphs. Layout maps each character to one glyph of the font by its character map. It sets the glyphs left to right by their advance widths, with no shaping. Item 27's spec states kerning, a character the font has no glyph for, and the finding the sketch reports for it.
- `font` is an asset name, `<64 lowercase hex digits>.ttf` or `.otf` (file-format.md section 3.11), or a built-in font name matching `^[a-z0-9]+(-[a-z0-9.]+)*$`. `DEFAULT_FONT` is the built-in Liberation Sans Regular, named `liberation-sans-regular-<release>` with the release of the Liberation Fonts whose file item 27 adds (the M2 plan's choice 13). A name fixes the font's bytes. A later release gets a new name. Every build keeps every built-in font it ever named. An old document therefore never changes its glyphs. A built-in name this build does not have and an asset the session lacks are build findings of the sketch feature (item 27, features.md), not validation errors.
- `size` is a length expression, the font's em size. The caller evaluates it as it evaluates a driving dimension (section 3.5). A value that is not finite and greater than 0 is a finding of the sketch feature (item 27). From item 27, the sketch feature's `expressions` (features/sketch.md section 3.2) lists each text entity's size after the dimensional constraints, in entity order: field `entities[i].size`, unit `Length`, with `i` the entity's index in `entities`. Parameter renames, bare numbers and unit changes then reach it as they reach a dimension.
- `path` names a curve entity of the same sketch: any kind but `point` and `text`, and not the text itself. The text's baseline runs along the path in the path's own direction. `horizontal_alignment` places the text's advance width along the path: `left` from the path's start, `center` with its middle at the middle of the path by length, `right` ending at the path's end. `vertical_alignment` puts the font's baseline, descender line (`bottom`), ascender line (`top`) or the line midway between them (`center`) on the path. Straight text runs along a line, usually a construction line, which constraints place and turn. Item 27's spec states the glyph placement along a curved path, and which path kinds M2 takes (text along a path is fifth in the cut order, m2-plan.md section 6 item 11).
- A feature uses a text entity whole, by its id. Its glyph contours make regions of the text alone, never intersected with other curves of the sketch (the M2 plan's choice 14). `build_profile` leaves text out of the arrangement. Item 27's spec gives the text profile and the field that stores it.
- Fonts are read with ttf-parser (choice 12) in this crate. The caller gives the bytes of an asset font. The built-in font's bytes are embedded unmodified in this crate.

#### 3.20.7 Linked entities

- `link` is allowed on these kinds: `vertex` and `sketch` on `point`; `edge`, `section`, `silhouette` and `sketch` on `line`, `circle`, `arc`, `ellipse`, `elliptical_arc`, `parabola`, `hyperbola` and `fixed_spline`; `sketch` on `conic`. Any other pairing, and any `link` on `bspline`, `fit_spline` or `text`, fails with `InvalidLink`.
- The stored geometry fields are the coordinates the projection edit saw (the M2 plan's choice 7). The sketch feature resolves `body`'s element in the body state just before the sketch, read from its writer chain (choice 8), and projects it along the sketch normal with the kernel. A `sketch` link takes the solved geometry of the other sketch's entity in the same run. That sketch must come before this one in the timeline. The live geometry takes the place of the stored fields in the params given to the solver and to `build_profile`. It does so in the build, and in the engine's `solve_sketch`, `drag_sketch` and the solves of commands 40 and 41, which take it from the sketch's latest recompute (engine.md section 3.27). An `end_sketch_drag` commit and every edit a tool returns keep a linked entity's stored geometry fields and its `link` as stored. Only the projection edit and Break link change them (below). A live geometry of another kind than the stored entity's is not used: the entity keeps its stored geometry, and the sketch reports it.
- When the source is lost, the build uses, in this order: the source as it was just before the feature that removed it, moved with the body since, read from the writer chain in the same run; else the stored coordinates. Each is reported as a loss with its ghost (choice 7).
- A linked entity's parameters are frozen at the geometry the build gives it, as `fix` freezes them. It removes no degree of freedom from anything else. It is `fully_constrained` unless a conflicting constraint references it. It is not a drag target (`LinkedDragTarget`). Constraints may reference it: a dimension to a projected edge (choice 9).
- Only the projection edit (protocol.md command 41) and Break link (`SketchOperation`, item 26) write a `link` or the coordinates beside it. Break link removes `link` and keeps the geometry the latest build used.
- Item 26's spec states the projection of each link kind, which curve a face gives when the sketch plane cuts it more than once, the losses and their messages, and the naming of what the projection makes. A sketch with links reads each linked body and each linked sketch, which features/sketch.md adds to its dependencies with that item. A sketch projects only body states before it. No cycle can form (m2-plan.md risk 4).

#### 3.20.8 Validation

Section 3.4's step 3 checks every entity in document order, every check of one entity before the next entity, in this order: a number that is not finite (any coordinate, radius, angle, parameter, knot, weight or `rho`) fails with `NonFiniteGeometry`; a negative `radius` or `minor_radius` with `NegativeRadius`; a `rho` that is not greater than 0 and less than 1, or whose middle weight `rho / (1 - rho)` is not greater than `f64::MIN_POSITIVE`, with `InvalidRho`; a spline that breaks section 3.20.5 with `InvalidSpline` and the first `SplineProblem` in the order `Degree`, `TooFewPoints`, `KnotCount`, `Knots`, `WeightCount`, `WeightNotPositive`, `RepeatedPoint`; a pole or fit point that is not a point entity of this sketch with `InvalidPoint`, the first in list order; a text whose `font` matches neither form of section 3.20.6 with `InvalidFont`; a text whose `path` breaks section 3.20.6 with `InvalidPath`; and a `link` that section 3.20.7 does not allow with `InvalidLink`. `Knots` covers the order, the end values, the repeats and the spacing of section 3.20.5. Steps 1, 2 and 4 are unchanged.

#### 3.20.9 Display polylines

`display_curves(entities, texts)` gives the display polylines of every entity whose kind is not `point`, `line`, `circle` or `arc`, construction entities included, in entity order. `texts` holds each text entity's laid-out glyph outlines (item 27). Hosts draw these polylines instead of the curves (protocol.md section 2.6, spec README decision D15).

```rust
/// The display polylines of one entity.
pub struct DisplayCurve {
    /// The entity drawn.
    pub entity: Id,
    /// Polylines in sketch coordinates (mm): one for a curve, one per glyph contour for a text, in glyph order.
    pub polylines: Vec<Vec<[f64; 2]>>,
}

/// Display polylines of `entities` (section 3.20.9).
pub fn display_curves(entities: &[SketchEntity], texts: &[TextOutline]) -> Vec<DisplayCurve>;

/// The points a region fill runs through along one loop edge (section 3.20.9, item 14).
pub fn fill_points(entities: &[SketchEntity], edge: &ProfileEdge) -> Vec<[f64; 2]>;
```

- A polyline of a curve with ends starts at its start and ends at its end. An ellipse's polyline starts at its point at `t = 0` and runs counterclockwise. A periodic spline's starts at its point at its first knot. A glyph contour's starts where item 27's `TextOutline` starts it. A closed polyline repeats its first vertex at its end, bitwise.
- Every vertex is a point of the curve, evaluated by the formulas of section 3.20.1, or for a text by item 27's glyph outline, within `1e-9` mm.
- Along each segment, the curve stays within `DISPLAY_TOLERANCE` (0.01 mm) of the segment, and its tangent turns by at most `DISPLAY_TURN` (5 degrees).
- An entity of zero length has one polyline of its start alone.
- The polylines are display data. Within one build they are bitwise deterministic. They are not compared across targets, stored, sent as references or used by any feature. Item 27's spec states the glyph outlines and `TextOutline`.
- Until item 27 lands, the function is `display_curves(entities: &[SketchEntity]) -> Vec<DisplayCurve>`. Item 27 adds the `texts` argument. Item 14's code then names no type that does not exist yet.
- Subdivision (item 14). A curve is cut into the Bezier spans of section 3.13.2, in its own direction. Each span is subdivided on its own: a span is *fine* when (1) every control point lies within `DISPLAY_TOLERANCE` of the segment between the span's end points, and (2) every difference `Q_j - Q_i` (`i < j`) of its control points that is longer than `1e-12` makes an angle of at most `DISPLAY_TURN / 2` with the segment's direction. A span whose ends are within `1e-12` of each other is fine by (1) alone. A span that is not fine is split at its parameter midpoint by de Casteljau's algorithm in homogeneous coordinates, and each half is treated the same way, first half first, down to 30 levels, where a span is taken as fine. The polyline is the start of the first span, then the end of every fine span in order. Since the weights are positive, a span lies in the convex hull of its control points, and (1) keeps it within `DISPLAY_TOLERANCE` of its segment. Its tangent at every parameter is a positive combination of the differences of its control points. By (2), every tangent lies within `DISPLAY_TURN / 2` of the segment's direction, and any two within `DISPLAY_TURN` of each other. A knot of full multiplicity, where a spline's tangent can jump, ends a span, and the bounds hold on each side of it. A cusp inside a span, such as that of the cubic with control points (0, 0), (1, 1), (0, 1) and (1, 0) at its middle parameter, never meets (2). Its subdivision stops at level 30, and the turn bound does not hold on the segment that holds the cusp.
- Fill points (item 14). `fill_points` gives the boundary of a region fill along one loop edge. A host's fill then meets the polyline it draws (protocol.md section 2.6). For an `Ellipse` edge they are its entity's polyline, in traversal order. For an `EllipticalArc`, `Parabola`, `Hyperbola` or `Bspline` edge they are its start, then the vertices of its entity's polyline whose curve parameters lie strictly inside the edge's parameter interval and that lie farther than `PROFILE_TOLERANCE` from both of its ends, in traversal order, then its end. A polyline vertex's curve parameter comes from its span (section 3.13.2) and its Bezier parameter `u` there: `ka + u * (kb - ka)` on a spline's span from knot `ka` to knot `kb`, `t0 + u * (t1 - t0)` on a parabola, `mid + 2 * atan(tan(h / 4) * (2 * u - 1))` on a span of an ellipse kind and `mid + 2 * atanh(tanh(h / 4) * (2 * u - 1))` on a span of a hyperbola, with `h` the span's sweep or parameter length and `mid` its middle. A `Bspline` edge's interval is its `range`, or for `None` its curve's whole interval (a period from the first knot when periodic). Another edge's interval runs along the traversal from its start's parameter to its end's, each by section 3.20.3's output conversion: an eccentric angle, modulo 2π, a parabola's `x(p)` or a hyperbola's `asinh(y(p) / b)`. A periodic spline's parameters compare modulo its period. For a `Line`, `Arc` or `Circle` edge, which protocol.md section 2.6 splits itself, and for an edge whose entity `entities` does not hold, the list is empty.

#### 3.20.10 Profiles, chains and mirrored drawings

- From item 14, `build_profile` takes every non-construction curve of a kind of section 2.12 but `text`. `ProfileCurve` gains a variant for each curve form the kernel builds exactly (choice 11): `Ellipse`, `EllipticalArc`, `Parabola`, `Hyperbola` and `Bspline`, the last also for conics and fit splines. Each holds its curve in traversal direction. Their fields are section 2.7's, the intersections and tolerances section 3.13.2's, and the areas and centroids section 3.13.4's ([ADR 0079](../adr/0079-conic-and-spline-pieces-intersections-areas-and-lengths.md)).
- From item 14, a chain (section 3.18) may hold every curve kind with ends, and one closed curve alone, with the junction tangents, lengths and checks of section 3.18.2.
- Item 14 extends `SketchParams::mirrored` (section 3.17) to its kinds, and item 27 to text.

#### 3.20.11 Words

Section 4's `{entity}` describes the new kinds as: `the ellipse at ({u}, {v})` (its center); `the elliptical arc from ({u1}, {v1}) to ({u2}, {v2})`, `the parabola from ...`, `the hyperbola from ...` and `the conic from ...` (start, then end); `the spline from ({u1}, {v1}) to ({u2}, {v2})` for an open spline of any of the three kinds, from its first to its last control point or fit point, and `the closed spline through ({u}, {v})` for a periodic one, at its first control point or fit point; and `the text '{text}'`, with the text's first 20 characters followed by `...` when it is longer. When a number is not finite, a spline has no pole or fit point, or one of them is not a point entity of the sketch, the words are `an ellipse of this sketch`, `an elliptical arc of this sketch`, `a parabola of this sketch`, `a hyperbola of this sketch`, `a conic of this sketch` or `a spline of this sketch`. `{point}` gains `the vertex of {entity}`, `the focus of {entity}` and `the control point of {entity}`, and since [ADR 0081](../adr/0081-axis-roles-of-ellipses-and-hyperbolas.md) `the major axis end of {entity}` and `the minor axis end of {entity}`. `InvalidPointRole`'s `{explanation}` gains: ellipse `an ellipse has only a center and the ends of its axes`, elliptical arc `an elliptical arc has only a start, an end, a center and the ends of its axes`, parabola `a parabola has only a start, an end, a vertex and a focus`, hyperbola `a hyperbola has only a start, an end, a center and a vertex`, conic `a conic has only a start, an end and a control point`, an open spline of any kind `a spline has only a start and an end`, a periodic one `a closed spline has no start or end`, and text `a text has no points of its own`.

### 3.21 Recipes and operations (M2)

`apply_recipe` and `apply_operation` (section 2.13) are pure functions of their arguments and of the ids `new_id` gives. They never solve a sketch for the caller and never write a document. Their result is the whole changed sketch.

- Each function first validates `sketch` (section 3.4) and returns its first error unchanged. Only then does it run the tool. The engine answers a validation error with `invalid_params` and every other error with `sketch_operation_failed` (protocol.md section 4).
- A recipe appends its entities, then its constraints, to the end of `entities` and `constraints`, in the order its spec gives. It changes no record that was there. An operation may also remove or rewrite records. Item 25's spec states which, and how a removed entity's constraints follow it.
- Every new id comes from `new_id`, `IdKind::SketchEntity` for an entity and `IdKind::SketchConstraint` for a constraint, in the order the records are appended. The engine's `new_id` is the session's generator, checked against the whole document (engine.md section 3.27). M1's recipes in the UI took their ids from `IdSource` instead.
- `SketchChange::entities` and `constraints` list the added ids in params order. A host selects the new geometry from them.
- An input a tool cannot use, such as a three-point arc on three collinear points or a trim where no curve crosses, fails with a `SketchError` variant of the item that defines the tool, with a message by section 4's rules. Its protocol code is `sketch_operation_failed` (protocol.md section 4).
- The result validates (section 3.4) whenever the input sketch does.
- Item 24's spec moves M1's recipes onto this crate with the outputs ui.md section 3.16.4 fixes (U-50 to U-54, features/sketch.md tests 44 to 50 and U-247), and Python's `Rectangle` and `Polygon` onto them (python-api.md section 2.6).

#### 3.21.1 The conic and spline tools (M2 item 14)

[ADR 0080](../adr/0080-conic-and-spline-tools-reach-the-core-in-wave-2.md) brings these recipes into wave 2, and [ADR 0078](../adr/0078-fit-spline-interpolation-and-spline-tool-defaults.md) fixes the spline tool's defaults. A recipe adds geometry only. Snaps and inferred constraints are the host's, as in M1 (ui.md section 3.16.5): the host adds them to `change.params` before it stores the change, naming the new entities by `change.entities`. A recipe of item 14 adds no constraint, and its `change.constraints` is empty.

Each recipe checks its input in the order below and fails with `InvalidToolInput { problem }` at the first check that fails. Distances use `PROFILE_TOLERANCE`. For the ellipse, elliptical arc and hyperbola, the frame is `M = major_end - center`, `a = norm(M)`, `u = M / a` and `n = (-u.v, u.u)`, and `b = abs(dot(minor_point - center, n))`. The recipe's `major_end` and `minor_point` are points, where the record's `major` is a vector from the center.

| Recipe | Checks, in order | Adds, in this order |
| --- | --- | --- |
| `ellipse` | `NonFinite` when a number is not finite; `NoMajorAxis` when `a <= PROFILE_TOLERANCE`; `NoMinorRadius` when `b <= PROFILE_TOLERANCE` | one `ellipse`: `center`, `major` = `M`, `minor_radius` = `b` |
| `elliptical_arc` | as `ellipse`, then `EndsMeet` when `max(a, b) * sweep <= PROFILE_TOLERANCE` | one `elliptical_arc` with the ellipse's fields and `start_angle` and `end_angle` the eccentric angles of `start` and `end`: `atan2(dot(p - center, n) / b, dot(p - center, u) / a)`, mapped into `[0, 2 * pi)` as section 3.7.6 maps arc angles; `sweep` is `(end_angle - start_angle).rem_euclid(2 * pi)` |
| `parabola` | `NonFinite`; `NoFocus` when `norm(focus - vertex) <= PROFILE_TOLERANCE`; `EndsMeet` when the parabola's points at the two parameters are within `PROFILE_TOLERANCE` | one `parabola`: `vertex`, `focus`, `start_parameter` = `dot(start - vertex, m)` and `end_parameter` = `dot(end - vertex, m)`, with `m` of section 3.20.1 |
| `hyperbola` | `NonFinite`; `NoMajorAxis`; `NoMinorRadius`; `EndsMeet` as for `parabola` | one `hyperbola`: `center`, `major` = `M`, `minor_radius` = `b`, `start_parameter` = `asinh(dot(start - center, n) / b)` and `end_parameter` likewise from `end` |
| `conic` | `NonFinite`; `EndsMeet` when `norm(end - start) <= PROFILE_TOLERANCE`; `Collinear` when `abs(cross(end - start, control - start)) / norm(end - start) <= PROFILE_TOLERANCE`; `Rho` when `rho` is not greater than 0 and less than 1, or `rho / (1 - rho)` is not greater than `f64::MIN_POSITIVE` (section 3.20.8) | one `conic`: `start`, `control`, `end`, `rho` |
| `control_point_spline` | `NonFinite`; `TooFewPoints` with fewer than 2 poles, or fewer than 3 when `periodic` | one construction `point` per pole, in order, then one `bspline` naming them, with `degree` = `min(3, poles - 1)`, no `weights`, and the knots below |
| `fit_point_spline` | `NonFinite`; `TooFewPoints` with fewer than 2 points, or fewer than 3 when `periodic`; `RepeatedPoint` when two consecutive points, or for a periodic spline the last and the first, are within `max(PROFILE_TOLERANCE, 1e-6 * L)` of each other, with `L` of section 3.20.5 | one construction `point` per point, in order, then one `fit_spline` naming them |

- Every curve a recipe adds takes the recipe's `construction` and `periodic`. The points a spline recipe adds are always construction points, and no Hole command places a hole at them (section 3.20.5).
- The knots of `control_point_spline` (ADR 0078), with `k` poles and degree `p`: an open spline is clamped and uniform, `p + 1` zeros, then `1, 2, ..., k - p - 1`, then `p + 1` copies of `k - p`; a periodic spline has the `k + 1` knots `0, 1, ..., k`. Four poles give `[0, 0, 0, 0, 1, 1, 1, 1]`, as `E-20` of section 2.12 has, and six poles give `[0, 0, 0, 0, 1, 2, 3, 3, 3, 3]`.
- The `parabola`, `hyperbola` and `elliptical_arc` recipes take any `start` and `end`: each is projected to its parameter or eccentric angle as the table says, and the arc runs between those. The elliptical arc runs counterclockwise from `start` to `end`. The parabola and the hyperbola run from `start` to `end`, in either order of their parameters (section 3.20.1).
- The result validates (section 3.21), with the new curve's own checks of section 3.20.8 passing by construction.

### 3.22 Constraints of format version 3 (M2 item 15)

The eight types of section 2.5's item 15 list ([ADR W2-2A-1](../adr/W2-2A-1-constraint-records-of-the-remaining-sketch-constraints.md) to [ADR W2-2A-3](../adr/W2-2A-3-rows-of-the-remaining-constraints-and-the-scalar-value-kind.md)). Until item 15 lands, a record of one of them fails to deserialize as an unknown `type` (section 3.3). `refraction`, `knot_point` and `weight` are the cut group of the M2 plan's risk 11: their tests are tests 450 to 469, and a cut ADR moves them with section 3.22.4, their rows of the tables and their bullets in sections 3.22.1 to 3.22.7, and the other places section 6.27 lists.

#### 3.22.1 Catalog

The rows of section 3.4's catalog for the new types. The rules run in the order listed, after every reference of the constraint passed (section 3.4, step 4).

| Type | Fields | Accepted kinds | Rules |
| --- | --- | --- | --- |
| `smooth` | `curves: [K1, K2]` | each a curve with ends: a line, an arc, an elliptical arc, a parabola, a hyperbola, a conic, or an open `bspline` or `fixed_spline`; not both lines and arcs | K1 != K2 (`SameEntity`); an end of K1 and an end of K2 are identified (`NoJunction`) |
| `arc_length` | `curve: K` | K: arc | none |
| `circle_distance` | `point: P`, `curve: K` | K: circle, arc | P does not belong to K (`PointOnOwnEntity`) |
| `circle_distance` | `curves: [K1, K2]` | circles and arcs | K1 != K2 (`SameEntity`) |
| `symmetric_curves` | `curves: [K1, K2]`, `line: L` | two lines, two circles or two arcs; L: line | K1 != K2, then L is neither K1 nor K2 (`SameEntity`, naming L) |
| `arc_midpoint` | `point: P`, `curve: K` | K: arc | P does not belong to K (`PointOnOwnEntity`) |
| `refraction` | `points: [P1, P2]`, `curve: K` | P1, P2: the `start` or `end` of a line; K: line, circle, arc | P1 and P2 belong to different lines (`SameEntity`); neither belongs to K (`PointOnOwnEntity`, first offending point) |
| `knot_point` | `point: P`, `curve: K`, `knot` | K: `bspline`, `fixed_spline` | P does not belong to K (`PointOnOwnEntity`); `knot` equals a value of K's `knots`, compared as `f64` (`UnknownKnot`) |
| `weight` | `pole: Q`, `curve: K` | Q: point; K: `bspline` | Q is one of K's `poles` (`NotAPole`) |

- **The junction of a `smooth`.** The ends of K1 and K2 are tried in the order (K1 `.start`, K2 `.start`), (K1 `.start`, K2 `.end`), (K1 `.end`, K2 `.start`), (K1 `.end`, K2 `.end`). The first pair identified through `coincident` constraints (section 3.6.4) is the junction `J`, at K1's end of the pair. For this rule, the `.start` and `.end` of an open `bspline` also stand for its first and last pole entities, which name the same parameters (section 3.20.1). The junction is structural: it depends only on the constraints.
- **`expected` strings for `WrongEntityKind`.** `smooth`, either curve: `"a curve with ends"` for a point, circle, ellipse, text or periodic `bspline` or `fixed_spline`, and `"a curve with ends, not a spline through points"` for a fit spline, periodic or not; the second curve, when the first is a line or an arc and so is the second: `"an elliptical arc, parabola, hyperbola, conic or spline"`. `arc_length` and `arc_midpoint`: `"an arc"`. `circle_distance`: `"a circle or arc"`. `symmetric_curves`: the first curve `"a line, circle or arc"`; the second `"a line"` after a line, `"a circle"` after a circle and `"an arc"` after an arc; the `line` `"a line"`. `refraction`: each point `"the start or end of a line"`, with `entity` and `found` the point's entity and its kind; the curve `"a line, circle or arc"`. `knot_point`: `"a spline by control points"`, a fit spline included. `weight`: the pole `"a point"`; the curve `"a spline whose control points are points of this sketch"`, a fixed spline included.
- **Reserved references** (section 3.16). `origin` is accepted in the `point` of `circle_distance`, `arc_midpoint` and `knot_point`. `x_axis` and `y_axis` are accepted as the `line` of `symmetric_curves` and the `curve` of `refraction`. Every other reserved reference in an item 15 field fails with `ReservedMisuse`: `origin` in the `points` of a `refraction` and in every curve and pole field, and an axis in every curve field but `refraction`'s (an axis has no ends, center or knots).

#### 3.22.2 Values

`arc_length` and `circle_distance` are `Length` (mm). `refraction` and `weight` are `Scalar`: the value is a plain number with no unit. The caller evaluates it as a plain number and passes it unchanged ([ADR W2-2A-3](../adr/W2-2A-3-rows-of-the-remaining-constraints-and-the-scalar-value-kind.md)). The checks of section 3.5, after `MissingValue` and `NonFiniteValue`:

- `arc_length` with a value `<= 0` fails with `ValueNotPositive { points: false }`.
- `circle_distance` with a value `< 0` fails with `ValueNegative { type_name: "circle_distance" }`. 0 is valid: a point on the circle, or two circles that touch.
- `refraction` with a value `<= 0` fails with `ValueNotPositive { points: false }`.
- `weight` with a value not greater than `f64::MIN_POSITIVE`, the smallest weight OCCT takes (section 3.20.5), fails with `ValueNotPositive { points: false }`.

#### 3.22.3 Rows

Notation, beside section 3.6.2's and section 3.20.3's: `perp(w) = (-w.y, w.x)`; for a line L, `m(p) = p - 2 * sd(p, L) * perp(unit(d))`, the mirror of `p` about L's infinite line; `sym(p, q)` the two rows of M1's `symmetric` about L, `sd((p + q) / 2, L)` and `dot(d, q - p) / safe(d)`; for an arc K, `c`, `s` and `e` its center, start and end pairs and `rad(K) = norm(s - c)` (section 3.6.1). `S` is section 3.6.3's angular scale of the two entities a row names, with `size(K)` of a new kind section 3.20.3's, and `S^2` its square. Every residual is a length in mm, and every derivative is analytic.

| Constraint | Form | Rows (residuals) | DOF |
| --- | --- | --- | --- |
| `smooth` | K1, K2, junction J | `S * cross(t1, t2)`; `S^2 * cross(t1, kappa1 - kappa2)` | 2 |
| `arc_length` | arc K | `rad(K) * sw(K) - v` | 1 |
| `circle_distance` | P and K, side `sigma` | `sigma * (norm(p - c(K)) - rad(K)) - v` | 1 |
| `circle_distance` | K1 and K2, apart | `norm(c(K2) - c(K1)) - rad(K1) - rad(K2) - v` | 1 |
| `circle_distance` | K1 and K2, nested | `tau * (rad(K1) - rad(K2)) - norm(c(K2) - c(K1)) - v` | 1 |
| `symmetric_curves` | lines L1, L2, straight pairing | `sym(a1, a2)`; `sym(b1, b2)` | 4 |
| `symmetric_curves` | lines L1, L2, crossed pairing | `sym(a1, b2)`; `sym(b1, a2)` | 4 |
| `symmetric_curves` | circles K1, K2 | `sym(c1, c2)`; `r1 - r2` | 3 |
| `symmetric_curves` | arcs K1, K2 | `sym(c1, c2)`; `sym(s1, e2)`; `cross(unit(m(e1) - c2), s2 - c2)` | 5 |
| `arc_midpoint` | P of arc K | `p.x - c.x - rad(K) * h.x`; `p.y - c.y - rad(K) * h.y`, with `h = unit(perp(s - e))` | 2 |
| `refraction` | P1, P2 at boundary K | `S * (dot(tau, r1) - v * dot(tau, r2))` | 1 |
| `knot_point` | P on spline K at knot value `kn` | `p.x - C(kn).x`; `p.y - C(kn).y` | 2 |
| `weight` | pole Q of `bspline` K, weight parameter `wt` | `size(K) * (wt - v)` | 1 (of the 1 parameter it adds) |

- **Smooth** (G2). `tp` are the coordinates of the junction J, K1's end of it. `t1` and `t2` are the unit tangents of K1 and K2 at J: section 3.20.3's, with `unit(d)` for a line and `unit(perp(tp - c))` for an arc. `kappa1` and `kappa2` are their curvature vectors at J: `(0, 0)` for a line; `(c - tp) / safe(tp - c)^2` for an arc; for every other kind `(D2 - dot(D2, q) * q) / safe(D1)^2`, with `q = unit(D1)` and `D1`, `D2` the curve's first and second derivatives with respect to its curve parameter (section 3.20.1) at its end that J is:
  - an elliptical arc at its end point `p`, with `x = x(p)` and `y = y(p)`: `D1 = -(a / bs) * y * u + (bs / a) * x * n` and `D2 = -(x * u + y * n)`;
  - a parabola at its end point `p`, with `t = x(p)`: `D1 = m + (t / (2 * f)) * w` and `D2 = w / (2 * f)`;
  - a hyperbola at its end point `p`, with `y = y(p)` and `g2 = sqrt(1 + (y / bs)^2)`: `D1 = (a * y / bs) * u + bs * g2 * n` and `D2 = a * g2 * u + y * n`;
  - a conic at its start: `D1 = 2 * k * (P1 - P0)` and `D2 = 2 * (P2 - P0) - 4 * k * (2 * k - 1) * (P1 - P0)`; at its end, the same with `P0` and `P2` swapped;
  - an open `bspline` or `fixed_spline` at its start or end: `C'` and `C''` at its first or last knot, from the polynomial or rational function of its first or last span (section 3.20.3's notation), with the poles at their current parameters and the weights at their current values (section 3.22.4).
  A curvature vector does not depend on the direction a curve runs, and `cross` does not depend on the sign of `t1`. The rows therefore hold whichever ends meet. The tangent row is the touch-point row of `tangent` (sections 3.6.5 and 3.20.3). A `tangent` on the same pair before the `smooth` makes it dependent, and section 3.8 reports the `smooth` redundant. A curve has no finite curvature at J where the denominator of its curvature vector, `safe(D1)` or an arc's `safe(tp - c)`, takes its floor of `1e-12`: an arc whose radius is below it, or a curve whose `D1` is shorter, such as a spline whose first two poles, or last two, lie at one place (its tangent is then section 3.20.3's, from the first pole farther away). Its row is evaluated as written. A converged component whose `smooth` has such a junction counts as not converged (section 3.7.5, test 436), as one that leaves a parabola's focus on its vertex does.
- **Arc length.** `sw(K) = sigma0 + atan2(cross(z0, z), dot(z0, z))`, with `z = (dot(s - c, e - c), cross(s - c, e - c))` taken as a vector, `z0` its warm-start value and `sigma0` the warm-start arc's sweep (`Geometry::arc_sweep`, section 2.3). It is the counterclockwise sweep from `s` to `e`, continuous within pi of the warm start's. Where `norm(z) < 1e-12`, the derivative of the `atan2` is taken as zero. A converged component whose `sw(K)` lies outside `(0, 2 * pi)` counts as not converged (section 3.7.5). A solve can change a sweep by less than pi (open issue 30).
- **Circle distance.** The side `sigma` is `+1` when `norm(p - c(K)) >= rad(K)` at the warm start, else `-1`: a point stays outside or inside. Two curves are apart when `abs(D - (r1 + r2)) <= abs(D - abs(r1 - r2))` at the warm start, with `D = norm(c(K2) - c(K1))`, `r1 = rad(K1)` and `r2 = rad(K2)`, else nested with `tau = +1` if `r1 >= r2`, else `-1`: the rule of `tangent`'s mode (section 3.6.3). A circle's `rad` is `r`.
- **Symmetric curves.** Two lines take the straight pairing when `norm(m(a1) - a2) + norm(m(b1) - b2) <= norm(m(a1) - b2) + norm(m(b1) - a2)` at the warm start, else the crossed one. Two arcs pair the start of K1 with the end of K2 and the end of K1 with the start of K2: the mirror image of a counterclockwise arc runs from the mirror of its end. Their last row puts `s2` on the line through `c2` and `m(e1)`, as `fix` holds an arc's end on its line (section 3.6.5). With the arc rule's equal radii, `s2` then lies at `m(e1)` or diametrically opposite it. Both satisfy the rows, and the warm start picks one, as for an arc's `fix`. The pairing is a warm-start choice (section 3.6.3).
- **Arc midpoint** (half-angle form). For every sweep in `(0, 2 * pi)`, `h` is the unit vector from the center to the midpoint of the counterclockwise arc from `s` to `e`: `perp` turns the chord `s - e` a quarter turn counterclockwise. At a sweep of pi it is perpendicular to the diameter. A zero-length arc (`s` on `e`) gives `h = (1, 0)` (section 3.6.2).
- **Refraction** (Snell's law, FreeCAD's form). `r1` is the direction of the incoming ray into P1: `unit(b1 - a1)` when P1 is the end of its line L1, `unit(a1 - b1)` when it is the start. `r2` is the direction of the outgoing ray out of P2: `unit(b2 - a2)` when P2 is the start of its line L2, `unit(a2 - b2)` when it is the end. `tau` is the boundary's unit tangent at `p1`: `unit(d)` for a line or axis, `unit(perp(p1 - c(K)))` for a circle or arc. `S` is that of L1 and L2. `dot(tau, r)` is the sine of the angle between a ray and the boundary's normal. The row is then `n1 * sin(theta1) = n2 * sin(theta2)` divided by `n1`. The coincidence of P1 and P2 and the point on the boundary are the user's own constraints (`coincident` and `point_on_object`). Hosts add them with it. The row also holds for a ray that leaves on the incoming side with the same tangential part (open issue 31).
- **Knot point.** `C(kn)` is the spline's point at its knot value `kn` (section 3.20.3's notation), on the span that starts at `kn`, or for the last knot of an open spline on the last span; a periodic spline's `kn` is taken modulo its period. A spline is continuous at each knot (section 3.20.5 keeps every inner multiplicity at most its degree). The knot is a constant.
- **Weight.** `wt` is the weight parameter of Q (section 3.22.4), and `size(K)` section 3.20.3's, at the warm start. Substitution freezes `wt` at `v` (section 3.7.3), and the row holds exactly.
- A reference dimension of item 15 adds no row (section 3.5).

#### 3.22.4 Knots and weights

[ADR W2-2A-2](../adr/W2-2A-2-knot-points-and-pole-weights.md), the cut group with `refraction`.

- **Knots** stay constants of the solve. A `knot_point` names its knot by value. A knot value that the spline no longer has, after an edit of its `knots`, makes the sketch fail validation with `UnknownKnot`.
- **Weight parameters.** Each pole that one or more driving `weight` constraints name has one weight parameter, a parameter of its `bspline` (section 3.6.1), whose warm-start value is the pole's stored weight (1 when `weights` is absent). A pole no driving `weight` names keeps its stored weight as a constant. Every row that evaluates the spline (`point_on_object`, `tangent`, `smooth` and `knot_point`) uses the current value of each weight parameter. A reference `weight` adds no parameter.
- **Substitution and fix.** A driving `weight` freezes its parameter's class at its value (section 3.7.3). `fix` with a bare id on the spline freezes its poles and none of its weight parameters. A second driving `weight` on the same pole is redundant with the same value and conflicting with another, by section 3.8.
- **Output.** A spline whose weight parameters changed is returned with `weights` holding every pole's weight (section 3.7.6). Its display polylines and profile curves use the returned weights. A build never writes them into the document (section 3.20.2). A drag commit stores the last frame's solved entities (engine.md section 3.6), and with them such a spline's `weights`, as it stores moved coordinates.
- **States.** A `bspline` with weight parameters is `fully_constrained` when each of them is determined and each of its pole entities is `fully_constrained` (section 3.8). A weight parameter is never a drag target (section 3.9).
- A `fixed_spline` takes `knot_point` but no `weight`: its poles are coordinates no constraint names. A `fit_spline` takes neither: its knots and poles are derived (section 3.20.2).

#### 3.22.5 Measured values

The rows of section 3.10 for the new dimensions, on the returned entities:

| Constraint | Measured value |
| --- | --- |
| `arc_length` | `radius * (end_angle - start_angle).rem_euclid(2 * pi)` of the arc |
| `circle_distance` point | `abs(norm(p - c(K)) - rad(K))` |
| `circle_distance` curves | `max(D - r1 - r2, abs(r1 - r2) - D, 0)`: the gap between circles apart, or between a circle and one inside it, and 0 for circles that cross |
| `refraction` | `dot(tau, r1) / dot(tau, r2)` when `abs(dot(tau, r2)) >= 1e-12`, else 0 |
| `weight` | the pole's weight in the returned spline: its value in `weights`, or 1 when `weights` is absent |

#### 3.22.6 Mirrored drawings

`mirrored()` (section 3.17) keeps each item 15 record's type, fields, value and order, with `mirrored_point` applied to its point references. Each still holds on the mirrored geometry, and solving the mirror gives the mirror of the solve: the curvature vectors of a `smooth` and the boundary tangent of a `refraction` turn with the drawing and change only the sign of their rows; an arc keeps its radius and its sweep; two symmetric arcs both swap their ends, and the start of K1 still pairs with the end of K2; the midpoint of a mirrored arc is the mirror of its midpoint; a spline keeps its knots and weights. The warm-start choices are taken from the mirrored geometry. Measured values are unchanged.

#### 3.22.7 Words

- `{Type}` (section 4): `Smooth`, `Arc length`, `Circle distance`, `Symmetric curves`, `Arc midpoint`, `Refraction`, `Knot point` and `Weight`.
- Titles follow section 4. A dimension of item 15 writes its value with its unit, and a `Scalar` value as a plain number in message form: `Arc length 15.707963 mm`, `Circle distance 2 mm`, `Refraction 1.5`, `Weight 2`. Any other type lists its entities in field order: `Smooth between {entity} and {entity}`, `Symmetric curves between {entity}, {entity} and {entity}`, `Arc midpoint between {entity} and {entity}`, `Knot point between {entity} and {entity}`. No title of item 15 names more than three entities.
- The errors `NoJunction`, `UnknownKnot` and `NotAPole`, and `ValueNegative` of a `circle_distance`, have the messages of section 4.1.

#### 3.22.8 What needs no new type

[ADR W2-2A-4](../adr/W2-2A-4-block-angle-to-an-axis-and-line-distances-need-no-new-type.md). Three constraints of technical design section 7 take M1's records:

- **Block** (FreeCAD's): a host's Block command adds one `fix` with a bare id for each selected entity, in selection order. Each `fix` is deleted on its own.
- **The angle of a line to an axis**: `angle` with `x_axis` or `y_axis` as one of its lines (section 3.16), measured from the axis's direction modulo pi (section 3.10). The dimension tool already writes it when one picked line is an origin axis (ui.md).
- **The distance between two lines**: for two parallel lines, the point-line `distance` from the first picked line's start to the second, or from the second's start when the first is an axis, as the dimension tool writes it (ui.md). The lines are held parallel by their own constraint. Two lines that are not parallel take an `angle`.

## 4. Errors and messages

Messages follow [the error guidelines](../guidelines/errors.md): they name entities and constraints the way the user sees them, by kind, position and value, never by id; they say what happened and why, and the fix is an action where one exists. Each error, solver issue, profile finding and chain loss (section 4.5) has three forms:

- `render(context)`: the message, built from a `MessageContext` (section 2.8). Rows below give it exactly.
- `fixes()`: the one-click fixes as `SketchFix` values, in the order hosts offer them. Features turn them into their `Fix` (features.md section 2.8), and the engine labels them: `Delete {title}`, `Make {title} a reference`, `Connect the ends ({gap} apart)` with the gap written like a length below (engine.md section 3.22).
- `Display`: the detail for reports, with ids and raw values (section 4.4). It is never shown as the message.

**Numbers.** Coordinates are written in the document units (`context.units`) without a unit: the value in mm divided by `Units::millimeters()`, in message form (rounded to 6 decimal places, written with Rust's `Display` for `f64`, a rounded zero written `0`, so `80` in inches is `3.149606`). Lengths and angles that carry a unit are written with `Quantity::display(units)` (expressions.md section 3.16): `5 mm`, `90 deg`, `0.19685 in`.

**Geometry.** An entity is described from `context.solved` when that holds the entity, otherwise from `context.sketch`.

**Placeholders.**

- `{entity}`: `the point at ({u}, {v})`; `the line from ({u1}, {v1}) to ({u2}, {v2})` (start, then end); `the circle at ({u}, {v}) with radius {r}`; `the arc from ({u1}, {v1}) to ({u2}, {v2}) around ({u}, {v})` (start point, end point, center); for an entity with a coordinate, radius or angle that is not finite, `a point of this sketch`, `a line of this sketch`, `a circle of this sketch` or `an arc of this sketch`; for the reserved references of section 3.16, `the origin`, `the x axis` and `the y axis`. `{Entity}` is the same with its first letter capitalized. `MessageContext::entity` returns these words.
- `{point}` for a point reference: `{entity}` for a point entity named by its id alone; `the start of {entity}`, `the end of {entity}` or `the center of {entity}` for a role; `the origin`.
- `{Type}` of a constraint: its `type_name` with underscores replaced by spaces and the first letter capitalized: `Coincident`, `Point on object`, `Horizontal distance`.
- `{title}` of a constraint, which `MessageContext::title` returns and which starts with a capital letter:
  - A dimension: `{Type} {value}`, with `{value}` its driving value from `context.values`, or for a reference dimension its measured value from `context.measured`, written with its unit (`Distance 40 mm`, `Angle 90 deg`), followed by ` ({expression})`, the expression text trimmed, when the expression names a parameter or a printer value (`Distance 80 mm (width)`). When no finite value is known (none is given, or the given one is NaN or infinite, as for `NonFiniteValue`): `{Type} {expression}` with the expression text trimmed (`Distance width`).
  - Any other constraint: `{Type}` followed by its entities: ` on {entity}` for one, ` between {entity} and {entity}` for two, ` between {entity}, {entity} and {entity}` for three. Its entities are the entities its fields reference, in field order without repeats, the reserved references included; ids the sketch does not have are left out, and when none is left the title is `{Type}` alone.
  - When two titles in one message would read the same, each dimension title among them adds its entities the same way: `Distance 40 mm on the line from (0, 0) to (40, 0)`.
- `{titles}`: titles joined with `, ` and ` and ` before the last: `A`, `A and B`, `A, B and C`.
- `{sketch}`: `context.label`.
- A message names what its context does not have (a value built by hand, or a context of another sketch) without failing: `{entity}` is `a circle of this sketch` by the kind the value gives, or `an entity of this sketch`; `{title}` is `{Type}` of the type name the value gives, or `a constraint` (`A constraint` at the start of a sentence); a `ZeroLength` curve the context cannot place reads `A curve of this sketch has no length and is ignored for profiles. Delete it.`; a `ReservedMisuse` reference that is not reserved reads `the origin or an axis`; a `Conflicting` issue without constraints reads `In '{sketch}', the constraints cannot all hold.`

### 4.1 `SketchError`

| Variant | Message | Fixes |
| --- | --- | --- |
| `InvalidPointRef { text }` | `This sketch names a point in a form Partsmith cannot read. Pick a point, or a line's start or end, or a circle's center.` | |
| `DuplicateId { id }` | `This sketch has two items with the same id, so it cannot be read. Delete and redraw the later one, or report it if you did not edit the file by hand.` | |
| `ReservedId { id }` | `An item of this sketch uses a name reserved for the sketch's origin and axes, so the sketch cannot be read. Delete and redraw it, or report it if you did not edit the file by hand.` | |
| `InvalidPlacement { reason }` | `The position of this sketch cannot be used: {reason}. Attach the sketch to a plane or face again.` with `{reason}`: `NonFinite` "a value is not a finite number", `NormalNotUnit` "its normal is not a unit vector", `XAxisNotUnit` "its x axis is not a unit vector", `NotPerpendicular` "its x axis is not perpendicular to its normal", `ZeroNormal` "the plane normal has zero length" | |
| `NonFiniteGeometry { entity }` | `{Entity} has a coordinate, radius or angle that is not a number. Delete it and draw it again.` | |
| `NegativeRadius { entity, kind, radius }` | `{Entity} has a negative radius. Use a radius of 0 or more.` | |
| `UnknownEntity { constraint, entity }` | `{title} refers to geometry that is not in this sketch. Delete the constraint.` | `DeleteConstraint` |
| `ReservedMisuse { constraint, type_name, reference }` | `{title} cannot use {reserved}: the origin is a single point, and the axes are endless lines. Pick a point or line of the sketch instead.` with `{reserved}` `the origin`, `the x axis` or `the y axis`; for `origin` with a role, which only point fields reach and which all accept the bare `origin` (section 3.16), `{title} cannot use {point}: the origin is a single point. Pick the origin itself instead.` with `{point}` `the start of the origin`, `the end of the origin` or `the center of the origin`; here the title leaves out the misused reference | `DeleteConstraint` |
| `InvalidPointRole { constraint, point, kind }` | `{title} uses a point that {entity} does not have: {explanation}.` with `{explanation}` by kind: point `a point has no start, end or center`, line `a line has only a start and an end`, circle `a circle has only a center`, arc `an arc has only a start, an end and a center` | `DeleteConstraint` |
| `WrongEntityKind { constraint, type_name, entity, found, expected }` | `{title} cannot use {entity}: it needs {expected}.` | `DeleteConstraint` |
| `SameEntity { constraint, type_name, entity }` | `{title} uses {entity} twice. Pick two different ones.` | `DeleteConstraint` |
| `SamePoint { constraint, type_name, point }` | `{title} uses {point} twice. Pick two different ones.` | `DeleteConstraint` |
| `PointOnOwnEntity { constraint, type_name, point, entity }` | `{title} uses a point of {entity} itself. Pick a point of another entity.` | `DeleteConstraint` |
| `MissingValue { constraint, type_name }`, `NonFiniteValue { constraint, type_name }` | `{title} has no value it can use. Check its expression.` | |
| `ValueNotPositive { constraint, type_name, value, points: false }` | `{Type} {value} must be greater than 0.` with `{value}` the variant's value written with its unit, and since item 15 a `Scalar` value as a plain number in message form (`Refraction 0 must be greater than 0.`) | |
| same with `points: true` | the message above followed by ` To make two points meet, use Coincident instead.` | |
| `ValueNegative { constraint, type_name, value }` | for `distance`: `Distance {value} from a point to a line must be 0 or more.`; since item 15, for `circle_distance`: `Circle distance {value} must be 0 or more.` | |
| `UnknownDragTarget { target }` | `The dragged geometry is no longer in this sketch. Drag it again.` | |
| `NonFiniteCursor` | `The pointer position cannot be used. Move the pointer over the sketch and drag again.` | |
| `InvalidRegionKey { text }`, `InvalidFingerprint { text }` | `A region stored in this document cannot be read. Pick the profile again.` | |
| `InvalidChainKey { text }`, `InvalidChainFingerprint { text }` | `A chain of curves stored in this document cannot be read. Pick the curves again.` | |
| `InvalidRho { entity, rho }` (since format version 3, item 14) | `Rho {rho} of {entity} must be greater than 0 and less than 1.` with `{rho}` a plain number in message form | |
| `InvalidSpline { entity, problem }` (item 14) | `{Entity} cannot be used: {reason}. Delete it and draw it again.` with `{reason}`: `Degree` "its degree must be 1 to 25", `TooFewPoints` "it has too few points for its degree", `KnotCount` "it has the wrong number of knots", `Knots` "its knots are not in a valid order", `WeightCount` "it does not have one weight per control point", `WeightNotPositive` "a weight is 0, negative or too close to 0", `RepeatedPoint` "it uses the same point twice" | |
| `InvalidPoint { entity, point }` (item 14) | `{Entity} is built on geometry that is not a point of this sketch. Delete it and draw it again.` | |
| `InvalidFont { entity }` (item 27) | `{Entity} names its font in a form Partsmith cannot read. Pick the font again.` | |
| `InvalidPath { entity, path }` (item 27) | `{Entity} is set along geometry that is not a curve of this sketch. Delete it and place it again.` | |
| `InvalidLink { entity, kind }` (item 26) | `{Entity} cannot follow the geometry its link names. Delete it and project the geometry again.` | |
| `LinkedDragTarget { target }` (item 26) | `This geometry follows other geometry. Break its link to drag it.` | |
| `InvalidToolInput { problem }` (item 14, section 3.21.1) | by `problem`: `NonFinite` `The tool got a value that is not a number. Draw it again.`; `NoMajorAxis` `The major axis needs an end away from the center. Click farther from the center.`; `NoMinorRadius` `The minor axis needs a point away from the major axis. Click farther from the major axis.`; `NoFocus` `The focus needs to be away from the vertex. Click farther from the vertex.`; `EndsMeet` `The curve would end where it starts. Pick an end away from the start.`; `Collinear` `A conic cannot bend at a control point on the line through its ends. Click the control point off that line.`; `Rho` `Rho must be greater than 0 and less than 1. Type a value in that range.`; `TooFewPoints` `A spline needs at least 2 points, or 3 when it is closed. Click more points.`; `RepeatedPoint` `A spline cannot run through two points in a row at the same place. Click each point at its own place.` | |
| `NoJunction { constraint }` (item 15, section 3.22.1) | `{title} needs the two curves to meet at an end of each. Make an end of one coincident with an end of the other, or delete the constraint.` | `DeleteConstraint` |
| `UnknownKnot { constraint, curve, knot }` (item 15) | `{title} uses a knot that {entity} does not have. Delete the constraint and place the point at a knot again.` with `{entity}` the words of `curve` | `DeleteConstraint` |
| `NotAPole { constraint, pole, curve }` (item 15) | `{title} uses {pole}, which is not a control point of {entity}. Pick one of its control points.` with `{pole}` the words of the `pole` entity and `{entity}` those of `curve` | `DeleteConstraint` |

Deserialization errors (unknown `type`, unknown field, wrong shape) are `serde` errors raised by the caller's JSON layer; their text comes from `serde_json`, which includes the detail of a `SketchError` raised while parsing (`PointRef`, `RegionKey`, `RegionLoop`, `RegionFingerprint`, `ChainKey`, `ChainFingerprint`). Features report them as invalid params with that text in the detail (features.md section 4.1).

### 4.2 `SolveIssue`

In a conflict, the constraints are listed newest first: in reverse document order, so `{title 1}` is the constraint added last.

| Issue | Message | Fixes |
| --- | --- | --- |
| `Conflicting` with two or more constraints | `In '{sketch}', {title 1} cannot hold together with {titles of the others}.` | for each constraint, newest first: `DeleteConstraint`, then `MakeReference` when it is a driving dimension |
| `Conflicting` with one constraint | `In '{sketch}', {title} cannot hold.` | `DeleteConstraint`, then `MakeReference` when it is a driving dimension |
| `Redundant`, `dimension: false` | `In '{sketch}', {title} is not needed: the other constraints already hold it.` | `DeleteConstraint` |
| `Redundant`, `dimension: true` | `In '{sketch}', {title} is not needed: the other constraints already set it.` | `MakeReference`, `DeleteConstraint` |
| `NotConverged` | `'{sketch}' could not be solved from its current shape. Undo the last change, or drag the geometry closer to the intended shape.` | none (hosts offer Undo) |

`SolveResult::issues(sketch)` returns one `Conflicting` (all conflicting ids, in document order) when `conflicting` is non-empty; then one `Redundant` per redundant id in document order (`dimension` is true for driving dimensional constraints); then `NotConverged` when `failed` is true and `conflicting` is empty. The `sketch` argument supplies type names and must be the sketch that was solved.

Feature status is defined by features/sketch.md section 3.3 (informative here): `Redundant` gives a warning, whose message joins the redundant messages with a space; `Conflicting` and `NotConverged` are errors without output, so features that use the sketch report `upstream_failed` with the sketch as the root. When a conflict or a failure follows a change of a dimension's value, the engine's cause line names the change ("This started after you changed Distance of 'Sketch 1' from 50 mm to 80 mm.") with its revert (engine.md section 3.21); the dimension editor (ui.md section 3.16.7) shows the same conflict sentence for a value it cannot apply.

### 4.3 `ProfileFinding`

| Finding | Message | Fixes |
| --- | --- | --- |
| `OpenEndpoint { entity, point, connect }` | `The end of {entity} at ({u}, {v}) is not connected to other geometry.` | `ConnectEnds { first, second }` from `connect`, when present |
| `Overlap { entities: [a, b], start, end }` | `{Entity a} and {entity b} overlap between ({u1}, {v1}) and ({u2}, {v2}). Delete one of them, or move it so they meet only at their ends.` | |
| `SelfIntersection { entities: [a, b], point }` | `{Entity a} and {entity b} cross at ({u}, {v}), which splits the outline into several regions.`; since item 14, with `a` twice (a spline that crosses itself): `{Entity a} crosses itself at ({u}, {v}), which splits the outline into several regions.` | |
| `ZeroLength { entity }` | line: `The line at ({u}, {v}) has no length and is ignored for profiles. Delete it.` at its start; circle: `The circle at ({u}, {v}) has no size and is ignored for profiles. Delete it.` at its center; arc: `The arc at ({u}, {v}) has no length and is ignored for profiles. Delete it.` at its start point; since item 14, ellipse: `The ellipse at ({u}, {v}) has no size and is ignored for profiles. Delete it.` at its center; elliptical arc and hyperbola with no size (an axis within the tolerance): `The {kind} at ({u}, {v}) has no size and is ignored for profiles. Delete it.` at its center, and otherwise `The {kind} at ({u}, {v}) has no length and is ignored for profiles. Delete it.` at its start point, with `{kind}` `elliptical arc` or `hyperbola`; parabola with its focus on its vertex (within the tolerance): `The parabola at ({u}, {v}) has its focus on its vertex and is ignored for profiles. Move the focus away from the vertex, or delete the parabola.` at its vertex, otherwise `The parabola at ({u}, {v}) has no length and is ignored for profiles. Delete it.` at its start point; flat conic: `The conic at ({u}, {v}) is flat and is ignored for profiles. Move its control point off the line through its ends, or delete it.` at its start, and a conic whose ends meet `The conic at ({u}, {v}) has no length and is ignored for profiles. Delete it.` at its start (this check runs first, section 3.13.1); spline of any kind: `The spline at ({u}, {v}) has no length and is ignored for profiles. Delete it.` at its first control point or fit point | |

A finding with `connect` stands for two open ends: a host that counts open ends ("2 ends are not connected", ui.md section 2.10) counts it twice.

### 4.4 Detail

`Display` of `SketchError`, `SolveIssue`, `ProfileFinding` and `ChainLoss` writes the variant name in snake_case, then, for each field in declaration order, a space, the field name, `=` and the value: ids and point references as written; strings (`text`, `target`, `reference`, `type_name`, `expected`) in double quotes, escaped as Rust's `{:?}` does; numbers in message form; booleans as `true` or `false`; unit-only enums in snake_case (`circle`, `normal_not_unit`); lists joined by `,`; points as `u,v`; a `Connection` as `first,second,gap`; a field that is `None` is left out. Examples: `unknown_entity constraint=c-9 entity=e-9`; `wrong_entity_kind constraint=c-9 type_name="parallel" entity=e-5 found=circle expected="a line"`; `conflicting constraints=c-1,c-2`; `open_endpoint entity=e-4 point=0,0.3 connect=e-4.end,e-1.start,0.3`; `non_finite_cursor`; since item 14 `invalid_tool_input problem=too_few_points` and `self_intersection entities=e-20,e-20 point=20,12.857143`; since item 15 `value_negative constraint=c-1 type_name="circle_distance" value=-1`, `no_junction constraint=c-9`, `unknown_knot constraint=c-9 curve=e-20 knot=0.5` and `not_a_pole constraint=c-9 pole=e-7 curve=e-20`. For chain losses: `deleted entities=e-8,e-9 all=true`; `not_curve entity=e-4 kind=point`; `disconnected end=e-1.end start=e-2.end gap=0.3`; `turns_back entities=e-1,e-2 point=40,0`; `invalid_chain_key text="e-1,,e-2"`.

### 4.5 `ChainLoss` (M2)

`render(context)` gives the reason clause that features put after `because` (features.md section 4): it starts in lower case and has no final period. The context is the chain's sketch (section 2.8). `fixes()` gives the sketch fixes, and `entity()` the entity a host shows (Show, features.md section 4.4).

| Loss | Reason | Fixes | `entity()` |
| --- | --- | --- | --- |
| `Deleted { entities, all: false }` | one entity: `one of them is no longer in the sketch`; `{n}` entities: `{n} of them are no longer in the sketch` | | None |
| `Deleted { entities, all: true }` | `none of them is in the sketch anymore` | | None |
| `NotCurve { entity, kind: Point }` | `{entity} is not a line or an arc`, and since item 14 `{entity} is not a curve` | | `entity` |
| `NotCurve { entity, kind: Circle }`, and since item 14 an ellipse or a periodic spline | `{entity} has no ends to join to the other curves` | | `entity` |
| `NotCurve { entity, kind: Text }` (item 27) | `{entity} is not a curve` | | `entity` |
| `Construction { entity }` | `{entity} is construction geometry` | | `entity` |
| `ZeroLength { entity }` | `{entity} has no length` | | `entity` |
| `Disconnected { end, start, gap }` | `{end} and {start} are {gap} apart`, with `{end}` and `{start}` written as `{point}` is (section 4: `the end of {entity}`, `the start of {entity}`) and `{gap}` a length with its unit | `ConnectEnds { first: end, second: start }` when `gap <= CONNECT_DISTANCE` and `end` and `start` name different entities | the entity of `start` |
| `TurnsBack { entities: [a, b], point }` | `{entity b} turns back along {entity a} at ({u}, {v})` | | `b` |
| `Crosses { entities: [a, b], point }` | `{entity a} and {entity b} cross at ({u}, {v})` | | `b` |
| `Crosses { entities: [a, a], point }` (item 14) | `{entity a} crosses itself at ({u}, {v})` | | `a` |

`{entity}` follows section 4's placeholders: `{n}` is a numeral (`2 of them`), and coordinates and lengths are written in the document units. The engine labels `ConnectEnds` as it labels it for a profile finding (`Connect the ends (0.3 mm apart)`, engine.md section 3.22). Examples in mm, on the sketches of section 6.23: `the end of the line from (0, 0) to (40, 0) and the end of the line from (40, 30) to (40, 0.3) are 0.3 mm apart`; `the arc from (40, 0) to (30, -10) around (40, -10) turns back along the line from (0, 0) to (40, 0) at (40, 0)`; `the line from (0, 0) to (40, 0) and the line from (40, 20) to (20, -20) cross at (30, 0)`.

## 5. Performance

### 5.1 Budgets

Measured single-threaded in a release build (`cargo bench -p partsmith-sketch --bench solver`) on the CI performance runner, which stands in for the "2022 mid-range laptop" of technical design section 14. A result over budget fails the benchmark; CI separately blocks a regression of more than 10% against the stored baseline (technical design section 16).

| Operation | Input | Budget |
| --- | --- | --- |
| `DragSession::update` | chain benchmark (5.2), 100 frames | median <= 4 ms, every frame <= 16 ms |
| `Solver::begin_drag` | chain benchmark | <= 50 ms |
| `Solver::solve` with diagnosis, geometry changes | chain benchmark with every `radius` value set to 6 | <= 50 ms |
| `Solver::solve`, satisfied input | chain benchmark | <= 10 ms |
| `Solver::solve` | the plate of section 2.9 with `c-10 = 100` | <= 0.5 ms |
| `build_profile` | grid benchmark (5.3) | <= 25 ms |
| `build_profile` | the plate of section 2.9 | <= 0.2 ms |
| `match_region` | each of the 722 regions of the grid benchmark (5.3) against its own `Region::reference()` (every call matches by key) | <= 2 ms for all 722 calls |
| `match_region` | the split grid (5.3), the reference the first cell had before the split (the call reaches step 2) | <= 0.5 ms |
| `match_region` | the redrawn long outline (5.3), the reference the long outline had before (the call finds one replacement, so step 2 stays linear in the length of a loop) | <= 2 ms |
| `union_regions` (M2) | the 722 regions of the grid benchmark (5.3), in profile order | <= 0.87 ms |
| `union_regions` (M2) | the one region of the long outline (5.3) | <= 0.44 ms |
| `build_chain` (M2) | the long outline (5.3) as one closed chain, key `e-p-0,e-p-1,...,e-p-999` | <= 5 ms |
| `chain_through` (M2) | the long outline (5.3), seed `e-p-0` | <= 5 ms |
| `DragSession::update` (M2 item 14) | curve chain benchmark (5.2), 100 frames | median <= 4 ms, every frame <= 16 ms |
| `DragSession::update`, then `display_curves` of the frame's entities (item 14) | curve chain benchmark (5.2), 100 frames | median <= 6 ms, every frame <= 16 ms |
| `Solver::begin_drag` (item 14) | curve chain benchmark | <= 50 ms |
| `Solver::solve` with diagnosis, geometry changes (item 14) | curve chain benchmark with every `radius` value set to 6 | <= 50 ms |
| `Solver::solve`, satisfied input (item 14) | curve chain benchmark | <= 10 ms |
| `display_curves` (item 14) | the curve chain benchmark's entities | <= 2 ms |
| `apply_recipe`, then `Solver::solve` and `display_curves` of the result (item 14, the preview of ADR 0080) | `fit_point_spline` of the 20 points `(10 i, 10 sin(i))`, `i = 0..19`, on an empty sketch | <= 4 ms |
| `build_profile` (item 14) | ellipse grid (5.3) | <= 50 ms |
| `build_profile` (item 14) | spline outline (5.3) | <= 25 ms |

The two `union_regions` rows follow [ADR 0057](../adr/0057-budgets-set-from-the-measured-median-plus-20-percent.md)'s rule. The union code of a3f4573, run unchanged against `partsmith-sketch` on the 4-core development container on 2026-11-07, read medians of 0.735, 0.716 and 0.721 ms for the grid and 0.364, 0.386 and 0.360 ms for the long outline. Each row is the median of the three plus 20 percent, rounded up to two significant digits ([ADR 0059](../adr/0059-curve-chains-and-the-region-union-in-the-sketch-crate.md)). The `build_chain` and `chain_through` rows are ceilings set before any code: a third of the 16 ms frame. M2's wave 4 sets them again by ADR 0057's rule (m2-plan.md gate 10).

The item 14 rows are ceilings set before any code, from the M1 rows of the same kind. M2's wave 4 sets them again by ADR 0057's rule (m2-plan.md gate 10). A drag frame on the wire carries the polylines of every entity (protocol.md open issue 10). The second item 14 drag row times each frame's `display_curves` with its `update`, and its median ceiling is the first row's 4 ms plus the `display_curves` row's 2 ms. The first drag row, the `begin_drag` row and the two `Solver::solve` rows are gate 9's chain rows.

Item 15 adds no row. Its rows are closed forms, evaluated in every frame as item 14's are (section 3.22.3), and none iterates: [ADR W2-2A-3](../adr/W2-2A-3-rows-of-the-remaining-constraints-and-the-scalar-value-kind.md) keeps arc length to circular arcs for that reason. Gate 9's curve chain holds none of them. When M2's wave 4 sets the rows again (m2-plan.md gate 10), it adds a drag row of a sketch that holds each item 15 type, with a `smooth` at a spline's end.

The WebAssembly build is expected within twice these numbers so a drag frame stays inside the 16 ms frame budget of the technical design; it is tracked but not gated by this spec.

### 5.2 Chain benchmark (500 constraints)

A chain of 25 rigid slot links, pinned at the origin, each free to rotate about its left pivot. It is one connected component with 200 entities, 500 constraints and 25 DOF, and dragging its free end moves every link. It is generated, not stored, by `fn chain_benchmark() -> (SketchParams, DimensionValues)` in `crates/partsmith-sketch/tests/common/benchmark.rs`, which the bench target includes with `#[path]`.

For link `k = 0..24`: `theta_k = +30 deg` for even `k` and `-30 deg` for odd `k`; `u_k = (cos theta_k, sin theta_k)`; `n_k = (-sin theta_k, cos theta_k)`; pivots `p_0 = (0, 0)` and `p_(k+1) = p_k + 20 u_k`; `m_k = p_k + 10 u_k`. Entities in this order, ids with `k` in decimal:

| Id | Entity |
| --- | --- |
| `e-k-t` | line from `p_k + 5 n_k` to `p_(k+1) + 5 n_k` |
| `e-k-ar` | arc, center `p_(k+1)`, radius 5, `start_angle = theta_k - pi/2`, `end_angle = theta_k + pi/2` |
| `e-k-b` | line from `p_(k+1) - 5 n_k` to `p_k - 5 n_k` |
| `e-k-al` | arc, center `p_k`, radius 5, `start_angle = theta_k + pi/2`, `end_angle = theta_k + 3 pi/2` |
| `e-k-c` | circle, center `p_(k+1)`, radius 2 |
| `e-k-m` | construction line from `p_k` to `p_(k+1)` |
| `e-k-p` | point at `m_k` |
| `e-k-n` | construction line from `m_k - 5 n_k` to `m_k + 5 n_k` |

Constraints `c-k-1` to `c-k-20`, in this order:

1. `coincident [e-k-t.end, e-k-ar.end]`
2. `coincident [e-k-ar.start, e-k-b.start]`
3. `coincident [e-k-b.end, e-k-al.end]`
4. `coincident [e-k-al.start, e-k-t.start]`
5. `tangent [e-k-t, e-k-ar]`
6. `tangent [e-k-b, e-k-ar]`
7. `tangent [e-k-b, e-k-al]`
8. `tangent [e-k-t, e-k-al]`
9. `equal [e-k-ar, e-k-al]`
10. `radius e-k-ar`, expr `5 mm`, value 5
11. `coincident [e-k-m.start, e-k-al.center]`
12. `coincident [e-k-m.end, e-k-ar.center]`
13. `distance` line `e-k-m`, expr `20 mm`, value 20
14. `midpoint` point `e-k-p`, line `e-k-m`
15. `concentric [e-k-c, e-k-ar]`
16. `diameter e-k-c`, expr `4 mm`, value 4
17. `symmetric [e-k-n.start, e-k-n.end]` about `e-k-m`
18. `point_on_object` point `e-k-p`, curve `e-k-n`
19. `distance` line `e-k-n`, expr `10 mm`, value 10
20. for `k = 0`: `fix e-0-al.center`; for `k >= 1`: `coincident [e-(k-1)-ar.center, e-k-al.center]`

Every tangent has a touch point (section 3.6.4). The generated geometry satisfies every constraint (largest residual about `1e-13`). The free end `e-24-ar.center` starts at about `(433.0127, 10)` (`25 * 20 * cos 30 deg`, `20 * sin 30 deg`); `start` below is its exact generated value.

Drag scenario: `begin_drag` with `Point { point: "e-24-ar.center" }`, then 100 frames with `cursor_i = start + i * (-1, 1)` mm for `i = 1..100`, each frame's result being the next frame's warm start. Every cursor is within reach of the chain.

The *curve chain benchmark* (M2 item 14, m2-plan.md gate 9) is `fn curve_chain_benchmark()` in the same file: the chain benchmark with, after link `k`'s eight entities, these seven, and after its twenty constraints these thirteen. It has 375 entities, 825 constraints and still 25 DOF. With `h = sqrt(27)`:

| Id | Entity |
| --- | --- |
| `e-k-el` | ellipse, center `m_k`, `major` `4 u_k`, `minor_radius` 2 |
| `e-k-co` | construction conic from `p_k + 5 n_k` through control `m_k + 10 n_k` to `p_(k+1) + 5 n_k`, `rho` 0.5 |
| `e-k-s0` | construction point at `p_k - 5 n_k` |
| `e-k-s1` | construction point at `p_k - 5 n_k + h u_k - 3 n_k` |
| `e-k-s2` | construction point at `p_(k+1) - 5 n_k - h u_k - 3 n_k` |
| `e-k-s3` | construction point at `p_(k+1) - 5 n_k` |
| `e-k-bs` | `bspline` of degree 3 on `e-k-s0` to `e-k-s3`, knots `[0, 0, 0, 0, 1, 1, 1, 1]` |

Constraints `c-k-21` to `c-k-33`, in this order: `coincident [e-k-el.center, e-k-p]`; `point_on_object e-k-el.major on e-k-m`; `distance [e-k-el.center, e-k-el.major] = 4`; `distance [e-k-el.center, e-k-el.minor] = 2`; `coincident [e-k-co.start, e-k-t.start]`; `coincident [e-k-co.end, e-k-t.end]`; `point_on_object e-k-co.control on e-k-n`; `distance [e-k-co.control, e-k-p] = 10`; `coincident [e-k-s0, e-k-b.end]`; `coincident [e-k-s3, e-k-b.start]`; `distance [e-k-s0, e-k-s1] = 6`; `distance e-k-s1 to e-k-b = 3`; `symmetric [e-k-s1, e-k-s2] about e-k-n`. The generated geometry satisfies every constraint. The drag scenario is the chain benchmark's. The conic links `e-k-co` with `c-k-25` to `c-k-28` belong to the group of section 6.26 that a cut by m2-plan.md risk 11 moves. Without them the curve chain has 350 entities, 725 constraints and still 25 DOF, since each conic's six parameters are fixed by its own six rows, and tests 385 and 388 state what it gives. Gate 9 also names fixed projected entities: they are linked entities, which item 26 builds in wave 3 (section 3.20.7), and its spec adds them to the curve chain.

### 5.3 Profile benchmarks

401 curves: 20 horizontal lines `e-h-i` from `(-5, 5i)` to `(100, 5i)` and 20 vertical lines `e-v-j` from `(5j, -5)` to `(5j, 100)` for `i, j = 0..19`, and a circle `e-c-i-j` of radius 1 centered in every cell, at `(5j + 2.5, 5i + 2.5)` for `i, j = 0..18`. The profile has 722 regions (361 cells with one hole each, 361 discs), 80 open endpoints and no other findings.

The *split grid* adds `line e-x (-3, 1.2)->(50, 1.2)`: it crosses the first row of cells below their discs (which span v 1.5 to 3.5) and ends on `e-v-10`, so it splits each of the 10 cells from u 0 to 50 in two, and its piece left of u = 0 is a dangling end more than `CONNECT_DISTANCE` from every other open end. The *first cell* is the region bounded by `e-h-0`, `e-h-1`, `e-v-0` and `e-v-1`, with the hole `e-c-0-0`.

The *long outline* is a closed polygon of 1000 lines: `e-p-i` runs from point `i` to point `i + 1` (point 999 to point 0 for `e-p-999`), where point `i` is `(100 cos(2 pi i / 1000), 100 sin(2 pi i / 1000))`, for `i = 0..999`. The *redrawn long outline* deletes `e-p-0` and adds `e-q` between the same two points, after the other lines. The chain rows use the long outline as it is. Its 1000 lines meet end to start. `e-p-0,e-p-1,...,e-p-999` is one closed chain.

The *ellipse grid* (item 14) is the grid with each circle `e-c-i-j` replaced by an ellipse with the same id and center, `major` `(1.2, 0)` and `minor_radius` 0.8. It has 722 regions (361 cells with one hole each, 361 ellipse discs) and 80 open endpoints. The *spline outline* (item 14) is a periodic `fit_spline` `e-s` through 100 point entities `e-s-i` at `(100 cos(2 pi i / 100), 100 sin(2 pi i / 100))`, `i = 0..99`, crossed by 19 lines `e-l-i` from `(-110, 10 i - 90)` to `(110, 10 i - 90)`, `i = 0..18`. It has 20 regions and 38 open endpoints.

### 5.4 Harness

`crates/partsmith-sketch/benches/solver.rs` with `harness = false` in `Cargo.toml`, using only `std::time::Instant` (no benchmark framework dependency). Each scenario runs 3 warm-up repetitions, then 21 measured repetitions (the drag scenario: 5 repetitions of 100 frames, all frames pooled). It prints scenario, median and maximum, and exits with status 1 naming every scenario over budget. The correctness of the same scenarios is checked without timing by ordinary tests (section 6.14). Since M2 item 14 it also runs the item 14 rows of section 5.1: the curve chain drag as the chain drag (5 repetitions of 100 frames, pooled), once timing `update` alone and once timing each frame from the start of its `update` to the end of `display_curves` of its entities, and the curve chain's `begin_drag`, its solve with every `radius` value set to 6, its satisfied solve, `display_curves` of the curve chain, the tool preview, the ellipse grid and the spline outline as the other scenarios. Tests 385 to 389 (section 6.26) check their correctness.

## 6. Acceptance tests

Tests live in `crates/partsmith-sketch/tests/` (suggested files: `json.rs`, `validation.rs`, `placement.rs`, `solve.rs`, `diagnosis.rs`, `drag.rs`, `profile.rs`, `regions.rs`, `messages.rs`, `properties.rs`, `benchmark_scenarios.rs`, with shared fixtures in `tests/common/`). They use only the public API.

### 6.0 Shorthand and fixtures

- Entities: `point e-1 (x, y)`; `line e-1 (x1, y1)->(x2, y2)`; `cline` is a construction line; `circle e-1 c(x, y) r R`; `arc e-1 c(x, y) r R from A0 to A1` (radians; `pi` is `std::f64::consts::PI`).
- Constraints use their JSON type and fields: `c-1 coincident [e-1.end, e-2.start]`; `c-2 horizontal e-1` (line form); `c-2 horizontal [e-1, e-2]` (points form); `c-3 fix e-1.start`; `c-4 point_on_object e-2 on e-1`; `c-5 midpoint e-2 of e-1`; `c-6 symmetric [e-1, e-2] about e-3`.
- Dimensions: `c-7 distance [e-1, e-2] = 10` is the points form with `expr` `"10 mm"` and `DimensionValues` entry `c-7: 10.0`; `c-7 distance e-1 = 10` is the line form; `c-7 distance e-2 to e-1 = 5` is the point-line form; `c-8 angle [e-1, e-2] = 45 deg` has `expr` `"45 deg"` and value `pi / 4`; a trailing `ref` (as in `c-9 distance [e-1, e-2] ref`) means `driving: false`, `expr` `"7 mm"`, and no value passed.
- `origin`, `x_axis` and `y_axis` in constraints are the reserved references of section 3.16.
- The plane is `{"kind": "origin", "plane": "XY"}` unless stated. `solve(S)` means `NativeSolver.solve(&S, &values)` with the values implied by the shorthand.
- Expected coordinates hold within `1e-9` unless the test says "bitwise" or gives another tolerance. "Unchanged" means bitwise equal to the input.
- `RECT`: `line e-1 (0,0)->(80,0)`, `line e-2 (80,0)->(80,50)`, `line e-3 (80,50)->(0,50)`, `line e-4 (0,50)->(0,0)`; `c-1 coincident [e-1.end, e-2.start]`, `c-2 coincident [e-2.end, e-3.start]`, `c-3 coincident [e-3.end, e-4.start]`, `c-4 coincident [e-4.end, e-1.start]`, `c-5 horizontal e-1`, `c-6 horizontal e-3`, `c-7 vertical e-2`, `c-8 vertical e-4`.
- `PLATE`: the sketch of section 2.9 with values `{c-10: 80, c-11: 50, c-15: 25, c-16: 10}`.

### 6.1 JSON and schema

1. `{"id": "e-1", "type": "line", "start": [0, 0], "end": [80, 0]}` deserializes to `SketchEntity { id: e-1, geometry: Line { start: [0.0, 0.0], end: [80.0, 0.0] }, construction: false }`, and `serde_json::to_string` of that value is exactly `{"id":"e-1","type":"line","start":[0.0,0.0],"end":[80.0,0.0]}`.
2. `{"id": "e-6", "type": "line", "start": [40, 0], "end": [40, 50], "construction": true}` re-serializes to `{"id":"e-6","type":"line","start":[40.0,0.0],"end":[40.0,50.0],"construction":true}`.
3. The same line with `"construction": false` re-serializes without a `construction` key.
4. The point, circle and arc examples of section 2.3 re-serialize with keys in the orders `id, type, position`, `id, type, center, radius` and `id, type, center, radius, start_angle, end_angle`.
5. Each of these fails to deserialize as `SketchEntity`: `{"id": "e-1", "type": "ellipse", "center": [0, 0]}`; `{"id": "e-1", "type": "line", "start": [0, 0]}`; `{"id": "e-1", "type": "point", "position": [0, 0], "color": "red"}`; `{"id": "e-1", "type": "point", "position": [0, 0, 0]}`; `{"id": "e 1", "type": "point", "position": [0, 0]}`.
6. Every M1 constraint example of section 2.5, `c-1` to `c-30`, deserializes, and `serde_json::to_string` of the value equals the example with all spaces after `:` and `,` removed (these records contain no numbers). Since M2 item 15, tests 410 and 450 check the examples after `c-30`.
7. `{"id": "c-2", "type": "distance", "points": ["e-1", "e-2"], "expr": "10 mm", "driving": true}` re-serializes to `{"id":"c-2","type":"distance","points":["e-1","e-2"],"expr":"10 mm"}`.
8. Each of these fails to deserialize as `SketchConstraint`: `{"id": "c-1", "type": "horizontal"}`; `{"id": "c-1", "type": "horizontal", "line": "e-1", "points": ["e-1.start", "e-2"]}`; `{"id": "c-1", "type": "distance", "points": ["e-1", "e-2"], "line": "e-3", "expr": "1"}`; `{"id": "c-1", "type": "radius", "curve": "e-1"}`; `{"id": "c-1", "type": "parallel", "lines": ["e-1"]}`; `{"id": "c-1", "type": "smooth", "curves": ["e-1"]}`; `{"id": "c-1", "type": "coincident", "points": ["e-1.mid", "e-2"]}`; `{"id": "c-1", "type": "block", "targets": ["e-1", "e-2"]}` (an unknown type: a Block writes `fix` records, section 3.22.8). (Before M2 item 15 the `smooth` case had two curves, an unknown type then. Since item 15 `smooth` is a type, and one curve does not match its shape, section 2.5.)
9. `PointRef::from_str`: `"e-1.start"` gives `{e-1, Start}`, `"e-1.end"` gives `End`, `"e-5.center"` gives `Center`, `"e-7"` gives `Point`, `"f_Sk-2"` gives `Point`.
10. `PointRef::from_str` fails with `InvalidPointRef { text }` (text equal to the input) for `""`, `".start"`, `"e-1."`, `"e-1.mid"`, `"e-1.start.end"`, `"e 1"`, `"e-1.Start"`, and a 65-character id.
11. For every valid string of test 9, `to_string()` returns the input and `serde_json::to_string` returns it quoted.
12. Planes: `{"kind": "origin", "plane": "XZ"}` gives `Origin { plane: Xz }`; `{"kind": "origin", "plane": "xz"}` fails; `{"kind": "datum", "feature": "f-dp1"}` round-trips; the face example of section 2.2 re-serializes to `{"kind":"face","body":"b-1","face":{"q":"f-ext1/end-cap","fp":"plane|n=0,0,1|c=40,25,30|a=4000|adj=4,4"},"fallback":{"origin":[0.0,0.0,30.0],"x_axis":[1.0,0.0,0.0],"normal":[0.0,0.0,1.0]}}`; the same face example without `body` fails to deserialize.
13. `{"plane": {"kind": "origin", "plane": "XY"}}` deserializes as `SketchParams` with empty `entities` and `constraints` and re-serializes to `{"plane":{"kind":"origin","plane":"XY"},"entities":[],"constraints":[]}`.
14. The `PLATE` record without `id`, `type` and `name` deserializes as `SketchParams` with 6 entities and 16 constraints; serializing and deserializing it again gives an equal value.
15. In `serde_json::to_value(schemars::schema_for!(SketchParams))`, the strings that appear as a `const` value, or as the only element of an `enum`, of a property named `type` are exactly the 39 names `point, line, circle, arc`, the eight curve kinds of section 2.12 (`ellipse, elliptical_arc, parabola, hyperbola, conic, bspline, fit_spline, fixed_spline`, since item 14, test 335), the 19 constraint types of section 2.5 and the eight of its item 15 list (`smooth, arc_length, circle_distance, symmetric_curves, arc_midpoint, refraction, knot_point, weight`, since item 15, test 410; 31 names before), and those of a property named `kind` are exactly `origin, datum, face`; the schema text contains the `PointRef` pattern of section 2.4 and the strings `"XY"`, `"XZ"`, `"YZ"`.
16. `serde_json::to_string(&solve(PLATE))` has top-level keys in the order `status, failed, entities, dof, redundant, conflicting, entity_states, measured`; for an empty sketch the string contains `"redundant":[]`, `"conflicting":[]`, `"entity_states":{}` and `"measured":{}`.
17. The `DragTarget`, `ProfileFinding`, `ProfileCurve`, `RegionMatch` and `RegionRef` examples of section 2 round-trip (deserialize, serialize, deserialize gives an equal value), and a serialized `Region` has keys in the order `key, outer, holes, area, centroid`.

### 6.2 Validation

18. `RECT` and `PLATE` validate.
19. Two entities with id `e-1` fail with `DuplicateId { id: e-1 }`.
20. `RECT` plus a constraint with id `e-2` (`horizontal e-1`) fails with `DuplicateId { id: e-2 }`.
21. `RECT` plus `c-9 coincident [e-1.end, e-9.start]` fails with `UnknownEntity { constraint: c-9, entity: e-9 }`.
22. `RECT` plus `c-9 coincident [e-1.center, e-2.start]` fails with `InvalidPointRole { constraint: c-9, point: e-1.center, kind: Line }`.
23. `circle e-5 c(0,0) r1` and `line e-1 (0,0)->(1,0)` with `c-1 coincident [e-5.start, e-1.start]` fail with `InvalidPointRole { point: e-5.start, kind: Circle }`.
24. `point e-7 (0,0)` and `line e-1 (0,0)->(1,0)` with `c-1 coincident [e-7.start, e-1.start]` fail with `InvalidPointRole { point: e-7.start, kind: Point }`.
25. `RECT` plus `c-9 coincident [e-1, e-2.start]` (bare line id in a point field) fails with `InvalidPointRole { point: e-1, kind: Line }`.
26. `RECT` plus `c-9 fix e-1` (bare line id) validates.
27. `RECT` plus `circle e-5 c(40,25) r5` and `point e-7 (1,1)`, plus one of these constraints `c-9`, fails with `WrongEntityKind` as listed: `parallel [e-1, e-5]`: entity e-5, found Circle, expected "a line"; `tangent [e-1, e-2]`: entity e-2, found Line, expected "a curve that is not a line" ("a circle or arc" before item 14); `equal [e-1, e-5]`: entity e-5, found Circle, expected "a line"; `equal [e-5, e-1]`: entity e-1, found Line, expected "a circle or arc"; `radius e-1`: entity e-1, found Line, expected "a circle or arc"; `point_on_object e-1.start on e-7`: entity e-7, found Point, expected "a curve" ("a line, circle or arc" before item 14); `concentric [e-5, e-1]`: entity e-1, expected "a circle, arc, ellipse, elliptical arc or hyperbola" ("a circle or arc" before item 14). The three strings change in item 14's spec step (section 3.4), as test 15 does.
28. `RECT` plus `c-9 parallel [e-1, e-1]` fails with `SameEntity { constraint: c-9, entity: e-1 }`.
29. `RECT` plus `c-9 coincident [e-1.start, e-1.end]` fails with `SameEntity { entity: e-1 }`.
30. `point e-7 (0,0)` with `c-1 horizontal [e-7, e-7]` fails with `SamePoint { point: e-7 }`; `RECT` plus `c-9 horizontal [e-1.start, e-1.end]` validates.
31. `RECT` plus each of these `c-9` fails with `PointOnOwnEntity`: `point_on_object e-1.start on e-1` (point e-1.start, entity e-1); `midpoint e-1.end of e-1`; `distance e-2.start to e-2 = 1`; `symmetric [e-1.start, e-3.start] about e-3` (point e-3.start, entity e-3).
32. `circle e-5 c(0,0) r-1` fails with `NegativeRadius { entity: e-5, kind: Circle, radius: -1 }`; `circle e-5 c(0,0) r0` validates; `arc e-6 c(0,0) r-2 from 0 to 1` fails with `kind: Arc`.
33. A line built in Rust with `start: [f64::NAN, 0.0]` fails with `NonFiniteGeometry`; an arc with `end_angle: f64::INFINITY` fails with `NonFiniteGeometry`.
34. A face plane whose fallback normal is `[0, 0, 2]` fails with `InvalidPlacement { reason: NormalNotUnit }`; with normal `[0, 0, 1]` and x axis `[1, 0, 0.1]`, `XAxisNotUnit`; with normal `[0, 0, 1]` and x axis `[0.6, 0, 0.8]`, `NotPerpendicular`.
35. Check order: a sketch with a negative-radius circle `e-5` and a constraint naming the unknown `e-9` fails with `NegativeRadius`; a sketch with a duplicate id and a negative radius fails with `DuplicateId`.
36. `driving_dimensions()` of a sketch with `c-1 distance [e-7, e-8] = 10`, `c-2 angle [e-1, e-2] = 30 deg`, `c-3 radius e-5 ref` and `c-4 coincident [e-1.start, e-7]` returns exactly `[(c-1, "10 mm", Length), (c-2, "30 deg", Angle)]`.
37. `value_kind()` is `Length` for `distance`, `horizontal_distance`, `vertical_distance`, `radius`, `diameter`, `Angle` for `angle`, `None` for `coincident`; `type_name()` returns the JSON names; `referenced_entities()` of `symmetric [e-1.start, e-2] about e-3` is `[e-1, e-2, e-3]` and of `distance [e-1.start, e-1.end] = 1` is `[e-1]`.

### 6.3 Dimension values

In tests 38 to 45: `point e-1 (0,0)`, `point e-2 (3,4)`, `circle e-3 c(10,10) r2`, `line e-4 (0,10)->(10,10)`.

38. `c-1 distance [e-1, e-2]` with empty values fails with `MissingValue { constraint: c-1 }`.
39. `c-1 radius e-3` with value 0 fails with `ValueNotPositive { value: 0, points: false }`; with value -1, `value: -1`.
40. `c-1 distance [e-1, e-2]` with value 0 fails with `ValueNotPositive { points: true }`.
41. `c-1 distance e-4` (line form) with value 0 fails with `ValueNotPositive { points: false }`.
42. `c-1 distance e-1 to e-4` with value 0 and `c-2 fix e-4` solves e-1 to (0, 10); with value -1 it fails with `ValueNegative { constraint: c-1, type_name: "distance", value: -1 }` (`type_name` since M2 item 15, section 2.8).
43. `c-1 horizontal_distance [e-1, e-2]` with value -5 solves; afterwards `e-2.x - e-1.x = -5`.
44. Values `f64::NAN` and `f64::INFINITY` for `c-1 distance [e-1, e-2]` fail with `NonFiniteValue`.
45. With only `c-1 distance [e-1, e-2] ref` and values `{c-1: 99, x-1: 1}`, `solve` succeeds, returns the entities unchanged, and `measured` is `{c-1: 5}`.

### 6.4 Placement

46. `OriginPlane::Xy.placement().to_world([3, 4])` is `[3, 4, 0]` and its `y_axis()` is `[0, 1, 0]`.
47. `Xz`: `to_world([3, 4])` is `[3, 0, 4]`, `y_axis()` is `[0, 0, 1]`.
48. `Yz`: `to_world([3, 4])` is `[0, 3, 4]`, `y_axis()` is `[0, 0, 1]`.
49. `on_plane([0, 0, 30], [0, 0, 1], &Xy.placement())` is `{origin [0, 0, 30], x_axis [1, 0, 0], normal [0, 0, 1]}`.
50. `on_plane([5, 5, 10], [0, 0, 2], &{origin [1, 2, 3], x_axis [0.6, 0, 0.8], normal [-0.8, 0, 0.6]})` is `{origin [1, 2, 10], x_axis [1, 0, 0], normal [0, 0, 1]}`.
51. `on_plane([0, 0, 10], [0, 0, 1], &{origin [0, 0, 0], x_axis [0, 0, 1], normal [-1, 0, 0]})` uses the hint's y axis: `{origin [0, 0, 10], x_axis [0, 1, 0], normal [0, 0, 1]}`.
52. `on_plane` with normal `[0, 0, 0]` fails with `InvalidPlacement { reason: ZeroNormal }`; with a `NAN` in `plane_point`, `NonFinite`.
53. `validate()` succeeds for the three origin placements.

### 6.5 Solving one constraint at a time

Expected values below were checked against a reference implementation of sections 3.6 and 3.7. Unless stated, `failed` is false and `redundant` and `conflicting` are empty.

54. Satisfied input: `line e-1 (0,0)->(10,0)`, `c-1 horizontal e-1`. Entities unchanged (bitwise); `dof` 3; status `under_constrained`.
55. Coincident: `line e-1 (0,0)->(10,0)`, `line e-2 (10,2)->(20,2)`, `c-1 coincident [e-1.end, e-2.start]`. Both points become (10, 1) and are bitwise equal; `e-1.start` and `e-2.end` unchanged; `dof` 6.
56. Horizontal: `line e-1 (0,0)->(10,1)`, `c-1 horizontal e-1` gives (0, 0.5)->(10, 0.5) with both u coordinates unchanged; `dof` 3.
57. Vertical: `line e-1 (0,0)->(1,10)`, `c-1 vertical e-1` gives (0.5, 0)->(0.5, 10).
58. Horizontal, points form: `point e-1 (0,0)`, `point e-2 (5,2)`, `c-1 horizontal [e-1, e-2]` gives e-1 (0, 1), e-2 (5, 1).
59. Fix wins over the mean: `line e-1 (0,0)->(10,1)`, `c-1 fix e-1.start`, `c-2 horizontal e-1` gives (0,0)->(10,0); `dof` 1.
60. Point on a fixed line: `line e-1 (0,0)->(10,0)`, `point e-2 (5,3)`, `c-1 fix e-1`, `c-2 point_on_object e-2 on e-1` gives e-2 (5, 0); `dof` 1.
61. Point on a fixed circle: `circle e-1 c(0,0) r5`, `point e-2 (6,8)`, `c-1 fix e-1`, `c-2 point_on_object e-2 on e-1` gives e-2 (3, 4); `dof` 1.
62. Point on a circle with free radius: as test 61 but `c-1 fix e-1.center`. Result: e-2 (4.5, 6), radius 7.5, center unchanged; `dof` 2.
63. Point on an arc's circle outside its range: `arc e-1 c(0,0) r5 from 0 to pi/2`, `point e-2 (-6,-8)`, `c-1 fix e-1`, `c-2 point_on_object e-2 on e-1` gives e-2 (-3, -4).
64. Parallel: `line e-1 (0,0)->(10,0)`, `line e-2 (0,5)->(10,6)`, `c-1 fix e-1`, `c-2 parallel [e-1, e-2]` gives e-2 (-0.05, 5.5)->(10.05, 5.5); `dof` 3.
65. Perpendicular: as test 64 with `line e-2 (5,1)->(6,11)` and `c-2 perpendicular [e-1, e-2]` gives e-2 (5.5, 0.95)->(5.5, 11.05).
66. Tangent, line and circle above it: `line e-1 (0,0)->(10,0)`, `circle e-2 c(5,3) r2`, `c-1 fix e-1`, `c-2 tangent [e-1, e-2]` gives e-2 c(5, 2.5) r 2.5; `dof` 2.
67. Tangent keeps the side: as test 66 with `circle e-2 c(5,-3) r2` gives c(5, -2.5) r 2.5.
68. Tangent circles, external: `circle e-1 c(0,0) r5`, `circle e-2 c(12,0) r3`, `c-1 fix e-1`, `c-2 tangent [e-1, e-2]` gives e-2 c(10, 0) r5.
69. Tangent circles, internal: `circle e-1 c(0,0) r10`, `circle e-2 c(3,0) r5`, `c-1 fix e-1`, `c-2 tangent [e-1, e-2]` gives e-2 c(4, 0) r6.
70. Tangent at a touch point, satisfied: `arc e-2 c(0,0) r5 from 0 to pi/2`, `line e-1 (0,5)->(-10,5)`, `c-1 coincident [e-2.end, e-1.start]`, `c-2 tangent [e-1, e-2]`. Entities unchanged; `dof` 6; `redundant` empty.
71. Tangent at a touch point, solved: as test 70 with `line e-1 (0,5)->(-10,6)`. Afterwards `e-1.start` equals e-2's end point within 1e-9, and `abs(dot(unit(e-1.end - e-1.start), unit(e-1.start - e-2.center))) <= 1e-10`; `dof` 6.
72. Collinear: `line e-1 (0,0)->(10,0)`, `line e-2 (12,1)->(20,3)`, `c-1 fix e-1`, `c-2 collinear [e-1, e-2]` gives e-2 (12,0)->(20,0).
73. Concentric with a fixed circle: `circle e-1 c(0,0) r5`, `circle e-2 c(1,2) r2`, `c-1 fix e-1`, `c-2 concentric [e-1, e-2]` gives e-2 c(0,0) with radius unchanged.
74. Concentric, both free: `circle e-1 c(0,0) r5`, `circle e-2 c(2,4) r1`, `c-1 concentric [e-1, e-2]` gives both centers (1, 2); radii unchanged.
75. Equal lines: `line e-1 (0,0)->(10,0)`, `line e-2 (0,5)->(6,5)`, `c-1 fix e-1`, `c-2 equal [e-1, e-2]` gives e-2 (-2,5)->(8,5).
76. Equal circle and arc: `circle e-1 c(0,0) r4`, `arc e-2 c(20,0) r2 from 0 to pi/2`, `c-1 fix e-2`, `c-2 equal [e-1, e-2]` gives e-1 radius 2 with center unchanged.
77. Symmetric: `point e-1 (-3,1)`, `point e-2 (5,3)`, `line e-3 (0,-10)->(0,10)`, `c-1 fix e-3`, `c-2 symmetric [e-1, e-2] about e-3` gives e-1 (-4, 2), e-2 (4, 2).
78. Midpoint of a fixed line: `line e-1 (0,0)->(10,0)`, `point e-2 (4,1)`, `c-1 fix e-1`, `c-2 midpoint e-2 of e-1` gives e-2 (5, 0); `dof` 0.
79. Midpoint, both free: `line e-1 (0,0)->(10,0)`, `point e-2 (7,3)`, `c-1 midpoint e-2 of e-1` gives e-2 (17/3, 1) and e-1 (2/3, 1)->(32/3, 1); `dof` 4.
80. Distance between points: `point e-1 (0,0)`, `point e-2 (3,4)`, `c-1 fix e-1`, `c-2 distance [e-1, e-2] = 10` gives e-2 (6, 8); `dof` 1.
81. Line length: `line e-1 (0,0)->(3,4)`, `c-1 distance e-1 = 10` gives (-1.5, -2)->(4.5, 6); `dof` 3.
82. Point-line distance keeps the side: `line e-1 (0,0)->(10,0)`, `c-1 fix e-1`, `point e-2 (5,2)`, `c-2 distance e-2 to e-1 = 5` gives e-2 (5, 5); with `point e-2 (5,-2)` it gives (5, -5).
83. Horizontal distance: `point e-1 (1,0)`, `point e-2 (4,0)`, `c-1 horizontal_distance [e-1, e-2] = 5` gives e-1 (0, 0), e-2 (5, 0).
84. Horizontal distance is signed: `point e-1 (0,0)`, `point e-2 (4,2)`, `c-1 fix e-1`, `c-2 horizontal_distance [e-1, e-2] = -3` gives e-2 (-3, 2).
85. Vertical distance, line form: `line e-1 (0,0)->(0,4)`, `c-1 fix e-1.start`, `c-2 vertical_distance e-1 = 10` gives (0,0)->(0,10).
86. Radius of a circle: `circle e-1 c(1,2) r3`, `c-1 radius e-1 = 7.5` gives radius 7.5, center unchanged.
87. Radius of an arc: `arc e-1 c(0,0) r5 from 0 to pi/2`, `c-1 fix e-1.center`, `c-2 radius e-1 = 10` gives radius 10, `start_angle` 0 and `end_angle` pi/2 within 1e-12, center unchanged; `dof` 2.
88. Diameter: `circle e-1 c(1,2) r3`, `c-1 diameter e-1 = 10` gives radius 5.
89. Angle: `line e-1 (0,0)->(10,0)`, `line e-2 (0,0)->(10,8)`, `c-1 fix e-1`, `c-2 fix e-2.start`, `c-3 angle [e-1, e-2] = 45 deg` gives e-2.end (82/9, 82/9); `dof` 1.
90. Angle is modulo pi: as test 89 with `line e-2 (0,0)->(-10,-8)` gives e-2.end (-82/9, -82/9).
91. Angle order: as test 89 with `line e-2 (0,0)->(10,-4)` and `c-3 angle [e-2, e-1] = 30 deg` gives e-2.end (9.423691638338171, -5.440770904154568).
92. Whole-entity fix: `circle e-1 c(0,0) r5`, `c-1 fix e-1`, `c-2 radius e-1 = 6` gives `conflicting` [c-1, c-2], `failed` true, e-1 unchanged.

### 6.6 Solve behavior

93. Untouched components: `line e-1 (0.1,0.2)->(0.30000000000000004,0.7)` with no constraint, plus `line e-2 (0,0)->(10,1)` with `c-1 horizontal e-2`: e-1 is unchanged (bitwise) and e-2 is (0, 0.5)->(10, 0.5).
94. Arcs the solver does not change keep their stored angles: an unconstrained `arc e-1 c(0,0) r5 from 7 to 8` is returned with `start_angle` 7.0 and `end_angle` 8.0 bitwise.
95. Angle normalization: `arc e-1 c(0,0) r5 from -pi/2 to pi/2`, `c-1 fix e-1.center`, `c-2 radius e-1 = 6` gives radius 6, `start_angle` 4.71238898038469 (3 pi/2) and `end_angle` pi/2, both within 1e-12.
96. Idempotence: solving a sketch made of test 64's constraints and its output entities returns those entities bitwise.
97. Determinism: solving test 64 twice in one thread, and once in a spawned thread, gives bitwise-equal `SolveResult`s. On `wasm32-unknown-emscripten`, which this repository builds without threads (the web core runs in one worker), the spawned thread is left out and the two solves in one thread are compared.
98. Merged points take their mean: `line e-1 (0,0)->(10,0)`, `line e-2 (0.3,0)->(10,5)`, `line e-3 (0,0.3)->(0,10)`, `c-1 coincident [e-1.start, e-2.start]`, `c-2 coincident [e-1.start, e-3.start]`: the three start points are bitwise equal and within 1e-12 of (0.1, 0.1).
99. Order, ids and flags are kept: in test 64 with e-2 marked construction, `entities[1]` is e-2 with `construction` true.
100. Empty sketch: `dof` 0, status `fully_constrained`, `failed` false, empty `entities`, `redundant`, `conflicting`, `entity_states` and `measured`.
101. Coincident with a fixed point: `point e-1 (0,0)`, `point e-2 (1,1)`, `c-1 fix e-1`, `c-2 coincident [e-1, e-2]` gives e-2 (0, 0) bitwise; e-1 unchanged.
102. `PLATE` returns its entities unchanged, status `fully_constrained`, `dof` 0, `measured` `{c-10: 80, c-11: 50, c-15: 25, c-16: 10}`, and every entity state `fully_constrained`.
103. `PLATE` with `c-10 = 100` gives e-1 (0,0)->(100,0), e-2 (100,0)->(100,50), e-3 (100,50)->(0,50), e-4 (0,50)->(0,0), e-5 center (50, 25) radius 5, e-6 (50,0)->(50,50); `failed` false, `dof` 0.
256. A constraint that repeats others moves no free geometry (section 3.7.4, the step tolerance): `line e-1 (-0.007,0.007)->(0.005,29.995)`, `line e-2 (0,-15.001)->(0.003,10.006)`, `line e-3 (-60.008,-100.009)->(0.007,-100.001)`, `c-1 vertical e-1`, `c-2 distance e-1 = 30`, `c-3 collinear [e-1, e-2]`, `c-4 perpendicular [e-2, e-3]`, `c-5 distance e-3 = 60`, `c-6 horizontal_distance e-3 = 60` (once `c-4` holds, the same as `c-5`), `c-7 distance [e-3.start, e-1.end] = 143.17821063276352` (`sqrt(20500)`, the known solution's value). The warm start is within 0.01 of the known solution (0,0)->(0,30), (0,-15)->(0,10), (-60,-100)->(0,-100). Nothing sets the length of `e-2`. `solve` has `failed` false, `dof` 5, `redundant` [c-6], every constraint holding within 1e-9 as in test 189, and no coordinate more than 0.02 from its input: the `v` of `e-2`'s ends within 0.001 of -15.001 and 10.006 (before the step tolerance, the solve stretched `e-2` to v -21.95 and 16.95). The same sketch with every coordinate moved by (500, -500) solves to this result moved by (500, -500) within 1e-9 (before, 5.7e-8 apart).
258. A solution next to a fold (section 3.7.4, the second pass): `line e-1 (88.467,-91.485)->(146.015,-105.715)`, `arc e-2 c(120.313,-104.504) r4.98 from 5.5924 to 7.6306`, `c-1 tangent [e-1, e-2]`, `c-2 distance e-1 = 59.268405`, `c-3 distance [e-1.end, e-2.end] = 25.327127`, `c-4 distance [e-1.start, e-2.end] = 33.94127803` (the generated case of seed 1947428 of section 6.13 without its point-line distance and repeated lengths, its coordinates and values rounded). The two distances exceed the length by 3e-8. At the solution, `e-2.end` lies 9.33e-4 from the line, next to the shape where the triangle of `e-1`'s ends and `e-2.end` is flat. `solve` has `failed` false, empty `conflicting`, every constraint holding within 1e-9 as in test 189, and `e-2.end` 9.33e-4 from the line `e-1` within 1e-5. The first pass, with the step tolerance, and Levenberg-Marquardt do not converge on this sketch. Unit tests in `src/solver/numeric.rs` check this. That way the test keeps covering the second pass (with only the step tolerance, the solve had `failed` true).
259. The minimum-norm correction on the replayable seeds (sections 3.7.4 and 3.11, ADR 0058): for each of the seeds 193903, 230290, 259081, 478151, 505952, 595598, 742663, 856226, 9841460 and 5635218625053008121 of the known-solution generator (section 6.13), `solve(warm start)` has `failed` false and empty `conflicting`, and every constraint holds within 1e-9 as in test 189. Every coordinate of the result is within 0.02 of both the warm start's and the known solution's. The coordinates are a point's position, a line's start and end, a circle's center and radius, and an arc's center, radius and end points (`center + radius * (cos(angle), sin(angle))` for its start and end angles). The bound is twice the warm start's noise: the warm start of seed 230290 is itself 0.0154 from its known solution at an arc's end point. Before ADR 0058, seeds 230290, 259081, 478151, 505952 and 742663 ended 0.12 to 0.27 from their known solutions, seed 9841460 262 and seed 5635218625053008121 5.36 (open issue 21). Seeds 193903, 595598 and 856226 slid 0.66 to 3.65 before ADR 0052 (section 3.7.4). With the exact step, the ten end within 0.015 of their known solutions and 0.014 of their warm starts (measured on a prototype, 2026-11-07). The test runs on every target.
261. Translated slides (test 192's check on recorded cases, section 3.7.4): seed 9841460 with the offset (475.86452147398586, 146.63635321809318), seed 5635218625053008121 with (0, 487.4378466513926) and seed 12075137138286841106 with (0, 6.013428068696318). For each, the warm start and the warm start moved by the offset both solve with `failed` false. The moved result equals the original result moved by the offset within 1e-6, as in test 192. Before ADR 0058 the first two ended 1.0e-6 and 1.2e-6 apart. The third ended 2.4e-5 apart with an exact step that had no floor on its damping. With that step, Moré's iteration stopped at `mu` = 3.35e-12 in one solve and 3.43e-12 in the other. With the method of section 3.7.4 the three agree within 1e-13 (measured on a prototype, 2026-11-07). The test runs on every target, like the replays of section 6.13.
262. Repeated dimensions (section 3.7.4, the damped step over every row): seeds 37618 and 637669 of the generator. Seed 37618, for example, has a line `e-2` with a fixed end, its length dimensioned three times (two point distances between its ends and its line length), its vertical distance, and a point `e-1` whose distance to `e-2` is dimensioned twice. For each, `solve(warm start)` has `failed` false and empty `conflicting`, every constraint holds within 1e-9 as in test 189, and no coordinate (as in test 259) is more than 0.02 from the warm start's. The first pass of section 3.7.4 converges on both, on every component that is not untouched (section 3.7.2): one in seed 37618 and two in seed 637669. A unit test in `src/solver/numeric.rs` checks this. The public API does not tell which pass converged. On the numerical problem of each such component, the unit test calls the first pass with `STEP_RANK_TOLERANCE`, as the unit tests of test 258 do. The first pass is the private function `trust_region(problem: &mut Problem<'_>, start: &[f64], tolerance: f64) -> Option<(Vec<f64>, Evaluation)>`, which takes `dog_leg`'s place with its signature. Unit tests cannot reach `tests/common/generator.rs`. The two sketches are therefore the warm starts and values of `generate(37618)` and `generate(637669)`, written as literals into `src/test_support.rs` with each `f64` as `{:?}` prints it. The fixtures that hold them return `(SketchParams, DimensionValues)`, as `triangle_next_to_a_fold` does. With a damped step over only the rows the rank test accepts, both passes failed there and Levenberg-Marquardt converged (measured on a prototype, ADR 0058).
336. Slides of seeds 1,000,000 to 1,999,999 (sections 3.7.4 and 3.11, ADR 0058): for each of the seeds 1036660, 1071907, 1228333, 1538706, 1583858, 1705412 and 1735421 of the generator (section 6.13), `solve(warm start)` has `failed` false and empty `conflicting`, and every constraint holds within 1e-9 as in test 189. No coordinate (as listed in test 259) is more than 0.1 from the warm start's, the bound of test 260. These seven are the only cases of seeds 1,000,000 to 1,999,999 that the solver of a3f4573 moves more than 0.1: it moves them 4.76, 0.88, 0.17, 0.16, 0.10, 0.39 and 0.17 from their warm starts (measured 2026-11-07). The warm start of seed 1036660 is 0.018 from its known solution. With the exact step its result moves 0.031 from the warm start, more than test 259's bound of 0.02 (measured on a prototype, 2026-11-07). That is why these seven take test 260's bound. The test runs on every target.

### 6.7 Diagnosis

104. Single unconstrained entities: a point has `dof` 2, a line 4, a circle 3, `arc c(0,0) r5 from 0 to 1` 5; status `under_constrained`.
105. `RECT`: `dof` 4; `redundant` and `conflicting` empty; all four entity states `under_constrained`.
106. `RECT` plus `c-9 fix e-1.start`, `c-10 distance e-1 = 80`, `c-11 distance e-2 = 50`: `dof` 0, status `fully_constrained`, all four entities `fully_constrained`.
107. `RECT` plus `c-9 fix e-1.start`, `c-10 distance e-1 = 80`: `dof` 1; e-1 `fully_constrained`; e-2, e-3, e-4 `under_constrained`.
108. `RECT` plus `c-9 parallel [e-1, e-3]`: `redundant` [c-9], status `redundant`, `failed` false, `dof` 4.
109. The later constraint is reported: `point e-1 (0,0)`, `point e-2 (0,0)` with `c-1 horizontal [e-1, e-2]`, `c-2 coincident [e-1, e-2]` gives `redundant` [c-2]; with `c-1 coincident [e-1, e-2]`, `c-2 horizontal [e-1, e-2]` it also gives [c-2] (now the horizontal). `dof` 2 in both.
110. Duplicate dimension: `point e-1 (0,0)`, `point e-2 (3,4)`, `c-1 distance [e-1, e-2] = 5`, `c-2 distance [e-1, e-2] = 5` gives `redundant` [c-2], `dof` 3, `failed` false.
111. Conflicting dimensions: as test 110 with values 10 and 12 gives `conflicting` [c-1, c-2], status `conflicting`, `failed` true, entities unchanged, `dof` 3.
112. Fixed points: `point e-1 (0,0)`, `point e-2 (3,0)`, `c-1 fix e-1`, `c-2 fix e-2`, `c-3 distance [e-1, e-2] = 3` gives `redundant` [c-3], `dof` 0; with value 4 it gives `conflicting` [c-1, c-2, c-3] and `failed` true.
113. A fixed sloped line cannot be horizontal: `line e-1 (0,0)->(10,1)`, `c-1 fix e-1`, `c-2 horizontal e-1` gives `conflicting` [c-1, c-2], `failed` true, e-1 unchanged, e-1 state `conflicting`.
114. Parallel then angle: `line e-1 (0,0)->(10,0)`, `line e-2 (0,5)->(10,6)`, `c-1 parallel [e-1, e-2]`, `c-2 angle [e-1, e-2] = 30 deg` gives `conflicting` [c-1, c-2], `failed` true, both lines unchanged, `dof` 7.
115. Triangle: `point e-1 (0,0)`, `point e-2 (3,0)`, `point e-3 (0,4)`, `c-1 fix e-1`, `c-2 distance [e-1, e-2] = 3`, `c-3 distance [e-1, e-3] = 4`, `c-4 distance [e-2, e-3] = 5`, `c-5 horizontal [e-1, e-2]` gives `dof` 0 and no redundancy; adding `c-6 vertical [e-1, e-3]` gives `redundant` [c-6].
116. Arcs: `arc e-1 c(0,0) r5 from 0 to 1` with `c-1 radius e-1 = 5` has `dof` 4; with `c-1 fix e-1` instead, `dof` 0; with `c-1 fix e-1`, `point e-2 (0,0)` and `c-2 coincident [e-2, e-1.center]`, `dof` 0 and `redundant` empty.
117. Fully defined tangent circle: `line e-1 (0,0)->(10,0)`, `circle e-2 c(3,5) r5`, `c-1 fix e-1`, `c-2 tangent [e-1, e-2]`, `c-3 radius e-2 = 5`, `c-4 horizontal_distance [e-1.start, e-2.center] = 3`: entities unchanged, `dof` 0, no redundancy.
118. Reference dimensions remove no DOF: `point e-1 (0,0)`, `point e-2 (3,4)`, `c-1 distance [e-1, e-2] ref` gives `dof` 4, no conflict (its expr says 7 mm), entities unchanged, `measured` `{c-1: 5}`.
119. In test 111 both points have state `conflicting`.
120. The first link of the chain benchmark alone (section 5.2 with `k = 0` only, 20 constraints) has `dof` 1 and no redundant or conflicting constraints.
121. `issues()`: test 108 gives `[Redundant { constraint: c-9, type_name: "parallel", dimension: false }]`; test 110 gives `[Redundant { constraint: c-2, type_name: "distance", dimension: true }]`; test 111 gives `[Conflicting { constraints: [c-1, c-2] }]`; a `SolveResult` built by hand with `failed: true` and empty `conflicting` gives `[NotConverged]`.

### 6.8 Measured values

122. Reference distance between (0,0) and (3,4) measures 5.
123. Reference angles: with `line e-1 (0,0)->(10,0)` and `line e-2 (0,0)->(-5,5)`, `angle [e-1, e-2] ref` measures 3 pi/4 and `angle [e-2, e-1] ref` measures pi/4, within 1e-12.
124. With `point e-1 (4,0)` and `point e-2 (1,0)`, `horizontal_distance [e-1, e-2] ref` measures -3 and `vertical_distance [e-1, e-2] ref` measures 0.
125. `diameter ref` of a circle of radius 2.5 measures 5; `radius ref` of an arc of radius 5 measures 5.
126. `distance e-2 to e-1 ref` with `point e-2 (5,-2)` and `line e-1 (0,0)->(10,0)` measures 2 (unsigned).
127. After test 80, `measured[c-2]` is 10 within 1e-9.

### 6.9 Drag

128. Free point: `point e-1 (0,0)`; `begin_drag(Point e-1)`; `update([5, 7])` gives e-1 (5, 7) bitwise, `failed` false.
129. Horizontal line: `line e-1 (0,0)->(10,0)`, `c-1 horizontal e-1`; drag `e-1.start` to (3, 4) gives (3,4)->(10,4) bitwise.
130. Point on a fixed circle: `circle e-1 c(0,0) r5`, `point e-2 (5,0)`, `c-1 fix e-1`, `c-2 point_on_object e-2 on e-1`; drag e-2: frame 1 at (20, 0) gives (5, 0); frame 2 at (20, 20) gives (3.5355339059327373, 3.5355339059327373). In a new session, a frame at (0, 0) (the center) gives (5, 0).
131. Fixed point: `point e-1 (1,2)`, `c-1 fix e-1`; a frame at (5, 5) leaves e-1 unchanged with `failed` false.
132. Weak pin: `circle e-1 c(0,0) r10`, `point e-2 (10,0)`, `c-1 fix e-1.center`, `c-2 point_on_object e-2 on e-1`; a frame at (20, 0) puts e-2 within 0.002 of (20, 0) (expected lag 10/10001), with the radius equal to `norm(e-2)` within 1e-9 and the center unchanged.
133. Line translation: `line e-1 (0,0)->(10,0)`; `begin_drag(Entity { entity: e-1, grab: [5, 0] })`; frame at (5, 3) gives (0,3)->(10,3); the next frame at (6, 3) gives (1,3)->(11,3).
134. Line with a fixed start: as test 133 plus `c-1 fix e-1.start`; a frame at (5, 3) gives (0,0)->(10,3).
135. Circle edge: `circle e-1 c(0,0) r5`; `Entity { e-1, grab [5, 0] }`; a frame at (8, 0) gives radius 8 with the center unchanged.
136. Arc edge: `arc e-1 c(0,0) r5 from 0 to pi/2`; `Entity { e-1, grab [5, 0] }`; a frame at (0, 7) gives radius 7, `start_angle` 0 and `end_angle` pi/2 within 1e-12, center unchanged.
137. A drag path: the sketch of test 130, frames at `(10 cos(k pi/20), 10 sin(k pi/20))` for `k = 1..10` in one session: frame k puts e-2 at `(5 cos(k pi/20), 5 sin(k pi/20))`, `failed` false each time.
138. Fully constrained geometry does not move: test 106's sketch; drag `e-3.start` to (100, 70): every entity is within 1e-9 of its input; `failed` false.
139. Other components stay put: test 129's sketch plus `line e-2 (0,5)->(10,6)` with `c-2 horizontal e-2`. `initial()` has e-2 at (0,5.5)->(10,5.5), and every frame returns e-2 bitwise equal to `initial()`'s.
140. Frames copy the diagnosis: test 108's sketch, drag `e-1.start` to (-5, -5): the frame's `status` is `redundant`, `redundant` [c-9], `dof` 4, equal to `initial()`.
141. Errors: `begin_drag(Point e-9.start)` fails with `UnknownDragTarget { target: "e-9.start" }`; `Point e-1.center` on a line fails with `UnknownDragTarget { target: "e-1.center" }`; `Entity { entity: e-9, .. }` fails with `UnknownDragTarget { target: "e-9" }`; `update([NAN, 0])` fails with `NonFiniteCursor` and a following `update([1, 1])` succeeds.
142. `initial()` equals `solve` of the same arguments.
143. A conflicting component cannot be dragged: test 111's sketch, drag e-2 to (1, 1): `failed` true and the entities equal `initial()`'s bitwise.
257. A cursor past an arc's reach (section 3.9, step 5): `arc e-1 c(0,0) r5 from 0 to 3.1`, `c-1 fix e-1.start`, `c-2 radius e-1 = 5`. The end can be at most 10 from the fixed start (5, 0), where the arc is a half circle. `begin_drag(Point e-1.end)`; `initial()` returns the arc unchanged (bitwise). One frame at the end's position in `initial()` moved by (-0.07, 0), about (-5.0656758, 0.2079033) and 10.0678 from the start, has `failed` false, satisfies every constraint within 1e-9 as in test 189 with `initial()`'s entities as the fix reference (the radius 5, the start at (5, 0)), and puts `e-1.end` closer to the cursor than `initial()`'s end (0.07 from it; it ends 0.0698 from it, the arc allows 0.0678). The solve with the drag weight does not converge in this frame. A unit test in `src/solver/drag.rs` checks this. That way the test keeps covering step 5 (before step 5, the frame had `failed` true and returned `initial()`'s arc).

### 6.10 Messages

In tests 144 to 146, `render` uses `MessageContext { label: "Sketch 1", sketch: <the test's sketch>, solved: None, values: <the test's values>, measured: None, units: Mm }` unless stated.

144. `render` of these errors is exactly:
    - `InvalidPointRef { text: "e-1.mid" }`: `This sketch names a point in a form Partsmith cannot read. Pick a point, or a line's start or end, or a circle's center.`
    - test 19: `This sketch has two items with the same id, so it cannot be read. Delete and redraw the later one, or report it if you did not edit the file by hand.`
    - test 21: `Coincident on the line from (0, 0) to (80, 0) refers to geometry that is not in this sketch. Delete the constraint.`
    - test 22: `Coincident between the line from (0, 0) to (80, 0) and the line from (80, 0) to (80, 50) uses a point that the line from (0, 0) to (80, 0) does not have: a line has only a start and an end.`
    - test 27, first case: `Parallel between the line from (0, 0) to (80, 0) and the circle at (40, 25) with radius 5 mm cannot use the circle at (40, 25) with radius 5 mm: it needs a line.`
    - test 31, first case: `Point on object on the line from (0, 0) to (80, 0) uses a point of the line from (0, 0) to (80, 0) itself. Pick a point of another entity.`
    - test 32, first case: `The circle at (0, 0) with radius -1 mm has a negative radius. Use a radius of 0 or more.`
    - test 33, first case: `A line of this sketch has a coordinate, radius or angle that is not a number. Delete it and draw it again.`
    - test 34, first case: `The position of this sketch cannot be used: its normal is not a unit vector. Attach the sketch to a plane or face again.`
    - test 38, with the expression `10 mm`: `Distance 10 mm has no value it can use. Check its expression.`
    - test 39 with -1: `Radius -1 mm must be greater than 0.`
    - test 40: `Distance 0 mm must be greater than 0. To make two points meet, use Coincident instead.`
    - test 42 with -1: `Distance -1 mm from a point to a line must be 0 or more.`
    - test 141, first case: `The dragged geometry is no longer in this sketch. Drag it again.`; `NonFiniteCursor`: `The pointer position cannot be used. Move the pointer over the sketch and drag again.`
    - test 176, first case: `A region stored in this document cannot be read. Pick the profile again.`
145. `render` of solve issues, with `solved` the result's entities and `values` those of the test: test 108: `In 'Sketch 1', Parallel between the line from (0, 0) to (80, 0) and the line from (80, 50) to (0, 50) is not needed: the other constraints already hold it.`; test 110: `In 'Sketch 1', Distance 5 mm is not needed: the other constraints already set it.`; test 111: `In 'Sketch 1', Distance 12 mm cannot hold together with Distance 10 mm.`; test 112 with value 4: `In 'Sketch 1', Distance 4 mm cannot hold together with Fix on the point at (3, 0) and Fix on the point at (0, 0).`; test 214 with `parallel`: `In 'Sketch 1', Parallel between the x axis and the y axis cannot hold.`; `NotConverged`: `'Sketch 1' could not be solved from its current shape. Undo the last change, or drag the geometry closer to the intended shape.`
146. `render` of findings: the open end of test 154 at (0, 10): `The end of the line from (10, 10) to (0, 10) at (0, 10) is not connected to other geometry.`; the overlap of test 158: `The line from (0, 0) to (60, 0) and the line from (20, 0) to (80, 0) overlap between (20, 0) and (60, 0). Delete one of them, or move it so they meet only at their ends.`; the crossing of test 160: `The line from (0, 0) to (10, 10) and the line from (10, 0) to (0, 10) cross at (5, 5), which splits the outline into several regions.`; the findings of test 159: `The line at (5, 5) has no length and is ignored for profiles. Delete it.` and `The circle at (1, 1) has no size and is ignored for profiles. Delete it.`; `OpenEndpoint { entity: e-1, point: [1.0000004, -0.0], connect: None }` with `line e-1 (1.0000004,-0.0)->(10,0)` renders `The end of the line from (1, 0) to (10, 0) at (1, 0) is not connected to other geometry.`

### 6.11 Profiles

Areas and centroids hold within 1e-9 relative; coordinates within 1e-9 unless "bitwise".

147. `RECT` entities: one region with key `e-1,e-2,e-3,e-4`, area 4000, centroid (40, 25), no holes, no findings. The outer loop is the four lines in order e-1, e-2, e-3, e-4 with curves (0,0)->(80,0), (80,0)->(80,50), (80,50)->(0,50), (0,50)->(0,0), all `reversed` false; `signed_area()` is 4000.
148. Clockwise rectangle `line e-1 (0,0)->(0,50)`, `line e-2 (0,50)->(80,50)`, `line e-3 (80,50)->(80,0)`, `line e-4 (80,0)->(0,0)`: key `~e-1,~e-2,~e-3,~e-4`, area 4000, every edge `reversed` true, and the loop starts with e-1 traversed (0,50)->(0,0).
149. `circle e-1 c(5,5) r10`: key `e-1`, area 100 pi, centroid (5, 5); the outer loop is one edge `Circle { center: [5, 5], radius: 10, ccw: true }`, `reversed` false.
150. `PLATE` entities give the two regions of section 2.7: `e-1,e-2,e-3,e-4;~e-5` (area 3921.460183660255, centroid (40, 25), hole edge `Circle` with `ccw` false and `reversed` true) and `e-5` (area 78.53981633974483); the construction line e-6 is ignored; no findings.
151. `RECT` plus `line e-5 (0,0)->(80,50)`: regions `e-1,e-2,~e-5` (area 2000, centroid (160/3, 50/3)) then `e-3,e-4,e-5` (area 2000, centroid (80/3, 100/3)); no findings.
152. `RECT` plus the same diagonal marked construction: same result as test 147.
153. `RECT` plus `point e-5 (10,10)` and `point e-6 (0,0)`: same result as test 147.
154. Open polyline `line e-1 (0,0)->(10,0)`, `line e-2 (10,0)->(10,10)`, `line e-3 (10,10)->(0,10)`: no regions; findings `[open_endpoint e-1 at (0,0), open_endpoint e-3 at (0,10)]`.
155. Spur: `RECT` plus `line e-5 (40,0)->(40,20)`: one region `e-1,e-2,e-3,e-4` (area 4000) whose outer loop has 5 edges (e-1 split at (40, 0)); findings `[open_endpoint e-5 at (40,20)]`.
156. Bridge: `line e-1 (0,0)->(10,0)`, `line e-2 (10,0)->(10,10)`, `line e-3 (10,10)->(0,10)`, `line e-4 (0,10)->(0,0)`, `line e-5 (20,0)->(30,0)`, `line e-6 (30,0)->(30,10)`, `line e-7 (30,10)->(20,10)`, `line e-8 (20,10)->(20,0)`, `line e-9 (10,5)->(20,5)`: regions `e-1,e-2,e-3,e-4` (area 100, centroid (5,5)) and `e-5,e-6,e-7,e-8` (area 100, centroid (25,5)); no findings.
157. Overlapping circles `circle e-1 c(0,0) r10`, `circle e-2 c(10,0) r10`: regions in order `e-1,e-2` (lens, area 122.83696986087568, centroid (5, 0)), `e-1,~e-2` (left lune, area 191.32229549810364, centroid (-3.2102105387422877, 0)), `~e-1,e-2` (right lune, area 191.32229549810364, centroid (13.210210538742288, 0)); no findings.
158. Overlap: `line e-1 (0,0)->(60,0)`, `line e-2 (80,0)->(80,50)`, `line e-3 (80,50)->(0,50)`, `line e-4 (0,50)->(0,0)`, `line e-5 (20,0)->(80,0)`: one region `e-1,e-2,e-3,e-4,e-5` (area 4000) whose edge from (20,0) to (60,0) has entity e-1; findings `[overlap [e-1, e-5] from (20,0) to (60,0)]`.
159. Zero size: `RECT` plus `line e-5 (5,5)->(5,5)` and `circle e-6 c(1,1) r0`: the region of test 147; findings `[zero_length e-5, zero_length e-6]` and no open endpoint.
160. Bowtie `line e-1 (0,0)->(10,10)`, `line e-2 (10,10)->(10,0)`, `line e-3 (10,0)->(0,10)`, `line e-4 (0,10)->(0,0)`: regions `e-1,e-3,e-4` (area 25, centroid (5/3, 5)) then `~e-1,~e-2,~e-3` (area 25, centroid (25/3, 5)); findings `[self_intersection [e-1, e-3] at (5,5)]`.
161. Crossings between separate shapes are not findings: `line e-1 (0,0)->(20,0)`, `line e-2 (20,0)->(20,10)`, `line e-3 (20,10)->(0,10)`, `line e-4 (0,10)->(0,0)`, `line e-5 (10,5)->(30,5)`, `line e-6 (30,5)->(30,15)`, `line e-7 (30,15)->(10,15)`, `line e-8 (10,15)->(10,5)`: regions `e-1,e-2,e-3,e-4,~e-5,~e-8` (area 150, centroid (25/3, 25/6)), `e-2,e-3,e-5,e-8` (area 50, centroid (15, 7.5)), `~e-2,~e-3,e-5,e-6,e-7,e-8` (area 150, centroid (65/3, 65/6)); no findings.
162. Half discs: `circle e-1 c(0,0) r10`, `line e-2 (-10,0)->(10,0)`: regions `e-1,e-2` (area 50 pi, centroid (0, 4.244131815783876)) then `e-1,~e-2` (area 50 pi, centroid (0, -4.244131815783876)); no findings.
163. Nesting: `RECT` plus `circle e-5 c(40,25) r20` and `circle e-6 c(40,25) r10`: regions `e-1,e-2,e-3,e-4;~e-5` (area 4000 - 400 pi, one hole), `e-5;~e-6` (area 300 pi, one hole), `e-6` (area 100 pi, no hole).
164. Hole order: `RECT` plus `circle e-6 c(20,25) r5` and `circle e-5 c(60,25) r5`: the first region's key is `e-1,e-2,e-3,e-4;~e-5;~e-6`, its `holes[0]` is the loop of e-5, area 4000 - 50 pi, centroid (40, 25).
165. Loop invariants, for every region of tests 150, 157, 163 and 166: each edge ends bitwise where the next starts, the last ends where the first starts (a lone `Circle` edge closes on itself); `outer.signed_area() > 0`; every hole's `signed_area() < 0`; `area` equals `outer.signed_area()` plus the holes' signed areas within 1e-9 relative.
166. Slot: `line e-1 (0,-5)->(20,-5)`, `arc e-2 c(20,0) r5 from -pi/2 to pi/2`, `line e-3 (20,5)->(0,5)`, `arc e-4 c(0,0) r5 from pi/2 to 3*pi/2`: one region `e-1,e-2,e-3,e-4`, area 278.53981633974485 (200 + 25 pi), centroid (10, 0); the edge of e-2 is `Arc { center: [20, 0], radius: 5, start: [20, -5], end: [20, 5], ccw: true }` and its `start` is bitwise equal to the `end` of e-1's edge.
167. Reversed arc: `line e-1 (0,0)->(20,0)`, `line e-2 (20,0)->(20,20)`, `arc e-3 c(10,20) r10 from pi to 2*pi`, `line e-4 (0,20)->(0,0)`: one region `e-1,e-2,~e-3,e-4`, area 400 - 50 pi; e-3's edge is an `Arc` with center (10, 20), radius 10, start (20, 20), end (0, 20), `ccw` false, `reversed` true.
168. A gap wider than the tolerance: `RECT` with `e-4` ending at (0, 0.001): no regions; the two open ends are one finding, `[open_endpoint e-4 at (0,0.001) with connect { first: e-4.end, second: e-1.start, gap: 0.001 }]` (section 3.13.3).
169. A gap within the tolerance: `RECT` with `e-4` ending at (0, 5e-7): one region `e-1,e-2,e-3,e-4` with area 4000 within 1e-9; no findings.
170. Touching circles `circle e-1 c(0,0) r5`, `circle e-2 c(10,0) r5`: regions `e-1` and `e-2`, each area 25 pi with one `Circle` edge; no findings.
171. Input order does not matter: 200 permutations of test 161's entities, drawn from a generator with a fixed seed, each give the same keys, the same findings, and areas and centroids equal within 1e-12.
172. Grid of lines: `line e-1..e-4` horizontal at v = 0, 10, 20, 30 from u = -1 to 31 and `line e-5..e-8` vertical at u = 0, 10, 20, 30 from v = -1 to 31: 9 regions of area 100; the one with centroid (5, 5) has key `e-1,~e-2,~e-5,e-6`; 12 `open_endpoint` findings and no `self_intersection`: the 4 corner pairs 1.414214 mm apart are one finding each, on `e-5` at (0, -1) and (0, 31) and on `e-8` at (30, -1) and (30, 31), with `connect` to `e-1.start`, `e-4.start`, `e-1.end` and `e-4.end` in that order and `gap` `sqrt(2)`; the 8 other open ends have no `connect`.
173. Determinism: `build_profile` of test 157 twice gives bitwise-equal results.

### 6.12 Region keys, fingerprints and matching

In the matching tests 180 to 188, the `entities` argument of `match_region` is the ids of the entities whose profile is used, unless a test says otherwise.

174. `RegionKey::new(vec![(e-3, false), (e-1, true), (e-1, false), (e-3, false)], vec![vec![(e-9, true)], vec![(e-5, true)]]).to_string()` is `e-1,~e-1,e-3;~e-5;~e-9`.
175. `"e-1,e-2;~e-5".parse::<RegionKey>()` has outer `[(e-1, false), (e-2, false)]` and holes `[[(e-5, true)]]`, and `to_string()` returns the input.
176. Each of `""`, `"e-1,,e-2"`, `"e-2,e-1"`, `"e-1,e-1"`, `"~~e-1"`, `"e-1;"`, `";e-1"`, `"e-1;~e-6;~e-5"`, `"e 1"`, `"e-1,~"` fails with `InvalidRegionKey { text }`.
177. Fingerprint text: `{area: 4000, centroid: [40, 25]}` is `c=40,25|a=4000`; `{area: pi, centroid: [1/3, -2/3]}` is `c=0.333333,-0.666667|a=3.141593`; `{area: 0.5, centroid: [-0.0, 1e-7]}` is `c=0,0|a=0.5`.
178. `"c=40,25|a=4000".parse::<RegionFingerprint>()` is `{area: 4000, centroid: [40, 25]}`; each of `"c=1,2"`, `"a=1|c=1,2"`, `"c=x,2|a=1"`, `"c=1,2|a=-1"`, `"c=1,2|a=inf"` fails with `InvalidFingerprint { text }`.
179. `{"key": "e-1,e-2,e-3,e-4", "fp": "c=40,25|a=4000"}` deserializes as `RegionRef` and re-serializes to `{"key":"e-1,e-2,e-3,e-4","fp":"c=40,25|a=4000"}`; the same with key `"e-2,e-1"` fails to deserialize.
180. Key match: against the profile of test 147, `{key: e-1,e-2,e-3,e-4, fp: c=40,25|a=4000}` gives `Resolved { indices: [0], method: Key, successions: [] }`.
181. Orientation markers decide: against test 157, key `e-1,~e-2` with fingerprint `c=0,0|a=1` gives `Resolved { indices: [1], method: Key, successions: [] }`.
182. Hole added: against test 150 (`PLATE`), `{key: e-1,e-2,e-3,e-4, fp: c=40,25|a=4000}` gives `Resolved { indices: [0, 1], method: Coverage, successions: [] }`: the circle `e-5` is added geometry, so its disc fills the ring's hole and the reference keeps covering the same area (decision D2).
183. Hole removed: against test 147, `{key: e-1,e-2,e-3,e-4;~e-5, fp: c=40,25|a=3921.460184}` gives `Resolved { indices: [0], method: Boundary, successions: [] }`.
184. Redrawn shape: against a rectangle with the coordinates of `RECT` and ids e-11 to e-14, `{key: e-1,e-2,e-3,e-4, fp: c=40,25|a=4000}` gives `Resolved { indices: [0], method: Fingerprint, successions: [] }`; against an 88 x 50 rectangle with ids e-11 to e-14 (area 4400) it gives `Missing { loss: Redrawn }`. `entities` is `[e-11, e-12, e-13, e-14]` in both.
185. Score breaks key ties: two hand-built regions with key `e-1,e-2`, area 100 each, empty loops, centroids (0, 0) and (10, 0); reference fingerprint `c=9,0|a=100` and `entities` `[e-1, e-2]` give `Resolved { indices: [1], method: Key, successions: [] }`.
186. Equal scores are ambiguous: as test 185 with both centroids (0, 0) gives `Ambiguous { candidates: [[0], [1]] }`.
187. Against test 147, `{key: e-77, fp: c=1000,1000|a=1}` gives `Missing { loss: Redrawn }`.
188. Every region finds itself: for each region `i` of tests 150, 157, 161 and 163, `match_region(&regions, &ids, &regions[i].reference())`, with `ids` the test's entity ids, is `Resolved { indices: [i], method: Key, successions: [] }`.

### 6.13 Property tests

Implemented with `proptest` (256 cases per property in CI, 4096 in the nightly job of delivery.md 2.11, `PROPTEST_CASES=4096 cargo test -p partsmith-sketch --release --test integration properties::`; regression files are committed).

Known-solution generator (`tests/common/generator.rs`): builds entities one at a time, each placed so its relations to earlier entities hold by construction, then adds the constraints that state those relations. Entity count 2 to 12; coordinates in [-100, 100]; line lengths in [5, 60]; radii in [2, 30]; arc start angle in [0, 2 pi) and sweep in [0.3, 2 pi - 0.3]. With probability 0.6 each new entity takes one relation to a random earlier entity, chosen from those its kind allows: point: coincident with an earlier point reference, on an earlier curve (`point_on_object`), midpoint of an earlier line, or mirror of an earlier point about an earlier line (`symmetric`); line: start coincident with an earlier point, direction horizontal, vertical, parallel, perpendicular or at a random angle (`angle`) to an earlier line, length equal to an earlier line (`equal`), or collinear with an earlier line; circle: concentric with an earlier circle or arc, radius equal to one, tangent to an earlier line (center at distance r on a random side, foot of the perpendicular inside the segment) or externally tangent to an earlier circle; arc: center and radius as for circles, or start point coincident with an earlier line's end and tangent to that line (a touch point). Then up to 6 dimensions measured on the geometry (point distance >= 1, line length, point-line distance >= 0.5, horizontal or vertical distance with absolute value >= 0.5, radius, diameter, angle between lines at least 0.1 rad from parallel), 20% of them reference dimensions, and with probability 0.3 a `fix` on a random point. Cases are discarded when a line is shorter than 1, a radius is below 1, two points that are not identified are closer than 0.1, a coordinate exceeds 1000 in magnitude, or driving dimensions leave the known solution next to a fold: a `distance` and a `horizontal_distance` or `vertical_distance` between the same two points (a line's ends for the line forms, identified points counting as one) whose separation along the other axis is above 1e-9 and below 0.1, or three distances (point distances or line lengths) between three points whose triangle has a height above 1e-9 and below 0.1. At a fold the rows of those dimensions become dependent and the two solutions they leave on either side (the separation's two signs, the triangle's two orientations) meet. The solve of section 3.7.4 is local. It promises a solution from a warm start within reach of one, and a component it does not bring there fails (section 3.7.5). It does not promise one found across a fold, where its steps stop at a point that is not a solution (open issue 23). A warm start whose noise of 0.01 is larger than the distance to the fold can lie past it or reach it in the first step. Such a case asks for more than this spec promises, as two points closer than 0.1 do. The margin is ten times the noise, as in the other rules. A separation or height of zero up to rounding (1e-9) is a shape other constraints keep, such as a horizontal line's length beside its horizontal distance or three collinear points of a midpoint, where the dimensions only repeat each other. Those cases stay. Of the 975,918 cases of seeds 0 to 999,999, the fold rule discards 90, 87 by a pair and 3 by a triangle (measured 2026-10-31). Seed 2825233946436231350 (a separation of 9.1e-4, which failed test 192 once in 968 nightly runs) and seed 1947428 (a height of 9.33e-4, whose drag frame of test 194 fails with and without the step tolerance) are discarded. An ordinary test checks this. A separate deterministic test generates 1000 cases with a fixed seed and asserts that every one of the 19 constraint types appears at least once. The warm start adds independent uniform noise in [-0.01, 0.01] to every coordinate and radius and in [-1e-4, 1e-4] to every angle, except for entities referenced by a `fix`, which keep the known solution.

189. Solve-back: `solve(warm start)` has `failed` false and empty `conflicting`, and every constraint holds on the returned entities: each row of section 3.6.5, re-implemented in the test from the formulas (with the side, scale, mode and touch-point choices recomputed from the returned geometry), is at most 1e-9 in absolute value, and every driving dimension's `measured` value equals its value within 1e-9 (angles modulo pi).
190. The known solution is a fixed point: `solve(known solution)` returns its entities bitwise.
191. Determinism and idempotence: solving the warm start twice gives bitwise-equal results, and solving the returned entities again returns them bitwise.
192. Translation: adding a random offset in [-500, 500]^2 to every coordinate of the warm start gives a result equal to the offset of the original result within 1e-6 (both converged).
193. Diagnosis consistency: `dof` is at most the parameter count minus the arc count; status is `fully_constrained` exactly when `dof` is 0 and both lists are empty; for cases without `tangent`, deleting one constraint listed in `redundant` leaves `dof` unchanged.
194. Drag: for cases with a point whose parameters are not all frozen, one drag frame to a cursor within 0.1 of that point has `failed` false and satisfies every constraint within 1e-9 as in test 189.

The six failing cases the gap list records for tests 192 and 194 (SK-2, 2026-10-27: three seeds with their offsets, and three seeds with their choices and offsets) are also replayed by ordinary tests of the same two properties in `properties.rs`. These replays run on every target, while the committed regression file replays natively only (section 6.22).

260. Minimum-norm correction (section 3.11, ADR 0058): `solve(warm start)` moves no coordinate (as listed in test 259) more than 0.1 from the warm start's. The bound is ten times the warm start's noise, as in the discard rules above. The known solution is a solution within that noise of the warm start. With the exact step of section 3.7.4, the largest move over the 1,951,609 cases of seeds 0 to 1,999,999 was 0.031 (seed 1036660, measured on a prototype, 2026-11-07). Before ADR 0058, the five seeds of open issue 21 moved 0.13 to 0.26 from their warm starts, and the seven of test 336 moved 0.10 to 4.76.

The scan of the M2 plan's gate 8 is the ignored test `scan_seeds` in `tests/properties.rs` (ADR 0058), run as `SCAN_FIRST=0 SCAN_LAST=19999999 cargo test -p partsmith-sketch --release --test integration properties::scan_seeds -- --ignored`. `SCAN_FIRST` and `SCAN_LAST` bound the seeds, both included. Unset, they are 0 and 19,999,999. For each seed in the range whose case the generator keeps, it runs the checks of tests 189 and 260 on `solve(warm start)`. It runs test 192 with the offset made of the first two values that `Rng::new(!seed)` (`tests/common/random.rs`) draws by `uniform(-500.0, 500.0)`. When the case has a draggable point (`draggable_points()` is not empty), it runs test 194 with the choice `next_u64()` and the offset of the next two `uniform(-0.07, 0.07)` values of the same `Rng`. It prints one line per failure in seed order, with the seed, its offset (and its choice, for test 194) and the check that failed. A last line gives the range, the number of cases the generator kept and the number of failures. It may split the seeds across threads. What it prints does not depend on how. It fails at the end when it printed a failure. The scan of 2026-10-31 (open issue 21) drew its offsets another way. This one does not replay it case for case.

Curve generator (M2 item 14, [ADR 0077](../adr/0077-solver-rows-of-conics-and-splines.md), `tests/common/curve_generator.rs`): a known-solution generator of its own, which leaves `tests/common/generator.rs` and every seed above as they are. It uses `tests/common/random.rs` with the same seed rule. It builds 2 to 8 entities, each placed so its relations to earlier entities hold by construction, then adds the constraints that state them. Kinds and relations, each new entity taking one relation to a random earlier entity with probability 0.6: an ellipse (center coincident with an earlier point, or `.major` on an earlier line, or equal to an earlier ellipse, or concentric with an earlier circle or ellipse); an elliptical arc (the same, or its start coincident with an earlier line's end and tangent to that line there); a `bspline` of 4 to 6 construction poles with the tool's defaults (section 3.21.1), its first pole coincident with an earlier point; a point on an earlier ellipse or `bspline` (`point_on_object`, at a random parameter); a line tangent to an earlier ellipse or `bspline` without a touch point; and the M1 kinds as the M1 generator draws them. Parabolas, hyperbolas and conics come only from a second function, `parabola_hyperbola_conic_case`, which test 404 uses. A cut of them by m2-plan.md risk 11 leaves this generator unchanged. That function draws the cases above with, besides, a parabola or a hyperbola (vertex or center coincident with an earlier point, or an end coincident with an earlier line's end and tangent to that line there), a conic (start coincident with an earlier point, or its start tangent at an earlier line's end), and a point on an earlier parabola, hyperbola or conic. Sizes: major radii in [5, 40], minor radii in [2, 30], focal distances in [1, 20], rho in [0.2, 0.8], poles in [-100, 100]. Then up to 6 dimensions measured on the geometry, as above, including distances to `.major` and `.minor`. Discard rules and warm-start noise are those above. Hidden parameters take no noise: they are never stored, and each starts at section 3.20.3's warm-start choice. Since M2 item 15, two more functions of the curve generator, `remaining_constraints_case` and `refraction_knot_weight_case`, draw the constraints of section 3.22 (tests 434 and 466). Neither changes what the others draw. A cut of the second leaves the first as it is.

195. Rectangles: 1 to 8 axis-aligned rectangles with sides in [1, 50], pairwise at least 1 apart, each drawn counterclockwise from its lower-left corner with four fresh ids, give one region per rectangle with the key of its four ids, area `w * h` within 1e-9 relative, the rectangle's center as centroid within 1e-9, and no findings.
196. Text round trips: random valid `PointRef`, canonical `RegionKey` and `RegionFingerprint` values survive `to_string` then `parse` unchanged (fingerprints compared after rounding to 6 decimals).

### 6.14 Benchmark scenarios (correctness, no timing)

197. Chain benchmark (5.2): `solve` returns the entities bitwise, `failed` false, `dof` 25, empty `redundant` and `conflicting`, status `under_constrained`.
198. Chain drag (5.2): all 100 frames have `failed` false, satisfy every constraint within 1e-9 (as in test 189), and put `e-24-ar.center` within 0.01 of the cursor.
199. Chain with every `radius` value set to 6: `solve` has `failed` false, `dof` 25, and every arc of radius 6 within 1e-9.
200. Grid benchmark (5.3): 722 regions; the 361 cell regions each have area `25 - pi` and one hole, the 361 discs area `pi`; findings are exactly 80 `open_endpoint`.
254. Long outline (5.3): one region without findings, whose outline lists the 1000 lines; the reference to it matches the redrawn long outline as `Resolved { indices: [0], method: Boundary, successions: [{entity: e-p-0, now: [e-q]}] }`.

### 6.15 Reserved references

201. `ORIGIN`, `X_AXIS` and `Y_AXIS` are `"origin"`, `"x_axis"` and `"y_axis"`; `PointRef::from_str("origin")` gives `{origin, Point}` and its `to_string()` is `origin`.
202. Reserved ids: entities `[point origin (1,1)]` fail with `ReservedId { id: origin }`; `RECT` plus a constraint with id `y_axis` (`horizontal e-1`) fails with `ReservedId { id: y_axis }`; entities `[line e-1 (0,0)->(1,0), line e-1 (0,0)->(0,1), point x_axis (0,0)]` fail with `DuplicateId { id: e-1 }`, and the same entities with `point x_axis` listed first fail with `ReservedId { id: x_axis }`.
203. Accepted uses: `RECT` plus `circle e-5 c(40,25) r5`, plus any one of these `c-9`, validates: `coincident [e-1.start, origin]`; `fix origin`; `horizontal [origin, e-3.end]`; `midpoint origin of e-1`; `distance [origin, e-3.start] = 10`; `point_on_object e-3.end on y_axis`; `parallel [e-1, x_axis]`; `perpendicular [y_axis, e-1]`; `collinear [e-1, x_axis]`; `angle [x_axis, e-2] = 90 deg`; `symmetric [e-1.start, e-1.end] about y_axis`; `distance e-3.start to x_axis = 50`; `tangent [x_axis, e-5]`; `tangent [e-5, y_axis]`.
204. Rejected uses: `RECT` plus `circle e-5 c(40,25) r5`, plus any one of these `c-9`, fails with `ReservedMisuse { constraint: c-9, reference }` with the reference shown: `coincident [e-1.start, origin.center]` (`origin.center`); `coincident [e-1.start, x_axis]` (`x_axis`); `fix y_axis` (`y_axis`); `parallel [e-1, origin]` (`origin`); `point_on_object e-1.start on origin` (`origin`); `horizontal x_axis` (`x_axis`); `equal [e-1, y_axis]` (`y_axis`); `midpoint e-1.start of x_axis` (`x_axis`); `distance x_axis = 10` (`x_axis`); `vertical_distance y_axis = 5` (`y_axis`); `radius x_axis = 5` (`x_axis`); `concentric [e-5, x_axis]` (`x_axis`); `tangent [x_axis, y_axis]` (`y_axis`).
205. `RECT` plus `c-9 parallel [x_axis, x_axis]` fails with `SameEntity { constraint: c-9, entity: x_axis }`; `RECT` plus `c-9 coincident [origin, origin]` fails with `SameEntity { constraint: c-9, entity: origin }`.
206. `referenced_entities()` of `coincident [e-1.start, origin]` is `[e-1]`, of `symmetric [e-1.start, origin] about y_axis` is `[e-1]`, and of `perpendicular [x_axis, y_axis]` is empty. For `RECT`, `point(origin)` is `Some([0.0, 0.0])`, `point(x_axis)` is `None`, and `entity(origin)` is `None`.
207. Coincident with the origin: `point e-1 (3,4)`, `c-1 coincident [e-1, origin]` gives e-1 at (0, 0) bitwise; `dof` 0; status `fully_constrained`; e-1 `fully_constrained`.
208. Start at the origin, end on the x axis: `line e-1 (0,0)->(10,1)`, `c-1 coincident [e-1.start, origin]`, `c-2 point_on_object e-1.end on x_axis` gives (0,0)->(10,0); `dof` 1; e-1 `under_constrained`.
209. Point on the y axis: `point e-1 (2,5)`, `c-1 point_on_object e-1 on y_axis` gives e-1 (0, 5); `dof` 1.
210. Distance to the x axis keeps the side: `point e-1 (3,2)`, `c-1 distance e-1 to x_axis = 5` gives e-1 (3, 5) and `measured` `{c-1: 5}`; with `point e-1 (3,-2)` it gives (3, -5).
211. Satisfied angle to the x axis: `line e-1 (0,0)->(5,5)`, `c-1 fix e-1.start`, `c-2 angle [x_axis, e-1] = 45 deg` returns the entities unchanged (bitwise), `dof` 1, `redundant` and `conflicting` empty.
212. Reference values against the axes: `line e-1 (0,0)->(-5,5)` with `c-1 angle [x_axis, e-1] ref` and `c-2 distance e-1.end to y_axis ref`: `measured[c-1]` is 3 pi/4 within 1e-12 and `measured[c-2]` is 5.
213. A fixed point cannot move to the origin: `point e-1 (1,1)`, `c-1 fix e-1`, `c-2 coincident [e-1, origin]` gives `conflicting` [c-1, c-2], `failed` true, e-1 unchanged.
214. Constraints between reserved names only: a sketch with no entities and `c-1 perpendicular [x_axis, y_axis]` gives `redundant` [c-1], status `redundant`, `dof` 0, `failed` false; with `c-1 parallel [x_axis, y_axis]` instead, `conflicting` [c-1], status `conflicting`, `failed` false, and `issues()` is `[Conflicting { constraints: [c-1] }]`. `point e-1 (1,2)` with `c-1 fix origin` gives `redundant` [c-1], e-1 unchanged, `dof` 2.
215. Drag: on `RECT`, `begin_drag(Point { point: origin })` fails with `UnknownDragTarget { target: "origin" }` and `begin_drag(Entity { entity: x_axis, grab: [0, 0] })` fails with `UnknownDragTarget { target: "x_axis" }`.
216. `render` of the errors of tests 202 and 204, first cases, with the context of section 6.10: `An item of this sketch uses a name reserved for the sketch's origin and axes, so the sketch cannot be read. Delete and redraw it, or report it if you did not edit the file by hand.` and `Coincident on the line from (0, 0) to (80, 0) cannot use the center of the origin: the origin is a single point. Pick the origin itself instead.` (the title leaves out the misused `origin`); their details are `reserved_id id=origin` and `reserved_misuse constraint=c-9 type_name="coincident" reference="origin.center"`.


### 6.16 Face sketch fallback frame

217. The second face example of section 2.2 deserializes with `fallback_frame: Body` and re-serializes to `{"kind":"face","body":"b-1","face":{"q":"f-ext1/end-cap","fp":"plane|n=0,0,1|c=40,25,30|a=4000|adj=4,4"},"fallback":{"origin":[0.0,0.0,30.0],"x_axis":[1.0,0.0,0.0],"normal":[0.0,0.0,1.0]},"fallback_frame":"body"}`; with `"fallback_frame": "world"` it deserializes with `World` and re-serializes exactly as in test 12, without the key; with `"fallback_frame": "local"` it fails to deserialize. In the schema of test 15, the `face` variant has the property `fallback_frame` with the enum `["world", "body"]`, and `fallback_frame` is not in its `required` list.

### 6.17 Region loops and references

218. `Region::outline()`: test 147 gives `e-1,e-2,e-3,e-4`; test 148 gives `~e-1,~e-4,~e-3,~e-2` (traversal order, while its key is `~e-1,~e-2,~e-3,~e-4`); test 155 gives `e-1,e-2,e-3,e-4` (the two edges of `e-1` written once); test 151 gives `e-1,e-2,~e-5` and `e-3,e-4,e-5`; test 167 gives `e-1,e-2,~e-3,e-4`; the first region of test 228 gives `e-1,e-2,e-3,~e-5,e-3,e-4`.
219. `RegionLoop` text: `"e-2,e-3,e-1"` parses and displays as `e-1,e-2,e-3`; `"e-3,~e-5,e-3,e-4,e-1,e-2"` as `e-1,e-2,e-3,~e-5,e-3,e-4`; `"e-1,e-1,e-2,e-1"` as `e-1,e-2`; `"e-1,~e-1"` stays `e-1,~e-1`; `"e-10,e-9"` as `e-10,e-9` and `"e-9,e-10"` as `e-10,e-9` (byte order). Each of `""`, `"e-1,,e-2"`, `"~~e-1"`, `"e 1"`, `"e-1;e-2"`, `"e-1,"` fails with `InvalidRegionKey { text }` with the input as `text`. `RegionLoop::new(vec![])` fails with `InvalidRegionKey { text: "" }`, and `RegionLoop::new` of the entries of `"e-2,e-3,e-1"` displays as `e-1,e-2,e-3`.
220. `{"key": "e-1,e-2,e-3,e-4", "fp": "c=40,25|a=4000", "outline": "e-2,e-3,e-4,e-1"}` deserializes as `RegionRef` and re-serializes to `{"key":"e-1,e-2,e-3,e-4","fp":"c=40,25|a=4000","outline":"e-1,e-2,e-3,e-4"}`; with `"outline": ""` it fails to deserialize. `serde_json::to_string(&regions[0].reference())` for test 147 is exactly `{"key":"e-1,e-2,e-3,e-4","fp":"c=40,25|a=4000","outline":"e-1,e-2,e-3,e-4"}`.

### 6.18 Matching by boundary

In tests 221 to 236, `R0` is the reference test 220 serializes, `R0'` the same without `outline` (as written before file format version 2), and `match(E, R)` is `match_region(&build_profile(&E).regions, &<the ids of E>, &R)`. `RECT'` is `RECT` without its constraints; entity lists name the lines of `RECT'` that change and the ones added. Region indices follow section 3.13.7.

221. Corner chamfer line (corpus R01): for `s` in 0.5, 5 and 10, `RECT'` with `e-1` ending at (80 - s, 0), `e-2` starting at (80, s) and `line e-6 (80-s,0)->(80,s)` has one region with key `e-1,e-2,e-3,e-4,e-6`, outline `e-1,e-6,e-2,e-3,e-4` and area `4000 - s^2 / 2`; `match(E, R0)` is `Resolved { indices: [0], method: Boundary, successions: [] }` for every size.
222. Line deleted and redrawn in place (corpus R06a): `RECT'` without `e-2`, plus `line e-9 (80,0)->(80,50)`: `match(E, R0)` is `Resolved { indices: [0], method: Boundary, successions: [Succession { entity: e-2, now: [e-9] }] }`, and `match(E, R0')` is `Resolved { indices: [0], method: Boundary, successions: [] }` (without an outline no replacement is inferred, section 3.14). With `e-4` also replaced by `line e-10 (0,50)->(0,0)`: `match(E, R0)` gives the successions `[e-2 -> [e-9], e-4 -> [e-10]]` in that order, and `match(E, R0')` none (two stored entities are removed).
223. Line redrawn 10 mm further out (corpus R06b): `RECT'` with `e-1` ending at (90, 0), `e-3` starting at (90, 50), `e-2` deleted and `line e-9 (90,0)->(90,50)`: the results of test 222, for `R0` and for `R0'`.
224. Side line split in two (corpus R49): `RECT'` with `e-2` ending at (80, 25), plus `line e-6 (80,25)->(80,50)`: `match(E, R0)` and `match(E, R0')` are `Resolved { indices: [0], method: Boundary, successions: [Succession { entity: e-2, now: [e-2, e-6] }] }`.
225. Side line replaced by a notch (corpus R66): `RECT'` without `e-3`, plus `line e-9 (80,50)->(50,50)`, `line e-10 (50,50)->(50,40)`, `line e-11 (50,40)->(30,40)`, `line e-12 (30,40)->(30,50)`, `line e-13 (30,50)->(0,50)`: one region of area 3800; `match(E, R0)` is `Resolved { indices: [0], method: Boundary, successions: [Succession { entity: e-3, now: [e-9, e-10, e-11, e-12, e-13] }] }` (traversal order), and `match(E, R0')` is `Resolved { indices: [0], method: Boundary, successions: [] }`.
226. Two neighboring lines replaced: `RECT'` without `e-2` and `e-3`, plus `line e-9 (80,0)->(80,50)` and `line e-10 (80,50)->(0,50)`: the region's key is `e-1,e-10,e-4,e-9` and its outline `e-1,e-9,e-10,e-4`; `match(E, R0)` and `match(E, R0')` are `Resolved { indices: [0], method: Boundary, successions: [] }` (the old run between `e-1` and `e-4` holds two removed entities, so no replacement is inferred, and neither new line lies on a surviving line).
227. Arc continued on its circle: the slot of test 166 with `e-2` ending at angle 0 and `arc e-9 c(20,0) r5 from 0 to pi/2` added; the stored reference is `Region::reference()` of test 166's region (`{key: e-1,e-2,e-3,e-4, fp: c=10,0|a=278.539816, outline: e-1,e-2,e-3,e-4}`): `Resolved { indices: [0], method: Boundary, successions: [Succession { entity: e-2, now: [e-2, e-9] }] }`.
228. Circle across a side (corpus R04): `RECT'` plus `circle e-5 c(40,50) r10`: regions `e-1,e-2,e-3,e-4,~e-5` (area 4000 - 50 pi), `e-3,e-5` (the lower half disc, area 50 pi) and `~e-3,e-5` (the upper half disc, outside the rectangle); `match(E, R0)` is `Resolved { indices: [0, 1], method: Coverage, successions: [] }`: the upper half disc lies on the other side of `e-3` and is never used.
229. Circle inside (corpus R50, decision D2): `RECT'` plus `circle e-5 c(40,25) r10`: regions `e-1,e-2,e-3,e-4;~e-5` and `e-5`; `match(E, R0)` is `Resolved { indices: [0, 1], method: Coverage, successions: [] }`. A stored hole stays a hole: the reference `{key: e-1,e-2,e-3,e-4;~e-5, fp: c=40,25|a=3921.460184, outline: e-1,e-2,e-3,e-4}` against the entities of `PLATE` with `e-2` deleted and `line e-9 (80,0)->(80,50)` added (regions `e-1,e-3,e-4,e-9;~e-5` and `e-5`) gives `Resolved { indices: [0], method: Boundary, successions: [Succession { entity: e-2, now: [e-9] }] }`.
230. Overlapping rectangles (corpus R05): `line e-1 (0,0)->(30,0)`, `line e-2 (30,0)->(30,50)`, `line e-3 (30,50)->(0,50)`, `line e-4 (0,50)->(0,0)`, `line e-5 (20,0)->(70,0)`, `line e-6 (70,0)->(70,50)`, `line e-7 (70,50)->(20,50)`, `line e-8 (20,50)->(20,0)`: regions `e-1,e-2,e-3,e-8` (the overlap, area 500), `e-1,e-3,e-4,~e-8` (area 1000) and `~e-2,e-5,e-6,e-7` (area 2000). `{key: e-1,e-2,e-3,e-4, fp: c=15,25|a=1500, outline: e-1,e-2,e-3,e-4}` gives `Resolved { indices: [0, 1], method: Coverage, successions: [] }` and `{key: e-5,e-6,e-7,e-8, fp: c=65,25|a=1500, outline: e-5,e-6,e-7,e-8}` gives `Resolved { indices: [0, 2], method: Coverage, successions: [] }`.
231. A second rectangle on an extended line is never added silently: `RECT'` without `e-2`, with `e-1` ending at (200, 0), plus `line e-9 (80,0)->(80,50)`, `line e-5 (200,0)->(200,20)`, `line e-6 (200,20)->(150,20)`, `line e-7 (150,20)->(150,0)`: regions `e-1,e-3,e-4,e-9` and `e-1,e-5,e-6,e-7`, no findings; `match(E, R0)` is `Ambiguous { candidates: [[0], [1]] }`.
232. A deleted bevel with a chamfer added elsewhere in the same edit: the stored reference is `{key: e-1,e-2,e-3,e-4,e-5, fp: c=39.535865,24.725738|a=3950, outline: e-1,e-2,e-5,e-3,e-4}` (corpus R03's outline with the bevel `e-5` from (80, 40) to (70, 50)); the edit leaves `line e-1 (5,0)->(80,0)`, `line e-2 (80,0)->(80,50)`, `line e-3 (80,50)->(0,50)`, `line e-4 (0,50)->(0,5)` and adds `line e-6 (0,5)->(5,0)`. With `outline`: `Resolved { indices: [0], method: Boundary, successions: [] }` (the bevel's old run is not replaced by anything, and the chamfer's old run was empty). Without `outline`: `Resolved { indices: [0], method: Boundary, successions: [] }` too: the stored key cannot tell where `e-5` was, so no replacement is inferred (section 3.14).
233. A fully redrawn outline: lines `e-11` to `e-14` with the coordinates of `RECT`: `match(E, R0)` is `Resolved { indices: [0], method: Fingerprint, successions: [] }`; with the outline 1 percent larger (`e-11` to `e-14` around (0, 0) to (80.8, 50), area 4040) it is `Missing { loss: Redrawn }`.
234. A deleted side line opens the outline (newcomer error corpus NC11): `RECT'` without `e-2` has no region; `match(E, R0)` and `match(E, R0')` are `Missing { loss: Deleted { entities: [e-2] } }`.
235. The stored entities remain but no longer close: `RECT'` with `e-2` starting at (80, 1) gives `Missing { loss: Open }`; so does `RECT'` with `e-2` marked construction.
236. Order does not matter: 50 permutations of the entities of test 230, drawn with a fixed seed, each with `entities` passed in reversed order, give the results of test 230.

### 6.19 Open ends

237. A small gap (newcomer corpus NC01): the lines of `RECT'` with `e-4` ending at (0, 0.3) have no region and exactly the findings `[OpenEndpoint { entity: e-4, point: [0, 0.3], connect: Some(Connection { first: e-4.end, second: e-1.start, gap: 0.3 }) }]`, rendered (context of section 6.10) as `The end of the line from (0, 50) to (0, 0.3) at (0, 0.3) is not connected to other geometry.`, with `fixes()` `[ConnectEnds { first: e-4.end, second: e-1.start }]`. Adding `c-1 coincident [e-4.end, e-1.start]` and solving moves both points to (0, 0.15) bitwise equal, and `build_profile` of the result has one region with key `e-1,e-2,e-3,e-4` and no findings.
238. A gap over `CONNECT_DISTANCE`: with `e-4` ending at (0, 3) instead, the findings are `[open_endpoint e-1 at (0,0), open_endpoint e-4 at (0,3)]`, both without `connect`, and their `fixes()` are empty.
239. Closest pairs first: `line e-1 (0,0)->(10,0)`, `line e-2 (10.5,0)->(20,0)`, `line e-3 (10,1)->(10,10)`: the end of `e-1` at (10, 0) is within 2 mm of both `e-2`'s start (0.5) and `e-3`'s start (1); the closest pair is used, and the findings are, in order, `e-1` at (0, 0); `e-2` at (10.5, 0) with `connect { first: e-2.start, second: e-1.end, gap: 0.5 }`; `e-2` at (20, 0); `e-3` at (10, 1); `e-3` at (10, 10), all but the second without `connect`.

### 6.20 Message words, details and fixes

Unless stated, the context is that of section 6.10.

240. Titles on `PLATE` with its values: `title(c-10)` is `Distance 80 mm (width)`; `title(c-16)` is `Diameter 10 mm (hole_d)`; `title(c-15)` is `Vertical distance 25 mm`; `title(c-5)` is `Horizontal on the line from (0, 0) to (80, 0)`; `title(c-1)` is `Coincident between the line from (0, 0) to (80, 0) and the line from (80, 0) to (80, 50)`; `title(c-14)` is `Point on object between the circle at (40, 25) with radius 5 mm and the line from (40, 0) to (40, 50)`; `title(c-99)` is `None`. Without values (`values` empty), `title(c-10)` is `Distance width`. For test 118, `title(c-1)` is `Distance 5 mm` with `measured` `{c-1: 5}` and `Distance 7 mm` without it.
241. Entity words: `entity(e-5)` on `PLATE` is `the circle at (40, 25) with radius 5 mm`, `entity(x_axis)` is `the x axis`, `entity(origin)` is `the origin`, `entity(e-9)` is `None`; on test 166, `entity(e-2)` is `the arc from (20, -5) to (20, 5) around (20, 0)` and `entity(e-4)` is `the arc from (0, 5) to (0, -5) around (0, 0)`; on test 56, `entity(e-1)` is `the line from (0, 0.5) to (10, 0.5)` with `solved` the result's entities and `the line from (0, 0) to (10, 1)` without; on the first sketch of test 33, with the line's id `e-1`, `entity(e-1)` is `a line of this sketch`.
242. Document units: with `units: In`, test 108 renders `In 'Sketch 1', Parallel between the line from (0, 0) to (3.149606, 0) and the line from (3.149606, 1.968504) to (0, 1.968504) is not needed: the other constraints already hold it.` and test 110 renders `In 'Sketch 1', Distance 0.19685 in is not needed: the other constraints already set it.`
243. A conflict after adding a dimension (newcomer corpus NC07): `line e-1 (0,0)->(40,0)`, `line e-2 (40,0)->(40,20)`, `line e-3 (40,20)->(0,20)`, `line e-4 (0,20)->(0,0)`, `c-1 distance e-1 = 40`, `c-2 distance e-1 = 30`: `issues()` is `[Conflicting { constraints: [c-1, c-2] }]`, rendered `In 'Sketch 1', Distance 30 mm cannot hold together with Distance 40 mm.`, with `fixes` `[DeleteConstraint { c-2 }, MakeReference { c-2 }, DeleteConstraint { c-1 }, MakeReference { c-1 }]`.
244. Titles that would read the same: on `line e-1 (0,0)->(40,0)`, `line e-2 (0,10)->(40,10)`, `c-1 distance e-1 = 40`, `c-2 distance e-2 = 40`, `SolveIssue::Conflicting { constraints: [c-1, c-2] }` renders `In 'Sketch 1', Distance 40 mm on the line from (0, 10) to (40, 10) cannot hold together with Distance 40 mm on the line from (0, 0) to (40, 0).`
245. Fixes: test 21's error gives `[DeleteConstraint { c-9 }]`, test 39's `[]`; test 108's issue gives `[DeleteConstraint { c-9 }]`, test 110's `[MakeReference { c-2 }, DeleteConstraint { c-2 }]`, test 112's with value 4 `[DeleteConstraint { c-3 }, MakeReference { c-3 }, DeleteConstraint { c-2 }, DeleteConstraint { c-1 }]`, and `NotConverged` `[]`; the finding of test 168 gives `[ConnectEnds { first: e-4.end, second: e-1.start }]` and those of test 154 `[]`.
246. Details (`Display`): test 21's error is `unknown_entity constraint=c-9 entity=e-9`; test 27's first case `wrong_entity_kind constraint=c-9 type_name="parallel" entity=e-5 found=circle expected="a line"`; `InvalidPointRef { text: "e-1.mid" }` is `invalid_point_ref text="e-1.mid"`; test 32's first case `negative_radius entity=e-5 kind=circle radius=-1`; test 34's first case `invalid_placement reason=normal_not_unit`; `NonFiniteCursor` is `non_finite_cursor`; test 111's issue `conflicting constraints=c-1,c-2`; test 110's `redundant constraint=c-2 type_name="distance" dimension=true`; `NotConverged` is `not_converged`; the finding of test 237 `open_endpoint entity=e-4 point=0,0.3 connect=e-4.end,e-1.start,0.3`; the overlap of test 158 `overlap entities=e-1,e-5 start=20,0 end=60,0`.
247. Message lint: every message rendered in tests 144 to 146, 216 and 237 to 244, and every row of section 4 rendered on the sketches of tests 21 to 42, 108 to 112 and 154 to 168, passes every pattern of the message lint of [the error guidelines](../guidelines/errors.md) (the checklist item that lists them), and none contains an entity or constraint id of the test's sketch.

### 6.21 Mirrored drawings, coverage and failed components

`SLOT` is the slot of test 166 with `c-1 coincident [e-1.end, e-2.start]`, `c-2 coincident [e-2.end, e-3.start]`, `c-3 coincident [e-3.end, e-4.start]`, `c-4 coincident [e-4.end, e-1.start]`, `c-5 tangent [e-1, e-2]`, `c-6 tangent [e-3, e-2]`, `c-7 tangent [e-3, e-4]`, `c-8 tangent [e-1, e-4]`, `c-9 fix e-4.center`, `c-10 radius e-4 = 5`, `c-11 equal [e-2, e-4]`, `c-12 angle [x_axis, e-1] = 30 deg` and `c-13 vertical_distance [e-4.center, e-2.center] = 10`.

248. Mirrored plate. `mirrored()` of `PLATE` has the entities `line e-1 (0,0)->(80,0)`, `line e-2 (80,0)->(80,-50)`, `line e-3 (80,-50)->(0,-50)`, `line e-4 (0,-50)->(0,0)`, `circle e-5 c(40,-25) r5` and the construction line `e-6 (40,0)->(40,-50)`, and the constraints of `PLATE` with `c-15` replaced by `vertical_distance [e-5.center, e-1.start]` with the expression `25 mm`; ids, order and plane are unchanged. Solving it with `PLATE`'s values returns its entities unchanged (bitwise), `fully_constrained`, `dof` 0 and `measured` `{c-10: 80, c-11: 50, c-15: 25, c-16: 10}`. With `c-10 = 100` the solved entities are those of test 103 with every `v` negated, within 1e-9.
249. Mirrored slot. `solve(SLOT)` has `failed` false and puts the center of `e-2` at (17.320508075688775, 10): the slot turned by 30 degrees about the origin. `mirrored()` of `SLOT` has `c-1 coincident [e-1.end, e-2.end]`, `c-2 coincident [e-2.start, e-3.start]`, `c-3 coincident [e-3.end, e-4.end]`, `c-4 coincident [e-4.start, e-1.start]`, `c-12 angle [e-1, x_axis]` and `c-13 vertical_distance [e-2.center, e-4.center]`, every other constraint unchanged, the arc `e-2` from `-pi/2` to `pi/2` and the arc `e-4` from `-3*pi/2` to `-pi/2`. Solving it gives the mirror of `solve(SLOT)`: every line end, center and arc end point within 1e-9 of the original's with `v` negated (the center of `e-2` at (17.320508075688775, -10)), and the same `failed`, `dof`, status, `redundant`, `conflicting`, entity states and `issues()`.
250. Mirroring twice, points and regions. `mirrored()` of `mirrored()` is `PLATE` for `PLATE` and `SLOT` for `SLOT`; for `RECT` plus `c-9 vertical_distance e-2 = 50`, it is that sketch with `c-9` written `vertical_distance [e-2.start, e-2.end]` and the same expression. On `SLOT`, `mirrored_point(e-2.start)` is `e-2.end`, `mirrored_point(e-4.end)` is `e-4.start`, and `mirrored_point` returns `e-1.start`, `e-4.center` and `origin` unchanged. For every region of tests 150, 151 and 166, `mirrored_region` of its `Region::reference()` has the key and the outline of the `Region::reference()` of the region of `build_profile` of the mirrored entities whose centroid is its own with `v` negated (within 1e-9) and whose area is its own (within 1e-9 relative; the ring and the disc of `PLATE` share a centroid), and `match_region` finds it there with method `Key`. Examples: test 151's `{key: e-1,e-2,~e-5, outline: e-1,e-2,~e-5}` becomes `{key: ~e-1,~e-2,e-5, outline: e-5,~e-2,~e-1}`; test 166's key `e-1,e-2,e-3,e-4` becomes `~e-1,e-2,~e-3,e-4`, and `PLATE`'s `e-1,e-2,e-3,e-4;~e-5` becomes `~e-1,~e-2,~e-3,~e-4;~e-5`.
251. A dimension the sketch cannot take (newcomer corpus NC08): `line e-1 (0,0)->(30,0)`, `line e-2 (30,0)->(30,40)`, `line e-3 (30,40)->(0,0)`, `c-1 distance e-1 = 30`, `c-2 distance e-2 = 40`, `c-3 distance e-3 = 80` (no triangle has these sides), `c-4 coincident [e-1.end, e-2.start]`, `c-5 coincident [e-2.end, e-3.start]`, `c-6 coincident [e-3.end, e-1.start]`: `failed` true, the entities unchanged (bitwise), `redundant` and `conflicting` empty, `dof` 3 and status `under_constrained` (diagnosed at the warm start, section 3.8), and `issues()` exactly `[NotConverged]`, rendered `'Sketch 1' could not be solved from its current shape. Undo the last change, or drag the geometry closer to the intended shape.` The same holds with `c-3` = 1, 5, 71, 75, 90, 150, 500 and 1000, whose iterations end near other degenerate shapes. With `c-3 = 50` the entities are returned unchanged with `failed` false.
252. Coverage never depends on the stored area. (a) The entities of test 230 with rectangle A widened to x 0..35 (`e-1 (0,0)->(35,0)`, `e-2 (35,0)->(35,50)`, `e-3 (35,50)->(0,50)`) give the regions `e-1,e-2,e-3,e-8` (the overlap, area 750), `e-1,e-3,e-4,~e-8` (area 1000) and `~e-2,e-5,e-6,e-7` (area 1750); the two references of test 230, whose areas are from before (1500 each), give `Resolved { indices: [0, 1], method: Coverage, successions: [] }` and `Resolved { indices: [0, 2], method: Coverage, successions: [] }`: the stretches where `e-1` and `e-5`, and `e-3` and `e-7`, overlap keep the stored boundary of B. (b) `RECT'` without `e-2`, with `e-1` ending at (100, 0) and `e-3` starting at (100, 50), plus `line e-9 (100,0)->(100,50)` and `line e-10 (80,0)->(80,50)`, gives the regions `e-1,e-10,e-3,e-4` (area 4000) and `e-1,~e-10,e-3,e-9` (area 1000), and `match(E, R0)` is `Resolved { indices: [0, 1], method: Grown, successions: [] }`: the new line `e-9` is on the boundary of the union.
253. The split grid (section 5.3, correctness of its budget row): `build_profile` gives 732 regions and 81 `open_endpoint` findings and no other findings. The `Region::reference()` that each of the 10 cells of the first row had on the grid benchmark gives `Ambiguous` with its two pieces as one candidate (they are connected through `e-x`, and its disc fills no hole, because the stored hole stays a hole) and no piece of it in any other candidate: the cells beside it and above it keep one of its lines on the same side, so they are seeds too, but none of them is connected to it through geometry that is new to the reference (section 3.14, step 2, several components). That of every other region of the grid benchmark gives `Resolved` with the one region of the same key and method `Key`.

### 6.22 Native and WebAssembly

255. Native and WebAssembly agree (section 3.12; `tests/cross_target.rs`). The test holds, as Rust literals in the shortest form that reads back to the same `f64` (as `{:?}` prints it; clippy's `excessive_precision` rejects longer ones), the values the native build gives on x86_64 Linux (where the examples' expected results are blessed) for: (a) the chain drag of section 5.2 (test 198), after frames 50 and 100, the pivots `e-k-al.center` for `k` from 1 to 24 and the free end `e-24-ar.center`; (b) the chain with every `radius` value set to 6 (test 199), the same 25 points after `solve`; since item 14, (c) the curve chain drag of section 5.2 after frames 50 and 100, the points `e-k-el.minor` and `e-k-s1` for `k` from 1 to 24 (unit vectors and square roots); (d) the elliptical arc `E-11` of section 2.12 with `c-1 fix e-11.center`, `c-2 distance [e-11.center, e-11.major] = 25`, `c-3 horizontal [e-11.center, e-11.major]` and `c-4 distance [e-11.start, e-11.end] = 30` after `solve`, its `start_angle` and `end_angle` (`atan2`, compared modulo 2π). Test 405 holds the `cosh` and `sinh` literals of hyperbolas apart, in the group a cut can move (section 6.26). On every target it computes them again, and each coordinate holds within 1e-9 of its literal; the targets this compares are x86_64 Linux and `wasm32-unknown-emscripten`, which CI runs (section 3.12), not Windows or macOS. A failure prints every value it computed in the form of the literals, so an intended change to the solver updates them by pasting. `cargo test -p partsmith-sketch --target wasm32-unknown-emscripten`, which CI runs (delivery.md 2.4, `kernel-wasm`), runs it and every other test of this section under Node, so the WebAssembly build is held to these native values and to the expected values of every other test, those of the profiles of section 6.11 and test 200 included. The property tests run there with their generated cases only: under Node, Emscripten's file system is in memory, and `.cargo/config.toml` cannot give the target `-sNODERAWFS`, since `crates/partsmith-wasm/build.rs` must repeat every link argument configured there into the browser module, so proptest cannot read `tests/properties.proptest-regressions`, and the saved cases replay natively only. No other literal needs relaxing for it: on 2026-10-27 every test of this section passed there as written but test 97, whose spawned thread cannot start there, test 249 already holds the slot's center within 1e-9, and each bitwise expectation compares results of one run with each other or with their input, or names a value that substitution and freezing give exactly.

### 6.23 Chains (M2)

Section 3.18 and [ADR 0059](../adr/0059-curve-chains-and-the-region-union-in-the-sketch-crate.md), in `tests/chains.rs`. The sketches give only their entities, passed to `build_chain`, `match_chain` and `chain_through` in the order listed:

- `PATH`: `line e-1 (0,0)->(40,0)`, `arc e-2 c(40,10) r10 from -pi/2 to 0`, `line e-3 (50,10)->(50,40)`: a line, a quarter arc tangent to it, and a line tangent to the arc. `P-KEY` is the key `e-1,e-2,e-3`.
- `ELBOW`: `line e-1 (0,0)->(40,0)`, `line e-2 (40,30)->(40,0)`: a corner, with `e-2` drawn toward it.
- `HOOK`: `line e-1 (0,0)->(40,0)`, `arc e-2 c(40,-10) r10 from pi/2 to pi`: an arc that leaves the line's end going back the way the line came.
- `ZIGZAG`: `line e-1 (0,0)->(40,0)`, `line e-2 (40,0)->(40,20)`, `line e-3 (40,20)->(20,-20)`: `e-3` crosses `e-1` at (30, 0).
- `RECT` is the entities of section 6.0's `RECT`.

Messages use the context of section 6.10 with the test's sketch, and units `Mm` unless stated. Coordinates hold within 1e-9 and turns within 1e-12 unless the test says bitwise.

263. Chain keys (3.18.1). `"e-1,~e-2,e-3".parse::<ChainKey>()` has the entries `(e-1, false)`, `(e-2, true)`, `(e-3, false)` and displays as `e-1,~e-2,e-3`. Its `reversed()` displays as `~e-3,e-2,~e-1`, and reversing that gives the first key back.
264. Invalid chain keys (3.18.1). Each of `""`, `"e-1,,e-2"`, `"e-1,~~e-2"`, `"e-1;e-2"`, `"e-1, e-2"`, `"e-1,e-1"` and `"e-1,~e-1"` fails to parse with `InvalidChainKey { text }`, `text` the input. `ChainKey::new(vec![])` fails with `InvalidChainKey { text: "" }`. `ChainKey::new` of the entries `(e-1, false)` and `(e-1, true)` fails with `InvalidChainKey { text: "e-1,~e-1" }`.
265. Fingerprint text (3.18.5). `ChainFingerprint { start: [0, 0], end: [50, 40], length: 70 + 5 * pi }` displays as `s=0,0|e=50,40|l=85.707963`, and `start: [-0.0, 1e-7]` displays its start as `s=0,0`. Each of `s=0,0|e=1,1`, `s=0,0|e=1,1|l=-1`, `e=1,1|s=0,0|l=1`, `s=0,0|e=1,1|l=x`, `s=0,0|e=1,1|l=1e3`, `s=+1,0|e=1,1|l=1` and `s=0,0|e=1,1|l=.5` fails to parse with `InvalidChainFingerprint { text }`, `text` the input. `s=-0,0|e=1,1|l=1` parses with a start u of bitwise `0.0`.
266. Reference JSON (3.18.5). `{"key": "e-1,e-2,e-3", "fp": "s=0,0|e=50,40|l=85.707963"}` deserializes to a `ChainRef` with `closed` false, and `serde_json::to_string` gives `{"key":"e-1,e-2,e-3","fp":"s=0,0|e=50,40|l=85.707963"}`. With `"closed": true` it serializes with `"closed":true` after `fp`. With an extra member `"outline": "e-1"` it fails to deserialize. The schema text of `schemars::schema_for!(ChainRef)` contains the patterns of `ChainKey` and `ChainFingerprint` (sections 3.18.1 and 3.18.5), and its `required` is `["key", "fp"]`.
267. A smooth open chain (3.18.2). `build_chain(PATH, P-KEY)` is `Ok` with `closed` false and three edges: `Line { start: [0, 0], end: [40, 0] }`, `Arc { center: [40, 10], radius: 10, start: [40, 0], end: [50, 10], ccw: true }` and `Line { start: [50, 10], end: [50, 40] }`, each with `reversed` false and its entity. It has two junctions, at (40, 0) and (50, 10), each with `abs(turn) <= 1e-12` and `is_tangent()`; `is_smooth()` is true; `length` is `70 + 5 * pi` within 1e-12; `start()` is (0, 0), `end()` (50, 40), `start_tangent()` (1, 0) and `end_tangent()` (0, 1). `reference()` serializes as the first JSON of test 266.
268. Junctions share their points bitwise (3.18.2). `PATH` with `arc e-2 c(40,10.0000005) r10 from -pi/2 to 0` (its start 0.0000005 mm above the end of `e-1`, within `PROFILE_TOLERANCE`): `build_chain` is `Ok`; the end of edge 0 and the start of edge 1 are bitwise equal to the arc's own start point, the end of edge 1 and the start of edge 2 are bitwise (50, 10), the start of `e-3`, and the start of edge 0 is bitwise (0, 0).
269. A reversed entry and a corner (3.18.2). `build_chain(ELBOW, e-1,~e-2)` has edge 1 `Line { start: [40, 0], end: [40, 30] }` with `entity` `e-2` and `reversed` true, one junction at (40, 0) with `turn` `pi / 2` (bitwise `1.5707963267948966`), not tangent, `is_smooth()` false, `length` 70, and the fingerprint text `s=0,0|e=40,30|l=70`.
270. Closed chains (3.18.2). `build_chain(RECT, e-1,e-2,e-3,e-4)` has `closed` true, four junctions at (80, 0), (80, 50), (0, 50) and (0, 0) in this order, each with `turn` `pi / 2`, `length` 260, the fingerprint text `s=0,0|e=0,0|l=260`, and a `reference()` with `closed` true. The end of edge 3 is bitwise (0, 0). `build_chain(RECT, e-3,e-4,e-1,e-2)` is closed and starts at (80, 50).
271. A circle (3.18.2). `circle e-5 c(40,25) r5` with the key `e-5` gives `closed` true, one edge `Circle { center: [40, 25], radius: 5, ccw: true }`, no junctions, `start()` and `end()` (45, 25), `start_tangent()` (0, 1), `length` `10 * pi` and `is_smooth()` true. The key `~e-5` gives `ccw` false and `start_tangent()` (0, -1). `arc e-6 c(0,0) r10 from 0 to 2 * pi - 1e-10`, whose ends lie 1e-9 mm apart, with the key `e-6` gives `closed` true, one edge `Circle { center: [0, 0], radius: 10, ccw: true }` with `entity` `e-6`, `start()` and `end()` bitwise (10, 0), and one junction at (10, 0) that is tangent. The key `~e-6` gives `ccw` false. `RECT` with `e-5` and the key `e-1,e-5` gives `Err(NotCurve { entity: e-5, kind: Circle })`.
272. Deleted entities (3.18.2 step 1). On `PATH`, `e-1,e-9,e-3` gives `Err(Deleted { entities: [e-9], all: false })` and `e-9,e-8` gives `Err(Deleted { entities: [e-8, e-9], all: true })`. `match_chain` of a reference with either key gives `Missing` with the same loss.
273. Kinds, construction and size (3.18.2 step 2). `PATH` with `point e-4 (60,40)` and the key `e-3,e-4` gives `NotCurve { entity: e-4, kind: Point }`. `PATH` with `e-2` construction gives `Construction { entity: e-2 }` for `P-KEY` and `Deleted { entities: [e-9], all: false }` for `e-1,e-2,e-9`. `PATH` with `point e-4 (60,40)` and `e-1` construction gives `Construction { entity: e-1 }` for `e-1,e-4`. `line e-7 (10,10)->(10,10.0000004)` with the key `e-7` gives `ZeroLength { entity: e-7 }`.
274. Ends that do not meet (3.18.2 step 3). `ELBOW` with `line e-2 (40,30)->(40,0.3)` and the key `e-1,~e-2` gives `Disconnected { end: e-1.end, start: e-2.end, gap }` with `gap` 0.3 within 1e-12. With `e-2` ending at (40, 3) the gap is 3. With `e-2` ending at (40, 0.0000009) the chain builds, and the end of edge 0 is bitwise (40, 0.0000009).
275. Turning back (3.18.2 step 6). `build_chain(HOOK, e-1,e-2)` gives `TurnsBack { entities: [e-1, e-2], point: [40, 0] }`.
276. Crossing (3.18.2 step 7). `build_chain(ZIGZAG, e-1,e-2,e-3)` gives `Crosses { entities: [e-1, e-3], point }` with `point` (30, 0). `PATH` builds, though its arc touches both lines: consecutive entries that meet only at their junction do not cross.
277. Order of the entities (3.18.2). `build_chain` of `PATH`'s entities in reverse order with `P-KEY` gives a chain bitwise equal to test 267's.
278. Matching by key (3.18.3). On `PATH`, `match_chain` of `{key: P-KEY, fp: s=1,1|e=2,2|l=1}` is `Resolved` with test 267's chain and empty `successions`: the fingerprint decides nothing. On `PATH` with `e-2` deleted and `arc e-6 c(40,10) r10 from -pi/2 to 0` added in its place, the reference of test 266 is `Missing { loss: Deleted { entities: [e-2], all: false } }`. On `RECT` with `e-4` from (0, 50) to (0, 0.3), `{key: e-1,e-2,e-3,e-4, fp: s=0,0|e=0,0|l=260, closed: true}` is `Missing { loss: Disconnected { end: e-4.end, start: e-1.start, gap } }` with `gap` 0.3 within 1e-12. The same reference with `closed` false is `Resolved` with an open chain of three junctions. On `RECT` as it is, that reference with `closed` false is `Resolved` with a closed chain.
279. The chain through a pick (3.18.4). On `PATH`, `chain_through` of `e-1`, `e-2` and `e-3` each gives `e-1,e-2,e-3`. On `ELBOW`, `e-1` gives `e-1,~e-2` and `e-2` gives `e-2,~e-1`. On `RECT`, `e-3` gives `e-3,e-4,e-1,e-2`. On `PATH` with `line e-4 (40,0)->(40,-20)`, where three ends meet at (40, 0), `e-3` gives `e-2,e-3`, `e-1` gives `e-1` and `e-4` gives `e-4`.
280. What a pick skips (3.18.4). On `PATH` with `e-3` construction, `chain_through` of `e-1` gives `e-1,e-2` and of `e-3` gives None. On `PATH` with `point e-4 (60,40)`, `e-4` gives None, and so does `e-9`, which the sketch does not have. `line e-7 (10,10)->(10,10.0000004)` gives None for `e-7`. On `RECT` with `circle e-5 c(40,25) r5`, `e-5` gives `e-5`. On `PATH` with `line e-8 (20,-10)->(20,10)`, which crosses the interior of `e-1`, `e-1` gives `e-1,e-2,e-3`.
281. Mirrored chains (3.17). On `PATH`, `mirrored_chain` of the reference of test 266 has the key `e-1,~e-2,e-3`, the fingerprint text `s=0,0|e=50,-40|l=85.707963` and `closed` false. `build_chain` of `PATH.mirrored()`'s entities with that key gives edge 1 `Arc { center: [40, -10], radius: 10, start: [40, 0], end: [50, -10], ccw: false }`, the mirror of test 267's edge. On `RECT`, `mirrored_chain` of the closed reference of test 270 keeps the key `e-1,e-2,e-3,e-4`, the fingerprint text and `closed`. It builds on `RECT.mirrored()` with four turns of `-pi / 2`. On `RECT` with `circle e-5 c(40,25) r5`, the key `e-5` becomes `~e-5`. On `PATH`, the key `e-1,~e-9` stays `e-1,~e-9`.
282. Reasons for deleted entities (4.5). `render` of `Deleted { entities: [e-9], all: false }` is `one of them is no longer in the sketch`, of `Deleted { entities: [e-8, e-9], all: false }` is `2 of them are no longer in the sketch`, and of `Deleted { entities: [e-8, e-9], all: true }` is `none of them is in the sketch anymore`.
283. Reasons that name an entity (4.5). Each on the sketch of test 273 that gives it: `NotCurve { entity: e-4, kind: Point }` renders `the point at (60, 40) is not a line or an arc`, and since item 14 `the point at (60, 40) is not a curve`; `Construction { entity: e-2 }` renders `the arc from (40, 0) to (50, 10) around (40, 10) is construction geometry`; `ZeroLength { entity: e-7 }` renders `the line from (10, 10) to (10, 10) has no length`. The `NotCurve` of test 271 renders `the circle at (40, 25) with radius 5 mm has no ends to join to the other curves`.
284. Reasons at junctions (4.5). The loss of test 274 renders `the end of the line from (0, 0) to (40, 0) and the end of the line from (40, 30) to (40, 0.3) are 0.3 mm apart`, and in units `In` `the end of the line from (0, 0) to (1.574803, 0) and the end of the line from (1.574803, 1.181102) to (1.574803, 0.011811) are 0.011811 in apart`. The loss of test 275 renders `the arc from (40, 0) to (30, -10) around (40, -10) turns back along the line from (0, 0) to (40, 0) at (40, 0)`, and that of test 276 `the line from (0, 0) to (40, 0) and the line from (40, 20) to (20, -20) cross at (30, 0)`.
285. Fixes and shown entities (4.5). The loss of test 274 with the gap of 0.3 has `fixes()` `[ConnectEnds { first: e-1.end, second: e-2.end }]` and `entity()` `e-2`. With the gap of 3 its fixes are empty. With `e-2` ending at (40, 2), a gap of exactly `CONNECT_DISTANCE`, the fix is offered. Every other loss of tests 272 to 276 has no fixes. `arc e-1 c(0,0) r10 from 0 to 6.2` matched with `{key: e-1, fp: s=10,0|e=10,0|l=62.831853, closed: true}` gives `Disconnected { end: e-1.end, start: e-1.start, gap }`, with `gap` below `CONNECT_DISTANCE`, and no fixes: both points belong to `e-1`. `entity()` is None for `Deleted`, the entity itself for the losses of test 273 and for `NotCurve` of a circle, `e-2` for `TurnsBack` and `e-3` for `Crosses`.
286. Details (4.4). `Display` gives `deleted entities=e-9 all=false`, `deleted entities=e-8,e-9 all=true`, `not_curve entity=e-4 kind=point`, `construction entity=e-2`, `zero_length entity=e-7`, `disconnected end=e-1.end start=e-2.end gap=0.3`, `turns_back entities=e-1,e-2 point=40,0` and `crosses entities=e-1,e-3 point=30,0` for the losses of tests 272 to 276.
287. Unreadable chains (4.1). `InvalidChainKey { text: "e-1,,e-2" }` and `InvalidChainFingerprint { text: "s=0,0" }` render `A chain of curves stored in this document cannot be read. Pick the curves again.`, have no fixes, and display as `invalid_chain_key text="e-1,,e-2"` and `invalid_chain_fingerprint text="s=0,0"`. Every message and reason rendered in tests 282 to 287 passes the message lint of test 247 and contains no entity id of its sketch.
288. Match results as JSON (2.10). The `Missing` result of test 272's first case serializes as `{"kind":"missing","loss":{"kind":"deleted","entities":["e-9"],"all":false}}`, and the result of test 278's first case has `"kind":"resolved"` and `"successions":[]`. The `NotCurve` loss of test 273 serializes as `{"kind":"not_curve","entity":"e-4","entity_kind":"point"}`.
337. Pieces of one line or one circle (3.18.2 steps 5 and 7). `line e-1 (0,0)->(40,0)` and `line e-2 (40,0)->(80,0)` with the key `e-1,e-2` build an open chain with one tangent junction at (40, 0), and `is_smooth()` is true. `arc e-1 c(0,0) r10 from 0 to pi/2` and `arc e-2 c(0,0) r10 from pi/2 to pi` with the key `e-1,e-2` build the same way, with the junction at (0, 10). Shared stretches are measured on the curves as drawn. These pieces share none.
338. A shared stretch (3.18.2 step 7). `line e-1 (0,0)->(40,0)`, `line e-2 (40,0)->(40,10)`, `line e-3 (40,10)->(60,10)`, `line e-4 (60,10)->(60,0)` and `line e-5 (60,0)->(20,0)` with the key `e-1,e-2,e-3,e-4,e-5` give `Crosses { entities: [e-1, e-5], point: [20, 0] }`: `e-5` runs back over `e-1` from (40, 0) to (20, 0), and the stretch starts at (20, 0) in the direction of `e-1`.

### 6.24 Region union (M2)

Section 3.19, in `tests/union.rs`, except test 302, which checks chains and sits in `tests/chains.rs`. Tests 289 to 298 are the unit tests of `union` in `crates/partsmith-features/src/profile.rs` at a3f4573, with the same sketches and assertions, through `union_regions` ([ADR 0059](../adr/0059-curve-chains-and-the-region-union-in-the-sketch-crate.md) decision 9). The regions come from `build_profile` of the sketch's entities, in profile order. The *area* of a union is the sum over its parts of the outer loop's signed area plus each hole's signed area. The *entities* of a loop are its edges' entity ids, sorted. Areas hold within 1e-6.

289. One region is its own union: `RECT`'s one region gives one part whose outer loop equals the region's outer loop, with no holes.
290. A hole and the disc that fills it make the whole rectangle: `RECT` with `circle e-5 c(40,25) r10`, both regions: one part, no holes, outer entities `e-1, e-2, e-3, e-4`, area 4000.
291. Two halves drop their shared line and merge their split sides: `RECT` with `line e-5 (40,0)->(40,50)`, both regions: one part with outer entities `e-1, e-2, e-3, e-4`, an outer edge `{entity: e-1, reversed: false, curve: Line { start: [0, 0], end: [80, 0] }}`, and outer signed area 4000.
292. Two circle halves make the whole circle: `circle e-5 c(0,0) r10` with `line e-6 (-10,0)->(10,0)`, both regions: one part whose outer loop is one edge of `e-5`, a `Circle` of radius 10 with `ccw` true, and area `100 * pi`.
293. Pieces of a line with an arc between them stay separate: `RECT` with `circle e-5 c(40,0) r10`, the region `e-1,e-2,e-3,e-4,~e-5` alone: outer entities `e-1, e-1, e-2, e-3, e-4, e-5`.
294. Three strips merge through the middle: `RECT` with `line e-5 (20,0)->(20,50)` and `line e-6 (60,0)->(60,50)`, all three regions: one part, area 4000, outer entities `e-1, e-2, e-3, e-4`.
295. A ring around an unselected middle keeps its hole: `RECT` with `circle e-5 c(40,25) r10` and `circle e-6 c(40,25) r20`, every region but `e-5`: one part with one hole whose entities are `e-5`, area `4000 - 100 * pi`.
296. Disjoint regions stay separate: `RECT` with `circle e-5 c(200,0) r5`, both regions: two parts.
297. Regions touching at a corner stay separate: `RECT` with `line e-5 (80,50)->(100,50)`, `line e-6 (100,50)->(100,70)`, `line e-7 (100,70)->(80,70)` and `line e-8 (80,70)->(80,50)`, both regions: two parts, area 4400.
298. A union touching itself on a circle keeps the arcs apart: `RECT` with `circle e-5 c(40,40) r10` and `line e-6 (40,0)->(40,50)`, the two regions whose key contains `~e-5`: one part, no holes, outer entities `e-1, e-2, e-3, e-3, e-4, e-5, e-5`, no outer edge that ends where it starts, area `4000 - 100 * pi`.
299. No regions: `union_regions(&[])` is `Ok` with no parts.
300. Regions of no arrangement: a hand-built `Region` whose outer loop is `RECT`'s region's outer loop run the other way (each edge's curve reversed, in reverse order) gives `Err(UnionError)`, whose `Display` is `the selected profile regions do not form a planar arrangement`.
301. The union benchmark scenarios (5.1 and 5.3, correctness of their budget rows): the 722 regions of the grid benchmark give one part with no holes, four outer edges and area 9025; its 361 cell regions alone give one part with 361 holes and area `9025 - 361 * pi`; the long outline's one region gives one part of 1000 edges with no holes.
302. The curve chain scenarios of the long outline (5.1 and 5.3, correctness of the `build_chain` and `chain_through` budget rows): `build_chain` of the long outline with `e-p-0,e-p-1,...,e-p-999` is `Ok` with `closed` true, 1000 edges and 1000 junctions, none tangent. `chain_through(long outline, e-p-0)` gives that key.

### 6.25 Entities of format version 3, recipes and display polylines (M2)

These tests come with the item named in each (ADR 0066). Its test author writes them when that item's code lands, in wave 2 or 3. None is a test of wave 1. `E-10`, `E-11` and so on stand for the JSON examples of section 2.12 with those ids. `POLES` is `point e-21 (0,0)`, `point e-22 (10,20)`, `point e-23 (30,20)` and `point e-24 (40,0)`, all construction, with `E-20`.

303. Ellipse JSON (item 14, 2.12). `E-10` deserializes, and `serde_json::to_string` of it is exactly `{"id":"e-10","type":"ellipse","center":[40.0,25.0],"major":[20.0,0.0],"minor_radius":10.0}`.
304. Key orders of the curves with ends (item 14, 2.12). `E-11`, `E-12`, `E-13` and `E-14` re-serialize with keys in the orders `id, type, center, major, minor_radius, start_angle, end_angle`, `id, type, vertex, focus, start_parameter, end_parameter`, `id, type, center, major, minor_radius, start_parameter, end_parameter` and `id, type, start, control, end, rho`.
305. B-spline defaults (item 14, 2.12). `E-20` re-serializes with the keys `id, type, degree, poles, knots`, with no `weights` and no `periodic`. `E-25` re-serializes with `id, type, degree, poles, weights, knots, periodic`. `E-20` with `"periodic": false` added re-serializes without `periodic`.
306. Fit spline JSON (item 14, 2.12). `E-30` re-serializes to exactly `{"id":"e-30","type":"fit_spline","points":["e-31","e-32","e-33"]}`. `E-30` with `"periodic": true` added re-serializes with `"periodic":true` after `points`.
307. Fixed spline JSON (item 14, 2.12). `E-40` re-serializes with the keys `id, type, degree, poles, weights, knots`, its `poles` an array of three arrays of two numbers.
308. New point roles (item 14, 2.4). `"e-12.vertex"`, `"e-12.focus"` and `"e-14.control"` parse to the roles `Vertex`, `Focus` and `Control` and display as the input. `"e-12.apex"` fails with `InvalidPointRef { text: "e-12.apex" }`.
309. Points of the curves with ends (item 14, 3.20.1). Within `1e-9`: `E-11` has `.start` (20, 0) and `.end` (0, 10); `E-12` has `.start` (10, 5), `.end` (-10, 5), `.vertex` (0, 0) and `.focus` (0, 5); `E-13` has `.start` (15.430806348152437, -5.8760059682190064) and `.end` (15.430806348152437, 5.8760059682190064); `E-10` has `.center` (40, 25) and no `.start`.
310. Points through point entities (item 14, 3.20.1). In the sketch `POLES`, `SketchParams::point` of `e-20.start` is (0, 0) and of `e-20.end` is (40, 0). `SketchEntity::point(Start)` of `e-20` is `None`.
311. Display polylines cover the new kinds only (item 14, 3.20.9). `display_curves` of `RECT`'s entities with `E-10` added returns exactly one `DisplayCurve`, for `e-10`, with one polyline.
312. A closed polyline (item 14, 3.20.9). The polyline of `E-10` starts at (60, 25), and its last vertex equals its first bitwise.
313. Polyline vertices lie on the curve (item 14, 3.20.9). Every vertex `(x, y)` of `E-10`'s polyline has `((x - 40) / 20)^2 + ((y - 25) / 10)^2` within `1e-9` of 1. Every vertex `(x, y)` of `E-14`'s polyline (rho 0.5, a parabola arc) has `y` within `1e-9` of `x * (40 - x) / 40`. Its first vertex is (0, 0) and its last (40, 0).
314. Polyline bounds (item 14, 3.20.9). For each segment of `E-10`'s polyline, with `t1` and `t2` the eccentric angles of its two vertices (found by the test with `atan2` in the ellipse's frame, with `t2` taken in `(t1, t1 + 2 * pi]`), the ellipse's point at `(t1 + t2) / 2` lies within 0.01 mm of the segment. For each segment, the angle between the ellipse's tangents at `t1` and `t2` is at most `2 * pi / 72 + 1e-12`.
315. A B-spline's polyline (item 14, 3.20.9). In `POLES`, the polyline of `e-20` starts at (0, 0) and ends at (40, 0) bitwise. Every vertex lies within `1e-9` of the cubic Bezier with those four control points, which the test evaluates by its own de Casteljau steps.
316. Degrees of freedom (item 14, 3.20.3). A sketch of only `E-10` solves with `dof` 5 and `status` `under_constrained`. Alone, `E-11` gives 7, `E-12` 6, `E-13` 7 and `E-14` 6.
317. Built on point entities (item 14, 3.20.3). `POLES` solves with `dof` 8 and `e-20` `under_constrained`. With `fix` on `e-21`, `e-22`, `e-23` and `e-24` (bare ids) it solves with `dof` 0 and `e-20` `fully_constrained`.
318. Constants of the solve (item 14, 3.20.3). A drag frame of `POLES` that moves `e-22` to (12, 22) returns `e-20` bitwise equal to the input record, with `e-22` at (12, 22) within `1e-6`.
319. Spline problems (item 14, 3.20.5, 3.20.8). In `POLES`, `E-20` with each change below fails validation with `InvalidSpline { entity: e-20, problem }`: `degree` 0 or 26 with `Degree`; poles `e-21, e-22, e-23` with `TooFewPoints`; seven knots with `KnotCount`; knots `[0, 0, 0, 1, 1, 1, 1, 1]` with `Knots`; since item 14's spec, knots `[1, 1, 1, 1, 1.0000000000000002, 1.0000000000000002, 1.0000000000000002, 1.0000000000000002]` (one `f64` step apart, the spacing rule) with `Knots`; weights `[1, 1, 1]` with `WeightCount`; weights `[1, 0, 1, 1]` and `[1, 1e-310, 1, 1]` (not greater than `f64::MIN_POSITIVE`) with `WeightNotPositive`; knots `[0, 0, 0, 0, 1e-310, 1e-310, 1e-310, 1e-310]` (at most `f64::MIN_POSITIVE` after 0) with `Knots`; `degree` 2 with knots `[0, 0, 0, 1e-7, 1, 1, 1]` (closer than `1e-6` of the knot range) with `Knots`; poles `e-21, e-22, e-21, e-24` with `RepeatedPoint`. In a sketch with `point e-26 (0,0)`, `point e-27 (10,10)` and `point e-28 (20,0)`, `E-25` with knots `[0, 2, 1, 3]` fails with `Knots`.
320. Poles that are not points (item 14, 3.20.8). In `POLES`, `E-20` naming `e-99` in place of `e-22` fails with `InvalidPoint { entity: e-20, point: e-99 }`. With `line e-22 (10,20)->(11,20)` in place of the point `e-22` it fails with `InvalidPoint { entity: e-20, point: e-22 }`.
321. Rho (item 14, 3.20.8). `E-14` with `rho` 0, 1, -0.5 or 1e-320 (a middle weight not greater than `f64::MIN_POSITIVE`) fails with `InvalidRho`. With `rho` 0.999 it validates.
322. Messages of the new checks (item 14, 4.1). `InvalidRho` of `E-14` with `rho` 1 renders `Rho 1 of the conic from (0, 0) to (40, 0) must be greater than 0 and less than 1.` `InvalidSpline` of `E-40` with `degree` 30 renders `The spline from (0, 0) to (20, 0) cannot be used: its degree must be 1 to 25. Delete it and draw it again.`
323. Words of the new kinds (item 14, 3.20.11). `MessageContext::entity` gives `the ellipse at (40, 25)` for `E-10`, `the elliptical arc from (20, 0) to (0, 10)` for `E-11`, `the parabola from (10, 5) to (-10, 5)` for `E-12`, and `the closed spline through (0, 0)` for a periodic `fit_spline` whose first point is at (0, 0).
324. Linked entity JSON (item 26, 2.12). `E-60` re-serializes with the keys `id, type, start, end, link`, and its `link` with `kind, body, edge`. `E-63` re-serializes with `construction` after `link`. `E-64`'s `link` re-serializes to exactly `{"kind":"sketch","feature":"f-sk1","entity":"e-9"}`. A link with the extra member `"note": 1` fails to deserialize.
325. Links a kind cannot take (item 26, 3.20.7). Each fails validation with `InvalidLink { entity, kind }` of that entity's kind: `E-61`'s `vertex` link on `line e-61 (0,0)->(1,0)`; `E-60`'s `edge` link on `point e-60 (0,0)`; a `sketch` link on `E-20` in `POLES`; any link on a text; an `edge` link on `E-14`.
326. A linked entity is fixed (item 26, 3.20.7). The sketch of `E-60` with `line e-2 (40,0)->(50,10)` and `c-1 coincident [e-2.start, e-60.end]` solves with `E-60` bitwise unchanged, `e-60` `fully_constrained` and `dof` 2.
327. A linked entity cannot be dragged (item 26, 3.20.7). On that sketch, `begin_drag` with `Point { point: e-60.start }` fails with `LinkedDragTarget { target: "e-60.start" }`, which renders `This geometry follows other geometry. Break its link to drag it.`
328. Text JSON (item 27, 2.12). `E-50` re-serializes with the keys `id, type, text, font, size, path, horizontal_alignment`. With `"vertical_alignment": "baseline"` added it re-serializes without `vertical_alignment`. With `"horizontal_alignment": "left"` it re-serializes without `horizontal_alignment`.
329. Text checks (item 27, 3.20.6, 3.20.8). `E-50` with `cline e-51 (0,0)->(30,0)` validates. It fails with `InvalidPath { entity: e-50, path }` when `path` is `e-99`, a point entity or `e-50`. It fails with `InvalidFont { entity: e-50 }` when `font` is `""`, `"Liberation Sans"` or `"<64 a digits>.woff2"`. It validates with `font` `"<64 a digits>.ttf"`, `"<64 a digits>.otf"` and `DEFAULT_FONT`.
330. Text stays out of the arrangement (item 27, 3.20.6). `build_profile` of `RECT` with `E-50` along `e-1` gives the same regions and findings as `RECT` alone.
331. Words of a text (item 27, 3.20.11). `MessageContext::entity` gives `the text 'LID'` for `E-50`, and `the text 'ABCDEFGHIJKLMNOPQRST...'` for the text `ABCDEFGHIJKLMNOPQRSTUVWXYZ`.
332. Recipes take ids from the caller (item 14, 3.21, ADR 0080). For the recipe `control_point_spline` with the poles of `POLES` applied to `RECT` with a `new_id` that counts its calls, every id in the result's `entities` and `constraints` is one `new_id` returned, in call order, entities first.
333. Recipes keep what was there (item 14, 3.21). In that result, the input's entities and constraints come first, bitwise equal and in their order.
334. A change on the wire (item 14, 2.13). `serde_json::to_string` of a `SketchChange` has the top-level keys `params`, `entities` and `constraints` in that order, with empty lists written as `[]`.
335. The schema of the new kinds (item 14, 3.3). In `schemars::schema_for!(SketchParams)` as item 14 builds it, the `type` constants of entities are the four kinds of section 2.3 and the eight curve kinds of section 2.12, 12 in all, and the `PointRef` pattern is the eight-role pattern of section 2.4's note. Item 27 adds `text`. Item 26 adds the `kind` constants `edge`, `vertex`, `section`, `silhouette` and `sketch` of `SketchLink`, after `origin`, `datum` and `face`. Test 15 changes with each of them in that item's spec step: its `type` list in items 14 and 27, its `kind` list in item 26.
339. A parabola with no focal distance (item 14, 3.20.1). `E-12` with `focus` [0, 0] validates. `display_curves` gives it one polyline of the single vertex (0, 0). `build_profile` reports `ZeroLength { entity: e-12 }`.
340. `fix` on a spline built on point entities (item 14, 3.20.4). `POLES` with `c-1 fix e-20` (a bare id) solves with `dof` 0 and `e-20` `fully_constrained`.
341. A recipe validates its input first (item 14, 3.21). For the ellipse recipe of section 2.13's examples, `apply_recipe` on `RECT` with `point e-1 (5,5)` added returns `DuplicateId { id: e-1 }` and never calls `new_id`.

### 6.26 Conics and splines (M2 item 14)

These come with item 14 ([ADR 0077](../adr/0077-solver-rows-of-conics-and-splines.md) to [ADR 0081](../adr/0081-axis-roles-of-ellipses-and-hyperbolas.md)), in `tests/curves.rs` and `tests/curve_profiles.rs`, and the property tests in `tests/properties.rs`, each a module of the one test binary `tests/integration.rs` (ADR 0035), with the curve generator of section 6.13 in `tests/common/`. `E-10` to `E-14`, `E-20`, `E-25` and `E-30` are the examples of section 2.12, and `POLES` is section 6.25's. `LOOP` is `point e-21 (0,0)`, `point e-22 (60,30)`, `point e-23 (-20,30)` and `point e-24 (40,0)`, all construction, with `E-20`. `FIT4` is `point e-31 (0,0)`, `point e-32 (10,0)`, `point e-33 (20,0)` and `point e-34 (30,0)`, all construction, with `{"id": "e-30", "type": "fit_spline", "points": ["e-31", "e-32", "e-33", "e-34"]}`. `SQUARE` is the points `e-31 (10,0)`, `e-32 (0,10)`, `e-33 (-10,0)` and `e-34 (0,-10)`, all construction, with the same `e-30` and `"periodic": true`. A chain's edge is `build_chain(entities, key)`'s first edge. Tests 390 to 409 hold parabolas, hyperbolas and rho conics apart. A cut by m2-plan.md risk 11 can then move them without weakening another test. Such a cut also takes, as their owners state: the conic links of the curve chain benchmark (section 5.2), with the counts tests 385 and 388 give for the chain without them; test 255 (c)'s literals, pasted again from that chain; `parabola_hyperbola_conic_case` (section 6.13); features/sketch.md tests 55 to 57; protocol.md test 128's kinds `parabola`, `hyperbola` and `conic` and test 131's points of `E-12`; and, since item 15, test 438, the three kinds among the curves `smooth` accepts (section 3.22.1), their bullets of the smooth rows (section 3.22.3), and the three kinds in the `expected` string `"an elliptical arc, parabola, hyperbola, conic or spline"` of section 3.22.1. That string then reads `"an elliptical arc or spline"` there and twice in test 414.

342. Axis roles parse (2.4, ADR 0081). `"e-10.major"` and `"e-10.minor"` parse to `Major` and `Minor` and display as the input. The schema's `PointRef` pattern is the one of section 2.4's note with eight roles.
343. Axis points (3.20.1, 3.20.3). Within `1e-9`: `E-10` has `.major` (60, 25) and `.minor` (40, 35); `E-11` has `.major` (20, 0) and `.minor` (0, 10); `SketchEntity::point(Major)` of `E-12` is `None`. On `E-10` alone, `begin_drag` with `Point { point: e-10.minor }` and `update((45, 40))` give `minor_radius` 15 within 1e-9 with `center` and `major` bitwise unchanged, and `update((40, 20))`, below the major axis, gives `minor_radius` 5 within 1e-9, with `.minor` at (40, 30). `begin_drag` with `Point { point: e-10.major }` and `update((40, 55))` give `major` (0, 30) within 1e-9 with `center` and `minor_radius` bitwise unchanged. `E-10` with `point e-7 (40,20)`, `c-1 fix e-7` and `c-2 coincident [e-10.minor, e-7]` solves with `failed` false, the result's `.minor` within 1e-9 of (40, 20), and the result solving again to itself bitwise (3.7.6). With `c-3 fix e-10.center` added, `failed` is true: `.minor` stays on the left of `major` (3.20.3), and `major` would have to turn half a turn to bring it to (40, 20).
344. Roles a kind does not have (3.4, 4.1). With `line e-1 (0,0)->(1,0)`: `E-10` with `c-1 coincident [e-10.start, e-1.start]` fails with `InvalidPointRole { point: e-10.start, kind: Ellipse }`, which renders `Coincident between the ellipse at (40, 25) and the line from (0, 0) to (1, 0) uses a point that the ellipse at (40, 25) does not have: an ellipse has only a center and the ends of its axes.` In a sketch with `point e-26 (0,0)`, `point e-27 (10,10)` and `point e-28 (20,0)`, `E-25` with `c-1 coincident [e-25.start, e-1.start]` fails with `InvalidPointRole { point: e-25.start, kind: Bspline }`.
345. What the catalog takes (3.4). A sketch of `RECT`, `E-10`, `E-11`, `POLES` and `point e-7 (1,1)`, plus any one of these `c-9`, validates: `point_on_object e-7 on e-10`; `point_on_object e-7 on e-11`; `point_on_object e-7 on e-20`; `tangent [e-1, e-10]`; `tangent [e-10, e-20]`; `tangent [x_axis, e-20]`; `concentric [e-10, e-11]`; `equal [e-10, e-11]`; `coincident [e-11.major, e-7]`; `distance [e-10.center, e-10.minor] = 10`; `fix e-20`. Test 407 holds the conic's cases.
346. What the catalog refuses (3.4). The sketch of test 345 with `FIT4` and `circle e-5 c(40,25) r5` added, plus one `c-9`, fails with `WrongEntityKind` as listed: `point_on_object e-7 on e-30`: entity e-30, found FitSpline, expected "a curve, not a spline through points"; `tangent [e-30, e-1]`: entity e-30, the same; `tangent [e-1, e-2]`: entity e-2, found Line, expected "a curve that is not a line"; `concentric [e-10, e-20]`: entity e-20, found Bspline, expected "a circle, arc, ellipse, elliptical arc or hyperbola"; `equal [e-10, e-5]`: entity e-5, found Circle, expected "an ellipse or elliptical arc"; `equal [e-20, e-10]`: entity e-20, found Bspline, expected "a line, circle, arc, ellipse or elliptical arc".
347. Axes by dimensions (3.20.3). `E-10` with `c-1 fix e-10.center`, `c-2 horizontal [e-10.center, e-10.major]`, `c-3 distance [e-10.center, e-10.major] = 30` and `c-4 distance [e-10.center, e-10.minor] = 5` solves fully constrained with `dof` 0: center (40, 25), `major` (30, 0) and `minor_radius` 5.
348. A point on an ellipse (3.20.3). `E-10`, `point e-7 (70,25)`, `c-1 fix e-10` and `c-2 point_on_object e-7 on e-10` give e-7 (60, 25) and `dof` 1. Without `c-1`, the solve has `failed` false, e-7 on the result's ellipse within 1e-9, and `minor_radius` 10 bitwise: on the major axis line the row's derivative with respect to `b` is zero, and the constant scale `g` keeps it zero.
349. A point on a spline, through a hidden parameter (3.20.3). `POLES`, `point e-7 (20,16)`, `c-1` to `c-4` `fix` on `e-21` to `e-24` (bare ids) and `c-5 point_on_object e-7 on e-20` solve with `dof` 1 and `failed` false. e-7 lies within 1e-9 of the cubic Bezier of the four poles, which the test checks with its own de Casteljau steps and a nearest-point search, and within 1.5 of (20, 15). Solving the result again returns it bitwise (3.7.2): the refined hidden parameter leaves the component untouched.
350. A line tangent to an ellipse without a touch point (3.20.3). `E-10`, `line e-1 (20,40)->(60,40)`, `c-1 fix e-10`, `c-2 horizontal e-1` and `c-3 tangent [e-1, e-10]` give e-1 (20, 35)->(60, 35) and `dof` 2.
351. A tangent at an elliptical arc's end (3.6.4, 3.20.3). `E-11`, `line e-1 (0,10)->(-10,11)`, `c-1 fix e-11`, `c-2 coincident [e-11.end, e-1.start]` and `c-3 tangent [e-1, e-11]` give e-1 starting at (0, 10) with its end's `v` within 1e-9 of 10, and `dof` 1.
352. A tangent at a spline's end (3.20.3). `POLES`, `line e-1 (40,0)->(50,-10)`, `c-1` to `c-4` `fix` on `e-21` to `e-24`, `c-5 coincident [e-20.end, e-1.start]` and `c-6 tangent [e-1, e-20]`: afterwards `abs(cross(unit(e-1.end - e-1.start), unit((40, 0) - (30, 20)))) <= 1e-10`, and `dof` 1.
353. Equal ellipses (3.20.3). `E-10`, `{"id": "e-11", "type": "elliptical_arc", "center": [0, 0], "major": [15, 0], "minor_radius": 8, "start_angle": 0, "end_angle": 1.5707963267948966}`, `c-1 fix e-10` and `c-2 equal [e-10, e-11]` solve with `dof` 5 and `failed` false, and give e-11 a `major` of length 20 and `minor_radius` 10 within 1e-9. The test checks nothing about e-11's center: the internal rows tie the end points to it, and the minimum-norm correction (section 3.11) moves it as well.
354. Fixed kinds (3.20.3). Each of `E-10` and `E-11` alone with `c-1 fix` on its bare id solves unchanged (bitwise), `fully_constrained`, `dof` 0. Tests 390, 398 and 407 hold the same for `E-12`, `E-13` and `E-14`.
355. Elliptical arc output (3.20.3, 3.7.6). `E-11` with `c-1 fix e-11.center`, `c-2 horizontal [e-11.center, e-11.major]` and `c-3 distance [e-11.center, e-11.major] = 30` gives `major` (30, 0), `minor_radius` 10, `start_angle` 0 and `end_angle` pi/2 within 1e-12.
356. Ellipse regions (3.13.2, 3.13.4). `build_profile` of `E-10` alone gives one region, key `e-10`, area `200 * pi` within 1e-9 relative, centroid (40, 25), whose outer loop is one `Ellipse` edge with `ccw` true, and the fingerprint text `c=40,25|a=628.318531`. With `RECT` added, the rectangle's region has key `e-1,e-2,e-3,e-4;~e-10`, area `4000 - 200 * pi` within 1e-9 relative, and its hole is one `Ellipse` edge with `ccw` false.
357. A split ellipse (3.13.2, 2.7). `E-10` and `line e-1 (10,25)->(70,25)` give two regions, `e-1,e-10` and `~e-1,e-10`, each of area `100 * pi` within 1e-9 relative, with centroids (40, 25 + 40 / (3 * pi)) and (40, 25 - 40 / (3 * pi)) within 1e-9, and two `open_endpoint` findings at (10, 25) and (70, 25). The first region's outer loop holds an `EllipticalArc` edge from (60, 25) to (20, 25) with `ccw` true, and its two edges share their ends bitwise.
358. Tangent touches and a shallow crossing (3.13.2). `E-10` and `line e-1 (0,35)->(80,35)` give one region, `e-10`, whose loop is one `Ellipse` edge, two `open_endpoint` findings and no other finding. `E-10` and `circle e-5 c(40,40) r5`, which touches it from outside at (40, 35), give two regions, `e-10` with one `Ellipse` edge and `e-5` with one `Circle` edge, and no finding. Two `bspline`s of degree 3 with knots `[0, 0, 0, 0, 1, 1, 1, 1]` that share their ends and cross at 1 degree, `e-30` on `FIT4`'s points `e-31` to `e-34`, and `e-40` on the construction points `e-41 (0,0)`, `e-42 (10,h)`, `e-43 (20,-h)` and `e-44 (30,0)` with `h = 20 * tan(pi / 180)`, give two regions, each of area `2.8125 * h` within 1e-9 relative, one `self_intersection { entities: [e-30, e-40], point }` with `point` within 1e-9 of (15, 0), and no other finding.
359. Two crossing ellipses (3.13.2). `E-10` and `{"id": "e-15", "type": "ellipse", "center": [40, 25], "major": [0, 20], "minor_radius": 10}` meet at the four points `(40 + 4 sqrt(5) * i, 25 + 4 sqrt(5) * j)` for `i, j` in {-1, 1}, each within 1e-9 of an end of an edge of the profile, and give five regions with no findings. Their keys are `e-10,e-15` once (the lens inside both ellipses, whose four arcs all run counterclockwise), `e-10,~e-15` twice and `~e-10,e-15` twice. The sum of their areas equals `400 * pi` minus the area of the region with key `e-10,e-15`, within 1e-9 relative.
360. A spline that crosses itself (3.13.2, 3.13.3, ADR 0079). `LOOP` gives one region, key `e-20`, area 50.5018545974725 and centroid (20, 900 / 49) within 1e-9, whose loop is one `Bspline` edge with `range` within 1e-12 of `[(1 - sqrt(3 / 7)) / 2, (1 + sqrt(3 / 7)) / 2]`, `forward` true, and `start` and `end` the crossing point. The findings are `open_endpoint` at (0, 0) and (40, 0) and `self_intersection { entities: [e-20, e-20], point }` with `point` within 1e-9 of (20, 90 / 7). That finding renders `The spline from (0, 0) to (40, 0) crosses itself at (20, 12.857143), which splits the outline into several regions.` `build_chain` with the key `e-20` gives `Crosses { entities: [e-20, e-20], point }` with the same `point` within 1e-9 (3.18.2 step 7), whose reason renders `the spline from (0, 0) to (40, 0) crosses itself at (20, 12.857143)`.
361. A spline region's area (3.13.4). `POLES` and `line e-1 (40,0)->(0,0)` give one region, key `~e-1,~e-20`, area 420 within 1e-9 relative and centroid (20, 300 / 49) within 1e-9, fingerprint `c=20,6.122449|a=420`.
362. An open fit spline (3.20.5, ADR 0078). The edge of `build_chain` of `FIT4`'s entities with key `e-30` is a `Bspline` of degree 3 with knots exactly `[0, 0, 0, 0, 10, 20, 30, 30, 30, 30]`, `weights` `None`, `range` `None` and poles (0, 0), (10/3, 0), (10, 0), (20, 0), (80/3, 0) and (30, 0) within 1e-12.
363. A fit spline through three points (3.20.5). `point e-31 (0,0)`, `point e-32 (10,10)`, `point e-33 (20,0)` and `{"id": "e-30", "type": "fit_spline", "points": ["e-31", "e-32", "e-33"]}` give the edge a `Bspline` of degree 2 with poles (0, 0), (10, 20) and (20, 0) within 1e-12 and knots `[0, 0, 0, t, t, t]` with `t = 20 * sqrt(2)` within 1e-12.
364. A periodic fit spline (3.20.5). For `SQUARE`, the edge is a `Bspline` of degree 3, `periodic` true, with poles (0, -15), (15, 0), (0, 15) and (-15, 0) within 1e-12, knots `0`, `10 sqrt(2)`, `20 sqrt(2)`, `30 sqrt(2)`, `40 sqrt(2)` within 1e-12, and `start` (10, 0). The same points listed from `e-32` give the same poles in the same cyclic order.
365. Repeated fit points (3.20.5). `FIT4` with `e-32` at (0, 0) gives the same curve as the fit spline through (0, 0), (20, 0) and (30, 0) (the edge of test 363's rule, degree 2), within 1e-12. So does `FIT4` with `e-32` at (2e-5, 0): it lies farther than `PROFILE_TOLERANCE` from `e-31` but within `1e-6` of the polygon's length 30.
366. The ellipse and elliptical arc tools (3.21.1). `apply_recipe` of the ellipse recipe of section 2.13 on `RECT`, with a `new_id` that counts its calls, gives `entities` `[<its first id>]`, an empty `constraints`, and the new entity `{"type": "ellipse", "center": [40, 25], "major": [20, 0], "minor_radius": 10}` bitwise. The elliptical arc recipe of section 2.13 adds `E-11`'s geometry with `"construction": true`: `start_angle` 0 and `end_angle` pi/2 within 1e-12.
367. Recipes match their tool examples (3.21.1, delivery.md section 2.8 runner test 11). The test reads each example's `.ptsm` as JSON and deserializes the `entities` of its feature record with id `f-sk1` as `SketchEntity` values. It runs the recipe on `SketchParams` on the origin plane `XY` with no entities and no constraints, with a `new_id` that gives `e-1`, `e-2` and so on for entities. The change's `params.entities` equal, in order, the first entities of the example, with every number within 1e-9 and every other member equal. Its `entities` lists their ids, and its `constraints` and `params.constraints` are empty. The example's later records (the lines that close a region and the constraints a user adds, features/sketch.md tests 53 to 59) are not compared. The recipes, each with its example under `examples/sketch/`: `{"kind": "ellipse", "center": [0, 0], "major_end": [30, 0], "minor_point": [0, 15]}` with `tool-ellipse.ptsm` (features/sketch.md test 53); `{"kind": "elliptical_arc", "center": [0, 0], "major_end": [20, 0], "minor_point": [0, 10], "start": [20, 0], "end": [0, 10]}` with `tool-elliptical-arc.ptsm` (test 54); `{"kind": "control_point_spline", "poles": [[0, 0], [10, 20], [30, 20], [40, 0]]}` with `tool-control-point-spline.ptsm` (test 58); and `{"kind": "fit_point_spline", "points": [[10, 0], [0, 10], [-10, 0], [0, -10]], "periodic": true}` with `tool-fit-point-spline.ptsm` (test 59). Tests 393, 401 and 409 compare the parabola, hyperbola and conic recipes with their examples in the same way.
368. The spline tools' defaults (3.21.1, ADR 0078). `control_point_spline` with six poles adds six construction points, then a `bspline` of degree 3 with knots `[0, 0, 0, 0, 1, 2, 3, 3, 3, 3]`; with three poles and `periodic`, degree 2 and knots `[0, 1, 2, 3]`; with two poles, degree 1 and knots `[0, 0, 1, 1]`. `fit_point_spline` with three points adds three construction points, then a `fit_spline` naming them.
369. Tool inputs a recipe refuses (3.21.1). Each fails with `InvalidToolInput { problem }` and never calls `new_id`: an ellipse with `major_end` equal to `center` (`NoMajorAxis`); an ellipse with `minor_point` (50, 25) on the major axis of section 2.13's example (`NoMinorRadius`); a `control_point_spline` with one pole (`TooFewPoints`); a periodic `fit_point_spline` with two points (`TooFewPoints`); a `fit_point_spline` through (0, 0), (0, 0) and (10, 0) (`RepeatedPoint`); an ellipse built in Rust with `center` `[f64::NAN, 0.0]` (`NonFinite`).
370. Tool messages (4.1, 4.4). `InvalidToolInput { problem: TooFewPoints }` renders `A spline needs at least 2 points, or 3 when it is closed. Click more points.`, and its detail is `invalid_tool_input problem=too_few_points`.
371. Recipe JSON (2.13). Every `SketchRecipe` example of section 2.13 round-trips, and `{"kind": "ellipse", "center": [0, 0], "major_end": [1, 0], "minor_point": [0, 1], "construction": false}` re-serializes without `construction`.
372. A chain of an elliptical arc and a line, then a spline (3.18, ADR 0079). On `E-11` and `line e-1 (0,10)->(-20,10)`, `chain_through(e-1)` gives `e-11,e-1`. `build_chain` gives a chain with one tangent junction at (0, 10), `is_smooth()` true, `length` 44.221120551369 within 1e-9 (a quarter of the ellipse, `20 * E(sqrt(3) / 2)` with the complete elliptic integral `E`, plus 20) and the fingerprint text `s=20,0|e=-20,10|l=44.221121`. With `point e-31 (0,10)`, `point e-32 (0,10)`, `point e-33 (-10,10)` and `point e-34 (-20,20)`, all construction, and `{"id": "e-30", "type": "bspline", "degree": 3, "poles": ["e-31", "e-32", "e-33", "e-34"], "knots": [0, 0, 0, 0, 1, 1, 1, 1]}` instead of `e-1`, `build_chain` with the key `e-11,e-30` has one tangent junction at (0, 10): the spline's derivative at its start is zero, and its start tangent is the leg from `e-31` to `e-33`, (-1, 0).
373. A closed curve in a longer chain (3.18.2, 4.5). On `E-10` and `line e-1 (0,0)->(10,0)`, `build_chain` with key `e-1,e-10` gives `NotCurve { entity: e-10, kind: Ellipse }`, whose reason renders `the ellipse at (40, 25) has no ends to join to the other curves`. `chain_through(e-10)` gives `e-10`.
374. Merging a split ellipse (3.19). `union_regions` of both regions of test 357 gives one part whose outer loop is one `Ellipse` edge, center (40, 25), `major` (20, 0), `minor_radius` 10, `ccw` true, bitwise. `union_regions` of the five regions of test 359 gives one part with no hole, whose outer loop has four `EllipticalArc` edges with `ccw` true, two of `e-10` and two of `e-15`, in turn: the arcs the lens shares with the lobes are twins (start and end swapped, `ccw` flipped) and drop out.
375. Merging a split spline (3.19). `SQUARE` and `line e-1 (-20,0)->(20,0)` give two regions. `union_regions` of both gives one part whose outer loop is one `Bspline` edge with `range` `None`, `forward` true and `start` and `end` (10, 0) within 1e-12. `RECT` with the construction points `e-31 (0,25)`, `e-32 (20,40)`, `e-33 (60,10)` and `e-34 (80,25)` and `{"id": "e-30", "type": "bspline", "degree": 3, "poles": ["e-31", "e-32", "e-33", "e-34"], "knots": [0, 0, 0, 0, 1, 1, 1, 1]}` give two regions, which share the whole spline as one piece with `range` `None`, `forward` true in one region and false in the other. `union_regions` of both gives one part with no hole whose outer loop is four `Line` edges, one from each of `e-1` to `e-4`, which run between the rectangle's corners bitwise: the spline's pieces are twins and drop out, and the two pieces of `e-2` and of `e-4` merge back.
376. Matching across a split (3.14). The reference of test 356's region `e-10` matches the two regions of test 357 as `Resolved { method: Coverage }` with both indices.
377. Mirrored ellipse kinds (3.17, ADR 0081). `mirrored()` of `E-11` gives center (0, 0), `major` (0, -10) and `minor_radius` 20 within 1e-12, `start_angle` 0 and `end_angle` pi/2 within 1e-12. `mirrored_point` maps `e-11.start` to `e-11.end`, `e-11.major` to `e-11.minor` and `e-11.minor` to `e-11.major`. The mirrored arc's start is (0, -10), the mirror of the old end, within 1e-12.
378. Mirrored axis constraints hold (3.17). The sketch of test 347 and its `mirrored()` both solve, and the mirrored result's `e-10` is the mirror of the original result's within 1e-9: the same point set, its `.major` at the mirror of the original `.minor` and its `.minor` at the mirror of the original `.major`.
379. Mirrored region keys of new kinds (3.17). `mirrored_region` of the reference to the region of test 361 is matched by key in `build_profile` of `mirrored()`'s entities. Its key has `e-1,e-20` (both flags flipped, as for lines).
380. Polylines of an elliptical arc and a spline (3.20.9). The polyline of `E-11` starts at `SketchEntity::point(Start)` of `E-11` and ends at its `point(End)`, bitwise, which are (20, 0) and (0, 10) within 1e-12 (the end is `20 * cos(pi / 2)` from 0, not 0), and passes the checks of test 314 for its sweep. The polyline of `LOOP`'s `e-20` meets test 315's checks against its own control points. `fill_points` of the `EllipticalArc` edge of the upper region of test 357 gives that edge's start (60, 25) and end (20, 25), bitwise as the edge holds them, and between them the vertices of `E-10`'s polyline with `v > 25`, in counterclockwise order. The polyline's own vertices at (60, 25) and (20, 25) are left out: they lie within `PROFILE_TOLERANCE` of the edge's ends.
381. Polyline bounds by the span test (3.20.9). For every segment of the polyline of `E-25` (with the three points of test 344), the curve between its two vertices, sampled at 64 equal parameter steps by the test's own evaluation under section 3.20.5's periodic convention, lies within 0.01 mm of the segment.
382. Arrangement order (3.12, 3.13.2). `build_profile` of the entities of test 359 and of test 360, each in reverse order, gives the same regions and findings bitwise as in the given order.
383. Properties of the curve generator (6.13). Tests 189 to 192 and 260 hold for the curve generator's cases, with each row of section 3.20.3 re-implemented in the test.
384. Properties of curve arrangements (3.12, 3.13). For 1 to 6 random ellipses, elliptical arcs and `bspline`s with coordinates in [-50, 50], `build_profile` gives loops whose consecutive edges share their ends bitwise; for the entities in reverse order, the same keys and findings, with areas within 1e-9 relative and centroids within 1e-9 (vertices are created in entity order, which can start a loop at another edge and sum its area in another order, section 3.13.2); and, after a translation by a random offset in [-500, 500]^2, the same keys, areas within 1e-9 relative and centroids moved by the offset within 1e-6.
385. Curve chain benchmark (5.2, gate 9). `solve` returns the entities bitwise with `failed` false, `dof` 25 and status `under_constrained`. All 100 drag frames have `failed` false, satisfy every constraint within 1e-9 and put `e-24-ar.center` within 0.01 of the cursor. With every `radius` value set to 6, `solve` has `failed` false, `dof` 25, and every arc of radius 6 within 1e-9, as test 199 has for the chain. The same holds for the chain without its conic links (section 5.2), which a cut by m2-plan.md risk 11 leaves.
386. Ellipse grid (5.3). 722 regions: 361 cells of area `25 - 0.96 * pi`, each with one hole, and 361 discs of area `0.96 * pi`, within 1e-9 relative; the findings are exactly 80 `open_endpoint`.
387. Spline outline (5.3). 20 regions and exactly 38 `open_endpoint` findings. The sum of the regions' areas equals the area of the one region of `e-s` alone within 1e-9 relative.
388. `display_curves` of the curve chain (5.1). It returns 75 `DisplayCurve`s, three per link, in entity order, each passing the checks of tests 313 and 315 for its kind, and 50, two per link, for the chain without its conic links (section 5.2).
389. The tool preview (5.1, ADR 0080). `apply_recipe` of section 5.1's `fit_point_spline`, then `solve` and `display_curves` of the result, gives one polyline that starts at (0, 0) and passes within 1e-9 of every one of the 20 points.

Parabolas, hyperbolas and rho conics (cut order 3, m2-plan.md risk 11):

390. A point on a parabola (3.20.3). `E-12`, `point e-7 (20,5)`, `c-1 fix e-12` and `c-2 point_on_object e-7 on e-12` solve with `dof` 1, and e-7 has `v` within 1e-9 of `u^2 / 20`. `E-12` alone with `c-1 fix e-12` solves unchanged (bitwise), `fully_constrained`, `dof` 0, as test 354 has for the ellipse kinds.
391. Parabola output (3.20.3, 3.7.6). `E-12` with `c-1 fix e-12.vertex`, `c-2 vertical [e-12.vertex, e-12.focus]` and `c-3 distance [e-12.vertex, e-12.focus] = 10` solves with focus (0, 10). Its start and end points lie on `v = u^2 / 40` within 1e-9, and `start_parameter` and `end_parameter` equal `-u` of those points within 1e-12 (the parabola's `x` along `m = (-1, 0)`, section 3.20.3).
392. A parabola with its focus on its vertex (4.3, 3.20.3). `E-12` with `focus` [0, 0] gives the `ZeroLength` finding, which renders `The parabola at (0, 0) has its focus on its vertex and is ignored for profiles. Move the focus away from the vertex, or delete the parabola.` With `line e-1 (5,5)->(10,5)` and `c-1 coincident [e-12.start, e-1.start]` added, it solves with `failed` false. Its four internal rows hold `.start` and `.end` at the vertex, which moves with them, and `c-1` holds within 1e-9 when re-evaluated from the result (3.7.6). With `focus` [0, 5e-7], `start_parameter` -0.001 and `end_parameter` 0.001, `E-12` gives the same `ZeroLength` finding (3.13.1), although its ends (0.001, 0.5) and (-0.001, 0.5) lie 0.002 mm apart.
393. The parabola tool (3.21.1). The parabola recipe of section 2.13 adds `E-12`'s geometry exactly: vertex (0, 0), focus (0, 5), `start_parameter` -10 and `end_parameter` 10 bitwise. The comparison of test 367 holds for `{"kind": "parabola", "vertex": [0, 0], "focus": [0, 5], "start": [10, 5], "end": [-10, 5]}` and `examples/sketch/tool-parabola.ptsm` (features/sketch.md test 55).
394. A parabola tool with no focus (3.21.1). The same recipe with `focus` [0, 0] fails with `InvalidToolInput { problem: NoFocus }`.
395. A parabola region (3.13.2, 3.13.4). `E-12` and `line e-1 (-10,5)->(10,5)` give one region, key `~e-1,~e-12`, area 200/3 within 1e-9 relative, centroid (0, 3) within 1e-9, fingerprint `c=0,3|a=66.666667`.
396. A parabola touching a line at its vertex (3.13.2). `E-12` and `line e-1 (-20,0)->(20,0)` give no region, four `open_endpoint` findings and no `self_intersection`. With `line e-2 (-10,5)->(10,5)` added, they give one region, key `~e-12,~e-2`, area 200/3 within 1e-9 relative, whose outer loop has three edges, `e-2` and two `Parabola` edges of `e-12` that meet at a point within 1e-9 of (0, 0), and two `open_endpoint` findings, at (-20, 0) and (20, 0).
397. A mirrored parabola (3.17). `mirrored()` of `E-12` gives vertex (0, 0), focus (0, -5), `start_parameter` 10 and `end_parameter` -10, and its start point (10, -5), the mirror of the old start.
398. A point on a hyperbola's branch (3.20.3). `E-13`, `point e-7 (12,1)`, `c-1 fix e-13` and `c-2 point_on_object e-7 on e-13` solve with `dof` 1, and e-7 has `u > 0` and `(u / 10)^2 - (v / 5)^2` within 1e-9 of 1. `E-13` alone with `c-1 fix e-13` solves unchanged (bitwise), `fully_constrained`, `dof` 0.
399. Hyperbola output (3.20.3, 3.7.6). `E-13` with `c-1 fix e-13.center`, `c-2 horizontal [e-13.center, e-13.vertex]` and `c-3 distance [e-13.center, e-13.vertex] = 20` solves with `major` (20, 0). With the solved `minor_radius` `b` (the internal rows may move it, section 3.20.3), its start and end have `u > 0` and `(u / 20)^2 - (v / b)^2` within 1e-9 of 1, and `start_parameter` equals `asinh(v / b)` of its start within 1e-12.
400. A hyperbola's vertex (3.20.1, ADR 0081). `E-13` has `.vertex` (10, 0).
401. The hyperbola tool (3.21.1). The hyperbola recipe of section 2.13 adds a hyperbola with center (0, 0), `major` (10, 0), `minor_radius` 5, and `start_parameter` and `end_parameter` `-asinh(1)` and `asinh(1)` within 1e-15. The comparison of test 367 holds for `{"kind": "hyperbola", "center": [0, 0], "major_end": [10, 0], "minor_point": [0, 5], "start": [14.14213562373095, -5], "end": [14.14213562373095, 5]}` and `examples/sketch/tool-hyperbola.ptsm` (features/sketch.md test 56).
402. A hyperbola region (3.13.4). `E-13` and `line e-1 (15.430806348152437,5.8760059682190064)->(15.430806348152437,-5.8760059682190064)` give one region of area `50 * (sinh(1) * cosh(1) - 1)` within 1e-9 relative.
403. A hyperbola and an ellipse (3.13.2). `E-13` and `{"id": "e-15", "type": "ellipse", "center": [0, 0], "major": [12, 0], "minor_radius": 6}` meet at `(10 * sqrt(1.22), 5 * sqrt(0.22))` and `(10 * sqrt(1.22), -5 * sqrt(0.22))` within 1e-9, and give two regions.
404. Properties with parabolas, hyperbolas and conics (6.13). Tests 189 to 192 hold for 256 cases of `parabola_hyperbola_conic_case` in CI and 4096 nightly, and test 384's properties hold with random parabolas, hyperbolas and conics among its curves.
405. Hyperbola literals across targets (3.12). In `tests/cross_target.rs`, the solved `start_parameter` and `end_parameter` of test 399 (`asinh`), and the points `.start` and `.end` of `E-13` (`cosh`, `sinh`), are held as test 255 holds its literals.
406. A rho conic's shoulder (3.20.1). `E-14` with `rho` 0.3 gives the edge of `build_chain` with key `e-14` a `Bspline` with weights `[1, 3/7, 1]` within 1e-15, whose point at parameter 0.5, by the test's own rational de Casteljau steps, is (20, 6) within 1e-12.
407. A point on a conic (3.20.3, 3.4). `E-14`, `point e-7 (20,11)`, `c-1 fix e-14` and `c-2 point_on_object e-7 on e-14` solve with `dof` 1, and e-7 has `v` within 1e-9 of `u * (40 - u) / 40`. `E-14` alone with `c-1 fix e-14` solves unchanged (bitwise), `fully_constrained`, `dof` 0. The sketch of test 345 with `E-14` added validates with `c-9 tangent [e-10, e-14]`, and fails with `c-9 concentric [e-10, e-14]` (`WrongEntityKind`: entity e-14, found Conic, expected "a circle, arc, ellipse, elliptical arc or hyperbola") and with `c-9 equal [e-14, e-10]` (entity e-14, found Conic, expected "a line, circle, arc, ellipse or elliptical arc").
408. A tangent at a conic's start (3.20.3). `E-14`, `line e-1 (0,0)->(-10,-9)`, `c-1 fix e-14`, `c-2 coincident [e-14.start, e-1.start]` and `c-3 tangent [e-1, e-14]` give e-1's end with `u` and `v` equal within 1e-9, and `dof` 1.
409. The conic tool, its refusals and a flat conic (3.21.1, 4.3). The conic recipe of section 2.13 adds `E-14`'s geometry bitwise: start (0, 0), control (20, 20), end (40, 0) and `rho` 0.5. With that recipe, the comparison of test 367 holds for `examples/sketch/tool-conic.ptsm` (features/sketch.md test 57). The same recipe with `control` [20, 0] fails with `Collinear`, with `rho` 1 with `Rho`, and with `end` equal to `start` with `EndsMeet`. `E-14` with `control` [20, 0] validates, and `build_profile` reports `ZeroLength { entity: e-14 }`, which renders `The conic at (0, 0) is flat and is ignored for profiles. Move its control point off the line through its ends, or delete it.`

### 6.27 The remaining constraints (M2 item 15)

These come with item 15 ([ADR W2-2A-1](../adr/W2-2A-1-constraint-records-of-the-remaining-sketch-constraints.md) to [ADR W2-2A-4](../adr/W2-2A-4-block-angle-to-an-axis-and-line-distances-need-no-new-type.md)), in `tests/constraints.rs`, and the property tests in `tests/properties.rs`, each a module of the one test binary `tests/integration.rs` (ADR 0035). Tests 410 to 449 hold `smooth`, `arc_length`, `circle_distance`, `symmetric_curves` and `arc_midpoint`. Among them, test 438 holds `smooth` on a parabola, a hyperbola and a rho conic, and a cut of those kinds moves it (section 6.26). Tests 450 to 469 hold `refraction`, `knot_point` and `weight` apart, the cut group of the M2 plan's risk 11. A cut can then move them without weakening another test. Such a cut also takes, as their owners state: the words on the three types and on block in sections 1.2 and 1.3; the three types' records, errors and words in sections 2.5, 2.8, 3.3, 3.16 and 4, and the names `UnknownKnot` and `NotAPole` in section 3.4; their measured values in sections 3.10 and 3.12; their rows of the tables and their bullets in sections 3.22.1, 3.22.2, 3.22.3, 3.22.5, 3.22.6 and 3.22.7, and section 3.22.4 whole; test 15's three names (36 remain); `ValueKind::Scalar` (only `refraction` and `weight` use it), with its words in sections 2.2, 3.5, 3.6.2 and 3.22.2 and its arms in the engine and the sketch feature; the weight parameters of sections 3.6.1, 3.7.1, 3.7.3, 3.7.6, 3.8, 3.9 and 3.20.3; `refraction_knot_weight_case` (section 6.13); the Block bullet of section 3.22.8 ([ADR W2-2A-4](../adr/W2-2A-4-block-angle-to-an-axis-and-line-distances-need-no-new-type.md)); features/sketch.md section 3.2's `Scalar` sentence, its words on block in the list of item 15's examples, tests 65 and 66 and open issue 6; protocol.md section 1's three names and plain-number values, test 132's description of `ConstraintState::value`, test 135 and open issue 12; file-format.md test 79 and open issue 13; and engine.md's `Scalar` words in sections 3.6 and 3.21 and test 245. `E-20` and `E-25` are the examples of section 2.12, `POLES` is section 6.25's and `FIT4` section 6.26's. Shorthand, beside section 6.0's: `c-1 smooth [e-1, e-20]`; `c-1 arc_length e-1 = 25`; `c-1 circle_distance e-2 to e-1 = 2` (the point form) and `c-1 circle_distance [e-1, e-2] = 10`; `c-1 symmetric_curves [e-1, e-2] about y_axis`; `c-1 arc_midpoint e-2 of e-1`; `c-1 refraction [e-1.end, e-2.start] at x_axis = 1.5`; `c-1 knot_point e-7 on e-40 at 1`; `c-1 weight e-43 of e-40 = 3`. A `Scalar` value is written without a unit: `= 1.5` has `expr` `"1.5"` and value 1.5. Titles and messages (tests 431, 432 and 464) use section 6.10's `MessageContext`, with `solved` and `measured` `None` and the test's values: they describe the stored geometry.

`JOIN` is an arc and a spline that meet at a junction: `arc e-1 c(0,0) r10 from -pi/2 to 0`; `point e-21 (10,0)`, `point e-22 (10,10)`, `point e-23 (0,20)` and `point e-24 (-10,20)`, all construction; `{"id": "e-20", "type": "bspline", "degree": 3, "poles": ["e-21", "e-22", "e-23", "e-24"], "knots": [0, 0, 0, 0, 1, 1, 1, 1]}`; `c-1 fix e-1`, `c-2 coincident [e-1.end, e-20.start]`, `c-3 distance [e-21, e-22] = 10`, `c-4 fix e-24`, `c-5 horizontal [e-24, e-23]` and `c-6 smooth [e-1, e-20]`.

`SIX` is a cubic spline of six fixed poles with two inner knots: `point e-41 (0,0)`, `point e-42 (10,20)`, `point e-43 (20,0)`, `point e-44 (30,20)`, `point e-45 (40,0)` and `point e-46 (50,20)`, all construction; `{"id": "e-40", "type": "bspline", "degree": 3, "poles": ["e-41", "e-42", "e-43", "e-44", "e-45", "e-46"], "knots": [0, 0, 0, 0, 1, 2, 3, 3, 3, 3]}`; `c-1` to `c-6` `fix` on `e-41` to `e-46` (bare ids).

410. Records and schema (2.5, 3.3). The examples `c-31` to `c-36` of section 2.5 deserialize, and `serde_json::to_string` of each equals the example with every space after `:` and `,` removed. `{"id": "c-1", "type": "circle_distance", "curves": ["e-5", "e-11"], "expr": "4 mm", "driving": true}` re-serializes without `driving`. In the schema of test 15, the `type` constants hold `smooth`, `arc_length`, `circle_distance`, `symmetric_curves` and `arc_midpoint` (test 15 counts all 39 names).
411. Shapes it refuses (3.3). Each fails to deserialize as `SketchConstraint`: `{"id": "c-1", "type": "smooth", "curves": ["e-1", "e-2", "e-3"]}`; `{"id": "c-1", "type": "arc_length", "curve": "e-9"}` (no `expr`); `{"id": "c-1", "type": "circle_distance", "point": "e-7", "curve": "e-5", "curves": ["e-5", "e-11"], "expr": "1"}` (two forms); `{"id": "c-1", "type": "circle_distance", "point": "e-7", "expr": "1"}`; `{"id": "c-1", "type": "symmetric_curves", "curves": ["e-1", "e-3"]}` (no `line`); `{"id": "c-1", "type": "arc_midpoint", "point": "e-7", "curve": "e-9", "expr": "1"}` (a value on a type without one).
412. Accessors (2.5). `value_kind()` is `Length` for `arc_length` and both forms of `circle_distance`, and `None` for `smooth`, `symmetric_curves` and `arc_midpoint`. `type_name()` returns the JSON names. `referenced_entities()` of `symmetric_curves [e-1, e-3] about y_axis` is `[e-1, e-3]`, of `circle_distance e-7 to e-5` is `[e-7, e-5]`, and of `arc_midpoint e-9.center of e-9` is `[e-9]`.
413. What the catalog takes (3.22.1). `JOIN` validates. A sketch of `RECT`, `point e-7 (1,1)`, `circle e-5 c(40,25) r5`, `circle e-11 c(40,25) r2`, `arc e-9 c(20,0) r5 from 0 to pi/2` and `arc e-12 c(60,0) r5 from pi/2 to pi`, plus any one of these `c-9`, validates: `arc_length e-9 = 5`; `circle_distance e-7 to e-5 = 2`; `circle_distance origin to e-9 = 2`; `circle_distance [e-5, e-9] = 2`; `symmetric_curves [e-1, e-3] about y_axis`; `symmetric_curves [e-5, e-11] about e-2`; `symmetric_curves [e-9, e-12] about x_axis`; `arc_midpoint e-7 of e-9`; `arc_midpoint origin of e-9`.
414. What the catalog refuses (3.22.1). The sketch of test 413 with `FIT4` (its fit spline `e-30`), `E-20` with `POLES`, and `E-25` with `point e-26 (0,0)`, `point e-27 (10,10)` and `point e-28 (20,0)`, plus one `c-9`, fails with `WrongEntityKind` as listed: `smooth [e-1, e-2]`: entity e-2, found Line, expected "an elliptical arc, parabola, hyperbola, conic or spline"; `smooth [e-9, e-12]`: entity e-12, found Arc, the same; `smooth [e-5, e-20]`: entity e-5, found Circle, expected "a curve with ends"; `smooth [e-20, e-25]`: entity e-25, found Bspline, expected "a curve with ends" (a periodic spline); `smooth [e-1, e-30]`: entity e-30, found FitSpline, expected "a curve with ends, not a spline through points"; `arc_length e-5 = 5`: entity e-5, found Circle, expected "an arc"; `circle_distance e-7 to e-1 = 1`: entity e-1, found Line, expected "a circle or arc"; `symmetric_curves [e-1, e-5] about e-2`: entity e-5, found Circle, expected "a line"; `symmetric_curves [e-9, e-5] about e-2`: entity e-5, found Circle, expected "an arc"; `symmetric_curves [e-5, e-11] about e-9`: entity e-9, found Arc, expected "a line"; `arc_midpoint e-7 of e-5`: entity e-5, found Circle, expected "an arc".
415. Rules (3.22.1). The sketch of test 413 plus one `c-9` fails as listed: `smooth [e-20, e-20]` with `E-20` and `POLES` added: `SameEntity { entity: e-20 }`; `circle_distance [e-5, e-5] = 1`: `SameEntity { entity: e-5 }`; `circle_distance e-9.start to e-9 = 1`: `PointOnOwnEntity { point: e-9.start, entity: e-9 }`; `symmetric_curves [e-1, e-3] about e-1`: `SameEntity { entity: e-1 }`; `arc_midpoint e-9.center of e-9`: `PointOnOwnEntity { point: e-9.center, entity: e-9 }`. `JOIN` without `c-2` fails with `NoJunction { constraint: c-6 }`; `JOIN` with `c-2` written `coincident [e-1.end, e-21]` (the first pole entity in place of `e-20.start`) validates; `JOIN` with `c-2` written `coincident [e-1.start, e-20.end]` validates too, with the junction at the arc's start.
416. Reserved references (3.16, 3.22.1). The sketch of test 413 plus one `c-9` fails with `ReservedMisuse { constraint: c-9, reference }` as listed: `smooth [x_axis, e-20]` with `E-20` and `POLES` added: `x_axis`; `arc_length y_axis = 5`: `y_axis`; `circle_distance [e-5, x_axis] = 1`: `x_axis`; `symmetric_curves [x_axis, e-1] about y_axis`: `x_axis`; `symmetric_curves [e-1, e-3] about origin`: `origin`; `arc_midpoint e-7 of origin`: `origin`.
417. Values (3.22.2). With `arc e-9 c(0,0) r5 from 0 to 1`, `point e-7 (10,0)` and `circle e-5 c(0,0) r5`: `c-1 arc_length e-9` with value 0 fails with `ValueNotPositive { constraint: c-1, type_name: "arc_length", value: 0, points: false }`, which renders `Arc length 0 mm must be greater than 0.`; `c-1 circle_distance e-7 to e-5` with value -1 fails with `ValueNegative { constraint: c-1, type_name: "circle_distance", value: -1 }`, which renders `Circle distance -1 mm must be 0 or more.`, and with value 0 it solves e-7 to (5, 0); `c-1 circle_distance [e-9, e-5]` with value `f64::NAN` fails with `NonFiniteValue`.
418. Smooth at a junction (3.22.3). `solve(JOIN)` has `failed` false, `dof` 0 and status `fully_constrained`, puts `e-23` at (-5, 20) and leaves `e-22` at (10, 10), each within 1e-9, and returns `e-1`, `e-21` and `e-24` unchanged (bitwise). The test computes the spline's curvature at its start from its four poles as `(2 / 3) * abs(cross(Q1 - Q0, Q2 - Q1)) / norm(Q1 - Q0)^3`. It is 0.1, the arc's, within 1e-9.
419. A smooth that repeats a tangent (3.22.3, 3.8). `JOIN` with `c-6 tangent [e-1, e-20]` and `c-7 smooth [e-1, e-20]` in place of `c-6`: `redundant` [c-7], status `redundant`, `failed` false, `dof` 0, and `e-23` at (-5, 20) within 1e-9.
420. Smooth on the far ends (3.22.3). `JOIN` with the spline's poles listed the other way round (`"poles": ["e-24", "e-23", "e-22", "e-21"]`) and `c-2 coincident [e-1.end, e-20.end]` solves as test 418: `e-23` at (-5, 20) within 1e-9, `dof` 0.
421. Arc length (3.22.3). `arc e-1 c(0,0) r10 from 0 to 1`, `c-1 fix e-1.center`, `c-2 fix e-1.start` and `c-3 arc_length e-1 = 25` give `start_angle` 0, `end_angle` 2.5 and radius 10, each within 1e-12; `dof` 0; `measured[c-3]` is 25 within 1e-9.
422. Arc lengths no arc of the radius has (3.22.3, 3.7.5). The sketch of test 421 with `c-3 arc_length e-1 = 70`: `failed` true, the entities unchanged (bitwise), `issues()` exactly `[NotConverged]` (no sweep within pi of 1 reaches 7). The same sketch with `arc e-1 c(0,0) r10 from 0 to 5`: `failed` true, the entities unchanged, `issues()` exactly `[NotConverged]`: the rows converge at a sweep of 7, outside `(0, 2 * pi)`.
423. A point at a distance from a circle (3.22.3). `circle e-1 c(0,0) r5`, `point e-2 (8,6)`, `c-1 fix e-1` and `c-2 circle_distance e-2 to e-1 = 2` give e-2 (5.6, 4.2) and `dof` 1. With `point e-2 (1.2,1.6)`, inside the circle, and the value 1, e-2 goes to (2.4, 3.2): the point stays inside.
424. Two circles at a distance (3.22.3). `circle e-1 c(0,0) r5`, `circle e-2 c(20,0) r3`, `c-1 fix e-1`, `c-2 fix e-2.center` and `c-3 circle_distance [e-1, e-2] = 10` give e-2 radius 5, `dof` 0. With `circle e-1 c(0,0) r10`, `circle e-2 c(2,0) r3` (nested at the warm start) and the value 4, e-2 gets radius 4.
425. Symmetric lines and their pairing (3.22.3). `line e-1 (-10,0)->(-2,8)`, `line e-2 (11,1)->(3,9)`, `c-1 fix e-1` and `c-2 symmetric_curves [e-1, e-2] about y_axis` give e-2 (10,0)->(2,8) and `dof` 0. With `line e-2 (3,9)->(11,1)` drawn the other way round, they give e-2 (2,8)->(10,0): the crossed pairing.
426. Symmetric circles and arcs (3.22.3). `circle e-1 c(-5,3) r2`, `circle e-2 c(6,2) r3`, `c-1 fix e-1` and `c-2 symmetric_curves [e-1, e-2] about y_axis` give e-2 c(5, 3) r2 and `dof` 0. `arc e-1 c(-5,0) r2 from 0 to pi/2`, `arc e-2 c(6,1) r2.5 from 1.4 to 3`, `c-1 fix e-1` and the same `c-2` give e-2 c(5, 0) r2 from pi/2 to pi (angles within 1e-12) and `dof` 0.
427. Arc midpoint at three sweeps (3.22.3). With `point e-2 (5,9)`, `c-1 fix e-1` and `c-2 arc_midpoint e-2 of e-1`: `arc e-1 c(0,0) r10 from 0 to pi/2` gives e-2 (`5 * sqrt(2)`, `5 * sqrt(2)`); `from 0 to 3*pi/2` gives (`-5 * sqrt(2)`, `5 * sqrt(2)`); `from 0 to pi` gives (0, 10); each with `dof` 0.
428. Measured values (3.22.5). Reference dimensions measure: `arc_length` of `arc e-1 c(0,0) r5 from 0 to pi/2`, `2.5 * pi`; `circle_distance` from `point e-2 (10,0)` to `circle e-3 c(0,0) r5`, 5; `circle_distance` between `circle e-3` and `circle e-4 c(20,0) r3`, 12; between `circle e-3` and `circle e-5 c(6,0) r5`, which cross, 0; between `circle e-6 c(0,0) r10` and `circle e-7 c(2,0) r3`, 5. Each within 1e-12.
429. Item 15 on the mirrored drawing (3.17, 3.22.6). `mirrored()` of `JOIN` has `arc e-1 c(0,0) r10 from 0 to pi/2` (its angles within 1e-12), the poles at (10,0), (10,-10), (0,-20) and (-10,-20), `c-2 coincident [e-1.start, e-20.start]` and every other constraint unchanged; solving it puts `e-23` at (-5, -20) within 1e-9 with `dof` 0. Solving `mirrored()` of each sketch of tests 421, 423 (first case), 424 (first case), 425 (both cases), 426 (both cases) and 427 (all three) gives the mirror of the original's result: every coordinate within 1e-9 with `v` negated, and the same `failed`, `dof` and status.
430. A drag at a distance (3.9, 3.22.3). `circle e-1 c(0,0) r5`, `point e-2 (7,0)`, `c-1 fix e-1` and `c-2 circle_distance e-2 to e-1 = 2`; `begin_drag(Point e-2)` and `update([0, 20])` give e-2 (0, 7) within 1e-9 and `failed` false.
431. Titles and words (3.22.7, 4). With `values` those of each test: on `JOIN`, `title(c-6)` is `Smooth between the arc from (0, -10) to (10, 0) around (0, 0) and the spline from (10, 0) to (-10, 20)`; on test 421, `title(c-3)` is `Arc length 25 mm`; on test 423, `title(c-2)` is `Circle distance 2 mm`; on test 426's circles, `title(c-2)` is `Symmetric curves between the circle at (-5, 3) with radius 2 mm, the circle at (6, 2) with radius 3 mm and the y axis`; on test 427's first case, `title(c-2)` is `Arc midpoint between the point at (5, 9) and the arc from (10, 0) to (0, 10) around (0, 0)`.
432. Messages of the new errors (4.1). Test 415's `NoJunction` renders `Smooth between the arc from (0, -10) to (10, 0) around (0, 0) and the spline from (10, 0) to (-10, 20) needs the two curves to meet at an end of each. Make an end of one coincident with an end of the other, or delete the constraint.`, with `fixes` `[DeleteConstraint { c-6 }]` and the detail `no_junction constraint=c-6`. Test 417's `ValueNegative` has the detail `value_negative constraint=c-1 type_name="circle_distance" value=-1`, and test 42's `value_negative constraint=c-1 type_name="distance" value=-1`. Every message of tests 413 to 432 passes the message lint of test 247 and names no id.
433. Fixes on whole entities, the angle to an axis and the distance between lines (3.22.8). `point e-1 (0,0)`, `line e-2 (5,5)->(10,5)` and `circle e-3 c(20,0) r3` with `c-1 fix e-1`, `c-2 fix e-2` and `c-3 fix e-3`, one `fix` with a bare id on each, solve with `dof` 0, status `fully_constrained` and every entity unchanged (bitwise); with `c-2` deleted, `dof` is 4. `line e-1 (0,0)->(10,0)`, `c-1 fix e-1.start`, `c-2 angle [x_axis, e-1] = 30 deg` and `c-3 distance e-1 = 10` put `e-1.end` at `(5 * sqrt(3), 5)` with `dof` 0, as python-api.md test 83 has it. `line e-1 (0,0)->(40,0)`, `line e-2 (0,10)->(40,12)`, `c-1 fix e-1`, `c-2 parallel [e-1, e-2]` and `c-3 distance e-2.start to e-1 = 15`, the record the dimension tool writes for the two lines picked `e-2` first, put both ends of `e-2` at `v` 15 within 1e-9, with `dof` 2 (its length and its place along `e-1`).
434. Properties of the remaining constraints (6.13). The function `remaining_constraints_case` of the curve generator `tests/common/curve_generator.rs` (section 6.13, ADR 0077 decision 5), a function of its own beside `parabola_hyperbola_conic_case`, leaves `tests/common/generator.rs`, the draws of the curve generator's other functions and every seed they pin as they are. It uses `tests/common/random.rs` with the seed rule of section 6.13. It builds 2 to 8 entities, each placed so its relations to earlier entities hold by construction, then adds the constraints that state them: a line, circle or arc as the M1 generator draws them; an arc whose length is dimensioned (`arc_length`, its measured value); a point at a measured distance from an earlier circle or arc (`circle_distance`, at least 0.5 from it); a circle at a measured distance from an earlier circle (`circle_distance`, apart or nested, at least 0.5); a line, circle or arc mirrored about an earlier line (`symmetric_curves`, the lines with a random pairing); a point at an earlier arc's midpoint (`arc_midpoint`, of an arc whose sweep is in [0.3, 2 pi - 0.3]); and a `bspline` of 4 construction poles, its first pole at an earlier arc's end, its second on that arc's tangent there, and its third placed so the curvatures match (`coincident` and `smooth`). The warm start adds noise as section 6.13's generator does. For 256 cases in CI (4096 in the nightly job): tests 189 (the rows of section 3.22.3 re-implemented in the test), 190, 191 and 192 hold.
435. Satisfied input comes back as it is (3.7.2, 3.22.3). For each sketch of tests 418, 421, 423 to 427 and 430, solving its solved entities again returns them bitwise.
436. A junction with no finite curvature (3.22.3, 3.7.5). `line e-1 (-10,2)->(0,0)`, `{"id": "e-50", "type": "fixed_spline", "degree": 3, "poles": [[0, 0], [0, 0], [10, 0], [20, 10]], "knots": [0, 0, 0, 0, 1, 1, 1, 1]}` (its first two poles at one place: `D1` is zero at its start), `c-1 coincident [e-1.end, e-50.start]` and `c-2 smooth [e-1, e-50]`. The tangent row turns `e-1` along +u, and the curvature row is zero at every point: `D2 = (60, 0)` lies along `q = unit(D1) = (1, 0)`, and a line's curvature vector is `(0, 0)`. The rows converge, and the component counts as not converged: `failed` true, the entities unchanged (bitwise), `redundant` [c-2] (its curvature row is a zero row, section 3.8), and `issues()` exactly `[Redundant { constraint: c-2, type_name: "smooth", dimension: false }, NotConverged]`.
437. Smooth on an elliptical arc (3.22.3). `{"id": "e-11", "type": "elliptical_arc", "center": [0, 0], "major": [20, 0], "minor_radius": 10, "start_angle": 0, "end_angle": 0.7853981633974483}`, whose end (10 * sqrt(2), 5 * sqrt(2)) lies at the eccentric angle pi/4 and has neither local coordinate 0; `point e-21 (14,7)`, `point e-22 (4,12)`, `point e-23 (0,5)` and `point e-24 (-20,5)`, all construction, with `E-20`; `c-1 fix e-11`, `c-2 coincident [e-11.end, e-20.start]`, `c-3 horizontal_distance [e-21, e-22] = -10`, `c-4 fix e-24`, `c-5 horizontal [e-24, e-23]` and `c-6 smooth [e-11, e-20]`. `solve` has `failed` false, `dof` 0 and status `fully_constrained`. It puts `e-21` at the arc's end, `e-22` at (10 * sqrt(2) - 10, 5 * sqrt(2) + 5) and `e-23` at (5 * sqrt(2) - 10, 5), each within 1e-9, and returns `e-11` and `e-24` unchanged (bitwise). The spline's curvature at its start, computed from its poles as in test 418, is the ellipse's at the eccentric angle `t = pi/4`, `a * b / (a^2 * sin(t)^2 + b^2 * cos(t)^2)^1.5 = 200 / 250^1.5`, within 1e-9.
438. Smooth on a parabola, a hyperbola and a conic (3.22.3). Each case is a curve `K` with `c-1 fix K`, `point e-21`, `point e-22`, `point e-23` and `point e-24` at the places listed, all construction, with `E-20`, then `c-2 coincident` of `K`'s end named and `e-20.start`, a `c-3` that places `e-22`, `c-4 fix e-24`, a `c-5` on `e-23` and `c-6 smooth [K, e-20]`. Each `solve` has `failed` false, `dof` 0 and status `fully_constrained`, returns `K` and `e-24` unchanged (bitwise), and gives the spline a curvature at its start, computed from its poles as in test 418, equal to `K`'s at the junction within 1e-9. Points are within 1e-9. A cut of parabolas, hyperbolas and rho conics moves this test (section 6.26).
    - `E-12`, at its start (10, 5), where `x(p)` is -10: `e-21 (10,5)`, `e-22 (15,10)`, `e-23 (20,15)` and `e-24 (20,25)`; `c-2 coincident [e-12.start, e-20.start]`, `c-3 horizontal_distance [e-21, e-22] = 5` and `c-5 vertical [e-24, e-23]`. `e-22` stays at (15, 10), `e-23` goes to (20, 18.75), and the curvature is `1 / (20 * sqrt(2))`, that of `y = x^2 / 20` at `x = 10`.
    - `E-13`, at its end (10 * cosh(1), 5 * sinh(1)): `e-21 (15.430806348152437,5.8760059682190064)`, `e-22 (20,9)`, `e-23 (30,10)` and `e-24 (30,20)`; `c-2 coincident [e-13.end, e-20.start]`, `c-3 horizontal_distance [e-21, e-22] = 5` and `c-5 vertical [e-24, e-23]`. `e-22` goes to (10 * cosh(1) + 5, 5 * sinh(1) + 2.5 / tanh(1)) = (20.430806348152437, 9.158594181967334), `e-23` to (30, 14.285718903894653), and the curvature is `a * b / (a^2 * sinh(1)^2 + b^2 * cosh(1)^2)^1.5` with `a` 10 and `b` 5, 0.017995622095653.
    - `{"id": "e-14", "type": "conic", "start": [30, 10], "control": [0, 10], "end": [0, 0], "rho": 0.75}` (`k` is 3), at its end (0, 0): `e-21 (0,0)`, `e-22 (0,-10)`, `e-23 (5,-20)` and `e-24 (10,-20)`; `c-2 coincident [e-14.end, e-20.start]`, `c-3 vertical_distance [e-21, e-22] = -10` and `c-5 horizontal [e-24, e-23]`. `e-23` goes to (2.5, -20), and the curvature is 1/60, the rational quadratic's at its end, `abs(cross(P1 - P2, P0 - P1)) / (2 * k^2 * norm(P1 - P2)^3)`.

450. Records of the cut group (2.5, 3.3). The examples `c-37` to `c-39` of section 2.5 deserialize, and `serde_json::to_string` of each equals the example with every space after `:` and `,` removed; `c-38`'s `knot` re-serializes as `0.0` (`{"id":"c-38","type":"knot_point","point":"e-7","curve":"e-20","knot":0.0}`). In the schema of test 15, the `type` constants hold `refraction`, `knot_point` and `weight`, and the property `knot` of `knot_point` has type `number`.
451. Shapes it refuses (3.3). Each fails to deserialize as `SketchConstraint`: `{"id": "c-1", "type": "knot_point", "point": "e-7", "curve": "e-20"}` (no `knot`); `{"id": "c-1", "type": "knot_point", "point": "e-7", "curve": "e-20", "knot": "1"}` (a string); `{"id": "c-1", "type": "weight", "point": "e-22", "curve": "e-20", "expr": "2"}` (`point` in place of `pole`); `{"id": "c-1", "type": "refraction", "points": ["e-1.end"], "curve": "x_axis", "expr": "1.5"}`.
452. Accessors (2.5). `value_kind()` is `Scalar` for `refraction` and `weight` and `None` for `knot_point`; `driving_dimensions()` of a sketch with `c-1 refraction [e-1.end, e-2.start] at x_axis = 1.5` and `c-2 weight e-22 of e-20 = 2` returns `[(c-1, "1.5", Scalar), (c-2, "2", Scalar)]`. `referenced_entities()` of the first is `[e-1, e-2]` (the axis is left out), of the second `[e-22, e-20]`, and of `knot_point e-7 on e-20 at 0` `[e-7, e-20]`.
453. What the catalog takes and refuses (3.22.1). A sketch of `line e-1 (-10,10)->(0,0)`, `line e-2 (0,0)->(5,-10)`, `circle e-5 c(0,-20) r20`, `point e-7 (1,1)`, `E-20` with `POLES`, `E-25` with `point e-26 (0,0)`, `point e-27 (10,10)` and `point e-28 (20,0)`, `FIT4` and `{"id": "e-50", "type": "fixed_spline", "degree": 1, "poles": [[0, 0], [10, 0]], "knots": [0, 0, 1, 1]}`, plus one `c-9`, validates with: `refraction [e-1.end, e-2.start] at x_axis = 1.5`; `refraction [e-1.end, e-2.start] at e-5 = 1.5`; `knot_point e-7 on e-20 at 1`; `knot_point e-7 on e-25 at 2`; `knot_point origin on e-50 at 0`; `weight e-27 of e-25 = 2`. It fails with `WrongEntityKind` as listed: `refraction [e-7, e-2.start] at x_axis = 1.5`: entity e-7, found Point, expected "the start or end of a line"; `refraction [e-5.center, e-2.start] at x_axis = 1.5`: entity e-5, found Circle, the same; `refraction [e-1.end, e-2.start] at e-20 = 1.5`: entity e-20, found Bspline, expected "a line, circle or arc"; `knot_point e-7 on e-30 at 0`: entity e-30, found FitSpline, expected "a spline by control points"; `weight e-1 of e-20 = 2`: entity e-1, found Line, expected "a point"; `weight e-7 of e-50 = 2`: entity e-50, found FixedSpline, expected "a spline whose control points are points of this sketch".
454. Rules of the cut group (3.22.1). The sketch of test 453 plus one `c-9` fails as listed: `refraction [e-1.end, e-1.start] at x_axis = 1.5`: `SameEntity { entity: e-1 }`; `refraction [e-1.end, e-2.start] at e-1 = 1.5`: `PointOnOwnEntity { point: e-1.end, entity: e-1 }`; `knot_point e-7 on e-20 at 0.5`: `UnknownKnot { constraint: c-9, curve: e-20, knot: 0.5 }`; `knot_point e-20.start on e-20 at 0`: `PointOnOwnEntity { point: e-20.start, entity: e-20 }`; `weight e-7 of e-20 = 2`: `NotAPole { constraint: c-9, pole: e-7, curve: e-20 }`; `refraction [origin, e-2.start] at x_axis = 1.5`: `ReservedMisuse { reference: "origin" }`; `weight x_axis of e-20 = 2`: `ReservedMisuse { reference: "x_axis" }`; `knot_point e-7 on y_axis at 0`: `ReservedMisuse { reference: "y_axis" }`.
455. Values of the cut group (3.22.2). With the sketch of test 453: `c-9 refraction [e-1.end, e-2.start] at x_axis` with value 0 fails with `ValueNotPositive { type_name: "refraction", value: 0, points: false }`, which renders `Refraction 0 must be greater than 0.`; `c-9 weight e-27 of e-25` with value -1 fails with `ValueNotPositive { type_name: "weight", value: -1, points: false }`, rendered `Weight -1 must be greater than 0.`, and with value `1e-310` it fails with `ValueNotPositive { value: 1e-310 }`.
456. Refraction at a line (3.22.3). `line e-1 (-10,10)->(0,0)`, `line e-2 (0,0)->(4,-10)`, `c-1 fix e-1`, `c-2 coincident [e-1.end, e-2.start]`, `c-3 vertical_distance [origin, e-2.end] = -10` and `c-4 refraction [e-1.end, e-2.start] at x_axis = 1.5` put `e-2.end` at (5.3452248382484875, -10) within 1e-9, with `dof` 0: `sin(pi / 4) = 1.5 * sin(theta2)` for the outgoing ray's angle `theta2` from the normal. `measured[c-4]` is 1.5 within 1e-9.
457. Refraction at a circle (3.22.3). `circle e-5 c(0,-20) r20`, `line e-1 (-10,10)->(0,0)`, `line e-2 (0,0)->(4,-10)`, `c-1 fix e-5`, `c-2 fix e-1`, `c-3 coincident [e-1.end, e-2.start]`, `c-4 vertical_distance [origin, e-2.end] = -10` and `c-5 refraction [e-1.end, e-2.start] at e-5 = 1.5` put `e-2.end` at (5.3452248382484875, -10) within 1e-9: at (0, 0) the circle's tangent is the x axis, as in test 456.
458. No ray leaves (3.22.3, 3.8). Test 456's sketch with `c-4`'s value 0.5: `failed` true, the entities unchanged (bitwise), `issues()` exactly `[NotConverged]` (`sin(theta2)` would be `sqrt(2)`).
459. A point at a knot (3.22.3). `SIX`, `point e-7 (15,5)` and `c-7 knot_point e-7 on e-40 at 1` put e-7 at (115/6, 25/3) within 1e-9, `dof` 0. With `at 2`, at (185/6, 35/3); with `at 0`, at (0, 0); with `at 3`, at (50, 20).
460. A weight moves the curve (3.22.3, 3.22.4). `SIX`, `point e-7 (15,5)`, `c-7 knot_point e-7 on e-40 at 1` and `c-8 weight e-43 of e-40 = 3` put e-7 at (255/13, 50/13) within 1e-9, return `e-40` with `weights` `[1, 1, 3, 1, 1, 1]` (the 3 bitwise, by section 3.7.3's freeze) and its `degree`, `poles` and `knots` unchanged, and have `dof` 0 and every entity state `fully_constrained`. Its display polyline (section 3.20.9) passes through (255/13, 50/13) within `DISPLAY_TOLERANCE`.
461. Weights in the degrees of freedom (3.22.4, 3.8). `POLES` with its poles unconstrained has `dof` 8; with `c-1 weight e-22 of e-20 = 2` added, `dof` 8 still, and `e-20` comes back with `weights` `[1, 2, 1, 1]` and its poles unchanged (bitwise). With a second `c-2 weight e-22 of e-20 = 2`: `redundant` [c-2]; with `c-2`'s value 3 instead: `conflicting` [c-1, c-2] and `failed` true. `c-1 weight e-22 of e-20 ref` (with `expr` `"7"`) adds no row: `dof` 8, `e-20` unchanged (bitwise), `measured[c-1]` 1. On `E-25` with its poles, a reference `weight e-27 of e-25` measures 2.
462. A fix keeps its weights free (3.22.4). `POLES`, `c-1 fix e-20` and `c-2 weight e-23 of e-20 = 0.5` give `dof` 0, the poles unchanged (bitwise) and `weights` `[1, 1, 0.5, 1]`.
463. Refraction, knots and weights on the mirrored drawing (3.22.6). `mirrored()` of test 456's sketch keeps `c-4` as it is, and solving it puts `e-2.end` at (5.3452248382484875, 10) within 1e-9 with `dof` 0. `mirrored()` of test 460's sketch keeps `c-7` and `c-8`, and solving it puts e-7 at (255/13, -50/13) within 1e-9 with the same `weights`.
464. Titles and messages of the cut group (3.22.7, 4.1). On test 456, `title(c-4)` is `Refraction 1.5`; on test 460, `title(c-8)` is `Weight 3` and `title(c-7)` is `Knot point between the point at (15, 5) and the spline from (0, 0) to (50, 20)`. Test 454's `UnknownKnot` renders `Knot point between the point at (1, 1) and the spline from (0, 0) to (40, 0) uses a knot that the spline from (0, 0) to (40, 0) does not have. Delete the constraint and place the point at a knot again.`, with `fixes` `[DeleteConstraint { c-9 }]` and the detail `unknown_knot constraint=c-9 curve=e-20 knot=0.5`; its `NotAPole`, with `values` `{c-9: 2}`, renders `Weight 2 uses the point at (1, 1), which is not a control point of the spline from (0, 0) to (40, 0). Pick one of its control points.`, with the detail `not_a_pole constraint=c-9 pole=e-7 curve=e-20`. Every message of tests 450 to 464 passes the message lint of test 247 and names no id.
465. Measured refraction without a ratio (3.22.5). Test 456's sketch with `c-4` a reference dimension and `line e-2 (0,0)->(0,-10)` (the outgoing ray along the normal) measures `c-4` as 0.
466. Properties of the cut group (6.13). The function `refraction_knot_weight_case` of `tests/common/curve_generator.rs`, a function of its own with the seed rule of test 434, draws the cases of `remaining_constraints_case` and, besides: two lines meeting on an earlier line or circle with the angle of the second set by a random ratio in [0.5, 2] that has a solution (`coincident`, `point_on_object` and `refraction`, its measured value); a `bspline` of 5 to 7 construction poles with the clamped uniform knots of section 3.21.1 and a point at one of its knot values (`knot_point`); and a driving `weight` on one of its poles, in [0.5, 3]. The known solution's `bspline` stores that weight in its `weights` (1 for every other pole), and the warm start adds no noise to `weights`. For 256 cases in CI (4096 in the nightly job): tests 189, 190, 191 and 192 hold, with the rows of section 3.22.3. A cut of the group removes this function and test 466, and `remaining_constraints_case` draws the same cases as before.
467. Satisfied input comes back as it is (3.7.2). For each sketch of tests 456, 457, 459 (every knot), 460 and 462, solving its solved entities again returns them bitwise.

## Open issues

1. Technical design example superseded. Section 6 of the technical design shows `"plane": "origin/XY"`, a `rect` entity, a constraint `"on": ["e-1.width"]` and `"profile": "f-sk1/region:0"`. This spec uses a tagged plane object (`{"kind": "origin", "plane": "XY"}`), no rectangle entity (rectangles are four lines plus constraints), explicit reference fields per constraint type, and `RegionRef` instead of a region index (an index would break the no-index invariant). The example should be updated.
2. Unknown nested fields. This spec rejects unknown fields inside plane, entity and constraint records (silently dropping them on save would lose data). The registry rule that sets aside unknown keys applies only at the params root. Serde's `deny_unknown_fields` does not work with `flatten`, so these types need hand-written `Deserialize` impls.
3. Requirements on `partsmith-model`: `Id` with `Ord` comparing the id strings bytewise (model.md derives it on the string, which satisfies this), `Display`, `FromStr`, a validating `Deserialize` and `JsonSchema`; `Expr` serialized as a plain string with `JsonSchema`; `LINEAR_TOLERANCE = 1e-6`. Document-wide uniqueness of ids nested in sketch params is the model's check; this crate checks uniqueness within one sketch.
4. Solved geometry write-back. Recompute is pure, so when an upstream parameter changes a sketch dimension, the stored coordinates stay as they were and every rebuild solves from them. That is deterministic and path independent, but the file keeps stale coordinates and a large parameter jump starts far from the answer. Recommended for the engine spec: parameter edits do not rewrite sketches (they stay one-line diffs), and a sketch's solved geometry is written back only when an edit to that sketch is committed.
5. Cross-target bitwise determinism. This spec requires bitwise determinism within a build and 1e-9 agreement across targets. Bitwise agreement between native and WebAssembly would need a portable math library (for example the `libm` crate) for `sin`, `cos` and `atan2`; decide whether corpus baselines need it. Measured on 2026-10-27 (section 3.12): the chain solve and the grid profile are bitwise equal on both targets, the 100 chain drag frames within 2e-13, and the only larger difference is an arc returned as given on one target and rebuilt on the other, whose angles then differ by 2π. Judging "none of whose parameters changed" in section 3.7.6 with a tolerance instead of bitwise, or a portable math library, would remove it; neither is needed while arcs are compared modulo 2π (section 3.12, engine.md test 154).
6. Substitution scope. ADR 0004 names coincident points and horizontal and vertical pairs; this spec also substitutes `concentric` (coincident centers), freezes `fix` parameters, and freezes coordinates made coincident with the reserved `origin` (section 3.16). Worth a line in the ADR log.
7. Touch-point tangents. Writing tangency as a direction condition at a known touch point (section 3.6.4) is required for correct redundancy reports on slots and fillets (a prototype of the plain center-distance form reported all 100 tangents of the chain benchmark as redundant and 125 DOF instead of 25). It adds to ADR 0004's design without changing a contract; worth recording.
8. Conflict test. ADR 0004 calls a dependent row conflicting when its residual is nonzero. This spec tests the inconsistency of the dependency (`delta`, section 3.8) instead, which is the same at a converged point and avoids misreporting rows that merely share a least-squares residual.
9. Fix semantics. `fix` stores no coordinates and freezes the stored geometry, as in Fusion (FreeCAD stores values). Moving a fixed entity therefore means editing its coordinates directly; the engine and UI specs need such an edit, since dragging cannot move it.
10. Drag lag. With `DRAG_WEIGHT = 100`, a dragged point that other geometry can follow lands about `d / 10^4` from the cursor (0.001 mm for a 10 mm move). Each frame starts again from the cursor, so the lag does not accumulate. Frames solved by step 5 of section 3.9 (a cursor past reach) lag more. Their lag depends on the previous frame (open issue 22). The UI may draw the dragged point at the cursor during a drag.
11. Protocol JSON of results. `SolveResult`, `Profile` and their parts always serialize every field (no omission of empty lists), except an open-end finding's `connect`, which is omitted when absent like other optional fields. The protocol spec should confirm. Per-point constraint states (for coloring endpoints) are not in M1; only per-entity states are.
12. Full-circle arcs. An arc whose sweep is 0 (for example from 0 to 2 pi) is zero-length, not a full circle; the UI must create full circles as `circle` entities.
13. Where `HintFrame` lives. The study puts `fallback_frame` in features/sketch.md section 2, but `SketchPlane` is this crate's type, so `HintFrame` is defined here (section 2.2) and `partsmith-features` uses `partsmith_sketch::HintFrame` for `face_placement` and its helpers (features.md section 3.6).
14. Message texts that differ from the study (section 7.4) to follow the error guidelines: `InvalidPointRef` no longer quotes the text, which holds an id (the detail keeps it); `ReservedId` has its own message, because "two items with the same id" is not true of a reserved name; `NegativeRadius` does not repeat the radius that the circle's words already state; `WrongEntityKind` drops "which is a circle", which the entity's words already say; `InvalidPointRole` explains the roles of the entity's own kind, including a point; `MissingValue` and `NonFiniteValue` name the dimension by its title, so the user can tell which one; `ZeroLength` names circles and arcs by their kind.
15. The same entity in other specs' words. The engine's cause lines (engine.md section 3.21) and features' element descriptions (features.md section 3.12) describe a circle as `the circle at (u, v)` and an arc without its center, while section 4 adds the radius and the center. `MessageContext::entity` could give all of them one wording.
16. Titles name entities, not points. A `fix` of a line's start reads `Fix on the line from (0, 0) to (80, 0)`, and a `coincident` names both lines rather than the two ends that meet. Naming the points (`Fix on the start of the line ...`) would be more precise and longer; titles follow the study's rule until users say otherwise.
17. Regions that share a line. Every region that keeps a stored outer entry on the same side seeds step 2 of section 3.14, so in a sketch where one line bounds several regions on the same side (a grid, or a rectangle divided into compartments), a reference whose key changed (a split, a corner chamfer line) is `Ambiguous` among its own pieces and the neighbors that share its lines, joined to each other through lines new to the reference (test 253). The smallest case: `RECT` divided by `line e-5 (40,0)->(40,50)`, with a corner chamfer line drawn in the left half, makes the reference to the left half `Ambiguous` between the two halves. A common case needs no second shape: a line bitten inward by an arc or circle (a notch) bounds both the bitten region and the piece the bite cuts off on the same side, so a reference to the bitten region is `Ambiguous` between the two after any edit that changes its key. For example, Keep these regions after corpus R04 stores the region `e-1,e-2,e-3,e-4,~e-5` (outline `e-1,e-2,e-3,~e-5,e-3,e-4`); corpus R01's 5 mm corner chamfer line then gives the regions `e-1,e-2,e-3,e-4,~e-5,e-6`, `e-3,e-5` and `~e-3,e-5`, and `Ambiguous { candidates: [[0], [1]] }`, because the lower half disc keeps `e-3` on the same side and the circle it shares with the region is stored, not added. A test in `tests/boundary_matching.rs` pins this result until the decision. This follows ADR 0022 (several components are `Ambiguous`, so a second rectangle on an extended line is never added silently, test 231). A rule that prefers the component holding the stored corners would resolve such edits, but it would also resolve test 231, so it needs a new decision. Leaving out of the seeds every region whose outer loop has an entity of the stored outer loop with the flag flipped (it lies on the other side of that entity) would resolve the notch and the divided rectangle and keep every other result of this crate's tests, test 231 included, but not a grid whose lines run past several cells (test 253 stays `Ambiguous`). The owner signed ADR 0022 off as built on 2026-11-04, with this behavior.
18. Filling with several regions. The study's step 2 (S3) fills a hole with the one region whose outer loop runs along all of it, which the first text of section 3.14 tested by entries (the hole's entries with every flag flipped). Shapes that cross inside a region, such as two overlapping circles, leave no such region, and the entries test picked the lens, whose entries are those of the hole, while the two lunes that run along the hole stayed out, so the region lost two lune-shaped pieces. Section 3.14 now fills a hole with every region drawn inside it, found through the hole's edges and the pieces of added entities the regions share, which keeps ADR 0022's "regions drawn entirely inside a hole of new entities fill it" and gives the same result as before for a single region.
19. One succession per removed entity. The first text of section 3.14 recorded a replacement per pair of survivors, so a removed line that another curve interrupted (outline `e-1,e-2,e-3,~e-5,e-3,e-4`) and whose two pieces new lines replaced got two successions, `e-3 -> [e-8]` and `e-3 -> [e-9]`, while naming keeps one list per key (naming.md section 3.3 step 6), so one replacement was dropped and a reference to the other piece could follow to the wrong face. Section 3.14 now merges them into `e-3 -> [e-8, e-9]`, and the anchors of the piece pick the face that carries its place (naming.md section 3.9, step 2). The stricter alternative, no replacement when `m` occurs more than once in `O`, would report such a reference lost instead.
20. A redrawn hole. Holes of the stored key stay holes only while their entities are in the sketch. When the user deletes a stored hole and draws it again, for example `PLATE` with `e-5` deleted and `circle e-9 (40,25) r5` drawn in its place (or a 20 x 10 rectangle instead), every entity of the new hole is added, so step 2 of section 3.14 fills it with the disc, and the reference to the plate matches `Resolved { indices: [0, 1], method: Coverage }`: the extrude loses its hole with only the `region_split` notice (features.md open issue 10, features/extrude.md test 31). A test in `tests/boundary_matching.rs` pins this result until the decision. A possible rule: when every entity of a stored hole is gone, a hole of a seed whose entities are all added takes its place and stays a hole; it needs a choice when several stored holes are gone or a guide circle is drawn in the same edit, because the stored key does not say where each hole was. The owner signed ADR 0022 off as built on 2026-11-04, with this behavior.
21. Slides through a constraint that repeats others at the warm start. Every Gauss-Newton step of section 3.7.4 is a minimum-norm correction, but the result of several steps need not be the solution nearest the warm start (the promise of section 3.11). When a row that only repeats others on the solution set is still about 1e-4 outside their span at the warm start, the first step takes it in with either rank tolerance. Its correction moves free geometry along the directions the repeated rows leave free: two of the 97,574 generated cases of section 3.7.4 moved a coordinate 0.12 and 0.16 mm from a warm start within 0.01 mm of the known solution. A review's probe found 4 in 585,484 generated cases that moved 0.128 to 0.258 mm. Of the 975,918 cases that seeds 0 to 999,999 of the generator give, seeds 230290, 259081, 478151, 505952 and 742663 move a coordinate 0.133, 0.128, 0.129, 0.258 and 0.225 mm with the step tolerance, as they did without it (505952 moved 0.256 mm; measured 2026-10-31). No acceptance test checks such a case. Test 256 is the only test of the minimum-norm promise of section 3.11, and tests 189 to 194 check that constraints hold and results repeat, not how far geometry moved. A scan of the 19.5 million cases of seeds 0 to 19,999,999 (2026-10-31) found the largest slide yet, seed 9841460: `c-11`, a distance from `e-7.end` to the midpoint `e-8` that repeats `c-5` and `c-8`, lies 1.4e-5 outside the span at the warm start, above the step tolerance. The first Gauss-Newton step is 742 mm long, and dog-leg takes 371 mm of it after halving its radius. The free line `e-12`, collinear with the horizontal `e-9`, stretches from 32 mm to 492 mm (to 2,591 mm before the step tolerance). That sketch moved by (475.86452147398586, 146.63635321809318) solves 1.007e-6 away from the moved result, and test 192 fails on it. It was the only failure of tests 189, 192 and 194 in the scan that the fold rule of section 6.13 does not discard. The nightly command met a second one in 1,820 runs (2026-10-31), seed 5635218625053008121 with the offset (0, 487.4378466513926): `c-5`, a distance from `e-1.end` to the fixed `e-3` that repeats `c-4` once `e-2.end` mirrors `e-3` about `e-1` (`c-3`), lies 1.4e-5 outside the span at the warm start. The first step slides the free `e-2.start` 5.36 mm along `e-2`, and the moved sketch solves 1.2e-6 away from the moved result, as it does with the solver before ADR 0052. Test 192 can still fail on such a slide, about once in 2,000 to 5,000 nightly runs. Column pivoting in the step (ADR 0052, option (c)) and the exact trust-region step (option (d)) are the ways to remove them. Both change the iteration path of cases that do not slide. The owner accepted the rate for M1 on 2026-11-04 and scheduled option (d) right after M1. A nightly failure of this kind keeps its `cc` line out of the regressions file (delivery.md 2.11). **Status (2026-11-07, spec): resolved by ADR 0058.** The trust region of section 3.7.4 takes the exact step from a first radius that the damped step at Levenberg-Marquardt's first damping sets. On a prototype, the five seeds above end within 0.015 of their known solutions, seed 9841460 within 0.0099 and seed 5635218625053008121 within 0.0038. The moved sketches of those two solve within 7e-14 of the moved results. Over the 1,951,609 cases of seeds 0 to 1,999,999, no coordinate moved more than 0.031 from its warm start. On the solver of a3f4573, seven seeds of 1,000,000 to 1,999,999 slide 0.10 to 4.76 mm as well (test 336). Tests 259 to 261 and 336 pin this: the replayable seeds, a property over the generator and the translated cases. The examples whose results move are re-blessed once by ADR 0058's procedure. Wave 5 runs the scan of seeds 0 to 19,999,999 again, with tests 189, 192, 194 and 260 (M2 plan gate 8), as the ignored test `scan_seeds` of section 6.13. Once the implementation lands, a nightly failure of test 192 commits its `cc` line like any other failure (delivery.md 2.11).
22. Drags past reach. The budgets of section 5.1 are measured with cursors within reach (section 5.2). Past reach, a large component's frames need step 5 of section 3.9, which runs only after the weighted solve has spent its iterations. Dragging `e-24-ar.center` of the chain of section 5.2 to (600, 0), 100 mm past its reach, a frame takes about 0.96 s, as it did when it failed (0.92 to 0.99 s), puts the end near (439.9, 12.6), 160 mm from the cursor, and each further frame moves it only a few mm closer (u 446.8, then 454.4); before step 5, a later frame at (0, 600) took 71 s, with it 0.97 s (measured 2026-10-31 with a prototype of ADR 0052). The second dog-leg pass of section 3.7.4 also runs in such a frame's weighted solve and leaves its time where it was (1.20 s a frame with it, 1.22 s without, measured 2026-10-31). The options left: start a frame with `D = I` when the previous frame needed step 5 (a drag past reach then costs one solve per frame), or stop a weighted solve that creeps before its `MAX_ITERATIONS` (step 5 then starts sooner). **Status (2026-11-07, spec): with the exact step of ADR 0058.** A drag past reach still needs step 5. Its frames are slower. On a prototype, three frames at (600, 0) took 1.47 to 1.63 s each, against 1.28 to 1.40 s with dog-leg on the same machine. The end stayed 163 to 168 mm from the cursor, against 153 to 182 mm with dog-leg. Every frame converged. The options above stand.
23. Solutions next to a fold. Dimensions that leave a solution about 1e-3 mm from a degenerate shape, where their rows become dependent, put a fold between two solutions close to the user's geometry (measured 2026-10-31). In one kind, the step tolerance of section 3.7.4 leaves out a row that lies within `1e-6` of the span at the solution itself (seed 1947428 of the generator, test 258: a line's length and two distances to an arc's end that leave a triangle 9.33e-4 mm high). The second dog-leg pass of section 3.7.4 converges there, as the solve did before the step tolerance. In the other, the warm start lies past the fold or the first step reaches it, and both methods stop on it with either rank tolerance. Seed 2825233946436231350 is such a case: a vertical line `e-1`, an arc `e-3` tangent to it, and between `e-1.start` and `e-3.start` a distance of 13.389074315383418 and a vertical distance of -13.389074284346322, which leave the arc's start 9.1e-4 beside the line. Dog-leg ends where the start touches the line, with the distance 3.1e-8 off and its row dependent there. Levenberg-Marquardt stops 3.3e-9 off. At the fold the Gauss-Newton model is flat along the direction that would leave the fold, while the residuals curve along it. Neither method sees the way out. The generator of section 6.13 discards cases within 0.1 of such a fold. This spec promises no solution across one. For a user, the second kind is a sketch that reports `NotConverged` until its geometry is dragged to the side of the fold the dimensions are meant for, as with any warm start out of reach. A way to cross a fold, for later: a second-order step at a point where the model is flat but the residuals curve. It changes the method of section 3.7.4 (ADR 0052, the fold options). **Status (2026-11-07, spec): with the exact step of ADR 0058.** The exact step minimizes the same Gauss-Newton model, which is flat at a fold along the way out. It gives no way out either. The generator's fold rule stays. Test 258 still needs the second pass: on a prototype, the first pass and Levenberg-Marquardt stop short there, and the second pass converges. The second-order step above is still the way to cross a fold.
24. Chains follow only their key (M2, [ADR 0059](../adr/0059-curve-chains-and-the-region-union-in-the-sketch-crate.md)). A stored chain resolves when every entity of its key is still a connected curve of the sketch (section 3.18.3). A chain whose entity a trim, a split or an extend of M2 item 25 replaces is `Deleted` until that item's ADR, which amends ADR 0022, gives chains their successions. `ChainMatch::Resolved` already carries them, always empty until then. Since item 14, chains hold every curve kind with ends and one closed curve alone (section 3.18, ADR 0079). Only the successions stay open, until item 25.
25. Glyph names in later features (M2, ADR 0066). A feature uses a text entity whole (section 3.20.6). No params field indexes glyphs or characters. The faces an extrude or an emboss makes from text still need names. A fillet of one letter stores one. Item 27's spec and naming.md must name them without the position of a glyph or a character (m2-plan.md gate 4), for example with order-dependent names and anchors as naming.md section 3.9 gives faces without a stable generator.
26. Kinds that change under a link (M2, ADR 0066). A circle edge projects to an ellipse when its face tilts. Section 3.20.7 keeps the stored kind and geometry then. The sketch reports it. Projecting again makes a new entity of the new kind. Constraints on the old one are not moved to it. Item 26's spec may offer a fix that does so.
27. Fit splines in point and tangent rows (M2 item 14, [ADR 0077](../adr/0077-solver-rows-of-conics-and-splines.md)). A `fit_spline` takes no `point_on_object` and no `tangent` in M2 (section 3.4). A hidden parameter on it needs the derivative of the curve through its chord-length knots with respect to every fit point. A later wave can add it with that Jacobian and its tests. Until then a fit spline is placed through its points, and a control-point spline takes points on it and tangents.
28. Item 24 opens on item 14's route (M2, [ADR 0080](../adr/0080-conic-and-spline-tools-reach-the-core-in-wave-2.md)). `apply_recipe`, command 39 and `sketch_operation_failed` land with the conic and spline tools in wave 2. Item 24's spec adds M1's tools as variants of the same `SketchRecipe` and keeps their outputs (U-50 to U-54, features/sketch.md tests 44 to 50). A recipe of item 14 adds no constraint; whether item 24's recipes add the rectangle's own constraints (corners, horizontal and vertical) as they do in `recipes.ts` today is item 24's to state.
29. Curves of different kinds that run together (M2 item 14, [ADR 0079](../adr/0079-conic-and-spline-pieces-intersections-areas-and-lengths.md)). Section 3.13.2 finds an overlap by the defining data when two curves lie on one curve of the same kind. Curves of different kinds that run together, such as a conic drawn over an arc of an ellipse or two splines that share a stretch, reach step 1 of its clusters: a cluster whose curves lie within `PROFILE_TOLERANCE` of each other at both ends of its stretch and at its middle is a shared stretch. Its ends are ends of leaves and depend on where subdivision stopped, within about 1e-3 mm. Curves that run together and then part inside both, such as a spline that leaves an elliptical arc it followed, fail that test at the end where they part. They meet at one point, as at a touch, and a sliver region between them can remain. A contact of order four or more, such as a circle that osculates an ellipse at a vertex, also meets at one point by step 3's runs. That point lies somewhere on the stretch where the curves are within the tolerance, which is about 0.4 mm long for `E-10` and the circle of radius 5 centered at (55, 25), not at the contact itself. A general test would need a distance between curves of any two kinds.
30. Arc length across half a turn (M2 item 15, [ADR W2-2A-3](../adr/W2-2A-3-rows-of-the-remaining-constraints-and-the-scalar-value-kind.md)). The sweep of an `arc_length` row is continuous within pi of its warm-start value (section 3.22.3). A sweep is an angle in `[0, 2 * pi)`. No function of an arc's center and ends is continuous over the whole range, and the row has a jump somewhere. This form puts it as far from the warm start as it can. A value that asks for a sweep more than pi away from the stored one ends in `NotConverged` (test 422), even when an arc of that length exists. Typing a large change in steps, or dragging the arc's end closer first, works. A second solve from the first one's result would also reach it, at the cost of a second solve with a new warm start, which section 3.11's contract does not allow. Arc length on elliptical arcs and splines goes to M3 (m2-plan.md section 5.1).
31. Refraction and reflection (M2 item 15). The row of `refraction` (section 3.22.3) holds the tangential part of the two rays, `sin(theta1) = v * sin(theta2)`. A ray that leaves on the incoming side with the same tangential part satisfies it too, as a reflection with a changed angle. The solve keeps the side the outgoing ray starts on unless a solve passes it along the boundary, where `dot(tau, r2)` is 1 and the incoming angle would need `sin(theta1) = v`. No test has seen that happen. A side check like section 3.7.5's for parabolas (a converged component whose outgoing ray changed sides counts as not converged) would make it an error, and waits until a case shows the need. Total internal reflection, where no outgoing angle exists, ends in `NotConverged` (test 458). A message that names it would need its own `SolveIssue`.
