# swbuild plan

A Python SDK and MCP server that lets an agent design Stormworks vehicles by writing ordinary Python. The script compiles to vehicle XML the game can load. This plan follows [RESEARCH.md](RESEARCH.md). Phase 0 stops here: no library code until milestone 2.

The language is Python on purpose. sw-built-suit already showed that a custom language can round-trip the game's files. Agents write Python more reliably than they write a language that exists in one repository, and a Python script can be the session log for both code-mode and the small no-code tools.

## Architecture

```text
script or MCP edit
        │
        ▼
   Python API          box, mirror, array, place, wire
        │
        ▼
   core model          parts, orientations, links, raw XML leftovers
        │
        ├── validator ──► diagnostics with script line numbers
        ├── stats / renders
        ▼
   XML compiler        data_version 3 vehicle file
        │
        ▼
   project draft       export only under a new filename
```

The core model is the only place a part exists. The API mutates it. The XML compiler reads it. The decompiler fills it, then pretty-prints Python that would build it again. MCP tools either run a script in a sandbox or apply one edit and append the matching Python to the session script. Code and no-code edits stay one program.

Processes:

- The MCP server (or the CLI) is the parent. It holds the session, the project directory, and the only permission to write files.
- `run_build` runs the user script in a child process. The child returns a serialised model on a pipe. It cannot see the Stormworks vehicles folder.
- Rendering runs in the parent from the model, after the child exits. A bad script cannot spend the parent's time inside matplotlib or a mesh loader.
- In-game telemetry (milestone 8) is an addon the user installs. It talks to a localhost endpoint the parent opens on request. The build path does not require the game.

Out of the first seven milestones, on purpose: a physics engine, a hull-preset library, a 30-tool microcontroller editor, and any copy of another project's source.

## Module layout

```text
pyproject.toml          # uv, requires-python >= 3.12
README.md
docs/
  RESEARCH.md
  PLAN.md
swbuild/
  __init__.py           # public re-exports: Vehicle, parts, orientations
  py.typed
  core/
    model.py            # Vehicle, Body, Component, Link, McEmbed
    orient.py           # the 24 named rotations and raw matrices
    xmlio.py            # lossless DOM
    load.py             # XML -> model
    save.py             # model -> XML
  catalog/
    schema.py           # PartDef, LogicPort, Voxel, Surface
    import_defs.py      # read rom/data/definitions into catalog JSON
    generate.py         # catalog JSON -> parts.py and parts.pyi
  api/
    vehicle.py          # Vehicle builder: place, box, mirror, array, wire, save
    handles.py          # PartHandle and typed ports
    hull.py             # hull_from_profile
    group.py            # subassemblies
    parts.py            # generated; fixture catalog checked in
    parts.pyi
  validate/
    checks.py           # overlaps, support, ports, rotations
    report.py           # line-numbered diagnostics
  runner/
    sandbox.py          # subprocess, limits, import allowlist
  feedback/
    stats.py            # count, mass, centre of mass, buoyancy estimate
    render.py           # top, side, front, iso PNG
  decompile/
    patterns.py         # boxes, mirrors, arrays
    emit.py             # model -> Python source
  mcp/
    server.py           # MCPServer
    session.py          # script text + model, kept in lockstep
    tools.py
    resources.py
tests/
  fixtures/             # README plus authored XML and scripts. No game files.
  test_roundtrip.py
  test_api.py
  test_validate.py
  test_render.py
  test_mcp.py
evals/
  tasks/                # about 10 task files
  run.py
  score.py
```

`pyright` strict is enabled for `swbuild/__init__.py`, `swbuild/api`, and `swbuild/core`. Generated `parts.py` is checked as a normal library module. The MCP layer and the sandbox are typed, and they are allowed a slightly wider config if the SDK's types force it; the public builder API is not.

Tooling: `uv`, `ruff`, `pyright`, `pytest`. The README's install line is `uv sync`. An optional extra `[game]` later adds whatever milestone 8 needs for the telemetry client. The core install has no native extension.

Dependency direction: `core` does not import `api`, `mcp`, or `runner`. `catalog` does not import `api`. `api` imports `core` and the generated parts. `validate`, `feedback`, `decompile`, `runner`, and `mcp` sit on top.

