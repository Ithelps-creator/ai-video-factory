import argparse
import colorsys
import math
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

parser = argparse.ArgumentParser()
parser.add_argument("--height", type=int, choices=[960,1280,1920], default=1280)
parser.add_argument("--fps", type=int, choices=[30,60], default=30)
parser.add_argument("--seed", type=int, default=51)
args = parser.parse_args()

OUT = Path(__file__).parent
H = args.height
W = H*9//16
FPS = args.fps
DURATION = 60
SR = 48000
S = W/540
CX,CY = 270,480
INNER = 125
THICKNESS = .55
TOTAL = 2000

rng = np.random.default_rng(args.seed)

# Reference-inspired destruction bursts.
# Each event removes one individual concentric arc.
bursts = [
    (3.0,61),(5.1,183),(11.7,113),
    (15.9,119),(20.1,125),(24.3,148),
    (29.1,123),(33.0,149),(37.5,124),
    (41.7,276),(47.3,177),(51.5,402)
]

events = np.concatenate([
    start+(np.arange(count)+1)/60
    for start,count in bursts
])

assert len(events)==TOTAL
assert np.all(np.diff(events)>0)

FINISH = events[-1]
print("Destruction events:",len(events),flush=True)

# Precomputed polar coordinates.
yy,xx = np.mgrid[0:H,0:W].astype(np.float32)
xx = xx/S-CX
yy = yy/S-CY

r = np.hypot(xx,yy)
theta = np.arctan2(yy,xx)

cos_a = np.cos(theta)
sin_a = np.sin(theta)

radial_id = np.floor(
    np.maximum(0,r-INNER)/THICKNESS
).astype(np.int32)

radial_id = np.clip(radial_id,0,TOTAL-1)

grain = rng.uniform(.90,1.10,(H,W)).astype(np.float32)
fine_lines = .78+.22*np.cos(r*6.7)**2
fine_lines *= grain

rim = np.exp(-((r-INNER)/2.1)**2)
halo = np.exp(-((r-INNER)/17)**2)
wide_halo = np.exp(-((r-INNER)/56)**2)

vignette = np.clip(1-(r/850)**2,.35,1)

ids = np.arange(TOTAL)
jagged = rng.uniform(-.23,.23,TOTAL)
gap_width = .94+.15*np.sin(ids*.061)

burst_angles = rng.uniform(0,2*np.pi,1100)
burst_speed = rng.uniform(75,320,1100)
burst_offset = rng.uniform(-7,7,1100)
burst_life = rng.uniform(.65,1.6,1100)

try:
    font = ImageFont.truetype(
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        int(48*S)
    )
except OSError:
    font = ImageFont.load_default()

def screen(x,y):
    return int((CX+x)*S),int((CY+y)*S)

def activity(t):
    n = np.searchsorted(events,t,side="right")
    if n==0:
        return 0.
    age = t-events[n-1]
    return math.exp(-age*7)

