"""Capstan top view, lever comparison and cable lift."""
import math

from lockstitch_rig import line, shade, shape, track

BEATS = ("hook", "crew", "leverage", "grip", "messenger", "lift", "payoff")
LABELS = ("Haul without lifting by hand", "Walk the bars", "Long arm, short drum",
          "The turns grip", "Messenger and cable", "Anchor rises", "The tradeoff")
WOOD = "#b98559"
ROPE = "#ffd38a"
CABLE = "#89d3dd"
DARK = "#172837"


def rotation(name, x, y, end, *, parent=None):
    node = {"id": name, "kind": "g", "at": [x,y],
            "keys": {"a": [[0,0],[1,end]]}}
    if parent:
        node["parent"] = parent
    return node


def drum(scene, *, name="drum", x=270, y=467, lever=146, crew=True, speed=170, radius=46):
    nodes = scene["nodes"]
    nodes.append(shape(name+"shoe", "e",x,y,[radius+19,radius+19],"#473f45"))
    nodes.append(rotation(name,x,y,speed))
    nodes.append(shape(name+"body", "e",0,0,[radius,radius],shade("#be8d67","#6e4e45",-radius,radius),parent=name))
    nodes.append(shape(name+"rim", "e",0,0,[radius-5,radius-5],"#e0b989",edge=True,width=4,parent=name))
    for j, angle in enumerate((0,90,180,270)):
        arm = name+f"arm{j}"
        nodes.append({"id":arm,"kind":"g","at":[0,0,angle],"parent":name})
        nodes.append(shape(arm+"bar","r",(lever+16)/2,0,[lever-16,11],WOOD,parent=arm))
        if crew:
            nodes.extend([
                shape(arm+"torso","e",lever-13,18,[12,20],"#527d99",parent=arm),
                shape(arm+"head","e",lever-12,6,[8,8],"#ecd0a2",parent=arm),
                shape(arm+"left","e",lever-21,31,[5,10],"#203f5a",parent=arm,
                      keys={"y":track([(0,31),(.22,39),(.48,31),(.72,39),(1,31)])}),
                shape(arm+"right","e",lever-6,36,[5,10],"#203f5a",parent=arm,
                      keys={"y":track([(0,36),(.22,30),(.48,36),(.72,30),(1,36)])}),
                line(arm+"arm",[(lever-20,18),(lever-25,1)],"#ecd0a2",5,parent=arm),
            ])
    scene["subjects"].append(name)


def rope_run(scene, *, name, start, end, color, travel):
    nodes = scene["nodes"]
    x0,y0 = start
    x1,y1 = end
    nodes.append(line(name+"rope",[start,end],color,11))
    length = math.dist(start,end)
    if abs(travel) >= length:
        raise ValueError("Rope witness mark would leave its span")
    # Witness marks stay on the span and travel with its material, not the pulley.
    for i, fraction in enumerate((.22,.43,.66) if travel > 0 else (.34,.57,.78)):
        span = travel/length
        a, b = fraction, fraction+span
        if not 0 <= b <= 1:
            continue
        positions = [(x0+(x1-x0)*t,y0+(y1-y0)*t) for t in (a,b)]
        nodes.append(shape(name+f"mark{i}","e",*positions[0],[5,5],DARK,
                           keys={k:[[0,positions[0][j]],[1,positions[1][j]]]
                                 for j,k in enumerate(("x","y"))}))


def hoist(scene):
    nodes = scene["nodes"]
    nodes.extend([
        shape("hull","p",0,0,[69,265,460,265,449,354,225,363,184,436,82,436],
              shade("#ab8059","#694a41",250,445)),
        shape("rail","r",265,268,[400,17],"#c39766"),
        shape("sea","r",270,607,[540,366],shade("#2c6b80","#182f54",-180,180)),
        shape("slot","e",351,359,[14,10],"#282f35"),
        {"id":"anchor","kind":"g","at":[351,684],"keys":{"y":track([(0,684),(.86,479),(1,479)])}},
        line("anchorShank",[(0,-52),(0,24)],"#a9c6ce",13,parent="anchor"),
        line("anchorStock",[(-26,-24),(26,-24)],"#a9c6ce",10,parent="anchor"),
        line("anchorFlukes",[(-49,-1),(-32,22),(0,29),(32,22),(49,-1)],"#a9c6ce",13,parent="anchor"),
        {"id":"hawse","kind":"g","at":[351,359]},
    ])
    scene["links"].append({"from":{"id":"hawse"},"to":{"id":"anchor","point":[0,-52]},
                           "layer":"front","color":CABLE,"width":8})
    scene["subjects"].append("anchor")


def scene_book():
    scenes = []
    for index,label in enumerate(LABELS,1):
        scene = {"index":index,"name":label,"background":shade("#354b59","#182437",180,855),
                 "nodes":[],"links":[],"subjects":[]}
        if index in (1,6):
            hoist(scene)
        elif index in (3,7):
            drum(scene,name="long",y=347,lever=136,crew=False,speed=130)
            drum(scene,name="short",y=624,lever=87,crew=False,speed=130)
        else:
            nodes = scene["nodes"]
            nodes.append(shape("deck","r",270,470,[461,488],shade("#af815c","#765544",-244,244)))
            for j in range(8):
                y=251+j*60
                nodes.append(line(f"board{j}",[(45,y),(495,y)],"#593d38",2))
            if index in (4,5):
                for rad in (47,52,57):
                    nodes.append(shape(f"wrap{rad}","e",270,467,[rad,rad],ROPE,edge=True,width=4))
                rope_run(scene,name="messenger",start=(88,409),end=(270,409),color=ROPE,travel=49)
                if index == 5:
                    rope_run(scene,name="heavy",start=(90,380),end=(270,380),color=CABLE,travel=49)
                    for j in range(3):
                        x=119+j*48
                        nodes.append(shape(f"lash{j}","r",x,394,[7,28],"#f6ead7",
                                           keys={"x":[[0,x],[1,x+49]]}))
            drum(scene,crew=index == 2, lever=154)
        scenes.append(scene)
    return {"scenes":scenes}
