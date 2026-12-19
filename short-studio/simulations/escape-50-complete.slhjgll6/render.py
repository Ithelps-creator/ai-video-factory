import math
import json
import random
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

OUT = Path(__file__).parent
W, H = 720, 1280
FPS, HZ = 60, 600
S = W / 440
N = 50
BR = 3.6
HALF = 1.1
GAP = .65

rings = [
    (47+i*12.6, 2.2+i*.205, (.57+(i%3)*.045)*1.3)
    for i in range(N)
]

x, y = 9., -13.
vx, vy = 604., 372.
first = 0
trail = []
sparks = []
events = []
done = None
rng = random.Random(42)

def wrap(a):
    return math.atan2(math.sin(a), math.cos(a))

def collide(qx, qy, wx, wy, t):
    global x, y, vx, vy

    dx, dy = x-qx, y-qy
    d = math.hypot(dx, dy)
    limit = BR + HALF

    if 1e-7 < d < limit:
        nx, ny = dx/d, dy/d
        x += nx*(limit-d)
        y += ny*(limit-d)

        dot = (vx-wx)*nx + (vy-wy)*ny

        if dot < 0:
            vx -= 2*dot*nx
            vy -= 2*dot*ny

            events.append({
                "time": t,
                "type": "collision",
                "wall": first+1,
                "position": [x,y],
                "velocity": [vx,vy]
            })

def burst(count, finale=False):
    for _ in range(count):
        a = rng.random()*math.tau
        speed = rng.uniform(
            30 if finale else 20,
            140 if finale else 85
        )
        life = rng.uniform(
            .8 if finale else .4,
            2.2 if finale else .9
        )
        sparks.append([
            x,y,
            math.cos(a)*speed,
            math.sin(a)*speed,
            life,life
        ])

def step(t):
    global x, y, first, done

    x += vx/HZ
    y += vy/HZ

    if first < N:
        r, a0, w = rings[first]
        a = a0 + w*t
        theta = math.atan2(y,x)

        if abs(wrap(theta-a)) >= GAP:
            collide(
                r*math.cos(theta),
                r*math.sin(theta),
                0,0,t
            )

        for side in [-1,1]:
            p = a+side*GAP
            qx = r*math.cos(p)
            qy = r*math.sin(p)

            collide(qx,qy,-w*qy,w*qx,t)

        if (
            math.hypot(x,y) > r+BR+HALF
            and x*vx+y*vy > 0
            and abs(wrap(math.atan2(y,x)-a)) < GAP
        ):
            first += 1

            events.append({
                "time": t,
                "type": "escape",
                "wall": first,
                "remaining": N-first,
                "position": [x,y],
                "velocity": [vx,vy]
            })

            burst(36)
            print(
                f"{t:.3f}s | {N-first} walls remaining",
                flush=True
            )

            if first == N:
                done = t
                burst(160, True)

    for p in sparks:
        p[0] += p[2]/HZ
        p[1] += p[3]/HZ
        p[4] -= 1/HZ

    sparks[:] = [p for p in sparks if p[4]>0]

import sys

if "--simulate-only" in sys.argv:
    for i in range(HZ*90):
        step((i+1)/HZ)
        if done is not None:
            break

    print("PHYSICS TEST")
    print("Walls escaped:",first,"/",N)
    print("Duration:",round((i+1)/HZ,3))
    print("Final speed:",round(math.hypot(vx,vy),2))
    assert first == N, "Physics test incomplete"
    sys.exit(0)

def point(px,py):
    return W/2+px*S,H/2+py*S

def bounds(px,py,r):
    a,b = point(px,py)
    r *= S
    return (a-r,b-r,a+r,b+r)

try:
    font = ImageFont.truetype(
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        int(29*S)
    )
except OSError:
    font = ImageFont.load_default()

# Background equivalent to the approved chat animation.
background = Image.new("RGB",(W,H),(5,4,10))
bg = ImageDraw.Draw(background)

for r in range(290,0,-1):
    f = max(0,1-r/290)
    bg.ellipse(
        bounds(0,0,r),
        fill=(
            int(5+31*f),
            int(4+9*f),
            int(10+26*f)
        )
    )

def render(t):
    layer = Image.new("RGB",(W,H))
    draw = ImageDraw.Draw(layer)

    for i in range(first,N):
        r,a0,w = rings[i]
        a = a0+w*t

        color = (
            (255,208,234) if i==first
            else (235,45+i*3,130+i*5)
        )

        draw.arc(
            bounds(0,0,r),
            math.degrees(a+GAP)%360,
            math.degrees(a+GAP)%360
            +math.degrees(math.tau-2*GAP),
            fill=color,
            width=max(1,int(
                S*(2.2 if i==first else 1.7)
            ))
        )

    for i in range(1,len(trail)):
        alpha = i/len(trail)
        draw.line(
            [point(*trail[i-1]),point(*trail[i])],
            fill=(
                int(255*alpha),
                int(225*alpha),
                int(155*alpha)
            ),
            width=max(1,int(alpha*2*S))
        )

    for px,py,_,_,life,total in sparks:
        f = max(0,life/total)
        draw.ellipse(
            bounds(px,py,1.3),
            fill=(int(255*f),int(143*f),int(219*f))
        )

    if done is None or t-done<1.3:
        draw.ellipse(
            bounds(x,y,BR),
            fill=(255,241,162)
        )

    glow = layer.filter(
        ImageFilter.GaussianBlur(5*S)
    )

    image = ImageChops.add(background,glow)
    image = ImageChops.add(image,layer)

    ImageDraw.Draw(image).text(
        (W/2,H/2),
        str(N-first),
        font=font,
        fill="white",
        anchor="mm"
    )

    return image

output = OUT/"complete-50.mp4"

p = subprocess.Popen([
    "ffmpeg","-n","-v","error",
    "-f","rawvideo","-pix_fmt","rgb24",
    "-s",f"{W}x{H}","-r",str(FPS),
    "-i","-","-an",
    "-c:v","libx264",
    "-threads","2",
    "-preset","veryfast",
    "-crf","18",
    "-pix_fmt","yuv420p",
    "-movflags","+faststart",
    str(output)
],stdin=subprocess.PIPE)

try:
    for frame in range(FPS*65):
        t = (frame+1)/FPS

        for sub in range(HZ//FPS):
            step(
                (frame*(HZ//FPS)+sub+1)/HZ
            )

        active_radius = rings[min(first,N-1)][0]
        target_scale = min(
            W/440,
            W/(2*(active_radius+30))
        )
        S += (target_scale-S)*.08

        trail.append((x,y))
        trail[:] = trail[-20:]

        p.stdin.write(render(t).tobytes())

        if done is not None and t-done>=2.5:
            break

    p.stdin.close()

    if p.wait():
        raise RuntimeError("Encoding failed")

finally:
    if p.poll() is None:
        p.kill()
        p.wait()

(OUT/"events.json").write_text(
    json.dumps(events,indent=2)
)

assert first == N, "Render incomplete"

print("Preview rendering complete.")
print("VIDEO:",output)
print("EVENTS:",OUT/"events.json")
