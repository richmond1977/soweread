"""Render the film: python render.py workprint|master"""
import subprocess
import sys
import time

import film
import timeline as T

mode = sys.argv[1] if len(sys.argv) > 1 else "workprint"
if mode == "master":
    w, h, ss, out = 1920, 1080, 4, "out/pig-marbling_1080p.mp4"
else:
    w, h, ss, out = 960, 540, 2, "out/pig-marbling_workprint.mp4"
film.configure(ss, out=w // 960)
n = int(round(T.DUR * T.FPS))
cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(T.FPS),
       "-i", "-", "-i", "out/score.wav", "-map", "0:v", "-map", "1:a",
       "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
       "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
       "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", out]
p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
t0 = time.time()
for i in range(n):
    img = film.render(i / T.FPS)
    if img.size != (w, h):
        from PIL import Image
        img = img.resize((w, h), Image.LANCZOS)
    p.stdin.write(img.tobytes())
    if i % 48 == 0:
        print(f"frame {i}/{n}  {time.time() - t0:.0f}s", flush=True)
p.stdin.close()
p.wait()
print("done", out, f"{time.time() - t0:.0f}s")
