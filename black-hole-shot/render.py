"""Render a Schwarzschild black hole with a rotating, optically thick disk."""
import math
import subprocess
from pathlib import Path

import numpy as np

W, H, FPS, FRAMES = 1280, 720, 30, 120
ROOT = Path(__file__).resolve().parent
F = np.float32
rng = np.random.default_rng(172)
x, y = np.meshgrid(
    (np.arange(W, dtype=F) + .5 - W / 2) / H,
    (H / 2 - np.arange(H, dtype=F) - .5) / H,
)
# Tabulate null trajectories in their orbital planes. u = M/r.
db, step = .0125, .006
b = np.arange(db, 64 + db, db, dtype=F)
u, v = np.zeros_like(b), 1 / b
table = np.empty((int(4 * np.pi / step), len(b)), dtype=F)
for k in range(len(table)):
    table[k] = u
    half = v + .5 * step * (3 * u * u - u)
    u = np.clip(u + step * half, -.02, .52)
    v = half + .5 * step * (3 * u * u - u)
    v[(u <= -.02) | (u >= .52)] = 0
exit_index = np.argmax(table[2:] < 0, axis=0) + 2
columns = np.arange(len(b))
before = table[exit_index-1, columns]
after = table[exit_index, columns]
fraction = np.divide(before, before-after, out=np.zeros_like(before), where=before>0)
exit_angle = ((exit_index-1+fraction)*step).astype(F)
escape = b > np.sqrt(27)

# A continuous star map in angular coordinates. Bilinear sampling gives smooth motion.
sky_w, sky_h = 4096, 2048
sky = np.zeros((sky_h, sky_w, 3), dtype=F)
for n in range(11500):
    sx, sy = rng.integers(4, sky_w-4), rng.integers(4, sky_h-4)
    power = rng.uniform(.025, .21) if n < 11370 else rng.uniform(.35, 1.5)
    color = np.array([1, rng.uniform(.65, 1), rng.uniform(.52, 1.25)])
    sigma = rng.uniform(.55, .90)
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            sky[sy+dy, sx+dx] += power * color * np.exp(-(dx*dx+dy*dy)/(2*sigma*sigma))

def sample_sky(longitude, latitude):
    sx = (longitude / (2*np.pi) + .5) * sky_w % sky_w
    sy = np.clip((.5 - latitude / np.pi) * sky_h, 0, sky_h-2)
    ix, iy = sx.astype(np.int32), sy.astype(np.int32)
    a, c = (sx-ix)[..., None].astype(F), (sy-iy)[..., None].astype(F)
    j = (ix+1) % sky_w
    return (1-c)*((1-a)*sky[iy, ix]+a*sky[iy,j]) + c*((1-a)*sky[iy+1,ix]+a*sky[iy+1,j])

def render(frame):
    t = frame / FPS
    s = frame / (FRAMES-1)
    roll = -.15 + .065*s
    xx = x*np.cos(roll) + y*np.sin(roll) - .025*(1-s)
    yy = -x*np.sin(roll) + y*np.cos(roll) + .007
    radius = np.hypot(xx, yy)
    impact = radius * (35 - 4.4*s)
    ib = np.clip((impact/db-1).astype(np.int32), 0, len(b)-2)
    frac = impact/db-1-ib
    inc = .165 + .08*s
    azimuth = .19*s
    ex, ey = xx/np.maximum(radius, 1e-7), yy/np.maximum(radius, 1e-7)
    # The first disk-plane crossing and successive half-orbits.
    angle = np.mod(np.arctan2(-np.sin(inc), ey*np.cos(inc)), np.pi)
    end = exit_angle[ib]*(1-frac) + exit_angle[ib+1]*frac
    escaped = escape[ib]
    def direction(phi):
        return np.cos(phi)*np.cos(inc)-np.sin(phi)*ey*np.sin(inc), np.sin(phi)*ex
    dx, dz = direction(end)
    latitude = np.arcsin(np.clip(np.cos(end)*np.sin(inc)+np.sin(end)*ey*np.cos(inc), -1, 1))
    longitude = np.arctan2(dz, dx) + azimuth
    rgb = sample_sky(longitude, latitude) * escaped[..., None]
    dust = np.exp(-((latitude + .13*np.sin(2*longitude)+.16)/.17)**2)
    dust *= .006 + .004*np.sin(19*longitude+6*latitude)**2
    rgb += (dust*escaped)[...,None] * np.array([.28,.49,1],dtype=F)
    for order in (2, 1, 0):
        theta = angle + order*np.pi
        row = np.minimum((theta/step).astype(np.int32), len(table)-2)
        q = theta/step-row
        ur = (1-q)*((1-frac)*table[row,ib]+frac*table[row,ib+1])
        ur += q*((1-frac)*table[row+1,ib]+frac*table[row+1,ib+1])
        r = 1/np.maximum(ur, 1e-5)
        px, pz = direction(theta)
        phase = np.arctan2(pz, px) + azimuth
        spin = phase - t*2.4*(8/np.maximum(r,5))**1.5
        log_r = np.log(np.maximum(r,5))
        filaments = .52 + .20*np.sin(55*log_r+3*spin + .55*np.sin(5*spin))
        filaments += .13*np.sin(123*log_r-7*spin) + .09*np.sin(211*log_r+9*spin)
        filaments += .14*np.cos(2*spin+5*log_r) + .06*np.sin(29*spin+57*log_r)
        doppler = (1-.41*np.cos(phase+1.25)*np.minimum(1,np.sqrt(8/r)))**-3
        heat = np.exp(-(r-6)/4.2)
        brightness = 1.55*np.maximum(filaments,.12)*np.exp(-(r-6)/7.5)*doppler
        disk = brightness[..., None]*np.stack((np.ones_like(r), .22+.55*heat, .035+.48*heat),axis=-1)
        opacity = np.clip((r-5.75)/.55,0,1)*np.clip((26-r)/9,0,1)
        opacity *= (~escaped | (theta<end))
        rgb = rgb*(1-opacity[...,None]) + disk*opacity[...,None]
    rgb *= np.clip(1-.66*(x*x+y*y), .25, 1)[...,None]
    return np.rint(np.clip(1-np.exp(-rgb*1.48),0,1)**.53*255).astype(np.uint8)

def main():
    import sys
    import time
    start = time.perf_counter()
    from PIL import Image
    if '--preview' in sys.argv:
        Image.fromarray(render(62)).save(ROOT/'preview.png')
        return
    output = ROOT / sys.argv[1]
    cmd = ['ffmpeg','-hide_banner','-loglevel','info','-n','-f','rawvideo','-pix_fmt','rgb24',
           '-s',f'{W}x{H}','-r',str(FPS),'-i','-','-vf',
           'split[base][light];[light]gblur=sigma=8[glow];[base][glow]blend=all_expr=A+B*0.19',
           '-c:v','libx264','-preset','fast','-crf','16','-threads','4','-pix_fmt','yuv420p',
           str(output)]
    cmd[cmd.index('-vf')+1] = 'format=gbrp,' + cmd[cmd.index('-vf')+1]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as process:
        for frame in range(int(sys.argv[2]) if len(sys.argv) > 2 else FRAMES):
            process.stdin.write(render(frame).tobytes())
            if frame % 30 == 0:
                print(f'{frame}/{FRAMES}', flush=True)
        process.stdin.close()
        if process.wait():
            raise SystemExit('FFmpeg failed')
        print(f'Render and encode elapsed: {time.perf_counter()-start:.2f} s')
        import resource
        print('render peak RSS bytes:', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        print('encoder peak RSS bytes:', resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)

if __name__ == '__main__':
    main()
