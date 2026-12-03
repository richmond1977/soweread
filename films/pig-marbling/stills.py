"""Render stills at given times into one contact sheet: python stills.py 0 1.5 4 ..."""
import sys
import time

from PIL import Image, ImageDraw

import film

times = [float(a) for a in sys.argv[1:]] or [0, 2, 4.2, 6.8, 8.7, 9.9, 10.3, 11.2, 12.8, 14.2, 14.9, 17.0]
film.configure(2)
t0 = time.time()
imgs = [film.render(t) for t in times]
print(f"{(time.time() - t0) / len(times):.2f}s per frame")
cols = 3
tw, th = 480, 270
sheet = Image.new("RGB", (cols * tw, ((len(imgs) + cols - 1) // cols) * (th + 22)), (20, 20, 20))
d = ImageDraw.Draw(sheet)
for i, (t, im) in enumerate(zip(times, imgs)):
    x, y = (i % cols) * tw, (i // cols) * (th + 22)
    sheet.paste(im.resize((tw, th)), (x, y + 22))
    d.text((x + 6, y + 4), f"t={t:.2f}", fill=(255, 255, 255))
sheet.save("out/sheet.png")
