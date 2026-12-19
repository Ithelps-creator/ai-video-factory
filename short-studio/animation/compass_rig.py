"""Dip needle and its diminishing horizontal projection."""
import math

from lockstitch_rig import line, shade, shape, track

BEATS = ("hook", "field", "equator", "tilt", "pole", "compass", "payoff")
LABELS = ("Why it dips", "A local field direction", "Nearly level", "Inclination increases",
          "Vertical at the dip pole", "A compass reads the horizontal part", "North and south dip")
RED="#ff8c80"
BLUE="#80cfeb"
TAN="#eacb92"


def needle(scene,name,x,y,a,b,*,radius=101,limit=False):
    nodes=scene["nodes"]
    nodes.append(shape(name+"dial","e",x,y,[radius+24,radius+24],shade("#385773","#1f3045",-radius-24,radius+24)))
    nodes.append(shape(name+"rim","e",x,y,[radius+18,radius+18],"#8ba0ae",edge=True,width=3))
    nodes.append(line(name+"horizon",[(x-radius-14,y),(x+radius+14,y)],"#a7bbb7",3))
    nodes.append({"id":name,"kind":"g","at":[x,y],
                  "keys":{"a":track([(0,a),(.15,a),(.72,b),(1,b)])}})
    for sign,color in ((1,RED),(-1,BLUE)):
        nodes.append(shape(name+f"arm{sign}","p",0,0,[0,-13,sign*radius,0,0,13],color,parent=name))
    nodes.append(shape(name+"pin","e",x,y,[9,9],TAN))
    scene["subjects"].append(name)
    if limit:
        projection=[]
        for i in range(41):
            t=i/40
            u=min(1,max(0,(t-.15)/.57))
            angle=a+(b-a)*u*u*(3-2*u)
            projection.append((t,max(.01,abs(math.cos(math.radians(angle))))))
        nodes.append({"id":name+"axis","kind":"g","at":[x+radius/2,y+radius+30],
                      "keys":{"sx":track(projection),
                              "x":track([(t,x+radius*f/2) for t,f in projection])}})
        nodes.append(shape(name+"projection","r",0,0,[radius,7],TAN,parent=name+"axis"))
        nodes.append(line(name+"track",[(x,y+radius+42),(x+radius,y+radius+42)],"#768998",2))


def scene_book():
    scenes=[]
    for i,label in enumerate(LABELS):
        scene={"index":i+1,"name":label,"background":shade("#2d536b","#253246",185,805),
               "nodes":[],"subjects":[]}
        if i==6:
            needle(scene,"northern",270,329,26,86,radius=82)
            needle(scene,"southern",270,621,-26,-86,radius=82)
        else:
            angles=((7,71),(-26,52),(22,0),(7,63),(45,90),(29,89))
            needle(scene,"dip",270,473,*angles[i],limit=i in (3,4,5))
            if i==1:
                for j in range(3):
                    y=231+j*34
                    scene["nodes"].append(line(f"field{j}",[(70,y),(144,y+12),(200,y+34)],"#88bfae",4))
        scenes.append(scene)
    return {"scenes":scenes}
