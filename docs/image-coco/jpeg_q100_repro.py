import io, json, sys
import numpy as np
from PIL import Image
bad = []
for l in open("data/coco-half/splits/development.jsonl"):
    r = json.loads(l); img = np.asarray(Image.open(r["path"]).convert("RGB"))
    try:
        Image.fromarray(img).save(io.BytesIO(), format="JPEG", quality=100, optimize=True, subsampling=0)
    except Exception as e:
        bad.append((r["id"], img.shape, repr(e)[:80]))
print(len(bad), bad[:5])
