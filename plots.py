"""Exact state points; connecting paths are illustrative quasi-steady paths.
Carnot reference is between CABINET and ROOM reservoirs, not the refrigerant
saturation temperatures. Plot geometry is never used to calculate a score.
"""
import numpy as np
from matplotlib.figure import Figure
from thermo import props, ideal_cycle
from matplotlib.ticker import FuncFormatter, MaxNLocator, LogLocator, NullFormatter
from display import axis_sci, sci

def cycle_figure(c,lv,selected=None,paths=None):
    fig=Figure(figsize=(6.2,3.8),dpi=100,facecolor='#f3f6fa')
    axes=fig.subplots(1,2)
    try:
        # R134a below critical; endpoints need not include the exact critical point.
        tmin=props('Tmin','',0,'',0,lv.fluid)+.5
        tcrit=props('Tcrit','',0,'',0,lv.fluid)-.2
        ts=np.linspace(max(tmin,220.),tcrit,130)
        dome={q:([props('S','T',t,'Q',q,lv.fluid)/1000 for t in ts],
                  [props('H','T',t,'Q',q,lv.fluid)/1000 for t in ts],
                  [props('P','T',t,'Q',q,lv.fluid)/1000 for t in ts]) for q in (0,1)}
        for q,(s,h,p) in dome.items():
            axes[0].plot(s,ts,color='#9aa9b8',lw=1)
            axes[1].plot(h,p,color='#9aa9b8',lw=1)
        if c.valid:
            def draw(states,label,color,style='-'):
                # Isobars use linearly sampled h; compressor/valve use sampled
                # pressure and h for DISPLAY only (not a solved internal flow field).
                ss,tt,hh,pp=[],[],[],[]
                for i,o in ((1,2),(2,3),(3,4),(4,1)):
                    a,b=states[i],states[o]
                    for u in np.linspace(0,1,35):
                        P=np.exp((1-u)*np.log(a.P)+u*np.log(b.P))
                        h=(1-u)*a.h+u*b.h
                        ss.append(props('S','P',P,'H',h,lv.fluid)/1000)
                        tt.append(props('T','P',P,'H',h,lv.fluid))
                        hh.append(h/1000); pp.append(P/1000)
                axes[0].plot(ss,tt,style,color=color,label=label,lw=1.7)
                axes[1].plot(hh,pp,style,color=color,label=label,lw=1.7)
            draw(ideal_cycle(lv.fluid,c.P_low,c.P_high)['states'],'Ideal vapor compression','#a7b4c2','--')
            if paths:
                data=[p for segment in paths for p in segment]
                axes[0].plot([p[4]/1000 for p in data],[p[3] for p in data],color='#1967b5',label='Your cycle',lw=1.7)
                axes[1].plot([p[2]/1000 for p in data],[p[1]/1000 for p in data],color='#1967b5',label='Your cycle',lw=1.7)
            else:draw(c.states,'Your cycle','#1967b5')
            if selected:
                names=(selected,) if isinstance(selected,str) else selected
                from tracer import sample_paths
                from thermo import COMPONENTS
                selected_paths=paths or sample_paths(c,lv)
                for name in names:
                    segment=selected_paths[COMPONENTS.index(name)]
                    axes[0].plot([p[4]/1000 for p in segment],[p[3] for p in segment],color='#d39432',lw=3,zorder=4)
                    axes[1].plot([p[2]/1000 for p in segment],[p[1]/1000 for p in segment],color='#d39432',lw=3,zorder=4)
            for k,s in c.states.items():
                for ax,x,y in ((axes[0],s.s/1000,s.T),(axes[1],s.h/1000,s.P/1000)):
                    ax.scatter([x],[y],color='#1967b5',s=22,zorder=5)
                    ax.annotate(str(k),(x,y),xytext=(5,5),textcoords='offset points',fontsize=9)
            # Reversible two-phase Carnot construction with equal entropy spans
            # at reservoir temperatures. Both isotherms and isentropes are exact.
            tc,th=lv.T_cabinet,lv.T_ambient
            sa=max(props('S','T',t,'Q',0,lv.fluid) for t in (tc,th))
            sb=min(props('S','T',t,'Q',1,lv.fluid) for t in (tc,th))
            sa,sb=sa+.12*(sb-sa),sb-.12*(sb-sa)
            cr=[]
            for T,s in ((tc,sb),(th,sb),(th,sa),(tc,sa),(tc,sb)):
                cr.append((T,s))
            cs,ch,cp,ct=[],[],[],[]
            for a,b in zip(cr[:-1],cr[1:]):
                for u in np.linspace(0,1,35):
                    T=(1-u)*a[0]+u*b[0]; s=(1-u)*a[1]+u*b[1]
                    cs.append(s/1000); ct.append(T)
                    ch.append(props('H','T',T,'S',s,lv.fluid)/1000)
                    cp.append(props('P','T',T,'S',s,lv.fluid)/1000)
            axes[0].plot(cs,ct,':',color='#bb7b13',label='Carnot at reservoir T',lw=2)
            axes[1].plot(ch,cp,':',color='#bb7b13',label='Carnot at reservoir T',lw=2)
    except (ValueError,ImportError) as err:
        axes[0].text(.03,.5,'Diagram unavailable: '+str(err)[:90],transform=axes[0].transAxes,wrap=True,fontsize=8)
    axes[0].set(xlabel='Entropy [kJ/(kg K)]',ylabel='Temperature [K]',title='T-s diagram')
    axes[1].set(xlabel='Enthalpy [kJ/kg]',ylabel='Pressure [kPa]',title='P-h diagram',yscale='log')
    for ax in axes:
        ax.xaxis.set_major_locator(MaxNLocator(3))
        ax.xaxis.set_major_formatter(FuncFormatter(axis_sci))
        ax.yaxis.set_major_formatter(FuncFormatter(axis_sci))
        if ax is axes[1]:
            ax.yaxis.set_major_locator(LogLocator(base=10,numticks=3))
            ax.yaxis.set_minor_formatter(NullFormatter())
        else: ax.yaxis.set_major_locator(MaxNLocator(3))
        ax.tick_params(labelsize=7)
        ax.set_xlabel(ax.get_xlabel(),fontsize=8)
        ax.set_ylabel(ax.get_ylabel(),fontsize=8)
        ax.set_title(ax.get_title(),fontsize=10,fontweight='bold')
        if c.valid:
            ax.text(.04,.97,f'Your COP / Carnot COP: {100*c.score_raw:.1f}%',transform=ax.transAxes,
                    va='top',fontsize=7,color='#267f6b',bbox=dict(facecolor='white',alpha=.85,edgecolor='none'))
        ax.grid(alpha=.15)
        handles,labels=ax.get_legend_handles_labels()
        if handles: ax.legend(fontsize=6,loc='lower right')
    fig.tight_layout()
    return fig


