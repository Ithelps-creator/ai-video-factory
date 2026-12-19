import argparse
import math
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

parser = argparse.ArgumentParser()
parser.add_argument("--seed", type=int, default=42)
parser.add_argument("--fps", type=int, choices=[30,60], default=30)
parser.add_argument("--speed", type=float, default=480)
parser.add_argument("--rings", type=int, default=40)
parser.add_argument("--sectors", type=int, default=50)
parser.add_argument("--palette", choices=["pink","blue","gold","green"], default="pink")
args = parser.parse_args()

assert 300 <= args.speed <= 800
assert 10 <= args.rings <= 80
assert 20 <= args.sectors <= 100
assert args.rings * args.sectors <= 5000

OUT = Path(__file__).parent
FINAL = OUT / f"ring-{args.palette}-{args.seed}-{args.fps}fps.mp4"

if FINAL.exists():
    raise SystemExit("Output already exists. Choose another seed.")

W,H = 1080,1920
FPS,DURATION = args.fps,60
ACTIVE = 55
SCALE = W/540
CX,CY = 270,480
INNER,OUTER = 125,465
RINGS,SECTORS = args.rings,args.sectors
TOTAL = RINGS*SECTORS
SR = 48000
HZ = 240

palettes = {
    "pink": ((255,42,116),(255,100,190),(115,145,255)),
    "blue": ((35,125,255),(95,220,255),(185,100,255)),
    "gold": ((255,148,26),(255,225,100),(255,95,60)),
    "green": ((30,215,130),(140,255,180),(75,180,255))
}

ringcolor,c1,c2 = palettes[args.palette]
colors = [c1,c2]
rng = np.random.default_rng(args.seed)

rr,aa = np.meshgrid(
    INNER+(np.arange(RINGS)+.5)*(OUTER-INNER)/RINGS,
    (np.arange(SECTORS)+.5)*2*np.pi/SECTORS,
    indexing="ij"
)

coords = np.stack(
    (rr*np.cos(aa),rr*np.sin(aa)),axis=-1
).reshape(-1,2)

alive = np.ones(TOTAL,dtype=bool)
hit_step = np.full(TOTAL,-1,dtype=np.int32)
hit_owner = np.zeros(TOTAL,dtype=np.int8)

pos = np.array([[280.,0.],[-220.,-170.]])
vel = np.array([[.96,.28],[.88,.48]])

if args.seed != 42:
    vel += rng.uniform(-.3,.3,vel.shape)

vel *= args.speed/np.linalg.norm(vel,axis=1)[:,None]
trajectory = [pos.copy()]

print("Planning collision sequence...",flush=True)

for step in range(1,HZ*90+1):
    t = step/HZ
    rotation = t*.42
    c,s = math.cos(rotation),math.sin(rotation)

    world = coords @ np.array([[c,s],[-s,c]])

    # Free bouncing first; bounded homing for the final cleanup.
    if t >= 38 and alive.any():
        remaining = world[alive]
        for j in range(2):
            delta = remaining-pos[j]
            target = delta[np.argmin(np.sum(delta**2,axis=1))]
            distance = np.linalg.norm(target)

            if distance > 1e-8:
                desired = target/distance*args.speed
                change = desired-vel[j]
                vel[j] += change*min(
                    1,(4200/HZ)/max(1e-9,np.linalg.norm(change))
                )

    pos += vel/HZ

    for j in range(2):
        distance = np.linalg.norm(pos[j])
        normal = pos[j]/max(distance,1e-8)

        if distance>455 or distance<135:
            pos[j] = normal*(455 if distance>455 else 135)
            q = np.dot(vel[j],normal)

            if (distance>455 and q>0) or (distance<135 and q<0):
                vel[j] -= 2*q*normal

    delta = pos[0]-pos[1]
    distance = np.linalg.norm(delta)

    if 0<distance<20:
        normal = delta/distance
        pos[0] += normal*(20-distance)/2
        pos[1] -= normal*(20-distance)/2
        q = np.dot(vel[0]-vel[1],normal)

        if q<0:
            vel[0] -= q*normal
            vel[1] += q*normal

    for j in range(2):
        hit = alive & (np.sum((world-pos[j])**2,axis=1)<40**2)
        hit_step[hit] = step
        hit_owner[hit] = j
        alive[hit] = False

    trajectory.append(pos.copy())

    if not alive.any():
        break

