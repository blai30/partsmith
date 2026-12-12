# Python API specification

Crate: `partsmith-py` (PyO3 extension module `partsmith._core`). Package: `python/` (pure-Python `partsmith`). The package is a protocol client: every operation becomes one or more protocol commands (protocol.md) sent through `partsmith._core.Session.call`, so Python behaves exactly like the UI. This spec also defines the Python code generated from a document (`export_python`, engine.md 3.16) and the round-trip test.

## 1. Purpose and scope

Code is a first-class way to model (technical design section 10): a build123d-style API whose calls create the same features, with the same params, that the GUI creates.

**In M1**

- `partsmith._core`: `Session` with the frame `call`, version constants, schema text; abi3 wheel for CPython 3.12 and later, built with maturin.
- Documents: `Document` (new, open, save, canonical text, Python export, print check, STEP import, units with Keep sizes), the current-document context, `param`, `rollback`.
- Values: numbers in document units, `Expr` with arithmetic, units `mm`, `cm`, `meter`, `inch`, `deg`, `rad`, the `printer` namespace, `expr()` for any expression text.
- Parts: `Part` with name, material, color, visibility, role; measurement helpers.
- Sketches: `Sketch` on origin planes, datum planes and planar faces; `Point`, `Line`, `Circle`, `Arc`; shapes `Rectangle` and `Polygon`; the M1 constraints.
- Features: `extrude`, `revolve`, `fillet`, `chamfer`, `shell`, `hole`, `box`, `cylinder`, `sphere`, `cone`, `torus`, `boolean`, `mirror`, `linear_pattern`, `circular_pattern`, `datum_plane`, `move`, `split`, and the generic `feature`.
- Selectors: `faces()`, `edges()`, `vertices()` and `Selection` filters (`top`, `bottom`, `max`, `min`, `parallel_to`, `perpendicular_to`, `planar`, `cylindrical`, `lines`, `circles`, `longest`, `shortest`, `largest`, `smallest`, `sort_by`, `filter`) compiling to the full references a pick stores (anchors and merged names), with a warning when a selection is indexed by position; `Ref` for literal references, with anchors, merged names and axis directions.
- Errors and warnings that carry their diagnostic: code, field, suggestion, actions, candidates, cause and detail, with the message starting at the call that failed (section 4).
- Export: `export_stl`, `export_3mf`, `export_obj`, `export_step`.
- `run_script`, `run_code`, `python -m partsmith build`.
- Code generation rules (readable, deterministic, exact) and the round-trip test.

**In M2** ([ADR 0062](../adr/0062-custom-printer-profiles-stored-in-documents-and-kept-by-every-host.md))

- Custom printer profiles: `Document(printer=...)`, the `Document.printer` setter and `Document.check(printer=...)` take a mapping in print.md's input form as well as an id (section 3.13). `Document.printer_profile` gives the profile a document stores. Generated code writes a stored profile as a mapping (section 3.8 rule 2).

**In M2: cancel** ([ADR 0063](../adr/0063-cancel-through-a-host-flag-outside-the-session.md))

- Nothing stops a Python call. The session keeps `CancelFlag::never()`, the default of `SessionOptions::headless()` (section 3.10, engine.md section 3.26). No status reads `not_run`.

**In M2: assets** ([ADR 0064](../adr/0064-assets-added-to-an-open-document-and-named-by-the-core.md))

- `Document.add_asset(path)` adds a STEP or font file to a document's assets and returns its asset name (sections 2.4 and 3.7). A record can then name it, such as the `asset` of an `import` (open issue 4).
- `Document.open` keeps passing every asset-named file of `assets/` to `open_document`. The `asset_mismatch` it can raise has new words that name the feature that reads the wrong file (engine.md section 4).

**In M2: assets in generated code** ([ADR 0093](../adr/0093-export-to-python-in-the-app-and-assets-in-generated-scripts.md))

- Generated code adds every asset a document reads from the `assets` folder beside the script, with `Document.add_asset` (section 3.8 rule 13). A document with an import then round-trips like any other (section 3.9), and so does the script the UI's Export to Python saves (ui.md 3.18). This resolves open issue 4.

**In M2: sketch contracts** ([ADR 0066](../adr/0066-sketch-entities-of-format-version-3-operations-and-display-polylines.md))

- Contracts only, for waves 2 to 4. Item 33's specs give the Python names of sketch.md section 2.12's kinds (`Ellipse`, `Spline`, `Text` and the others), each emitting the records of its kind, as `Line` and `Arc` mirror theirs (section 2.6). Item 33 decides whether the three spline records `bspline`, `fit_spline` and `fixed_spline` get a name each or one `Spline` with a keyword: one `Spline` with a constructor per record ([ADR W2-2C-2](../adr/W2-2C-2-python-names-of-the-curves-and-points-of-splines.md), In M2: curves and extents, below). `Rectangle` and `Polygon` move onto the core's recipes with item 24 (wave 3). They keep their signatures and the records they emit. Their new ids follow section 3.11: Python's own generator, which skips the ids of the document snapshot and of the open sketch block. Item 24's spec says how Python runs the core's recipe on a sketch that is not stored yet and keeps those ids. Projection and Break link come with item 26.

**In M2: curves and extents** (m2-plan.md items 14, 17 and 33; [ADR W2-2C-2](../adr/W2-2C-2-python-names-of-the-curves-and-points-of-splines.md), [ADR 0085](../adr/0085-extent-records-of-extrude-and-revolve.md) decision 7)

