"""Side-on dune migration with windward hops and a lee slip face."""
import math

from lockstitch_rig import line, shade, shape, track

BEATS = ("hook", "hop", "windward", "crest", "slip", "migration", "payoff")
LABELS = ("A moving dune", "Grains hop", "Up the gentle side", "Over the crest",
          "Down the slip face", "The dune advances", "The grains and the shape")
PROFILE = [(-208,0),(-169,-14),(-132,-39),(-91,-79),(-48,-122),
           (-8,-148),(29,-163),(51,-168),(75,-135),(103,-94),(139,-49),(177,0)]
BASE = 619


def surface(x):
    for (a,y),(b,z) in zip(PROFILE,PROFILE[1:]):
        if a <= x <= b:
            return y+(z-y)*(x-a)/(b-a)
    return 0


def grain(scene,name,path,*,radius=10,paint="#fff1b9"):
    scene["nodes"].append(shape(name,"e",path[0][1],path[0][2],[radius,radius],paint,
                                keys={"x":track([(t,x) for t,x,y in path]),
                                      "y":track([(t,y) for t,x,y in path])},parent="grains"))


def scene_book():
    scenes=[]
    for i,label in enumerate(LABELS):
        scene={"index":i+1,"name":label,"background":shade("#547c8e","#b5a88b",110,660),
               "nodes":[],"subjects":[]}
        nodes=scene["nodes"]
        nodes.append(shape("ground","r",270,752,[540,266],shade("#b06742","#4e4250",-133,133)))
        for j,(x,y) in enumerate(((55,636),(160,663),(315,644),(433,669),(478,638))):
            nodes.append(shape(f"rock{j}","p",x,y,[-11,1,-6,-5,5,-6,10,1,4,5,-8,6],"#704e4b"))
        shift=70 if i in (0,5,6) else 0
        if shift:
            nodes.append(line("formerCrest",[(259,441),(259,BASE)],"#fbe3b399",3))
        profile=PROFILE if i!=1 else [(-208,0),(-130,-16),(-72,-11),(8,-27),(69,-21),(142,-32),(177,0)]
        nodes.append(shape("dune","p",208,BASE,[v for p in profile for v in p],
                           shade("#f0b56a","#b87544",-168,0),
                           keys={"x":track([(0,208),(.12,208),(.90,208+shift),(1,208+shift)])}))
        if shift:
            scene["subjects"].append("dune")
        else:
            nodes.append({"id":"grains","kind":"g","at":[0,0]})
            scene["subjects"].append("grains")
        if i==1:
            for j in range(5):
                initial=70+24*j
                path=[(0,initial,604-j),(1,initial+218,603-j)]
                path[1:1]=[(k/8,initial+218*k/8,603-j-(37+3*j)*abs(math.sin(k*math.pi/3)))
                           for k in range(1,8)]
                grain(scene,f"hop{j}",path)
        elif not shift:
            start,end=((-190,27) if i==2 else (12,108) if i==3 else (57,165))
            for j in range(4):
                offset=j*9
                path=[]
                for k in range(9):
                    progress=k/8
                    x=start+(end-start)*progress+offset
                    jump=(18 if i<4 else 4)*abs(math.sin(k*math.pi/3))
                    path.append((progress,208+x,BASE+surface(x)-7-jump))
                grain(scene,f"grain{j}",path)
        for j in range(3):
            y=311+j*29
            nodes.append(line(f"wind{j}",[(57+j*26,y),(220+j*26,y)],"#e9edd3ad",3))
            nodes.append(line(f"windTip{j}",[(205+j*26,y-7),(220+j*26,y),(205+j*26,y+7)],"#e9edd3ad",3))
        scenes.append(scene)
    return {"scenes":scenes}