assert not alive.any(), "Simulation did not clear all elements."
assert np.all(hit_step>0)

trajectory = np.array(trajectory)
last_step = len(trajectory)-1

print(f"PASS: All {TOTAL} elements removed by collision.",flush=True)
print(f"Physics duration: {last_step/HZ:.2f}s",flush=True)
print("Rendering full-resolution video...",flush=True)

y,x = np.mgrid[0:H,0:W].astype(np.float32)
y /= SCALE
x /= SCALE
r = np.hypot(x-CX,y-CY)
angle = np.arctan2(y-CY,x-CX)
del x,y

ri = np.clip(
    ((r-INNER)/(OUTER-INNER)*RINGS).astype(np.int32),
    0,RINGS-1
)
arena = (r>=INNER)&(r<=OUTER)

texture = .42+.58*(.5+.5*np.cos(r*3.8))**3
texture *= .85+.15*np.sin(r*.23+angle*7)**2
depth = np.clip(1-(r/650)**2,.2,1)
base = texture*depth

edge = np.exp(-((r-INNER)/9)**2)

try:
    font = ImageFont.truetype(
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",88
    )
except OSError:
    font = ImageFont.load_default()

audio = np.zeros((SR*DURATION,2),dtype=np.float32)
history = [[],[]]
sparks = []
previous = 0
exploded = False

def screen(px,py):
    return int((CX+px)*SCALE),int((CY+py)*SCALE)

def tone(t,freq,amp,duration,decay,pan=0):
    n = int(SR*duration)
    tt = np.arange(n)/SR

    sound = (
        np.sin(2*np.pi*freq*tt)
        +.25*np.sin(2*np.pi*freq*2.1*tt)
        +.08*np.sin(2*np.pi*freq*3.2*tt)
    )*np.exp(-tt*decay)*amp

    sound *= np.minimum(1,tt*500)

    start = int(t*SR)
    end = min(len(audio),start+n)
    sound = sound[:end-start]

    audio[start:end,0] += sound*math.sqrt((1-pan)/2)
    audio[start:end,1] += sound*math.sqrt((1+pan)/2)

