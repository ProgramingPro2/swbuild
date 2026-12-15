# Fixtures

These files are authored for swbuild. They are not copies of Stormworks game
files, meshes, or strings extracted from the game executable.

Element and attribute names (`d`, `r`, `sc`, `t`, `vp`, `bc`, `logic_node_link`,
`microprocessor_definition`, and the `00`–`15` attributes on `local_transform`)
follow the Geometa asset-modding guide and `docs/RESEARCH.md`. Definition XML
under `definitions/` uses the same field names so the catalog tests run without
a game install. `SWBUILD_ROM` is optional and is not required for CI.

Colours, masses, port labels, and voxel footprints in the fixture definitions
are chosen for the tests. They are not measurements from a game install.
