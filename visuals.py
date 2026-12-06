"""Canvas-native artwork: relative, illustrative motion; no internal CFD solution."""
import math
import sys
FONT='Segoe UI' if sys.platform=='win32' else 'Arial'
from display import sci

INK='#243d4b'; MUTED='#647c86'; MINT='#41bca7'; RED='#d85c62'; BLUE='#418fd2'; PURPLE='#9171c9'
CREAM='#fbfaf6'; LINE='#d9e6e4'
NAMES={'compressor':'Compressor','condenser':'Condenser','valve':'Expansion valve','evaporator':'Evaporator'}
PAIRS={'compressor':(1,2),'condenser':(2,3),'valve':(3,4),'evaporator':(4,1)}

def velocity_color(v,maximum=40.):
    u=min(1.,max(0.,v/max(maximum,1e-9)))
    return '#%02x%02x%02x' % (int(42+113*u),int(185-80*u),int(163+64*u))

def line_particle(cv,points,t,speed,color,r=3):
    lengths=[math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:])]
    total=sum(lengths)
    if total<=0: return
    # Common scaling across all components; zero calculated speed stays still.
    distance=(t*speed*18)%total
    for (x,y),(xx,yy),length in zip(points,points[1:],lengths):
        if distance<=length:
            u=distance/max(length,1e-9); x+=(xx-x)*u; y+=(yy-y)*u
            cv.create_oval(x-r,y-r,x+r,y+r,fill=color,outline=''); return
        distance-=length

def energy_arrow(cv,x,y,xx,yy,rate,maxrate,clock,work=False,label=True):
    if abs(rate)<1e-10:return
    color=PURPLE if work else RED if rate>0 else BLUE
    # Coordinates are supplied outside -> inside. Reverse for energy leaving.
    if rate<0:x,y,xx,yy=xx,yy,x,y
    strength=min(1.,abs(rate)/max(maxrate,1e-9))
    width=1.5+3.5*strength*(.8+.2*math.sin(clock*4))
    cv.create_line(x,y,xx,yy,fill=color,width=width,arrow='last',arrowshape=(8,10,4))
    if label:
        text=('W in' if rate>0 else 'W out') if work else ('Q in' if rate>0 else 'Q out')
        cv.create_text((x+xx)/2+8,(y+yy)/2,text=text,fill=color,anchor='w',font=(FONT,9,'bold'))