with tempfile.TemporaryDirectory(dir=OUT) as temporary:
    tmp = Path(temporary)

    p = subprocess.Popen([
        "ffmpeg","-y","-v","error",
        "-f","rawvideo","-pix_fmt","rgb24",
        "-s",f"{W}x{H}","-r",str(FPS),
        "-i","-","-an","-c:v","libx264",
        "-threads","2","-preset","veryfast",
        "-crf","18","-pix_fmt","yuv420p",
        str(tmp/"visual.mp4")
    ],stdin=subprocess.PIPE)

    try:
        for frame in range(FPS*DURATION):
            t = frame/FPS

            step = min(last_step,int(t/ACTIVE*last_step))
            rotation = step/HZ*.42
            mask = (hit_step>step).reshape(RINGS,SECTORS)

            si = (
                ((angle-rotation)%(2*np.pi))
                /(2*np.pi)*SECTORS
            ).astype(np.int32)

            si = np.clip(si,0,SECTORS-1)
            visible = arena & mask[ri,si]

            light = (
                .30+.50*(.5+.5*np.cos(angle-t*.7))**2
                +.20*(.5+.5*np.cos(2*angle+t*.4))**8
            )

            intensity = visible*base*light
            edgefade = max(0,min(1,(59.5-t)/4.5))
            rgb = np.empty((H,W,3),dtype=np.uint8)

            for k in range(3):
                channel = intensity*ringcolor[k]+edge*ringcolor[k]*.6*edgefade
                rgb[:,:,k] = np.clip(channel,0,255).astype(np.uint8)

            image = Image.fromarray(rgb)
            effects = Image.new("RGB",(W,H))
            fx = ImageDraw.Draw(effects)

            removed = np.flatnonzero(
                (hit_step>previous)&(hit_step<=step)
            )

            for idx in removed:
                px,py = coords[idx]
                rot = hit_step[idx]/HZ*.42
                sx = px*math.cos(rot)-py*math.sin(rot)
                sy = px*math.sin(rot)+py*math.cos(rot)

                direction = rng.uniform(0,2*np.pi)
                speed = rng.uniform(50,170)

                sparks.append((
                    t,sx,sy,
                    speed*math.cos(direction),
                    speed*math.sin(direction),
                    colors[hit_owner[idx]],.65
                ))

            if len(removed):
                tone(
                    t,rng.uniform(500,950),
                    min(.17,.08+len(removed)*.004),
                    .12,45,rng.uniform(-.7,.7)
                )

            if step<last_step:
                for j,(px,py) in enumerate(trajectory[step]):
                    point = screen(px,py)
                    history[j].append(point)
                    history[j] = history[j][-int(FPS*.32):]
                    n = len(history[j])

                    for k in range(1,n):
                        fade = (k/n)**2
                        fx.line(
                            [history[j][k-1],history[j][k]],
                            fill=tuple(int(c*fade) for c in colors[j]),
                            width=max(1,int(8*fade))
                        )

                    xx,yy = point
                    fx.ellipse(
                        (xx-15,yy-15,xx+15,yy+15),
                        fill=colors[j]
                    )
                    fx.ellipse(
                        (xx-7,yy-7,xx+7,yy+7),
                        fill="white"
                    )

            if step==last_step and not exploded:
                exploded = True

                for j in range(650):
                    direction = rng.uniform(0,2*np.pi)
                    speed = rng.uniform(70,380)

                    sparks.append((
                        t,0,0,
                        math.cos(direction)*speed,
                        math.sin(direction)*speed,
                        colors[j%2],rng.uniform(1.3,3.8)
                    ))

                tone(t,75,.36,1.5,4)
                for k,freq in enumerate([523,659,784,1047,1568]):
                    tone(t+k*.045,freq,.13,1.6,3.5)

            sparks = [s for s in sparks if t-s[0]<s[6]]

            for born,px,py,vx,vy,color,life in sparks:
                age = t-born
                fade = (1-age/life)**1.5

                sx,sy = screen(
                    px+vx*age,
                    py+vy*age+18*age**2
                )

                size = max(1,int(5*fade))

                fx.ellipse(
                    (sx-size,sy-size,sx+size,sy+size),
                    fill=tuple(int(c*fade) for c in color)
                )

            image = ImageChops.add(image,effects)

            bloom = image.resize((W//3,H//3))
            bloom = bloom.filter(ImageFilter.GaussianBlur(4))
            bloom = bloom.point(lambda v:int(v*.42))
            image = ImageChops.add(image,bloom.resize((W,H)))

            draw = ImageDraw.Draw(image)

            remaining = int(mask.sum())
            fade = min(1,max(0,(60-t)/1.2))
            white = int(255*fade)

            draw.text(
                (W//2,H//2),f"{remaining:,}",
                font=font,fill=(white,white,white),anchor="mm"
            )

            p.stdin.write(image.tobytes())
            previous = step

            if frame%(FPS*5)==0:
                print(
                    f"{t:.0f}/60s | {remaining} remaining",
                    flush=True
                )

        p.stdin.close()

        if p.wait():
            raise RuntimeError("Video encoding failed.")

    finally:
        if p.poll() is None:
            p.kill()
            p.wait()

    peak = max(.001,float(np.max(np.abs(audio))))
    audio *= min(1,.85/peak)

    with wave.open(str(tmp/"sound.wav"),"wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes((audio*32767).astype("<i2").tobytes())

    subprocess.run([
        "ffmpeg","-y","-v","error",
        "-i",str(tmp/"visual.mp4"),
        "-i",str(tmp/"sound.wav"),
        "-c:v","copy","-c:a","aac","-b:a","256k",
        "-movflags","+faststart",str(tmp/"complete.mp4")
    ],check=True)

    subprocess.run([
        "ffmpeg","-v","error","-xerror","-threads","1",
        "-i",str(tmp/"complete.mp4"),"-f","null","-"
    ],check=True)

    (tmp/"complete.mp4").replace(FINAL)

print("PASS: Full video and audio decode.")
print("PASS: Actual collision-driven countdown reached zero.")
print("FINAL VIDEO:",FINAL)
