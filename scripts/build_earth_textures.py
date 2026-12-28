"""lib/earth_day_4k.jpg and lib/earth_night_4k.jpg from NASA GIBS pictures (4096x2048, equirectangular).
usage: build_earth_textures.py <folder with relief.png, day.png, night.png> <lib folder>
relief = BlueMarble_ShadedRelief_Bathymetry, day = BlueMarble_NextGeneration, night = VIIRS_Black_Marble (2016).
Also writes the half-size *_2k.jpg copies that phones load (of bluemarble_4k.jpg in the lib folder too).
night file: red = city lights, green = water (for the sun's glint)."""
import sys, numpy as np
from PIL import Image, ImageFilter
src, out = sys.argv[1:3]
im = lambda n: np.asarray(Image.open(f'{src}/{n}.png').convert('RGB')).astype(np.float32)
Image.open(src + '/relief.png').convert('RGB').save(out + '/earth_day_4k.jpg', quality=82, optimize=True, progressive=True)
n = im('night'); r, g, b = n[..., 0], n[..., 1], n[..., 2]
warm = np.clip((r + g) / 2 - b * .62 - 6, 0, None)               # the moonlit land is blue, the lights are yellow-white
lum = np.maximum(warm * 2.2, np.where(r > 110, r, 0)); lights = np.clip(lum, 0, 255)
ice = (r > 25) & (b > r * 1.25) & (r < 110); lights[ice & (warm < 4)] = 0
d = im('day'); water = ((d.sum(2) < 60) & (d[..., 2] >= d[..., 0])).astype(np.uint8) * 255
water = np.asarray(Image.fromarray(water).filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(1)))
o = np.stack([lights.astype(np.uint8), water, np.zeros_like(water)], 2)
Image.fromarray(o).save(out + '/earth_night_4k.jpg', quality=80, subsampling=0, optimize=True, progressive=True)
for n, k in (('earth_day', {}), ('earth_night', {'subsampling': 0}), ('bluemarble', {})):
    Image.open(f'{out}/{n}_4k.jpg').convert('RGB').resize((2048, 1024), Image.LANCZOS).save(f'{out}/{n}_2k.jpg', quality=80, optimize=True, progressive=True, **k)
