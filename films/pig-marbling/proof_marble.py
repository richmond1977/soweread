"""Step 2 proof: scan and slab side by side, plus the halfway blend."""
import numpy as np
from PIL import Image

import marble

W, H = 420, 300
scan = marble.scan_gray(W, H)
slab = marble.slab_rgb(W, H)
# ultrasound tint
scan_rgb = np.stack([scan * 0.92, scan * 0.97, scan], -1)
mid = 0.5 * np.stack([scan] * 3, -1) + 0.5 * slab
row = np.concatenate([scan_rgb, np.ones((H, 20, 3)) * 0.2, mid, np.ones((H, 20, 3)) * 0.2, slab], 1)
marble.to_image(row).save("out/proof_marble.png")