def add_parcel_markers(fig):
    """One face on each diagram, updated together by the shared parcel clock."""
    from matplotlib.offsetbox import DrawingArea, AnnotationBbox
    from matplotlib.patches import Circle,Arc
    artists=[]
    for ax in fig.axes:
        drawing=DrawingArea(23,23,0,0)
        drawing.add_artist(Circle((11.5,11.5),10.5,facecolor='#fff8dc',edgecolor='#916824',lw=1.5))
        drawing.add_artist(Circle((11.5,11.5),8.5,facecolor='#f6ce69',edgecolor='none'))
        for x in (8,15):drawing.add_artist(Circle((x,13),1,facecolor='#243d4b'))
        drawing.add_artist(Arc((11.5,10.5),7,5,theta1=190,theta2=350,color='#243d4b',lw=1.2))
        marker=AnnotationBbox(drawing,(0,0),frameon=False,pad=0,zorder=12)
        marker.set_visible(False);ax.add_artist(marker);artists.append(marker)
    return artists


def move_parcel_markers(artists,point):
    if point is None:
        for artist in artists:artist.set_visible(False)
        return
    _,P,h,T,s=point
    for artist,xy in zip(artists,((s/1000,T),(h/1000,P/1000))):
        artist.xy=xy;artist.xybox=xy;artist.set_visible(True)


