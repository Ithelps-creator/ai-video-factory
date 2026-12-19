"""Extract early/late samples from each rendered shot for motion and caption QC."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw


def main():
    p=argparse.ArgumentParser()
    p.add_argument("timeline",type=Path)
    p.add_argument("video",type=Path)
    p.add_argument("prefix",type=Path)
    args=p.parse_args()
    timeline=json.loads(args.timeline.read_text())
    fps=timeline["fps"]
    shots=timeline["shots"]
    frames=[round((s["startMs"]+(s["endMs"]-s["startMs"])*p)*fps/1000)
            for s in shots for p in (.28,.73)]
    selector="+".join(f"eq(n,{frame})" for frame in frames)
    width,height=144,256
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(args.video),"-vf",
          f"select='{selector}',scale={width}:{height}","-fps_mode","passthrough",
          "-pix_fmt","rgb24","-f","rawvideo","-"])
    frame_bytes=width*height*3
    if len(raw)!=len(frames)*frame_bytes:
        raise ValueError(f"Expected {len(frames)} frames, found {len(raw)//frame_bytes}")
    stream=BytesIO(raw)
    for start in range(0,len(shots),9):
        batch=shots[start:start+9]
        sheet=Image.new("RGB",(6*width,3*(height+20)),"#17141a")
        draw=ImageDraw.Draw(sheet)
        for i,s in enumerate(batch):
            x,y=i%3*2*width,i//3*(height+20)
            for j in range(2):
                img=Image.frombytes("RGB",(width,height),stream.read(frame_bytes))
                sheet.paste(img,(x+j*width,y))
            draw.text((x+7,y+height+2),f"{s['id']}  /  {s['startMs']/1000:.2f}s",fill="#fce7d1")
        sheet.save(str(args.prefix)+f"-{start//9+1}.jpg",quality=93)


if __name__=="__main__":
    main()