with tempfile.TemporaryDirectory(dir=OUT) as tmp:
    tmp = Path(tmp)

    encoder = subprocess.Popen([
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

            removed = int(np.searchsorted(
                events,t,side="right"
            ))
            remaining = TOTAL-removed
            power = activity(t)
            outer = INNER+remaining*THICKNESS

            # Each ring retains its own irregular rotating gap.
            ring_id = np.minimum(
                TOTAL-1,radial_id+removed
            )

            angles = (
                t*.58
                +ids*.014
                +.46*np.sin(ids*.009+t*.3)
                +jagged
            )

            alignment = (
                cos_a*np.cos(angles)[ring_id]
                +sin_a*np.sin(angles)[ring_id]
            )

            gap = alignment>np.cos(gap_width[ring_id])

            visible = (
                (r>=INNER)&(r<outer)&(~gap)
            )

            reflection = (
                .73+.27*np.cos(theta-t*.45+r*.004)**2
            )

            strength = (
                visible*fine_lines*reflection
                *vignette*(.40+.60*power)
            )

            fade = math.exp(-max(0,t-FINISH)*3.5)

            edge = (
                rim*(.10+.90*power)
                +halo*(.08+.44*power)
                +wide_halo*.13*power
            )*fade

            rgb = np.empty((H,W,3),dtype=np.uint8)

            rgb[:,:,0] = np.clip(
                3+strength*250+edge*230,0,255
            )
            rgb[:,:,1] = np.clip(
                1+strength*39+edge*150,0,255
            )
            rgb[:,:,2] = np.clip(
                4+strength*105+edge*175,0,255
            )

            image = Image.fromarray(rgb)
            effects = Image.new("RGB",(W,H))
            fx = ImageDraw.Draw(effects)

            if remaining:
                # Small luminous particles following the
                # moving edge of the innermost arc.
                for j in range(3):
                    phase = t*(2.2+j*.63)+j*2.1

                    if power>.15:
                        phase = (
                            angles[removed]
                            +gap_width[removed]
                            +j*.19
                        )

                    radius = (
                        INNER-9
                        +power*(13+j*5)
                        +4*math.sin(t*3+j)
                    )

                    hue = (t*.21+j*.31)%1
                    color = tuple(int(c*255) for c in
                        colorsys.hsv_to_rgb(hue,.72,1))

                    px,py = screen(
                        radius*math.cos(phase),
                        radius*math.sin(phase)
                    )

                    size = max(2,int(2.5*S))

                    fx.ellipse(
                        (px-size,py-size,px+size,py+size),
                        fill=color
                    )

                    fx.ellipse(
                        (px-1,py-1,px+1,py+1),
                        fill="white"
                    )

                    if power>.15:
                        local = np.random.default_rng(
                            args.seed+frame*3+j
                        )

                        for k in range(16):
                            sx = px+local.normal(0,6*S)
                            sy = py+local.normal(0,6*S)
                            c = local.uniform(.25,1)

                            fx.point(
                                (int(sx),int(sy)),
                                fill=tuple(int(v*c) for v in color)
                            )

            # Circular shockwave and expanding particle shell.
            if t>=FINISH:
                age = t-FINISH

                for k in range(1100):
                    if age>=burst_life[k]:
                        continue

                    alpha = (1-age/burst_life[k])**2

                    rad = (
                        INNER+burst_offset[k]
                        +burst_speed[k]*age
                    )

                    px,py = screen(
                        rad*math.cos(burst_angles[k]),
                        rad*math.sin(burst_angles[k])
                    )

                    value = int(255*alpha)
                    size = max(1,int(2*S*alpha))

                    fx.ellipse(
                        (px-size,py-size,px+size,py+size),
                        fill=(value,int(value*.75),
                              int(value*.88))
                    )

                for j in range(3):
                    rad = (INNER+age*(80+j*60))*S
                    strength2 = int(
                        210*math.exp(-age*(3+j))
                    )

                    fx.ellipse(
                        (W/2-rad,H/2-rad,
                         W/2+rad,H/2+rad),
                        outline=(strength2,
                                 strength2//3,
                                 strength2//2),
                        width=max(1,int(2*S))
                    )

            glow = effects.resize((W//3,H//3))
            glow = glow.filter(ImageFilter.GaussianBlur(3))
            glow = glow.resize((W,H))

            image = ImageChops.add(image,glow)
            image = ImageChops.add(image,effects)

            draw = ImageDraw.Draw(image)

            value = int(255*math.exp(
                -max(0,t-FINISH-.45)*3
            ))

            draw.text(
                (W//2,H//2),str(remaining),
                font=font,
                fill=(value,value,value),
                anchor="mm"
            )

            encoder.stdin.write(image.tobytes())

            if frame%(FPS*5)==0:
                print(
                    f"{t:.0f}/60s | {remaining} rings",
                    flush=True
                )

        encoder.stdin.close()

        if encoder.wait():
            raise RuntimeError("Encoding failed")

    finally:
        if encoder.poll() is None:
            encoder.kill()
            encoder.wait()

    print("Synthesizing layered stereo sound...",flush=True)

    # Completely original sound synthesis.
    tt = np.arange(SR*DURATION)/SR
    audio = np.zeros((len(tt),2),dtype=np.float32)

    # Quiet low-frequency tension between destruction bursts.
    bed = (
        .013*np.sin(2*np.pi*73*tt)
        +.008*np.sin(2*np.pi*109*tt)
        +.006*np.sin(2*np.pi*146*tt)
    )*(.7+.3*np.sin(tt*1.1))

    bed *= np.clip((FINISH+.7-tt)/.7,0,1)
    audio[:,0] = bed
    audio[:,1] = bed

    def add_sound(time,sound,pan=0):
        start = int(time*SR)
        end = min(len(audio),start+len(sound))

        if end<=start:
            return

        sound = sound[:end-start]

        audio[start:end,0] += sound*math.sqrt((1-pan)/2)
        audio[start:end,1] += sound*math.sqrt((1+pan)/2)

    # Individual destruction events create overlapping
    # metallic clicks and low resonant impacts.
    q = np.arange(int(SR*.085))/SR
    attack = np.minimum(1,q*1800)

    for i,event in enumerate(events):
        freq = rng.uniform(95,155)

        bass = .043*np.sin(
            2*np.pi*freq*q
        )*np.exp(-q*42)

        metal = .026*(
            np.sin(2*np.pi*890*q)
            +.45*np.sin(2*np.pi*1730*q)
        )*np.exp(-q*95)

        noise = (
            rng.normal(0,1,len(q))
            *.012*np.exp(-q*160)
        )

        add_sound(
            event,(bass+metal+noise)*attack,
            .65*math.sin(i*.13)
        )

    # Heavier impact when each destruction burst begins.
    q = np.arange(int(SR*.38))/SR

    for start,count in bursts:
        sound = .19*np.sin(
            2*np.pi*(105*q-42*q*q)
        )*np.exp(-q*12)

        sound += (
            .025*rng.normal(0,1,len(q))
            *np.exp(-q*32)
        )

        add_sound(
            start,sound*np.minimum(1,q*900)
        )

    # Final bass impact and shimmering circular release.
    q = np.arange(int(SR*1.65))/SR

    finale = .35*np.sin(
        2*np.pi*(78*q-16*q*q)
    )*np.exp(-q*4)

    for freq in [440,659,880,1320,1760,2640]:
        finale += (
            .022*np.sin(2*np.pi*freq*q)
            *np.exp(-q*3.8)
        )

    finale += (
        .055*rng.normal(0,1,len(q))
        *np.exp(-q*8)
    )

    add_sound(
        FINISH,finale*np.minimum(1,q*600)
    )

    audio *= np.clip((DURATION-tt)/.4,0,1)[:,None]

    peak = float(np.max(np.abs(audio)))
    audio *= min(1,.88/max(peak,.001))

    with wave.open(str(tmp/"audio.wav"),"wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(
            (audio*32767).astype("<i2").tobytes()
        )

    final = OUT/"reference-driven-v5.mp4"

    subprocess.run([
        "ffmpeg","-y","-v","error",
        "-i",str(tmp/"visual.mp4"),
        "-i",str(tmp/"audio.wav"),
        "-c:v","copy",
        "-af","loudnorm=I=-14:TP=-1.5:LRA=11",
        "-ar","48000","-c:a","aac","-b:a","256k",
        "-movflags","+faststart",
        str(tmp/"complete.mp4")
    ],check=True)

    subprocess.run([
        "ffmpeg","-v","error","-xerror",
        "-threads","1","-i",str(tmp/"complete.mp4"),
        "-f","null","-"
    ],check=True)

    (tmp/"complete.mp4").replace(final)

print("PASS: All 2000 erosion events scheduled.")
print("PASS: Video and audio decoded successfully.")
print("FINAL:",final)