- Sketch entities for the curves of format version 3: `Ellipse`, `EllipticalArc`, `Parabola`, `Hyperbola` and `Conic`, each mirroring its record, and `Spline.through`, `Spline.control` and `Spline.fixed` for the `fit_spline`, `bspline` and `fixed_spline` records (sections 2.6 and 3.4). Their points are `PointRef` attributes, the roles of sketch.md section 3.20.1. A spline's points are `Point` entities of its sketch block.
- Unitless numbers (a hyperbola's parameters, `rho`, knots and weights) are numbers stored as given (section 3.2).
- Generated code writes every curve kind with its constructor (section 3.8 rule 14).
- `extrude` gains `through_all_both_ways=`, `end_face=`, `end_body=`, `end_vertex=`, `taper_angle=`, `start_offset=` and `start_face=`, and `revolve` gains `symmetric=` and `opposite_angle=` (sections 2.7 and 3.5).

**Later (not in M1)**

- `param` ranges and choices (`min`, `max`, `choices`) and the Customizer panel; GUI edits writing back into `param()` defaults.
- Script features in the GUI timeline, embedded CPython in the desktop app, Pyodide on the web, trust prompt and sandboxing. The Pyodide spike of M2 ([ADR 0070](../adr/0070-pyodide-spike-decides-when-web-scripting-ships.md)) decides whether web scripting ships in v1.0 or v1.1.
- Rounded rectangles, slots, regular polygons, three-point arcs, text. Splines and ellipses come in M2 (In M2: curves and extents, above).
- Operators on parts (`+`, `-`, `&`), `offset`, `grid`, standard hole and thread tables (`M3`), sweep, loft and the rest of the parity matrix.
- Generating selector expressions or shapes (`Rectangle`) instead of `Ref` literals and individual entities.
- Custom printer profiles: a route that puts a profile in print.md's input form into the session (`put_printer_profile`); [ADR 0047](../adr/0047-printer-profiles-listed-whole-and-no-custom-profiles-in-m1-hosts.md) lists the options. Each `Document`'s session has only the built-in profiles (no `Document` sends `put_printer_profile`), so in M1 `Document(printer=...)`, `Document.printer` and `check(printer=...)` name `generic-fdm` or `generic-resin`. M2 adds a profile argument (In M2, above). A document whose `printer` names another id keeps it, and the engine uses `generic-fdm` with the document warning `unknown_printer_profile` (engine.md section 3.4); `check(printer=...)` with another id raises `EngineError` with code `unknown_printer_profile` (engine.md section 3.12, engine test 80).
- `export_3mf(..., arrange=True)`, mesh access as arrays, notebook viewers.
- Published stub package and editor extension.

## 2. Public API

### 2.1 Packaging and layout

```text
python/
  pyproject.toml
  partsmith/
    __init__.py      public names and __all__
    __main__.py      python -m partsmith
    py.typed
    _core.pyi        stubs for the extension module
    _frames.py       frame codec (protocol.md 2.2)
    _client.py       requests, events and error mapping over _core.Session
    _files.py        write_atomic, write_through_link and holds: the atomic file writes and asset check of 3.1 and 3.7
    document.py      Document, Part, Param, param, rollback, current_document
    expressions.py   Expr, units, printer, expr
    sketch.py        Sketch, Plane, Placement, entities, shapes, constraints, Region
    features.py      Feature, DatumPlane and the feature functions
    selectors.py     Axis, Element, Selection, faces, edges, vertices, Ref
    exporting.py     export_stl, export_3mf, export_obj, export_step
    reports.py       BoundingBox, PrintReport, Finding, Suggestion, SplitPlane
    errors.py        exception and warning classes
    running.py       run_script, run_code
  tests/
```

`python/pyproject.toml`:

```toml
[build-system]
requires = ["maturin>=1.9,<2"]
build-backend = "maturin"

[project]
name = "partsmith"
version = "0.1.0"
description = "Parametric CAD for 3D printing, from Python."
requires-python = ">=3.12"
license = "Apache-2.0"
dependencies = []

[tool.maturin]
manifest-path = "../crates/partsmith-py/Cargo.toml"
module-name = "partsmith._core"
python-source = "."
features = ["pyo3/extension-module"]

[tool.ruff]
line-length = 120

[tool.pytest.ini_options]
testpaths = ["tests"]
# The wheel build of test 76 compiles the release engine; run it with `pytest -m packaging`.
# The budgets of section 5 time the release build; run them with `pytest -m budgets -s`.
addopts = "-m 'not packaging and not budgets'"
markers = [
    "packaging: builds and installs the release wheel (slow; run with -m packaging)",
    "budgets: measures the budgets of python-api.md section 5 (run with -m budgets -s)",
]
```

`crates/partsmith-py/Cargo.toml` declares `[lib] name = "_core"`, `crate-type = ["cdylib", "rlib"]`, and depends on `pyo3` (workspace) with feature `abi3-py312`, plus `partsmith-engine`, `partsmith-model` (ids and `FORMAT_VERSION`) and `partsmith-protocol` (`PROTOCOL_VERSION`), as architecture.md allows for hosts. The `extension-module` feature is enabled only by maturin, so `cargo test -p partsmith-py` links against libpython. Wheels are tagged `cp312-abi3-<platform>` and install on every CPython 3.12 or later. The package has no runtime Python dependencies.

Commands:

```sh
export OCCT_ROOT=/opt/occt/7.9.3/native
python -m venv .venv && . .venv/bin/activate && pip install maturin pytest
(cd python && maturin develop --release)
pytest python/tests
(cd python && maturin build --release)      # target/wheels/partsmith-0.1.0-cp312-abi3-*.whl
pytest python/tests -m packaging            # test 76; needs python3.12 and python3.13 on PATH
pytest python/tests -m budgets -s           # the budgets of section 5, one line per row
```

### 2.2 `partsmith._core`

```python
PROTOCOL_VERSION: int  # 1
ENGINE_VERSION: str    # "0.1.0"
FORMAT_VERSION: int    # 3 (2 in M1)

class Session:
    """One engine session. Thread-safe: concurrent calls are serialized."""
    def __init__(self, *, display: bool = False, deterministic_ids: bool = True) -> None: ...
    def call(self, frame: bytes) -> bytes:
        """Handles one request frame and returns the response frame. Engine errors are inside the frame."""

def ptsm_schema() -> str:
    """The .ptsm JSON Schema text (engine ptsm_schema)."""
def protocol_schema() -> str:
    """The protocol JSON Schema text (engine protocol_schema)."""
```

Rust side:

```rust
/// The `partsmith._core` extension module.
#[pymodule]
fn _core(module: &Bound<'_, PyModule>) -> PyResult<()>;

/// A Python-owned engine session.
#[pyclass(name = "Session", module = "partsmith._core", frozen)]
pub struct PySession { session: std::sync::Mutex<partsmith_engine::Session> }

#[pymethods]
impl PySession {
    /// Creates a session; `deterministic_ids` selects `SequentialIds`.
    #[new]
    #[pyo3(signature = (*, display = false, deterministic_ids = true))]
    fn new(display: bool, deterministic_ids: bool) -> Self;
    /// Releases the GIL, locks the session, runs `Session::call`, returns the response bytes.
    fn call<'py>(&self, py: Python<'py>, frame: &[u8]) -> Bound<'py, PyBytes>;
}
```

`call` copies the request, releases the GIL while the engine runs (`Python::detach`), and returns a new `bytes` object. It raises only `TypeError` when `frame` is not `bytes`. The session's options are `SessionOptions { display, id_generator, ..SessionOptions::headless() }`.

### 2.3 `partsmith` public names

`partsmith.__all__` is exactly, in this order:

```python
__all__ = [
    # documents and values
    "Document", "current_document", "param", "Param", "rollback", "expr", "Expr",
    "mm", "cm", "meter", "inch", "deg", "rad", "printer",
    # parts
    "Part",
    # sketches
    "Sketch", "Plane", "Placement", "Region", "Point", "Line", "Circle", "Arc",
    "Ellipse", "EllipticalArc", "Parabola", "Hyperbola", "Conic", "Spline", "Rectangle", "Polygon",
    "Coincident", "Horizontal", "Vertical", "Parallel", "Perpendicular", "Tangent", "Collinear", "Equal",
    "Concentric", "Midpoint", "PointOn", "Symmetric", "Fix", "Distance", "HorizontalDistance",
    "VerticalDistance", "Radius", "Diameter", "Angle",
    # features
    "Feature", "DatumPlane", "extrude", "revolve", "fillet", "chamfer", "shell", "hole",
    "box", "cylinder", "sphere", "cone", "torus", "boolean", "mirror", "linear_pattern",
    "circular_pattern", "datum_plane", "move", "split", "feature",
    # selectors
    "Axis", "Element", "Selection", "Ref", "faces", "edges", "vertices",
    # export and reports
    "export_stl", "export_3mf", "export_obj", "export_step", "BoundingBox", "PrintReport", "Finding",
    # running
    "run_script", "run_code",
    # errors
    "PartsmithError", "EngineError", "FeatureError", "SelectionError", "ExpressionError", "PartsmithWarning",
]
```

Since M2 item 14 the sketches group holds `Ellipse`, `EllipticalArc`, `Parabola`, `Hyperbola`, `Conic` and `Spline` after `Arc` ([ADR W2-2C-2](../adr/W2-2C-2-python-names-of-the-curves-and-points-of-splines.md)). The engine's `RESERVED_VARIABLES` holds them too (section 3.8 rule 7). Entity, feature and part variables are lowercase and do not change with them. A parameter keeps its name as its variable, and model.md section 3.3 lets a name start with an uppercase letter: a parameter named like one of the six now gets rule 7's suffix, as `Spline_2 = param("Spline", ...)` (test 166).

Type aliases used below:

```python
Number = int | float
Value = int | float | Expr | str          # a scalar parameter: number in document units, Expr, or expression text
Point2 = tuple[Value, Value]               # sketch coordinates
Point3 = tuple[Value, Value, Value]        # model coordinates
Edges = Selection | Element | Ref | Sequence[Selection | Element | Ref]
Faces = Selection | Element | Ref | Sequence[Selection | Element | Ref]
PlaneLike = Plane | DatumPlane | Element | Selection | Ref
AxisLike = Axis | Line | Element | Ref
```

### 2.4 Documents and values

```python
class Document:
    """A Partsmith document. Creating one makes it the current document of this context."""
    def __init__(self, *, units: str = "mm", printer: str | Mapping[str, object] | None = None) -> None: ...
        # printer: an id, or a profile in print.md's input form (section 3.13)
    @classmethod
    def open(cls, path: str | os.PathLike[str]) -> "Document":
        """Opens a .ptsm file and the hash-named files in its assets/ folder; becomes current."""
    def __enter__(self) -> "Document": ...      # makes this document current inside the block
    def __exit__(self, *exc: object) -> None: ...  # restores the previous current document
    @property
    def units(self) -> str: ...
    def set_units(self, units: str, *, keep_sizes: bool = False) -> int: ...
        # set_document_units edit (3.2); returns how many numbers without a unit got the old unit
    @property
    def printer(self) -> str | None: ...
    @printer.setter
    def printer(self, profile: str | Mapping[str, object] | None) -> None: ...   # set_printer edit (section 3.13)
    @property
    def printer_profile(self) -> dict[str, object] | None: ...   # the stored profile in the written form, or None
    @property
    def parameters(self) -> list["Param"]: ...
    @property
    def parts(self) -> list["Part"]: ...
    @property
    def features(self) -> list["Feature"]: ...
    def to_text(self) -> str: ...                # canonical .ptsm text
    def save(self, path: str | os.PathLike[str]) -> None: ...
    def to_python(self) -> str: ...              # export_python
    def import_step(self, path: str | os.PathLike[str], *, name: str | None = None) -> "Part": ...
    def add_asset(self, path: str | os.PathLike[str]) -> str: ...   # since M2: a STEP or font file; returns its asset name (3.7)
    def check(self, *, printer: str | Mapping[str, object] | None = None, rotate: Sequence[tuple["Axis", float]] = (),
              face_down: "Element | None" = None, parts: Sequence["Part"] | None = None) -> "PrintReport": ...
    def close(self) -> None: ...

def current_document() -> Document:
    """The current document of this context, creating Document() when there is none."""

class Expr:
    """An expression; str() is its source text as stored in the document."""
    source: str
    def __add__(self, other: Value) -> "Expr": ...    # also __radd__, __sub__, __rsub__, __mul__, __rmul__,
                                                      # __truediv__, __rtruediv__, __pow__, __neg__, __pos__
    def __str__(self) -> str: ...
    def __repr__(self) -> str: ...                    # expr('<source>')

def expr(source: str) -> Expr:
    """An expression from source text, stored verbatim."""

mm: Expr; cm: Expr; meter: Expr; inch: Expr; deg: Expr; rad: Expr   # unit objects
printer: "PrinterNamespace"   # printer.fit.slip is Expr("printer.fit.slip")

class Param(Expr):
    """A document parameter; renders as its name in expressions."""
    id: str
    name: str
    @property
    def expression(self) -> str: ...          # the stored expression source
    @property
    def value(self) -> float: ...             # evaluated, internal units (mm, radians)
    def set(self, value: Value) -> None: ...  # update_parameter edit

def param(name: str, value: Value, *, comment: str | None = None, id: str | None = None) -> Param: ...
def rollback(feature: "Feature | str | None") -> None:
    """Sets the rollback marker: `feature` and every later feature are rolled back (None: nothing rolled back)."""
```

### 2.5 Parts

```python
class Part:
    """A body. Creating one adds it to the current document."""
    def __init__(self, name: str, *, material: str | None = None, color: str | None = None,
                 visible: bool = True, role: str = "part", id: str | None = None) -> None: ...
    def __enter__(self) -> "Part": ...        # makes this the current part inside the block (re-entrant)
    def __exit__(self, *exc: object) -> None: ...
    id: str
    name: str
    document: Document
    def faces(self) -> "Selection": ...
    def edges(self) -> "Selection": ...
    def vertices(self) -> "Selection": ...
    def volume(self) -> float: ...            # mm³
    def area(self) -> float: ...              # mm²
    def center_of_mass(self) -> tuple[float, float, float]: ...
    def bounding_box(self) -> "BoundingBox": ...
```

### 2.6 Sketches

```python
class Plane:
    """An origin plane (architecture conventions)."""
    XY: ClassVar["Plane"]   # normal +Z, x axis +X
    XZ: ClassVar["Plane"]   # normal -Y, x axis +X
    YZ: ClassVar["Plane"]   # normal +X, x axis +Y

class Placement:
    """A plane frame in model coordinates (protocol Placement)."""
    def __init__(self, origin: Point3, x_axis: Point3, normal: Point3) -> None: ...

class Sketch:
    """A sketch feature; entities and constraints created inside the with block belong to it."""
    ORIGIN: ClassVar["SketchOrigin"]   # the sketch origin (0, 0), a point; stored as "origin"
    X_AXIS: ClassVar["SketchAxis"]     # the sketch x axis, along +u, a line; stored as "x_axis"
    Y_AXIS: ClassVar["SketchAxis"]     # the sketch y axis, along +v, a line; stored as "y_axis"
    def __init__(self, plane: PlaneLike, *, fallback: Placement | None = None, fallback_frame: str | None = None,
                 name: str | None = None, suppressed: bool = False, id: str | None = None) -> None: ...
        # fallback_frame: "world" or "body" (features/sketch.md section 2); None stores none, which means "world"
    def __enter__(self) -> "Sketch": ...
    def __exit__(self, *exc: object) -> None: ...   # adds the feature (one edit) unless the block raised
    id: str
    @property
    def dof(self) -> int: ...
    @property
    def status(self) -> str: ...                    # SketchStatus value
    def regions(self) -> list["Region"]: ...        # in solved (build_profile) order

class Region:
    """A closed sketch region, stored as a sketch.md RegionRef."""
    def __init__(self, key: str, fp: str | None = None, *, outline: str | None = None) -> None: ...
        # fp None: fp and outline taken from the current solve
    key: str                       # RegionKey text, for example "e-1,e-2,e-3,e-4"
    fp: str | None                 # RegionFingerprint text, for example "c=40,25|a=4000"
    outline: str | None            # region loop text in traversal order, for example "e-1,e-2,e-3,e-4" (sketch.md 3.13.8)
    area: float | None
    centroid: tuple[float, float] | None

class PointRef: ...    # line.start, line.end, circle.center, arc.center, arc.start, arc.end, and since M2 the roles of the new curves
class SketchOrigin: ...  # the type of Sketch.ORIGIN, the reserved point reference "origin"
class SketchAxis: ...    # the type of Sketch.X_AXIS and Sketch.Y_AXIS, the reserved lines "x_axis" and "y_axis"

class Point:
    def __init__(self, x: Value, y: Value, *, construction: bool = False, id: str | None = None) -> None: ...
class Line:
    def __init__(self, start: Point2, end: Point2, *, construction: bool = False, id: str | None = None) -> None: ...
    start: PointRef; end: PointRef
class Circle:
    def __init__(self, radius: Value, *, center: Point2 = (0, 0), construction: bool = False, id: str | None = None) -> None: ...
    center: PointRef
class Arc:
    """Fields mirror the stored arc entity (sketch.md); shown with center, radius and angles."""
    def __init__(self, center: Point2, radius: Value, start_angle: Value, end_angle: Value, *,
                 construction: bool = False, id: str | None = None) -> None: ...
    center: PointRef; start: PointRef; end: PointRef

class Ellipse:             # since M2 item 14; fields mirror the stored ellipse (sketch.md 2.12)
    def __init__(self, center: Point2, major: Point2, minor_radius: Value, *,
                 construction: bool = False, id: str | None = None) -> None: ...
        # major: the vector from the center to the end of the major semi-axis, as the record stores it
    center: PointRef; major: PointRef; minor: PointRef   # .major and .minor are the ends of the semi-axes
class EllipticalArc:       # since M2 item 14
    def __init__(self, center: Point2, major: Point2, minor_radius: Value, start_angle: Value, end_angle: Value, *,
                 construction: bool = False, id: str | None = None) -> None: ...
    center: PointRef; major: PointRef; minor: PointRef; start: PointRef; end: PointRef
class Parabola:            # since M2 item 14; the parameters are lengths along the tangent at the vertex
    def __init__(self, vertex: Point2, focus: Point2, start_parameter: Value, end_parameter: Value, *,
                 construction: bool = False, id: str | None = None) -> None: ...
    vertex: PointRef; focus: PointRef; start: PointRef; end: PointRef
class Hyperbola:           # since M2 item 14; the parameters have no unit
    def __init__(self, center: Point2, major: Point2, minor_radius: Value, start_parameter: Number,
                 end_parameter: Number, *, construction: bool = False, id: str | None = None) -> None: ...
    center: PointRef; vertex: PointRef; start: PointRef; end: PointRef   # .vertex is the vertex of the branch
class Conic:               # since M2 item 14
    def __init__(self, start: Point2, control: Point2, end: Point2, rho: Number, *,
                 construction: bool = False, id: str | None = None) -> None: ...
    start: PointRef; control: PointRef; end: PointRef
class Spline:              # since M2 item 14; made only by its three constructors (3.4)
    @classmethod
    def through(cls, points: Sequence[Point], *, periodic: bool = False, construction: bool = False,
                id: str | None = None) -> "Spline": ...                     # a fit_spline
    @classmethod
    def control(cls, poles: Sequence[Point], *, degree: int | None = None, knots: Sequence[Number] | None = None,
                weights: Sequence[Number] | None = None, periodic: bool = False, construction: bool = False,
                id: str | None = None) -> "Spline": ...                     # a bspline
    @classmethod
    def fixed(cls, poles: Sequence[Point2], *, degree: int | None = None, knots: Sequence[Number] | None = None,
              weights: Sequence[Number] | None = None, periodic: bool = False, construction: bool = False,
              id: str | None = None) -> "Spline": ...                       # a fixed_spline
    start: PointRef; end: PointRef   # an open spline's ends; a closed one has none (3.4)

class Rectangle:
    def __init__(self, width: Value, height: Value, *, center: Point2 = (0, 0)) -> None: ...
    lines: tuple[Line, Line, Line, Line]   # bottom, right, top, left
class Polygon:
    def __init__(self, *points: Point2) -> None: ...
    lines: tuple[Line, ...]

PointLike = PointRef | Point | SketchOrigin
Curve = Line | Circle | Arc   # wherever a constraint takes a Line, here too, a SketchAxis is accepted
# Since M2 item 14, Curve also holds Ellipse, EllipticalArc, Parabola, Hyperbola, Conic and Spline. Tangent,
# Equal, PointOn and Fix take any of them; the sketch crate refuses at the block's end, with FeatureError (3.4),
# a kind sketch.md section 3.4 does not allow for the constraint (a fit spline in PointOn or Tangent, a
# parabola in Equal). Radius and Diameter keep Circle | Arc.

class Coincident:          # Coincident(a, b)
    def __init__(self, a: PointLike, b: PointLike, *, id: str | None = None) -> None: ...
class Horizontal:          # Horizontal(line) or Horizontal(a, b)
    def __init__(self, a: Line | PointLike, b: PointLike | None = None, *, id: str | None = None) -> None: ...
class Vertical:            # same shapes as Horizontal
    def __init__(self, a: Line | PointLike, b: PointLike | None = None, *, id: str | None = None) -> None: ...
class Parallel:            # Parallel(line_a, line_b); Perpendicular likewise
    def __init__(self, a: Line, b: Line, *, id: str | None = None) -> None: ...
class Perpendicular:
    def __init__(self, a: Line, b: Line, *, id: str | None = None) -> None: ...
class Tangent:
    def __init__(self, a: Curve, b: Curve, *, id: str | None = None) -> None: ...
class Equal:
    def __init__(self, a: Curve, b: Curve, *, id: str | None = None) -> None: ...
class Concentric:          # since M2 item 14 also ellipses, elliptical arcs and hyperbolas (sketch.md 3.4)
    def __init__(self, a: Circle | Arc | Ellipse | EllipticalArc | Hyperbola,
                 b: Circle | Arc | Ellipse | EllipticalArc | Hyperbola, *, id: str | None = None) -> None: ...
class Midpoint:
    def __init__(self, point: PointLike, line: Line, *, id: str | None = None) -> None: ...
class PointOn:
    def __init__(self, point: PointLike, curve: Curve, *, id: str | None = None) -> None: ...
class Symmetric:
    def __init__(self, a: PointLike, b: PointLike, about: Line, *, id: str | None = None) -> None: ...
class Collinear:
    def __init__(self, a: Line, b: Line, *, id: str | None = None) -> None: ...
class Fix:                 # a point, or a whole entity
    def __init__(self, target: PointLike | Curve, *, id: str | None = None) -> None: ...
class Distance:            # Distance(a, b, value): point to point or point to line; Distance(line, value): length
    def __init__(self, a: PointLike | Line, b: PointLike | Line | Value, value: Value | None = None, *, driving: bool = True, id: str | None = None) -> None: ...
class HorizontalDistance:  # HorizontalDistance(a, b, value) or HorizontalDistance(line, value)
    def __init__(self, a: PointLike | Line, b: PointLike | Value, value: Value | None = None, *, driving: bool = True, id: str | None = None) -> None: ...
class VerticalDistance:    # same shapes as HorizontalDistance
    def __init__(self, a: PointLike | Line, b: PointLike | Value, value: Value | None = None, *, driving: bool = True, id: str | None = None) -> None: ...
class Radius:
    def __init__(self, curve: Circle | Arc, value: Value, *, driving: bool = True, id: str | None = None) -> None: ...
class Diameter:
    def __init__(self, curve: Circle | Arc, value: Value, *, driving: bool = True, id: str | None = None) -> None: ...
class Angle:
    def __init__(self, a: Line, b: Line, value: Value, *, driving: bool = True, id: str | None = None) -> None: ...
```

### 2.7 Features

Every feature function also takes the keyword arguments `name: str | None = None`, `suppressed: bool = False`, `id: str | None = None`, and solid features take `part: Part | None = None` (default: the current part). `extrude`, `revolve` and the primitives also take `op: str | None = None` (`"new"`, `"join"`, `"cut"`, `"intersect"`; default per 3.3); `boolean` takes `op: str = "cut"`; `mirror` and the patterns take `into` instead of `op` (3.5). They return a `Feature` (or `DatumPlane`).

```python
class Feature:
    id: str
    type: str
    name: str | None
    @property
    def status(self) -> str: ...            # "ok" | "warning" | "error" | "suppressed" | "rolled_back"; never "not_run" (3.10)
    @property
    def messages(self) -> list[str]: ...     # texts of its messages: error, warnings, then info notices
    def faces(self) -> "Selection": ...      # faces of its part whose element name starts with "<id>/"
    def edges(self) -> "Selection": ...      # self.faces().edges()

class DatumPlane(Feature):
    @property
    def placement(self) -> Placement: ...

def extrude(profile: Sketch, distance: Value | None = None, *, regions: Sequence[Region] | None = None,
            symmetric: bool = False, opposite_distance: Value | None = None, reverse: bool = False,
            through_all: bool = False, through_all_both_ways: bool = False,
            end_face: Element | Selection | Ref | None = None, end_body: Part | None = None,
            end_vertex: Element | Selection | Ref | None = None, taper_angle: Value | None = None,
            start_offset: Value | None = None, start_face: Element | Selection | Ref | None = None,
            **common) -> Feature: ...
    # since M2 item 17: the keywords from through_all_both_ways on (features/extrude.md, Python)
def revolve(profile: Sketch, axis: AxisLike, angle: Value | None = None, *, regions: Sequence[Region] | None = None,
            symmetric: bool = False, opposite_angle: Value | None = None, reverse: bool = False,
            **common) -> Feature: ...
    # since M2 item 17: symmetric and opposite_angle (features/revolve.md, Python)
def fillet(edges: Edges, radius: Value, **common) -> Feature: ...
def chamfer(edges: Edges, distance: Value, *, second_distance: Value | None = None, flip: bool = False,
            **common) -> Feature: ...
def shell(faces: Faces | None, thickness: Value, **common) -> Feature: ...
def hole(points: Sketch | PointLike | Sequence[PointLike], diameter: Value, depth: Value | None = None, *,
         counterbore: tuple[Value, Value] | None = None, countersink: tuple[Value, Value] | None = None,
         tip_angle: Value | None = None, reverse: bool = False, **common) -> Feature: ...
def box(length: Value, width: Value, height: Value, *, plane: PlaneLike = Plane.XY,
        position: Point3 = (0, 0, 0), **common) -> Feature: ...
def cylinder(radius: Value, height: Value, *, plane: PlaneLike = Plane.XY, position: Point3 = (0, 0, 0), **common) -> Feature: ...
def sphere(radius: Value, *, plane: PlaneLike = Plane.XY, position: Point3 = (0, 0, 0), **common) -> Feature: ...
def cone(bottom_radius: Value, top_radius: Value, height: Value, *, plane: PlaneLike = Plane.XY,
         position: Point3 = (0, 0, 0), **common) -> Feature: ...
def torus(major_radius: Value, minor_radius: Value, *, plane: PlaneLike = Plane.XY,
          position: Point3 = (0, 0, 0), **common) -> Feature: ...
def boolean(tools: Part | Sequence[Part], *, op: str = "cut", keep_tools: bool = False, **common) -> Feature: ...
def mirror(plane: PlaneLike, *, into: Part | None = None, **common) -> Feature: ...
def linear_pattern(direction: AxisLike, count: Value, spacing: Value, *, reverse: bool = False,
                   second: tuple[AxisLike, Value, Value] | None = None, second_reverse: bool = False,
                   into: Part | None = None, **common) -> Feature: ...
def circular_pattern(axis: AxisLike, count: Value, angle: Value = "360 deg", *, reverse: bool = False,
                     into: Part | None = None, **common) -> Feature: ...
def datum_plane(base: PlaneLike, offset: Value = 0, *, flip: bool = False, name: str | None = None,
                suppressed: bool = False, id: str | None = None) -> DatumPlane: ...
def move(part: Part | None = None, *, translate: Point3 = (0, 0, 0),
         rotate: tuple[AxisLike, Value] | None = None, **common) -> Feature: ...
def split(plane: PlaneLike, *, into: Part | str | None = None, flip: bool = False, **common) -> Feature: ...
def feature(type: str, /, *, name: str | None = None, suppressed: bool = False, id: str | None = None,
            **params: object) -> Feature: ...
```

### 2.8 Selectors

```python
class Axis:
    X: ClassVar["Axis"]; Y: ClassVar["Axis"]; Z: ClassVar["Axis"]
    def __init__(self, direction: tuple[float, float, float], origin: tuple[float, float, float] = (0, 0, 0)) -> None: ...
    origin: tuple[float, float, float]
    direction: tuple[float, float, float]     # normalized

class Ref:
    """A stored reference literal; `part` names the body it lies on when a param needs one (axes and planes)."""
    def __init__(self, q: str, fp: str, *, part: "Part | None" = None,
                 anchors: Mapping[str, Sequence[str]] | None = None,
                 merged: Mapping[str, Sequence[str]] | None = None,
                 direction: tuple[float, float, float] | None = None) -> None: ...
    q: str
    fp: str
    part: "Part | None"
    anchors: dict[str, list[str]] | None      # the reference's "nb" (naming.md 2.4), lists in stored order
    merged: dict[str, list[str]] | None       # the reference's "merged" (naming.md 2.4)
    direction: tuple[float, float, float] | None  # an edge or face axis's picked direction, body coordinates
    description: str | None                   # a repair candidate's words (4); None otherwise
    relation: str | None                      # a repair candidate's relation, for example "on the top of 'Box 1', 5 mm from where it was"

class Element:
    """One face, edge or vertex at the time it was selected (protocol ElementDescriptor)."""
    name: str
    kind: str                     # "face" | "edge" | "vertex"
    part: Part
    reference: Ref
    centroid: tuple[float, float, float]
    surface: str | None; curve: str | None
    area: float | None; length: float | None
    normal: tuple[float, float, float] | None
    direction: tuple[float, float, float] | None
    axis: Axis | None; radius: float | None
    placement: Placement | None
    fallback: Placement | None                # planar faces: the placement in body coordinates (engine.md 3.9)
    axis_direction: tuple[float, float, float] | None  # line edges and faces with an axis, body coordinates

class Selection(Sequence[Element]):
    def top(self) -> "Selection": ...
    def bottom(self) -> "Selection": ...
    def max(self, axis: Axis) -> "Selection": ...
    def min(self, axis: Axis) -> "Selection": ...
    def parallel_to(self, axis: Axis) -> "Selection": ...
    def perpendicular_to(self, axis: Axis) -> "Selection": ...
    def planar(self) -> "Selection": ...
    def cylindrical(self) -> "Selection": ...
    def lines(self) -> "Selection": ...
    def circles(self) -> "Selection": ...
    def longest(self) -> "Selection": ...
    def shortest(self) -> "Selection": ...
    def largest(self) -> "Selection": ...
    def smallest(self) -> "Selection": ...
    def sort_by(self, axis: Axis) -> "Selection": ...
    def filter(self, predicate: Callable[[Element], bool]) -> "Selection": ...
    def faces(self) -> "Selection": ...
    def edges(self) -> "Selection": ...
    def vertices(self) -> "Selection": ...
    def refs(self) -> list[Ref]: ...
    kind: str | None              # the element kind, None when empty

def faces(of: Part | Feature | None = None) -> Selection: ...
def edges(of: Part | Feature | None = None) -> Selection: ...
def vertices(of: Part | Feature | None = None) -> Selection: ...
```

### 2.9 Export, reports, running and errors

```python
def export_stl(parts: Part | Sequence[Part], path: str | os.PathLike[str], *, ascii: bool = False,
               per_part: bool = False, chord: float | None = None, angle: float | None = None,
               rotate: Sequence[tuple[Axis, float]] = ()) -> list[pathlib.Path]: ...
def export_3mf(parts: Part | Sequence[Part], path: str | os.PathLike[str], *, chord: float | None = None,
               angle: float | None = None, rotate: Sequence[tuple[Axis, float]] = ()) -> list[pathlib.Path]: ...
def export_obj(parts: Part | Sequence[Part], path: str | os.PathLike[str], *, chord: float | None = None,
               angle: float | None = None, rotate: Sequence[tuple[Axis, float]] = ()) -> list[pathlib.Path]: ...
def export_step(parts: Part | Sequence[Part], path: str | os.PathLike[str], *,
                rotate: Sequence[tuple[Axis, float]] = ()) -> list[pathlib.Path]: ...

@dataclass(frozen=True)
class BoundingBox:
    min: tuple[float, float, float]
    max: tuple[float, float, float]

@dataclass(frozen=True)
class SplitPlane:
    """A plane a split suggestion cuts along, in model coordinates (millimeters)."""
    origin: tuple[float, float, float]
    normal: tuple[float, float, float]     # unit length

@dataclass(frozen=True)
class Suggestion:
    """A print.md suggested fix: split the part along planes, or add a drain hole near a point."""
    kind: str                     # "split" | "drain_hole"
    text: str                     # print.md 3.12, for example "Split at x = 150 mm" or "Add a drain hole near (5, 5, 5 mm)"
    planes: tuple[SplitPlane, ...]  # the split planes in order; () for a drain hole
    at: tuple[float, float, float] | None  # the drain hole's point; None for a split

@dataclass(frozen=True)
class Finding:
    """One print.md finding, with its part."""
    check: str                    # CheckKind value, for example "overhangs"
    code: str                     # FindingCode value, for example "overhang"
    severity: str                 # "info" | "warning" | "error"
    part: Part
    message: str
    location: tuple[float, float, float]   # center of the finding's bounds, or its point
    value: float | None
    limit: float | None
    suggestion: Suggestion | None          # the finding's suggested fix, when it has one

@dataclass(frozen=True)
class PrintReport:
    profile: str
    health: str                   # "ok" | "warning" | "error"
    label: str                    # badge text, for example "Ready to print"
    findings: list[Finding]       # body order, then check order, then each check's own order

def run_script(path: str | os.PathLike[str]) -> list[Document]: ...
def run_code(code: str, *, filename: str = "<string>") -> list[Document]: ...

class PartsmithError(Exception):
    code: str | None              # protocol error code, or None for errors raised in Python
class EngineError(PartsmithError): ...
class FeatureError(PartsmithError):
    feature_type: str
    feature: str                  # the feature's id
    code: str                     # the diagnostic's code, for example "fillet_too_large" (never None)
    field: str | None             # JSON Pointer of the field, relative to the feature record, for example "/radius"
    suggestion: str | None        # replacement expression for `field`, for example "2.3 mm"
    actions: list[str]            # the labels of the diagnostic's actions, in order, for example ["Use 2.3 mm"]
    candidates: list[Ref]         # repair candidates, each with `description` and `relation`
    cause: str | None             # the cause line, "This started after you ..."; None unless an edit in this session started it
    detail: str | None            # technical text for reports
class SelectionError(PartsmithError): ...
class ExpressionError(PartsmithError): ...
class PartsmithWarning(UserWarning):
    code: str | None              # the diagnostic's code, or "selection_index" (3.6)
    feature: str | None           # the feature's id, for feature warnings
    field: str | None
    suggestion: str | None
    actions: list[str]
    candidates: list[Ref]
    cause: str | None
    detail: str | None
```

### 2.10 `python -m partsmith`

```text
python -m partsmith build <SCRIPT> [-o <OUTPUT>]
python -m partsmith --version
```

`build` runs the script with `run_script`; exactly one document must be created; it is saved to `OUTPUT` (default: the script path with the suffix `.ptsm`). Exit codes follow cli.md: 0 success, 1 the script raised or did not create exactly one document, 2 usage error, 3 I/O error. A save that fails (3.1) prints `error: Cannot write {filename}: {strerror}` to standard error, with the `filename` and `strerror` of its `OSError`, so the line names the file or folder that could not be written (the document as given, a linked document by its link, its `assets` folder or an asset), and exits with 3. `--version` prints `partsmith 0.1.0 (protocol 1, format 2)`.

## 3. Behavior

### 3.1 Documents and the current context

- The current document and current part live in `contextvars.ContextVar`s, so threads and asyncio tasks are independent. There is no module-level mutable state besides these variables.
- `Document(...)` sends `new_document` on a new `_core.Session(display=False, deterministic_ids=True)` owned by the document, and becomes current (replacing any previous current document of the context). `with Document(...) as doc:` additionally restores the previous current document on exit.
- `Document.open(path)` reads the text (`FileNotFoundError` and other `OSError`s propagate) and every file in `path.parent / "assets"` whose name matches `^[0-9a-f]{64}\.[a-z0-9]+$`, sends `open_document`, and becomes current. `path` is taken as given: a linked document file is read through its link. Its assets are read next to the link, where `save` writes them.
- `save(path)` sends `save_document` and writes its result in the order of file-format.md section 3.11, so every asset the save writes is in place before the file that names it, and a failed save leaves the previous file at `path`:
  1. When the result has assets, it creates the folder `path.parent / "assets"` unless it exists (never its parents). As in `Document.open`, `path` is taken as given: the assets of a linked document file go next to the link, not next to the file it points to ([ADR 0037](../adr/0037-save-checks-the-file-and-hosts-reach-the-assets-folder.md) decision 6). The CLI (cli.md section 2.3) and the desktop (desktop.md section 3.4 step 7) read them there too. When `assets` is a symbolic link to a folder, the save follows it like any folder of `path`: it writes into the folder the link points to and leaves the link as it is; a link that leads to no folder fails like a file in its place (`FileExistsError` for `assets`). It then writes each asset, in the result's order, to `assets/<name>`. It looks at the entry of that name with `os.lstat`, which does not follow a symbolic link. A regular file (`stat.S_ISREG`) whose size equals the asset's is read, and kept when its bytes equal the asset's: it is opened once with `os.open`, with `os.O_NOFOLLOW` and `os.O_NONBLOCK` where the platform has them, and read only when `os.fstat` of that descriptor shows the file the look saw (`os.path.samestat`). A file of another size is never opened. Any other entry (a regular file of another size or with other bytes, a symbolic link, whether or not it resolves, a pipe, or an entry that changed between the look and the read: removed, or replaced by a link, a pipe or another file) is replaced by the write, whose `os.replace` replaces the entry itself, never the file a link points to. A folder there fails the save with `IsADirectoryError` (`errno.EISDIR`) for `assets/<name>` before a temporary file is created, and stays as it is. A result without assets creates no folder.
  2. It writes the text to `path`, through the link when `path` is a symbolic link (below).
  3. It sends `mark_saved` with the returned revision.
- Every write is atomic: the bytes go to a new temporary file in the target's folder whose name starts with `.` and ends with `.tmp`, which is flushed with `os.fsync` and then moved over the target with `os.replace`. On macOS `os.fsync` flushes the file to the operating system but not the drive's cache, unlike the desktop's `File::sync_all` (ADR 0036). A read-only document or export file is refused before its temporary file is created (below). An asset's entry is not checked. Where a rename may replace a read-only file (Linux and macOS, where it needs write access to the folder only), a read-only file under an asset's name that holds other bytes is replaced (ADR 0037 decision 5). On Windows `os.replace` refuses that file (`PermissionError`, `[WinError 5] Access is denied`). The save fails at step 1 with the asset's entry as `filename`.
- **A linked document file** ([ADR 0037](../adr/0037-save-checks-the-file-and-hosts-reach-the-assets-folder.md) option (A), as the desktop's write, desktop.md section 3.4 step 4.1). The document write of step 2 looks at `path` with `os.lstat`. When `path` is a symbolic link (`stat.S_ISLNK`), the write first looks at the file through the link with `os.stat(path)`. The operating system follows the link for that look. Its own limits on following links apply: on Linux, `fs.protected_symlinks` (on by default in Ubuntu, Debian and Fedora) refuses a link in a sticky folder that everyone can write, such as `/tmp`, when another user owns the link. The look then raises `PermissionError` (`errno.EACCES`). The target of the write is then the file `os.path.realpath(path, strict=True)` names. `realpath` reads each link itself with `os.lstat` and `os.readlink`. The operating system's limits never apply to that. The write therefore checks that the target is the file the look saw (`os.path.samestat` of the look and of `os.stat` of the target). When it is another file (a link on the way changed between the two), the step fails with an `OSError` with `errno.ESTALE` and `os.strerror(errno.ESTALE)` as its text (`Stale file handle` on Linux) before a temporary file is created. Every link of a chain is followed (a link to a link), and so is every link in the folders on the way. The temporary file goes in that file's folder, and `os.replace` replaces that file. The link stays as it is: the same entry, pointing at the same path. When `path` is not a link, does not exist, or cannot be looked at, the target is `path` itself. Any error comes from the write. A link that leads to no file (its chain ends at a missing entry, or loops) fails the step before a temporary file is created, with the error of the look: `FileNotFoundError` when the entry it names is missing (also when that entry's folder exists), and an `OSError` for a loop of links (`errno.ELOOP` on Linux and macOS). Nothing is created where the link points. The link stays as it is. A link that leads to a folder is written like a folder at `path` (tests 101 (a) and 103 (a)): the temporary file goes in that folder's parent, `os.replace` fails (`IsADirectoryError` on Linux and macOS), the temporary file is removed, the folder is unchanged, and the error names the link. The rest is the atomic write above, with the permissions of the next item. An asset's entry is never written through a link: the entry under an asset's name is replaced itself (step 1). The `assets` folder is the one next to `path` as given (step 1 follows it when it is a link to a folder). In `_files.py`, `write_through_link(path, data)` is this write and `write_atomic(path, data)` the write of an asset's entry.
- **Permissions of the document and export files.** On Linux and macOS (`os.name == "posix"`), the write of step 2 and of an export file (3.7) keeps the permissions of the file it replaces, as the desktop (desktop.md section 3.4 step 4.3) and the CLI (cli.md section 3.7) do. When the target (the file a link points to, or `path` itself) is an existing regular file, the temporary file is created with the target's permission bits (`stat.S_IMODE` of `os.stat`). `os.fchmod` then sets them on it exactly, before any byte is written. The umask can narrow the first, never the second. A new target, a target that cannot be looked at, and an asset's entry get the default permissions (`0o666` less the umask). On Windows every new file gets the default attributes. A read-only target is never replaced (next item). On every host the new file belongs to the user who saved it. A rename puts a new file in the old one's place.
- **A read-only document or export file** ([ADR 0037](../adr/0037-save-checks-the-file-and-hosts-reach-the-assets-folder.md)'s second amendment of 2026-11-04, option (a), the owner's decision of 2026-11-05; open issue 12). Once the target is known (the file a link points to, or `path` itself), the write of step 2 and of an export file (3.7) looks at it with `os.stat`, before the temporary file is created. When the target is a regular file with no write bit set (`stat.S_IMODE(status.st_mode) & 0o222 == 0`), the write raises `PermissionError` with `errno.EACCES` and `os.strerror(errno.EACCES)` as its text (`Permission denied`), as Python's own `open(path, "w")` does. The file keeps its contents and its permissions. The check reads the permission bits. It holds for every user, root included, although `open()` lets root write such a file. It runs on every OS. On Windows, `os.stat` gives a file with the read-only attribute the mode `0o444`. The same check refuses it before anything is written. Without the check, `os.replace` refuses such a file there anyway (`PermissionError`, `[WinError 5] Access is denied`), but only after the temporary file was written. A target that is missing, is not a regular file or cannot be looked at is not refused here: any error comes from the write (a folder fails at `os.replace`, as above). For the document, the refusal comes at step 2, after step 1 wrote the assets, as every failure of step 2 does. The desktop refuses at the same point (desktop.md section 3.4 step 4.2). The assets left behind are valid by their names (file-format.md section 3.11). The failure is reported like any other (next item): `filename` is `str(path)`, the link as given for a linked file, and `filename2` is None. An asset's entry is not checked. On Linux and macOS a read-only file under an asset's name that holds other bytes is replaced (ADR 0037 decision 5). On Windows `os.replace` refuses it (`PermissionError`, `[WinError 5] Access is denied`). The save fails at step 1 with the asset's entry as `filename`. The CLI and the desktop refuse a read-only file too (cli.md section 3.7 step 2, desktop.md section 3.4 step 4.2).
- The first step that fails (creating the folder, looking at or reading an existing entry for step 1, or a write) raises an `OSError` of the failure's class (for example `IsADirectoryError`), with its `errno` and `strerror` and the file or folder being written as its only file name, never the temporary file: `filename` is `str(path)`, `str(path.parent / "assets")` or `str(path.parent / "assets" / name)`, and `filename2` is None, so `str(error)` is `[Errno <n>] <strerror>: '<filename>'` (the `repr` of `filename`). `path` is always the path as given. A failure of the write through a linked document file names the link, never the file it points to, as the desktop does (desktop.md section 3.4 step 3). That holds for a link that leads to no file too. A failure that carries no file name of its own (a failed `os.write` or `os.fsync`, for example on a full disk) is raised the same way. The temporary file is removed, nothing after the failure is written, files already written stay, and no `mark_saved` is sent, so the document stays unsaved. A save never changes or deletes any other entry in `assets/`. A referenced asset the engine does not hold (the document was opened without it) is not written: it stays missing (`asset_missing`), and an entry of its name is left as it is.
- `to_text()` returns `save_document`'s text. `close()` sends `close_document`; later use of the document or its parts raises `PartsmithError("This document is closed.")`.
- The document keeps the latest `document_changed` snapshot and `recomputed` statuses from response events; properties read them without extra requests.
- `current_document()` creates `Document()` when the context has none.

### 3.2 Values, units and expressions

- **Rendering a value to expression text.** `int` (not `bool`) renders as `str(value)`. `float`: non-finite raises `ValueError`; integral with magnitude below 2^53 renders as the integer (`40.0` becomes `40`); otherwise `repr(value)` (`0.1`, `1e-05`). `Expr` renders as its `source`. `str` is used verbatim as expression text. `bool` and other types raise `TypeError`.
- **Units.** `mm`, `cm`, `meter`, `inch`, `deg`, `rad` are `Expr`s rendering alone as `1 mm`, `1 cm`, `1 m`, `1 in`, `1 deg`, `1 rad`. A number times a unit, in either order, renders as `<number> <unit>` (`2*mm` is `2 mm`, `1.5*inch` is `1.5 in`). Dividing a unit expression by a number, or any other arithmetic, follows the operator rules below.
- **Operators.** `+`, `-`, `*`, `/`, `**` (rendered `^`), unary `-` and `+` build expressions. Binary operators render with one space on each side. Precedence from low to high: `+ -`, `* /`, unary minus, `^`; quantity literals, names and numbers are atoms. An operand is parenthesized when its precedence is lower than the operator's, and the right operand of `-`, `/` and the left operand of `^` also when it is equal. Unary `+` renders its operand unchanged. Examples: `2 * wall` is `2 * wall`; `(wall + 1) * 2` is `(wall + 1) * 2`; `wall - (a - b)` keeps its parentheses; `-wall ** 2` is `-wall ^ 2`; `wall ** 2` is `wall ^ 2`.
- **`printer`.** Attribute access builds dotted names (`printer.fit.slip` renders `printer.fit.slip`). `printer` itself is not an expression (`TypeError` when used as a value); names starting with `_` raise `AttributeError`.
- **Parameters.** `param` renders `value`, generates an id (3.11) unless given, sends `apply_edits` (label `param`) with `add_parameter` at the end of the list, and returns a `Param` that renders as its name. If the `recomputed` event reports an error for the parameter, the edit is undone and `ExpressionError` is raised with the evaluator's message. `Param.set` sends `update_parameter` with the same rule. `Param.value` is the evaluated value in internal units.
- **Document units.** `Document.set_units(units, keep_sizes=False)` sends `set_document_units {doc, units, keep_sizes}` (engine.md section 3.25), one edit labeled `Change units to <units>`, and returns the result's `kept`: how many expressions and parameters that were numbers without a unit got the old unit appended (`20` becomes `20 mm`), so with `keep_sizes=True` no size changes, and without it those numbers take the new unit. Raw numbers that Python converts (below) are in the document units in force when the call is made. `units` is one of `mm`, `cm`, `m`, `in` (model.md), else `ValueError`.
- **Problems an edit starts.** After `Param.set`, `Document.set_units`, `Document.import_step`, `rollback` and the `printer` setter, Python emits one `PartsmithWarning` (3.5, section 4) for each warning or error message of severity warning or error that the edit added: one whose feature, code and field were not in the statuses before the edit. Its `cause` is the diagnostic's cause line, which names the edit (engine.md section 3.21), and is None for the messages of the import that `Document.import_step` adds, which has no earlier build (section 4); the edit itself is kept.
- **Raw geometry numbers.** Sketch coordinates, entity radii and angles, and other params the registry stores as plain numbers are converted by Python: a plain length number is in document units and is multiplied by the exact unit factor (mm 1, cm 10, m 1000, in 25.4); a plain angle number is in degrees and is converted to radians. A **quantity literal** (an `Expr` built as `number * unit`) is converted locally by its unit's factor (`5*mm` is exactly 5, `1.5*rad` exactly 1.5). Any other `Expr`, and a `str`, is evaluated through the engine (`evaluate`) and the internal value is stored; it does not stay parametric. Expression-typed params (sizes, distances, radii of features, constraint values) store the rendered text and stay parametric.
- **Unitless numbers** (since M2 item 14, [ADR W2-2C-2](../adr/W2-2C-2-python-names-of-the-curves-and-points-of-splines.md)). A field the record stores as a plain number without a unit (a hyperbola's `start_parameter` and `end_parameter`, a conic's `rho`, a spline's `knots` and `weights`) takes an `int` or a `float`, not a `bool`, and stores it as given, as JSON writes that number. Any other value, an `Expr` or a `str` included, raises `TypeError("<Name>() <argument> takes a number, got <type>.")`, with `<Name>` the constructor as called (`Conic`, `Spline.control`), `<argument>` the argument's name and `<type>` the value's type name (`str`, `Expr`); an item of `knots` or `weights` names the list (`knots`). A non-finite number raises `ValueError` as for any raw number. `degree` takes an `int`, not a `bool`, else `TypeError("<Name>() degree takes an integer, got <type>.")`. A parabola's parameters are lengths and an elliptical arc's angles are angles: they convert as the raw numbers above.

### 3.3 Parts and the default operation

- `Part(...)` generates an id unless given and sends `add_body` at the end of `Document.bodies` (label `Part`). Optional fields that equal their defaults are omitted from the record.
- `with part:` makes it the current part; nested blocks stack; exiting restores the previous part.
- Solid feature functions target `part`, else the current part, else raise `PartsmithError("<function>() needs a part: call it inside 'with Part(...)' or pass part=...")`.
- **Default `op`.** For `extrude`, `revolve` and the primitives (the `BodyOp` features): `"new"` when no feature already in the document's timeline targets the part's body (regardless of suppression or status), else `"join"`. Code generation uses the same static rule, so omitting `op` is exact. This holds because a body whose earlier writers all failed, are suppressed or are rolled back is empty when the feature builds, so `new` builds on it (features.md 3.5). `boolean` defaults to `"cut"`.
- `Part.volume()`, `area()`, `center_of_mass()` and `bounding_box()` send `measure` with the body target at the current state; a part without geometry raises `EngineError` with code `body_empty`. A part without volume (engine.md section 3.11), such as one imported from a STEP file whose solid stayed invalid after repair, is measured like any other, so `volume()` gives its volume (0 up to rounding), and `area()` and `bounding_box()` give theirs; its measurement has no center of mass, so `center_of_mass()` raises `PartsmithError` (section 4) with the message `Part.center_of_mass(): Body '<name>' has no volume, so it has no center of mass.`, `<name>` being the part's name. The import's warning, which `Document.import_step` emits (3.2), says why the part has no volume (engine.md section 3.11), so this message does not repeat it.

### 3.4 Sketches

- Calling an entity, shape or constraint constructor outside a `with Sketch(...)` block raises `PartsmithError("<Name>() must be called inside 'with Sketch(...)'.")`. Calling a feature function inside an open sketch block raises `PartsmithError("Finish the sketch before calling <function>().")`.
- Entities and constraints are collected in creation order. On normal exit of the block, Python sends one `apply_edits` (label `Sketch`) with `add_feature` of type `sketch` holding the plane, entities and constraints. If the block raised, nothing is sent.
- **Plane.** `Plane.XY`, `Plane.XZ`, `Plane.YZ` give the origin planes; a `DatumPlane` gives the datum reference; an `Element`, single-element `Selection` or `Ref` gives a face reference on its part's body (`{"kind": "face", "body", "face", "fallback", "fallback_frame"}`, [features/sketch.md](features/sketch.md) section 2), whose `face` is the element's full reference (3.6). Without `fallback`, an `Element` or `Selection` stores the element's `fallback` (its placement in body coordinates, engine.md section 3.9) with `fallback_frame` `"body"`, as every host's attach does. With `fallback`, the given placement is stored with `fallback_frame` as given: `"body"` is written as is, while `"world"` and `None` write no `fallback_frame` (world coordinates, the meaning of documents written before format version 2); any other value raises `ValueError`, and so does `fallback_frame` without `fallback`, since it names the frame of the given placement. A `Ref` requires `fallback` and `part=`, the face's body. A non-planar face raises `SelectionError("A sketch needs a flat face; the selected face is <surface>.")`; a selection with more than one element raises `SelectionError("Expected exactly one face, got <n>.")`.
- `Point`, `Line`, `Circle`, `Arc` create one entity each with the given geometry (raw numbers, 3.2). They add no constraints, except that `Circle` and `Arc` whose radius is a `str` or an `Expr` other than a number or a quantity literal (a `Param`, an arithmetic expression, an `expr()` result) add a driving `Radius` constraint with that expression after the entity, placing the geometry at the evaluated value. So `Circle(wall)` follows the parameter, while `Circle(5)` and `Circle(5*mm)` add nothing.
- `Rectangle(width, height, center=(cx, cy))` creates 4 lines counter-clockwise from the bottom-left corner: bottom `(x0, y0)` to `(x1, y0)`, right to `(x1, y1)`, top to `(x0, y1)`, left back to `(x0, y0)`, where `x0 = cx - w/2`, `x1 = cx + w/2`, `y0 = cy - h/2`, `y1 = cy + h/2` with `w` and `h` the evaluated sizes. It adds, in order: 4 `Coincident` (bottom end with right start, right end with top start, top end with left start, left end with bottom start), `Horizontal(bottom)`, `Horizontal(top)`, `Vertical(right)`, `Vertical(left)`, `HorizontalDistance(bottom.start, bottom.end, width)`, `VerticalDistance(right.start, right.end, height)`. The sketch has 2 degrees of freedom from a rectangle (its position).
- Since M2 item 14 ([ADR W2-2C-2](../adr/W2-2C-2-python-names-of-the-curves-and-points-of-splines.md)): `Ellipse`, `EllipticalArc`, `Parabola`, `Hyperbola` and `Conic` create one entity each with their arguments as its record's fields, in its field order (sketch.md section 2.12), raw numbers per 3.2. They add no constraint, whatever their arguments: an `Expr` or a `str` radius is evaluated and stored as a number, unlike `Circle`'s (above). Their `PointRef` attributes render as `<entity id>.<role>` and are the roles of sketch.md section 3.20.1.
- `Spline.through(points, ...)` creates a `fit_spline` and `Spline.control(poles, ...)` a `bspline` whose `points` or `poles` are the ids of the given `Point` objects, in order. Each item must be a `Point` created in the same open sketch block, else `TypeError("Spline.through() takes Point entities of this sketch; got <type>.")` (or `Spline.control()`), with `<type>` `PointRef` for a role such as `line.end`, `tuple` for coordinates, and so on; a `Point` of another sketch raises `ValueError("Spline.through() takes points of this sketch; Point '<id>' belongs to another sketch.")`. `Spline.fixed(poles, ...)` creates a `fixed_spline` whose `poles` are the given coordinates (raw lengths, 3.2). Python creates no point of its own. `degree=None` stores `min(3, len(poles) - 1)`; `knots=None` stores the knots of the control point spline tool for that degree, pole count and `periodic` ([ADR 0078](../adr/0078-fit-spline-interpolation-and-spline-tool-defaults.md) decision 3, sketch.md section 3.21.1): `degree + 1` zeros, then `1, 2, ..., len(poles) - degree - 1`, then `degree + 1` copies of `len(poles) - degree` when open, and `0, 1, ..., len(poles)` when periodic; `weights=None` stores no `weights`; `periodic=False` stores no `periodic`. The sketch crate checks the rest when the block ends (sketch.md section 3.20.8): too few points, knots that do not fit, a pole named twice. A failure there raises `FeatureError` with its message, as any invalid sketch does. A closed spline has no `start` or `end` (sketch.md section 3.20.1): its `.start` is still a `PointRef`, and a constraint on it fails the same way, with `InvalidPointRole`'s message. `Spline(...)` called directly raises `TypeError("Spline() is made with Spline.through(), Spline.control() or Spline.fixed().")`.
- `Polygon(p0, ..., pn)` needs at least 3 points (`ValueError` otherwise) and creates lines `p_i` to `p_(i+1 mod n+1)` with one `Coincident` per corner (line `i` end with line `i+1` start). No dimensions.
- Constraint constructors map one to one onto sketch.md's constraint types and forms: `Coincident` to `coincident` (`points`), `PointOn` to `point_on_object`, `Horizontal` and `Vertical` to their `line` or `points` forms, `Parallel`, `Perpendicular` and `Collinear` (`lines`), `Tangent`, `Equal` and `Concentric` (`curves`), `Midpoint` (`point`, `line`), `Symmetric` (`points`, `line`), `Fix` (`target`), `Distance` (`points`, point and `line`, or `line`), `HorizontalDistance` and `VerticalDistance` (`points` or `line`), `Radius` and `Diameter` (`curve`), `Angle` (`lines`). Values follow 3.2; `driving=False` makes a reference dimension.
- **Reserved references.** `Sketch.ORIGIN`, `Sketch.X_AXIS` and `Sketch.Y_AXIS` are sketch.md 3.16's reserved references: the sketch's own origin and axes, which follow the sketch plane (on `Plane.YZ` the sketch x axis is the model Y axis), unlike the model axes `Axis.X` and `Axis.Y`. `Sketch.ORIGIN` is accepted wherever a constraint takes a point and is stored as `"origin"`; `Sketch.X_AXIS` and `Sketch.Y_AXIS` are accepted wherever a constraint takes a `Line` (alone or as a `Curve`) and are stored as `"x_axis"` and `"y_axis"`; `Distance(point, Sketch.X_AXIS, value)` is the point-to-line form. They are constants, not entities: they create nothing, belong to no sketch, and are not in `partsmith.__all__`. Their `repr` is their name (`Sketch.ORIGIN`). A use sketch.md 3.16 rejects, such as `Equal(Sketch.X_AXIS, line)` or `Fix(Sketch.Y_AXIS)`, is stored as written, and the sketch fails validation like any invalid sketch: adding it raises `FeatureError` with the sketch crate's `ReservedMisuse` message (3.5).
- After the sketch is added, `Sketch.dof`, `status` and `regions()` read the `sketch_solved` event of that feature. A sketch whose feature status is `error` is undone and raises `FeatureError` like any feature (3.5).

### 3.5 Features

- Each feature function builds a feature record and sends one `apply_edits` (label = the function name) with `add_feature` at the end of the timeline. Params are mapped as in the table below; `Value`s render per 3.2; element arguments compile to references (3.6); `Part` arguments become body ids; `Sketch`, `DatumPlane` and `Feature` arguments become feature ids; region arguments become `RegionRef` values (`{"key", "fp", "outline"}`, `outline` only when the `Region` has one).
- After the response, Python reads the feature's status from `recomputed`:
  - `error`: Python sends `undo` (so the document no longer contains the feature) and raises `FeatureError` for the feature's error message (section 4), whose `feature_type` is the type.
  - `warning`: Python emits one `PartsmithWarning` (section 4) per message of severity warning, in order, with `warnings.warn` at the stack level of the user's call, and keeps the feature.
  - any other status, including `ok` with info notices only: the feature is kept silently. Info notices are never emitted; `Feature.messages` lists them.
- Element arguments must not be empty (`SelectionError("<function>() needs at least one <kind>; the selection is empty.")`) and must have the kind the parameter needs (`SelectionError("<function>() takes edges, got faces.")`). `Ref` literals carry no kind and are accepted as given.
- `extrude` and `revolve` without `regions` use every region of the `profile` sketch in the order of its `sketch_solved` event; `regions=[...]` selects those regions of that sketch, in the given order (a `Region` whose `fp` is `None` takes the fingerprint of the region with its key in the current solve; an unknown key raises `ValueError`). For `extrude`, exactly one of `distance`, `through_all=True` and, since M2, `through_all_both_ways=True`, `end_face`, `end_body` and `end_vertex` must be given (`ValueError` otherwise).
- **Options of the GUI** ([ADR 0048](../adr/0048-python-keywords-gui-round-trip-and-python-budgets.md)). Each keyword below is the GUI field's label in snake case (the feature specs' manifests), so every option the inspector offers for a built-in feature has a Python form (technical design section 10), except `import`, which has none (below). Python checks the combinations before it sends anything, so a `ValueError` here leaves the document unchanged:
  - `extrude(..., opposite_distance=...)` makes a two-sided extent (features/extrude.md, field Opposite distance): `distance` along the extrude direction and `opposite_distance` against it, each at least 0 and not both 0, which the feature checks. `opposite_distance=0` is stored as given, a two-sided extent with `"opposite_expr": "0"`, never as a one-sided one. `extrude` checks its extent arguments in this order and raises the first that fails: (1) exactly one of `distance` and `through_all=True`, and since M2 `through_all_both_ways=True`, `end_face`, `end_body` and `end_vertex` (`ValueError("extrude() needs exactly one of distance, through_all=True, through_all_both_ways=True, end_face, end_body and end_vertex.")`, until M2 `ValueError("extrude() needs exactly one of distance and through_all=True.")`); (2) not both `symmetric=True` and `opposite_distance` (`ValueError("extrude() takes symmetric=True or opposite_distance, not both.")`), a pair that no distance makes valid; (3) `symmetric=True` needs `distance` (`ValueError("extrude() symmetric=True needs a distance.")`); (4) `opposite_distance` needs `distance` (`ValueError("extrude() opposite_distance needs a distance.")`, which is what `through_all=True` with `opposite_distance` gets). Since M2 item 17 ([ADR 0085](../adr/0085-extent-records-of-extrude-and-revolve.md) decision 7) three rules follow: (5) `taper_angle` only with `distance` (not `symmetric=True` or `opposite_distance`), `through_all=True`, `end_face`, `end_body` or `end_vertex`, the extents whose record has a `taper` key (`ValueError("extrude() taper_angle cannot be used with symmetric=True, opposite_distance or through_all_both_ways=True.")`); (6) not both `start_offset` and `start_face` (`ValueError("extrude() takes start_offset or start_face, not both.")`); (7) neither of them with `through_all_both_ways=True`, which starts on the sketch plane (`ValueError("extrude() through_all_both_ways=True starts on the sketch plane and takes no start_offset or start_face.")`, features/extrude.md's `StartNotAllowed`). So `extrude(sketch, opposite_distance=10)` fails rule 1, and `extrude(sketch, symmetric=True, opposite_distance=10, through_all=True)` rule 2. The element arguments convert after these checks (3.6): `end_face` and `start_face` take one face and `end_vertex` one vertex, an `Element` or a `Selection` of one element of that kind, checked by the kind rule above first and then by the count (`SelectionError("Expected exactly one face, got <n>.")`, or `vertex`), whose part's body goes into the record beside its full reference; a `Ref` needs `part=` (`ValueError("extrude() end_face=Ref(...) needs part=, the part the face belongs to.")`, or `start_face`, or `end_vertex` with "the vertex"). The checks the record's values need (a face that is not planar or cylindrical, a taper up to a body, a target never reached) are the feature's, and come back as `FeatureError` (features/extrude.md section 4).
  - `revolve(..., opposite_angle=...)` makes a two-sided extent and `revolve(..., symmetric=True)` a symmetric one (features/revolve.md, since M2 item 17): `angle` in the revolve's sense and `opposite_angle` against it, or `angle` in all, half each way. `revolve` checks in this order: (1) not both `symmetric=True` and `opposite_angle` (`ValueError("revolve() takes symmetric=True or opposite_angle, not both.")`); (2) `symmetric=True` needs `angle` (`ValueError("revolve() symmetric=True needs an angle.")`); (3) `opposite_angle` needs `angle` (`ValueError("revolve() opposite_angle needs an angle.")`). `opposite_angle=0` is stored as given, a two-sided extent.
  - `chamfer(..., second_distance=...)` makes a two-distance chamfer (features/chamfer.md, fields Second distance and Flip): `distance` on the first face of each edge's stored reference and `second_distance` on the other; `flip=True` swaps them and needs `second_distance` (`ValueError("chamfer() flip=True needs a second_distance.")`). `second_distance` equal to `distance` is stored as given, as two distances.
  - `linear_pattern(..., reverse=True)` sends the copies against the first direction, and `second_reverse=True` against the second (features/linear_pattern.md, fields Reverse and Second reverse); `second_reverse` needs `second` (`ValueError("linear_pattern() second_reverse=True needs second=(axis, count, spacing).")`).
- Generated code writes every built-in record in its dedicated form, these options included. It uses the generic `feature(...)` form only for `import` features (features/import.md), for types without a hook (plugins), and for records whose params do not validate or name something the generator has no variable for (3.8 rule 6, features.md section 3.11), such as a hole whose point is no longer in its sketch (`examples/hole/deleted-point`).

Mapping onto feature params (features/<type>.md). `AxisLike` values become features.md `AxisRef`s: `Axis.X`, `Axis.Y`, `Axis.Z` give `{"kind": "origin", "axis": "X"}` and so on, a `Line` of a finished sketch gives `{"kind": "sketch_line", "sketch", "line"}`, a straight edge `Element` gives `{"kind": "edge", "body", "edge", "direction"}`, a round face `Element` gives `{"kind": "face", "body", "face", "direction"}`, each with the element's full reference (3.6) and its `axis_direction` as `direction` (features.md section 2.5), and a `Ref` with `part` gives the edge form (the face form when its fingerprint text starts with a surface type) on that part's body, with `direction` only when the `Ref` has one; any other `Axis` raises `ValueError("Only Axis.X, Axis.Y, Axis.Z, sketch lines, straight edges and round faces can be used as axes.")`. `PlaneLike` values become `PlaneRef`s: origin planes, `DatumPlane`s (`{"kind": "datum", "feature"}`) and planar face `Element`s or `Ref`s with `part` (`{"kind": "face", "body", "face"}`). Where features.md and this table differ, features.md wins.

| Python | Feature type | Params set |
| --- | --- | --- |
| `extrude(profile, distance, regions, symmetric, opposite_distance, reverse, through_all, through_all_both_ways, end_face, end_body, end_vertex, taper_angle, start_offset, start_face)` | `extrude` | `body`, `profile` `{sketch, regions: [RegionRef]}`, `start` since M2 (`{"kind": "offset", "expr"}` with `start_offset`, `{"kind": "face", "body", "face"}` with `start_face`, else none), `extent` (`{"kind": "distance", "expr"}`, `{"kind": "symmetric", "expr"}`, `{"kind": "two_sides", "expr", "opposite_expr"}` with `opposite_distance` as `opposite_expr`, or `{"kind": "through_all"}`, and since M2 `{"kind": "through_all_both"}`, `{"kind": "up_to_face", "body", "face"}`, `{"kind": "up_to_body", "target"}` with `end_body`'s body, or `{"kind": "up_to_vertex", "body", "vertex"}`, each with `"taper"` last when `taper_angle` is given), `reverse` when true, `op` |
| `revolve(profile, axis, angle, regions, symmetric, opposite_angle, reverse)` | `revolve` | `body`, `profile` (as for `extrude`), `axis` (`AxisRef`), `extent` (`{"kind": "full"}` when `angle` is `None`, else `{"kind": "angle", "expr"}`, and since M2 `{"kind": "symmetric", "expr"}` with `symmetric=True` or `{"kind": "two_sides", "expr", "opposite_expr"}` with `opposite_angle` as `opposite_expr`), `reverse` when true, `op` |
| `fillet(edges, radius)` | `fillet` | `body`, `edges` (references), `radius` |
| `chamfer(edges, distance, second_distance, flip)` | `chamfer` | `body`, `edges`, `distance`: `{"kind": "equal", "expr"}`, or with `second_distance` `{"kind": "two_distances", "expr", "second_expr"}` with `second_distance` as `second_expr` and `"flip": true` when `flip` |
| `shell(faces, thickness)` | `shell` | `body`, `thickness`, `remove_faces` (omitted when `faces` is `None`: a closed hollow) |
| `hole(points, diameter, depth, counterbore, countersink, tip_angle, reverse)` | `hole` | `body`, `sketch`, `points` (point addresses; a `Sketch` argument gives all its point entities in stored order), `diameter`, `hole_type` (simple, counterbore with diameter and depth, or countersink with diameter and angle), `extent` (through all when `depth` is `None`, else to `depth`), `tip_angle` when given, `reverse` when true |
| `box`, `cylinder`, `sphere`, `cone`, `torus` | same name | `body`, the size params (`size` as `[length, width, height]` for a box; `radius`, `height`, `bottom_radius`, `top_radius`, `major_radius`, `minor_radius` as named), `plane` (`PlaneRef`) when not `Plane.XY`, `position` when not zero, `op` |
| `boolean(tools, op, keep_tools)` | `boolean` | `target` (the part's body), `tools` (body ids), `op`, `keep_tools` when true |
| `mirror(plane, into)` | `mirror` | `body`, `plane` (`PlaneRef`); `op` `new` and `target` exactly when `into` is given, neither otherwise (join, the default) |
| `linear_pattern(direction, count, spacing, reverse, second, second_reverse, into)` | `linear_pattern` | `body`, `direction` `{axis, count, spacing}` with `"reverse": true` when `reverse`, `second_direction` `{axis, count, spacing}` when `second` is given, with `"reverse": true` when `second_reverse`; `op` `new` and `target` exactly when `into` is given |
| `circular_pattern(axis, count, angle, reverse, into)` | `circular_pattern` | `body`, `axis`, `count`, `angle`, `reverse` when true; `op` `new` and `target` exactly when `into` is given |
| `datum_plane(base, offset, flip)` | `datum_plane` | `base` (`PlaneRef`), `offset`, `flip` when true |
| `move(part, translate, rotate)` | `move_body` | `body`, `translation`, `rotation` `{axis, angle}` when given |
| `split(plane, into, flip)` | `split_body` | `body`, `plane`, `flip` when true, `target`: the part's body when `into` is a `Part`, a new part with that name when it is a `str`, omitted when `into` is `None` (the other side is discarded) |
| `feature(type, **params)` | `type` | `params` exactly, converted to JSON (3.8 rule 9) |

### 3.6 Selectors

- `faces(of)`, `edges(of)` and `vertices(of)` send `list_elements` for the part (`of`, else the current part, else `SelectionError("faces() needs a part: call it inside 'with Part(...)' or use part.faces().")`) and return its elements of that kind in element-table order (sorted by name). For a `Feature`, `faces()` keeps faces whose name starts with `<feature id>/`. Selections are evaluated eagerly at the time of the call, at the document's current state.
- The coordinate of an element along an axis is `dot(centroid - axis.origin, axis.direction)`.
- `max(axis)` keeps elements whose coordinate is at least the maximum minus 1e-6 mm; `min(axis)` at most the minimum plus 1e-6 mm. `top()` is `max(Axis.Z)`; `bottom()` is `min(Axis.Z)`.
- `parallel_to(axis)`: faces that are planar with `|normal × d| <= 1e-9`; edges that are lines with `|direction × d| <= 1e-9`. `perpendicular_to(axis)`: planar faces with `|normal · d| <= 1e-9`; line edges with `|direction · d| <= 1e-9`. Vertices raise `SelectionError`.
- `planar()` and `cylindrical()` keep faces by surface; `lines()` and `circles()` keep edges by curve (arcs are circles). Applied to another kind they raise `SelectionError("<filter>() applies to <kind>s; this selection has <kind>s.")`.
- `longest()` and `shortest()` keep edges whose length is within 1e-6 mm of the maximum or minimum; `largest()` and `smallest()` keep faces whose area is within 1e-6 mm² of the maximum or minimum.
- `sort_by(axis)` sorts by coordinate, ties by name. `filter(predicate)` keeps elements for which it returns true. All filters keep the existing order and return empty selections for empty input.
- `faces()`, `edges()` and `vertices()` on a selection return the union of adjacent elements of that kind (from `adjacent`; faces of vertices go through their edges, vertices of faces through their edges), sorted by name.
- Indexing with an integer returns an `Element` (`IndexError` when out of range); slicing returns a `Selection`. Indexing a `Selection` of more than one element with an integer (`edges()[3]`, `faces()[-1]`) also emits a `PartsmithWarning` with `code` `selection_index` at the stack level of the user's line: `<selector>()[<index>] picks <a or an> <kind> by its position in the list, which can change when anything before it changes. Select it by what it is, for example <example>.`, with `<selector>` the selector of the elements' kind (`faces`, `edges` or `vertices`), `<index>` the integer given and `<example>` `edges().top().parallel_to(Axis.X)` for edges, `faces().top()` for faces and `vertices().top().min(Axis.X)` for vertices; for example `edges()[3] picks an edge by its position in the list, which can change when anything before it changes. Select it by what it is, for example edges().top().parallel_to(Axis.X).` Indexing a selection of one element, iteration, slicing and `len` do not warn.
- **Full references.** An element compiles to the full reference a pick of it stores (`Reference::from_element`, with anchors and merged names, engine.md section 3.9), not to the short form `list_elements` gives: `Element.reference` is that reference, which Python requests with `pick_reference` the first time it is read, once per element and document revision, as a headless pick (`mesh_id` 0, `body` the element's part's body, and `index` the element's position among the elements of its kind of that body in `list_elements` order at the current revision; engine.md section 3.9 refuses a headless pick without `body` with `stale_pick`). When the element's name is no longer in its body at the current revision, `Element.reference` is the short reference it was listed with. So a script stores what a click on the same element in the UI stores, and its references keep their meaning when a later edit splits a face (corpus R08).
- When a selection is passed to a feature, each element contributes its `reference` in selection order; duplicates (same `q` and `fp`) are kept once at their first position.

### 3.7 Export, import and checks

- All export functions require parts of one document (`ValueError("All parts must belong to the same document.")`) and at least one part. They send `export` with `bodies` set to the parts' ids, `tolerance` when `chord` or `angle` is given (`angle` in degrees, converted; the missing value from the standard tolerance), and `orientation` as a `matrix` composed from `rotate` (each `(axis, degrees)` rotation applied after the previous ones about fixed model axes; axes must be `Axis.X`, `Axis.Y` or `Axis.Z`) when `rotate` is non-empty.
- The single engine file is written to `path` and `[Path(path)]` is returned, except for `export_stl` with `per_part` (one file per part; 3MF, OBJ and STEP always write one file): then `path` is a directory (created with parents), each engine file is written inside it under its engine name, and the paths are returned in body order. Each file is written atomically as in 3.1 (flushed, then moved over the target with `os.replace`). A file that is a symbolic link is written through it, as a linked document file is (3.1): the file it points to is replaced, and the link stays as it is. A link that leads to no file or to a folder fails that file's write. The file a write replaces keeps its permissions (3.1). A read-only file is refused before anything is written to it (3.1). The returned paths are the paths as given, links included. A failed write raises an `OSError` as in 3.1 whose `filename` is the file being written as given (`str(path)`, or with `per_part` `str(path / <engine name>)`), never the file a link points to or a temporary file, and whose `filename2` is None; files written before it stay and nothing after it is written. Engine warnings become `PartsmithWarning`s.
- `Document.import_step(path, name=None)` reads the file and sends `import_step`; it returns the new part, which holds every solid of the file, and warns about the problems the import starts (3.2), such as a solid that stayed invalid after repair (`import_warning`, features/import.md section 4).
- `Document.add_asset(path)` (since M2, [ADR 0064](../adr/0064-assets-added-to-an-open-document-and-named-by-the-core.md)) adds a STEP or font file to the document's assets without a record. The kind comes from the file name's extension, compared without case: `.step` and `.stp` give `step`, `.ttf` gives `ttf` and `.otf` gives `otf`. Any other name raises `ValueError("add_asset(): {path} is not a STEP or font file. Partsmith adds .step, .stp, .ttf and .otf files.")`, with `{path}` the path as given, before the file is read. Then it reads the file (`FileNotFoundError` and other `OSError`s propagate), sends `add_assets` with one entry of that kind and no name, and returns the result's `name`. The recipe, the undo history and the dirty state do not change. A record then names the asset, for example `feature("import", body=part.id, asset=name, op="new")`, which builds once the asset is there. `save` writes an asset only while a record reads it (3.1).
- `Document.check(...)` sends `analyze_print` with `printer`, an orientation (`face_down` with the element's part body and reference, else the `rotate` matrix, else `as_modeled`; giving both raises `ValueError`), and the parts' ids, then returns a `PrintReport` built from the `print_health` event: `health` and `label` from its summary, and every finding of every body's report in body order, then check order, then the check's own order, with `location` the center of the finding's bounds or its point. A finding's `suggestion` is None when the protocol finding has none, or has a split without planes, which has no words (print.md section 3.12); otherwise it is a `Suggestion` with the protocol suggestion's `kind`, its planes as a tuple of `SplitPlane`s in order (empty for a drain hole), its `at` as a tuple (None for a split), and `text` worded from them as print.md section 3.12 says, in millimeters with `len` of print.md section 3.9.0 (`f"{value:.3f}"` with trailing zeros and a trailing `.` removed and `-0` written `0`), so a script prints the same words as `partsmith rebuild --checks` (cli.md 3.3). Every field of `Suggestion` and `SplitPlane` is hashable, so a `Finding` stays hashable. `Suggestion` and `SplitPlane` are importable from `partsmith.reports` and are kept out of `partsmith.__all__`, so that 2.3, test 77 and the names code generation reserves (3.8 rule 7, which the engine's `export_python` holds) do not change.

### 3.8 Python code generation

`export_python` (engine.md 3.16) produces a script that, run with `run_code`, rebuilds the document exactly (3.9). Rules:

1. **Layout.** UTF-8, LF line endings, 4-space indentation, one trailing newline, no trailing spaces. Sections in this order, each separated by exactly one blank line and omitted when empty: since M2, the line `from pathlib import Path` when the document reads assets (rule 13); the import line `from partsmith import *`; the document line; since M2, the assets (rule 13); parameters; parts; the timeline; the rollback line. Inside the timeline, consecutive top-level statements and `with` blocks are not separated by blank lines.
2. **Document line.** `doc = Document(units="<units>")`, with `, printer="<id>"` appended when `printer` is set and the document stores no profile. When it stores one, `, printer=<mapping>` is appended instead: the stored profile as a dict literal on one line, keys in the written form's order, strings per rule 10, numbers in the canonical form of file-format.md section 3.3 (`250`, `0.15`, `0.7853981633974483`) and nested dicts for `bed` and `fit`. Rule 11 may put `printer=` on its own line. The dict itself is never split.
3. **Parameters.** One line per parameter in document order: `<var> = param("<name>", <expr>, comment="<comment>", id="<id>")`, with `comment` only when set.
4. **Parts.** One line per body in document order: `<var> = Part("<name>", material=..., color=..., visible=False, role="<role>", id="<id>")`, each keyword only when it differs from its default.
5. **Timeline blocks.** Each feature has a block part: its `body` param (`target` for `boolean`) for solid features; for features without a body, the block part of the next feature in the timeline that has a body, or none when there is none. Maximal runs of consecutive features with the same block part become one `with <part var>:` block; features without a block part are emitted at top level.
6. **Feature statements.** In timeline order, each feature is one statement in the form of the table in 3.5 (sketches are a `with Sketch(...) as <var>:` block containing their entities, then their constraints, in stored order, or `pass` when they have neither). Each built-in feature emits its dedicated form through its `Feature::python(params, names)` hook (features.md 2.10): the generator passes a `PythonNames` that supplies the document units, the variables of bodies, features, sketch entities and parameters, every region of a sketch in solved order (rule 9) and the default op of a body (3.3), and calls `Registry::python(record, names)`, which returns the hook's `PythonCall` with the trailing `name=`, `suppressed=True` and `id=` keywords appended, or the generic form when the type has no hook, the params do not validate or the hook returns `None`. The generator, not the hook, owns sketch `with` blocks (the `sketch` type has no hook) and variables (rule 7); it emits the registry's calls unchanged. Positional arguments follow the signature; then keyword arguments in signature order, each only when it differs from its default (`op` of `extrude`, `revolve` and the primitives per the static rule of 3.3; `op` of `boolean` defaults to `cut`); then `name="<name>"`, `suppressed=True` and `id="<id>"`, in that order, `id` always present. Feature types without a dedicated form (plugins, `import`), and records whose params do not fit their form (for example invalid params, 3.5), use the generic form `feature("<type>", <name/suppressed/id keywords>, <param>=<value>, ...)` from `Registry::python_generic` with every stored param in stored order; a param whose name is not a valid Python identifier, or is a keyword (`keyword.kwlist`; soft keywords such as `type` and `match` are ordinary identifiers), is passed through a trailing `**{"<name>": <value>}`.
7. **Variables.** A feature or sketch entity gets a variable (`<var> = ...`, or `as <var>` for sketches) only when a later statement refers to it; parameters and parts always get one. A name comes from the object's `name` field converted to snake case (lowercase; each run of characters outside `[a-z0-9]` becomes `_`; leading and trailing `_` removed; a result that starts with a digit or has a single character gets the prefix `<kind>_`); objects without a usable name get `<kind>_<n>`, where `<kind>` is `part`, `sketch`, `plane` (datum planes), the feature type for other features, or the entity type for entities (numbered per sketch), and `<n>` counts objects of that kind from 1 in emission order. Parameters use their name. A name that is a Python keyword or soft keyword, is in `partsmith.__all__`, is `doc`, or is already taken gets the first free suffix `_2`, `_3`, ...
8. **Expressions.** An expression param with source `s` is emitted as: a bare number when `s` is a short canonical number (below); `<number>*<unit>` when `s` is `<short canonical number> <unit>` with exactly one space and `<unit>` one of `mm`, `cm`, `m`, `in`, `deg`, `rad` (emitted as `mm`, `cm`, `meter`, `inch`, `deg`, `rad`); the parameter's variable when `s` equals a parameter name exactly; `s` itself when it matches `printer(\.[A-Za-z_][A-Za-z0-9_]*)+`; otherwise a string literal of `s`. A short canonical number matches `-?(0|[1-9][0-9]*)(\.[0-9]*[1-9])?`, is not `-0`, has at most 15 significant digits, and, when it has a fractional part, has magnitude at least 0.0001. These are exactly the texts that 3.2 renders back unchanged.
9. **Other values.** In dedicated forms: references are `Ref("<q>", "<fp>")`, followed by `anchors={...}` and `merged={...}` when the stored reference has them (dicts of lists of strings, keys and lists in stored order, strings per rule 10), and a list of references with one element is written as that element alone (lists of two or more as `[a, b]`); body ids become the part's variable; feature ids become the feature's variable; sketch points become `<entity var>.<role>` (or the point entity's variable), and the reserved references `origin`, `x_axis` and `y_axis` (3.4) become `Sketch.ORIGIN`, `Sketch.X_AXIS` and `Sketch.Y_AXIS`, so a sketch whose constraints use them is a `with Sketch(...)` block like any other; regions are `Region("<key>", "<fp>")` with the stored `RegionRef` texts, followed by `outline="<loop>"` when the stored region has one, and `regions=` is emitted only when the stored list differs from all of the sketch's regions (their references, in solved order); placements are `Placement((x, y, z), (x, y, z), (x, y, z))`; `AxisRef`, `PlaneRef` and sketch plane values are `Axis.X`, `Axis.Y`, `Axis.Z`, `Plane.XY`, `Plane.XZ`, `Plane.YZ`, a datum plane's variable, a sketch line's variable, or, for face and edge forms (including a sketch on a face), `Ref("<q>", "<fp>", part=<part var>)` with `anchors=` and `merged=` as above and, for an edge or face axis whose stored `AxisRef` has `direction`, `direction=(x, y, z)` with the three numbers in canonical JSON number form (a unit vector, never a length); a sketch on a face writes `fallback=Placement(...)` and then, when its plane stores `fallback_frame` `body`, `fallback_frame="body"`. Keywords follow the order of the `Ref`, `Region` and `Sketch` signatures (2.6, 2.8), each only when the stored value has it, so a reference picked before format version 2 is written exactly as before (features.md section 3.11). Raw numbers are written in canonical JSON number form (model.md), which is valid Python, except that raw angles are always written as `<number>*rad`, and in documents whose units are not `mm` raw lengths are written as `<number>*mm`; both are quantity literals, so 3.2's conversion is exact. In the generic form, every param value is written as a Python literal of its stored JSON, without substitutions: objects as `{"k": v}` with `": "` and `", "`, arrays as `[a, b]`, strings per rule 10, numbers in canonical JSON form, `true`, `false`, `null` as `True`, `False`, `None`.
10. **Strings.** Double-quoted; `\` and `"` are escaped with a backslash; `\n`, `\r`, `\t` are written as such; other characters below U+0020 and U+007F as `\xNN` (two lowercase hex digits, as Python's `repr` writes them); everything else literally (UTF-8), as in features.md 3.11.
11. **Line length.** When a statement on one line would exceed 88 characters including indentation (the limit features.md 3.11 uses), it is written with one argument per line, indented 4 spaces more than the statement, each followed by a comma, and the closing parenthesis on its own line at the statement's indentation. Nested calls are not split.
12. **Rollback.** When `rollback` is set, the last line is `rollback("<feature id>")`.
13. **Assets** (since M2, [ADR 0093](../adr/0093-export-to-python-in-the-app-and-assets-in-generated-scripts.md)). The assets a document reads are the names its valid records read (`Registry::dependencies` succeeds, whatever the record's status, suppressed and rolled-back records included), the names of engine.md section 3.14's missing assets rule whether the session holds them or not. For each, sorted by name in byte order and each once, the assets section has the statement `doc.add_asset(Path(__file__).parent / "assets" / "<name>")`, with `<name>` per rule 10. Rule 11 splits it, as every such statement is longer than 88 characters: the argument goes on its own line with a comma. A record that reads an asset keeps its stored form (the generic form of an `import`, rule 6). Run with `run_script`, or `run_code` with a `filename`, the script reads the `assets` folder beside that file. Run with `run_code` and no `filename` (`__file__` is `<string>`), it reads `assets` in the working directory. A missing file raises `FileNotFoundError` from `add_asset` (3.7) before any record names it. A document that reads no asset gets the script of M1, with no `pathlib` line.
14. **Curves of format version 3** (since M2 item 14, [ADR W2-2C-2](../adr/W2-2C-2-python-names-of-the-curves-and-points-of-splines.md)). Inside a sketch block, an entity of a new kind is one statement with its constructor (2.6): `Ellipse(center, major, minor_radius)`, `EllipticalArc(center, major, minor_radius, start_angle, end_angle)`, `Parabola(vertex, focus, start_parameter, end_parameter)`, `Hyperbola(center, major, minor_radius, start_parameter, end_parameter)` and `Conic(start, control, end, rho)`, all positional and in that order, then `construction=True` when stored and `id="<id>"`. A `bspline` is `Spline.control([<pole variables>])`, a `fit_spline` `Spline.through([<point variables>])` and a `fixed_spline` `Spline.fixed([<pole tuples>])`, followed by `degree=`, `knots=` and `weights=`, each only when the record differs from 3.4's default for its pole count, its `periodic` and, for `knots`, its stored degree, then `periodic=True` when stored, `construction=True` when stored and `id="<id>"`. Points and vectors are tuples of raw lengths, angles raw angles, and a parabola's parameters raw lengths (rule 9). A hyperbola's parameters, `rho`, knots and weights are numbers in canonical JSON form whatever the document units, and `degree` an integer. The point entities a spline names are written where they are stored, each with a variable (rule 7: the spline refers to it). A sketch with a `bspline` or `fit_spline` that names a point entity stored after it, which no block of statements can write in order, is written in the generic form (rule 6), as a record that names something the generator has no variable for. The point roles of the new kinds are written `<entity var>.<role>` (rule 9), such as `ellipse_1.major` and `bspline_1.start`. Variables of the new kinds are named after their entity type (rule 7): `ellipse_1`, `elliptical_arc_1`, `parabola_1`, `hyperbola_1`, `conic_1`, `bspline_1`, `fit_spline_1` and `fixed_spline_1`.

### 3.9 Round-trip test

For a canonical document text `T` whose features all build without an `error` status when the rollback marker is cleared, and whose assets, if it reads any, are files of a folder `F/assets` (since M2, rule 13 of 3.8; until M2, a `T` with an `import` feature was left out):

1. `code = export_python(T)`.
2. `docs = run_code(code, filename=str(F / "<stem>.py"))` creates exactly one document `D`, with any `<stem>`. A `T` that reads no asset may be run as `run_code(code)`.
3. `D.to_text() == T`, byte for byte.
4. `D.to_python() == code`.
5. Rebuilding `T` and `D` gives equal statuses and, per body, identical volume, area, bounding box and element counts.

For a script `S` written by hand: `D1 = run_code(S)`, `D2 = run_code(D1.to_python())`, and `D2.to_text() == D1.to_text()`.

CI runs the first form for every engine fixture, for the documents of test 86 (which hold every field file format version 2 adds), for every example that has a Python twin (since M2 those with an import too, `F` the example's folder), and for the documents the UI writes (`ui/e2e/fixtures/gui/`, saved by ui.md's E-160 and E-175 with random ids, starting values, picked references and axis directions, new-body targets, renames and imported STEP files, `F` that folder, delivery.md section 2.8). Since M2 CI also runs steps 2, 3 and 5 on the script the UI saved for each of those documents with Export to Python, in place of `code` (ui.md 3.18, E-160). Step 4 is left out for it: a script saved before a change to code generation still rebuilds its document. It runs the second form for every Python twin. An example is any `.ptsm` file under `examples/`, and its twin is the same path with `.py` (delivery.md section 2.8).

### 3.10 Mapping onto engine commands

| Python | Commands |
| --- | --- |
| `Document()` | `new_document` |
| `Document.open` | `open_document` |
| `param`, `Param.set` | `apply_edits` (`add_parameter`, `update_parameter`); `undo` on error |
| `Document.set_units` | `set_document_units` |
| `Part()` | `apply_edits` (`add_body`) |
| End of `with Sketch` | `apply_edits` (`add_feature` sketch); `evaluate` for expression sizes inside the block |
| Feature functions | `apply_edits` (`add_feature`); `undo` on error; `list_elements` for selections; `pick_reference` (`mesh_id` 0, `body` the element's part's body, `index` its position in `list_elements` order) for the full reference of each element passed (3.6); `evaluate` for raw expression values |
| Selectors | `list_elements`; `pick_reference` with `mesh_id` 0, `body` the element's part's body and `index` its position, when an element's `reference` is first read (3.6) |
| `Part.volume` and friends | `measure` |
| `rollback`, `Document.printer = ...` | `apply_edits` (`set_rollback`, `set_printer`); for a mapping, `put_printer_profile` with `text` first (3.13) |
| `Document(printer=<mapping>)`, `check(printer=<mapping>)` | `put_printer_profile` with `text`, then `new_document` or `analyze_print` with its id (3.13) |
| `Document.printer_profile` | none: it reads the `document_changed` snapshot |
| `save` | `save_document`, then `mark_saved` after the assets and then the file are written (3.1) |
| `to_text` | `save_document` |
| `to_python` | `export_python` |
| `check` | `analyze_print` |
| `export_*` | `export` |
| `import_step` | `import_step` |
| `add_asset` (since M2) | `add_assets` |
| `close` | `close_document` |

Every error response raises `EngineError` with the response's `code` and `message`, except `expression_error`, which raises `ExpressionError`.

**No stop** (since M2, [ADR 0063](../adr/0063-cancel-through-a-host-flag-outside-the-session.md)). `partsmith._core.Session` creates its engine session with `CancelFlag::never()` and offers no way to stop a call. Every call runs to its end, and a feature's `status` is never `not_run`. Ctrl+C during a call raises `KeyboardInterrupt` once the call returns, as in M1: `call` releases the GIL (`Python::detach`), and Python runs its signal handler in the main thread after the call. A stop for scripts is later work.

### 3.11 Ids

Ids given with `id=` are used as is. Otherwise Python generates them in the `SequentialIds` format (model.md): `<prefix><n as 12 lowercase hex digits>` with a per-prefix counter starting at 1, skipping ids present in the document snapshot or pending in the open sketch block. Prefixes: `p-` parameters, `b-` parts, `f-` features, `e-` sketch entities, `c-` constraints. A given id that is already used raises `EngineError` with code `edit_rejected`.

### 3.12 Running scripts

- `run_code` executes the code with `exec` in a new module namespace (`__name__ == "__main__"`, `__file__` set to `filename`) inside a fresh `contextvars` context with no current document or part, and returns every `Document` created during the run, in creation order. Exceptions from the code propagate unchanged.
- `run_script(path)` reads the file as UTF-8 and calls `run_code(text, filename=str(path))` with the working directory unchanged.
- Two runs of the same code produce documents with byte-identical texts.

### 3.13 Printer profiles

- A printer is given as an id (`str`) or as a profile: a mapping in print.md's input form (print.md section 3.1), such as a dict a script writes, `json.load` of a profile file, or `Document.printer_profile` of another document. Any other type raises `TypeError` with the message `<function>: printer must be a printer id (str), a printer profile (a mapping) or None.`, where `<function>` is `Document()`, `Document.printer` or `Document.check()`.
- A mapping is sent as `put_printer_profile` with `text` set to `json.dumps(mapping)` (protocol.md command 4). A mapping that `json.dumps` cannot write raises its `TypeError` or `ValueError`. A profile the engine refuses raises `EngineError` with the code `invalid_profile` or `profile_id_reserved` and the engine's message. Then the printer is named by the id of the profile the result returns.
- `Document(printer=<mapping>)` puts the profile first, then sends `new_document` with its id. The new document stores it (engine.md section 3.2) with no undo entry. `Document.printer = <mapping>` puts it, then applies `set_printer` with its id (label `printer`, as the id form already uses in `python/partsmith/document.py`). The document then stores it. `Document.printer = "<id>"` applies `set_printer` with that id: a profile this document's session holds is stored, and a built-in id stores none.
- `Document.printer` is the document's `printer` id. `Document.printer_profile` is a new dict of the profile the document stores, in the written form and its key order, or `None`.
- `check(printer=<mapping>)` puts the profile, then sends `analyze_print` with its id. The document's printer and stored profile do not change. The engine checks a document against its stored profile when the id is its `printer` (engine.md section 3.12 step 1). When the mapping's `id` is the document's `printer`, the document stores a profile, and the written form that `put_printer_profile` returns differs from that stored profile, `check` raises `ValueError` with the message `Document.check(): this document stores its own printer '<id>', which differs from the profile given. Give the profile another id, or set Document.printer to it first.` and sends no `analyze_print`. The session keeps the profile it put.
- A document that stores a profile rebuilds with it in every session. `Document.open` needs no printer argument for it. Each `Document` has its own session (section 3.1). A profile one document puts is not in another's session.

## 4. Errors

| Exception | Raised when | Message |
| --- | --- | --- |
| `EngineError` | an engine error response | the engine message; `code` is the protocol code |
| `ExpressionError` | `expression_error` responses; a parameter whose evaluation fails | the evaluator's message |
| `FeatureError` | a feature (or sketch) builds with status `error` | `<function>(): ` followed by the feature's error message |
| `SelectionError` | empty or wrong-kind selections, ambiguous single-element arguments, selectors without a part | the messages in 3.4 to 3.6 |
| `PartsmithError` | misuse outside the required context, closed documents, the center of mass of a part without volume | the messages in 3.1 to 3.4 |
| `ValueError` | invalid argument values (non-finite numbers, too few polygon points, both or neither of `distance` and `through_all`, `opposite_distance` without `distance` or with `symmetric=True`, `flip=True` without `second_distance`, `second_reverse=True` without `second`, a `Region` without `fp` whose key the sketch does not have, parts from several documents, `rotate` with a non-origin axis; since M2 the extent, taper and start combinations of `extrude` and `revolve`, a `Ref` without `part=` for `end_face`, `end_vertex` or `start_face`, and a spline `Point` of another sketch) | a sentence naming the argument (3.4 and 3.5 give the sentences of the new curves and of the option combinations) |
| `TypeError` | arguments of the wrong type; since M2 a unitless field given anything but a number (3.2), a spline point that is not a `Point` entity, and `Spline(...)` called directly (3.4) | a sentence naming the argument |
| `OSError` | file reads and writes | from the OS; a failed write keeps the OS's `errno` and `strerror` and names the file or folder being written as its only `filename`, as the caller gave it (a linked file by its link), never a temporary file (3.1, 3.7); a link that changed during the write raises `ESTALE` (3.1); a read-only document or export file raises `PermissionError` (`EACCES`) before anything is written to it (3.1) |
| `PartsmithWarning` | feature warnings of severity warning, problems an edit starts (3.2, a STEP import's warnings among them), export warnings, indexing a selection by position (3.6) | `<function>(): ` followed by the engine message for feature messages; the engine message for export warnings; the text of 3.6 for `selection_index` |

**Feature diagnostics.** A `FeatureError`, and a `PartsmithWarning` for a feature message, carry the diagnostic they come from (protocol.md `Diagnostic` and the feature's `repairs`, engine.md section 3.4):

- `code` and `suggestion` from the diagnostic, so `code` is never None (`fillet_too_large`, `references_not_found`); `field`; `feature`, the feature's id; `detail`.
- `actions`: the labels of the diagnostic's actions, in order (`["Use 2.3 mm"]`).
- `candidates`: one `Ref` per candidate of the feature's element repairs whose `path` is the diagnostic's `field` or lies under it (`/edges/0` under `/edges`), in repair order, then candidate order, with `q`, `fp`, `anchors` and `merged` of the candidate's reference, `part` the repair's body, and its `description` and `relation`. Passing one to a feature function stores that reference.
- `cause`: the text of the diagnostic's `cause` (engine.md section 3.21). A feature that a feature function just added has none, because it has no earlier build to compare with, so `cause` is set only on the warnings of an edit that changed something that built before (3.2).
- The message starts with the call that failed, `<function>` being the function or method as 2.4 to 2.7 name it (`fillet()`, `Param.set()`, `Document.set_units()`, and `Document.printer` for the printer setter), for example `fillet(): Fillet radius 30 mm is too large for the selected edges: ...`. Warnings are emitted at the stack level of the first frame outside the `partsmith` package, and an exception gets the note `Called at <file>, line <n>.` (`BaseException.add_note`) naming that frame, so Python points at the user's line, not at Partsmith's internals.

## 5. Performance budgets

Release wheel, or the release build `maturin develop --release` installs, on the reference machine (technical design section 14):

| Row | Operation | Budget |
| --- | --- | --- |
| 1 | `import partsmith` | 150 ms |
| 2 | Python overhead per API call (excluding engine time) | 2 ms |
| 3 | A 50-feature script, end to end | the engine's full-rebuild budget (1.8 s) plus 50 × 2 ms plus 200 ms: 2100 ms |
| 4 | `Selection` filtering over 1000 elements | 5 ms |
| 5 | Compiling a `Selection` of 12 edges to full references (3.6): 12 `pick_reference`, the body state's element set built once | 15 ms |

**How the rows are measured** ([ADR 0048](../adr/0048-python-keywords-gui-round-trip-and-python-budgets.md)). `python/tests/test_budgets.py` holds one test per row, each marked `budgets`, which `pytest python/tests` leaves out as it leaves out `packaging` (2.1); `pytest python/tests -m budgets -s` runs them, and `-k` selects rows by the test names `test_row_1_import`, `test_row_2_overhead_per_call`, `test_row_3_fifty_features`, `test_row_4_selection_filtering` and `test_row_5_refs_of_12_edges`. Each test runs its operation once untimed, then 7 times, each time between two `time.perf_counter()` calls, and takes `median(samples)` of the 7 milliseconds (the 4th smallest, as `median` of `partsmith-budgets` does, engine.md section 5); a row that times several operations takes each one's median and reports the largest. It then calls `check_budget(name, value, budget)`, both helpers of `test_budgets.py`, which prints `{name}: {value} ms (budget {budget} ms)`, with `{name}` the row's name below and both numbers written with two decimals, and, when the value is over the budget, emits `UserWarning("Over budget: {name} ({value} ms > {budget} ms)")` with the numbers written the same way. The test passes either way, on every machine, since neither CI's runners nor development machines are the reference machine; it fails only when a row cannot be measured (its code raises). So every run shows every row's number. The rows, with their names:

1. `import partsmith`: a new interpreter (`sys.executable -c`) times `import partsmith` between its own two `time.perf_counter()` calls and prints the difference, so the interpreter's start-up is not counted; the untimed first run fills the file cache.
2. `Python overhead per API call`: three operations, each sample of each in a new `Document()` with an untimed `Part("P")`: `box(20, 30, 40)` (a feature function) as the part's first feature, and, after an untimed `box(20, 30, 40)`, `faces().top()` (a selector and a filter) and the part's `volume()` (a measure). A sample's value is the operation's time less the time spent inside `partsmith._core.Session.call` during it (the engine, with the frame decoding and encoding in Rust), which the test times by wrapping the document's session.
3. `A 50-feature script, end to end`: `run_script` of `examples/bench/fifty-features/model.py`, the twin of the engine's reference part (engine.md section 5), from the call to its return, in the test's interpreter, where `partsmith` is already imported (row 1 times the import); each run's document is closed after its time is taken.
4. `Selection filtering over 1000 elements`: a `Document()` with `Part("Grid")` holding `box(10, 10, 10)` and `linear_pattern(Axis.X, 13, 20, second=(Axis.Y, 13, 20))`, 1014 faces (the grid of engine.md section 5's `list_elements` rows), and `selection = faces()`, all untimed; the test times each of `selection.top()`, `selection.max(Axis.X)`, `selection.parallel_to(Axis.Z)`, `selection.perpendicular_to(Axis.Z)`, `selection.planar()`, `selection.largest()`, `selection.sort_by(Axis.X)` and `selection.filter(lambda element: element.area > 50)`, none of which sends a command (3.6).
5. `Compiling a Selection of 12 edges to full references`: each sample makes a new `Document()` with a `Part("P")` holding `box(20, 30, 40)` and lists `edges()` (12 edges), untimed, so the body's state is new to the engine, and then times `refs()` of that selection, whose 12 `pick_reference` commands build the state's element set once (3.6).

The `python` job of CI runs `pytest python/tests -m budgets -s` (delivery.md section 2.4). On the reference machine, a release is checked strictly with `pytest python/tests -m budgets -s -W "error:Over budget:UserWarning"`, whose filter (pytest's own `-W`) turns each over-budget warning into a failure of its test.

## 6. Acceptance tests

Python tests live in `python/tests/` (pytest) and use the fixtures in `crates/partsmith-engine/tests/fixtures/`; codegen tests also run from Rust in `crates/partsmith-engine/tests/`. Volumes and areas hold within 1e-6 relative unless stated. Each test that builds geometry starts with `Document()` and, where a part is needed, `with Part("P") as p:`.

**Code generation**

1. `export_python` of `box.ptsm` is exactly:

```python
from partsmith import *

doc = Document(units="mm")

height = param("height", 40*mm, id="p-h")

block = Part("Block", id="b-1")

with block:
    box(20*mm, 30*mm, height, id="f-box1")
```

2. `export_python` of `plate.ptsm` is exactly:

```python
from partsmith import *

doc = Document(units="mm")

plate = Part("Plate", id="b-1")

with plate:
    with Sketch(Plane.XY, id="f-sk1") as sketch_1:
        line_1 = Line((0, 0), (80, 0), id="e-1")
        line_2 = Line((80, 0), (80, 50), id="e-2")
        line_3 = Line((80, 50), (0, 50), id="e-3")
        line_4 = Line((0, 50), (0, 0), id="e-4")
        Coincident(line_1.end, line_2.start, id="c-1")
        Coincident(line_2.end, line_3.start, id="c-2")
        Coincident(line_3.end, line_4.start, id="c-3")
        Coincident(line_4.end, line_1.start, id="c-4")
        Horizontal(line_1, id="c-5")
        Horizontal(line_3, id="c-6")
        Vertical(line_2, id="c-7")
        Vertical(line_4, id="c-8")
    extrude(sketch_1, 10*mm, id="f-ext1")
```

3. The round trip of 3.9 holds for `box.ptsm`, `plate.ptsm`, `fillet.ptsm`, `two-bodies.ptsm`, `circle.ptsm`, `drag.ptsm` and `datum.ptsm`.
4. `export_python` of `fillet.ptsm` ends with these lines inside `with block:`, where `<q>` and `<fp>` are the stored reference's texts (the one-line form exceeds 88 characters, so rule 11 splits it):

```python
    box(20*mm, 30*mm, height, id="f-box1")
    fillet(
        Ref("<q>", "<fp>"),
        2*mm,
        id="f-fil1",
    )
```

5. Expression emission for a parameter `x` with source: `40` gives `40`; `2 mm` gives `2*mm`; `1.5 in` gives `1.5*inch`; `10 m` gives `10*meter`; `30 deg` gives `30*deg`; `printer.fit.slip` gives `printer.fit.slip`; `height` (another parameter's name) gives `height`; `2*height + 1` gives `"2*height + 1"`; `0.30` gives `"0.30"`; `-0` gives `"-0"`; `0.00001` gives `"0.00001"`; `2mm` gives `"2mm"`; `0.1` gives `0.1`.
6. Each emitted parameter line of test 5, run, stores exactly the original source.
7. A part named `He said "hi"\` is emitted as `Part("He said \"hi\"\\", id="b-1")`.
8. Parts named `Lid (top)`, `class`, `Block` and `Block` get variables `lid_top`, `class_2`, `block` and `block_2`; a part named `3D` gets `part_3d`; a part named `box` gets `box_2`.
9. A feature whose one-line form exceeds 88 characters is emitted with one argument per line, a trailing comma on each, and `)` alone on the last line, and the output still round-trips.
10. A document with part `b-1` named `Block` and a feature `f-1` of type `wedge_v9` with params `{"body": "b-1", "size": ["20", "30"], "from": 1}` emits that feature as `    feature("wedge_v9", id="f-1", body="b-1", size=["20", "30"], **{"from": 1})` inside `with block:`. The round trip of 3.9 does not apply: an unregistered type cannot be applied through `apply_edits` (engine.md 3.3 rejects it with `invalid_params`), so the emitted script stops with `FeatureError` when run against the standard registry, which is the expected behavior for plugin features whose plugin is missing.
11. A document with parts `b-1` named `Base` and `b-2` named `Lid`, and features [`f-a` targeting `b-1`, sketch `f-s`, `f-b` targeting `b-2` using `f-s`, `f-c` targeting `b-1`] emits the blocks `with base:` (`f-a`), `with lid:` (`f-s`, `f-b`), `with base:` (`f-c`), in that order.
12. A document with rollback `f-box1` ends with the line `rollback("f-box1")`.
13. A suppressed feature is emitted with `suppressed=True` before `id=`, and a named one with `name="..."` before that.
14. `box.ptsm` plus a final sketch `f-sk2` on the top face (fallback placement origin (0, 0, 40), x axis (1, 0, 0), normal (0, 0, 1)) holding one point entity `e-p1` at (0, 0) ends with these lines at top level (no later feature targets a body, and nothing refers to the sketch), where `<fp>` is the stored fingerprint text:

```python
with Sketch(
    Ref("f-box1/top", "<fp>", part=block),
    fallback=Placement((0, 0, 40), (1, 0, 0), (0, 0, 1)),
    id="f-sk2",
):
    Point(0, 0, id="e-p1")
```

15. A document with units `in` emits raw sketch coordinates as `<number>*mm` and round-trips.
16. `export_python` of the same document twice returns identical strings.

**Python-first modeling**

17. A script without ids creating `param("w", 80*mm)`, `Part("P")`, one sketch with `Rectangle(w, 50)` and `extrude(sketch, 10)` produces ids `p-000000000001`, `b-000000000001`, `f-000000000001` (sketch), `e-000000000001` to `e-000000000004`, the ten constraints `c-000000000001` to `c-00000000000a`, and `f-000000000002` (extrude).
18. In that document, `p.volume()` is 40000 and `p.bounding_box()` is (-40, -25, 0) to (40, 25, 10).
19. Then `w.set(100*mm)` makes `p.volume()` 50000.
20. That sketch reports `dof` 2 and one region of area 4000.
21. `Polygon((0, 0), (10, 0), (0, 10))` extruded by 5 gives volume 250.
22. `Circle(5)` extruded by 10 gives volume 250π; `Circle(expr("5 mm"))` adds a `Radius` constraint and gives the same volume.
23. `revolve` of a sketch on `Plane.XZ` containing `Rectangle(5, 20, center=(12.5, 10))` about `Axis.Z` (full turn by default) gives volume 2500π = 7853.981633974483; with `angle=90*deg` it gives 625π = 1963.4954084936207.
24. `box(20, 30, 40)` gives volume 24000 and bounding box (-10, -15, 0) to (10, 15, 40) (standing on XY, centered in x and y); `box(20, 30, 40, position=(5, 0, 0))` moves the bounding box to x from -5 to 15.
25. `cylinder(5, 10)` gives 250π; `sphere(10)` gives 4000π/3 = 4188.790204786391; `cone(5, 0, 10)` gives 250π/3 = 261.79938779914943; `torus(10, 2)` gives 80π² = 789.5683520871486.
26. On `box(20, 30, 40)`: `fillet(edges().parallel_to(Axis.Z), 2)` gives 24000 - 640 + 160π = 23862.654824574365.
27. On `box(20, 30, 40)`: `chamfer(edges().top(), 1)` gives 24000 - 146/3 = 23951.333333333332.
28. On `box(20, 30, 40)`: `shell(faces().top(), 2)` gives 24000 - 16 × 26 × 38 = 8192.
29. On `box(20, 30, 40)`: a sketch on `datum_plane(Plane.XY, offset=40)` with `Point(0, 0)`, then `hole(sketch, 5, 10)`, gives 24000 - 62.5π = 23803.65045915064.
30. On `box(20, 30, 40)`: a sketch on `Plane.XY` with `Circle(5)`, then `extrude(sketch, through_all=True, op="cut")`, gives 24000 - 1000π = 20858.407346410208.
31. Part `base` with `box(20, 30, 40)` and part `tool` with `cylinder(5, 50, position=(0, 0, -5))`, then `boolean(tool, part=base)` (op `cut`), gives `base.volume()` 20858.407346410208, and `tool.volume()` raises `EngineError` with code `body_empty`.
32. `mirror(Plane.YZ)` after `box(20, 30, 40, position=(10, 0, 0))` (x from 0 to 20) gives volume 48000 and bounding box x from -20 to 20.
33. `linear_pattern(Axis.X, 3, 30)` after `box(20, 30, 40)` gives volume 72000 and bounding box x from -10 to 70.
34. `circular_pattern(Axis.Z, 4)` after `cylinder(2, 5, position=(10, 0, 0))` gives volume 80π = 251.32741228718345.
35. `datum_plane(Plane.XY, offset=10).placement` has origin (0, 0, 10) and normal (0, 0, 1).
36. `move(translate=(10, 0, 0))` after `box(20, 30, 40)` gives a bounding box x from 0 to 20.
37. `split(datum_plane(Plane.XY, offset=10), into="Top")` after `box(20, 30, 40)`: `p` keeps 18000 (the side the plane normal points to, z from 10 to 40) and the new part `Top` has 6000.
38. `extrude` without `op` on a part that already has a feature stores `op` `join`; the first one stores `new`.

**Selectors**

39. On `box(20, 30, 40)`: `faces().top()` has 1 element named `<box id>/top` with centroid (0, 0, 40); `faces().bottom()` has 1 with centroid z 0.
40. `edges().top()` has 4 elements; `vertices().top()` has 4.
41. `edges().parallel_to(Axis.Z)` has 4 elements, each of length 40; `edges().longest()` is the same 4.
42. `faces().largest()` has 2 elements of area 1200 (normals ±X); `faces().smallest()` has 2 of area 600.
43. `faces().perpendicular_to(Axis.Z)` has 4; `faces().parallel_to(Axis.Z)` has 2; `faces().planar()` has 6; `faces().cylindrical()` has 0.
44. `faces().max(Axis.X)` has 1 element with normal (1, 0, 0); `faces().sort_by(Axis.Z)[0]` is the bottom face (and, as an index into six faces, emits the `selection_index` warning of 3.6).
45. `faces().top().edges()` has 4 edges; `faces().top().vertices()` has 4 vertices; `edges().top().faces()` has 5 faces.
46. On `cylinder(5, 10)`: `edges().circles()` has 2; `faces().cylindrical()` has 1 with `radius` 5; `edges().lines()` has 0.
47. `edges().planar()` raises `SelectionError` with message `planar() applies to faces; this selection has edges.`
48. `faces().top().refs()` returns one `Ref` equal to the element's `reference`, and `fillet` of an edge selection stores the selection's references in order.
49. On the box, `f = box(...)`: `f.faces()` has 6 elements and `f.edges()` has 12.

**Errors and warnings**

50. `Line((0, 0), (1, 0))` outside a sketch raises `PartsmithError` with message `Line() must be called inside 'with Sketch(...)'.`
51. `extrude(sketch, 10)` with no current part raises `PartsmithError` whose message starts with `extrude() needs a part`.
52. `fillet(edges().top(), 30)` on `box(20, 30, 40)` raises `FeatureError` with `feature_type` `fillet`; afterwards `len(doc.features)` is 1 and `p.volume()` is 24000.
53. `fillet(faces().top(), 1)` raises `SelectionError` with message `fillet() takes edges, got faces.`
54. `fillet(edges().top().filter(lambda element: False), 1)` raises `SelectionError` with message `fillet() needs at least one edge; the selection is empty.`
55. `fillet([edges().top()[0], Ref("edge(f-nope/x|f-nope/y)", "line|n=1,0,0|c=999,0,0|l=1")], 1)` emits a `PartsmithWarning` with `code` `reference_missing` and `field` `/edges/1` (after the `selection_index` warning that `edges().top()[0]` emits, 3.6) and keeps the feature with status `warning`.
56. `param("h", "nope * 2")` (an unknown name) raises `ExpressionError` whose message names `nope`, and the document has no parameter afterwards.
57. `box(20, 30, 40, id="f-x")` twice raises `EngineError` with code `edit_rejected` on the second call.
58. `Document.open("missing.ptsm")` raises `FileNotFoundError`; opening a file containing `{` raises `EngineError` with code `parse_error`.
59. `Polygon((0, 0), (1, 0))` raises `ValueError`; `box(float("nan"), 1, 1)` raises `ValueError`; `box(True, 1, 1)` raises `TypeError`.
60. Rendering checks: `str(2 * mm)` is `2 mm`; `str(wall * 2 + 1)` is `wall * 2 + 1` for a parameter `wall`; `str((wall + 1) * 2)` is `(wall + 1) * 2`; `str(wall ** 2)` is `wall ^ 2`; `str(printer.fit.slip)` is `printer.fit.slip`; `str(mm)` is `1 mm`; `str(expr("2*wall"))` is `2*wall`.

**Documents, export and checks**

61. `doc.save(tmp / "a.ptsm")` writes text equal to `doc.to_text()`; `Document.open` of it then `to_text()` is identical.
62. `export_stl(p, tmp / "a.stl")` on `box(20, 30, 40)` writes 684 bytes and returns `[tmp / "a.stl"]`.
63. For parts `base` named `Base` and `lid` named `Lid`, each with a box, `export_3mf([base, lid], tmp / "both.3mf")` writes a file starting with `PK\x03\x04`, and `export_stl([base, lid], tmp / "parts", per_part=True)` writes `tmp/parts/Base.stl` and `tmp/parts/Lid.stl` and returns them in that order.
64. Exporting parts from two documents raises `ValueError("All parts must belong to the same document.")`.
65. `export_step(p, tmp / "a.step")`, then in a new document `import_step(tmp / "a.step")` returns one `Part` with volume 24000 within 1e-6 relative; saving that document writes `assets/<64 hex>.step` next to it, and `Document.open` of the saved file restores the same volume.
66. `doc.check()` on `box(20, 30, 40)` returns health `ok` and no findings; `doc.check(rotate=[(Axis.X, 30)])` returns a finding with check `overhangs`.
67. `doc.check(rotate=[(Axis.X, 30)], face_down=faces().top()[0])` raises `ValueError`.

**Running and packaging**

68. `run_code("from partsmith import *\nDocument()\nDocument()\n")` returns two documents; `run_code("x = 1\n")` returns an empty list.
69. `run_code` of the same script twice returns documents with identical `to_text()`.
70. A script run with `run_code` does not see or change the caller's current document.
71. `python -m partsmith build script.py -o out.ptsm` exits 0 and writes a canonical file; for a script that raises, it exits 1 and prints the traceback to standard error; for a script creating two documents, it exits 1 with `error: The script created 2 documents; build needs exactly one.`
72. `partsmith._core.PROTOCOL_VERSION == 1`, `ENGINE_VERSION == "0.1.0"`, `FORMAT_VERSION == 3` (2 before format version 3).
73. `Session().call(<example A of protocol.md>)` returns bytes that decode to an `engine_info` response with id 1; `call(b"hello")` returns an error frame with code `malformed_frame` and does not raise; `call("text")` raises `TypeError`.
74. Two threads each sending 50 `engine_info` frames through one `Session` all receive valid responses.
75. `partsmith._core.protocol_schema()` equals `docs/format/protocol.schema.json`, and `ptsm_schema()` equals `docs/format/ptsm.schema.json`.
76. `maturin build --release` in `python/` produces exactly one wheel named `partsmith-0.1.0-cp312-abi3-<platform>.whl`, which installs and imports on CPython 3.12 and 3.13. Marked `packaging`, which `pytest python/tests` leaves out (`pyproject.toml`), and run by `pytest python/tests -m packaging` in CI's `python` job, which installs both interpreters (delivery.md 2.4, test 10).
77. `partsmith.__all__` equals the list in 2.3, and every name in it is importable.

**Added code generation and feature mapping**

78. A part named `a "q" \ é` (a quote pair, one backslash and a non-ASCII letter; model.md section 3.4 forbids control characters in labels) is emitted as `Part("a \"q\" \\ é", id="b-1")`, and the round trip of 3.9 holds. Control-character escaping (rule 10) is covered by codegen unit tests on string values, not by document labels.
79. On `box(20, 30, 40)`, `shell(None, 2)` stores no `remove_faces` and gives volume 24000 - 16 × 26 × 36 = 9024; `export_python` emits it as `shell(None, 2, id="<id>")` (rule 8: the stored expression is `2`).
80. `revolve` of the sketch of test 23 with `reverse=True` stores `"reverse": true`, gives volume 2500π, and `export_python` emits `reverse=True` before `id=`.
81. A `boolean` record with op `cut` is emitted without `op`; with op `join` it is emitted with `op="join"`.
82. A two-sided extrude has a dedicated form (3.5, ADR 0048). In `Part("P", id="b-1")`, a sketch `with Sketch(Plane.XY, id="f-sk1") as sketch:` holding `Rectangle(40, 20)`, then `extrude(sketch, 20*mm, opposite_distance=10*mm, id="f-ext1")`, stores the extent `{"kind": "two_sides", "expr": "20 mm", "opposite_expr": "10 mm"}`; `export_python` emits the line `    extrude(sketch_1, 20*mm, opposite_distance=10*mm, id="f-ext1")` and no generic `feature("extrude", ...)` call, and the round trip of 3.9 holds.

**Reserved sketch references**

83. In `with Sketch(Plane.XY) as s:` with `l = Line((1, 1), (9, 3))`, `p = Point(2, 7)`, `Coincident(l.start, Sketch.ORIGIN)`, `Angle(Sketch.X_AXIS, l, 30 * deg)`, `Distance(l, 10)` and `PointOn(p, Sketch.Y_AXIS)`, the stored constraints are, without ids, `{"type": "coincident", "points": ["<l>.start", "origin"]}`, `{"type": "angle", "lines": ["x_axis", "<l>"], "expr": "30 deg"}`, `{"type": "distance", "line": "<l>", "expr": "10"}` and `{"type": "point_on_object", "point": "<p>", "curve": "y_axis"}`; the sketch solves with `l` from (0, 0) to (5√3, 5) and `p` at u = 0, both within 1e-9, and `dof` 1 (the position of `p` along the y axis).
84. `Distance(p, Sketch.Y_AXIS, 4)` stores the point-to-line form `{"type": "distance", "point": "<p>", "line": "y_axis", "expr": "4"}`. `repr(Sketch.ORIGIN)`, `repr(Sketch.X_AXIS)` and `repr(Sketch.Y_AXIS)` are `Sketch.ORIGIN`, `Sketch.X_AXIS` and `Sketch.Y_AXIS`, and none of the three names is in `partsmith.__all__`. A sketch with `Equal(Sketch.X_AXIS, l)` raises `FeatureError` whose message names the x axis in words (`cannot use the x axis`, sketch.md section 4's `ReservedMisuse` text), and the document has no sketch afterwards.
85. `export_python` of the document of test 83 writes the sketch as a `with Sketch(Plane.XY, id="<id>") as sketch_1:` block (or without `as` when nothing refers to the sketch) whose constraint lines are `Coincident(line_1.start, Sketch.ORIGIN, id="<id>")`, `Angle(Sketch.X_AXIS, line_1, 30*deg, id="<id>")`, `Distance(line_1, 10, id="<id>")` and `PointOn(point_1, Sketch.Y_AXIS, id="<id>")`, with no generic `feature("sketch", ...)` call, and the round trip of 3.9 holds.

**References, diagnostics and units**

Tests 86 to 95 use the corpus setups of [the reference stability corpus](../design/reference-stability-corpus.md) and [the newcomer error corpus](../design/newcomer-error-corpus.md) as documents, with references picked as the reference stability corpus's "Picked references" rule says.

86. Format version 2 fields round-trip (3.8 rule 9, 3.9). Five documents: (a) BLOCK and SLOT(30,50) with `f-fil1` fillet radius 2 on the picked front top edge of the right piece, whose reference has `nb` for `f-ext1/end-cap#2`; (b) corpus R52 (a) before its edit, with `f-fil1` on the picked front top edge of the fused bar, whose reference has `merged {"f-box1/front": ["f-box1/front@f-lp1:*"], "f-box1/top": ["f-box1/top@f-lp1:*"]}`; (c) BLOCK's sketch with a circle `e-5` center (40, 25) radius 5 added, extruded from the picked ring region only (`{"key": "e-1,e-2,e-3,e-4;~e-5", "fp": "c=40,25|a=3921.460184", "outline": "e-1,e-2,e-3,e-4"}`); (d) the document of [features/sketch.md](features/sketch.md) test 20 (a face sketch with `fallback_frame: body`); (e) corpus R38 before its edit, with the picked axis edge storing `direction` `[0, 1, 0]`. Expected: the round trip of 3.9 holds for each, and the scripts contain (a) `anchors={"f-ext1/end-cap#2": [`, (b) `merged={"f-box1/front": ["f-box1/front@f-lp1:*"], "f-box1/top": ["f-box1/top@f-lp1:*"]}`, (c) `Region("e-1,e-2,e-3,e-4;~e-5", "c=40,25|a=3921.460184", outline="e-1,e-2,e-3,e-4")`, (d) `fallback_frame="body"` after `fallback=Placement(`, and (e) `direction=(0, 1, 0)` after `part=`.
87. A region reference without an outline. `plate.ptsm` with its region's `outline` removed, as written before format version 2: `export_python` emits `regions=[Region("e-1,e-2,e-3,e-4", "c=40,25|a=4000")]`, because the stored list differs from the sketch's regions, which carry their outline, and the round trip of 3.9 holds. A reference without `nb` and `merged` is written `Ref("<q>", "<fp>")` as in test 4.
88. Planes and axes from elements (3.4, 3.5). In `Part("P")` with `box(20, 30, 40, id="f-box1")`: `with Sketch(faces().top()):` and `Point(5, 5)` inside store the plane `{"kind": "face", "body": <P>, "face": <the top's full reference>, "fallback": <faces().top()[0].fallback>, "fallback_frame": "body"}`; with `fallback=Placement((0, 0, 40), (1, 0, 0), (0, 0, 1))` and no `fallback_frame`, that placement and no `fallback_frame`; with `fallback_frame="sideways"`, `ValueError`. `linear_pattern(edges().top().min(Axis.Y)[0], 2, 40)` stores the edge axis with `direction` equal to that element's `axis_direction`; `linear_pattern(Ref("edge(f-box1/front|f-box1/top)", "line|n=1,0,0|c=0,-15,40|l=20", part=p, direction=(1, 0, 0)), 2, 40)` stores `"direction": [1, 0, 0]`.
89. Selections store full references (3.6, corpus R08 (b)). In `Part("P")`: `w = param("w", 80*mm)`, `box(w, 50, 30, position=(w / 2, 25, 0), id="f-box1")`, `box(20, 60, 5, position=(w / 2, 25, 25), op="cut", id="f-box2")`, then `fillet(edges().top().min(Axis.Y).max(Axis.X), 2, id="f-fil1")`. Expected: the stored reference is `edge(f-box1/front|f-box1/top#2)` with `nb` for `f-box1/top#2` holding `f-box1/right`, equal to that element's `reference` read in Python before the fillet is added (the full reference, 3.6; once the fillet rounds the edge away, a later read gives the short reference it was listed with). After `w.set(200*mm)`: no `PartsmithWarning`, f-fil1 status `ok` with one fillet face, on the front top edge of the right piece (x 110..200).
90. Indexing a selection warns (3.6). On `box(20, 30, 40)`: `edges()[3]` emits one `PartsmithWarning` with `code` `selection_index`, the message `edges()[3] picks an edge by its position in the list, which can change when anything before it changes. Select it by what it is, for example edges().top().parallel_to(Axis.X).`, and the test file as its `filename`; `faces()[-1]` emits the message starting `faces()[-1] picks a face by its position in the list`. `faces().top()[0]`, `for element in edges(): pass`, `edges()[1:3]` and `len(edges())` emit none.
91. Generated scripts never index (3.8). `export_python` of every engine fixture, of the documents of tests 86 and 87, and of every example with a Python twin contains no `)[`.
92. Feature errors carry their diagnostic (section 4). In `Part("P")` with `box(20, 30, 40, id="f-box1")`: `fillet(edges().top(), 30)` raises `FeatureError` with `code` `fillet_too_large`, `field` `/radius`, a `suggestion`, `actions[0]` equal to `Use ` followed by that suggestion, `detail` None (a limit was found, so features.md section 2.8 gives no kernel detail), `cause` None, `feature_type` `fillet`, a message starting `fillet(): Fillet radius 30 mm is too large for the selected edges`, and the note `Called at <this test file>, line <n>.` with the line of the call. `fillet(Ref("edge(f-box1/front|f-gone/x)", "line|n=1,0,0|c=0,-15,40|l=20"), 1)` raises `FeatureError` with `code` `references_not_found`, the message `fillet(): An edge of a feature that is not in this document selected for Edges is gone.`, the last action `Pick an edge again`, and `candidates[0]` a `Ref` with `q` `edge(f-box1/front|f-box1/top)` (it keeps the front side of 'Box 1' and lies where the edge was) and a `description` and `relation`; `fillet(that_error.candidates[0], 1)` then builds with status `ok`.
93. An edit's new problems warn with their cause (3.2, corpus R12). In `Part("P")`: `d = param("d", 5*mm)`; a sketch on `Plane.XY` with `Rectangle(80, 50, center=(40, 25))`, extruded by 30; a sketch on `datum_plane(Plane.XY, offset=30)` with `Circle(10, center=(40, 25))`, extruded by `d` with `reverse=True` and `op="cut"`; `fillet(edges().circles().min(Axis.Z), 2)` (the pocket floor's edge). `d.set(30*mm)` emits one `PartsmithWarning` with `code` `references_not_found`, a message starting `Param.set(): ` and ending `is no longer made by 'Extrude 2', which goes all the way through the body.`, and a `cause` starting `This started after you changed parameter 'd'`; `d.value` is 30 and the fillet's status is `error`.
94. Document units (2.4, 3.2, newcomer error corpus NC09). In `Part("P")`: `box(40, 20, 10)` and `fillet(edges().top().min(Axis.Y), 2)`. `doc.set_units("in", keep_sizes=True)` returns 4, `doc.units` is `in`, `doc.to_text()` holds `"40 mm"`, `"20 mm"`, `"10 mm"` and `"2 mm"`, and `p.volume()` is unchanged. The same script with `doc.set_units("in")` instead returns 0, the four numbers stay bare, and `p.bounding_box()` is (-508, -254, 0) to (508, 254, 254). `doc.set_units("ft")` raises `ValueError`.
95. Info notices are not emitted (3.5, corpus R61 (a)). In `Part("P")`: `s = param("s", 20*mm)`, `box(10, 10, 10, id="f-box1")`, `linear_pattern(Axis.X, 3, s, id="f-lp1")`, `fillet(edges().top().min(Axis.Y).max(Axis.X), 1)` (the third cube's front top edge). `s.set(10*mm)` emits no warning; the fillet's status is `ok` and its `messages` hold the notice ending `merged with neighboring parts when 'Linear pattern 1' joined them, so all of it is used.`
96. Headless picks name their body (3.6, engine.md section 3.9). With two parts, `Part("A")` holding `box(10, 10, 10)` and `Part("B")` holding `box(20, 20, 20)`, reading `Element.reference` of `B`'s fourth edge (`edges()` of `B`, iterated) sends one `pick_reference` request with `mesh_id` 0, `body` the body of `B` and `index` 3, and returns the full reference the engine gives; reading it again at the same revision sends nothing. A request without `body` would fail with `stale_pick`, which the session never sees.

**Saving with assets, and failed writes**

These tests use `S`, the committed asset of [features/import.md](features/import.md) section 6 (`examples/import/assets/b8d947e1aae9d107df35bea403414dc9ae3df630b84426c70e92770948bdfdb4.step`, 15,303 bytes), and `D`, a `Document()` with `D.import_step(<that file>)`, whose asset is therefore named `S` and whose part has volume 6000. `tmp` is an empty folder, and every folder a test saves into (`tmp/b`, `tmp/c`, `tmp/d`) is created empty first, since a save never creates the document's folder. A temporary file is a file whose name starts with `.`. The text of an error is `str(error)`, which 3.1 fixes as `[Errno <n>] <strerror>: '<filename>'`; for an error the OS raises, `strerror` is `os.strerror(<n>)`.

97. Assets first, then the document, then `mark_saved` (3.1, file-format.md section 3.11). `D.save(tmp / "a.ptsm")`: in order, `os.fsync`, `os.replace` onto `tmp/assets/S`, `os.fsync`, `os.replace` onto `tmp/a.ptsm`, and then the `mark_saved` command, with the revision of the save's `save_document` reply, which is the last command the save sends. Afterwards `tmp/assets/S` holds the bytes of `S`, `tmp/a.ptsm` holds `D.to_text()`, and `tmp` holds exactly `a.ptsm` and `assets/S`, with no temporary file. A `Document()` with one part and no import, saved to another empty folder, creates no `assets/` folder there. Several assets are written in the result's order: a `Document()` that imports `S` and a STEP file of `box(10, 10, 10)` (exported by another document to a separate folder), saved to a third empty folder, makes its `os.replace` calls onto that folder's `assets/` in the order of the `assets` names of the save's `save_document` reply, which are sorted, and then one onto its `a.ptsm`.
98. A wrong entry under an asset's name is replaced (3.1). With `tmp/assets/S` (a) a file holding the 5 bytes `stale`, (b) a file holding the bytes of `S` with the last byte changed (same length, other bytes), (c) a symbolic link to `tmp/outside.step`, which holds `stale`, or (d) a symbolic link to `tmp/gone.step`, which does not exist, `D.save(tmp / "a.ptsm")` leaves `tmp/assets/S` a regular file, not a symbolic link, holding the bytes of `S`, and `Document.open(tmp / "a.ptsm")` then succeeds (no `asset_mismatch`) with a part of volume 6000. In (c), `tmp/outside.step` still holds `stale`; in (d), `tmp/gone.step` still does not exist.
99. A save leaves other entries alone (3.1). With `tmp/assets/S` already holding the bytes of `S`, `tmp/assets/<64 zeros>.step` holding `other` and `tmp/assets/notes.txt` holding `notes`, `D.save(tmp / "a.ptsm")` replaces only `tmp/a.ptsm` (its one `os.replace`), and the three files in `tmp/assets` are still there with their bytes. A referenced asset the engine does not hold is not written: `D.to_text()` written to `tmp/b/a.ptsm`, with no `tmp/b/assets`, opens with `Document.open` as `E`, whose import (`E.features[0]`) has `status` `error` and as `messages[0]` the rendered `asset_missing` text `The STEP file of this import is not in this document's assets folder. Copy the assets folder that came with the document next to it, or import the file again.` (features.md section 4.1). `E.save(tmp / "c" / "a.ptsm")` writes `tmp/c/a.ptsm` and creates no `tmp/c/assets`, and `E.save(tmp / "d" / "a.ptsm")` with `tmp/d/assets/S` holding `stale` leaves that file holding `stale`.
100. A failed asset step stops the save before the document (3.1). With `tmp/a.ptsm` holding `old`: (a) with `tmp/assets/S` a folder, `D.save(tmp / "a.ptsm")` raises `IsADirectoryError` with `errno` `EISDIR`, `filename` `str(tmp / "assets" / S)`, `filename2` None and the text of 3.1 (`[Errno 21] Is a directory: '<filename>'` on Linux); `tmp/a.ptsm` still holds `old`, `tmp/assets/S` is still an empty folder, the save calls none of `os.open`, `os.fsync` and `os.replace` and sends no `mark_saved`, and neither `tmp` nor `tmp/assets` holds a temporary file. (b) With `tmp/assets` a file holding `old` instead, it raises `FileExistsError` with `errno` `EEXIST`, `filename` `str(tmp / "assets")`, `filename2` None and the text of 3.1; `tmp/a.ptsm` and `tmp/assets` still hold `old`, the save sends no `mark_saved`, and `tmp` holds exactly `a.ptsm` and `assets`, with no temporary file.
101. A failed document write keeps the assets written before it (3.1). (a) With `tmp/a.ptsm` a folder, `D.save(tmp / "a.ptsm")` raises `IsADirectoryError` with `filename` `str(tmp / "a.ptsm")`, not the temporary file, `filename2` None and the text of 3.1; `tmp/assets/S` holds the bytes of `S`, the save sends no `mark_saved`, and neither `tmp` nor `tmp/assets` holds a temporary file. (b) A temporary file that cannot be created is reported under the target's name: a `Document()` with one part and no import, saved to `tmp / "missing" / "a.ptsm"`, raises `FileNotFoundError` with `filename` `str(tmp / "missing" / "a.ptsm")`, `filename2` None and the text of 3.1, and `tmp` stays empty.
102. A failure without a file name is reported under the file being written (3.1). With `os.fsync` raising `OSError(errno.ENOSPC, "No space left on device")`, as on a full disk, and `tmp/a.ptsm` holding `old`: (a) when its first call fails, `D.save(tmp / "a.ptsm")` raises an `OSError` with `errno` `ENOSPC`, `filename` `str(tmp / "assets" / S)`, `filename2` None and the text `[Errno <ENOSPC>] No space left on device: '<filename>'`; `tmp/assets` is empty (no `S`, no temporary file), `tmp/a.ptsm` still holds `old`, and the save sends no `mark_saved`. (b) When only its second call fails, the `OSError` has `filename` `str(tmp / "a.ptsm")` and `filename2` None; `tmp/assets/S` holds the bytes of `S`, `tmp/a.ptsm` still holds `old`, `tmp` holds exactly `a.ptsm` and `assets` with no temporary file, and the save sends no `mark_saved`.
103. A failed export write names the file being written (3.7). (a) `export_stl(part, tmp / "a.stl")` of `box(20, 30, 40)` with `tmp/a.stl` a folder raises `IsADirectoryError` with `filename` `str(tmp / "a.stl")`, `filename2` None and the text of 3.1, and `tmp` holds only the folder `a.stl`, with no temporary file. (b) In the setup of test 63, `export_stl([base, lid], tmp / "parts", per_part=True)` with `tmp/parts/Lid.stl` a folder raises `IsADirectoryError` with `filename` `str(tmp / "parts" / "Lid.stl")` and `filename2` None; `tmp/parts/Base.stl` is a binary STL file (written before the failure), and `tmp/parts` holds exactly `Base.stl` and `Lid.stl`, with no temporary file.

**Print suggestions**

104. Split suggestions (3.7, print.md section 3.12). In `Part("P")`: `box(300, 100, 10, position=(150, 50, 0))` (x 0..300, y 0..100). `doc.check()` returns exactly one finding: check `bed_fit`, code `footprint_too_large`, and `suggestion` with `kind` `split`, `planes` a tuple of one `SplitPlane` with `origin` (150, 50, 5) and `normal` (1, 0, 0) within 1e-9, `at` None and `text` `Split at x = 150 mm`; `hash(finding)` does not raise. `doc.check(rotate=[(Axis.Z, 30)])` returns exactly one finding, `footprint_too_large`, whose one plane has `origin` (150, 50, 5) and `normal` (cos 30°, -sin 30°, 0) within 1e-9 and whose `text` is `Split at the plane through (150, 50, 5 mm) with normal (0.866, -0.5, 0)`.
105. Drain hole suggestions (3.7). In `Part("P")`: `box(20, 20, 20)` and `shell(None, 2)` (a closed hollow x and y in [-8, 8], z in [2, 18]). In `doc.check(printer="generic-resin")`, the finding with check `trapped_volumes` has code `enclosed_hollow`, severity `warning` and `suggestion` with `kind` `drain_hole`, `planes` `()`, `at` (X, Y, 2) within 1e-9 with X and Y each -8 or 8, and `text` `Add a drain hole near (X, Y, 2 mm)` with X and Y written `-8` or `8`; every other finding of that report (the overhang of the hollow's ceiling) has `suggestion` None. `doc.check()` (generic FDM) has the `enclosed_hollow` finding with severity `info` and `suggestion` None.
106. Suggestion text without the engine: `partsmith.reports.print_report(report, part_of)`, with `part_of` returning one stub part for any body id and `report` a protocol print health report written in the test with one body and one finding per case. Each shared case of print.md section 3.12 gives a `Finding` whose `suggestion` has the case's words as `text`, its `kind`, `planes` the case's planes as `SplitPlane`s in order (`()` for a drain hole) and `at` the case's point (None for a split); the split without planes gives `suggestion` None, and so does a finding without `suggestion`. One test per case.

**Options of the GUI** (3.5, [ADR 0048](../adr/0048-python-keywords-gui-round-trip-and-python-budgets.md))

In tests 107 to 112, "a call of `f` with the arguments `a`, `b`, ..." means one statement of the generated script that calls `f` with exactly those arguments in that order, written on one line or one argument per line (3.8 rule 11), and `<id>` is the feature's id. Each document of these tests also satisfies the round trip of 3.9.

107. Two-sided extrudes. In `Part("P")`, a sketch on `Plane.XY` holding `Rectangle(80, 50, center=(40, 25))` (features/extrude.md's `SK-RECT`), each in a new document: (a) `extrude(sketch, 20, opposite_distance=10)` stores `"extent": {"kind": "two_sides", "expr": "20", "opposite_expr": "10"}` and no `reverse`, and gives volume 120000 and bounding box (0, 0, -10) to (80, 50, 20) (features/extrude.md test 5); (b) the same with `reverse=True` stores `"reverse": true` as well and gives volume 120000 and bounding box (0, 0, -20) to (80, 50, 10); (c) `extrude(sketch, 20, opposite_distance=0)` stores `"opposite_expr": "0"`, a two-sided extent, and gives volume 80000 (features/extrude.md test 7). `export_python` writes the extrudes as a call of `extrude` with the arguments `sketch_1`, `20`, `opposite_distance=10`, `id="<id>"`; with `sketch_1`, `20`, `opposite_distance=10`, `reverse=True`, `id="<id>"`; and with `sketch_1`, `20`, `opposite_distance=0`, `id="<id>"`.
108. Two-sided extrude arguments, in the order of 3.5. After the sketch of test 107: `extrude(sketch, opposite_distance=10, through_all=True)` raises `ValueError` with the message `extrude() opposite_distance needs a distance.`; `extrude(sketch, 20, symmetric=True, opposite_distance=10)` and `extrude(sketch, symmetric=True, opposite_distance=10, through_all=True)` each raise `ValueError` with the message `extrude() takes symmetric=True or opposite_distance, not both.`; and `extrude(sketch, opposite_distance=10)` raises `ValueError` with the message `extrude() needs exactly one of distance, through_all=True, through_all_both_ways=True, end_face, end_body and end_vertex.` (since M2 item 17, changed by spec first from `extrude() needs exactly one of distance and through_all=True.`); afterwards `len(doc.features)` is 1 (the sketch alone).
109. Two-distance chamfers. In `Part("P")` with `box(20, 20, 20, id="f-box1")` (features/chamfer.md's `CUBE20`), `edge = edges().top().min(Axis.Y)`, the front top edge, whose full reference is `edge(f-box1/front|f-box1/top)`, with the front face first; each in a new document: (a) `chamfer(edge, 1, second_distance=3)` stores `"distance": {"kind": "two_distances", "expr": "1", "second_expr": "3"}` and gives volume 7970, `faces().min(Axis.Y)[0].area` (the front) 380 and `faces().top()[0].area` 340, 1 mm measured on the front (features/chamfer.md test 2); (b) the same with `flip=True` stores `"flip": true` as well and gives volume 7970, front 340 and top 380 (its test 3). `export_python` writes the chamfers as a call of `chamfer` with the arguments `Ref("edge(f-box1/front|f-box1/top)", ...)` (the stored reference as 3.8 rule 9 writes it), `1`, `second_distance=3`, `id="<id>"`, and in (b) with `flip=True` before `id="<id>"`.
110. `chamfer(edges().top(), 1, flip=True)` on `box(20, 20, 20)` raises `ValueError` with the message `chamfer() flip=True needs a second_distance.`, and the document keeps one feature.
111. Reversed pattern directions. In `Part("P")` with `box(10, 10, 10)` (features/linear_pattern.md's `CUBE10`), each in a new document: (a) `linear_pattern(Axis.X, 3, 20, reverse=True)` stores `"direction": {"axis": {"kind": "origin", "axis": "X"}, "count": "3", "spacing": "20", "reverse": true}` and gives bounding box (-45, -5, 0) to (5, 5, 10) (its test 4); (b) `linear_pattern(Axis.X, 3, 20, second=(Axis.Y, 2, 15), second_reverse=True)` stores a `direction` without `reverse` and `"second_direction": {"axis": {"kind": "origin", "axis": "Y"}, "count": "2", "spacing": "15", "reverse": true}`, and gives volume 6000 and bounding box (-5, -20, 0) to (45, 5, 10) (its test 21); (c) `linear_pattern(Axis.X, 3, 20, reverse=True, second=(Axis.Y, 2, 15), second_reverse=True)` stores both and gives volume 6000 and bounding box (-45, -20, 0) to (5, 5, 10). `export_python` writes them as a call of `linear_pattern` with the arguments `Axis.X`, `3`, `20`, `reverse=True`, `id="<id>"`; with `Axis.X`, `3`, `20`, `second=(Axis.Y, 2, 15)`, `second_reverse=True`, `id="<id>"`; and with `Axis.X`, `3`, `20`, `reverse=True`, `second=(Axis.Y, 2, 15)`, `second_reverse=True`, `id="<id>"`.
112. `linear_pattern(Axis.X, 3, 20, second_reverse=True)` on `box(10, 10, 10)` raises `ValueError` with the message `linear_pattern() second_reverse=True needs second=(axis, count, spacing).`, and the document keeps one feature.
113. Dedicated forms across the corpus (3.5, 3.8 rule 6). `export_python` of every example that has a Python twin (delivery.md section 2.8) writes no generic call (a line that starts, after its indentation and an optional `<variable> = `, with `feature(`), except one for `examples/hole/deleted-point.ptsm`, whose hole names the point `e-p2` that its sketch does not have.

**Budgets** (section 5)

114. The budget tests are collected only with their mark. A test without the `budgets` mark runs `python -m pytest --collect-only -q python/tests/test_budgets.py` in a subprocess (the test's own interpreter, from the repository root), with `-m budgets` and without: with it, the tests it lists are exactly the five of section 5, one per row, by their names (`test_row_1_import` to `test_row_5_refs_of_12_edges`); with the default `addopts` of 2.1, it lists none of them. The lines the five print are checked by the python job's step (delivery.md test 10), since running them here would time the release build inside the default suite.
115. The budget check, on literal values, in tests without the `budgets` mark: `median([7, 1, 6, 2, 5, 3, 4])` is 4. `check_budget("import partsmith", 151, 150)` prints `import partsmith: 151.00 ms (budget 150.00 ms)`, emits exactly one `UserWarning`, whose text is `Over budget: import partsmith (151.00 ms > 150.00 ms)`, and returns without raising; `check_budget("import partsmith", 150, 150)` prints `import partsmith: 150.00 ms (budget 150.00 ms)` and emits no warning.

**Parts without volume** (3.3, engine.md section 3.11)

116. A part without volume. `with Part("Block") as block:` `box(20, 30, 40)`, then `export_step(block, tmp / "box.step")`; `tmp / "self-void.step"` holds that file's text edited as engine.md test 162 edits the STEP text of `box.ptsm` into `SELF_VOID` (`self_void` of `tests/support.py`, a copy of the engine's helper with its checks). In a new `Document()` `doc`, `part = doc.import_step(tmp / "self-void.step")` emits exactly one `PartsmithWarning`, with `code` `import_warning`, `feature` the import's id (`doc.features[0].id`), `detail` `read_step: Solid 1 is not valid after repair; booleans with it may fail.`, `cause` None and the message `Document.import_step(): This import kept 1 solid of the STEP file that is not valid and could not be repaired, so the shape this import gives may be wrong, and features that change it later may fail or give a wrong shape.`, and the test file as its `filename`. Then `part.name` is `Block`; `part.volume()` is 0 within 1e-9; `part.area()` is 5200; `part.bounding_box()` is (-10, -15, 0) to (10, 15, 40); `part.center_of_mass()` raises a `PartsmithError` that is not an `EngineError`, with `code` None and the message `Part.center_of_mass(): Body 'Block' has no volume, so it has no center of mass.`, and emits no warning; and `doc.features[0]` has `status` `warning` and as `messages[0]` the `import_warning` text of engine.md test 162. (Before engine.md section 3.11 said so, each of the four measurements raised `EngineError` with code `internal_error`, and the import emitted no warning.)
117. Copies of a part without volume (features.md section 3.5). In the document of test 116 after its import, `with part:` `mirror(Plane.YZ)` raises `FeatureError` with `code` `body_not_valid`, `field` `/body`, `feature_type` `mirror`, `actions` `["Show 'Import 1'"]`, `detail` None, `cause` None and the message `mirror(): Body 'Block' holds a solid from 'Import 1' that is not valid, so this mirror cannot copy it. Repair the STEP file, or export it again from the program that made it.`, and afterwards `len(doc.features)` is 1. The same holds for `mirror(Plane.XY)`. `linear_pattern(Axis.X, 3, 30)` raises the same with `feature_type` `linear_pattern` and the message `linear_pattern(): Body 'Block' holds a solid from 'Import 1' that is not valid, so this linear pattern cannot copy it. Repair the STEP file, or export it again from the program that made it.`, and `part.volume()` is still 0 within 1e-9. (Before features.md section 3.5 said so, both mirrors raised `FeatureError` with code `kernel` and `mirror(): Partsmith's geometry kernel could not build this mirror. Report it with the details.`, and the pattern built with no message and turned the part into three full boxes, `part.volume()` 72000.)

**Linked document and export files** (3.1, 3.7, [ADR 0037](../adr/0037-save-checks-the-file-and-hosts-reach-the-assets-folder.md) option (A))

Tests 118 to 122 use `S`, `D` and `tmp` as tests 97 to 103 do. "A link to `x`" is a symbolic link whose text is `x`, a path relative to the link's folder. Every test of the package makes its links with the `symbolic_link` helper of `python/tests/support.py` (`Path.symlink_to`), tests 98 (c) and (d) and the unit tests included. A unit test checks that no other test file calls `symlink_to` or `os.symlink`. It skips the test, with the OS's error as the reason, in exactly two cases: a `NotImplementedError`, and an `OSError` whose `winerror` is 1314 (`A required privilege is not held by the client`). Windows raises that error without Developer Mode or the "Create symbolic links" privilege. Any other error fails the test. No test skips by the platform's name. A Windows account that can create links runs them all. On Windows, the look with `os.stat` raises the error of a Win32 call. Its `strerror` is Windows's own text (`The system cannot find the file specified`), not `os.strerror(errno.ENOENT)`. In tests 120 (a), 121 (c) and 122 (d) the text of 3.1 therefore uses the error's own `strerror`. That `strerror` is `os.strerror(errno.ENOENT)` only where `os.name != "nt"`. CI runs these tests on Linux, in the `python` job (delivery.md section 2.4). No CI job runs pytest on macOS or Windows (`rust-platforms` runs none): macOS's `ELOOP`, Windows's errors from `os.stat` and the privilege skip are checked by no CI run. Before the merge the tests ran only on Linux. "The same link" means that `os.path.samestat` of its `os.lstat` before and after is true and that `os.readlink` gives the text it gave before. An `os.replace` target behind a link is named by the path `os.path.realpath` gives for it.

118. A linked document is saved through its link (3.1). `tmp/synced/part.ptsm` holds `old`, and `tmp/link.ptsm` is a link to `synced/part.ptsm`. `D.save(tmp / "link.ptsm")` makes, in order, `os.fsync`, `os.replace` onto `tmp/assets/S`, `os.fsync`, `os.replace` onto `tmp/synced/part.ptsm`, and then the `mark_saved` command with the revision of the save's `save_document` reply. The save's `os.open` calls are exactly two, each creating a temporary file whose name starts with `.` and ends with `.tmp`: the asset's in `tmp/assets`, then the document's in the folder `os.path.realpath(tmp / "synced")` names. The save opens no temporary file next to the link. Afterwards `tmp/synced/part.ptsm` holds `D.to_text()` and `tmp/link.ptsm` is the same link. `tmp/assets/S` holds the bytes of `S`, next to the link. `tmp/synced` holds exactly `part.ptsm` (no `assets`, no temporary file), and `tmp` holds exactly `assets`, `link.ptsm` and `synced`. `Document.open(tmp / "link.ptsm")` then gives a document whose `to_text()` equals `D.to_text()` and whose part has volume 6000, with its asset read next to the link.
119. A link to a link (3.1). `tmp/real/part.ptsm` holds `old`, `tmp/b.ptsm` is a link to `real/part.ptsm`, and `tmp/a.ptsm` is a link to `b.ptsm`. A `Document()` with `Part("P")` holding `box(20, 30, 40)`, saved to `tmp / "a.ptsm"`, makes one `os.replace`, onto `tmp/real/part.ptsm`. That file then holds the document's `to_text()`. `tmp/a.ptsm` and `tmp/b.ptsm` are the same links, `tmp/real` holds exactly `part.ptsm`, and `tmp` holds exactly `a.ptsm`, `b.ptsm` and `real`, with no temporary file.
120. Failures through a link (3.1). No case creates a file where a link points, every link is the same link afterwards, and no case sends `mark_saved`. (a) A link that leads to no file: `tmp/synced` is an empty folder and `tmp/link.ptsm` is a link to `synced/part.ptsm`. `D.save(tmp / "link.ptsm")` raises `FileNotFoundError` with `errno` `ENOENT`, `filename` `str(tmp / "link.ptsm")`, `filename2` None and the text of 3.1 (`[Errno 2] No such file or directory: '<filename>'` on Linux and macOS). Step 1 ran before it: `tmp/assets/S` holds the bytes of `S`, and the save's only `os.replace` is onto it. `tmp/synced` is still empty, and `tmp` holds exactly `assets`, `link.ptsm` and `synced`. (b) A loop: `tmp/a.ptsm` is a link to `b.ptsm` and `tmp/b.ptsm` a link to `a.ptsm`. A `Document()` with one part and no import, saved to `tmp / "a.ptsm"`, raises an `OSError` with `filename` `str(tmp / "a.ptsm")` and `filename2` None, whose `errno` is `ELOOP` on Linux and macOS. The save calls no `os.replace`, and `tmp` holds exactly `a.ptsm` and `b.ptsm`. (c) A failed write of the file a link points to: `tmp/synced/part.ptsm` holds `old`, `tmp/link.ptsm` is a link to `synced/part.ptsm`, and `os.fsync` raises `OSError(errno.ENOSPC, "No space left on device")` on its first call, as in test 102. A `Document()` with one part and no import, saved to `tmp / "link.ptsm"`, raises an `OSError` with `errno` `ENOSPC`, `filename` `str(tmp / "link.ptsm")` (the link, not `synced/part.ptsm`) and `filename2` None. `tmp/synced` holds exactly `part.ptsm`, which still holds `old`, with no temporary file. (d) A link to a folder: `tmp/shared/box` is an empty folder and `tmp/link.ptsm` is a link to `shared/box`. A `Document()` with one part and no import, saved to `tmp / "link.ptsm"`, raises an `OSError` with `filename` `str(tmp / "link.ptsm")` and `filename2` None, whose class is `IsADirectoryError` (`errno` `EISDIR`) on Linux and macOS. `tmp/shared/box` is still empty, `tmp/shared` holds exactly `box` (the temporary file in the folder's parent was removed), and `tmp` holds exactly `link.ptsm` and `shared`. (e) A link the operating system refuses to follow: in the setup of (c), `os.stat` raises `PermissionError(errno.EACCES, "Permission denied")` for `tmp/link.ptsm`, as Linux's `fs.protected_symlinks` does for a link another user owns in `/tmp` (a test cannot make such a link without a second user). A `Document()` with one part and no import, saved to `tmp / "link.ptsm"`, raises `PermissionError` with `errno` `EACCES`, `filename` `str(tmp / "link.ptsm")` and `filename2` None. The save calls no `os.open` and no `os.replace`, and `tmp/synced/part.ptsm` still holds `old`. (f) A link that changed during the save: in the setup of (c), with `tmp/other.ptsm` holding `other`, `os.path.realpath` gives `tmp/other.ptsm` for `tmp/link.ptsm`, as if the link had been changed after the look. The same save raises an `OSError` with `errno` `ESTALE`, `filename` `str(tmp / "link.ptsm")` and `filename2` None. It calls no `os.open` and no `os.replace`, `tmp/synced/part.ptsm` still holds `old`, and `tmp/other.ptsm` still holds `other`.
121. An export to a linked path (3.7). In `Part("P")` as `p` with `box(20, 30, 40)`: (a) With `tmp/printer/part.stl` holding `old` and `tmp/out.stl` a link to `printer/part.stl`, `export_stl(p, tmp / "out.stl")` returns `[tmp / "out.stl"]`, the path as given, and makes one `os.replace`, onto `tmp/printer/part.stl`. That file is then a binary STL file of 684 bytes (a box's 12 triangles). `tmp/out.stl` is the same link, and `tmp/printer` holds exactly `part.stl`. (b) In a new document with the parts `base` and `lid` of test 63, with `tmp/parts` a folder holding `Lid.stl`, a link to `../shared/lid.stl`, and `tmp/shared/lid.stl` holding `old`: `export_stl([base, lid], tmp / "parts", per_part=True)` returns `[tmp / "parts" / "Base.stl", tmp / "parts" / "Lid.stl"]`. `Base.stl` is a regular file of 684 bytes, `Lid.stl` is the same link, and `tmp/shared/lid.stl` is a binary STL file of 684 bytes (a box's 12 triangles). `tmp/shared` holds exactly `lid.stl`, and `tmp/parts` holds exactly `Base.stl` and `Lid.stl`, with no temporary file. (c) With `tmp/printer` an empty folder and `tmp/out.stl` a link to `printer/part.stl`, `export_stl(p, tmp / "out.stl")` raises `FileNotFoundError` with `errno` `ENOENT`, `filename` `str(tmp / "out.stl")`, `filename2` None and the text of 3.1. The export calls no `os.replace`. `tmp/out.stl` is the same link, `tmp/printer` is still empty, and `tmp` holds exactly `out.stl` and `printer`, with no temporary file.
122. The link stays as it is (3.1, 2.10). (a) With `tmp/synced/part.ptsm` holding `old` and `tmp/link.ptsm` a link to `synced/part.ptsm`: a `Document()` with `Part("P")` is saved to `tmp / "link.ptsm"`, then `Part("Q")` is added and it is saved there again. After each save `tmp/link.ptsm` is the same link, and after the second `tmp/synced/part.ptsm` holds the document's `to_text()`, which names `Q`. (b) With `tmp/real/out.ptsm` holding `old`, `tmp/out.ptsm` a link whose text is the absolute path of `tmp/real/out.ptsm`, and `tmp/part.py` a script that creates `Document()` and `Part("P")`: `python -m partsmith build <tmp/part.py> -o <tmp/out.ptsm>`, run as `main(["build", str(tmp / "part.py"), "-o", str(tmp / "out.ptsm")])` of `partsmith.__main__` (as `python/tests/test_unit_main.py` runs it), returns `SUCCESS` (0). `tmp/real/out.ptsm` then holds `run_code(<the script's text>)[0].to_text()`, and `tmp/out.ptsm` is the same link. (c) An asset's entry is never written through: in the setup of test 118, with `tmp/assets/S` also a link to `../outside.step` and `tmp/outside.step` holding `stale`, `D.save(tmp / "link.ptsm")` writes `tmp/synced/part.ptsm` as test 118 does and replaces `tmp/assets/S` with a regular file holding the bytes of `S` (test 98 (c)). `tmp/outside.step` still holds `stale`. (d) A build onto a link that leads to no file: with `tmp/synced` an empty folder, `tmp/out.ptsm` a link to `synced/out.ptsm` and the script of (b), `main(["build", str(tmp / "part.py"), "-o", str(tmp / "out.ptsm")])` returns `IO_ERROR` (3). Standard error is `error: Cannot write <tmp/out.ptsm>: <strerror>\n` (2.10), with the error's own `strerror`, which is `No such file or directory` on Linux and macOS. `tmp/out.ptsm` is the same link, and `tmp/synced` is still empty.
123. The file a save or an export replaces keeps its permissions (3.1, 3.7). The test runs where `os.name == "posix"`, with the umask set to `0o022` for its duration. A mode is `stat.S_IMODE` of `os.stat`. A `Document()` holds `Part("P")` with `box(20, 30, 40)` as `p`. (a) With `tmp/synced/part.ptsm` holding `old` with mode `0o664` and `tmp/link.ptsm` a link to `synced/part.ptsm`, saving to `tmp / "link.ptsm"` leaves `tmp/synced/part.ptsm` holding the document's `to_text()` with mode `0o664`. (b) With `tmp/a.ptsm` a regular file of mode `0o600`, saving to `tmp / "a.ptsm"` leaves mode `0o600`. (c) With `tmp/out.stl` a regular file of mode `0o640`, `export_stl(p, tmp / "out.stl")` leaves mode `0o640`. (d) A read-only file behind a link is not replaced, and keeps its mode `0o444`: test 124 (b). (Until the owner's decision of 2026-11-05, (d) checked that the save replaced that file and kept it read-only. Its `read-only` case of `test_t123_a_file_behind_a_link_keeps_its_permissions` in `python/tests/test_documents.py` and the unit test `test_a_read_only_file_behind_a_link_is_replaced_and_stays_read_only` in `python/tests/test_unit_links.py` become refusals: test 124 (b), and a unit test that `write_through_link` raises `PermissionError` before any `os.open`.) (e) Saving to `tmp / "new.ptsm"`, which does not exist, gives it mode `0o644` (`0o666` less the umask).
124. A read-only document or export file is refused (3.1, 3.7, [ADR 0037](../adr/0037-save-checks-the-file-and-hosts-reach-the-assets-folder.md)'s second amendment, option (a)). "Read-only" means mode `0o444`, set with `os.chmod`, which on Windows sets the read-only attribute. A mode is `stat.S_IMODE` of `os.stat`. `D`, `S` and `tmp` are as in tests 97 to 103, links and "the same link" as in tests 118 to 122, and `E` is a `Document()` with no import holding `Part("P")` with `box(20, 30, 40)` as `p`. Each case starts from an empty `tmp`. No case leaves a temporary file, and no case that raises sends `mark_saved`. Every refusal is a `PermissionError` with `errno` `EACCES`, `strerror` `os.strerror(errno.EACCES)` and `filename2` None, whose text is that of 3.1, `[Errno 13] Permission denied: '<filename>'` on Linux and macOS. The cases do not depend on the user. The check reads the permission bits. The cases hold as root too. (a) A document: with `tmp/a.ptsm` holding `old` and read-only, `D.save(tmp / "a.ptsm")` raises the refusal with `filename` `str(tmp / "a.ptsm")`. Step 1 ran before it: `tmp/assets/S` holds the bytes of `S`, the save's only `os.replace` is onto it, and its only `os.open` creates the asset's temporary file. `tmp/a.ptsm` still holds `old` with mode `0o444`, and `tmp` holds exactly `a.ptsm` and `assets`. (b) Behind a link: with `tmp/synced/part.ptsm` holding `old` and read-only, and `tmp/link.ptsm` a link to `synced/part.ptsm`, `E.save(tmp / "link.ptsm")` raises the refusal with `filename` `str(tmp / "link.ptsm")`, the link, not `synced/part.ptsm`. It calls no `os.open` and no `os.replace`. `tmp/synced/part.ptsm` still holds `old` with mode `0o444`, `tmp/synced` holds only `part.ptsm`, and `tmp/link.ptsm` is the same link. (c) An export: with `tmp/out.stl` holding `old` and read-only, `export_stl(p, tmp / "out.stl")` raises the refusal with `filename` `str(tmp / "out.stl")`, calls no `os.open` and no `os.replace`, and `tmp/out.stl` still holds `old` with mode `0o444`. In a new document with the parts `base` and `lid` of test 63, and `tmp/parts` a folder holding only `Lid.stl`, holding `old` and read-only, `export_stl([base, lid], tmp / "parts", per_part=True)` raises the refusal with `filename` `str(tmp / "parts" / "Lid.stl")`. `tmp/parts/Base.stl`, written before it, is a binary STL file of 684 bytes, `Lid.stl` still holds `old` with mode `0o444`, and `tmp/parts` holds exactly `Base.stl` and `Lid.stl`. (d) An asset's entry is still replaced (ADR 0037 decision 5), where `os.name == "posix"` (on Windows `os.replace` cannot replace a file with the read-only attribute): with `tmp/assets/S` holding `stale` and read-only, `D.save(tmp / "a.ptsm")` succeeds and sends `mark_saved`. `tmp/assets/S` is then a regular file holding the bytes of `S`, and `tmp/a.ptsm` holds `D.to_text()`. (e) A build: with `tmp/out.ptsm` holding `old` and read-only, and `tmp/part.py` the script of test 122 (b), `main(["build", str(tmp / "part.py"), "-o", str(tmp / "out.ptsm")])` returns `IO_ERROR` (3). Standard error is exactly `error: Cannot write <tmp/out.ptsm>: Permission denied\n` (2.10, with the error's own `strerror`), and `tmp/out.ptsm` still holds `old`. (Before the owner's decision of 2026-11-05, (a) to (c) and (e) replaced the file and kept it read-only on Linux and macOS.)

**Printer profiles** (3.13, [ADR 0062](../adr/0062-custom-printer-profiles-stored-in-documents-and-kept-by-every-host.md)). `MK4` is the dict `{"id": "my-mk4", "name": "My MK4", "technology": "fdm", "bed": {"kind": "rectangle", "width": 250, "depth": 210, "height": 220}, "layer_height": 0.15, "fit": {"slip": 0.15, "loose": 0.3}}`, and `E11P` the `printer_profile` object of file-format.md's E11, read as a dict.

125. A profile mapping makes a document that stores it: `doc = Document(printer=MK4)`, then `param("clearance", printer.fit.slip, id="p-clear")`, gives `doc.printer == "my-mk4"`, `doc.printer_profile == E11P` with its keys in E11's order, and `doc.to_text()` equal to the E11 text byte for byte.
126. A stored profile needs no argument: `Document.open` of a file holding E11's text emits no `PartsmithWarning`, and its `printer_profile` equals `E11P`.
127. The setter with a mapping stores the profile: on `Document()`, `doc.printer = MK4` gives `doc.printer_profile == E11P`, and then `doc.printer = "generic-fdm"` gives `doc.printer_profile is None`.
128. A profile the engine refuses: `Document(printer={"id": "x", "name": "X", "technology": "fdm", "layer_height": 0.5})` raises `EngineError` with `code` `invalid_profile` and the message `Layer height 0.5 mm is larger than the 0.4 mm nozzle. Use a layer height of 0.4 mm or less.`; with `"id": "generic-fdm"` and no `layer_height` it raises `EngineError` with `code` `profile_id_reserved`.
129. A printer of the wrong type: `Document(printer=5)` raises `TypeError` with the message `Document(): printer must be a printer id (str), a printer profile (a mapping) or None.`
130. A profile for the print check only: in a `Document()` with `Part("P")` and `box(20, 20, 20)`, `doc.check(printer=MK4).profile` is `"my-mk4"`, and afterwards `doc.printer is None` and `doc.printer_profile is None`.
131. Generated code writes the stored profile: `export_python` of the E11 text gives the document line `doc = Document(units="mm", printer={"id": "my-mk4", "name": "My MK4", "technology": "fdm", "bed": {"kind": "rectangle", "width": 250, "depth": 210, "height": 220}, "nozzle_diameter": 0.4, "layer_height": 0.15, "max_overhang_angle": 0.7853981633974483, "max_bridge_length": 10, "fit": {"press": 0.05, "snug": 0.1, "slip": 0.15, "loose": 0.3}})` split by rule 11, with `printer=` and its dict on one line of their own, and `run_code` of the script gives a document whose `to_text()` is the E11 text.

**No stop** (since M2, [ADR 0063](../adr/0063-cancel-through-a-host-flag-outside-the-session.md))

132. Python never stops a call (section 3.10). For every example under `examples/` with a Python twin, the twin's `Document` gives every feature a `status` among `ok`, `warning`, `error`, `suppressed` and `rolled_back`, never `not_run`. `partsmith._core.Session` has no attribute whose name contains `cancel`.

**Adding assets** (since M2, [ADR 0064](../adr/0064-assets-added-to-an-open-document-and-named-by-the-core.md)). `S` and its file are those of tests 97 to 102, `tmp` is an empty folder, and `step-block.ptsm` is `examples/import/step-block.ptsm`.

133. `add_asset` names a file as `import_step` does (3.7). In a `Document()`, `add_asset(<the file of S>)` returns `S`. It adds no part and no feature, and `to_text()` is the same before and after it. `import_step` of the same file in another `Document()` stores an asset of that name.
134. A record names an added asset. In a `Document()` `D2`, with `P = Part("Block")` and `name = D2.add_asset(<the file of S>)`, `feature("import", body=P.id, asset=name, op="new")` has status `ok`, and `P.volume()` is 6000 within 1e-6 relative. With `tmp/b` and `tmp/c` empty folders (a save creates no parent folder, 3.1), `D2.save(tmp / "b" / "a.ptsm")` writes `tmp/b/assets/S` with the bytes of `S`. A `Document()` that only calls `add_asset` and then saves to `tmp / "c" / "a.ptsm"` writes no `assets` folder.
135. Kinds by extension (3.7). A copy of the file of `S` named `part.STP` gives `S` too. A file `logo.ttf` holding `font` gives a name that matches `^[0-9a-f]{64}\.ttf$`. The same bytes in `logo.OTF` give the same 64 digits followed by `.otf`, and other bytes in `other.ttf` give other digits. `add_asset(tmp / "notes.txt")` raises `ValueError` with the message `add_asset(): {path} is not a STEP or font file. Partsmith adds .step, .stp, .ttf and .otf files.`, `{path}` being `str(tmp / "notes.txt")`, and sends no command, also when the file does not exist.
136. A missing file. `add_asset(tmp / "missing.step")` raises `FileNotFoundError` and sends no command.
137. A wrong file at open (engine.md section 4). A copy of `step-block.ptsm` in `tmp/d`, with `tmp/d/assets/S` holding the bytes `hello`: `Document.open(tmp / "d" / "step-block.ptsm")` raises `EngineError` with `code` `asset_mismatch` and the message `The STEP file of 'Import 1' in the assets folder is not the file it imported. Copy the assets folder that came with the document next to it.` Until M2 the message was `Asset S does not match its content hash.`, with `S` written out.

**Printer profiles, continued** (3.13, [ADR 0062](../adr/0062-custom-printer-profiles-stored-in-documents-and-kept-by-every-host.md)), with `MK4` as in tests 125 to 131 and `custom-printer.ptsm` the engine fixture of engine.md section 3.20:

138. A stored profile rebuilds with its values in a fresh session (m2-plan.md gate 12): `Document.open` of `custom-printer.ptsm` emits no `PartsmithWarning`. Its parameter `clearance` has `value` 0.15, and the volume of its part "Block" is 24360 within 1e-6 relative (24480 with `generic-fdm`'s slip of 0.2).
139. A check profile that differs from the stored one is refused: on `Document.open` of `custom-printer.ptsm`, `doc.check(printer={**MK4, "fit": {"slip": 0.3, "loose": 0.4}})` raises `ValueError` with the message `Document.check(): this document stores its own printer 'my-mk4', which differs from the profile given. Give the profile another id, or set Document.printer to it first.` and sends no `analyze_print`. `doc.check(printer=MK4)` returns a report with profile `my-mk4`.

**Assets in generated code** (since M2, [ADR 0093](../adr/0093-export-to-python-in-the-app-and-assets-in-generated-scripts.md); 3.8 rule 13, 3.9). `S`, its file and `step-block.ptsm` are those of tests 133 to 137. `T` is the text of `examples/import/step-block.ptsm`. `C` is the asset name of `examples/sketch/assets/`, `c4c0fd87f2ee8d1542836ba5287b3c20e5ca292fba1210975b920312eebc4692.step`. `tmp` is an empty folder.

140. Generated code adds the asset. `Document.open(examples/import/step-block.ptsm).to_python()`, and the engine's `export_python` of `T`, give exactly this script (with `S` written out where it stands for the name):

```python
from pathlib import Path

from partsmith import *

doc = Document(units="mm")

doc.add_asset(
    Path(__file__).parent / "assets" / "S",
)

body_1 = Part("Body 1", id="b-1")

with body_1:
    feature(
        "import",
        id="f-imp1",
        body="b-1",
        asset="S",
        op="new",
    )
```

141. Nothing changes without assets. For every example without an `import` feature, and for the engine fixtures, `export_python` gives no line that holds `pathlib` or `add_asset`, and every twin's check 4 of delivery.md section 2.8 passes unchanged.
142. Each asset once, in name order. A document with bodies `b-1` and `b-2` and the features `{"id": "f-imp1", "type": "import", "body": "b-1", "asset": "C", "op": "new"}` (`C` written out), `{"id": "f-imp2", "type": "import", "body": "b-2", "asset": "b8d947e1aae9d107df35bea403414dc9ae3df630b84426c70e92770948bdfdb4.step", "op": "new"}` and `{"id": "f-imp3", "type": "import", "body": "b-2", "asset": "b8d947e1aae9d107df35bea403414dc9ae3df630b84426c70e92770948bdfdb4.step", "op": "join", "suppressed": true}`: its script has exactly two `doc.add_asset(` statements, the one for `S`, then the one for `C`. That is the byte order of the names (`b8d9...` before `c4c0...`), not the timeline's, which reads `C` first. The suppressed import's name counts, and `S` is added once. A fourth record `{"id": "f-imp4", "type": "import", "body": "b-2", "asset": "box.step", "op": "join"}`, whose params do not validate (features/import.md test 5), adds no statement.
143. The round trip of a document with an import (3.9). With `code = export_python(T)`, `run_code(code, filename=str(<repository>/examples/import/x.py))` returns one document `D`. `D.to_text() == T` byte for byte, `D.to_python() == code`, `f-imp1` has status `ok`, and the part `b-1` has volume 6000 within 1e-6 relative. The same holds with the text of `examples/import/cut-step-block.ptsm` in place of `T`, where `b-1` has volume 14000, with `intersect-step-block.ptsm`, where it has volume 250, and with `join-step-block.ptsm`, where it has volume 6750, each within 1e-6 relative (their `.expected.json`).
144. A script without its assets. With the working directory `tmp`, `run_code(export_python(T))` raises `FileNotFoundError` whose `filename` is `str(Path("assets") / "b8d947e1aae9d107df35bea403414dc9ae3df630b84426c70e92770948bdfdb4.step")`, and its traceback holds a frame of `Document.add_asset`, which reads the file. `run_code(code, filename=str(tmp / "a.py"))` raises the same error with `filename` `str(tmp / "assets" / "b8d947e1aae9d107df35bea403414dc9ae3df630b84426c70e92770948bdfdb4.step")`. A copy of `examples/import/assets/b8d947e1aae9d107df35bea403414dc9ae3df630b84426c70e92770948bdfdb4.step` in `tmp/assets` makes both runs return a document whose text is `T`.
145. `run_script` reads the folder beside the script. With `tmp/part.py` holding `export_python(T)` and `tmp/assets/b8d947e1aae9d107df35bea403414dc9ae3df630b84426c70e92770948bdfdb4.step` a copy of the file of `S`, `run_script(tmp / "part.py")` returns one document whose text is `T`, with the working directory elsewhere (`os.chdir` to another empty folder for the call).

**Curves of format version 3** (since M2 item 14, sections 2.6, 3.2, 3.4 and 3.8 rule 14, [ADR W2-2C-2](../adr/W2-2C-2-python-names-of-the-curves-and-points-of-splines.md)). Each test runs in a new document, inside `with Part("P"):` and a sketch block on `Plane.XY`, unless it says otherwise. `E-10` and the other records named so are the JSON examples of sketch.md section 2.12. "Stores" compares an entity of the sketch record the block adds with the JSON given, every member equal.

146. Ellipses. `e = Ellipse((40, 25), (20, 0), 10, id="e-10")` stores `E-10`, `{"id": "e-10", "type": "ellipse", "center": [40, 25], "major": [20, 0], "minor_radius": 10}`, and `e.center`, `e.major` and `e.minor` render `e-10.center`, `e-10.major` and `e-10.minor`. `EllipticalArc((0, 0), (20, 0), 10, 0, 90, id="e-11")` stores `E-11`, its `end_angle` the 90 degrees converted to `1.5707963267948966`, and has the attributes `center`, `major`, `minor`, `start` and `end`.
147. Parabolas, hyperbolas and conics. `Parabola((0, 0), (0, 5), -10, 10, id="e-12")`, `Hyperbola((0, 0), (10, 0), 5, -1, 1, id="e-13")` and `Conic((0, 0), (20, 20), (40, 0), 0.5, id="e-14")` store `E-12`, `E-13` and `E-14`. The parabola has `vertex`, `focus`, `start` and `end`, the hyperbola `center`, `vertex`, `start` and `end`, and the conic `start`, `control` and `end`. None of the five adds a constraint.
148. Units of the new fields (3.2). In `Document(units="in")`: `Ellipse((1, 1), (2, 0), 0.5)` stores `center` [25.4, 25.4], `major` [50.8, 0] and `minor_radius` 12.7; `Parabola((0, 0), (0, 1), -1, 2)` stores `start_parameter` -25.4 and `end_parameter` 50.8; `Hyperbola((0, 0), (1, 0), 0.5, -1, 1)` stores `start_parameter` -1 and `end_parameter` 1, as given; `Conic((0, 0), (1, 1), (2, 0), 0.25)` stores `rho` 0.25; and `Spline.fixed([(0, 0), (1, 1), (2, 0)], weights=[1, 0.5, 1])` stores `poles` [[0, 0], [25.4, 25.4], [50.8, 0]] and `weights` [1, 0.5, 1].
149. Unitless fields take numbers (3.2). Each of these raises `TypeError` with the message given, and the document has no feature after the block: `Conic((0, 0), (20, 20), (40, 0), "0.5")`, `Conic() rho takes a number, got str.`; `Hyperbola((0, 0), (10, 0), 5, -1, 1*mm)`, `Hyperbola() end_parameter takes a number, got Expr.`; `Spline.fixed([(0, 0), (10, 10), (20, 0)], knots=[0, 0, 0, True, 1, 1])`, `Spline.fixed() knots takes a number, got bool.`; `Spline.fixed([(0, 0), (10, 10), (20, 0)], degree=2.0)`, `Spline.fixed() degree takes an integer, got float.`
150. Splines on points (3.4). With `p = [Point(0, 0, construction=True, id="e-21"), Point(10, 20, construction=True, id="e-22"), Point(30, 20, construction=True, id="e-23"), Point(40, 0, construction=True, id="e-24")]`, `Spline.control(p, id="e-20")` stores `E-20`, its `degree` 3 and `knots` [0, 0, 0, 0, 1, 1, 1, 1] from the defaults. With three construction points `e-26` to `e-28`, `Spline.control(q, degree=2, knots=[0, 1, 2, 3], weights=[1, 2, 1], periodic=True, id="e-25")` stores `E-25`. With three construction points `e-31` to `e-33`, `Spline.through(r, id="e-30")` stores `E-30`. The defaults of `Spline.control` give six poles `knots` [0, 0, 0, 0, 1, 2, 3, 3, 3, 3], two poles `degree` 1 and `knots` [0, 0, 1, 1], and three poles with `periodic=True` `degree` 2 and `knots` [0, 1, 2, 3].
151. Spline arguments (3.4), in two sketch blocks on `Plane.XY` of one document inside `with Part("P"):`. The first block holds `line = Line((0, 0), (10, 0))`, `a = Point(0, 0, id="e-a")`, `b = Point(10, 10)` and `c = Point(20, 0)`, then three calls, each inside `pytest.raises(TypeError)` within the block: `Spline.control([a, line.end])` with the message `Spline.control() takes Point entities of this sketch; got PointRef.`, `Spline.through([(0, 0), (10, 10)])` with `Spline.through() takes Point entities of this sketch; got tuple.` and `Spline([a, b])` with `Spline() is made with Spline.through(), Spline.control() or Spline.fixed().`. It ends with `s = Spline.through([a, b, c], periodic=True)` and `Coincident(s.start, Point(50, 50))`. The block's end raises `FeatureError` whose message holds the sketch crate's `InvalidPointRole` explanation `a closed spline has no start or end` (sketch.md section 3.20.11), and `len(doc.features)` is 0. In the second block, `Spline.through([a, Point(5, 5)])` raises `ValueError` with `Spline.through() takes points of this sketch; Point 'e-a' belongs to another sketch.`, the block ends with that error, and `len(doc.features)` is still 0.
152. Fixed splines. `Spline.fixed([(0, 0), (10, 10), (20, 0)], degree=2, weights=[1, 0.7071067811865476, 1], id="e-40")` stores `E-40`, its `knots` [0, 0, 0, 1, 1, 1] from the default. `Spline.fixed([(0, 0), (60, 30), (-20, 30), (40, 0)], id="e-1")` stores the `fixed_spline` of features/sketch.md test 60.
153. Generated code of every curve kind (3.8 rule 14). For a document with no parameters, the body `b-1` named "Body 1" and only `f-sk1` on XY, whose entities are, in order, `E-10`, `E-11`, `E-12`, `E-13`, `E-14`, the construction points `e-21` to `e-24` of test 150, `E-20`, construction points `e-31` (0, 0), `e-32` (10, 10) and `e-33` (20, 0), `E-30` and `E-40`, with no constraints, `export_python` writes after the document and part lines exactly:

```python
with Sketch(Plane.XY, id="f-sk1"):
    Ellipse((40, 25), (20, 0), 10, id="e-10")
    EllipticalArc((0, 0), (20, 0), 10, 0*rad, 1.5707963267948966*rad, id="e-11")
    Parabola((0, 0), (0, 5), -10, 10, id="e-12")
    Hyperbola((0, 0), (10, 0), 5, -1, 1, id="e-13")
    Conic((0, 0), (20, 20), (40, 0), 0.5, id="e-14")
    point_1 = Point(0, 0, construction=True, id="e-21")
    point_2 = Point(10, 20, construction=True, id="e-22")
    point_3 = Point(30, 20, construction=True, id="e-23")
    point_4 = Point(40, 0, construction=True, id="e-24")
    Spline.control([point_1, point_2, point_3, point_4], id="e-20")
    point_5 = Point(0, 0, construction=True, id="e-31")
    point_6 = Point(10, 10, construction=True, id="e-32")
    point_7 = Point(20, 0, construction=True, id="e-33")
    Spline.through([point_5, point_6, point_7], id="e-30")
    Spline.fixed(
        [(0, 0), (10, 10), (20, 0)],
        weights=[1, 0.7071067811865476, 1],
        id="e-40",
    )
```

`E-40`'s degree 2 and knots `[0, 0, 0, 1, 1, 1]` are section 3.4's defaults for three open poles. Its statement writes `weights=` alone. On one line it would be 92 characters long, and rule 11 splits it. `run_code` of the script gives the document's text back byte for byte (3.9).
154. The twin of a tool example (3.8, 3.9, delivery.md section 2.8). `export_python` of `examples/sketch/tool-control-point-spline.ptsm` (features/sketch.md test 58, its body `b-1` named "Body 1" as the other tool examples have it) is exactly this script, its twin:

```python
from partsmith import *

doc = Document(units="mm")

body_1 = Part("Body 1", id="b-1")

with body_1:
    with Sketch(Plane.XY, id="f-sk1") as sketch_1:
        point_1 = Point(0, 0, construction=True, id="e-1")
        point_2 = Point(10, 20, construction=True, id="e-2")
        point_3 = Point(30, 20, construction=True, id="e-3")
        point_4 = Point(40, 0, construction=True, id="e-4")
        bspline_1 = Spline.control([point_1, point_2, point_3, point_4], id="e-5")
        line_1 = Line((40, 0), (0, 0), id="e-6")
        Fix(point_1, id="c-1")
        Fix(point_2, id="c-2")
        Fix(point_3, id="c-3")
        Fix(point_4, id="c-4")
        Coincident(bspline_1.end, line_1.start, id="c-5")
        Coincident(line_1.end, bspline_1.start, id="c-6")
    extrude(sketch_1, 10, id="f-ext1")
```

The round trip of 3.9 holds for it and for each other example of features/sketch.md tests 53 to 60 with its twin. Test 53's twin writes the ellipse as `ellipse_1 = Ellipse((0, 0), (30, 0), 15, id="e-1")` and its constraints on `ellipse_1.center`, `ellipse_1.major` and `ellipse_1.minor`, and test 60's writes `Spline.fixed([(0, 0), (60, 30), (-20, 30), (40, 0)], id="e-1")`.
155. A spline before its points (3.8 rule 14). For a document like test 153's whose sketch holds `E-20` first and its poles `e-21` to `e-24` after it, `export_python` writes the sketch in the generic form, one statement that starts `feature(` with `"sketch"`, and the round trip of 3.9 holds.

**Extents of extrude and revolve** (since M2 item 17, sections 2.7 and 3.5, features/extrude.md and features/revolve.md, Python). `PLATE` is a new document with `with Part("Plate") as plate:` holding `box(40, 40, 5, position=(0, 0, 30), id="f-box1")` (x and y -20 to 20, z 30 to 35) and `with Sketch(Plane.XY) as sketch: Circle(5)`; the calls below run inside `with plate:`. Volumes hold within 1e-6 relative.

156. Up to a face. In `PLATE`, `extrude(sketch, end_face=faces().bottom())` stores `"extent": {"kind": "up_to_face", "body": <plate's id>, "face": <the full reference of f-box1/bottom>}` and op `join`, and gives the plate the volume 10356.194490 and the bounding box (-20, -20, 0) to (20, 20, 35).
157. Up to a body and a vertex. In `PLATE`, each in a new document: `extrude(sketch, end_body=plate)` stores `{"kind": "up_to_body", "target": <plate's id>}`, and `extrude(sketch, end_vertex=vertices().bottom().min(Axis.X).min(Axis.Y))` stores `{"kind": "up_to_vertex", "body": <plate's id>, "vertex": <the full reference of the vertex at (-20, -20, 30)>}`. Each gives the volume 10356.194490.
158. Through all both ways. In `PLATE`, `extrude(sketch, through_all_both_ways=True, op="cut")` stores `{"kind": "through_all_both"}` and op `cut`, with no `reverse`, and gives the volume 7607.300918.
159. A taper and an offset start, each in a new document with `with Part("Boss"):` and a sketch on `Plane.XY` holding `Circle(5)`: `extrude(sketch, 10, taper_angle=-5*deg)` stores `"extent": {"kind": "distance", "expr": "10", "taper": "-5 deg"}` and gives the volume 655.986821 and the bounding box (-5, -5, 0) to (5, 5, 10); `extrude(sketch, 10, start_offset=5)` stores `"start": {"kind": "offset", "expr": "5"}` before `extent` and gives the volume 785.398163 and the bounding box (-5, -5, 5) to (5, 5, 15).
160. A start face. In `PLATE`, `extrude(sketch, 5, start_face=faces().top())` stores `"start": {"kind": "face", "body": <plate's id>, "face": <the full reference of f-box1/top>}` and `"extent": {"kind": "distance", "expr": "5"}`, and gives the volume 8392.699082 and the bounding box (-20, -20, 30) to (20, 20, 40).
161. The extrude checks in their order (3.5). In `PLATE`, each raises the error given and sends nothing. `len(doc.features)` stays 2: `extrude(sketch, 10, end_body=plate)`, `ValueError` `extrude() needs exactly one of distance, through_all=True, through_all_both_ways=True, end_face, end_body and end_vertex.`; `extrude(sketch, 10, symmetric=True, taper_angle=5)` and `extrude(sketch, through_all_both_ways=True, taper_angle=5)`, `ValueError` `extrude() taper_angle cannot be used with symmetric=True, opposite_distance or through_all_both_ways=True.`; `extrude(sketch, 10, start_offset=2, start_face=faces().top())`, `ValueError` `extrude() takes start_offset or start_face, not both.`; `extrude(sketch, through_all_both_ways=True, start_offset=2)`, `ValueError` `extrude() through_all_both_ways=True starts on the sketch plane and takes no start_offset or start_face.`; `extrude(sketch, end_face=Ref("f-box1/bottom", "plane|n=0,0,-1|c=0,0,30|a=1600|adj=4,4"))`, `ValueError` `extrude() end_face=Ref(...) needs part=, the part the face belongs to.`; `extrude(sketch, end_face=faces())`, `SelectionError` `Expected exactly one face, got 6.`; and `extrude(sketch, end_vertex=edges().top())`, `SelectionError` `extrude() takes vertices, got edges.`
162. Revolve two sides and symmetric. Each in a new document, with `with Part("P"):` and a sketch on `Plane.XZ` holding `Rectangle(10, 10, center=(15, 5))` (x 10 to 20, z 0 to 10): `revolve(sketch, Axis.Z, 90, opposite_angle=45)` stores `"extent": {"kind": "two_sides", "expr": "90", "opposite_expr": "45"}` and gives the volume 3534.291735; `revolve(sketch, Axis.Z, 60, symmetric=True)` stores `"extent": {"kind": "symmetric", "expr": "60"}` and gives the volume 1570.796327.
163. The revolve checks in their order (3.5). After test 162's sketch, each raises `ValueError` with the message given and sends nothing: `revolve(sketch, Axis.Z, 90, symmetric=True, opposite_angle=45)`, `revolve() takes symmetric=True or opposite_angle, not both.`; `revolve(sketch, Axis.Z, symmetric=True)`, `revolve() symmetric=True needs an angle.`; `revolve(sketch, Axis.Z, opposite_angle=45)`, `revolve() opposite_angle needs an angle.`
164. Generated code of the new options (features/extrude.md and features/revolve.md, Python). `export_python` writes test 156's extrude as a call of `extrude` with the arguments `sketch_1`, `end_face=` the stored reference as 3.8 rule 9 writes a face with `part=plate`, and `id="<id>"`; test 158's with `sketch_1`, `through_all_both_ways=True`, `op="cut"` and `id`; test 159's as `extrude(sketch_1, 10, taper_angle=-5*deg, id="<id>")` and `extrude(sketch_1, 10, start_offset=5, id="<id>")`; and test 162's revolves as `revolve(sketch_1, Axis.Z, 90, opposite_angle=45, id="<id>")` and `revolve(sketch_1, Axis.Z, 60, symmetric=True, id="<id>")` (rule 7 names the sketch `sketch_1`). Each document round-trips by 3.9.
165. Documents the UI writes (3.9, ui.md E-160). `ui/e2e/fixtures/gui/sketch-curves.ptsm`, `extents.ptsm` and `revolve-sides.ptsm` pass the first form of 3.9 with `F` that folder, and the scripts the UI saved beside them pass its steps 2, 3 and 5 (delivery.md section 2.8, check 4).
166. A parameter named like a new class (2.3, 3.8 rule 7). `export_python` of a document whose one parameter is `{"id": "p-s", "name": "Spline", "expr": "5 mm"}` writes the parameter line `Spline_2 = param("Spline", 5*mm, id="p-s")`, and the round trip of 3.9 holds.

## 7. Open issues

1. **`param` ranges.** The technical design's `param("wall", 2*mm, min=..., max=...)` needs `min` and `max` fields on `Parameter`, which the architecture does not have; deferred.
2. **Ids in generated code.** Exact round trips require every id in the script (`id="..."`), which costs some readability. Dropping them would need a deterministic mapping of GUI ids, which ADR 0008's random ids do not allow.
3. **Rollback position in generated code.** `rollback(...)` is emitted last, so every feature runs during the script, including features after the marker; the round trip therefore requires that all features build with the marker cleared.
4. **Imported STEP in scripts.** Resolved in M2 by [ADR 0093](../adr/0093-export-to-python-in-the-app-and-assets-in-generated-scripts.md): generated code adds each asset from the `assets` folder beside the script (3.8 rule 13), and round trips hold for documents with imports (3.9). Before that: no protocol command added an asset without importing, so generated code for a document with an `import` feature (generic form `feature("import", id=..., body=..., asset="<name>", op="new")`, features/import.md) fails with `asset_missing` when run in a fresh document. Round trips exclude such documents in M1. Partly resolved in M2 by [ADR 0064](../adr/0064-assets-added-to-an-open-document-and-named-by-the-core.md): `Document.add_asset(path)` lets a script add the file before the record that names it. Generated code still writes the record without adding the file. It has no path to the file's bytes. Where generated code finds them is item 33's Python work (m2-plan.md). Round trips still leave such documents out (3.9).
5. **Default regions.** `extrude(sketch)` stores every region of the sketch. When the sketch has a hole region and an outer region, both are stored and the hole is filled; build123d users may expect the outer region only. Code generation omits `regions` only when the stored list equals all regions in solved order.
6. **Reserved sketch references.** Resolved: `Sketch.ORIGIN`, `Sketch.X_AXIS` and `Sketch.Y_AXIS` (2.6, 3.4) store sketch.md 3.16's `origin`, `x_axis` and `y_axis`, and code generation writes sketches that use them as `with Sketch(...)` blocks with these names (3.8 rule 9; tests 83 to 85). They are deliberately not `Axis.X` and `Axis.Y`, which are model axes, while the sketch axes follow the sketch plane.
7. **Headless picks.** Resolved by engine.md section 3.9 (its open issue 10): a headless pick names the element by `mesh_id` 0, its `body` and its position among the elements of its kind of that body in `list_elements` order, and protocol.md's `Pick` has the optional `body` that headless picks set. Section 3.6 sends the element's part's body as `body`.
8. **Warnings after edits.** The study (PY3) says `cause` is None in scripts unless an edit in the same session started it, but a feature function's own new feature never has a cause. Section 3.2 therefore emits a warning for each problem that `Param.set`, `Document.set_units`, `rollback` and the `printer` setter add, which is where a script sees a cause; the edit is kept, as in the UI.
9. **Reasons are not attributes.** The error guidelines list `code`, `field`, `suggestion`, `actions`, `candidates`, `cause` and `detail` for Python, and section 4 follows them; the loss reason that cli.md prints (recompute.md `LossReason`) is not an attribute, since its words are in the message.
10. **A document file that is a symbolic link.** Resolved by the owner's choice of 2026-11-04, [ADR 0037](../adr/0037-save-checks-the-file-and-hosts-reach-the-assets-folder.md) option (A). `save` and the export functions write a linked file through the link to the file it points to and keep the link (3.1, 3.7, tests 118 to 123), as the desktop does (desktop.md section 3.4 step 4.1, its test 51). The assets stay next to the link (ADR 0037 decision 6). Before wave F, `os.replace` replaced the link with a regular file. The file it pointed to kept the old text. A link that leads to no file fails the write, as the desktop's `canonicalize` does (desktop.md section 3.4 step 4.1, its test 72). Creating the file the link names, as `open(path, "w")` does, was not taken: it can create a file in a folder the caller never named, and the hosts would differ. The CLI's own atomic write also follows a link. Before wave G, `partsmith export --output` (cli.md section 3.4) and `partsmith schema --write` (cli.md section 3.5) replaced a link that leads to no file with a regular file. Since the owner's decision of 2026-11-05 they fail there and keep the link (cli.md section 3.7, open issue 12).
11. **Budgets on the development container and on CI.** Measured on 2026-10-28 in the development container (4 cores, the build `maturin develop --release` installs), with the rules of section 5: row 1 61 ms; row 2 0.18 ms (`box`), 0.48 ms (`faces().top()`) and 0.08 ms (`volume`); row 3 3872 ms, over its 1300 ms, while the engine's own `open_document` row of the same document measured 2698 ms against its 1 s on the same container (`cargo bench -p partsmith-engine --bench budgets`); row 4 2.09 ms (the largest, `max(Axis.X)`); row 5 0.96 ms. Row 3 rests on the engine's full-rebuild budget, so it is checked when the engine's row is, on the reference machine, which does not exist yet (delivery.md section 1.2). Row 3 was 1300 ms until the full-rebuild budget became 1.8 s on 2026-11-05. It is 2100 ms since then ([ADR 0057](../adr/0057-budgets-set-from-the-measured-median-plus-20-percent.md)). A test of `test_budgets.py` checks that the row's text and its budget follow technical design section 14. On 2026-11-06 row 3 read 2290 ms here, over its 2100 ms, as the engine's own full rebuild is over its 1.8 s here (2.07 s). Until then it warns on every run (section 5), in CI and on development machines, and a warning that is not about row 3 points at the Python package.
12. **A read-only document or export file.** Resolved: the owner chose option (a) on 2026-11-05. Wave G's link-writes track builds it. Before wave G, Python's write replaced a read-only target where a rename can (Linux and macOS) and kept it read-only (3.1), as the CLI did. The desktop refuses one with `Denied` (`the file is read-only`, desktop.md section 3.4 step 4.2). Python's own `open(path, "w")` raises `PermissionError` there for any user but root. Behind a link the read-only file is often a shared one that another user protects. [ADR 0037](../adr/0037-save-checks-the-file-and-hosts-reach-the-assets-folder.md)'s second amendment of 2026-11-04 gave the options: (a) Python refuses a read-only document or export file (no write bit set) before it writes, with `PermissionError` (`errno.EACCES`) naming the path as given, as the desktop does, and keeps replacing a read-only wrong asset (ADR 0037 decision 5), or (b) Python stays as built, like the CLI. The owner chose (a) on 2026-11-05. The document and export writes now refuse such a file before its temporary file is created, on every OS (3.1, test 124). ADR 0037's amendment of 2026-11-05 records two choices of the owner's rule: the document's refusal comes after its assets are written, and the check runs on Windows too. By the owner's rule of 2026-11-05 the CLI refuses a read-only file too (cli.md open issue 14).
13. **A script whose asset is moved (since M2).** Generated code reads each asset by its content name in `assets` beside the script (3.8 rule 13). A user who copies only the script, or renames its assets folder, gets `FileNotFoundError` naming the path. A script that takes the folder from an argument or an environment variable would let one script serve several folders, at the cost of a convention every generated script would carry. It waits for scripts in the GUI timeline (section 1, Later), whose files the document holds.
14. **Coordinates for spline points** (since M2 item 14). `Spline.through` and `Spline.control` take `Point` entities only ([ADR W2-2C-2](../adr/W2-2C-2-python-names-of-the-curves-and-points-of-splines.md) decision 2). A script makes the points first, as generated code does. build123d's `Spline(*points)` takes coordinates. A form with tuples would make construction points before the spline, as the tool's recipe does in the core (sketch.md section 3.21.1). It waits for item 24 (wave 3), which runs the core's recipes from Python for `Rectangle` and `Polygon` (section 1) and can run the spline recipes the same way. Python then never builds an entity the core does not.
