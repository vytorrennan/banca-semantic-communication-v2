# Image split (COCO val2017 at half scale), fixed 2026-11-13 before any run

Data: `sembench fetch coco --limit 5000 --scale 0.5 --output data/coco-half` (evaluator `532007a`).
Each photograph is shrunk by 0.5 with its aspect ratio kept and stored as lossless PNG. One image per group.

Split, fixed before anything ran on this data:

    sembench split data/coco-half/manifest.jsonl --output data/coco-half/splits \
      --used-groups docs/image-coco/used_groups.txt --one-per-group \
      --fractions 0.70,0.06,0.04,0.20 --seed 6151

Train 3500 / calibration 301 / development 199 / final 1000 images (rounding by the evaluator); `claims.planned_final_groups` = 1000.
`used_groups.txt` lists the 1500 images in the earlier `coco` and `coco-320` manifests (all used in earlier
image development at 320x240). They never enter the final; they may appear in the other splits.
The evaluator's sample-size check needs 652 zero-failure groups for 35 comparisons at 99%.

Result (`split_audit.json`): final sha256 `e333cd5065b837cfc17c9a599b42fc1f0fab453b44e256e3e3b834ea2bf17da7`
(1,090,668 bytes, 1000 lines, none of them in `used_groups.txt`); used-groups file sha256 `9a9de335…5facfb`.
Each final line records its image's own sha256, so the manifest pins the exact pixels.