## Data model

### Vehicle

```text
Vehicle
  name: str
  root_attrs: list[(key, value)]     # file order, includes data_version, bodies_id, is_static
  editor_placement_offset: RawElement | None
  authors: RawElement
  bodies: list[Body]
  links: list[Link]
  extra: list[RawElement]            # unknown top-level elements
  source_map: SourceMap              # component id -> script line
```

New vehicles start as `data_version="3"`, one body, empty authors, empty links.

### Body

```text
Body
  unique_id: int
  attrs: list[(key, value)]
  transforms: list[RawElement]       # initial_local_transform, local_transform, kept raw
  components: list[Component]
  extra: list[RawElement]
```

A body is a merge. `place` writes into the current body. A group that must articulate (a hinge, a piston) gets its own body, using the catalog's child-link offset. Milestone 3 places static parts on one body. Multi-body parts land with the catalog, once the child-link fields are read from definitions.

### Component

```text
Component
  definition_id: str                 # d; absent in file means 01_block
  origin: tuple[int, int, int]      # vp
  rotation: Rotation                 # one of the 24, or RawMatrix
  rotation_explicit: bool            # False when the file omitted r
  mirror: int                        # t bitfield, 0 if absent
  paint: Paint                       # sc, and optional bc, ac, gc
  props: list[Prop]                  # other o attributes and children, in order
  logic_slots: RawElement | None
  microcontroller: Microcontroller | None
  source_line: int | None
```

`Rotation` is either a named member of the 24 or a `RawMatrix` of nine integers. Named members cover everything the API can place. `RawMatrix` exists so a pipe stretched in XML still round-trips, and so the validator can say "this orientation is not one of the 24".

`rotation_explicit` is load-bearing. Saving a component that was loaded without `r` omits `r` again. Saving a component the API placed always writes `r`. The geometric interpretation of an omitted `r` is a milestone 2 experiment (research section 1.4) and stays a function `assumed_rotation(component) -> Rotation` with a single implementation, covered by fixtures once we have them.

### Paint

```text
Paint
  surfaces: tuple[str | None, ...]   # hex RRGGBB, or None for "x"
  base: str | None                   # bc
  additive: str | None               # ac
  glow: str | None                   # gc
```

The length of `surfaces` is the definition's surface count. A single colour fills every surface. `None` in the tuple is written `x`.

### Link

```text
Link
  type: NodeType                     # 0..8; 0 may be omitted on write
  a: tuple[int, int, int]
  b: tuple[int, int, int]
  endpoints: tuple[PortRef, PortRef] | None   # filled when both voxels resolve
```

Unresolved links are kept. `wire()` creates a resolved link and records the script line.

`NodeType` is `BOOL, NUMBER, POWER, FLUID, ELECTRIC, COMPOSITE, VIDEO, AUDIO, ROPE`.

### Microcontroller

Milestone 2 stores the `<microprocessor_definition>` element raw on the component so a vehicle that contains chips still round-trips. Milestone 8 parses it into the structure in the research note (nodes, components, bridges, states, Lua script bytes). The core type can be a `RawElement` until then, wrapped so callers can tell a chip from a block.

### Catalog entry

```text
PartDef
  id: str
  title: str
  description: str
  mass: float
  kind: int                          # definition type attribute
  voxels: tuple[Voxel, ...]
  surfaces: tuple[Surface, ...]
  buoyancy_surfaces: tuple[Surface, ...]
  ports: tuple[PortDef, ...]
  child: ChildLink | None
  props: dict[str, PropSpec]
```

`PortDef` has `label`, `direction` (`IN` or `OUT`), `type`, `position`, `orientation`. World position is `origin + rotation.apply(position)`, with mirror applied in part space before the rotation.

The generator turns each `PartDef` into a class. Instances of that class are not the placed part; they are the token passed to `place`. `place` returns a `PartHandle` whose attributes are the ports, typed `BoolIn`, `NumberOut`, and so on.

### Source map

Every mutating API call stores the caller's filename and line. The sandbox runs the script under a known filename. Validator messages look like:

```text
skiff.py:7: error: PilotSeat at (0, 2, 2) overlaps Block at (0, 2, 2)
skiff.py:9: error: wire seat.axis_ws -> eng.throttle: bool output to number input
```

