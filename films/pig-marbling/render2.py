"""Render the long cut: python render2.py workprint|master"""
import subprocess
import sys
import time

import film2
import story as S

mode = sys.argv[1] if len(sys.argv) > 1 else "workprint"
if mode == "master":
    w, h, ss, out = 1920, 1080, 4, "out/pig-marbling-kawaii_1080p.mp4"
else:
    w, h, ss, out = 960, 540, 2, "out/pig-marbling-kawaii_workprint.mp4"
film2.configure(ss, out=w // 960)
n = int(round(S.DUR * S.FPS))
cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(S.FPS),
       "-i", "-", "-i", "out/score2.wav", "-map", "0:v", "-map", "1:a",
       "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
       "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
       "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", out]
p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
t0 = time.time()
for i in range(n):
    p.stdin.write(film2.render(i / S.FPS).tobytes())
    if i % 240 == 0:
        print(f"frame {i}/{n}  {time.time() - t0:.0f}s", flush=True)
p.stdin.close()
p.wait()
print("done", out, f"{time.time() - t0:.0f}s")
