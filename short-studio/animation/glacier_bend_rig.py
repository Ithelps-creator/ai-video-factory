"""Curving valley glacier with visible tracer separation and opening fractures."""
import math

from lockstitch_rig import line, shade, shape, track

BEATS=("hook","flow","bend","stretch","fracture","pattern","payoff")
LABELS=("Read the cracks","Ice moves","A curving valley","Stretch and shear",
        "A crevasse opens","A pattern at the margin","Cracks record deformation")
ICE=shade("#c6eef1","#659cbb",250,700)
OPEN="#224670"
AQUA="#e7ffff"


def position(radius, angle):
    theta=math.radians(angle)
    return (407+radius*math.cos(theta),590+radius*math.sin(theta))


def arc(radius,a=-178,b=-76,count=24):
    return [position(radius,a+(b-a)*i/count) for i in range(count+1)]


def curves(scene,*,cracks=False):
    nodes=scene["nodes"]
    outline=arc(371)+list(reversed(arc(238)))
    nodes.append(shape("glacier","p",0,0,[q for p in outline for q in p],ICE))
    for j,r in enumerate((243,261,295,330,352,367)):
        nodes.append(line(f"line{j}",arc(r),"#e5ffff76",3))
    for x,y in ((59,625),(134,661),(345,501),(453,511),(479,403)):
        nodes.append(shape(f"stone{x}","p",x,y,[-25,3,-12,-12,5,-10,21,6,3,15,-16,12],"#566876"))
    nodes.append({"id":"tracers","kind":"g","at":[0,0]})
    for j,r in enumerate((259,286,322,353)):
        for k in range(2):
            start=-173+13*k
            pace=55+(7*j if cracks else 3*j)
            values=[(n/16,position(r,start+pace*n/16)) for n in range(17)]
            props={axis:track([(t,p[d]) for t,p in values]) for d,axis in enumerate(("x","y"))}
            nodes.append(shape(f"grain{j}_{k}","e",*values[0][1],[9,9],AQUA if j<2 else "#facd8c",
                               keys=props,parent="tracers"))
    scene["subjects"].append("tracers")
    if cracks:
        for j,angle in enumerate((-153,-138,-122,-105)):
            a=position(365,angle)
            b=position(326,angle+7)
            c=position(300,angle+10)
            nodes.append(line(f"crack{j}",[a,b,c],OPEN,6))


def fracture(scene,many):
    nodes=scene["nodes"]
    region=[(72,341),(428,317),(491,532),(438,680),(65,650)]
    nodes.append(shape("slab","p",0,0,[v for p in region for v in p],ICE))
    if many:
        origins=((153,454),(242,486),(337,519))
    else:
        origins=((266,501),)
    for i,(x,y) in enumerate(origins):
        name=f"seam{i}"
        nodes.append({"id":name,"kind":"g","at":[x,y,-25],
                      "keys":{"sy":track([(0,.035),(.22,.04),(.82,1),(1,1)])}})
        length=125 if many else 193
        nodes.append(shape(name+"gap","p",0,0,[-length/2,0,-31,-5,-13,-17,15,-10,length/2,0,
                                                23,13,-7,24,-29,9],OPEN,parent=name))
        nodes.append(line(name+"wall",[(-length/2,0),(-31,-5),(-13,-17),(15,-10),(length/2,0)],
                          "#eaffff",4,parent=name))
        scene["subjects"].append(name)


def scene_book():
    scenes=[]
    for i,label in enumerate(LABELS):
        scene={"index":i+1,"name":label,"background":shade("#50647a","#2a485d",128,870),
               "nodes":[],"subjects":[]}
        if i in (3,4,5):
            fracture(scene,many=i==5)
        else:
            curves(scene,cracks=i in (0,6))
        scenes.append(scene)
    return {"scenes":scenes}