def component(cv,name,x,y,w,h,clock=0.,cycle=None,detail=False,selected=False,annotations=True):
    cv.create_rectangle(x,y,x+w,y+h,fill='#eef8f4' if selected else '#ffffff',outline=MINT if selected else LINE,width=2)
    cx=x+w/2; cy=y+h/2
    top=y+12; bottom=y+h-26; left=x+16; right=x+w-16
    if detail: top=y+30;bottom=y+h-48;left=x+32;right=x+w-32
    hh=bottom-top; ww=right-left
    if name=='compressor':
        # Horizontal cylinder with a visibly moving piston and connecting rod.
        cv.create_rectangle(left+ww*.12,top+hh*.12,right-ww*.12,bottom-hh*.12,fill='#e7edf1',outline=INK,width=2)
        stroke=(.5+.5*math.sin(clock*3))*.24
        px=left+ww*(.45+stroke)
        cv.create_rectangle(left+ww*.13,top+hh*.13,px,bottom-hh*.13,fill='#d6f1ed',outline='')
        cv.create_rectangle(px-4,top+hh*.13,px+4,bottom-hh*.13,fill=PURPLE,outline=INK)
        cv.create_line(px+5,cy-8,right,cy-8,fill=INK,width=4)
        if detail and cycle and cycle.valid:
            a,b=(cycle.states[k] for k in PAIRS[name]); maxarea=max(a.A,b.A)
            for xx,s in ((left,a),(right,b)):
                radius=5+17*math.sqrt(s.A/maxarea)
                cv.create_rectangle(xx-10,cy-8-radius,xx+10,cy-8+radius,fill='#b7e7de',outline=INK)
    elif name in ('condenser','evaporator'):
        color='#b8dbe8' if name=='condenser' else '#bfe8db'
        if name=='condenser':
            for j in range(10):
                xx=left+ww*j/10
                cv.create_line(xx,top,xx,bottom,fill='#dde8ee',width=3)
        pts=[]
        for j in range(4):
            yy=top+hh*(.12+j*.24)
            pts.extend(((left if j%2==0 else right,yy),(right if j%2==0 else left,yy)))
        flat=[v for pt in pts for v in pt]
        cv.create_line(*flat,fill=INK,width=10 if detail else 7,joinstyle='round')
        cv.create_line(*flat,fill=color,width=6 if detail else 4,joinstyle='round')
        if detail and cycle and cycle.valid:
            a,b=(cycle.states[k] for k in PAIRS[name])
            def vapor(s):
                if s.x is not None:return s.x
                return 1. if 'vapor' in s.region else 0.
            for k in range(20):
                u=k/19; segment=min(6,int(u*7));portion=u*7-segment
                ax,ay=pts[segment];bx,by=pts[segment+1]
                xx=ax+(bx-ax)*portion;yy=ay+(by-ay)*portion
                vapor_hint=(1-u)*vapor(a)+u*vapor(b)
                rr=1.5+3*vapor_hint
                cv.create_oval(xx-rr,yy-rr,xx+rr,yy+rr,fill='white' if vapor_hint>.25 else '#7fcbb8',outline='#72aaad')
        if name=='condenser':
            fx=right-ww*.1; fy=top+hh*.4; radius=min(ww*.11,hh*.28)
            cv.create_oval(fx-radius,fy-radius,fx+radius,fy+radius,fill=CREAM,outline=INK)
            for j in range(3):
                angle=clock*5+j*2*math.pi/3
                cv.create_line(fx,fy,fx+radius*.8*math.cos(angle),fy+radius*.8*math.sin(angle),fill=BLUE,width=3)
        else:
            # Boiling bubbles are qualitative, not a quality/volume measurement.
            for j in range(8 if detail else 3):
                u=(j/8+clock*.12)%1
                xx=left+ww*(j%4+.5)/4; yy=bottom-u*hh
                r=2+3*u
                cv.create_oval(xx-r,yy-r,xx+r,yy+r,outline=MINT,width=2)
    else:
        cv.create_line(left,cy-8,right,cy-8,fill=INK,width=12 if detail else 7)
        cv.create_polygon(left+ww*.25,top,left+ww*.25,bottom,cx,cy-8,fill='#dfd2ed',outline=PURPLE,width=2)
        cv.create_polygon(right-ww*.25,top,right-ww*.25,bottom,cx,cy-8,fill='#dfd2ed',outline=PURPLE,width=2)
        cv.create_line(cx,top,cx,top-10,fill=INK,width=3)
        cv.create_line(cx-12,top-10,cx+12,top-10,fill=INK,width=3)
        if detail:
            for j in range(8):
                u=(j/8+clock*.25)%1; xx=cx+u*(right-cx)
                yy=cy-8+math.sin(j*3)*10
                cv.create_oval(xx-3,yy-3,xx+3,yy+3,fill='white',outline=MINT)
    cv.create_text(cx,y+h-13,text=NAMES[name],fill=INK,font=(FONT,12 if detail else 10,'bold'))
    if detail and cycle and cycle.valid:
        a,b=(cycle.states[k] for k in PAIRS[name]); maximum=max(s.V for s in cycle.states.values())
        path=[(left,cy-8),(right,cy-8)]
        for j in range(12):
            u=j/11; speed=(1-u)*a.V+u*b.V
            line_particle(cv,path,clock+j*1.3,speed,velocity_color(speed,maximum),3)
        if annotations:cv.create_text(cx,y+14,text=('Inlet → outlet • relative flow / illustrative interior' if w>500 else 'Relative flow • illustrative cutaway'),fill=MUTED,font=(FONT,10))
        if annotations:cv.create_text(left,y+h-35,text=f'{PAIRS[name][0]}  {a.region}',anchor='w',fill=INK,font=(FONT,9))
        if annotations:cv.create_text(right,y+h-35,text=f'{PAIRS[name][1]}  {b.region}',anchor='e',fill=INK,font=(FONT,9))


def loop_geometry(w,h):
    bw=min(164,w*.23);bh=70
    points=[(w*.25,h*.42),(w*.73,h*.42),(w*.73,h*.75),(w*.25,h*.75)]
    boxes={name:(x-bw/2,y-bh/2,x+bw/2,y+bh/2) for name,(x,y) in zip(NAMES,points)}
    c,d,v,e=(boxes[name] for name in NAMES)
    y1=(c[1]+c[3])/2;y2=(e[1]+e[3])/2
    pipes=[[(c[2],y1),(d[0],y1)],
           [(d[2],y1),(w*.94,y1),(w*.94,y2),(v[2],y2)],
           [(v[0],y2),(e[2],y2)],
           [(e[0],y2),(w*.06,y2),(w*.06,y1),(c[0],y1)]]
    return boxes,pipes


def point_on_path(points,u):
    lengths=[math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:])]
    distance=max(0.,min(1.,u))*sum(lengths)
    for a,b,length in zip(points,points[1:],lengths):
        if distance<=length:
            f=distance/max(length,1e-9);return a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1])
        distance-=length
    return points[-1]


