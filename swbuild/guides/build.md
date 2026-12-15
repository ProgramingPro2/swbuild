# Building a vehicle

Positions are integer voxels. One voxel is 0.25 m. +Y is up. +Z is the bow.

A definition id is the filename stem of a real definition (`seat`, `motor_small`, `propeller`). Do not invent an id. Search `.local/parts/index.md`, then open that one part file. The same pages are `swbuild://parts/{id}` when the library has been generated.

Logic node types, in order:

0. bool
1. number
2. power
3. fluid
4. electric
5. composite
6. video
7. audio
8. rope

`wire` joins signals (bool, number, electric). `pipe` joins power (type 2) and fluid (type 3). A number wire is not a shaft.

A saved file that still has warnings is not finished. Drive rules are in the drive guide. Hull shape is in the hull guide.
