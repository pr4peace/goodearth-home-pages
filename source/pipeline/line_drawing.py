"""A line drawing of a view, made from its plain render: the model's edges as ink on paper. No AI.
usage: line_drawing.py <plain render.png> <out.jpg>"""
import sys
import numpy as np
from PIL import Image, ImageFilter
im = Image.open(sys.argv[1]).convert('RGB'); g = np.asarray(im.convert('L').filter(ImageFilter.GaussianBlur(1.2))).astype(float)
gx = np.zeros_like(g); gy = np.zeros_like(g); gx[:, 1:-1] = g[:, 2:] - g[:, :-2]; gy[1:-1, :] = g[2:, :] - g[:-2, :]
e = np.hypot(gx, gy); e = np.clip((e - 5) / 22, 0, 1) ** 0.8                     # ink where the render has an edge
tone = (255 - g[..., None]) / 255 * 0.10                                         # a breath of the render's shading, so planes still read
paper = np.array([238, 240, 233.0]); ink = np.array([46, 44, 42.0])
o = paper * (1 - tone) ; o = o * (1 - e[..., None]) + ink * e[..., None]
Image.fromarray(o.clip(0, 255).astype('uint8')).save(sys.argv[2], quality=90)