def parcel_on_loop(boxes,pipes,index,u):
    name=tuple(NAMES)[index];x,y,xx,yy=boxes[name];cy=(y+yy)/2
    if u>.78:return point_on_path(pipes[index],(u-.78)/.22)
    f=u/.78
    if index<2:return x+f*(xx-x),cy
    return xx-f*(xx-x),cy


def schematic(cv,cycle,clock,selected=None,beginner=False):
    cv.delete('all');w=max(480,cv.winfo_width());h=max(285,cv.winfo_height())
    cv.create_text(18,21,text='R-134a CARRIES THERMAL ENERGY' if beginner else 'R-134a REFRIGERANT LOOP • SSSF',anchor='w',fill=INK,font=(FONT,14 if w>650 else 11,'bold'))
    cv.create_rectangle(18,40,w-18,64,fill='#e2eef2',outline='#8caebd',width=1)
    cv.create_text(w/2,52,text='Double-click any device to look inside' if beginner else 'Click: controls • Double-click: look inside',fill=INK,font=(FONT,9,'bold'))
    boxes,pipes=loop_geometry(w,h)
    maximum=max((s.V for s in cycle.states.values()),default=1.) if cycle and cycle.valid else 1.
    for j,path in enumerate(pipes):
        cv.create_line(*[n for p in path for n in p],fill='#d2e3df',width=10,arrow='last',arrowshape=(12,15,6),joinstyle='round')
        speed=cycle.states[(2,3,4,1)[j]].V if cycle and cycle.valid else 0.
        state=cycle.states[(2,3,4,1)[j]] if cycle and cycle.valid else None
        phase=('mixture' if state and state.x is not None and .001<state.x<.999 else 'liquid' if state and 'liquid' in state.region else 'vapor')
        for k in range(9):
            color=('#4aa7c2' if phase=='liquid' else ('#4aa7c2' if k%2 else '#e8b84f') if phase=='mixture' else '#e8b84f') if beginner else velocity_color(speed,maximum)
            line_particle(cv,path,clock+k*1.2,speed,color)
        x,y=point_on_path(path,.5);cv.create_text(x+8,y-12,text=str((2,3,4,1)[j]),fill=INK,font=(FONT,10,'bold'))
        if beginner:cv.create_text(x+8,y+13,text={'vapor':'GAS','liquid':'LIQUID','mixture':'LIQUID + VAPOR'}[phase],fill=INK,font=(FONT,7,'bold'))
    for name,rect in boxes.items():
        x,y,xx,yy=rect;component(cv,name,x,y,xx-x,yy-y,clock,cycle,selected=selected==name)
    if cycle and cycle.valid:
        maxrate=max(cycle.Q_evap,cycle.Q_cond,cycle.W_in)
        for name,(x,y,xx,yy) in boxes.items():
            center=(x+xx)/2;b=cycle.balances[name];sign=-1 if name in ('compressor','condenser') else 1
            edge=y if sign<0 else yy
            energy_arrow(cv,center-30,edge+sign*20,center-30,edge,b.Q,maxrate,clock,label=not beginner)
            energy_arrow(cv,center+30,edge+sign*20,center+30,edge,-b.W,maxrate,clock,work=True,label=not beginner)
        if beginner:
            c,d,v,e=(boxes[name] for name in NAMES)
            cv.create_text((c[0]+c[2])/2,c[1]-31,text='ELECTRICITY IN',fill=PURPLE,font=(FONT,8,'bold'))
            cv.create_text((d[0]+d[2])/2,d[1]-31,text='HEAT RELEASED TO ROOM',fill=BLUE,font=(FONT,8,'bold'))
            cv.create_text((e[0]+e[2])/2,e[3]+8,text='ABSORBS HEAT FROM FOOD',fill=RED,font=(FONT,8,'bold'))
            cv.create_text(w-18,21,text=f'{sci(cycle.m_dot,"kg/s")} circulating',fill=INK,anchor='e',font=(FONT,9,'bold'))
    cv.create_text(18,h-12,text='Gold bubbles: gas  •  Blue: liquid  •  Gold + blue: liquid-vapor mixture' if beginner else 'Heat: red in / blue out • Work: purple',fill=MUTED,anchor='w',font=(FONT,9))
    if w>650 and not beginner:cv.create_text(w-18,h-12,text='Velocity: teal → violet',fill=MUTED,anchor='e',font=(FONT,9))
    return boxes


