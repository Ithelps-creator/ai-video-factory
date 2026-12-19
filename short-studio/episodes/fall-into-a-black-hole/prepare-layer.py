"""Trace the AI-generated suit for an independently moving foreground layer."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import numpy as np
root = Path(__file__).resolve().parent
image = Image.open(root/"astronaut-source.webp").convert("RGBA")
outline = [(188,180),(195,150),(209,135),(231,129),(253,134),(270,144),(280,161),
           (283,191),(296,205),(317,218),(330,243),(345,282),(353,318),(355,348),
           (356,365),(347,376),(332,372),(326,355),(310,325),(303,306),(297,327),
           (303,359),(300,387),(284,434),(260,457),(248,429),(237,399),(222,428),
           (216,463),(189,463),(183,446),(180,404),(183,372),(173,350),(167,365),
           (163,387),(152,403),(136,402),(128,383),(128,358),(124,343),(131,309),
           (134,276),(145,243),(155,227),(177,212)]
matte = Image.new("L", image.size)
ImageDraw.Draw(matte).polygon(outline,fill=255)
matte = np.asarray(matte.filter(ImageFilter.GaussianBlur(1.4)), dtype=np.float32)
rows = np.arange(image.height)
fade = np.clip((466-rows)/54,0,1)
image.putalpha(Image.fromarray((matte*fade[:,None]).astype(np.uint8)))
image.crop((116,120,362,470)).save(root.parents[2]/"remotion-project/public/fall-into-a-black-hole/astronaut.png")
