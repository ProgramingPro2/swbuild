---
name: stormworks-drive
description: >-
  Wires a driveable Stormworks boat or car: battery to motor electric,
  seat or throttle lever to motor throttle, and motor RPS to a propeller
  or powered wheel. Use when building a boat or car that must move under
  its own power.
---

# Stormworks drive

Electric (type 4): connect the battery Electric node to the motor Electric node.

Number (type 1): connect seat Axis 2 (W/S, local voxel 1,1,2 on `seat`, range -1..1) or a throttle lever to the motor Throttle. On `motor_small`, Throttle, Electric, and RPS all sit on voxel 0,0,0.

Shaft (type 2): connect motor RPS to the propeller RPS, or to a powered wheel RPS, by touching voxels or with `pipe` / `wire` on those power ports. A number wire does not turn a propeller. The propeller id is `propeller`, not `propeller_small`.

Motor throttle is how hard the motor converts electricity into torque.

A prefab diesel is the other shaft source. It needs fuel, air, exhaust, and cooling on fluid networks, and a clutch on the power shaft so the engine can spin before the propeller takes the load.