### Lossless leftovers

`RawElement` is the DOM node: tag, ordered attributes (names may start with digits), ordered children, raw attribute text, quote character, self-closing flag. Load parses into the typed fields it understands and keeps the rest on the object. Save writes typed fields in the game's usual order and then the leftovers. A byte-identical round trip is the goal for files the game wrote. Files we create have a stable, documented layout and are not required to match one particular editor save byte for byte; a second test checks that the game-relevant projection (parts, origins, rotations, paint, links, bodies) matches.

The DOM lives in `xmlio.py`. It is not ElementTree.

## Python API

Public import:

```python
from swbuild import (
    Vehicle,
    parts,
    NORTH, SOUTH, EAST, WEST, UP, DOWN,
    NORTH_UP,  # and the other 23 names
)
```

`NORTH` and the other five are axis vectors. `NORTH_UP` and the other 23 are orientations. Passing `facing=NORTH` means `NORTH_UP` when the facing is horizontal, and `UP_NORTH` when the facing is `UP`, matching the table in the research note.

### Calls

```python
v = Vehicle("skiff")

handle = v.place(parts.PilotSeat, at=(0, 2, 2), facing=NORTH, paint="C2C3C7")
v.box(parts.Block, (0, 0, 0), (2, 1, 8))          # inclusive voxel range of origins
v.remove(handle)
v.remove_region((0, 0, 0), (2, 0, 4))

with v.mirror(axis="x"):                          # reflect recorded placements
    v.box(parts.Block, (0, 0, 0), (2, 1, 8))
    v.place(parts.Wedge, at=(2, 1, 0), facing=NORTH)

v.array(parts.Block, at=(0, 0, 0), step=(1, 0, 0), count=4)
v.hull_from_profile(
    stations=[(0.0, 1.0, 0.5), (4.0, 2.0, 1.0), (8.0, 1.0, 0.5)],
    # z, half-beam, depth, in voxels
)

with v.group("engine_bay", at=(0, 1, 6), facing=NORTH) as bay:
    motor = bay.place(parts.SmallElectricMotor, at=(0, 0, 0))

v.wire(seat.axis_ws, motor.throttle)
v.paint(handle, "1A1C21")
v.paint_surfaces(handle, {0: "A52A2A"})          # one face; others unchanged

v.save("skiff")                                  # project draft, never the game folder
```

`place` and `box` default to `NORTH_UP` and the catalog's default colour when paint is omitted. `box` rejects a part whose voxel footprint is not 1×1×1 in milestone 3; larger parts are placed one at a time until a packing rule exists.

`mirror` records placements inside the block and writes the reflected copies when the block exits. Reflection is a proper rotation when one exists, and a `t` mirror flag plus a rotation when it does not (the 2×4 pyramids). The axis is in world space, through the origin, unless `origin=` is passed.

`array` is `place` repeated along `step`. The decompiler looks for this pattern first.

`hull_from_profile` fills a solid half-hull of blocks from station to station, mirrors it, and skins the outer surface with wedges where a wedge's unrotated shape matches the step. Stations that need a non-standard slope stay blocks and produce a warning that names the station. This is a helper, not a shipyard. It does not offer presets.

`group` is a subassembly with its own origin and facing. Nested groups compose rotations. A group can be built once and `v.instance(group, at=..., facing=...)` can stamp it. Instances copy components; they do not create a game-level prefab, because the game has no such reference in the vehicle file.

`wire` checks direction and type against the catalog before it records a link. Power, fluid, and electric accept a pair of ports whose voxels will touch, and also an explicit link, because the game uses both. The validator reports a pair that neither touches nor has a link.

`save` writes `<project>/drafts/<name>/<n>.xml` and updates `latest`. It does not look at `%APPDATA%`. Export is a different function, used by the MCP `save` tool when the caller sets `export=True`.

### Script 1: skiff

The smallest vehicle that has a seat, a motor, and a wire. Milestone 3.

