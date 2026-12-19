import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import subprocess
import wave
import math

OUT = Path(__file__).parent
W, H, FPS, DURATION = 540, 960, 30, 12
CX, CY = W/2, H/2
INNER, OUTER = 125, 465
RINGS, SECTORS = 40, 50
SR = 48000
rng = np.random.default_rng(42)

y, x = np.mgrid[0:H, 0:W]
r = np.hypot(x-CX, y-CY)
a = np.arctan2(y-CY, x-CX)

ri = np.clip(
    ((r-INNER)/(OUTER-INNER)*RINGS).astype(int),
    0, RINGS-1
)

arena = (r >= INNER) & (r <= OUTER)
alive = np.ones((RINGS, SECTORS), dtype=bool)

rr = INNER + (np.arange(RINGS)+.5)*(OUTER-INNER)/RINGS
aa = (np.arange(SECTORS)+.5)*2*np.pi/SECTORS
rr, aa = np.meshgrid(rr, aa, indexing="ij")

audio = np.zeros(SR*DURATION, dtype=np.float32)

try:
    font = ImageFont.truetype(
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf", 44
    )
except OSError:
    font = ImageFont.load_default()

texture = .7 + .3*np.sin(r*5.4)**2
edge = np.exp(-((r-INNER)/13)**2)
noise = rng.uniform(.90, 1.10, (H,W))

p = subprocess.Popen([
    "ffmpeg", "-y", "-v", "error",
    "-f", "rawvideo", "-pix_fmt", "rgb24",
    "-s", f"{W}x{H}", "-r", str(FPS),
    "-i", "-", "-an", "-c:v", "libx264",
    "-threads", "2", "-preset", "veryfast",
    "-pix_fmt", "yuv420p",
    str(OUT/"visual.mp4")
], stdin=subprocess.PIPE)

for frame in range(FPS*DURATION):
    t = frame/FPS
    rotation = t*.42
    points = []
    destroyed = 0

    for j in range(2):
        angle = t*(1.65+j*.29)+j*np.pi
        radius = 280+145*np.sin(t*1.15+j*2)
        local = angle-rotation

        distance = np.sqrt(
            rr**2+radius**2
            -2*rr*radius*np.cos(aa-local)
        )

        hit = alive & (distance < 39)
        destroyed += int(hit.sum())
        alive[hit] = False

        px = CX+radius*np.cos(angle)
        py = CY+radius*np.sin(angle)
        points.append((px,py))

    si = (
        ((a-rotation)%(2*np.pi))
        /(2*np.pi)*SECTORS
    ).astype(int)

    visible = arena & alive[ri, si]

    lighting = .62+.38*np.cos(a-t*.7)**2
    intensity = visible*texture*lighting*noise

    rgb = np.zeros((H,W,3), dtype=np.float32)
    rgb[:,:,0] = intensity*235+edge*115
    rgb[:,:,1] = intensity*27+edge*55
    rgb[:,:,2] = intensity*87+edge*95

    for j,(px,py) in enumerate(points):
        d = np.hypot(x-px,y-py)
        glow = np.exp(-(d/13)**2)
        core = np.exp(-(d/3)**2)
        color = (255,130,210) if j==0 else (130,155,255)

        for c in range(3):
            rgb[:,:,c] += glow*color[c]*.65+core*255

    image = Image.fromarray(
        np.clip(rgb,0,255).astype(np.uint8)
    )

    draw = ImageDraw.Draw(image)
    draw.ellipse(
        (CX-INNER+5,CY-INNER+5,
         CX+INNER-5,CY+INNER-5),
        fill=(12,2,9)
    )

    remaining = int(alive.sum())
    draw.text(
        (CX,CY),str(remaining),
        font=font,fill="white",anchor="mm"
    )

    if destroyed:
        length = int(SR*.09)
        tt = np.arange(length)/SR
        freq = 500+rng.uniform(0,400)

        sound = (
            np.sin(2*np.pi*freq*tt)
            +.25*np.sin(2*np.pi*freq*2.1*tt)
        )*np.exp(-tt*65)*.11

        start = int(t*SR)
        end = min(len(audio),start+length)
        audio[start:end] += sound[:end-start]

    p.stdin.write(image.tobytes())

    if frame%FPS==0:
        print(
            f"{t:.0f}s | {remaining} elements remaining",
            flush=True
        )

p.stdin.close()
if p.wait():
    raise RuntimeError("Video encoding failed")

peak = max(.001,float(np.max(np.abs(audio))))
audio *= min(1,.8/peak)

with wave.open(str(OUT/"sound.wav"),"wb") as f:
    f.setnchannels(1)
    f.setsampwidth(2)
    f.setframerate(SR)
    f.writeframes((audio*32767).astype("<i2").tobytes())

subprocess.run([
    "ffmpeg","-y","-v","error",
    "-i",str(OUT/"visual.mp4"),
    "-i",str(OUT/"sound.wav"),
    "-c:v","copy","-c:a","aac","-b:a","192k",
    "-movflags","+faststart",
    str(OUT/"preview.mp4")
],check=True)

print("PREVIEW:",OUT/"preview.mp4")
