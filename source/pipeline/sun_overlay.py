"""Lay the 3D render's sun patches over an AI-finished image.
Usage: python pipeline/sun_overlay.py <guide.png> <finished_1920.jpg> <out.jpg> [strength]
The sun patches are read from the floor of the plain guide render (brightness relative to the shaded floor)
and multiplied onto the finished image with a warm tint, so shadow edges stay as hard as the 3D sun made them."""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

guide = Image.open(sys.argv[1]).convert('RGB'); fin = Image.open(sys.argv[2]).convert('RGB').resize(guide.size)
strength = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
W, H = guide.size
g = np.asarray(guide).astype(float).mean(2)
fl = Image.new('L', (W, H), 0)
ImageDraw.Draw(fl).polygon([(0, 1005), (435, 874), (1505, 874), (1920, 990), (1920, 1080), (0, 1080)], fill=255)
floor = np.asarray(fl) > 0
base = np.percentile(g[floor], 35)
gain = np.clip(g / base, 1.0, 2.4) - 1.0
gain[~floor] = 0
gain[gain < 0.25] = 0                                    # keep only real sun, not tile shade variation
gain = np.asarray(Image.fromarray((gain / 1.4 * 255).clip(0, 255).astype('uint8')).filter(ImageFilter.GaussianBlur(0.8))).astype(float) / 255 * 1.4
f = np.asarray(fin).astype(float)
tint = np.array([1.0, 0.93, 0.80])
sun = (gain / 1.4).clip(0, 1)[..., None]                 # 0 = shade, 1 = full sun
lit = f * (1 + 0.30 * strength * tint)                    # modest lift in the sun
shade = f * (1 - 0.10 * strength)                         # slight dip in the shade, floor only
out = np.where(floor[..., None], shade * (1 - sun) + lit * sun, f)
knee = 205.0                                              # soft shoulder: highlights roll off, never clip
hi = out > knee
out[hi] = knee + (255 - knee) * (1 - np.exp(-(out[hi] - knee) / (255 - knee)))
Image.fromarray(out.astype('uint8')).save(sys.argv[3], quality=92)
print('sun share of floor', round(float((gain[floor] > 0).mean()), 3))