```python
from swbuild import Vehicle, parts, NORTH

v = Vehicle("skiff")
with v.mirror(axis="x"):
    v.box(parts.Block, (0, 0, 0), (2, 0, 8))
seat = v.place(parts.PilotSeat, at=(0, 1, 2), facing=NORTH)
motor = v.place(parts.SmallElectricMotor, at=(0, 1, 6), facing=NORTH)
v.wire(seat.axis_ws, motor.throttle)
v.save("skiff")
```

Task checks: one seat, one motor, one bool or number link between the seat's throttle-axis output and the motor throttle (the real port labels come from the definition; the generator names the attributes from those labels, and the example is updated to the actual label when the catalog is imported). No overlapping voxels. XML contains `data_version="3"` and an explicit `r` on every component.

### Script 2: symmetric hull

A short hard-chine hull. Milestone 3 for the blocks and wedges, milestone 4 for the buoyancy warning.

```python
from swbuild import Vehicle, parts, NORTH, UP

v = Vehicle("hull")
v.hull_from_profile(
    stations=[
        (0, 1, 1),
        (6, 3, 2),
        (14, 3, 2),
        (20, 1, 1),
    ],
)
v.place(parts.PilotSeat, at=(0, 3, 8), facing=NORTH, up=UP)
v.save("hull")
```

Task checks: the voxel set is symmetric across X. The seat sits on a filled voxel. Part count is below the 131072 spawn limit by a wide margin. A render exists for top and side.

### Script 3: steering buggy

A chassis, four wheels, a seat, and wires from the seat's steering axis to the front wheels. Milestone 3 once wheel definitions are in the fixture catalog. Advanced wheels omit `r` when the API is asked for the game's default upright wheel (`rotation=DEFAULT`, the load-bearing omission). Any other facing writes `r`.

```python
from swbuild import Vehicle, parts, NORTH, EAST, DEFAULT

v = Vehicle("buggy")
v.box(parts.Block, (-1, 1, 0), (1, 1, 6))
seat = v.place(parts.PilotSeat, at=(0, 2, 1), facing=NORTH)
wheels = []
for x, z in ((-2, 1), (2, 1), (-2, 5), (2, 5)):
    wheels.append(
        v.place(parts.WheelAdvanced5, at=(x, 0, z), rotation=DEFAULT)
    )
v.wire(seat.axis_a_d, wheels[0].steering)
v.wire(seat.axis_a_d, wheels[1].steering)
v.save("buggy")
```

Port attributes in this sketch (`axis_ws`, `axis_a_d`, `steering`, `throttle`) are stand-ins. The generator names them from definition labels (`axis_1`, `Steering`, and so on). The docstring on each attribute includes the game label and the type. The examples in `swbuild://examples/` are regenerated from the real names before the evals run, so an agent copies real attributes.

### Microcontrollers

The intended spelling, implemented in milestone 8, is a function the compiler lowers to a chip:

```python
@v.controller(width=2, length=1)
def hold_altitude(altitude: float, setpoint: float) -> float:
    return max(0.0, min(1.0, (setpoint - altitude) * 0.1))
```

Until that exists, a script can attach a raw Lua block only through the core model, and the API will not pretend otherwise. The eval that needs an altitude hold is milestone 8, or it is scored as "wires a PID block" if we add that single part earlier. The task list in the eval section marks which.

## Validator, runner, feedback

### Validator

Runs on the model after a successful script, and on demand.

| Check | Severity | Notes |
| --- | --- | --- |
| Voxel overlap on one body | error | Multi-voxel footprints, after rotation and mirror. |
| Part origin outside an optional workbench box | warning | Workbench size is a parameter, not a default. |
| Rotation not in the 24, on an API-placed part | error | Imported raw matrices are warnings. |
| Omitted `r` on a part the API placed, other than the wheel default | error | |
| `sc` length does not match the definition | error | |
| Link voxel matches no port, or matches the wrong type | error on API wires, warning on imported dangling links | Research: shipped vehicles contain dangling links. |
| `wire` from input to input, or output type ≠ input type | error | |
| Power or fluid ports that neither touch nor share a link | warning | |
| No seat | warning | The evals that require a seat promote it to a task check. |
| Seat with no path to a motor or engine throttle | warning | |
| Electric motor with no electric source | warning | |
| Component count ≥ 131072 | error | ≥ 100000 is a warning. |
| Body with no physical voxel connecting it to another body | warning | "Floating" parts. A single-body raft of blocks is connected. |
| Unknown definition id | error | |