def food_character(cv,kind,x,y,size=1.,mood='happy',spoiled=False,decline=0.):
    """Simple vector characters; all coordinates are relative to the food center."""
    def tone(color):
        if color not in ('#dca16b','#b97e50','#edbc87','#cb875e','#f3e3b7','#cae4ed','#e7a18b','#82bc84','#efa3a0'):return color
        u=min(1.,max(0.,decline))*.55
        a=tuple(int(color[k:k+2],16) for k in (1,3,5));b=(180,179,165)
        return '#%02x%02x%02x' % tuple(round((1-u)*aa+u*bb) for aa,bb in zip(a,b))
    def oval(a,b,c,d,fill,outline=INK,width=2):
        return cv.create_oval(x+a*size,y+b*size,x+c*size,y+d*size,fill=tone(fill),outline=outline,width=width)
    def rect(a,b,c,d,fill):
        return cv.create_rectangle(x+a*size,y+b*size,x+c*size,y+d*size,fill=tone(fill),outline=INK,width=2)
    muted='#b0a79c' if spoiled else None
    kind=kind.lower()
    face_y=0;face_fill=muted or '#dca16b'
    if 'turkey' in kind:
        oval(-33,-16,33,23,muted or '#dca16b')
        oval(-39,0,-13,20,muted or '#b97e50');oval(13,0,39,20,muted or '#b97e50')
        for side in (-1,1):
            cv.create_line(x+side*31*size,y+15*size,x+side*41*size,y+22*size,fill='#fbf2d9',width=6)
            oval(side*41-4,18,side*41+4,26,'#fbf2d9',outline='#fbf2d9')
        oval(-35,19,35,26,'#e0e7e7',outline='#758b93',width=1)
    elif 'meat' in kind:
        face_y=2;face_fill=muted or '#c87d65'
        oval(-34,-17,34,24,muted or '#c87d65')
        for dx,dy in ((-19,-7),(2,-10),(17,4),(-7,8)):
            oval(dx-4,dy-3,dx+4,dy+3,'#f3c4b0',outline='#f3c4b0',width=1)
        oval(-37,20,37,28,'#e6d7b7',outline='#8e6a3d',width=2)
    elif 'cheese' in kind:
        face_y=3;face_fill=muted or '#f1c64d'
        cv.create_polygon(x-35*size,y+24*size,x+34*size,y+24*size,x+22*size,y-28*size,
                          fill=muted or '#f1c64d',outline=INK,width=2)
        for dx,dy,r in ((-15,9,5),(9,12,4),(13,-5,5),(-3,-8,3)):
            oval(dx-r,dy-r,dx+r,dy+r,'#d9a92b',outline='#d9a92b',width=1)
    elif 'water' in kind:
        face_y=-3;face_fill='#f7fbfc'
        rect(-20,-26,20,29,muted or '#9fd3e7')
        rect(-8,-36,8,-26,'#d8eef7')
        cv.create_rectangle(x-14*size,y-7*size,x+14*size,y+9*size,fill='#f7fbfc',outline='#4e859d',width=1)
    elif any(k in kind for k in ('soup','stew','rice')):
        face_y=9;face_fill=muted or '#edbc87'
        oval(-32,-14,32,28,muted or '#edbc87');rect(-33,-12,33,5,muted or '#edbc87')
        oval(-33,-21,33,1,'#cb875e' if 'rice' not in kind else '#f3e3b7')
        for j in range(3):oval(-19+j*16,-15,-13+j*16,-9,'#7fba86',outline='#7fba86')
    elif 'drink' in kind or 'milk' in kind:
        face_y=-5;face_fill='#f9f6eb'
        rect(-23,-26,23,28,muted or '#cae4ed')
        cv.create_polygon(x-23*size,y-26*size,x,y-40*size,x+23*size,y-26*size,fill='#f2d4ac',outline=INK,width=2)
        rect(-23,-4,23,13,'#f9f6eb')
    else:
        face_y=3;face_fill=muted or '#e7a18b'
        oval(-27,-24,27,28,muted or '#e7a18b');oval(-8,-37,14,-23,'#82bc84')
        cv.create_line(x,y-24*size,x+4*size,y-33*size,fill=INK,width=2)
    # A clean, same-color face field prevents internal food-detail lines from
    # running through the eyes or mouth. Artwork is a game status indicator,
    # not a safety test.
    cv.create_oval(x-15*size,y+(face_y-9)*size,x+15*size,y+(face_y+13)*size,
                   fill=tone(face_fill),outline='')
    for dx in (-7,7):oval(dx-1.5,face_y-2,dx+1.5,face_y+2,INK,outline=INK,width=1)
    if mood=='happy':
        cv.create_arc(x-6*size,y+(face_y-1)*size,x+6*size,y+(face_y+10)*size,start=190,extent=160,style='arc',outline=INK,width=2)
    elif mood=='worried':
        cv.create_line(x-5*size,y+(face_y+8)*size,x+5*size,y+(face_y+8)*size,fill=INK,width=2)
    else:
        cv.create_arc(x-6*size,y+(face_y+6)*size,x+6*size,y+(face_y+16)*size,start=10,extent=160,style='arc',outline=INK,width=2)
    if spoiled:
        for j in range(3):oval(-21+j*17,-16,-16+j*17,-11,'#889b72',outline='#889b72',width=1)
