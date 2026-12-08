# IoRT smart home: scenario, messages and contracts

Item 1 of the thesis plan: an Internet-of-Robotic-Things home where people (through a
wearable), a mobile robot, a manipulator and IoT devices share activities, and semcom
carries all of their traffic. The generator is `iort/` (`python -m iort.generate`).
This document fixes what it simulates, what each message contains and what fidelity
each field needs.

## Why a custom simulator

Gazebo or Webots would render physics we do not measure: the evaluation is about
messages, not about how long a task takes (advisor's note: "não focar no tempo de
tarefa"). A seeded Python simulator:

- runs headless on the Colab VMs with only numpy and scipy;
- gives a byte-identical dataset for the same seed whatever the worker count (checked);
- makes every episode an independent home, which is what sembench needs for groups.

The behaviour comes from models of the real devices:

| Agent | Model |
|---|---|
| Mobile robot (TurtleBot-class, tray on top) | Diff-drive kinematics (0.4 m/s, 1.2 rad/s), A* on a 5 cm occupancy grid inflated by the robot radius, waypoint shortcutting, localization drift that is corrected over time. 2D LiDAR: 36 beams raycast against walls, furniture and people, sigma 1 cm, 1% dropouts. RGB camera: 70 deg field of view, 4 m range, wall occlusion, distance-dependent misses and confidence, pinhole bounding boxes. |
| Manipulator (UR5e-class on the kitchen counter, Robotiq 2F-85 gripper) | UR5e DH kinematics, damped least-squares IK with the tool pointing down, rest-to-rest quintic joint trajectories under 1 rad/s, gravity joint torques from link masses and payload, a wrist force/torque sensor with payload weight, contact transients and noise. |
| Person + wearable (smartwatch) | Walking along A* paths. Heart rate tracks the activity (resting, walking, fallen). SpO2, skin temperature, step count from stride length, battery, BLE room. Voice intents with recognizer confidence. A fall as 1 s of 25 Hz accelerometer data (free fall, impact, lying). |
| IoT (Zigbee through the hub) | A PIR per room (on with movement, off after 30 s), temperature and humidity per room every 60 s with kettle heating, smart plugs (kettle 2 kW, TV or lamp) with power and energy, front door contact, smart lock, video doorbell, pillbox lid. |
| Hub (home server) | Coordinates each activity with `task` messages (assign and done per step), `notify` to the wearable, and `alert`. |

Homes are randomized: room sizes, door positions, furniture placement (kept clear of
doors and checked for connectivity), object positions, residents (one, or two with
probability 0.35, ages 25-92), device phases and the clock (2025, 07:00-22:00).

## Shared activities

Each episode runs one activity. Every one involves the wearable, the robot, the arm,
the IoT devices and the hub, and they depend on each other's messages.

| Activity | Weight | Flow |
|---|---:|---|
| fetch | 0.25 | Person asks via the wearable → hub sends the robot to the counter → camera sees the object → arm picks it and places it on the robot's tray → robot drives to the person → notify → ack. |
| medication | 0.15 | Hub reminder → robot to counter → arm puts the pillbox on the tray → robot to person → pillbox lid sensor opens and closes → ack. In 25% of cases there is a second, warning reminder after 60 s with no response. |
| fall | 0.15 | Person walks, falls (wearable `fall` with accelerometer burst, heart rate rises, PIR) → hub `alert` → robot drives to the person, camera reports `person_lying` → notify "Are you OK?" → the person cancels (55%), or the hub escalates to a caregiver. |
| visitor | 0.15 | Doorbell → notify → robot goes to the hall → the person says to open (70%: lock opens, door opens and closes, camera sees the visitor, lock re-locks) or declines (the robot speaks to the visitor). |
| tea | 0.15 | Voice request → hub switches the kettle plug on (power, kitchen temperature rises) → arm places the mug beside the kettle → kettle off after 80-160 s → notify → the person walks to the kitchen. |
| find | 0.15 | "Where are my keys" → robot searches rooms, turning in place, until its camera detects the object → notify with room and nearest furniture → ack. |

The traffic is concurrent: every agent keeps publishing its periodic telemetry during
the activity, and messages are interleaved in send order. For example, odometry is
sent at 1 Hz while moving and every 5 s at rest, joints at 2 Hz while moving, and
vitals every 10 s.

## Messages

Each record is one message:

```
{"hdr": {"src": "tb-1", "seq": 39139, "t": 1760000001802[, "dst": "arm-1"]}, "<type>": {...}}
```

`t` is Unix time in ms and `seq` is a per-source, per-type counter. One top-level key
names the type, so every field has its own JSON pointer and its own tolerance.

| Agent | Type | Fields |
|---|---|---|
| wearable | `vitals` | hr, spo2, skin_c, steps, act, room, bat |
| | `intent` | utter (free text), cmd, conf, obj?, place? |
| | `ack` | task, ok, via |
| | `fall` | conf, impact_g, acc[25][3] |
| mobile robot | `odom` | pose{x, y, th}, twist{v, w} |
| | `scan` | amin, inc, rmax, ranges[36] (null = no return) |
| | `det` | cam, objects[{cls, id, conf, x, y, bbox[4]}] |
| | `nav` | status, remaining_m, goal{x, y, th} |
| | `state` | mode, bat, volt, charging, load |
| | `say` | task, text |
| manipulator | `joints` | q[6], qd[6], tau[6] |
| | `tcp` | p[3], r[3] (axis-angle) |
| | `ft` | f[3], t[3] |
| | `grip` | pos, force, obj |
| | `phase` | task, phase, obj |
| IoT (`hub-zb`) | `iot` | dev, room?, one of motion / temp_c+rh / power_w+on+kwh / open / locked / ring, bat? |
| hub | `task` | id, act, step, cmd, status, obj?, place?, x?, y? |
| | `notify` | task, text, level |
| | `alert` | task, level, reason, room, to? |

In a 300-episode sample (68,117 messages), odometry, joints, force/torque, detections,
scans and IoT make up about 85% of the traffic. Coordination messages (`intent`,
`task`, `notify`, `ack`, `alert`, `fall`, `phase`, `grip`, `say`) are about 6%.

## Fidelity contracts

`iort/contract.py` writes two contracts in sembench's structured form:

- **exact**: every field arrives unchanged, which is a plain bit pipe.
- **telemetry**: a measured float may differ by at most a fixed absolute tolerance. Each
  tolerance is no larger than the sensor's own noise or resolution, or than what its
  consumer needs. Integers, strings, booleans, ids, headers and commanded targets
  (`task.x`, `task.y`) stay exact.

| Field | Tolerance | Basis |
|---|---:|---|
| odom pose x, y | 1 cm | localization accuracy ~5 cm |
| odom th, nav goal th | 0.005 rad | 0.3 deg |
| odom twist v, w | 0.01 | wheel odometry noise |
| scan ranges | 2 cm | 2D LiDAR accuracy ±2-3 cm |
| det conf / x, y | 0.01 / 2 cm | detector score; position noise 2-6 cm |
| joints q / qd / tau | 1 mrad / 0.005 rad/s / 0.1 N m | 1 mrad ≈ 1 mm at the tool; sensor noise |
| tcp p / r | 1 mm / 0.005 rad | |
| ft f / t | 0.2 N / 0.005 N m | sensor noise 0.15 N / 0.004 N m |
| grip pos / force | 1 mm / 0.5 N | |
| fall acc / impact_g / conf | 0.02 g / 0.05 g / 0.01 | accelerometer noise 0.03-0.05 g |
| vitals skin_c | 0.1 °C | sensor resolution |
| iot temp_c / rh / power_w / kwh | 0.1 °C / 1 % / 1 W / 1 Wh | device accuracy |
| intent conf | 0.01 | recognizer score |

With tolerances, sembench offers every baseline the same allowance (`quantize`).
`tools/make_protocol.py --contract FILE` adds the quantized baseline sources next to
the plain ones.

## How it is evaluated

- **Messages: sembench structured track, unchanged.** One record is one message, one
  group is one episode. All of a group's records stay together in a split, in send
  order.
- **Activities: `tools/iort_activity.py`.** For each profile and channel it reports:
  - message success;
  - the share of episodes whose coordination messages all arrived;
  - the share of episodes whose every message arrived;
  - success per agent kind.

  This is a development view. sembench has no activity-level claim, and its `mixed`
  track measures neither cross-agent correlation nor queue contention.
- **Not measured:** task completion time (by design), queueing between concurrent
  agents on a shared medium, and retransmission.

## Status (2026-11-30)

- 300 episodes (seed 7) give 68,117 messages, generated in 1.5 min on 4 cores. The
  sembench split works on the output.
- **Exact contract.** On 3000 development messages, source coding alone averages:
  - semcom (full prior): 179 bits per message;
  - CBOR + zstd, 16 KB dictionary: 630;
  - CBOR + zstd, 4 KB dictionary: 738;
  - plain CBOR: 1206.

  Semcom is smaller for every message type and every agent.
- **Telemetry contract.** Semcom averages 143 bits per message against 509 for the best
  quantized baseline.
- **Shared state.** Semcom's learned state is 397-574 KB, against 16 KB for the
  dictionary. Short sessions therefore need the smaller-prior profiles. This is the same
  trade-off as on the other datasets.

### Development probe over noisy channels (2026-11-30)

**Setup.**
- Data: 1500 development messages, the first 7 episodes of the seed-7 sample; telemetry
  contract.
- Profiles: 4 semcom (full prior) and 5 quantized CBOR + zstd baselines, one per family.
- Channels: 6. The protocol is `probe-2026-11-30/probe-telemetry.json`.
- Run locally with `tools/devrun.py`, 0 failures. The rows are archived in
  `runs/iort-probe/probe-run-rows.tgz` (gitignored). The activity table is
  `probe-2026-11-30/activity.txt`.

This is a pipeline check on 7 episodes, not a claim. Profiles were not selected by
calibration, and repetition and QAM baselines were not included.

**Results.**
- Silent errors: 0 in 90,000 trials.
- Clean, AWGN 0 dB and Wi-Fi 10 dB: semcom r0.5 delivers 100% at 349 / 349 / 675 channel
  uses per message (state excluded). Every 100% baseline needs 1591-3479.
- Cellular 5 dB: semcom r0.1 delivers 99.7% of messages and all coordination messages in
  7/7 episodes, at 2133 uses. The best baseline reaches 76.9% at 2872 uses.
- 10% packet loss: semcom spread over 4 blocks (b4) delivers 99.9% (all coordination
  messages in 7/7 episodes) at 698 uses. Every single-block profile, semcom or baseline,
  stays at 72-91%.
- IoT 0 dB: semcom r0.1 delivers 79.3% at 1822 uses. The best baseline reaches 42.0% at
  2492. Neither gets a whole activity through.
- State: semcom's learned state is 4.3 Mbit against 98 kbit for the zstd dictionary. At
  session 1 this dominates the cost; it is amortized over long sessions.

## Next

1. A larger development run on the VMs, with all profiles and calibration selection.
2. Fix the population, contract and protocol for an official round: generator seed, a
   fresh split, custody as before.
3. Item 2a, protection granularity: vary rate, blocks and repetition per message type
   on these messages.
4. Item 2b, cross-agent redundancy: the same fact seen by several agents (camera and
   PIR, wearable and camera).