Each finding has file, line, column, severity, code, and message. The script's own exceptions are findings too, using the traceback line.

### Runner

`runner.sandbox.run(source, filename, timeout_s) -> Model | Diagnostics`.

- Child process. The parent kills it at `timeout_s` (default 5, hard cap 30).
- The child sets `RLIMIT_CPU` and `RLIMIT_AS` (2 GiB until a measurement says otherwise), a small `RLIMIT_NOFILE`, and cwd to an empty temp directory.
- Import allowlist: `swbuild`, `math`, `typing`, `dataclasses`, `collections`, `itertools`, `functools`, `copy`, `enum`. Anything else raises `ImportError` that names the module and the line.
- The child prints one framed blob to stdout: either the model serialised by the library, or a diagnostic list. Stderr is captured and, if the process dies, attached to the diagnostic.
- The parent ignores any path the script tried to mention. `Vehicle.save` inside the sandbox writes into the temp directory; the parent copies that into the project draft.

This stops a confused script from reading the home directory or writing the vehicles folder. It does not stop a hostile script that breaks out of CPython. The README should say that `run_build` executes code the model wrote, with the consent prompt the MCP host already shows.

### Feedback

- Part count, total mass (sum of definition masses), centre of mass (voxel centres, mass-weighted), axis-aligned bounds.
- Buoyancy estimate: submerged voxels times a coefficient, off by default until we document the coefficient as an estimate. The first version can report displaced voxels below y=0 in the model frame and leave the Newton conversion to a labeled constant copied from Stormworks-MCP's range only as a comment in the research note, not as a silent output. The tool result says "estimate" in the field name.
- PNGs: top (looking −Y), side (looking +X), front (looking −Z), isometric. Blocks as coloured boxes from the footprint. Slope pieces get a single sloped silhouette from the definition voxels, not a mesh. Image size capped (for example 800 px on the long edge) so the MCP result stays small.
- No Bullet step in the default path. A later optional command can shell out to `swb sim` if that binary is on `PATH`. The core never links it.

## XML compiler and decompiler

### Compiler

`save.to_xml(vehicle) -> str`.

Order: XML declaration, `vehicle` with `data_version` and `bodies_id`, `authors`, `bodies`, `logic_node_links`, then unknown extras. Inside a component: `d` omitted for `01_block`, `t` omitted when 0, `r` omitted only when `rotation_explicit` is false, `sc` always written for parts we paint, `vp` omitting zero coordinates, then preserved property children, including a raw microcontroller element.

Digit-leading attribute names are written as the DOM stored them.

### Decompiler

`import_vehicle` loads XML into the model (lossless), then emits Python.

Pattern order, applied greedily on one body:

1. A set of identical parts whose origins form an arithmetic sequence becomes `array`.
2. A solid box of identical 1×1×1 parts becomes `box`.
3. A set of pairs symmetric across X, Y, or Z, with orientations that match `mirror`, becomes one `with mirror` block.
4. Everything else is `place`, with `facing` and `up` when the rotation is one of the 24, and `rotation=raw("...")` when it is not.
5. Links whose endpoints resolve become `wire` calls. Dangling links become comments that include the voxel coordinates, so the file still round-trips through the model even if the emitted script is lossy. The emitted script is pretty. The model remains the lossless copy. The session keeps both: the source, and a sidecar of raw leftovers the script cannot express. Re-running the script replaces API-owned components and leaves the sidecar in place. This is the rule that keeps "code and edits never diverge" honest for files with stretches and unknown properties.

A test compiles the emitted script with the fixture catalog and compares the model projection (ids, origins, named rotations, resolved links) to the source model. Raw matrices and dangling links are compared on the model, not through the script.

## MCP server

`python -m swbuild.mcp` speaks stdio. The class is `MCPServer` from `mcp.server.mcpserver` (the SDK 2 name of FastMCP). The README shows a Cursor / Claude Desktop snippet:

```json
{
  "mcpServers": {
    "swbuild": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/swbuild", "python", "-m", "swbuild.mcp"]
    }
  }
}
```

