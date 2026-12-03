"""Contact sheet of the long cut. python stills2.py [t ...]  (default: two frames per line)"""
import sys
import time

from PIL import Image, ImageDraw

import film2
import story as S

if len(sys.argv) > 1:
    times = [float(a) for a in sys.argv[1:]]
else:
    times = [1.6]
    for vid in S.LINE:
        times += [S.at(vid, 0.3), S.at(vid, 0.9)]
    times += [S.DUR - 1.0]
film2.configure(2)
t0 = time.time()
imgs = [film2.render(t) for t in times]
print(f"{(time.time() - t0) / len(times):.2f}s per frame")
cols = 4 if len(imgs) > 9 else 3
tw, th = 480, 270
sheet = Image.new("RGB", (cols * tw, ((len(imgs) + cols - 1) // cols) * (th + 20)), (20, 20, 20))
d = ImageDraw.Draw(sheet)
for i, (t, im) in enumerate(zip(times, imgs)):
    x, y = (i % cols) * tw, (i // cols) * (th + 20)
    sheet.paste(im.resize((tw, th)), (x, y + 20))
    d.text((x + 6, y + 4), f"t={t:.2f}", fill=(255, 255, 255))
sheet.save("out/sheet2.png")
