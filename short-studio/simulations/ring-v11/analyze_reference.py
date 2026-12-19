import json, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image
ref=Path(sys.argv[1])
def ff(*args):
 return subprocess.check_output(['ffmpeg','-v','error','-threads','2','-i',str(ref),*args])
f=np.frombuffer(ff('-an','-vf','fps=30,scale=240:426','-threads','1','-pix_fmt','rgb24','-f','rawvideo','-'),np.uint8).reshape(-1,426,240,3)
y,x=np.ogrid[:426,:240]
r=np.hypot(x-119.5,y-221)
a=np.arctan2(y-221,x-119.5)
indexes=np.argsort(a[(r>=55)&(r<56)])
aperture=(r>=55)&(r<56)
rows=[]
previous=None
for i,image in enumerate(f):
 rgb=image.astype(np.int16)
 red,green,blue=rgb.transpose(2,0,1)
 # Track only colored bright cores inside the rim. Dim, white and occluded cores are missing data.
 score=np.maximum(green-red,blue-red)
 valid=(r<53)&(score>20)&(np.maximum(green,blue)>105)
 valid |= (r<53)&(red>100)&(green>65)&(red-green>25)&(green-blue>24)
 yy,xx=np.where(valid)
 point=None
 if 0<len(xx)<25 and np.ptp(xx)<8 and np.ptp(yy)<8: point=[float(xx.mean()),float(yy.mean())]
 velocity=None if point is None or previous is None else [(p-q)*30 for p,q in zip(point,previous)]
 previous=point
 rows.append(dict(frame=i,ball=point,velocity_px_s=velocity,
                  aperture=(red[aperture][indexes]<35).astype(int).tolist(),
                  brightness=round(float(image.mean()),2)))
pcm=np.frombuffer(ff('-vn','-ar','24000','-ac','2','-f','s16le','-'),'<i2').reshape(-1,2)/32768.
blocks=pcm[:len(pcm)//1200*1200].reshape(-1,1200,2)
spec=(abs(np.fft.rfft(blocks*np.hanning(1200)[None,:,None],axis=1))**2).sum((0,2))
hz=np.fft.rfftfreq(1200,1/24000)
log=subprocess.run(['ffmpeg','-hide_banner','-i',str(ref),'-vn','-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True).stderr
json.dump(dict(fps=30,frames=rows,aperture_angles=a[aperture][indexes].tolist(),
               transient_rms=np.sqrt((blocks**2).mean((1,2))).tolist(),
               spectrum=dict(bass=float(spec[hz<200].sum()/spec.sum()),
                             mid=float(spec[(hz>=200)&(hz<1000)].sum()/spec.sum())),
               loudness=log.rsplit('Summary:',1)[-1].strip()),sys.stdout)