One server process holds one session: the script text, the model, and the draft name. The 2026 protocol is stateless, so the session is the process, and the README tells the user to leave the process up. A client that reconnects starts a fresh session unless it passes `draft` to `run_build`.

### Tools

| Tool | Annotation | Result |
| --- | --- | --- |
| `run_build(code, draft=None)` | not read-only | Diagnostics, stats, and the four PNGs. On success, replaces the session script with `code` and rebuilds the model. |
| `search_parts(query, limit, offset)` | read-only | Id, title, mass, size, ports. Paginated. |
| `place_part(...)` | not read-only | Same result shape as `run_build`, and appends a `place` call. |
| `remove_parts(region or ids)` | not read-only | Appends `remove`. |
| `wire(src, dst)` | not read-only | Appends `wire`. Ports are `"seat.throttle"` using the handle names in the script. |
| `inspect(region or part)` | read-only | Origins, rotations, ports, links. No image required. |
| `render(view)` | read-only | One PNG. |
| `import_vehicle(name)` | not read-only | Copies a save into a new draft. Does not modify the source file. Sets the session script to the decompiled Python. |
| `save(name, export=False)` | destructive | Writes the next draft revision. `export=True` copies to the vehicles folder under `name`, and only if that filename does not already exist. |

`place_part` / `remove_parts` / `wire` apply to the model first. If the validator returns an error, the model rolls back and the script is not appended. Warnings append and are returned.

Handle names in appended code come from the part class plus a short unique suffix (`seat`, `seat_2`). The model stores the name so the next `wire` can parse it.

### Resources

| URI | Body |
| --- | --- |
| `swbuild://docs/api` | Docstrings of the public builder. |
| `swbuild://catalog/index` | One line per part. |
| `swbuild://catalog/part/{id}` | Mass, voxels, ports, description. |
| `swbuild://examples/{name}` | The example scripts. |
| `swbuild://session/script` | The current session source. |

### Safe saving

Project directory: `./swbuild-project/` by default, or `SWBUILD_PROJECT`.

```text
swbuild-project/
  drafts/<name>/<revision>.xml
  drafts/<name>/script.py
  drafts/<name>/latest -> revision number in a small text file
  exports/                  # copies of what we sent to the game, for diffing
```

Export destination: `SWBUILD_VEHICLES`, falling back to `%APPDATA%/Stormworks/data/vehicles` on Windows and the documented macOS path. On Linux the fallback is unset and export returns an error that tells the user to set the variable. Stormworks saves are a Windows/Proton path in practice; guessing it is worse than asking.

Rules:

- Create the file only if `<vehicles>/<name>.xml` does not exist.
- Never delete a file in the vehicles folder.
- Never write a name that exists, including names this server wrote earlier. The user can pick a new name. Draft revisions inside the project directory do increment.
- Write to `<name>.xml.swbuild-tmp` in the same directory, fsync, then `os.replace` onto the final name. Replace runs only after the existence check, and the temp name is unique, so a crash leaves a temp file rather than a truncated vehicle.
- Refuse paths that escape the vehicles directory (`..`, absolute paths inside `name`).

## Test strategy

Tests do not need a Steam install. The fixture catalog is a handful of hand-written definition fragments in `tests/fixtures/definitions/`, enough for block, wedge, pyramid, seat, small electric motor, and one advanced wheel. Sources are noted in `tests/fixtures/README.md`: authored for swbuild, field names taken from the Geometa guide and the research note, not copied from the game.

A second, optional suite (`pytest -m game`) runs when `SWBUILD_ROM` points at a real `rom/data`. It imports the full catalog and round-trips every `*.xml` in `SWBUILD_VEHICLES_CORPUS`. That corpus is the user's own copies of the game's preset vehicles or their saves. It is gitignored. CI does not have it. The milestone 2 report includes the local result if a corpus was available, and says so when it was not.

