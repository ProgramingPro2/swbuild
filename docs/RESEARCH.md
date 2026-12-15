# Stormworks build SDK: research

Research for swbuild, dated 14 December 2026. This is a reading of public docs and of three codebases cloned that day. No game files were available in this workspace, so claims about what the game does are tagged with how they were established. Nothing here was checked by loading a vehicle in Stormworks.

Confidence tags:

- **verified-in-code**: asserted by a unit test or a comment that cites a measurement against saved vehicles, in a repo read for this note.
- **documented**: stated by an official or community document, not re-checked against a file here.
- **agreed**: the same fact in more than one independent source.
- **open**: sources disagree, or a source flags the claim as unconfirmed.

## 1. Vehicle XML

The game does not publish a vehicle-file specification. The useful references are the official component-definition guide, two Steam guides on the rotation matrix, a Japanese microcontroller write-up, and the parsers in [sw-built-suit](https://github.com/renatus-cartesius/sw-built-suit) (`937b32f`, 12 Dec 2026) and [Stormworks-MCP](https://github.com/macery12/Stormworks-MCP) (`3d07bc2`, 3 Nov 2026).

### 1.1 Where files live

| File | Location | Source |
| --- | --- | --- |
| Saved vehicle | `%APPDATA%\Stormworks\data\vehicles\<name>.xml`, with an optional `<name>.png` thumbnail beside it | [Stormworks-MCP vehicle format](https://github.com/macery12/Stormworks-MCP/blob/3d07bc2336c76dc04bd5193a350fed12c573dec5/docs/vehicle-format.md) |
| Standalone microcontroller | `%APPDATA%\Stormworks\data\microprocessors\<name>.xml` | [swmc README](https://github.com/AndryS0/swmc) |
| Part definitions | `<install>\rom\data\definitions\<id>.xml`. The stem is the vehicle's `d` attribute | [Geometa asset modding](https://geometa.co.uk/wiki/stormworks/asset_modding), [teinishi](https://teinishi.hateblo.jp/entry/stormworks-python-connect-electric-nodes) |
| Component-mod payload | A sibling folder of the vehicle, holding `<hash>.bin` files named by `d` | [teinishi, how mods work](https://teinishi.hateblo.jp/entry/how-stormworks-mod-works) |
| World constants | `rom/data`, including `game_constants.xml` | sw-built-suit `DESIGN.md` |

One voxel is 0.25 m. Y is up. Both codebases treat +Z as forward (the bow) and +X as lateral, starboard positive. **Documented** by Geometa (Y up) and **verified-in-code** by Stormworks-MCP against saved boats whose propellers sit at −Z.

Stormworks-MCP calls the editor frame left-handed and negates X in its renderer. The labeled axes it uses (+X starboard, +Y up, +Z bow) are a right-handed triad: starboard × up = bow. **Open**: confirm against a known vehicle before a renderer flips an axis. A wrong flip mirrors every hull.

### 1.2 The file is not strict XML

**Agreed**, and the main reason a stock `xml.etree` parser is the wrong core.

- Attribute names may start with a digit. Body transforms are written `00="1"`, `01="0"`, and so on. A conforming parser rejects them. sw-built-suit wrote its own DOM (`swb-xml`) that keeps these names. Stormworks-MCP either renames them with a regex (` (\d\d)=` → ` m\1=`) or scans the file with regular expressions.
- Lua source is stored in a `script` attribute with raw newline and tab characters. The XML specification requires a parser to turn those into spaces, which turns the rest of a Lua script into one comment. sw-built-suit keeps attribute bytes raw and round-trips `parse(s).to_string() == s` for files the game writes. swmc's `sxml.py` exists for the same reason, and `test_lua_script_survives` locks it. campbell-comer's [xml-format notes](https://github.com/campbell-comer/microcontroller-to-lua) describe the same newline hazard.
- The game omits attributes and child elements whose value is the default. Absence means default, and for one field absence is a different value from the identity (section 1.4).
- Attributes can repeat on one element (a seat `value` is the example in sw-built-suit). A writer that dedupes them changes the file.
- The game quotes an attribute with `'` when the value contains `"` and no `'`, which is how Lua string literals survive. sw-built-suit `quote_for` copies that.
- Entities in attribute values must be preserved for a byte-level round trip. Escaping follows the game: `&`, `<`, `>`, and the quote character. Newlines stay raw.

**Implication:** the core model needs a lossless DOM, not ElementTree. Semantic equality (same parts, same links) is a separate, weaker test and is not enough for the milestone 2 bar.

### 1.3 Document shape

`data_version="3"` skeleton, from Stormworks-MCP's format note (331 saves, 303 of them version 3, September 2026 game build) and sw-built-suit's parser:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<vehicle data_version="3" bodies_id="1">
  <editor_placement_offset/>
  <authors/>
  <bodies>
    <body unique_id="1">
      <initial_local_transform 00="1" 01="0" .../>
      <local_transform 00="1" .../>
      <components>
        <c d="02_wedge" t="0">
          <o r="1,0,0,0,1,0,0,0,1" sc="5,C2C3C7,C2C3C7,C2C3C7,C2C3C7,C2C3C7" bc="C2C3C7">
            <vp x="3" y="-2" z="10"/>
            <microprocessor_definition ...>...</microprocessor_definition>
          </o>
        </c>
      </components>
    </body>
  </bodies>
  <logic_node_links>
    <logic_node_link type="4">
      <voxel_pos_0 x="0" y="0" z="0"/>
      <voxel_pos_1 x="1" y="0" z="0"/>
    </logic_node_link>
  </logic_node_links>
</vehicle>
```

Version 3 omits defaults: a missing `d` means `01_block`, and a missing `x`, `y`, or `z` on `vp` means 0, so `<vp/>` is the origin. Version 2 writes the defaults out (`bc`, `ac`, `t="0"`, and the rest). **Documented** by Stormworks-MCP; sw-built-suit's reader uses the same defaults.

`bodies_id` is the high-water mark of `body/@unique_id`. sw-built-suit rewrites it to at least the max id on save. **Verified-in-code.**

Other root attributes seen in the parsers: `is_static`. Unknown top-level elements have to be kept. sw-built-suit stores them on `Vehicle.extra` so a round trip does not drop them.

A component's fields:

| Field | Meaning |
| --- | --- |
| `c/@d` | Definition stem. Absent means `01_block`. |
| `c/@t` | Mirror flags, a bit per axis of the part's own frame, applied before `r`: 1 = X, 2 = Y, 4 = Z. **Verified-in-code** by Stormworks-MCP against mirror-mode saves (1 Oct 2026): an unrotated Pyramid 2×4 mirrored across the centreline gets `t="1"`; the same part turned 90° gets `t="4"`, and the original `r` is kept. For every piece except Pyramid 2×4 and Inverse Pyramid 2×4, a mirror image is also some proper rotation. Blocks can still carry the flag. Preserve it. |
| `o/@r` | Nine integers. Section 1.4. |
| `o/@sc` | Surface paint. Section 1.5. |
| `o/@bc`, `o/@ac`, `o/@gc` | Base, additive, and glow colours. Optional. The game drops leading hex zeros, so `bc="E232"` means `00E232`. |
| `vp` | Origin of the part on the vehicle voxel grid. |
| Other `o` attributes and children | Editor properties: `custom_name`, gear ratios, numeric properties as `<name text="..." value="..."/>`, `<logic_slots>` (editor wiring state). sw-built-suit keeps unknown ones verbatim. |
| `microprocessor_definition` | Embedded microcontroller, when this component is one. Section 1.6. |

Component order in the file matters for one empirical limit. Stormworks-MCP loaded a 184k-part ship and saw the vehicle cut at component number 2^17: parts after index 131072 were missing on spawn. `SPAWN_LIMIT = 131072`. **Verified-in-code** against that one ship, and they treat it as undocumented. The validator should warn as a build approaches it.

### 1.4 Voxel grid, bodies, and the rotation matrix

#### Grid

Component definitions and vehicle placements share one integer grid, Y up ([Geometa](https://geometa.co.uk/wiki/stormworks/asset_modding)). A definition lists:

- `voxels/voxel` with `position` and `flags`. `flags="1"` is a physical voxel; `flags="0"` only reserves space. Geometa recommends at least one physical voxel, preferably at the origin. Stormworks-MCP treats `flags & 4` as a voxel that moves with a dynamic body (rudder blade, wheel). **Documented** for flag 1; **verified-in-code** for flag 4 inside that project.
- `voxel_min` / `voxel_max` and `voxel_physics_min` / `voxel_physics_max`.
- `surfaces` and `buoyancy_surfaces`. Section 1.7.
- `logic_nodes`. Section 1.6.
- `mass`, `value` (price), `category`, `type` (behaviour class integer), `flags`, `tags`.
- For multi-body parts (pivots, hinges, pistons), a child placement: `voxel_location_child` plus constraint positions. sw-built-suit models this as `ChildLink`. All bodies of one vehicle share one voxel frame. A child part sits at `vp + R · voxel_location_child`. **Verified-in-code** in `DESIGN.md` against the game's shipped vehicles.

A vehicle `<body unique_id>` is one merged rigid body: the editor's merge. Components in the same body move together. Hinges, pivots, and pistons introduce further bodies, each with `initial_local_transform` and `local_transform`. Those transforms use the illegal digit attribute names. Their 16 two-digit attributes (`00`–`15`) line up with the addon `SWMatrix`, a 16-number matrix whose translation is indices 13, 14, 15 (1-based) for x, y, z ([Cuh4 addon annotations](https://github.com/Cuh4/StormworksAddonLuaDocumentation/blob/main/docs/intellisense.lua)). **Open** at the element level: this research did not diff a transform attribute-by-attribute against `matrix.translation`. Keep the attributes raw.

`onVehicleDamaged` reports a `body_index` that the addon docs say matches the editor's merge-view colours (0 = main body). **Documented.**

#### What `r` means

The nine numbers are the world-space images of the part's local +X, +Y, and +Z, each written as x, y, z.

`r="1,0,0,0,1,0,0,0,1"` is identity: local +X, +Y, +Z point along world +X, +Y, +Z.

`r="0,0,-1,0,1,0,1,0,0"` is a quarter turn about Y: local +X points world −Z, local +Y stays +Y, local +Z points world +X. The Steam guide [Pipe Theory](https://steamcommunity.com/sharedfiles/filedetails/?id=3547940404) and [The Math behind the XML](https://steamcommunity.com/sharedfiles/filedetails/?id=3350900327) describe the same split into three axis vectors. sw-built-suit's unit test maps that string's +X to (0, 0, −1) and says the sign was checked against link positions. **Agreed.**

Two descriptions of the same bytes:

- sw-built-suit stores a row-major matrix `m[row][col]` filled column by column from the string, and maps part space to vehicle space with `R · v`. Node voxel = `vp + R · node.pos`.
- Stormworks-MCP calls the string a row-major matrix M and uses `world = Mᵀ · local`. Its `r_attr` writes `Q[i][j]` with the column index outermost, where Q is local-to-world.

Those are the same encoding. Generated files should write an explicit `r` on every component. Both projects warn that omitting it is not a safe spelling of identity.

#### The 24 editor orientations

The editor's 90° turns are the 24 proper rotations of the cube: each column is a distinct axis permutation with a sign, and the determinant is +1. Reflections (determinant −1) are the `t` mirror flags, not extra values of `r`. Stretches and shears (the pipe-XML tricks in the Steam guides) are integer matrices outside this set. The core model must load them for a lossless round trip, and the validator should reject them for anything the SDK places itself.

Names below are `{facing}_{up}`: `facing` is where local +Z points, `up` is where local +Y points. Axis names: `NORTH = +Z`, `SOUTH = −Z`, `EAST = +X`, `WEST = −X`, `UP = +Y`, `DOWN = −Y`. `right` is where local +X points, and is determined by the other two.

When a call gives only a facing, match sw-built-suit's default roll (**verified-in-code** in `orientation()`): if the facing is horizontal, up is `UP`; if the facing is `UP` or `DOWN`, up is `NORTH`. So `facing=NORTH` is `NORTH_UP`, and `facing=UP` is `UP_NORTH`.

| # | Name | right | `r` |
| --- | --- | --- | --- |
| 1 | `NORTH_EAST` | `DOWN` | `0,-1,0,1,0,0,0,0,1` |
| 2 | `NORTH_WEST` | `UP` | `0,1,0,-1,0,0,0,0,1` |
| 3 | `NORTH_UP` | `EAST` | `1,0,0,0,1,0,0,0,1` |
| 4 | `NORTH_DOWN` | `WEST` | `-1,0,0,0,-1,0,0,0,1` |
| 5 | `SOUTH_EAST` | `UP` | `0,1,0,1,0,0,0,0,-1` |
| 6 | `SOUTH_WEST` | `DOWN` | `0,-1,0,-1,0,0,0,0,-1` |
| 7 | `SOUTH_UP` | `WEST` | `-1,0,0,0,1,0,0,0,-1` |
| 8 | `SOUTH_DOWN` | `EAST` | `1,0,0,0,-1,0,0,0,-1` |
| 9 | `EAST_NORTH` | `UP` | `0,1,0,0,0,1,1,0,0` |
| 10 | `EAST_SOUTH` | `DOWN` | `0,-1,0,0,0,-1,1,0,0` |
| 11 | `EAST_UP` | `SOUTH` | `0,0,-1,0,1,0,1,0,0` |
| 12 | `EAST_DOWN` | `NORTH` | `0,0,1,0,-1,0,1,0,0` |
| 13 | `WEST_NORTH` | `DOWN` | `0,-1,0,0,0,1,-1,0,0` |
| 14 | `WEST_SOUTH` | `UP` | `0,1,0,0,0,-1,-1,0,0` |
| 15 | `WEST_UP` | `NORTH` | `0,0,1,0,1,0,-1,0,0` |
| 16 | `WEST_DOWN` | `SOUTH` | `0,0,-1,0,-1,0,-1,0,0` |
| 17 | `UP_NORTH` | `WEST` | `-1,0,0,0,0,1,0,1,0` |
| 18 | `UP_SOUTH` | `EAST` | `1,0,0,0,0,-1,0,1,0` |
| 19 | `UP_EAST` | `NORTH` | `0,0,1,1,0,0,0,1,0` |
| 20 | `UP_WEST` | `SOUTH` | `0,0,-1,-1,0,0,0,1,0` |
| 21 | `DOWN_NORTH` | `EAST` | `1,0,0,0,0,1,0,-1,0` |
| 22 | `DOWN_SOUTH` | `WEST` | `-1,0,0,0,0,-1,0,-1,0` |
| 23 | `DOWN_EAST` | `SOUTH` | `0,0,-1,1,0,0,0,-1,0` |
| 24 | `DOWN_WEST` | `NORTH` | `0,0,1,-1,0,0,0,-1,0` |

`NORTH_UP` is the identity. The table was enumerated as the 24 determinant-+1 signed permutation matrices, then serialised with Stormworks-MCP's `r_attr` (column-major local-to-world), which matches sw-built-suit's `Rot::to_attr`.

#### Omitted `r` is its own state

**Open, and it will bite a round trip.**

- Stormworks-MCP, measured on multi-voxel wedges in saved vehicles: a missing `r` extends the footprint along +Y, matching `0,0,1,-1,0,0,0,-1,0`. That string is `DOWN_WEST` in the table above (local +Z → down, local +Y → west, so a wedge that grows along local −Z grows along world +Y). They always write `r`. Their format note says a generator that omits `r` for "unrotated" parts turns every one of them 90° in game.
- sw-built-suit preserves absence (`explicit_rot = false`) because the game treats it differently from an explicit identity. The special case they implemented is advanced wheels: with no `r`, part (x, y, z) maps to (−y, −z, x), and `t="2"` also flips X. They found that mapping from the game's own links (154 links hit the wheel nodes with it, 3 with identity). Their SWBL spellings are `rot default` (omit `r`) versus an explicit matrix. The compiler also omits `r` for an advanced wheel given no orientation, because an explicit identity does not appear on upright wheels in game files. Comment in the parser: wheels and some engine blocks differ.

Both are compatible with "keep omission distinct from identity". They are not compatible as a single geometric default for every part. Milestone 2 should preserve the raw attribute either way, and should decide the geometric default by reading one wedge and one advanced wheel saved from the editor, rather than by picking a codebase.

Unrotated shape of the common slope pieces, from definition files as read by Stormworks-MCP:

| Definition | Unrotated shape |
| --- | --- |
| `02_wedge` | Full faces at −Y and +Z. The slope looks toward +Y/−Z. |
| `05_wedge_2`, `08_wedge_4` | The same ramp over local z = 0..−1 and 0..−3. The tall end is at the origin. |
| `03_pyramid` | Corner tetrahedron, solid corner at (+X, −Y, +Z). |
| `04_invpyramid` | A cube with the (−X, +Y, −Z) corner cut off. |

Surface orientation codes in definitions: 0..5 = +X, −X, +Y, −Y, +Z, −Z. **Verified-in-code** in sw-built-suit `orientation_vec`. Stormworks-MCP confirmed in game that the 12 wedge rotations, 8 pyramid rotations, and 8 inverse-pyramid rotations of this convention sit flush, plus 6 rotations each of Wedge 1×2 and 1×4.

### 1.5 Paint and colour

On a version-3 component, paint is `o/@sc`:

```text
sc="<surface count>,<colour or x>,<colour or x>,..."
```

One entry per surface. `x` means unpainted. Stormworks-MCP confirmed in game that `6,C,x,x,x,x,x` paints only surface 0. The count has to match the part: block 6, wedge 5, pyramid 4, inverse pyramid 7, Wedge 1×2 has 9, Wedge 1×4 has 17, Small Engine 15, Large Engine 70. A microcontroller's count is `2 * (width + length)`. **Verified-in-code** in both projects (sw-built-suit `DESIGN.md`: "`sc` = surface count of the part … optionally followed by a colour per surface").

Colours are hex, not palette indices. `C2C3C7` is the default grey both projects use. Short hex is zero-padded to 6 digits on read. `bc` and `ac` are the older base and additive colours and still appear; `gc` is glow. sw-built-suit's decompiler treats a lone `sc` equal to the surface count, plus `bc`/`ac`, as "no custom paint".

Per-face paint is how Stormworks-MCP does liveries: each surface entry is its own hex (or `x`). The SDK's paint API should set a whole-part colour and, separately, a per-surface list. It should not invent a parallel palette index unless a real save shows one. This research did not find a version-3 file using palette indices in `sc`.

### 1.6 Logic nodes, links, and microcontrollers

#### Port types

The integers are the same on definition `logic_node/@type`, on `logic_node_link/@type`, and on microcontroller pins. **Agreed** across sw-built-suit `NodeType`, the [makkii microcontroller notes](https://docs.makkii.jp/stormworks/logic/microcontroller-xml), and Stormworks-MCP's format page.

| id | Name | How it connects |
| --- | --- | --- |
| 0 | bool (on/off) | A link from an output voxel to an input voxel. Omitted `type` means 0. |
| 1 | number | Same, as a link. |
| 2 | power (mechanical) | Touching nodes form a network. A link may also be written. |
| 3 | fluid | Same as power. |
| 4 | electric | Same as power. [teinishi's wiring notes](https://teinishi.hateblo.jp/entry/stormworks-python-connect-electric-nodes) identify type 4. |
| 5 | composite | Link. |
| 6 | video | Link. |
| 7 | audio | Link. |
| 8 | rope | Link or network. Not used on microcontrollers. |

Signal types are 0, 1, 5, 6, 7. sw-built-suit `NodeType::is_signal` matches that set. Power and fluid are checked as paths through pipes, not only as explicit links.

A definition node has `label`, `mode` (0 = output, 1 = input; absent means output), `type`, `description`, `position`, and a face `orientation` in 0..5. The vehicle-space voxel of a node is `vp + R · position`. Wiring in the Python API should be by label (`seat.axis_ws`, `motor.throttle`), resolved through the catalog, and written as voxel pairs. Labels are the stable names; voxel coordinates are the file format.

About 3.6% of links in the game's shipped vehicles point at no node (dangling links, or positions from an older part revision). **Verified-in-code** in sw-built-suit `DESIGN.md`. A loader must keep them. A validator should warn.

`logic_slots` on `<o>` is editor state (stored values, wiring UI). Keep the element verbatim.

#### Microcontroller XML

Embedded as `<microprocessor_definition>` inside the component's `<o>`, or stored alone under `data/microprocessors/`. Structure, **agreed** by [makkii](https://docs.makkii.jp/stormworks/logic/microcontroller-xml), swmc (read from `stormworks64.exe` v1.15.23), and sw-built-suit `mc.rs`:

```xml
<microprocessor_definition name="Horizon" width="4" length="1"
    id_counter="13" id_counter_node="4">
  <nodes>
    <n id="1" component_id="5">
      <node label="X" type="1" mode="1">
        <position x="1"/>
      </node>
    </n>
  </nodes>
  <group>
    <data><inputs/><outputs/></data>
    <components>
      <c type="56">
        <object id="10" script="-- lua&#10;function onTick() end">
          <pos x="2.5" y="-0.75"/>
          <in1 component_id="11"/>
        </object>
      </c>
    </components>
    <components_bridge>
      <c type="2"><object id="5"><pos x="0" y="0"/></object></c>
    </components_bridge>
    <component_states/>
    <groups/>
  </group>
</microprocessor_definition>
```

Facts that writers get wrong:

- A `<c>` with no `type` is type 0 (NOT), not "untyped". **Verified-in-code** by swmc.
- `width` and `length` are the chip's grid. The physical block's surface count is `2 * (width + length)`. The game caps a chip at 6×6 (sw-built-suit compiler).
- `id_counter` is the highest component id used, not "the next id". It does not shrink when a block is deleted. `id_counter_node` is a separate series. The same integer can be a component id and a node id.
- External pins live in `<nodes>`. Each pin's `component_id` points at a bridge component in `<components_bridge>`. Bridge type numbers, from sw-built-suit: input = 2k, output = 2k+1, for k = bool 0, number 1, composite 2, video 3, audio 4. Pin `mode` 1 is an input and 0 is an output. Microcontrollers cannot expose power, fluid, electric, or rope.
- Internal wires are not an edge list. Each input element (`<in1 component_id="11"/>`) names the source component. `node_index` selects which output of that source (absent means 0). `component_id="0"` means unwired. Outputs may fan out.
- Canvas `<pos>` is cosmetic. Y is the bottom edge of the block.
- `<component_states>` mirrors `<components>`, with `<object>` renamed to `<c0>`, `<c1>`, … swmc regenerates it and tests that a game file's states come back identical.
- Numeric properties are `<min text="-0.1" value="-0.1"/>`: `text` is what the player typed, `value` is the evaluated number. Channel indices are 0-based in XML and 1-based in the editor UI (campbell-comer, confidence-tagged against game exports).
- Lua is component type 56. Its pins are fixed: composite in, video in, composite out, video out ([makkii](https://docs.makkii.jp/stormworks/logic/microcontroller-xml)). The script sits in `object/@script` with raw newlines. The microcontroller Lua API (`onTick`, `onDraw`, `input`, `output`, `property`) is a different API from the addon API in section 5. [Cuh4's MC annotations](https://github.com/Cuh4/StormworksMCLuaDocumentation) cover it. swmc extracted all 60 component types (0–59) from the executable; the makkii table matches those ids, including type 56 Lua and the deprecated composite types 29–32.

sw-built-suit's logic runtime covers the component types that appear in the game's own files, and runs Lua 5.3 because that is what the game embeds (swmc: Lua 5.3 in v1.15.23). lavavrik/swmc notes that a Lua 5.4 host is usually close and not the same.

### 1.7 Surfaces, merged blocks, version fields

**Surfaces** belong to the definition, not the vehicle file. A vehicle only stores the paint string `sc` whose length must equal the definition's surface count. Geometa: regular surfaces are the placeable faces; buoyancy surfaces are the watertight faces and usually match the shaped faces. Attributes include `orientation` (0..5), `shape`, `rotation`, and `trans_type`. `trans_type > 0` marks a face that passes power or fluid (sw-built-suit uses this for pipe networks). Shape ids for squares, triangles, and trapezoids are in the definition files; this note does not assign numbers to them.

**Merged blocks** are bodies. One `<body>` is one physics body of merged voxels. The editor merge view's colours correspond to body index. Dynamic parts add bodies rather than encoding the joint inside `r`. A generator that puts a hinge and its child in one body will not articulate.

**Version fields** to keep and write:

| Field | Role |
| --- | --- |
| `vehicle/@data_version` | `3` is current. `2` writes defaults that `3` omits. Reject or convert explicitly; do not silently rewrite a v2 file into v3 without a test corpus. |
| `vehicle/@bodies_id` | Max `unique_id`. |
| `vehicle/@is_static` | Present on some saves. Preserve. |
| `body/@unique_id` | Stable id inside the file. |
| `microprocessor_definition/@id_counter`, `@id_counter_node` | High-water marks. |
| XML declaration | `<?xml version="1.0" encoding="UTF-8"?>` is what writers emit. Round-trip of an existing file should keep the original prolog. |

There is no separate "format version" per component. Part identity is the definition stem in `d`. A definition can change between game versions, which is why dangling links exist.

### 1.8 What a minimal valid vehicle needs

From the writers that have loaded files in game (Stormworks-MCP's in-game notes; sw-built-suit's round trip of the game's own 413 preset vehicles):

- A `vehicle` root with `data_version="3"` and a `bodies_id`.
- `authors` (may be empty).
- At least one `body` with a `unique_id` and a `components` list.
- Every placed part has an explicit `r` and an `sc` whose count matches the definition.
- `logic_node_links`, present even when empty.
- Component count at most 131072 if it should spawn whole.

Thumbnail PNG is optional. Vehicles without one still load.

## 2. Prior art

Read at the commits in the header. "Reuse" means copy the idea and reimplement. "Do not copy" means leave their source out of this repo.

### 2.1 sw-built-suit

<https://github.com/renatus-cartesius/sw-built-suit> at `937b32f01d28f61dc5a743a54cdf6910585481b7`.

Rust workspace. SWBL is a custom declarative language compiled to vehicle and microcontroller XML, decompiled back, and simulated with vendored Bullet 3.25 (the engine the game links), a logic runtime, and Lua 5.3. CLI plus an HTTP/WebSocket server and a three.js view. Catalog of 759 parts is generated on the user's machine from `rom/data/definitions` and is not committed.

**License.** `Cargo.toml` sets `workspace.package.license = "MIT"`. There is no `LICENSE` file and no copyright notice in the tree that was cloned. The vendored Bullet tree has its own `LICENSE.txt`. MIT-in-metadata with no notice is a weak grant to copy from. Do not vendor crates. Reimplementing the documented format is fine. If a later milestone wants their simulator as a subprocess, link the project and shell out; do not paste Rust into this repo. Their catalog JSON is a derivative of game files and is not in the repo; generate our own the same way.

**Reuse**

- The lossless-DOM approach and the list of game quirks in section 1.2. Their `DESIGN.md` "file format facts" are the best short spec of `r`, links, `sc`, repeated attributes, and microcontroller bridge numbering.
- Catalog schema: id, title, mass, voxels, surfaces, buoyancy surfaces, logic nodes (label, direction, type, position, orientation), child link, and editor properties learned from saves (`catalog learn`).
- Rotation API: 24 proper rotations, `from_up_forward(up, forward)`, omit-`r` as a distinct state, wheel default measured from links.
- Error reports as `path:line:col`. The compiler checks overlaps, node names, wire types and directions, power and fluid paths, and chip size.
- Decompiler that emits `fill` ranges and `facing`/`up` instead of a raw matrix, and round-trips every shipped vehicle to the same parts, properties, bodies, and links.
- Node voxel formula and the warning that some links dangle.
- Simulator scope, if we ever call it: seats, levers, electric motors, fans, sensors, modular engines, wheels. Explicitly not yet: old engines, jets, control surfaces, gyros, fluids, heat. Physics is calibrated, not exact.
- Safe project storage: the server keeps its own revisions and does not write host paths except through an explicit export. Local edits are not overwritten on pull.

**Do not copy**

- SWBL. The product requirement is ordinary Python in the CadQuery style. A second language splits examples, error messages, and the MCP session script.
- Bullet and the physics crate. Optional, out of process, later.
- Their HTTP API as the agent interface. MCP is the agent interface. Their server is a simulator, not a tool catalog.
- The assumption that omitted `r` is identity for non-wheels, until milestone 2 checks it. Preserve the bit; do not bake their `effective_rot` in as universal.

### 2.2 Stormworks-MCP

<https://github.com/macery12/Stormworks-MCP> at `3d07bc2336c76dc04bd5193a350fed12c573dec5`.

Python, `uv`, a large `swhull` package and a single `server.py`. About 49 `@mcp.tool` handlers. It shapes boat hulls from presets, paints liveries, lays out rooms, builds modular engines and a 4×4, renders multi-view PNGs, runs preflight checks, and writes vehicles into the game's folder. Part definitions are read from the local install at runtime. No game assets are shipped.

**License.** MIT, Copyright (c) 2026 macery12, in `LICENSE`. Compatible with an MIT or Apache-2.0 swbuild. Still do not vendor: the hull generator, livery painter, and repair planner are a product, and their vehicle reader is a regex scanner that is explicitly "geometry view only".

**Reuse**

- [docs/vehicle-format.md](https://github.com/macery12/Stormworks-MCP/blob/3d07bc2336c76dc04bd5193a350fed12c573dec5/docs/vehicle-format.md): version-3 defaults, `sc` and the meaning of `x`, mirror flag `t`, the wedge/pyramid local frames, the 131072 spawn limit, and "always write `r`".
- Safe save policy, stated in the README and the agent guide: saving never overwrites a vehicle the server did not create; import copies into a draft; `overwrite=true` still cannot replace an original. Writes of XML in sw-built-suit's style (temp file, then replace) match swmc's autosave note: the game must not see a half-written file.
- Preview contract: a 3/4 view plus front, side, and top, with a scale. Return images from the tool that just edited, so the model can see the result in the same turn.
- Search-parts against the local definition folder, with the definition's mass, voxels, and ports.
- Flotation as an estimate (draft, trim, GM) with the caveat that the coefficient comes from reference ships and the game is the real test. Their figure is about 1.5 mass units of buoyancy per submerged voxel, range 1.3–1.8. Treat it as their calibration, not a physical constant, until we fit our own.
- Workbench origin at the centre of the build volume.
- In-game checklist as a separate export, so a topology check is never presented as a driving test.

**Do not copy**

- The tool surface. Forty-nine tools (`preview_hull`, `list_hull_presets`, `edit_parts`, `route_connections`, `repair_vehicle`, …) encode one boat-and-car workflow. That fights the code-execution pattern in section 3: the model should write a short Python script, not pick among hull archetypes. Their own guide is long because the tools are long.
- The regex component scanner as the serializer. It skips microcontroller bodies to find `vp`, refuses non-axis-aligned `r`, and is not a lossless round trip. They keep a second editor (`editing.VehicleDocument`) for rewrites. One model, one writer.
- Preset hulls, liveries, and engine-room templates as the public API. A `hull_from_profile` helper is enough. Style libraries can wait until the evals show agents cannot form a hull from `box` and `mirror`.
- `MISSING_R = DOWN_WEST` applied to every part. It matches their wedge measurement and contradicts sw-built-suit's wheel measurement. Keep it as a hypothesis.
- Windows-only installer assumptions. swbuild should run wherever the agent runs. Export to a Stormworks folder is optional and off by default.

### 2.3 swmc (AndryS0)

<https://github.com/AndryS0/swmc> at `62c9b4cc7c6e63db4800418e139aed2f43549f83`.

Python library, MCP server (30 tools), browser graph editor, and CLI for microcontroller XML only. Types were read out of `stormworks64.exe` v1.15.23 (sha256 in the README), Lua 5.3. Round-trip tested on a 124-component chip. Pure Python, no install requirements beyond the package.

**License.** MIT, Copyright (c) 2026 Andrii Savenko. `LICENSE` also carries luaparse's MIT notice and an explicit note: names and descriptions in `nodetypes.py` were read out of the game binary, the game is the property of its developers, and the MIT grant covers the project's own code. Do not copy `nodetypes.py` or `stormworks_microprocessor_node_types.json` into this repo. Depending on the package later, or re-deriving the 60 types from the published makkii table plus our own game exports, is the clean path.

**Reuse, in milestone 8**

- The document model: load, add, connect by pin label, validate, save, with unknown fields preserved.
- The serializer rules in section 1.6 (states mirror, raw newlines, `text`/`value`, type 0 default).
- MCP shape worth copying at small scale: resources for the open document, `notifications/resources/updated`, a `validate` tool, and a `batch` tool so a multi-edit is one undo step. Thirty tools is still more than swbuild's vehicle server should expose; the microcontroller compiler should be a Python function, with swmc-style tools only if the evals need to edit an existing chip in place.
- Atomic save via a temp file and `os.replace`.
- Conflict behaviour when the file changes underneath an unsaved edit: warn, do not pick a winner.

**Do not copy**

- Autosave into the game's microcontroller folder as the default. swbuild's default is a project draft. Export is explicit and uses a new filename.
- The vendored luaparse bundle, unless we need a browser. Python-side Lua checking can wait.
- Their MCP process model (watch the game's folder, live reload). Different product.

### 2.4 Other format work

No repository, wiki page, or tool with the name "Stormworks XML Shower" or "XML Shower" turned up in searches on 14 Dec 2026. The visual and format tools that did:

| Project | What it is | License seen | Use |
| --- | --- | --- | --- |
| [struner11 XML Tool](https://struner11.com/stormworks/xml/) | Browser preview for stretching a few block types. The page is a canvas app; this fetch did not get a write-up of the format. | Not stated | Pointer only. The Steam pipe guides cover the same stretch idea. |
| [Se-sSi/Stormworks-Modding-Tool](https://github.com/Se-sSi/Stormworks-Modding-Tool) | Edits component-definition XML (voxels and surfaces), not vehicle saves. | Not re-checked | Out of scope. Definitions are inputs to the catalog. |
| [Archimagus/stormworkshop](https://github.com/Archimagus/stormworkshop) | Browser viewer for definition voxels, surfaces, buoyancy, logic nodes, and meshes. | Not re-checked | Useful later if we render from meshes. Vehicle XML is a different file. |
| [Geometa asset modding](https://geometa.co.uk/wiki/stormworks/asset_modding) | Official guide to definitions: voxels, surfaces, logic nodes, axes. | Official docs | Primary source for definition fields. It does not document the vehicle save. |
| [PieKing1215/sw-rs](https://github.com/PieKing1215/sw-rs) | Rust microcontroller ser/de with a byte-identical goal. Vehicle XML listed as WIP (last push Mar 2023). | Not re-checked this pass | Superseded for our purposes by swmc and sw-built-suit. |
| [stormworks-utils/sw_mc_lib](https://github.com/stormworks-utils/sw_mc_lib) | Rust microcontroller parser that can also parse vehicles. Custom XML parser for the game's quirks. | MIT, copyright 2023 stormworks-utils | Same niche as swmc. Read it before writing the milestone 8 compiler; do not vendor. |
| [campbell-comer/microcontroller-to-lua](https://github.com/campbell-comer/microcontroller-to-lua) | Format notes with a confidence tag on every claim, plus a netlist and a tick-accurate simulator. | Not re-checked | The confidence-tag habit is worth copying. Their `docs/xml-format.md` is the third opinion on MC XML. |
| [makkii.jp microcontroller XML](https://docs.makkii.jp/stormworks/logic/microcontroller-xml) | Japanese reference: block types 0–59, pin types, bridge, Lua type 56. | Community wiki | Cite for type ids. |
| [Cuh4/StormworksMCLuaDocumentation](https://github.com/Cuh4/StormworksMCLuaDocumentation) | `intellisense.lua` for the chip API. | Docs | Milestone 8. |
| [Toast732/sw-xml-to-json-parser](https://github.com/Toast732/sw-xml-to-json-parser) and [stormwiki](https://stormwiki-a0fcf.web.app/) | Definition dump for a wiki. | Not re-checked | Catalog cross-check, not a vehicle writer. |
| [Rodhern/StormworksVehicleParser](https://github.com/Rodhern/StormworksVehicleParser) | Incomplete F# reader. | "Other" | Skip. |
| [PieKing1215/sw-vehicle-breakdown](https://github.com/PieKing1215/sw-vehicle-breakdown) | Browser cost and mass table. Definitions baked in CI from the live game. | Not re-checked | Mass figures must come from the user's current definitions, not a snapshot we vendor. |

Pipe stretching ([Kahrstrom's Steam guide](https://steamcommunity.com/sharedfiles/filedetails/?id=2411832726), [The Math behind the XML](https://steamcommunity.com/sharedfiles/filedetails/?id=3350900327)) writes non-orthonormal `r` values. The game draws them. The SDK should load and save them, and should not offer stretch as a modelling operation in v1. Illegal rotations are a validator error on SDK-authored parts and a warning on imported parts.

## 3. MCP, and the code-execution pattern

### 3.1 Spec and SDK

- Current specification revision: [2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28). Requests are stateless and self-contained. Discovery is `server/discover`. The initialize handshake is the older path.
- Previous handshake revision, still what many clients speak: [2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25).
- Official Python SDK: [`mcp` on PyPI](https://pypi.org/project/mcp/), MIT, Python ≥ 3.10. Current release line is 2.x (2.3.0 as of the 2 Oct 2026 upload; docs checked 14 Dec 2026). It speaks 2024-11-05, 2025-03-26, 2025-06-18, 2025-11-25, and 2026-07-28. `LATEST_PROTOCOL_VERSION` is `2026-07-28`; the handshake version clients still offer is `2025-11-25`.
- **FastMCP was renamed `MCPServer` in SDK 2.** `from mcp.server.fastmcp import FastMCP` raises `ModuleNotFoundError`. The replacement is `from mcp.server.mcpserver import MCPServer`. Decorators `@mcp.tool()`, `@mcp.resource()`, and `@mcp.prompt()` carry over. Docs: [What's new in v2](https://py.sdk.modelcontextprotocol.io/whats-new/), [migration](https://py.sdk.modelcontextprotocol.io/migration/), [building servers (v1 FastMCP manual)](https://py.sdk.modelcontextprotocol.io/v1/server/). v1 is a maintenance line (`mcp>=1.28,<2`).

swbuild should depend on `mcp>=2` and construct an `MCPServer`. That is the current FastMCP. Pinning v1 to keep the class name `FastMCP` freezes the server on a maintenance branch for a name the user-facing docs can explain in one sentence.

Transports: stdio for Claude Desktop and Cursor. Streamable HTTP is available and is the wrong default for a local vehicle tool. The 2026 revision has no session id, which is fine: the vehicle session lives in the server process, not in the protocol session.

SDK 2 still serves a 2025 client that sends `initialize`, on the same stdio server, with no flag.

### 3.2 Tools, resources, structured output, images

From the spec and the SDK server guide:

- **Tools** do work and may have side effects. **Resources** are file-like data the client reads. **Prompts** are templates. A parts catalog, the API reference, and example scripts are resources. `run_build` and `place_part` are tools.
- Tool results should be structured. Annotate the return type (a dataclass or TypedDict) and the SDK publishes `outputSchema` and `structuredContent`. It also sends a text copy for older clients. Set `structured_output=False` only when the result is intentionally prose.
- Images: return `Image` (in v2, from `mcp.server.mcpserver`) with PNG bytes. A tool may return a structured payload and an image together. Prefer that over a resource the model must remember to read. Stormworks-MCP's useful habit is "every edit returns a picture".
- Tool annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) exist so clients can skip a consent prompt on a pure read. Set them honestly. `save` is destructive relative to the project draft and must not be marked read-only. The spec says hosts should treat annotations as untrusted unless the server is trusted; set them anyway.
- Errors: raise a tool error (`isError`) for a script that fails validation or times out, and put the diagnostics in the structured payload. A valid vehicle with warnings is a successful tool result.
- Pagination belongs on `search_parts`. A 759-part dump in one response will crowd the context.
- Security notes in the spec apply directly: `run_build` is arbitrary code execution. Consent is the host's job; the sandbox in section 4 is ours. Do not give the tool a path argument that can write outside the project directory.

### 3.3 Few tools, and code mode

Two write-ups of the same result:

- Anthropic, [Code execution with MCP](https://www.anthropic.com/research/code-execution-with-mcp) (4 Nov 2025). Presenting MCP tools as a code API, and running that code in a sandbox, cut a large tool catalog from about 150k tokens of definitions to about 2k, because the agent loads only the tools it calls. Intermediate results stay in the interpreter.
- Cloudflare, [Code Mode](https://blog.cloudflare.com/code-mode/) (26 Sep 2025) and the [follow-up](https://blog.cloudflare.com/code-mode-mcp/) (20 Feb 2026). Models write real code more reliably than they emit tool-call tokens, and a script can loop and filter without a round trip per item. Their later guide ([build a Code Mode server](https://developers.cloudflare.com/agents/model-context-protocol/guides/build-codemode-mcp-server/)) splits the idea in two: one `code` tool when the API is small enough to show, or `search` plus `execute` when the API is huge.

swbuild is the first pattern, with a stronger twist. The code the agent writes is not a wrapper that calls MCP tools. It is the product: a Python script against a typed library, and the only high-level tool is "run this script". MCP tools that place a single part exist for small edits, and each of them appends the equivalent Python to the session script so the two representations stay one program.

That argues for this tool list and no more:

| Tool | Role |
| --- | --- |
| `run_build` | Execute a script. Return diagnostics, stats, and render images. |
| `search_parts` | Find a definition by name or description. Paginated. |
| `place_part`, `remove_parts`, `wire` | Small edits that also append source. |
| `inspect` | A region or one part: voxels, ports, links. |
| `render` | A view, when the model wants another picture without editing. |
| `import_vehicle` | Load a save into the session and decompile it to Python. |
| `save` | Write a versioned draft, or export a new filename. |

`get_part` as a separate tool is optional; `search_parts` can return the port list for a single hit. Resources hold the API text, the catalog index, and the examples, so those tokens are pulled when needed rather than stuffed into every tool description.

Stormworks-MCP shows the failure mode this list is avoiding: a capable server whose agent manual is a catalog of stages, presets, and repair ids. swmc's 30 microcontroller tools are reasonable for a graph editor and too many to put next to `run_build`. If a chip editor is exposed later, it should be a second server or a second script API, not 30 more tools on this one.

## 4. LLM codegen

What makes an agent succeed at this kind of script, from the code-mode results above, from CadQuery and build123d's public style, and from what sw-built-suit already does with SWBL diagnostics.

### 4.1 Typed API, rich docstrings

The model copies patterns it has seen. CadQuery and build123d are the closest widely trained examples: a handle (`Workplane` / `BuildLine`), context managers (`with BuildPart()`), and methods that return the handle. swbuild's `Vehicle`, `with v.mirror()`, and `place() -> PartHandle` match that shape. The user's sketch is the right one.

Practical rules:

- Every public method has a docstring that states units (voxels, 0.25 m), the default orientation, and what error is raised. The docstring is the manual the resource serves.
- Port names are attributes with types (`seat.axis_ws: BoolOutput`), not strings the model invents. A wrong name is an attribute error at the script line, which is the best diagnostic we can produce.
- Orientation arguments are an enum, not nine integers. The raw matrix stays available for import, as sw-built-suit's `rot "..."` does.
- `pyright` strict on the public package, and a generated `.pyi` so the checker and the model see the same signatures. swmc ships `py.typed` and checks a consumer of the installed package; do that for `swbuild`.

### 4.2 Stubs generated from the catalog

Hand-writing 759 part classes will drift from the game. Generate them.

- Input: the user's `rom/data/definitions`, parsed once by `swbuild catalog import` into a JSON catalog we own. Do not commit the game's XML. Do not commit a full catalog JSON if it is a straight extract of names and descriptions; generate it in the user's environment. Tests use a small hand-written catalog (block, wedge, seat, motor, and the other parts the examples touch).
- Output: `parts.py` and `parts.pyi`. Each class carries mass, voxel footprint, allowed rotations if the definition constrains them, and one attribute per logic node with direction and type. Docstring: the definition's `short_description` and `description`.
- Properties learned from saves (sw-built-suit's `catalog learn`) are a second pass. Unknown property keys on an imported file are still preserved.

Generation is deterministic and checked in. A test fails if the generator output differs from the committed stubs for the fixture catalog.

### 4.3 Errors tied to source lines

sw-built-suit returns `path:line:col` because SWBL is parsed with spans. Python already has spans.

- Run the script with `compile(source, filename, "exec")` and a real filename (`<session>` or the draft path) so tracebacks name a line.
- Each `place`, `box`, and `wire` records `inspect.currentframe()` caller line, or a node from `ast` if the script is parsed first. Validator findings (overlap, disconnected part, type mismatch) cite that line, not only the voxel coordinate.
- A syntax error, an unknown part, a bad orientation, and a validator error are one diagnostic list: severity, line, message, and a short hint (`Wedge has no port 'throttle'`; ports are `...`). The MCP tool returns that list as structured content.
- Do not catch and rephrase `Exception` into "build failed". Keep the traceback line.

### 4.4 Examples as resources

Three or four scripts that compile, rendered and saved, exposed as resources:

- `swbuild://docs/api` — generated from docstrings.
- `swbuild://catalog/index` — names and one-line descriptions. The full port list is `swbuild://catalog/part/{id}`, fetched after `search_parts`.
- `swbuild://examples/skiff.py` and the other scripts in the plan.

The system prompt for evals should say: read the example resource, then write a script, then call `run_build`. That is the code-mode loop with a library instead of a generated TypeScript RPC layer.

### 4.5 Sandboxed execution

Anthropic's note on code execution: the win (fewer tokens, better composition) comes with a sandbox requirement. Cloudflare's Code Mode runs the script in an isolate so the only capabilities are the provided API.

For a local Python tool:

- Child process, not `exec` in the server. Timeout (default a few seconds; a large hull script may need longer, capped).
- `resource.setrlimit` for `RLIMIT_CPU` and `RLIMIT_AS` in the child before the script runs. Address-space limits are a blunt instrument on Python; pick a cap that still imports the library (on the order of 1–2 GB) and document it. `RLIMIT_NOFILE` small. `RLIMIT_NPROC` zero or one.
- Import allowlist: `swbuild`, `math`, `typing`, `dataclasses`, `collections`, `itertools`, `functools`, `copy`, `enum`. A custom meta-path finder rejects everything else. This is not a security boundary against a determined attacker who can already talk to the MCP server; it stops the model from `os.system` and from reading the user's home directory by accident. Say that in the README.
- The script's only output channel is the build model, serialised by the library to a pipe or a file inside a fresh temp directory. The child starts with a cwd inside that directory.
- No network from the child. If `bubblewrap` or a similar sandbox is present, use it; if not, the allowlist and the temp cwd are the v1 story. Do not shell out to the network "to render".
- The parent is the only process that writes the project directory or the Stormworks vehicles folder.

RestrictedPython is a weaker version of the allowlist and is easy to grow holes in. Skip it.

## 5. Addon Lua API (telemetry, later)

This is the mission-script API, not the microcontroller API. The best machine-readable copy is [Cuh4/StormworksAddonLuaDocumentation `docs/intellisense.lua`](https://github.com/Cuh4/StormworksAddonLuaDocumentation/blob/main/docs/intellisense.lua). The Japanese wiki translation [アドオンLua/Vehicles](https://wikiwiki.jp/sbarjp/%E3%82%A2%E3%83%89%E3%82%AA%E3%83%B3Lua/Vehicles) says its source text matches Stormworks v1.15.23 (noted there as released 2026-09-10). Older gists ([carsakiller](https://gist.github.com/carsakiller/9084e1672678bfeebe1f6f5eaef83dd4), [just-push-it](https://gist.github.com/just-push-it/8c6550f17f78234b47bbb0ea15a4c6dc)) disagree on signatures. Prefer Cuh4, and treat the wiki as the v1.15.23 cross-check. **Documented**, not run.

### 5.1 Spawn

```lua
vehicle_id, is_success, group_vehicles, group_id =
    server.spawnVehicle(matrix, save_name)
```

`save_name` is a file in the host's vehicle save folder. The Cuh4 note says a missing file still spawns an empty vehicle, and the caller cannot tell. `server.spawnVehicleSavefile` is a deprecated alias.

`matrix` is `SWMatrix`, a 16-number array. Indices 13, 14, 15 (1-based) are x, y, z. Constructors: `matrix.identity`, `matrix.translation`, `matrix.rotationX/Y/Z`, `matrix.multiply`. World position of a voxel, including sub-bodies since v1.8.5: `server.getVehiclePos(vehicle_id, voxel_x, voxel_y, voxel_z)`.

Related: `server.spawnAddonVehicle(matrix, addon_index, component_id)` for a vehicle packed in a mission, `server.despawnVehicle`, `server.resetVehicleState` (reload as if from a workbench), `server.setVehiclePos` / `setVehiclePosSafe`.

### 5.2 HTTP back to the SDK

```lua
server.httpGet(port, request)   -- request is a URL, 4082 chars max
function httpReply(port, request, reply) end
```

Limited to one request per 2 ticks (32 per second); extras queue. A request to port 0 is delivered to all addons on the next tick, with the request string. `httpReply` is the global callback when a response arrives. Cuh4's parameter names are `(port, request, reply)`. The carsakiller gist uses `(port, url, response_body)` for the same callback; the Cuh4 names match the wiki's "request and reply" wording more closely. **Open** only at the level of parameter names, not behaviour.

This is the telemetry path for milestone 8: an addon spawns a vehicle the SDK just exported, polls state, and `httpGet`s a localhost URL the SDK is serving. The SDK never needs to inject Lua into the vehicle. The addon is a separate, optional component, off unless the user installs it.

### 5.3 Vehicle data and sensors

`server.getVehicleData(vehicle_id)` works whether or not the vehicle is fully simulated. Fields in the Cuh4 annotations: `name`, `tags`, `tags_full`, `group_id`, `transform`, `simulating`, `editable`, `invulnerable`, `static`, `authors` (`name`, `steam_id`). The older gist also lists `filename`, `mass`, and `voxels` on this call. The v1.15.23 wiki puts mass and voxels on the loaded-components call instead. Prefer the split below until we log one live response.

`server.getVehicleComponents(vehicle_id)` requires a loaded vehicle. It returns `mass`, `voxels`, seated `characters`, and component tables: `signs`, `seats`, `buttons`, `dials`, `tanks`, `batteries`, `hoppers`, `guns`, `rope_hooks`. Each entry has `name` and editor `pos` (`x`, `y`, `z`). Type-specific fields include seat occupancy (`seated_id`), button `on`, dial `value` and `value2`, tank `value` / `values` / `capacity` / `fluid_type`, battery `charge`, hopper contents, weapon `ammo`.

Per-name getters, also overloaded by voxel coordinate: `getVehicleTank`, `getVehicleSeat`, `getVehicleSign`, `getVehicleBattery`, and the dial/button equivalents in the same file.

There is no addon call that reads an arbitrary logic node. Altimeter, GPS, speed, and tilt are vehicle logic. The way to see them from an addon is to wire those sensors to named dials (or a Lua chip that writes a dial) and read `getVehicleComponents`. Mass and voxel count come from the loaded vehicle directly, which is the right check for "did the file we exported spawn as the vehicle we built".

`onVehicleDamaged(vehicle_id, damage_amount, voxel_x, voxel_y, voxel_z, body_index)` is the damage hook. `body_index` 0 is the main body.

### 5.4 What milestone 8 should build

A small addon script, not a general mission framework:

1. `server.spawnVehicle` at a translation matrix, using the exported filename.
2. Wait until `getVehicleData(...).simulating` is true.
3. Read `getVehicleComponents` and POST a JSON snapshot to `127.0.0.1` via `server.httpGet`.
4. Stop. Physics comparison against sw-built-suit stays optional and out of process.

Rate limit and the empty-spawn footgun belong in the addon comments. The SDK should treat a telemetry timeout as "the game did not answer", not as a failed build.

## 6. Consequences for the plan

1. One in-memory model is the source of truth. XML is a serialization of it, with a raw-byte side channel for anything the model does not understand, so load/save is byte-identical on the game's own files.
2. Python is the authoring language. SWBL is evidence that a compiler, a decompiler, and line-numbered errors are achievable, and it is not the language we should ship.
3. The MCP server is a thin runner around that library: one code tool, a handful of edits that append to the same script, resources for docs and examples, images in the tool result.
4. The catalog is generated on the user's machine from definitions. Stubs for tests are generated from a tiny fixture catalog. Game XML, meshes, and extracted executable strings stay out of the repo.
5. Save paths default to a project directory of versioned drafts. Copying into `data/vehicles` uses a new name, refuses to overwrite, and writes via a temp file and replace.
6. Three format questions are explicit milestone 2 experiments, not guesses baked into the first serializer: the geometric meaning of omitted `r`, whether the renderer must flip X, and the exact 16 attribute names of `local_transform` versus `SWMatrix`.
