"""Adapt the existing Schwarzschild ray tracer to deterministic portrait plates."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess

import numpy as np

HOME = Path(__file__).resolve().parents[2]
spec = spec_from_file_location("rays", HOME/"black-hole-shot/render.py")
rays = module_from_spec(spec)
spec.loader.exec_module(rays)


def render_plate(frame,look):
    x,y = rays.x,rays.y
    b,db,step,table,escape,exit_angle = rays.b,rays.db,rays.step,rays.table,rays.escape,rays.exit_angle
    F=np.float32
    t = frame / rays.FPS
    s = frame / (rays.FRAMES-1)
    roll = look.get("roll",-.15) + look.get("rollSweep",.065)*s
    xx = x*np.cos(roll) + y*np.sin(roll) - .025*(1-s)
    yy = -x*np.sin(roll) + y*np.cos(roll) + .007
    radius = np.hypot(xx, yy)
    impact = radius * (35 - 4.4*s)
    ib = np.clip((impact/db-1).astype(np.int32), 0, len(b)-2)
    frac = impact/db-1-ib
    inc = look.get("inclination",.165) + look.get("inclinationSweep",.08)*s
    azimuth = look.get("azimuth",0) + look.get("orbit",.19)*s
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
    rgb = rays.sample_sky(longitude, latitude) * escaped[..., None] * look.get("stars",1)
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
        # Two transported modes pick out individual luminous eddies on the shearing disk.
        knots = np.maximum(0,np.cos(2*spin+3.8*log_r+.24*np.sin(7*spin)))**6
        knots *= .45+.55*np.cos(11*log_r-1.6*t)**2
        filaments = .71*filaments + .49*knots
        doppler = (1-.41*np.cos(phase+1.25)*np.minimum(1,np.sqrt(8/r)))**-3
        heat = np.exp(-(r-6)/4.2)
        brightness = 1.55*np.maximum(filaments,.12)*np.exp(-(r-6)/7.5)*doppler
        tint=look.get("tint",[1,1,1])
        spectrum=np.stack((np.ones_like(r), .22+.55*heat, .035+.48*heat),axis=-1)
        disk = brightness[..., None]*spectrum*np.array(tint,dtype=F)*look.get("emission",1.0)
        opacity = np.clip((r-5.75)/.55,0,1)*np.clip((26-r)/9,0,1)
        opacity *= (~escaped | (theta<end))
        rgb = rgb*(1-opacity[...,None]) + disk*opacity[...,None]
    rgb *= np.clip(1-.66*(x*x+y*y), .25, 1)[...,None]
    return np.rint(np.clip(1-np.exp(-rgb*1.48),0,1)**.53*255).astype(np.uint8)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scene_file", type=Path)
    parser.add_argument("--width", type=int, default=432)
    parser.add_argument("--height", type=int, default=768)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--ids", nargs="+")
    args = parser.parse_args()
    scene = json.loads(args.scene_file.read_text())
    root = HOME/"remotion-project/public"/scene["slug"]/"motion"
    root.mkdir(exist_ok=True)
    w, h = args.width, args.height
    x, y = np.meshgrid((np.arange(w,dtype=np.float32)+.5-w/2)/h,
                       (h/2-np.arange(h,dtype=np.float32)-.5)/h)
    reference_fps = rays.FPS
    for shot in scene["shots"]:
        config = shot.get("animation", {})
        plate = config.get("plate")
        if not plate or (args.ids and shot["id"] not in args.ids):
            continue
        camera = config.get("plateCamera", {})
        scale = camera.get("scale", 1.0)
        rays.x = x*scale + camera.get("x", 0)
        rays.y = y*scale + camera.get("y", -.025)
        frames = round(args.fps*((shot["endMs"]-shot["startMs"])/1000 + .34))
        nominal = max(2, round(frames*reference_fps/args.fps))
        rays.FRAMES = nominal
        rays.FPS = reference_fps / config.get("matterSpeed", 1.0)
        output = root/plate
        tmp = output.with_suffix(".partial.mp4")
        command = ["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24",
                   "-s",f"{w}x{h}","-r",str(args.fps),"-i","-","-c:v","libx264",
                   "-threads","2","-preset","veryfast","-crf","16","-pix_fmt","yuv420p",
                   "-movflags","+faststart",str(tmp)]
        with subprocess.Popen(command,stdin=subprocess.PIPE) as encoder:
            for i in range(frames):
                frame = render_plate(i*reference_fps/args.fps,camera)
                encoder.stdin.write(frame.tobytes())
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError(f"encode failed for {shot['id']}")
        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(tmp),"-f","null","-"],check=True)
        tmp.replace(output)
        print(f"{shot['id']}: {frames} ray-traced frames",flush=True)


if __name__ == "__main__":
    main()
