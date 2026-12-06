"""Adjacent-device control volumes and classroom-style diagrams."""
from dataclasses import dataclass
from thermo import COMPONENTS
from display import sci
from visuals import component,energy_arrow,NAMES,PAIRS,INK,MUTED,MINT,RED,BLUE,PURPLE,CREAM,FONT


def contiguous(groups):
    groups=tuple(groups)
    return (1<=len(groups)<=4 and len(set(groups))==len(groups) and
            all(name in COMPONENTS for name in groups) and
            all(COMPONENTS[(COMPONENTS.index(a)+1)%4]==b for a,b in zip(groups,groups[1:])))


def choices():
    return tuple(tuple(COMPONENTS[(start+j)%4] for j in range(size))
                 for size in (1,2,3) for start in range(4))+(COMPONENTS,)


def label(group):
    return 'Whole cycle' if len(group)==4 else ' + '.join(NAMES[n] for n in group)


@dataclass(frozen=True)
class VolumeBalance:
    devices: tuple
    inlet: int | None
    outlet: int | None
    Q: float
    W: float
    enthalpy: float
    kinetic: float
    potential: float
    @property
    def residual(self):return self.Q-self.W-self.enthalpy-self.kinetic-self.potential


def balance(cycle,group):
    group=tuple(group)
    if not contiguous(group):raise ValueError('Choose a contiguous group in refrigerant flow order')
    parts=[cycle.balances[n] for n in group]
    return VolumeBalance(group,parts[0].inlet if len(group)<4 else None,
                         parts[-1].outlet if len(group)<4 else None,
                         *(sum(getattr(b,k) for b in parts) for k in ('Q','W','enthalpy','kinetic','potential')))


def parcel_phase(cycle,device,u):
    inlet=(1,2,3,4)[device];outlet=(2,3,4,1)[device]
    state=cycle.states[outlet if u>.39 else inlet]
    if state.x is not None and .001<state.x<.999:return 'mixture'
    if 'liquid' in state.region:return 'liquid'
    return 'vapor'

def avatar(cv,x,y,r=12,tag='parcel',phase='vapor'):
    cv.create_oval(x-r-3,y-r-3,x+r+3,y+r+3,fill='#fff8dc',outline='#b27825',width=2,tags=tag)
    if phase=='liquid':
        cv.create_oval(x-r,y-r,x+r,y+r,fill='#67bfd2',outline='#276f87',width=1,tags=tag)
        cv.create_polygon(x,y-r-7,x-r*.38,y-r*.2,x+r*.38,y-r*.2,fill='#67bfd2',outline='#276f87',tags=tag)
    elif phase=='mixture':
        cv.create_oval(x-r,y-r,x+r,y+r,fill='#67bfd2',outline='#72582d',width=1,tags=tag)
        cv.create_arc(x-r,y-r,x+r,y+r,start=90,extent=180,style='pieslice',fill='#f6ce69',outline='',tags=tag)
        for dx,dy in ((-.42,-.48),(.36,-.35),(.48,.28)):
            cv.create_oval(x+r*dx-2,y+r*dy-2,x+r*dx+2,y+r*dy+2,fill='#fff8dc',outline='#276f87',tags=tag)
    else:
        cv.create_oval(x-r,y-r,x+r,y+r,fill='#f6ce69',outline='#72582d',width=1,tags=tag)
        for dx,dy in ((-.72,-.65),(.65,-.58),(.78,.42)):
            cv.create_oval(x+r*dx-2,y+r*dy-2,x+r*dx+2,y+r*dy+2,fill='#fff8dc',outline='#b27825',tags=tag)
    for dx in (-.32,.32):
        cv.create_oval(x+r*dx-1.3,y-r*.15-1.3,x+r*dx+1.3,y-r*.15+1.3,fill=INK,outline='',tags=tag)
    cv.create_arc(x-r*.36,y-r*.1,x+r*.36,y+r*.5,start=190,extent=160,style='arc',outline=INK,width=1.5,tags=tag)


def port_text(cycle,state):
    s=cycle.states[state]
    return (f'P = {sci(s.P/1000,"kPa")}\nT = {sci(s.T,"K")}\nṁ = {sci(cycle.m_dot,"kg/s")}\n'
            f'V = {sci(s.V,"m/s")}\nz = {sci(s.z,"m")}\n{s.region}')


