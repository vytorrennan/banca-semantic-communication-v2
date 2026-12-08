# IoRT round 1: settings fixed before generation (2026-11-30)

Everything below was decided and committed before a single message of this round was
generated. The generator code was commit `5f7d29d` (`iort/`, unchanged since `ad48cb1`); see the fix at the end.
Only the 300-episode sample with seed 7 (`DESIGN.md`) has been generated before, and its
seed is not reused.

## Data

| | |
|---|---|
| Command | `python -m iort.generate --episodes 3000 --seed 20261130 --output <eval>/data/iort-r1` |
| Group | one episode = one independently generated home running one activity |
| Split | `sembench split manifest.jsonl --output splits --seed 1130 --fractions 0.08,0.25,0.25,0.42 --one-per-group` |
| Expected groups | train 240, calibration 750, development 750, final 1260 |

**Why these fractions.** An episode has about 220 messages, and training keeps them all.
240 training episodes give about 53,000 training messages, 66 times the 804 records
GHCN trained on. That is more than enough to learn the schemas and value statistics.
More training episodes would only enlarge semcom's exported state (about 0.6 MB per
33,000 messages) and its training time, with nothing left to learn. The groups go where
statistical power is needed instead: calibration and development get 750 each, close to
GHCN's 804, and the final gets 1260, above the planned 1000.

**Why one message per group.** sembench's confidence intervals treat records as
independent. Messages of one episode are not: the same home, people, clock and activity.
With `--one-per-group`, calibration, development and final keep one message per episode,
chosen by a hash of its id and never by content. Each judged record then comes from an
independent home, as in the GHCN round. The activity-level measure (do all of an
episode's messages arrive?) needs whole episodes, so it is a separate development
measure. It runs on a separate set of episodes (seed 20261201) that never enters this
split.

## Two campaigns, one split

Both contracts, as decided by the author:

- **`semcom-official-iort-exact-1`**: every field exact.
- **`semcom-official-iort-telemetry-1`**: the per-sensor tolerances of `iort/contract.py`.
  The baselines are offered the same allowance (`quantize`) next to their plain sources.

Both use the same split. Both protocols are written before development, and both are
sealed before either final runs. The final records are therefore used once, by two
claims fixed in advance, with no choice made after seeing either result.

## Protocol

`tools/make_protocol.py --modality structured --quick --planned-final 1000 --contract <c> --channels <list>`

**Profiles.** Semcom keeps its full candidate grid (140 profiles), and the baselines
keep the full quick grid: 2 sources × 15 FEC codes × 5 transmissions, doubled with
quantized sources for telemetry. The grids are not trimmed, so no profile is dropped
after looking at IoRT results. Over the same 750 records, the exact campaign has 290
profiles and the telemetry campaign 440.

**Channels.** 18 of the 35 are kept: the links an IoRT home uses, plus the generic
references that span the noise range.

| Group | Channels | Why |
|---|---|---|
| Reference | clean, awgn-4, awgn-0, fading | Zero-noise check, two noise levels around the threshold, one fading channel |
| Packet loss | packet-loss, packet-loss-10 | Congested Wi-Fi and Zigbee meshes drop frames |
| Wi-Fi | wifi-20, wifi-15, wifi-10, wifi-5 | Robot, arm and hub on the home WLAN |
| Cellular | cellular-15, cellular-5, cellular-0, cellular-fast-10 | Wearable and robot fall back to 5G outside Wi-Fi coverage; fast = moving user |
| IoT | iot-10, iot-5, iot-0, iot-m5 | Zigbee / low-power sensors |

The channels left out are not IoRT links: bit-level BSC and burst, which the radio
links already cover, and the extra AWGN steps. iot-m10 is left out because no profile
on any earlier dataset reached 99% there.

**Cost.** The two campaigns need about 9.8 million trials, against 8.2 million for one
GHCN development run.

## Order

1. Generate, split, and record the hashes and counts in `SPLIT.md`.
2. Move `final.jsonl` and `manifest.jsonl` out of the repositories to
   `/home/developer/custody-hold/iort-r1/`, and send only `final.jsonl` to the custodian.
3. Protocols, then develop (sharded, `--fail-fast`), then calibrate, then seal with the
   custodian's copy.
4. Stop and report before any final.

## Generator fix before the data was produced (2026-11-30)

The first generation run (21:44 UTC, seed 20261130) stopped with an `IndexError` in
`Home.visible`. A camera line-of-sight check that reached the outer edge of the map
indexed one cell past the occupancy grid. The run writes its manifest only after every
episode has finished, so no record was written and nothing was read. Only the traceback
was seen.

The fix clips grid indices in `visible` and in the free-path check, as `raycast` already
did. Only points exactly on the map edge are affected. Before regenerating, the fixed
generator ran 3000 episodes of the old sample seed 7 (not this round's seed):
686,799 messages, 0 errors. The round is then generated with the same seed and settings
from the commit that contains this note.
