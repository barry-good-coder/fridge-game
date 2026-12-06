"""A synchronized representative parcel. Timing and interior paths are illustrative.
Endpoint velocities shape the within-device motion; minimum display durations
keep fast devices trackable. Animation seconds are not food-simulation seconds.
"""
from dataclasses import dataclass
import math
from thermo import COMPONENTS, props

PAIRS=((1,2),(2,3),(3,4),(4,1))


def sample_paths(cycle,level,count=65):
    if not cycle.valid:return ()
    paths=[]
    for i,o in PAIRS:
        a,b=cycle.states[i],cycle.states[o];path=[]
        for j in range(count):
            u=j/(count-1)
            P=math.exp((1-u)*math.log(a.P)+u*math.log(b.P));h=(1-u)*a.h+u*b.h
            # Endpoints are exactly the solved shared states.
            T=(a.T if j==0 else b.T if j==count-1 else props('T','P',P,'H',h,level.fluid))
            s=(a.s if j==0 else b.s if j==count-1 else props('S','P',P,'H',h,level.fluid))
            path.append((u,P,h,T,s))
        paths.append(tuple(path))
    return tuple(paths)


def path_point(paths,index,u):
    path=paths[index];x=max(0.,min(1.,u))*(len(path)-1)
    j=min(len(path)-2,int(x));f=x-j
    return tuple((1-f)*a+f*b for a,b in zip(path[j],path[j+1]))


@dataclass
class Parcel:
    device: int=0
    fraction: float=0.
    laps: int=0
    paused: bool=False
    speed: float=1.
    stop_after_lap: bool=False
    loop_device: int | None=None

    def reset(self,device=0):
        self.device=device;self.fraction=0.;self.laps=0;self.stop_after_lap=False
    def follow_lap(self):
        self.loop_device=None;self.reset();self.paused=False;self.stop_after_lap=True
    def durations(self,cycle):
        # Assumed relative path lengths. Not measured hardware dimensions.
        lengths=(1.,3.,.15,3.)
        weights=[math.sqrt(length/max(.001,(cycle.states[i].V+cycle.states[o].V)/2))
                 for length,(i,o) in zip(lengths,PAIRS)]
        total=sum(weights)
        return tuple(2.+8.*v/total for v in weights)  # 16 s/lap at normal playback
    def advance(self,dt,cycle):
        if self.paused or not cycle.valid or dt<=0:return
        remaining=dt*self.speed;durations=self.durations(cycle)
        while remaining>1e-10:
            d=durations[self.device];left=(1-self.fraction)*d
            if remaining<left:
                self.fraction+=remaining/d;break
            remaining-=left;self.fraction=0.
            if self.loop_device is not None:
                self.device=self.loop_device;continue
            self.device=(self.device+1)%4
            if self.device==0:
                self.laps+=1
                if self.stop_after_lap:self.paused=True;self.stop_after_lap=False;break
    def position(self,cycle):
        # Inverse of the travel-time integral for a linear positive V(u).
        i,o=PAIRS[self.device];a=max(.001,cycle.states[i].V);b=max(.001,cycle.states[o].V)
        if abs(b-a)<1e-8*max(a,b):return self.fraction
        return min(1.,max(0.,a*math.expm1(self.fraction*math.log(b/a))/(b-a)))
