"""American lobster molting, with an intact empty shell and a separate soft animal."""
from lockstitch_rig import line, shade, shape, track

BEATS=("hook","shell","water","split","exit","expand","harden")
LABELS=("Out of its old shell","An outer skeleton","Water and pressure","The shell opens",
        "The lobster backs out","The soft body expands","The new shell hardens")
HARD="#866354"
SOFT="#e1a984"
HUSK="#a27e68"
WATER="#8cd9de"


def lobster(scene,name,x,y,*,size=.85,paint=HARD,keys=None,husk=False):
    nodes=scene["nodes"]
    body={"id":name,"kind":"g","at":[x,y,0,size,size]}
    if keys:
        body["keys"]=keys
    nodes.append(body)
    for side in (-1,1):
        for j in range(4):
            py=-25+j*19
            nodes.append(line(f"{name}leg{side}_{j}",[(side*29,py),(side*(61+j*3),py-10),
                                                       (side*(86-j*4),py+12)],paint,9,parent=name))
        nodes.append(line(f"{name}antenna{side}",[(side*14,-64),(side*42,-102),(side*58,-143)],paint,4,parent=name))
        nodes.append(line(f"{name}arm{side}",[(side*27,-35),(side*61,-58),(side*84,-83)],paint,16,parent=name))
        claw=[(side*64,-85),(side*64,-113),(side*83,-140),(side*91,-111),
              (side*105,-132),(side*108,-102),(side*96,-80),(side*78,-74)]
        nodes.append(shape(f"{name}claw{side}","p",0,0,[v for p in claw for v in p],paint,parent=name))
    nodes.append(shape(name+"body","e",0,-10,[41,61],paint,parent=name))
    if husk:
        nodes.append(shape(name+"cavity","e",0,10,[29,24],"#3f4a59",parent=name))
    else:
        nodes.append(shape(name+"reflection","e",-13,-18,[8,36],"#f5c6a64e",parent=name))
        for side in (-1,1):
            nodes.append(shape(f"{name}eye{side}","e",side*18,-63,[6,5],"#142534",parent=name))
    for j in range(4):
        ry=34-j*3
        nodes.append(shape(f"{name}tail{j}","e",0,54+j*16,[ry,19],paint,parent=name))
        nodes.append(line(f"{name}segment{j}",[(-ry+4,57+j*16),(0,63+j*16),(ry-4,57+j*16)],
                          "#493d4a",2,parent=name))
    nodes.append(shape(name+"fan","p",0,0,[-22,103,-45,138,-34,149,0,140,
                                          34,149,45,138,22,103],paint,parent=name))
    scene["subjects"].append(name)


def translate(begin,end):
    return track([(0,begin),(.19,begin),(.83,end),(1,end)])


def scene_book():
    scenes=[]
    for i,label in enumerate(LABELS):
        scene={"index":i+1,"name":label,"background":shade("#23596a","#18374b",180,795),
               "nodes":[],"subjects":[]}
        nodes=scene["nodes"]
        nodes.append(shape("sand","r",270,822,[540,250],shade("#7f8278","#55696c",-125,125)))
        for j,(x,y) in enumerate(((45,680),(127,719),(404,691),(494,722))):
            nodes.append(shape(f"pebble{j}","e",x,y,[17+j*3,8],"#77918a"))
        if i in (0,4):
            lobster(scene,"empty",237,398,paint=HUSK,husk=True)
            lobster(scene,"animal",237,427,size=.83,paint=SOFT,
                    keys={"y":translate(427,565),"x":track([(0,237),(.46,237),(.85,396),(1,396)])})
        elif i in (2,5):
            size=translate(.77,1.01)
            lobster(scene,"expanding",270,477,paint=SOFT,keys={"sx":size,"sy":size})
            for j,(x,y) in enumerate(((109,405),(423,409),(118,527),(408,556))):
                nodes.append(shape(f"water{j}","e",x,y,[7,7],WATER,
                                   keys={"x":translate(x,270+.42*(x-270)),
                                         "y":translate(y,477+.42*(y-477)),
                                         "o":track([(0,1),(.7,1),(1,0)])}))
        elif i==3:
            lobster(scene,"shell",270,477,paint=HUSK,keys={"a":translate(-9,6)})
            nodes.append(shape("seam","p",270,520,[-34,-2,-15,0,3,-4,17,-2,34,-4,
                                                    27,6,2,10,-20,8], "#ebdbaf",
                               keys={"sy":translate(.07,1.18)}))
            scene["subjects"].append("seam")
        else:
            lobster(scene,"body",272,478,paint=SOFT if i==6 else HARD,
                    keys={"a":translate(-10,10)})
            if i==6:
                lobster(scene,"newShell",272,478,paint=HARD,
                        keys={"a":translate(-10,10),"o":translate(0,1)})
        scenes.append(scene)
    return {"scenes":scenes}
