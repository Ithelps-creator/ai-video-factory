"""Ginkgo leaf senescence, pigment comparison and leaf drop."""
import math

from lockstitch_rig import line, shade, shape, track

BEATS = ("hook", "green", "season", "breakdown", "yellow", "drop", "payoff")
LABELS = ("The color was there", "A green leaf in summer", "The season turns",
          "Chlorophyll breaks down", "Yellow becomes visible", "The leaf separates", "Same leaf, different balance")
GOLD = shade("#ffe080","#c8872c",-146,0)
GREEN = shade("#8ac16b","#2b6b56",-145,0)


def outline():
    fan = []
    for j in range(31):
        angle=math.radians(215+j*110/30)
        radius=145*(1-.10*math.exp(-((j-15)/2.7)**2))
        fan.extend((radius*math.cos(angle),radius*math.sin(angle)))
    return [0,0,*fan]


def leaf(scene,name,x,y,*,size=1,change=None,fall=False,gold=False,angle=0):
    nodes=scene["nodes"]
    motion={"a":track([(0,angle-8),(.56,angle+6),(1,angle+2)])}
    if fall:
        motion={"a":track([(0,angle),(.2,angle),(1,angle+74)]),
                "x":track([(0,x),(.2,x),(1,x+65)]),
                "y":track([(0,y),(.2,y),(1,y+202)])}
    nodes.append({"id":name,"kind":"g","at":[x,y,angle,size,size],"keys":motion})
    nodes.append(shape(name+"blade","p",0,0,outline(),GOLD if change or gold else GREEN,parent=name))
    if change:
        nodes.append(shape(name+"green","p",0,0,outline(),GREEN,parent=name,keys={"o":track(change)}))
    nodes.append(line(name+"petiole",[(0,0),(-9,43),(-20,68)],"#d2a85e",5,parent=name))
    for j in range(9):
        a=math.radians(217+j*13)
        nodes.append(line(name+f"vein{j}",[(0,0),(57*math.cos(a),57*math.sin(a)),
                                          (129*math.cos(a),129*math.sin(a))],
                          "#f8e7ad72",2,parent=name))
    scene["subjects"].append(name)


def pigments(scene,degrade):
    nodes=scene["nodes"]
    for j in range(8):
        x=125+(j%4)*97
        y=405+(j//4)*112
        nodes.append(shape(f"cell{j}","r",x,y,[87,101],shade("#43586a","#293949",-51,51)))
        nodes.append(shape(f"yellow{j}","e",x+16,y+18,[15,11],"#f7cf67"))
        delay=.12+(j%4)*.08
        values=[(0,1),(delay,1),(.85,.19),(1,.19)] if degrade else [(0,.8),(.55,1),(1,.9)]
        painted=f"chlorophyll{j}"
        props={"sx":track(values),"sy":track(values)}
        if degrade:
            props["o"]=track([(0,1),(delay,1),(.85,.12),(1,.12)])
        nodes.append(shape(painted,"e",x-9,y-10,[28,24],"#5caa73",keys=props))
        if j in (0,2,5,7):
            scene["subjects"].append(painted)


def scene_book():
    scenes=[]
    for i,label in enumerate(LABELS):
        scene={"index":i+1,"name":label,"background":shade("#394857","#202d48",155,800),
               "nodes":[],"subjects":[]}
        if i in (1,3):
            pigments(scene,degrade=i==3)
        elif i==6:
            leaf(scene,"summer",174,471,size=.88,angle=-17)
            leaf(scene,"autumn",386,620,size=.94,gold=True,angle=20)
        elif i==5:
            scene["nodes"].append(line("branch",[(65,478),(273,518),(476,484)],"#977566",14))
            leaf(scene,"fallen",292,450,size=1.15,gold=True,fall=True)
        else:
            scene["nodes"].append(line("branch",[(32,615),(267,603),(500,638)],"#977566",14))
            changes={0:[(0,1),(.24,1),(.88,0),(1,0)],
                     2:[(0,1),(.3,1),(.85,.55),(1,.55)],
                     4:[(0,.58),(.16,.58),(.86,0),(1,0)]}
            leaf(scene,"canopy",287,511,size=1.38,change=changes[i])
        scenes.append(scene)
    return {"scenes":scenes}
