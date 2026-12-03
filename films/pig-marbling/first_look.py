from canvas import Canvas
from kawaii import draw_xiaohua, sparkle, heart

cv = Canvas(960, 540, bg=(255, 244, 232))
cv.rect(0, 420, 960, 540, fill=(250, 222, 196))
draw_xiaohua(cv, 180, 310, s=0.9, mood="happy")
draw_xiaohua(cv, 480, 310, s=0.9, walk=0.25, stride=1, mood="wow", sweat=True)
draw_xiaohua(cv, 790, 310, s=0.9, mood="proud", rosette=True, blink=True)
sparkle(cv, 640, 150, 18)
heart(cv, 330, 150, 16)
cv.finish().save("out/first_look_kawaii.png")
