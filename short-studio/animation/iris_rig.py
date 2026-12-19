"""Front-view iris muscles and aperture comparison with a fixed outer rim."""
import math

from lockstitch_rig import line, shade, shape, track

BEATS = ("hook", "anatomy", "bright", "ring", "dim", "radial", "compare")
LABELS = ("An adjustable opening", "Iris and pupil", "Bright light", "The circular muscle",
          "Dim light", "The radial muscle", "Small and large apertures")

SKIN = "#aa7c78"
PUPIL = "#111927"


def pupil_track(a,b):
    return [(0,a),(.24,a),(.76,b),(1,b)]


def eye(scene,name,x,y,outer,radii,muscle=None):
    nodes=scene["nodes"]
    if not muscle:
        nodes.append(shape(name+"sclera","e",x,y,[outer*1.68,outer*1.04],"#efe5d3"))
        nodes.append(shape(name+"lid","e",x,y,[outer*1.68,outer*1.04],SKIN,edge=True,width=5))
    nodes.append(shape(name+"iris","e",x,y,[outer,outer],shade("#528d81","#1d535e",-outer,outer)))
    nodes.append(shape(name+"limbus","e",x,y,[outer-2,outer-2],"#163d4d",edge=True,width=5))
    for i in range(12):
        angle=math.tau*i/12
        c,s=math.cos(angle),math.sin(angle)
        outer_point=(x+c*(outer-10),y+s*(outer-10))
        color = "#ffb786" if muscle == "radial" else "#a6c197"
        if muscle == "radial":
            anchor=name+f"anchor{i}"
            tip=name+f"tip{i}"
            nodes.extend([{"id":anchor,"kind":"g","at":list(outer_point)},
                          {"id":tip,"kind":"g","at":[x+c*(radii[0][1]+9),y+s*(radii[0][1]+9)],
                           "keys":{axis:track([(t,origin+v*(r+9)) for t,r in radii])
                                   for axis,origin,v in (("x",x,c),("y",y,s))}}])
            scene["links"].append({"from":{"id":anchor},"to":{"id":tip},"color":color,"width":7,"layer":"front"})
        else:
            node=line(name+f"fiber{i}",[outer_point,(x+c*outer*.47,y+s*outer*.47)],color,3)
            nodes.append(node)
    id=name+"pupil"
    sizes=track([(t,r/outer) for t,r in radii])
    nodes.append(shape(id,"e",x,y,[outer,outer],PUPIL,keys={"sx":sizes,"sy":sizes}))
    if muscle == "ring":
        band=track([(t,(r+4)/outer) for t,r in radii])
        nodes.append(shape(name+"ring","e",x,y,[outer,outer],"#ffbd7d",edge=True,width=16,
                           keys={"sx":band,"sy":band}))
    if not muscle:
        nodes.append(shape(name+"glint","e",x-11,y-14,[9,5],"#eef4e6"))
    scene["subjects"].append(id)


def lamp(scene,x,y,bright):
    nodes=scene["nodes"]
    nodes.append(shape("lampbody","e",x,y,[23,23],"#536371"))
    nodes.append(shape("bulb","e",x,y,[15,15],"#ffe6a3",
                       keys={"o":track([(0,.15 if bright else 1),(.4,1 if bright else .15),(1,1 if bright else .15)])}))


def scene_book():
    scenes=[]
    for i,label in enumerate(LABELS):
        scene={"index":i+1,"name":label,"background":shade("#304761","#20243f",160,815),
               "nodes":[],"subjects":[],"links":[]}
        if i==6:
            eye(scene,"lit",270,335,78,pupil_track(46,20))
            eye(scene,"dark",270,598,78,pupil_track(22,49))
            lamp(scene,439,335,True)
        else:
            mode="ring" if i==3 else "radial" if i==5 else None
            if i in (0,1,2,3):
                radii=pupil_track(81,39 if i!=1 else 59)
            else:
                radii=pupil_track(38,83)
            eye(scene,"view",270,480,125,radii,mode)
            if i in (0,2,4):
                lamp(scene,270,269,i!=4)
        scenes.append(scene)
    return {"scenes":scenes}
