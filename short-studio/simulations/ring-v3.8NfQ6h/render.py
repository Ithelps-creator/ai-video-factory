import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
from pathlib import Path
import subprocess
import wave
import math

OUT = Path(__file__).parent
W, H, FPS, DURATION = 720, 1280, 30, 24
SCALE = W/540
CX, CY = 270, 480
INNER, OUTER = 125, 465
RINGS, SECTORS = 40, 50
SR = 48000
rng = np.random.default_rng(42)

y, x = np.mgrid[0:H, 0:W]
y, x = y/SCALE, x/SCALE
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
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf", int(44*SCALE)
    )
except OSError:
    font = ImageFont.load_default()

texture = (
    .42+.58*(.5+.5*np.cos(r*3.8))**3
)
texture *= .85+.15*np.sin(r*.23+a*7)**2
depth = np.clip(1-(r/650)**2, .2, 1)
history = [[], []]
positions = np.array([[280.,0.],[-220.,-170.]])
velocities = np.array([[.96,.28],[.88,.48]])
velocities *= 650/np.linalg.norm(
    velocities,axis=1
)[:,None]

def physics_step():
    positions[:] += velocities/240

    for k in range(2):
        d = np.linalg.norm(positions[k])
        n = positions[k]/d

        if d>455 or d<135:
            positions[k] = n*(455 if d>455 else 135)
            q = np.dot(velocities[k],n)

            if (d>455 and q>0) or (d<135 and q<0):
                velocities[k] -= 2*q*n

    delta = positions[0]-positions[1]
    d = np.linalg.norm(delta)

    if 0<d<20:
        n = delta/d
        positions[0] += n*(20-d)/2
        positions[1] -= n*(20-d)/2

        q = np.dot(velocities[0]-velocities[1],n)
        if q<0:
            velocities[0] -= q*n
            velocities[1] += q*n

    return positions.copy()

sparks = []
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

    samples = [physics_step() for _ in range(8)]

    for j in range(2):
        distance = np.full(rr.shape, np.inf)

        for sub,sample in enumerate(samples):
            bx,by = sample[j]
            radius = np.hypot(bx,by)
            angle = np.arctan2(by,bx)
            local = angle-(t+sub/240)*.42

            d = np.sqrt(np.maximum(0,
                rr**2+radius**2
                -2*rr*radius*np.cos(aa-local)
            ))
            distance = np.minimum(distance,d)

        hit = alive & (distance < 50)
        destroyed += int(hit.sum())
        for ir, ia in np.argwhere(hit):
            ang = aa[ir, ia]+rotation
            sx = CX+rr[ir, ia]*np.cos(ang)
            sy = CY+rr[ir, ia]*np.sin(ang)
            direction = ang + math.sin(ir*31+ia*17)*1.4
            speed = 45+abs(math.sin(ir*13+ia*7))*110
            sparks.append((t, sx, sy,
                speed*math.cos(direction),
                speed*math.sin(direction), j))
        alive[hit] = False

        px = CX+radius*np.cos(angle)
        py = CY+radius*np.sin(angle)
        points.append((px,py))

    si = (
        ((a-rotation)%(2*np.pi))
        /(2*np.pi)*SECTORS
    ).astype(int)

    visible = arena & alive[ri, si]

    lighting = (
        .30+.50*(.5+.5*np.cos(a-t*.7))**2
        +.20*(.5+.5*np.cos(2*a+t*.4))**8
    )
    intensity = visible*texture*lighting*depth

    rgb = np.zeros((H,W,3), dtype=np.float32)
    rgb[:,:,0] = intensity*255+edge*155
    rgb[:,:,1] = intensity*42+edge*48
    rgb[:,:,2] = intensity*116+edge*125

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

    effects = Image.new("RGB", (W,H))
    fx = ImageDraw.Draw(effects)

    def xy(p):
        return tuple(int(v*SCALE) for v in p)

    for j, point in enumerate(points):
        history[j].append(point)
        history[j] = history[j][-10:]
        color = (255,95,180) if j==0 else (100,135,255)
        n = len(history[j])
        for k in range(1,n):
            strength = (k/n)**2
            fx.line(
                [xy(history[j][k-1]), xy(history[j][k])],
                fill=tuple(int(c*strength) for c in color),
                width=max(1,int(3*SCALE*strength))
            )

    sparks = [s for s in sparks if t-s[0]<.45]
    for born,sx,sy,vx,vy,j in sparks:
        age = t-born
        px,py = xy((sx+vx*age,sy+vy*age))
        fade = max(0,1-age/.45)
        color = (255,170,210) if j==0 else (160,180,255)
        radius = max(1,int(2*SCALE*fade))
        fx.ellipse(
            (px-radius,py-radius,px+radius,py+radius),
            fill=tuple(int(c*fade) for c in color)
        )

    image = ImageChops.add(image, effects)
    bloom = image.filter(ImageFilter.GaussianBlur(5*SCALE))
    bloom = bloom.point(lambda v: int(v*.38))
    image = ImageChops.add(image,bloom)

    draw = ImageDraw.Draw(image)
    draw.ellipse(
        tuple(v*SCALE for v in (CX-INNER+5,CY-INNER+5,CX+INNER-5,CY+INNER-5)),
        fill=(12,2,9)
    )

    remaining = int(alive.sum())
    draw.text(
        (CX*SCALE,CY*SCALE),str(remaining),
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
