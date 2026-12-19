import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops
from pathlib import Path
import subprocess
import wave

OUT = Path(__file__).parent
W,H,FPS,DURATION = 720,1280,30,16
SR = 48000

u,v = np.meshgrid(
    np.linspace(0,2*np.pi,120,endpoint=False),
    np.linspace(0,2*np.pi,42,endpoint=False),
    indexing="ij"
)

u,v = u.ravel(),v.ravel()

def torus(t):
    radius = .42+.09*np.sin(5*u+t)
    major = 1.02+.12*np.sin(3*u-t)
    return np.column_stack((
        (major+radius*np.cos(v))*np.cos(u),
        (major+radius*np.cos(v))*np.sin(u),
        radius*np.sin(v)
    ))

def twisted(t):
    radius = .38+.12*np.cos(4*u+t)
    twist = v+3*u
    return np.column_stack((
        (1.02+radius*np.cos(twist))*np.cos(u),
        (1.02+radius*np.cos(twist))*np.sin(u),
        radius*np.sin(twist)+.25*np.sin(3*u+t)
    ))

def knot(t):
    center = .43*np.column_stack((
        (2+np.cos(3*u))*np.cos(2*u),
        (2+np.cos(3*u))*np.sin(2*u),
        np.sin(3*u)
    ))

    derivative = np.column_stack((
        -3*np.sin(3*u)*np.cos(2*u)
        -2*(2+np.cos(3*u))*np.sin(2*u),
        -3*np.sin(3*u)*np.sin(2*u)
        +2*(2+np.cos(3*u))*np.cos(2*u),
        3*np.cos(3*u)
    ))

    tangent = derivative/np.linalg.norm(
        derivative,axis=1
    )[:,None]

    normal = np.cross(tangent,[0,0,1])
    normal /= np.maximum(
        np.linalg.norm(normal,axis=1)[:,None],1e-8
    )

    binormal = np.cross(tangent,normal)
    radius = .17+.03*np.sin(5*u+t)

    return center+radius[:,None]*(
        normal*np.cos(v)[:,None]
        +binormal*np.sin(v)[:,None]
    )

def smooth(x):
    x = np.clip(x,0,1)
    return x*x*(3-2*x)

def geometry(t):
    if t<5:
        a,b,m = torus(t),twisted(t),smooth((t-2)/3)
    elif t<10:
        a,b,m = twisted(t),knot(t),smooth((t-5)/5)
    else:
        a,b,m = knot(t),torus(t),smooth((t-11)/5)

    return a*(1-m)+b*m

yy,xx = np.mgrid[0:H,0:W]
gradient = np.exp(-(
    ((xx-W/2)/420)**2+
    ((yy-H/2)/520)**2
))

background = np.zeros((H,W,3),dtype=np.uint8)
background[:,:,0] = 5+gradient*13
background[:,:,1] = 4+gradient*4
background[:,:,2] = 12+gradient*20
background = Image.fromarray(background)

p = subprocess.Popen([
    "ffmpeg","-y","-v","error",
    "-f","rawvideo","-pix_fmt","rgb24",
    "-s",f"{W}x{H}","-r",str(FPS),
    "-i","-","-an","-c:v","libx264",
    "-threads","2","-preset","veryfast",
    "-crf","18","-pix_fmt","yuv420p",
    str(OUT/"visual.mp4")
],stdin=subprocess.PIPE)

for frame in range(FPS*DURATION):
    t = frame/FPS
    points = geometry(t)

    ax = .65+.32*np.sin(t*.55)
    ay = t*.48

    rx = np.array([
        [1,0,0],
        [0,np.cos(ax),-np.sin(ax)],
        [0,np.sin(ax),np.cos(ax)]
    ])

    ry = np.array([
        [np.cos(ay),0,np.sin(ay)],
        [0,1,0],
        [-np.sin(ay),0,np.cos(ay)]
    ])

    points = points@rx.T@ry.T
    x,y,z = points.T

    perspective = 5/(5-z)
    px = W/2+x*190*perspective
    py = H/2+y*190*perspective

    lighting = np.clip(
        .48+.52*(z+1.8)/3.6,.28,1
    )

    hue = .5+.5*np.sin(u*2+v+t*.45)

    red = np.clip((180+75*hue)*lighting,0,255)
    green = np.clip((40+125*hue)*lighting,0,255)
    blue = np.clip((255-150*hue)*lighting,0,255)

    layer = Image.new("RGB",(W,H))
    draw = ImageDraw.Draw(layer)

    for i in np.argsort(z):
        r = max(1,2.2*perspective[i])
        color = (
            int(red[i]),int(green[i]),int(blue[i])
        )
        draw.ellipse(
            (px[i]-r,py[i]-r,px[i]+r,py[i]+r),
            fill=color
        )

    glow = layer.resize((W//3,H//3))
    glow = glow.filter(ImageFilter.GaussianBlur(3))
    glow = glow.resize((W,H))

    image = ImageChops.add(background,glow)
    image = ImageChops.add(image,layer)

    p.stdin.write(image.tobytes())

    if frame%FPS==0:
        print(f"Rendered {t:.0f}/{DURATION}s",flush=True)

p.stdin.close()

if p.wait():
    raise RuntimeError("Encoding failed")

# Original locally synthesized ambient audio.
tt = np.arange(SR*DURATION)/SR
audio = np.zeros_like(tt)

for freq in [110,164.81,220,329.63]:
    audio += .025*np.sin(
        2*np.pi*freq*tt+.4*np.sin(tt*.7)
    )

for beat in np.arange(0,DURATION,.5):
    d = tt-beat
    mask = (d>=0)&(d<.35)
    q = d[mask]
    audio[mask] += .07*np.sin(
        2*np.pi*660*q
    )*np.exp(-q*22)*np.minimum(1,q*300)

audio *= np.clip(tt/.6,0,1)
audio *= np.clip((DURATION-tt)/.8,0,1)

with wave.open(str(OUT/"sound.wav"),"wb") as f:
    f.setnchannels(1)
    f.setsampwidth(2)
    f.setframerate(SR)
    f.writeframes(
        (np.clip(audio,-1,1)*32767).astype("<i2").tobytes()
    )

subprocess.run([
    "ffmpeg","-y","-v","error",
    "-i",str(OUT/"visual.mp4"),
    "-i",str(OUT/"sound.wav"),
    "-c:v","copy","-c:a","aac",
    "-b:a","192k","-movflags","+faststart",
    str(OUT/"preview.mp4")
],check=True)

print("PREVIEW:",OUT/"preview.mp4")