| Suite | Asserts |
| --- | --- |
| DOM round trip | Parse and emit of fixture XML that uses digit attribute names, raw newlines inside a fake `script` attribute, repeated attributes, omitted defaults, and `sc` containing `x`. Bytes match. |
| Model round trip | Load fixture vehicles, save, compare bytes. Authored fixtures start small: one block, a wedge with each of the 24 rotations, a link of each type, a component with an unknown child element, a body transform with `00=`. |
| Semantic corpus | Where bytes differ (a file we normalise), the projection matches: ids, origins, matrices, links, body ids. |
| Orientations | The 24 names in the research table emit those `r` strings. `facing` / `up` defaults match. Determinant is +1. Mirror of a pyramid sets `t` and stays out of the overlap checker incorrectly. |
| API goldens | The three scripts, against the fixture catalog, match committed XML projections. |
| Validator | One fixture per check, including a type mismatch and an overlap, and the line number points at the script line. |
| Decompiler | A box, a mirror, and an array come back as those calls, and the rebuilt model matches. |
| Renderer | Each view returns a PNG of the expected size and a non-white pixel. No snapshot of colours in v1, so a palette tweak does not churn the suite. Optional perceptual snapshot later. |
| MCP | The SDK's in-memory client lists tools, calls `run_build` with script 1, checks structured diagnostics and an image content block, calls `place_part`, and reads back `swbuild://session/script` containing both the original lines and the appended call. `save(export=True)` against a temp vehicles dir that already contains `taken.xml` leaves `taken.xml` untouched and writes a different name only when asked. |
| Sandbox | A script that imports `os` fails. A script that sleeps past the timeout is killed. A script that writes outside the temp dir does not create that file. |

`ruff check` and `pyright` run in the same CI job as `pytest`.

## Evals

`evals/tasks/*.toml`, about ten tasks, scored by `evals/run.py`.

The runner connects to the server with the MCP Python client, sends the task prompt plus a pointer at `swbuild://docs/api` and `swbuild://examples/skiff.py`, and lets the agent call tools until it calls `save` or hits a cap (8 build attempts). The agent backend is a small interface. CI uses a fixture agent that returns the reference script, so the score pipeline stays green without an API key. A live run (`--agent anthropic` or similar) is manual and records iterations and token usage from the backend.

| # | Task | Milestone it assumes | Task checks |
| --- | --- | --- | --- |
| 1 | Hollow box, 5×3×7, one block thick | 3 | Shell voxels present, interior empty, no overlaps |
| 2 | Raft that the buoyancy estimate says floats, with a flat deck | 4 | Deck at one y, estimate field present, symmetric |
| 3 | Boat that has a seat, a motor, and a throttle wire, bow at +Z | 3 | Those parts and that link, seat faces `NORTH` |
| 4 | Symmetric hull from a profile, beam within a given box | 3–4 | Mirror symmetry, bounds |
| 5 | Four-wheel buggy with steering wires to the front wheels | 3 | Four wheels, two steering links, none to the rear |
| 6 | Repaint an imported hull's deck one colour and the sides another | 5–6 | `sc` per surface, other components unchanged |
| 7 | Add a wedge bow to an imported rectangular barge without moving the seat | 6 | Seat origin unchanged, new wedges only at +Z |
| 8 | Delete a named block and keep the wires that did not touch it | 6 | Link count drops only for that part |
| 9 | Microcontroller that holds altitude, as a Python function or a Lua block | 8 | Chip present, number in, number out. Scored only in the v2 suite |
| 10 | Modify an imported vehicle's script: lengthen the hull by 2 voxels and re-save under a new name | 6 | New file exists, original file hash unchanged |

Scoring, per task:

- **validity** (0 or 1): the validator reports no errors. "Loads in game" is a manual column, filled when a person loads the export. The automated score does not claim it.
- **checks** (fraction): the task's predicates.
- **iterations**: `run_build` plus edit-tool calls.
- **tokens**: prompt plus completion, from the live backend, or null for the fixture agent.

`evals/score.py` writes a JSON row per task and a one-page summary. Reference scripts live in `evals/reference/` and are the fixture agent's output. They are also golden tests.

## Milestones

Each milestone ends with a short note in the README's status section: what landed, the pytest result, gaps, and the next milestone. No milestone vendors another repo.

### 1. Research and plan

This document and [RESEARCH.md](RESEARCH.md). No code.

**Next:** milestone 2.

### 2. Core model and lossless XML round trip

`core/model.py`, `orient.py`, `xmlio.py`, `load.py`, `save.py`. Fixture XML covering the quirks in the test table. The 24 orientations as an enum with the `r` strings from the research table.

