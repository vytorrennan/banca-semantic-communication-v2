# Notes for the baseline reviewer: audio competitors

**Why FLAC was added (2026-11-10, after development, before calibration and before the final set was used).**
In the first development run of the v0.02 protocol, every competitor used Opus 64 kbps and reached only
88.8% delivery on the clean channel, below the 99% target, because Opus misses the 20 dB SNR contract on
about 1 clip in 9. The old audio run (mini Speech Commands) had the same limit: 89.5% on the clean channel.

Measured on the 394 non-final development and calibration clips (waveform SNR as the evaluator computes it):

| Competitor source | Clips meeting 20 dB | Mean size |
|---|---:|---:|
| Opus 64 kbps | 90.1% | 8.5 KB |
| Opus 96 kbps | 91.1% | 13.2 KB |
| Opus 128 kbps | 91.1% | 17.5 KB |
| Opus 192 kbps | 91.1% | 25.1 KB |
| FLAC (lossless) | 100% | 14.8 KB |

The protocol now offers Opus 64 kbps and FLAC, each across the same FEC (RS, 5G LDPC, convolutional) and
modulation grid. Semcom, the 8 words, the contract and the channels are unchanged.

**Question for the reviewer:** FLAC is lossless, so it is larger than the contract requires. Is a lossy
waveform codec tuned to just meet 20 dB SNR also needed for a fair comparison? The evaluator
currently offers no such codec. Opus is a perceptual codec, and raising its bitrate does not get it past
91% on this waveform measure.
