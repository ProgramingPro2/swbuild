---
name: stormworks-build
description: >-
  Places parts, wires logic, and saves Stormworks vehicles with swbuild.
  Use when building or editing a Stormworks vehicle, boat, or car, when
  choosing a component definition id, or when a save still has validator
  warnings.
---

# Stormworks build

One voxel is 0.25 m. +Y is up, +Z is the bow (north), and +X is starboard.

Logic types are 0 bool, 1 number, 2 power, 3 fluid, 4 electric, 5 composite, 6 video, 7 audio, and 8 rope. Number wires are not shafts. Power and fluid are networks: nodes join when their voxels touch, or through a pipe link.

A component `d` id must be a real definition filename. Never invent ids such as `seat_pilot` or `propeller_small`. Real examples: `seat`, `motor_small`, `battery_small`, `propeller`.

A save that still has validator warnings is not finished.

Open `.local/parts/index.md`, then the one part file. Never invent an id.

For a boat or car that has to move, read [stormworks-drive](../stormworks-drive/SKILL.md). For the outer shell, read [stormworks-hull](../stormworks-hull/SKILL.md). Wiki pointers are in [fandom.md](fandom.md).