def draw(cv,cycle,level,group,clock,parcel=None,engineering=True):
    cv.delete('all');w=max(480,cv.winfo_width());h=max(260,cv.winfo_height());group=tuple(group)
    if not cycle.valid:
        cv.create_text(w/2,h/2,text='Adjust the design to obtain valid refrigerant states.\nThe parcel is paused until a property solution is available.',fill=MUTED,justify='center',font=(FONT,12));return
    b=balance(cycle,group)
    if len(group)==4:
        from visuals import schematic,loop_geometry,parcel_on_loop
        boxes=schematic(cv,cycle,clock)
        cv.create_rectangle(7,74,w-7,h-24,outline='#7d9a8f',dash=(6,4),width=2)
        cv.create_text(w/2,h*.58,text='CLOSED CONTROL VOLUME\nNo external mass-flow ports',fill=MUTED,font=(FONT,9),justify='center')
        if parcel:
            idx,u=parcel;_,pipes=loop_geometry(w,h);x,y=parcel_on_loop(boxes,pipes,idx,u)
            avatar(cv,x,y,10,phase=parcel_phase(cycle,idx,u))
        return
    cy=h*.47;left=160 if w<800 else 180;right=w-left;span=right-left
    cv.create_rectangle(left-15,43,right+15,h-55,outline='#7d9a8f',dash=(6,4),width=2)
    cv.create_text(w/2,28,text='REFRIGERANT CONTROL VOLUME • SSSF',fill=INK,font=(FONT,10,'bold'))
    cw=min(230,span/max(1,len(group))*.73);ch=min(132,h*.36)
    centers=[left+span*(j+.5)/len(group) for j in range(len(group))]
    ends=[]
    for name,x in zip(group,centers):
        component(cv,name,x-cw/2,cy-ch/2,cw,ch,clock,cycle,detail=True,selected=True,annotations=False)
        ends.append((x-cw/2,x+cw/2))
        local=cycle.balances[name]
        mx=max(cycle.Q_evap,cycle.Q_cond,cycle.W_in)
        energy_arrow(cv,x-cw*.22,48,x-cw*.22,cy-ch/2,local.Q,mx,clock,label=False)
        energy_arrow(cv,x+cw*.22,48,x+cw*.22,cy-ch/2,-local.W,mx,clock,work=True,label=False)
        qlabel=('Q̇ in ' if local.Q>0 else 'Q̇ out ' if local.Q<0 else 'Q̇ = ')+(sci(abs(local.Q),'W') if engineering or not local.Q else '')
        wlabel=('Ẇ in ' if local.W<0 else 'Ẇ out ' if local.W>0 else 'Ẇ = ')+(sci(abs(local.W),'W') if engineering or not local.W else '')
        cv.create_text(x,65,text=qlabel,fill=RED if local.Q>0 else BLUE if local.Q<0 else MUTED,font=(FONT,8,'bold'))
        cv.create_text(x,h-73,text=wlabel,fill=PURPLE if local.W else MUTED,font=(FONT,8,'bold'))
    cv.create_line(25,cy,ends[0][0],cy,fill=INK,width=2,arrow='last')
    cv.create_line(ends[-1][1],cy,w-25,cy,fill=INK,width=2,arrow='last')
    cv.create_text(25,cy-22,text=f'INLET • STATE {b.inlet}',anchor='w',fill=INK,font=(FONT,9,'bold'))
    cv.create_text(w-25,cy-22,text=f'OUTLET • STATE {b.outlet}',anchor='e',fill=INK,font=(FONT,9,'bold'))
    cv.create_text(18,cy+20,text=port_text(cycle,b.inlet) if engineering else cycle.states[b.inlet].region+'\n\nShared mass flow ṁ',anchor='nw',fill=INK,font=(FONT,9))
    cv.create_text(w-170,cy+20,text=port_text(cycle,b.outlet) if engineering else cycle.states[b.outlet].region+'\n\nShared mass flow ṁ',anchor='nw',fill=INK,font=(FONT,9))
    for j,((_,xx),(xxx,_)) in enumerate(zip(ends,ends[1:])):
        cv.create_line(xx,cy,xxx,cy,fill=MINT,width=3,arrow='last')
        cv.create_text((xx+xxx)/2,cy-16,text=f'{PAIRS[group[j]][1]}',fill=MUTED,font=(FONT,9,'bold'))
    if parcel:
        idx,u=parcel;name=COMPONENTS[idx]
        if name in group:
            j=group.index(name);a,o=ends[j]
            if u<=.78:avatar(cv,a+12+(u/.78)*(o-a-24),cy-8,11,phase=parcel_phase(cycle,idx,u))
            else:
                target=ends[j+1][0] if j+1<len(ends) else w-25
                avatar(cv,o+(target-o)*(u-.78)/.22,cy,11,phase=parcel_phase(cycle,idx,u))
        else:cv.create_text(w/2,h-36,text=f'Your parcel is currently in the {NAMES[name].lower()}.',fill=MUTED,font=(FONT,9))
    cv.create_text(w/2,h-16,text='Internal connections cancel when the control volumes are combined.' if len(group)>1 else 'Endpoint values are calculated; the interior animation is illustrative.',fill=MUTED,font=(FONT,9))
