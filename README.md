# swbuild

Python 3.12+ SDK and MCP server for designing Stormworks vehicles. You write ordinary Python. swbuild compiles it to vehicle XML.

One voxel is 0.25 m. +Y is up. +Z is north. A component rotation `r` is a column-major local-to-world matrix. `NORTH_UP` is the identity `1,0,0,0,1,0,0,0,1`.

## Install

```bash
uv sync
uv run pytest
uv run ruff check swbuild tests examples evals
uv run python -m swbuild.mcp
```

`SWBUILD_ROM` is optional. CI and the fixture catalog do not need a game install. Point it at a backup copy, not the live install. See [Local backup and Lua simulator](#local-backup-and-lua-simulator).

Check a script from the command line:

```bash
uv run swbuild check examples/skiff.py
uv run python -m swbuild check examples/skiff.py
```

## MCP client

One process holds one session. Leave it running. A reconnect starts a fresh session unless `run_build` is given a draft name.

Cursor or Claude Desktop:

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

The server class is `MCPServer` from `mcp.server.mcpserver` (mcp 2.3.0). FastMCP was renamed in that SDK.

Example prompt:

> Build a small skiff: a flat block deck, a pilot seat facing north, a small electric motor behind the seat, and a wire from the seat's axis_ws output to the motor throttle. Read swbuild://docs/api and swbuild://examples/skiff. Save the draft as skiff.

## Sandbox

`run_build` executes the script you (or the model) wrote. The child is a subprocess with a temp working directory, an import allowlist, `RLIMIT_CPU`, `RLIMIT_AS` (2 GiB), and a wall-clock timeout. `time` is on the allowlist so `time.sleep` can be killed by that timeout. This is not a security boundary against a CPython escape. Do not point it at code you would not run yourself.

Drafts go to `./swbuild-project` or `SWBUILD_PROJECT`, under `drafts/<name>/<revision>.xml`. Export runs only when the script calls `save(..., export=True)`, and only if `<vehicles>/<name>.xml` does not already exist. On Linux, set `SWBUILD_VEHICLES` or export returns an error. swbuild never deletes or overwrites a file in the vehicles folder.

## Status

Milestones 2–7 are implemented. Milestone 8 is not started.

| Milestone | What landed |
| --- | --- |
| 2 | Core model, 24 orientations, lossless XML DOM, load and save. Omitted `r` stays omitted. |
| 3 | Fixture catalog, generated `parts.py`, vehicle builder, skiff, hull, and buggy examples. |
| 4 | Validator with script line numbers, sandbox, mass and centre of mass, PNG renders, `swbuild check`. |
| 5 | MCP server: `run_build`, docs and catalog resources, draft revisions, non-destructive export. |
| 6 | `place_part`, `remove_parts`, `wire`, `inspect`, `search_parts`, `render`, `import_vehicle`, and `save`. Import keeps the loaded model (paint, omitted `r`, raw leftovers). The session script is decompiled text, and it now includes non-default paint and `rotation=DEFAULT` for the advanced wheel. Later edits apply on that model and append Python. A failed edit restores the previous vehicle. `save(name, export=False)` writes the next draft revision and `script.py`. `export=True` still refuses to overwrite a vehicles-folder file. |
| 7 | Ten task files. Task 9 is skipped. The fixture agent runs each reference script once in the sandbox. It does not drive an MCP tool loop. Predicates can fail. Tasks 6, 7, 8, and 10 score the imported vehicle against the result (seat unmoved, cell removed, length +2, original file hash unchanged). |

Latest local run:

- `uv run pytest -q` — 65 passed, 7 deselected (`game` and `lua` need a backup and an external editor checkout)
- `uv run pytest -m game` — 3 passed
- `uv run pytest -m lua` — 4 passed
- `uv run ruff check swbuild tests examples evals` — clean
- `uv run pyright` on `swbuild/__init__.py`, `swbuild/api`, and `swbuild/core` — 0 errors
- `uv run python evals/run.py --agent fixture` — validity 1.00 on 9 scored tasks

## Local backup and Lua simulator

The default `uv run pytest` does not read a Stormworks install. `pytest -m game` and `pytest -m lua` are the optional suites. They read environment variables and do not write the live game directory or the live vehicles folder.

Make a backup outside the repo (this tree gitignores `.local/`). Copy only:

- `rom/data/definitions`
- `game_constants.xml` from `rom/data`, if that file is present
- the vehicles folder's `*.xml` files
- the microprocessors folder's `*.xml` files, if present

Do not copy meshes or the executable. Do not commit the copy.

```bash
export SWBUILD_ROM=/path/to/stormworks-backup
export SWBUILD_VEHICLES=/path/to/stormworks-backup/vehicles
export SWBUILD_VEHICLES_CORPUS="$SWBUILD_VEHICLES"
export SWBUILD_MICROPROCESSORS=/path/to/stormworks-backup/microprocessors
uv run pytest -m game
```

`SWBUILD_ROM` is the backup root (`rom/data/definitions` underneath) or the definitions directory itself. `import_rom` keeps ids listed in `catalog/common.txt`. The game suite load/saves every vehicle XML in `SWBUILD_VEHICLES_CORPUS` and expects the same bytes. Microprocessor XML is checked with the DOM emitter. `SWBUILD_VEHICLES` is also the export destination: point it at the backup, or at another directory you are willing to add files to, so an export cannot touch the live saves.

[Pony IDE](https://lua.flaffipony.rocks/) simulates Stormworks microcontroller Lua in the browser. The source is [gitlab.com/stormworks-tools/editor](https://gitlab.com/stormworks-tools/editor) (MIT). That repo's `npm test` is a stub (`Error: no test specified`). There is no CLI. The simulator is `src/scripts/lua_emulator.js` and `src/scripts/stormworks_lua_api.js`, with the vendored Fengari build in `scripts/lib/fengari_web.js`. swbuild does not vendor that project.

Clone the editor somewhere outside this repo and point `SWBUILD_LUA_EDITOR` at it:

```bash
export SWBUILD_LUA_EDITOR=/path/to/editor
uv run pytest -m lua
```

`tests/test_lua_sim.py` runs `node tools/pony_lua_host.js`. The host loads that checkout, calls `onTick` and `onDraw`, and checks `input`, `output`, and `screen` the way the IDE does. It does not start Stormworks. If `SWBUILD_ROM` has a `microprocessors` directory, or `SWBUILD_LUA_SAMPLES` is a directory of `.lua` files, the lua suite also ticks up to two of those scripts. Sample files stay in a temp directory.

## Gaps

- The catalog is seven authored parts: block, wedge, pyramid, pilot seat, small electric motor, one advanced wheel, and a small battery so an electric input can see another component's output. Stubs are generated from `tests/fixtures/definitions`. `catalog/common.txt` is the id list `import_rom` keeps. `import_directory` does not filter.
- When a component omits `r`, `assumed_rotation()` uses identity and does not write `r` back. That default is unresolved. The advanced-wheel map is not applied.
- Digit-leading `local_transform` attributes stay raw. There is no matrix mapping for them.
- Buoyancy is `submerged_voxel_estimate`: the count of voxels with `y < 0`. It is not a force.
- The renderer does not flip X. Handedness of the top view is unconfirmed.
- Edit tools return diagnostics and stats. `run_build` and `render` return PNGs.
- Live eval backends (`anthropic`, `openai`) are stubs. They do not call a network model.
- The sandbox is an import allowlist. It hides `os`, `sys`, `subprocess`, and `resource` from swbuild modules in the child. It is not a security boundary against a remaining hostile CPython escape.

## Next step

Milestone 8: microcontroller compiler and telemetry addon. Not started.
