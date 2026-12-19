"""Sixfold crystal growth, shown at lattice and whole-crystal scales."""
import math

from lockstitch_rig import line, shade, shape, track

BEATS = ("hook", "lattice", "seed", "faces", "tips", "branches", "compare")
LABELS = ("Count the directions", "A repeating hexagonal lattice", "A growing ice seed",
          "Six facets", "Corners reach forward", "Side branches", "One symmetry, different forms")
ICE = "#b6edff"
LIGHT = "#ecfbff"


def points(radius):
    return [(radius*math.cos(i*math.tau/6), radius*math.sin(i*math.tau/6)) for i in range(6)]


def poly(name, x, y, radius, *, color, edge=False, parent=None):
    extras = {"parent":parent} if parent else {}
    return shape(name,"p",x,y,[v for pair in points(radius) for v in pair],color,
                 edge=edge,width=4,**extras)


def scaling(a,b):
    keys=track([(0,a),(.12,a),(.82,b),(1,b)])
    return {"sx":keys,"sy":keys}


def flake(scene, name, x, y, *, span, size, branches, plate=0, stagger=False):
    nodes = scene["nodes"]
    nodes.append({"id":name,"kind":"g","at":[x,y],"keys":scaling(*size)})
    nodes.append(poly(name+"core",0,0,plate or 26,
                      color=shade("#8edaf4","#2a7195",-45,45),parent=name))
    nodes.append(poly(name+"edge",0,0,plate or 26,color=LIGHT,edge=True,parent=name))
    if span:
        for i in range(6):
            axis = name+f"axis{i}"
            nodes.append({"id":axis,"kind":"g","at":[0,0,i*60],"parent":name})
            reach=span*(.86+.14*((i*7)%4)/3) if stagger else span
            nodes.append(line(axis+"arm",[(21,0),(reach,0)],ICE,8,parent=axis))
            for j in range(branches):
                root=reach*(.45+.15*j)
                lift=(1-j*.13)*reach*.23
                nodes.append(line(axis+f"spur{j}",[(root+lift*.62,-lift),(root,0),
                                                   (root+lift*.62,lift)],LIGHT,5,parent=axis))
    scene["subjects"].append(name)


def lattice(scene):
    nodes=scene["nodes"]
    radius=66
    centers=[(270,477), (270,477-2*radius*math.sin(math.pi/3)),
             (270,477+2*radius*math.sin(math.pi/3)),
             (270-1.5*radius,477-radius*math.sin(math.pi/3)),
             (270+1.5*radius,477-radius*math.sin(math.pi/3)),
             (270-1.5*radius,477+radius*math.sin(math.pi/3)),
             (270+1.5*radius,477+radius*math.sin(math.pi/3))]
    for i,(x,y) in enumerate(centers):
        name=f"ring{i}"
        delay=.07*i
        nodes.append({"id":name,"kind":"g","at":[x,y],
                      "keys":{"sx":track([(0,.6),(delay+.28,1),(1,1)]),
                              "sy":track([(0,.6),(delay+.28,1),(1,1)]),
                              "o":track([(0,.12),(delay+.28,1),(1,1)])}})
        nodes.append(poly(name+"bonds",0,0,radius,color="#70c7e3",edge=True,parent=name))
        for j,(px,py) in enumerate(points(radius)):
            nodes.append(shape(name+f"site{j}","e",px,py,[7,7],LIGHT,parent=name))
    scene["subjects"].append("ring0")


def scene_book():
    scenes=[]
    for i,label in enumerate(LABELS):
        scene={"index":i+1,"name":label,"background":shade("#263a65","#101c3f",160,760),
               "subjects":[],"nodes":[]}
        if i == 0:
            flake(scene,"crystal",270,478,span=188,size=(.39,1),branches=3)
        elif i == 1:
            lattice(scene)
        elif i == 2:
            flake(scene,"seed",270,482,span=0,size=(.28,1),branches=0,plate=110)
            for j,(x,y) in enumerate(points(200)):
                scene["nodes"].append(shape(f"vapor{j}","e",270+x,482+y,[7,7],ICE,
                    keys={"x":track([(0,270+x),(1,270+.5*x)]),
                          "y":track([(0,482+y),(1,482+.5*y)]),
                          "o":track([(0,.52),(.79,.52),(1,0)])}))
        elif i == 3:
            flake(scene,"plate",270,478,span=0,size=(.64,1),branches=0,plate=164)
            scene["nodes"].append(poly("facet",270,478,62,color="#7eb9db",edge=True))
        elif i == 4:
            flake(scene,"tips",270,478,span=174,size=(.42,1),branches=0)
        elif i == 5:
            flake(scene,"arms",270,478,span=183,size=(.62,1),branches=3,stagger=True)
        else:
            flake(scene,"flat",270,335,span=0,size=(.56,1),branches=0,plate=91)
            flake(scene,"branched",270,602,span=111,size=(.58,1),branches=2,stagger=True)
        scenes.append(scene)
    return {"scenes":scenes}