def learning_figure(c,lv,paths):
    """Large beginner views of the same cycle in T-s and P-v coordinates."""
    fig=Figure(figsize=(10.5,5.8),dpi=100,facecolor='#f3f6fa')
    ts_ax,pv_ax=fig.subplots(1,2)
    try:
        tmin=max(props('Tmin','',0,'',0,lv.fluid)+.5,220.)
        tcrit=props('Tcrit','',0,'',0,lv.fluid)-.2
        temperatures=np.linspace(tmin,tcrit,150)
        for q in (0,1):
            entropy=[props('S','T',t,'Q',q,lv.fluid)/1000 for t in temperatures]
            pressure=[props('P','T',t,'Q',q,lv.fluid)/1000 for t in temperatures]
            volume=[1/props('D','T',t,'Q',q,lv.fluid) for t in temperatures]
            ts_ax.plot(entropy,temperatures,color='#8097a3',lw=2)
            pv_ax.plot(volume,pressure,color='#8097a3',lw=2)
        data=[point for segment in paths for point in segment]
        entropy=[p[4]/1000 for p in data];temperature=[p[3] for p in data]
        pressure=[p[1]/1000 for p in data]
        volume=[1/props('D','P',p[1],'H',p[2],lv.fluid) for p in data]
        ts_ax.plot(entropy,temperature,color='#176bb3',lw=3)
        pv_ax.plot(volume,pressure,color='#176bb3',lw=3)
        for number,state in c.states.items():
            v=1/props('D','P',state.P,'H',state.h,lv.fluid)
            for ax,x,y in ((ts_ax,state.s/1000,state.T),(pv_ax,v,state.P/1000)):
                ax.scatter(x,y,s=42,color='#176bb3',zorder=5)
                ax.annotate(str(number),(x,y),xytext=(7,7),textcoords='offset points',fontweight='bold')
        ts_ax.text(.04,.06,'left: liquid   •   under dome: liquid + vapor   •   right: vapor',transform=ts_ax.transAxes,fontsize=9,color='#52646d')
        pv_ax.text(.04,.06,'The same four states, now shown by pressure and volume.',transform=pv_ax.transAxes,fontsize=9,color='#52646d')
    except (ValueError,ImportError) as err:
        ts_ax.text(.05,.5,'Graph unavailable: '+str(err)[:100],transform=ts_ax.transAxes)
    ts_ax.set(xlabel='Entropy [kJ/(kg K)]',ylabel='Temperature [K]',title='T–s DIAGRAM')
    pv_ax.set(xlabel='Specific volume [m³/kg]',ylabel='Pressure [kPa]',title='P–v DIAGRAM',xscale='log',yscale='log')
    for ax in (ts_ax,pv_ax):
        ax.grid(alpha=.2);ax.tick_params(labelsize=9)
        ax.set_title(ax.get_title(),fontsize=15,fontweight='bold',pad=12)
        ax.set_xlabel(ax.get_xlabel(),fontsize=11);ax.set_ylabel(ax.get_ylabel(),fontsize=11)
    fig.suptitle('One refrigerant particle — two ways to see its changing state',fontsize=16,fontweight='bold')
    fig.tight_layout(rect=(0,0,1,.93))
    markers=add_parcel_markers(fig)
    return fig,markers


def move_learning_markers(artists,point,fluid):
    if point is None:
        for artist in artists:artist.set_visible(False)
        return
    _,P,h,T,s=point
    volume=1/props('D','P',P,'H',h,fluid)
    for artist,xy in zip(artists,((s/1000,T),(volume,P/1000))):
        artist.xy=xy;artist.xybox=xy;artist.set_visible(True)
