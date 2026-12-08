# GHCN-Daily notes

- `matched_frames.csv` / `matched_frames.json`: semcom's 420 size-matched selections on the GHCN calibration
  (`results/ghcnd-cal/selection.json`), each with its calibration size margin (uses and %) and the number of
  calibration and development records that needed an extra frame. They were made for the size-guard diagnosis
  of the final failure (`FINAL.md`). Extra frames are counted only for `cost_type` `whole-frame`, where every
  cost is a multiple of `frame_uses`; `variable` rows give the distinct, minimum and maximum uses instead.
  Sources: the merged calibration and development observations in `runs/official-archive/round6/` (hashes
  checked against their provenance).