Experiments to close before calling the serializer done, each as a fixture once a real file is in hand:

- A wedge saved from the editor with no extra rotation: is `r` present, and if not, which matrix does the game behave as?
- An upright advanced wheel: confirm omitted `r` and the (−y, −z, x) mapping.
- One `local_transform`: list the `00`–`15` values next to `matrix.translation` so the raw element stays raw with a known layout.

**Done when:** fixture round trips are byte-identical, the 24-name table test passes, and unknown elements survive. The optional game corpus is reported separately.

**Gaps to expect:** no API, no catalog, no multi-body authoring. Microcontrollers remain raw elements.

### 3. Catalog codegen and the Python API

Definition importer, generator, fixture catalog, `Vehicle.place`, `box`, `mirror`, `array`, `wire`, `group`. Typed ports. The three example scripts as golden tests, with port names taken from the fixture definitions (written to match published label style, and swapped for real labels when `SWBUILD_ROM` is set).

About thirty common parts in the *real* catalog path (blocks and wedges, seat, motors, battery, fuel tank, propeller, rudder, wheels, a few sensors). The fixture catalog stays smaller. "Thirty" is a list in `catalog/common.txt`, generated into the stubs only on a machine with the game; CI generates from the fixture list.

**Done when:** the three scripts produce the expected projections, a bad port name fails at the script line, and `pyright` is clean on `swbuild.api`.

### 4. Validator, runner, and renders

The check table, the sandbox, stats, and four PNGs. MCP is not required yet; a CLI `swbuild check script.py` is enough to demo.

**Done when:** sandbox tests pass, each validator check has a test, and a render smoke test writes four PNGs for the hull script.

### 5. MCP server: `run_build` and safe save

`MCPServer`, `run_build`, resources for docs and examples, draft revisions, export that refuses to overwrite. In-memory client tests.

**Done when:** the client test builds the skiff, gets an image and a diagnostic list, and the export test leaves a pre-existing file byte-identical.

### 6. No-code tools and the decompiler

`place_part`, `remove_parts`, `wire`, `inspect`, `search_parts`, `render`, `import_vehicle`. Session script append and rollback. Decompiler patterns for box, mirror, and array.

**Done when:** a client test imports a fixture, appends a `place` via the tool, and the session resource contains decompiled source plus that call. Re-running the session script reproduces the model projection.

### 7. Evals

The ten task files, the fixture agent, and `evals/run.py`. Tasks 1–8 and 10 run. Task 9 is skipped until milestone 8.

**Done when:** `uv run python evals/run.py --agent fixture` prints a score row per task and the validity column is 1 for the reference scripts.

### 8. Microcontroller compiler and telemetry addon

v2, after the vehicle loop is real.

- Lower a small Python subset (arithmetic, clamp, comparisons, no loops) to logic blocks, and ship an escape hatch that emits one Lua component (type 56) with its script bytes preserved raw.
- Optional dependency or subprocess for swmc, not a copy of `nodetypes.py`.
- An addon script: `spawnVehicle`, `getVehicleComponents`, `httpGet` to localhost. Document the empty-spawn footgun and the 32 requests/second cap.
- Task 9 turns on.

**Done when:** the altitude-hold example compiles to a chip that round-trips, and a unit test of the addon source checks the function names and argument order against a recorded Cuh4 signature. A live game test is manual.

## Status

### Milestone 1

**Built:** `docs/RESEARCH.md` and this plan. No package, no tests.

**Tests:** none. This milestone is reading and a design.

**Gaps:**

- Omitted `r`, renderer handedness, and `local_transform` layout are still open. The plan treats them as experiments, not as settled constants.
- No file named Stormworks XML Shower was found. Format facts come from Geometa, the Steam rotation guides, makkii, and the three codebases.
- sw-built-suit declares MIT in `Cargo.toml` and ships no `LICENSE` file. Nothing from that tree is copied.
- The full part catalog and the game's preset vehicles are copyrighted game data. They stay on the user's disk.
- The official SDK renamed FastMCP to `MCPServer` in `mcp` 2.x. The server will use `MCPServer`.

**Next:** milestone 2, the core model and a byte-identical XML round trip on authored fixtures.
