"""What The Fridge — guided refrigeration design, execution and review.
Python/Tk desktop application. No test-fluid fallback is enabled in normal play.
"""
import math
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk,messagebox
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from types import SimpleNamespace
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from engine_ui import DashboardTools as Dashboard,HELP,FONT
from thermo import COMPONENTS,solve_cycle
from levels import make_learning_level,design_for,equipment_cost
from food import FoodRun
from scoring import evaluate
from plots import cycle_figure,add_parcel_markers,move_parcel_markers,learning_figure,move_learning_markers
from tracer import Parcel,sample_paths,path_point
from learning import goal_status
from onboarding import OnboardingSession,calculate
from charcuterie import CharcuterieSession
from component_rounds import ComponentRoundSession,ROUND_SPECS
import control_volume as cvmodel
from display import sci,parse_number
from visuals import loop_geometry,parcel_on_loop,schematic,food_character,NAMES,INK,MUTED,MINT,RED,BLUE,PURPLE,CREAM,LINE

MASS_FLOW_COLOR='#e87522'
TARGET_COLOR='#21865f'
HOT_COLOR='#cf3f3f'
LIQUID_COLOR='#3f8fc4'
MIXTURE_COLOR='#69bfae'
VAPOR_COLOR='#f2cf67'
SUPERHEATED_COLOR='#e87522'

QUALITATIVE={
 'm_dot':('Less refrigerant per second','More refrigerant per second'),
 'A_in':('Narrower inlet','Wider inlet'),
 'A_out':('Narrower outlet','Wider outlet'),
 'T_cond':('Lower condensing temperature','Higher condensing temperature'),
 'dP_valve':('Smaller pressure drop','Larger pressure drop')}
PURPOSE={
 'compressor':'Add shaft work to raise the vapor pressure.',
 'condenser':'Release heat from the refrigerant to the room.',
 'valve':'Lower pressure through a restriction; no shaft work is exchanged.',
 'evaporator':'Absorb heat from the food cabinet as the refrigerant boils.'}
LESSONS={
 'compressor':'Try changing a port width. A narrower port raises velocity for the same mass flow and state. Watch the kinetic-energy term highlight.',
 'condenser':'Explore lower and higher condensing temperatures. The pressure and enthalpies change with this setting.',
 'valve':'Explore a smaller or larger pressure drop. This sets the low-side pressure and changes the downstream fluid state.',
 'evaporator':'Choose a cooling package. Larger capacity can handle more food, but costs more and may need a different global mass flow.'}

class App(Dashboard):
    TITLE_ENTRIES = ('New Game','Acknowledgements on AI')

    def __init__(self,root,show_intro=True):
        self.root=root;root.title('What The Fridge | AME 310')
        width=min(1460,max(1100,root.winfo_screenwidth()-60));height=min(960,max(680,root.winfo_screenheight()-90))
        root.geometry(f'{width}x{height}');root.minsize(1100,min(760,height));root.configure(bg=CREAM)
        style=ttk.Style(root);style.theme_use('clam')
        style.configure('TFrame',background=CREAM);style.configure('TLabel',background=CREAM,foreground=INK,font=(FONT,10))
        style.configure('TButton',padding=7,font=(FONT,10));style.configure('Title.TLabel',font=(FONT,13,'bold'))
        style.configure('Accent.TButton',background='#d6eee5',foreground=INK)
        style.configure('Explorer.TButton',background='#ef7622',foreground='#fffdf9',font=(FONT,11,'bold'),padding=(12,10))
        style.map('Explorer.TButton',background=[('active','#d95f0f'),('pressed','#bd4c08')],foreground=[('active','#fffdf9')])
        style.configure('TitlePrimary.TButton',background='#bfe4d5',foreground=INK,font=(FONT,13,'bold'),padding=(18,13),borderwidth=3,relief='raised')
        style.map('TitlePrimary.TButton',background=[('active','#9fd6c1'),('pressed','#86c7ad')])
        style.configure('TitleSecondary.TButton',background='#f3edfa',foreground=INK,font=(FONT,11,'bold'),padding=(15,10),borderwidth=2,relief='raised')
        style.map('TitleSecondary.TButton',background=[('active','#ded0ef'),('pressed','#cbb6e5')])
        style.configure('TestFridge.TButton',background='#bfe4d5',foreground=INK,font=(FONT,14,'bold'),
                        padding=(20,12),borderwidth=5,relief='raised')
        style.map('TestFridge.TButton',background=[('active','#9fd6c1'),('pressed','#86c7ad')])
        style.configure('CharTest.TButton',background='#bfe4d5',foreground=INK,font=(FONT,15,'bold'),
                        padding=(34,17),borderwidth=6,relief='raised')
        style.map('CharTest.TButton',background=[('active','#9fd6c1'),('pressed','#86c7ad')],
                  relief=[('pressed','sunken'),('!pressed','raised')])
        style.configure('Callout.TButton',background='#fff8cf',foreground=INK,font=(FONT,11,'bold'),
                        padding=(14,9),borderwidth=3,relief='raised')
        style.configure('Graphs.TButton',background='#8b5cc7',foreground='#fffdf9',font=(FONT,13,'bold'),
                        padding=(22,12),borderwidth=5,relief='raised')
        style.map('Graphs.TButton',background=[('active','#7448b2'),('pressed','#653d9e')],
                  relief=[('pressed','sunken'),('!pressed','raised')])
        style.configure('Speed.TButton',background='#4e859d',foreground='#fffdf9',font=(FONT,12,'bold'),
                        padding=(10,6),borderwidth=3,relief='raised')
        style.map('Speed.TButton',background=[('active','#3e7188'),('pressed','#315d72')],
                  foreground=[('active','#fffdf9'),('pressed','#fffdf9')])
        style.configure('PrimaryContinue.TButton',background='#bfe4d5',foreground=INK,font=(FONT,16,'bold'),padding=(18,12))
        style.configure('SecondaryRetry.TButton',background='#e7eceb',foreground=MUTED,font=(FONT,9),padding=(7,4))
        self.pool=ThreadPoolExecutor(max_workers=1)
        self.level1_complete=False
        self.screen='title';self.stage='guide';self.unlocked=False;self.guide_index=0;self.visited=set()
        self.running=False;self.run=None;self.base_run=None;self.future=None;self.phase='design';self.last_eval=None
        self.controls={};self.widgets=[];self.groups={};self.focus=None;self.selected=None;self.selected_key=None
        self.focuswin=None;self.tooltip=None;self.hovered=None;self.drag=None;self.dragxy=None;self.intro=None
        self.kind=tk.StringVar(value='level1');self.capacity=tk.StringVar(value='small');self.speed=tk.DoubleVar(value=120.);self.speed_multiplier=tk.DoubleVar(value=1.)
        self.engineering=tk.BooleanVar(value=False);self.internal_states=tk.BooleanVar(value=False)
        self.status=tk.StringVar();self.cost_text=tk.StringVar();self.performance=tk.StringVar();self.mode=tk.StringVar()
        self.trace=Parcel();self.trace_speed=tk.DoubleVar(value=1.);self.trace_status=tk.StringVar();self.trace_markers=[];self.paths=()
        self.clock=0.;self.last=time.monotonic();self.pending=None;self.figcanvas=None;self.plot_key=None;self.saved=None;self.last_plot_tick=0.
        self.decision_speed=1.;self.decision_speed_text=tk.StringVar(value='2×')
        self.evaporator_detail_return_screen='charcuterie'
        self.fridge_window=None;self.graph_window=None;self.graph_canvas=None;self.graph_markers=[]
        self.device_drag=None;self.device_drag_xy=None;self.placement_message=''
        self.realistic_fridge_built=False
        self.build();self.show_screen('title');root.protocol('WM_DELETE_WINDOW',self.close);self.tick()

    def build(self):
        self.shell=ttk.Frame(self.root);self.shell.pack(fill='both',expand=True)
        self.pages={name:ttk.Frame(self.shell) for name in (
            'title','onboarding_brief','onboarding_success_demo','onboarding_failure_demo','onboarding',
            'charcuterie_brief','charcuterie_success_demo','charcuterie_failure_demo','charcuterie_evaporator_lesson',
            'charcuterie_evaporator_detail','charcuterie',
            'component_brief','component_success_demo','component_failure_demo','component_lesson',
            'component_detail','component_round','component_graphs','completion',
            'levels','how','proof','realistic','ai','game')}
        self.build_title();self.build_completion();self.build_onboarding_brief();self.build_onboarding();self.build_charcuterie_story();self.build_charcuterie_evaporator_lesson();self.build_charcuterie_evaporator_detail();self.build_charcuterie();self.build_component_progression();self.build_level_select();self.build_information();self.build_game()
        self.root.bind('<Escape>',lambda e:self.close_focus())

    def show_screen(self,name):
        self.hide_tip();self.close_focus()
        for page in self.pages.values():page.pack_forget()
        self.screen=name;self.pages[name].pack(fill='both',expand=True)
        self.last=time.monotonic()

    def build_title(self):
        page=self.pages['title']
        self.title_loop_canvas=tk.Canvas(page,bg=CREAM,highlightthickness=0)
        self.title_loop_canvas.place(relx=.02,rely=.03,relwidth=.96,relheight=.90)
        # The title content floats directly inside the outer cycle; avoiding a
        # large opaque card keeps the four corner devices fully visible.
        content=tk.Frame(page,bg=CREAM,padx=20,pady=8)
        content.place(relx=.5,rely=.48,anchor='center',relwidth=.72,relheight=.66)
        title_row=tk.Frame(content,bg=CREAM);title_row.pack(pady=(0,3))
        tk.Label(title_row,text='WHAT THE ',font=(FONT,35,'bold'),fg=SUPERHEATED_COLOR,bg=CREAM).pack(side='left')
        tk.Label(title_row,text='FRIDGE',font=(FONT,35,'bold'),fg='#8b5cc7',bg=CREAM).pack(side='left')
        tk.Label(content,text='STEADY-STATE • STEADY-FLOW REFRIGERATION',font=(FONT,10,'bold'),fg=MUTED,bg=CREAM).pack()
        separator=tk.Frame(content,bg='#d8d1c8',height=1);separator.pack(fill='x',pady=(14,16))
        middle=tk.Frame(content,bg=CREAM);middle.pack(fill='both',expand=True)
        illustration=tk.Frame(middle,bg=CREAM,padx=8,pady=4)
        illustration.pack(side='left',fill='both',expand=True,padx=(0,12))
        self.hero=tk.Canvas(illustration,width=400,height=390,bg=CREAM,highlightthickness=0);self.hero.pack(expand=True)
        menu=tk.Frame(middle,bg=CREAM,width=280);menu.pack(side='right',fill='y',padx=(12,0));menu.pack_propagate(False)
        tk.Label(menu,text='START OR EXPLORE',font=(FONT,11,'bold'),fg=MUTED,bg=CREAM,anchor='w').pack(fill='x',pady=(25,13))
        for text,command in (('New Game',self.start_onboarding),('See a Realistic Refrigerator',self.open_realistic_refrigerator),
                             ('Proof',lambda:self.show_screen('proof')),('Acknowledgements on AI',lambda:self.show_screen('ai'))):
            button_style='TitlePrimary.TButton' if text=='New Game' else 'Explorer.TButton' if text=='See a Realistic Refrigerator' else 'TitleSecondary.TButton'
            button_padding=(8,28) if text=='New Game' else 8
            ttk.Button(menu,text=text,style=button_style,command=command).pack(fill='x',pady=button_padding)

    def open_realistic_refrigerator(self):
        """Show the gameplay-independent CAD-style explorer as an app page."""
        if self.realistic_fridge_built:
            self.show_screen('realistic');return
        self.realistic_fridge_built=True
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_tkagg import NavigationToolbar2Tk
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection
        import numpy as np
        page=self.pages['realistic']
        header=tk.Frame(page,bg=CREAM,padx=22,pady=12);header.pack(fill='x')
        ttk.Button(header,text='←  Return to Title',command=lambda:self.show_screen('title')).pack(side='left')
        header_copy=tk.Frame(header,bg=CREAM);header_copy.pack(side='left',fill='x',expand=True)
        tk.Label(header_copy,text='REALISTIC REFRIGERATOR • 3D EXPLORER',font=(FONT,20,'bold'),fg=INK,bg=CREAM).pack()
        tk.Label(header_copy,text='Drag to orbit • pinch or scroll to zoom • watch refrigerant travel through the physical components',font=(FONT,11,'bold'),fg=MUTED,bg=CREAM).pack(pady=(5,0))
        header_actions=tk.Frame(header,bg=CREAM);header_actions.pack(side='right',padx=(18,0))
        guide_button=tk.Button(header_actions,text='Visual Guide',font=(FONT,11,'bold'),fg=INK,bg='#fff8cf',
                               activebackground='#fff0ad',relief='raised',bd=2,padx=16,pady=9)
        guide_button.pack(side='right')
        explorer_body=tk.Frame(page,bg=CREAM);explorer_body.pack(fill='both',expand=True,padx=12,pady=(0,8))
        view_tray=tk.Frame(explorer_body,bg='#f3edfa',highlightbackground='#8b5cc7',highlightthickness=3,padx=12,pady=16)
        view_tray.pack(side='left',fill='y',padx=(0,12))
        tk.Label(view_tray,text='VIEWS',font=(FONT,12,'bold'),fg='#5e388f',bg='#f3edfa').pack(fill='x',pady=(0,12))
        plot_frame=tk.Frame(explorer_body,bg=CREAM);plot_frame.pack(side='right',fill='both',expand=True)
        fig=Figure(figsize=(9,6),dpi=100,facecolor=CREAM);ax=fig.add_subplot(111,projection='3d');ax.set_facecolor(CREAM)
        canvas=FigureCanvasTkAgg(fig,master=plot_frame);canvas.get_tk_widget().pack(fill='both',expand=True)
        toolbar=NavigationToolbar2Tk(canvas,plot_frame,pack_toolbar=False);toolbar.update();toolbar.pack(fill='x',pady=(0,2))
        def cuboid(origin,size,color,alpha=.45,edge=INK):
            x,y,z=origin;dx,dy,dz=size
            p=np.array([[x,y,z],[x+dx,y,z],[x+dx,y+dy,z],[x,y+dy,z],[x,y,z+dz],[x+dx,y,z+dz],[x+dx,y+dy,z+dz],[x,y+dy,z+dz]])
            faces=[[p[i] for i in face] for face in ((0,1,2,3),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7))]
            ax.add_collection3d(Poly3DCollection(faces,facecolors=color,edgecolors=edge,linewidths=1.2,alpha=alpha))
        def open_particle_guide():
            guide=tk.Toplevel(self.root);guide.title('3D Explorer Visual Guide');guide.geometry('510x485');guide.configure(bg=CREAM);guide.transient(self.root)
            card=tk.Frame(guide,bg='#fffdf9',highlightbackground='#8b5cc7',highlightthickness=3,padx=28,pady=24)
            card.pack(fill='both',expand=True,padx=22,pady=22)
            tk.Label(card,text='REFRIGERANT PARTICLE COLORS',font=(FONT,18,'bold'),fg=INK,bg='#fffdf9').pack(pady=(0,8))
            tk.Label(card,text='Particle color shows the refrigerant state as it moves through the physical system.',
                     font=(FONT,11),fg=MUTED,bg='#fffdf9',wraplength=420,justify='center').pack(pady=(0,15))
            conventions=((LIQUID_COLOR,'LIQUID','condensed refrigerant','particle'),
                         (MIXTURE_COLOR,'LIQUID–VAPOR MIXTURE','both phases together','particle'),
                         (VAPOR_COLOR,'VAPOR','fully vaporized refrigerant','particle'),
                         (SUPERHEATED_COLOR,'SUPERHEATED VAPOR','vapor above saturation','particle'),
                         ('#d9b883','FOOD','items stored in the cooled compartment','box'))
            for color,title,description,shape in conventions:
                row=tk.Frame(card,bg='#fffdf9',pady=5);row.pack(fill='x')
                swatch=tk.Canvas(row,width=46,height=46,bg='#fffdf9',highlightthickness=0);swatch.pack(side='left',padx=(2,15))
                if shape=='particle':swatch.create_oval(5,5,41,41,fill=color,outline=INK,width=3)
                else:swatch.create_rectangle(5,8,41,38,fill=color,outline=INK,width=3)
                copy=tk.Frame(row,bg='#fffdf9');copy.pack(side='left',fill='x',expand=True)
                tk.Label(copy,text=title,font=(FONT,11,'bold'),fg=INK,bg='#fffdf9',anchor='w').pack(fill='x')
                tk.Label(copy,text=description,font=(FONT,10),fg=INK,bg='#fffdf9',anchor='w').pack(fill='x')
            tk.Button(card,text='Back to model',font=(FONT,10,'bold'),bg='#d8eee8',fg=INK,command=guide.destroy,padx=18,pady=7).pack(pady=(14,0))
        guide_button.configure(command=open_particle_guide)

        # Semi-transparent cabinet shell, an open household door, and distinct physical devices.
        device_purple='#8b5cc7';food_brown='#d9b883'
        cuboid((0,0,0),(4.6,2.6,9.0),'#b8d9d1',.14,'#55746b')
        # The door is swung open beside the front of the cabinet. Its shelves
        # and handle make the familiar user-facing side immediately legible.
        cuboid((-2.35,-.05,.15),(2.25,.20,8.65),'#d7e8e3',.32,'#55746b')
        ax.plot([-2.12,-2.12],[-.18,-.18],[1.15,7.85],color='#55746b',lw=5)
        for shelf_z in (1.45,3.25,5.05,6.85):
            ax.plot([-2.18,-.28],[-.20,-.20],[shelf_z,shelf_z],color='#8db5aa',lw=4)
        # Interior shelves and simple, recognizable groceries clarify that the
        # evaporator cools the food compartment on the other side of the wall.
        for shelf_z in (2.15,4.15,6.15):
            ax.plot([.35,4.15],[.20,.20],[shelf_z,shelf_z],color='#8db5aa',lw=4,alpha=.9)
        cuboid((.55,.25,6.25),(.72,.72,1.45),food_brown,.88,'#8e6a3d')
        cuboid((1.55,.28,6.25),(.50,.62,1.05),food_brown,.88,'#8e6a3d')
        cuboid((2.48,.28,6.25),(.48,.58,.82),food_brown,.88,'#8e6a3d')
        cuboid((3.22,.28,6.25),(.48,.58,.82),food_brown,.88,'#8e6a3d')
        # Produce, a covered dish, and bottles occupy the lower shelves.
        ax.scatter([.78,1.28,1.78],[.42,.42,.42],[4.52,4.45,4.50],s=[180,170,185],
                   c=[food_brown]*3,edgecolors='#8e6a3d',linewidths=1.2,depthshade=False)
        cuboid((2.38,.25,4.28),(1.25,.78,.52),food_brown,.82,'#8e6a3d')
        cuboid((.62,.28,2.32),(.42,.55,1.18),food_brown,.88,'#8e6a3d')
        cuboid((1.28,.28,2.32),(.42,.55,1.18),food_brown,.88,'#8e6a3d')
        cuboid((2.18,.25,2.32),(1.45,.78,.64),food_brown,.82,'#8e6a3d')
        device_label_box=dict(facecolor='#fffdf9',edgecolor=device_purple,alpha=.92,pad=2)
        cuboid((.35,.25,.35),(1.35,1.45,1.25),device_purple,.78,'#5e388f');ax.text(1.02,.98,.95,'COMPRESSOR',ha='center',color=INK,weight='bold',fontsize=8,bbox=device_label_box)
        cuboid((3.72,.35,3.15),(.46,1.9,.55),device_purple,.78,'#5e388f');ax.text(3.95,1.3,3.85,'EXPANSION\nVALVE',ha='center',color=INK,weight='bold',fontsize=7,bbox=device_label_box)
        # Condenser coil on the rear exterior and evaporator coil inside.
        condenser=[]
        for row in range(7):
            z=2.0+row*.82;xs=np.linspace(.4,4.15,28);ys=np.full_like(xs,2.72);zs=np.full_like(xs,z)
            if row%2:xs=xs[::-1]
            condenser.extend(zip(xs,ys,zs))
        evaporator=[]
        for row in range(6):
            z=3.0+row*.72;xs=np.linspace(.65,3.45,24);ys=np.full_like(xs,.42);zs=np.full_like(xs,z)
            if row%2:xs=xs[::-1]
            evaporator.extend(zip(xs,ys,zs))
        for points,color in ((condenser,device_purple),(evaporator,device_purple)):
            a=np.array(points);ax.plot(a[:,0],a[:,1],a[:,2],color=INK,lw=7,solid_capstyle='round');ax.plot(a[:,0],a[:,1],a[:,2],color=color,lw=4,solid_capstyle='round')
        ax.text(2.3,2.9,7.55,'CONDENSER COIL',ha='center',color=INK,weight='bold',fontsize=9,bbox=device_label_box)
        ax.text(2.1,.22,7.35,'EVAPORATOR COIL',ha='center',color=INK,weight='bold',fontsize=9,bbox=device_label_box)
        # One continuous, simplified refrigerant route.
        route=np.array([(1.05,1.0,.95),(1.05,2.68,1.7),*condenser,(4.0,2.2,3.45),(3.95,1.3,3.45),(3.45,.42,3.0),*evaporator,(1.05,.55,2.0),(1.05,1.0,.95)],float)
        condenser_start=2;condenser_stop=condenser_start+len(condenser)
        evaporator_start=condenser_stop+3;evaporator_stop=evaporator_start+len(evaporator)
        ax.plot(route[:,0],route[:,1],route[:,2],color='#28444f',lw=2.4,alpha=.75)
        ax.set_xlim(-2.7,5.0);ax.set_ylim(-.7,3.5);ax.set_zlim(0,9.6);ax.set_box_aspect((7.7,4.2,9.6));ax.view_init(elev=18,azim=-58)
        ax.set_axis_off();fig.tight_layout()
        view_buttons={}
        view_angles=(('Front View',6,-90),('Right Side View',6,0),('Left Side View',6,180),
                     ('Back View',6,90),('Top View',90,-90),('Bottom View',-90,-90))
        def set_model_view(label,elevation,azimuth):
            ax.view_init(elev=elevation,azim=azimuth)
            for name,button in view_buttons.items():
                selected=name==label
                button.configure(bg='#d8c5ef' if selected else '#fffdf9',
                                 relief='sunken' if selected else 'raised')
            canvas.draw_idle()
        for label,elevation,azimuth in view_angles:
            button=tk.Button(view_tray,text=label,font=(FONT,10,'bold'),fg=INK,bg='#fffdf9',
                             activeforeground=INK,activebackground='#d8c5ef',relief='raised',bd=2,
                             width=15,padx=8,pady=9,
                             command=lambda name=label,el=elevation,az=azimuth:set_model_view(name,el,az))
            button.pack(fill='x',pady=6);view_buttons[label]=button
        scatter=ax.scatter([],[],[],s=34,depthshade=False)
        segments=np.linalg.norm(np.diff(route,axis=0),axis=1);cumulative=np.concatenate(([0.],np.cumsum(segments)));total=cumulative[-1];frame=[0]
        def route_state_color(segment):
            if segment<condenser_start:return SUPERHEATED_COLOR
            if segment<condenser_stop:
                progress=(segment-condenser_start)/max(1,condenser_stop-condenser_start-1)
                return SUPERHEATED_COLOR if progress<.16 else MIXTURE_COLOR if progress<.76 else LIQUID_COLOR
            if segment<evaporator_start:
                return LIQUID_COLOR if segment<condenser_stop+2 else MIXTURE_COLOR
            if segment<evaporator_stop:
                progress=(segment-evaporator_start)/max(1,evaporator_stop-evaporator_start-1)
                return MIXTURE_COLOR if progress<.68 else VAPOR_COLOR
            return VAPOR_COLOR
        def animate():
            if not self.root.winfo_exists():return
            if self.screen=='realistic':
                frame[0]+=1;positions=[];colors=[]
                for index in range(28):
                    distance=((frame[0]*.035+index/28)*total)%total;j=min(len(segments)-1,max(0,int(np.searchsorted(cumulative,distance)-1)))
                    u=(distance-cumulative[j])/max(segments[j],1e-9);positions.append(route[j]+u*(route[j+1]-route[j]));colors.append(route_state_color(j))
                a=np.array(positions);scatter._offsets3d=(a[:,0],a[:,1],a[:,2]);scatter.set_color(colors);canvas.draw_idle()
            self.root.after(65,animate)
        def zoom(event):
            factor=.88 if event.button=='up' else 1.14
            for getter,setter in ((ax.get_xlim3d,ax.set_xlim3d),(ax.get_ylim3d,ax.set_ylim3d),(ax.get_zlim3d,ax.set_zlim3d)):
                lo,hi=getter();mid=(lo+hi)/2;half=(hi-lo)*factor/2;setter(mid-half,mid+half)
            canvas.draw_idle()
        canvas.mpl_connect('scroll_event',zoom);canvas.draw();self.show_screen('realistic');animate()

    def build_completion(self):
        page=self.pages['completion']
        self.completion_canvas=tk.Canvas(page,bg=CREAM,highlightthickness=0);self.completion_canvas.pack(fill='both',expand=True)
        self.completion_return=ttk.Button(self.completion_canvas,text='Return to Title',style='Accent.TButton',command=self.return_to_title)

    def build_onboarding_brief(self):
        page=self.pages['onboarding_brief']
        card=ttk.Frame(page,padding=(55,44),relief='solid',borderwidth=1);card.place(relx=.5,rely=.48,anchor='center',relwidth=.76)
        ttk.Label(card,text='THE GREEN-ROOM CHALLENGE',font=(FONT,26,'bold'),anchor='center').pack(fill='x')
        story=('Taylor Swift is arriving for her show in two hours. She REQUIRES that her water is EXACTLY '
               'between 55 and 60 degrees Fahrenheit.\n\n'
               'Your job is to modify her green room refrigerator to keep her happy.\n\n'
               'For now, you must accomplish this by changing the global mass flow rate of her '
               'Steady State Steady Flow refrigerator.')
        ttk.Label(card,text=story,font=(FONT,15),anchor='center',wraplength=850,justify='center').pack(fill='x',pady=(28,30))
        self.onboarding_brief_next=ttk.Button(card,text='→',style='Accent.TButton',command=lambda:self.show_onboarding_demo('success'),width=10)
        self.onboarding_brief_next.pack(anchor='center',ipadx=28,ipady=9)

        success=self.pages['onboarding_success_demo']
        success_card=ttk.Frame(success,padding=(45,30),relief='solid',borderwidth=1);success_card.place(relx=.5,rely=.5,anchor='center',relwidth=.80,relheight=.82)
        ttk.Label(success_card,text='THE PERFECT TEMPERATURE',font=(FONT,24,'bold'),foreground=TARGET_COLOR,anchor='center').pack(fill='x')
        ttk.Label(success_card,text='If her water is within the desired temperature range, Taylor stays happy and puts on a great show.',font=(FONT,15),wraplength=830,justify='center',anchor='center').pack(fill='x',pady=(16,12))
        self.onboarding_success_canvas=tk.Canvas(success_card,height=250,bg='#f2fbf6',highlightthickness=1,highlightbackground='#a7d8c1')
        self.onboarding_success_canvas.pack(fill='both',expand=True,pady=8)
        ttk.Button(success_card,text='→',style='Accent.TButton',command=lambda:self.show_onboarding_demo('failure'),width=10).pack(ipadx=28,ipady=8,pady=(8,0))

        failure=self.pages['onboarding_failure_demo']
        failure_card=ttk.Frame(failure,padding=(45,30),relief='solid',borderwidth=1);failure_card.place(relx=.5,rely=.5,anchor='center',relwidth=.80,relheight=.82)
        ttk.Label(failure_card,text='MISS THE TARGET?',font=(FONT,24,'bold'),foreground=HOT_COLOR,anchor='center').pack(fill='x')
        failure_text=("If Taylor's water is NOT exactly within 55 and 60 degrees Fahrenheit, she will be sad, "
                      'put on a worse show, and blast your refrigerator company on Instagram, putting you OUT OF BUSINESS.')
        ttk.Label(failure_card,text=failure_text,font=(FONT,15),wraplength=860,justify='center',anchor='center').pack(fill='x',pady=(14,10))
        self.onboarding_failure_canvas=tk.Canvas(failure_card,height=250,bg='#fff4f3',highlightthickness=1,highlightbackground='#e4aaa7')
        self.onboarding_failure_canvas.pack(fill='both',expand=True,pady=8)
        ttk.Button(failure_card,text='Begin',style='Accent.TButton',command=self.acknowledge_onboarding,width=16).pack(ipadx=30,ipady=9,pady=(8,0))

    def build_onboarding(self):
        page=self.pages['onboarding']
        body=ttk.Frame(page,padding=(42,12));body.pack(fill='both',expand=True);self.onboarding_body=body

        self.onboarding_instruction=ttk.Frame(body,padding=(20,14),relief='solid',borderwidth=1)
        self.onboarding_instruction.pack(fill='x',pady=(0,14))
        self.onboarding_prompt=ttk.Label(self.onboarding_instruction,text='',font=(FONT,16,'bold'),wraplength=900,justify='left')
        self.onboarding_prompt.pack(side='left',fill='x',expand=True)
        self.onboarding_begin=ttk.Button(self.onboarding_instruction,text="Let's cool it",style='Accent.TButton',command=self.acknowledge_onboarding)

        temperature=tk.Frame(body,bg='#fff9f3',highlightbackground='#dfc7b4',highlightthickness=1,padx=20,pady=12)
        temperature.pack(fill='x',pady=(0,12));self.onboarding_temperature_row=temperature
        self.onboarding_temperature=tk.StringVar(value='Starting water temperature: 75.0°F')
        tk.Label(temperature,text="MAKE TAYLOR SWIFT'S GREEN-ROOM WATER THE PERFECT TEMPERATURE",font=(FONT,9,'bold'),fg=MASS_FLOW_COLOR,bg='#fff9f3').grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,4))
        tk.Label(temperature,textvariable=self.onboarding_temperature,font=(FONT,25,'bold'),fg=INK,bg='#fff9f3').grid(row=1,column=0,sticky='w')
        target_border=tk.Frame(temperature,bg=TARGET_COLOR,padx=3,pady=3)
        target_border.grid(row=1,column=1,sticky='w',padx=(24,0))
        tk.Label(target_border,text='TARGET  55–60°F',font=(FONT,15,'bold'),fg=TARGET_COLOR,bg='#e8f6ef',padx=17,pady=8).pack()
        self.onboarding_hints_button=tk.Frame(temperature,bg='#111111',padx=5,pady=5,takefocus=1,cursor='hand2')
        hints_face=tk.Frame(self.onboarding_hints_button,bg='#f6d85b',padx=16,pady=8)
        hints_face.pack(fill='both',expand=True)
        bulb=tk.Canvas(hints_face,width=40,height=34,bg='#f6d85b',highlightthickness=0,cursor='hand2')
        bulb.pack(side='left',padx=(0,10))
        # Slightly irregular rays and outline give the icon a hand-drawn feel.
        bulb.create_oval(11,5,29,22,outline='#111111',width=3)
        bulb.create_line(14,21,16,27,24,27,27,21,fill='#111111',width=3,smooth=True)
        bulb.create_line(16,31,24,31,fill='#111111',width=3)
        for ray in ((20,0,20,4),(4,8,9,11),(31,10,37,7),(5,24,10,20),(30,21,36,25)):
            bulb.create_line(*ray,fill='#111111',width=2)
        hints_label=tk.Label(hints_face,text='hints',font=(FONT,13,'bold'),fg='#111111',bg='#f6d85b',
                             cursor='hand2',width=8,anchor='center')
        hints_label.pack(side='left')
        for widget in (self.onboarding_hints_button,hints_face,bulb,hints_label):
            widget.bind('<Button-1>',lambda event:self.open_onboarding_hints())
        self.onboarding_hints_button.bind('<Return>',lambda event:self.open_onboarding_hints())
        self.onboarding_hints_button.bind('<space>',lambda event:self.open_onboarding_hints())
        self.onboarding_hints_button.grid(row=1,column=2,sticky='e',padx=(28,0))
        self.onboarding_hints_button.grid_remove()
        temperature.columnconfigure(2,weight=1)
        self.onboarding_gauge=tk.Canvas(body,height=92,bg=CREAM,highlightthickness=0)
        self.onboarding_gauge.pack(fill='x',pady=(0,8))
        self.onboarding_story=tk.Canvas(body,height=150,bg='#fff8e8',highlightthickness=0)
        self.onboarding_speed_button=ttk.Button(self.onboarding_story,textvariable=self.decision_speed_text,width=7,
            style='Speed.TButton',command=self.toggle_decision_speed)

        play=ttk.Frame(body);play.pack(fill='both',expand=True);self.onboarding_play=play
        play.columnconfigure(0,weight=1);play.columnconfigure(1,minsize=285);play.rowconfigure(0,weight=1)
        self.onboarding_cycle=tk.Canvas(play,bg='#f1f7f4',highlightthickness=1,highlightbackground='#b8d4ca',height=390)
        self.onboarding_cycle.grid(row=0,column=0,sticky='nsew',padx=(0,26))
        self.onboarding_state_guide_button=ttk.Button(self.onboarding_cycle,text='Visual Guide',style='Callout.TButton',command=self.open_refrigerant_state_guide)

        flow_card=tk.Frame(play,bg=MASS_FLOW_COLOR,padx=3,pady=3)
        flow_card.grid(row=0,column=1,sticky='nsew');self.onboarding_flow_panel=flow_card
        flow=tk.Frame(flow_card,bg='#fff8f1',padx=20,pady=14);flow.pack(fill='both',expand=True)
        tk.Label(flow,text='CONTROL DECK',font=(FONT,9,'bold'),fg=MUTED,bg='#fff8f1').pack()
        tk.Label(flow,text='GLOBAL MASS FLOW',font=(FONT,14,'bold'),fg=MASS_FLOW_COLOR,bg='#fff8f1').pack(pady=(2,12))
        tk.Label(flow,text='MORE REFRIGERANT\nEACH SECOND',font=(FONT,10,'bold'),justify='center',fg=MASS_FLOW_COLOR,bg='#fff8f1').pack()
        self.onboarding_flow=tk.DoubleVar(value=OnboardingSession.DEFAULT_MASS_FLOW)
        slider_border=tk.Frame(flow,bg='#9b4613',relief='raised',bd=3,padx=4,pady=4)
        slider_border.pack(expand=True,pady=8)
        self.onboarding_slider=tk.Scale(slider_border,from_=OnboardingSession.MAX_MASS_FLOW,to=OnboardingSession.MIN_MASS_FLOW,
            variable=self.onboarding_flow,command=self.change_onboarding_flow,orient='vertical',length=240,width=72,
            sliderlength=100,showvalue=False,resolution=.0001,takefocus=1,bg='#fff0e2',troughcolor='#f2ae76',activebackground=MASS_FLOW_COLOR,
            highlightbackground='#f7c59f',highlightcolor=MASS_FLOW_COLOR,highlightthickness=2,bd=3,relief='raised')
        self.onboarding_slider.pack()
        self.onboarding_slider.bind('<KeyPress-Up>',lambda e:self.nudge_onboarding_flow(.0001))
        self.onboarding_slider.bind('<KeyPress-Down>',lambda e:self.nudge_onboarding_flow(-.0001))
        self.onboarding_flow_text=tk.StringVar(value=f'{OnboardingSession.DEFAULT_MASS_FLOW:.4f} kg/s')
        value_border=tk.Frame(flow,bg=MASS_FLOW_COLOR,padx=3,pady=3)
        value_border.pack(fill='x',pady=(8,2))
        tk.Label(value_border,textvariable=self.onboarding_flow_text,font=(FONT,16,'bold'),fg=MASS_FLOW_COLOR,bg='#fffdf9',anchor='center',pady=9).pack(fill='x')
        self.onboarding_calculator_button=tk.Frame(flow,bg='#111111',padx=3,pady=3,takefocus=1,cursor='hand2')
        calculator_face=tk.Frame(self.onboarding_calculator_button,bg='#e7eceb',padx=12,pady=7)
        calculator_face.pack(fill='both',expand=True)
        calculator_icon=tk.Canvas(calculator_face,width=34,height=34,bg='#e7eceb',highlightthickness=0,cursor='hand2')
        calculator_icon.pack(side='left',padx=(0,9))
        # An intentionally imperfect outline and offset keys keep the symbol doodle-like.
        calculator_icon.create_rectangle(6,3,28,31,outline='#111111',width=3)
        calculator_icon.create_rectangle(10,7,24,13,outline='#111111',width=2)
        for x,y in ((11,18),(19,18),(11,25),(20,25)):
            calculator_icon.create_oval(x-2,y-2,x+2,y+2,fill='#111111',outline='')
        calculator_icon.create_line(4,5,7,2,fill='#111111',width=2)
        calculator_icon.create_line(27,29,30,32,fill='#111111',width=2)
        calculator_label=tk.Label(calculator_face,text='Open calculator',font=(FONT,11,'bold'),fg=INK,
                                  bg='#e7eceb',cursor='hand2',anchor='center')
        calculator_label.pack(side='left',fill='x',expand=True)
        for widget in (self.onboarding_calculator_button,calculator_face,calculator_icon,calculator_label):
            widget.bind('<Button-1>',lambda event:self.open_onboarding_calculator())
        self.onboarding_calculator_button.bind('<Return>',lambda event:self.open_onboarding_calculator())
        self.onboarding_calculator_button.bind('<space>',lambda event:self.open_onboarding_calculator())
        self.onboarding_calculator_button.pack(fill='x',pady=(12,0))
        self.onboarding_clock=tk.Canvas(body,height=205,bg=CREAM,highlightthickness=0)
        self.onboarding_result=ttk.Frame(body,padding=(18,12))
        self.onboarding_result_title=ttk.Label(self.onboarding_result,text='',font=(FONT,20,'bold'),anchor='center',justify='center')
        self.onboarding_result_title.pack(fill='x')
        self.onboarding_result_detail=ttk.Label(self.onboarding_result,text='',font=(FONT,11),wraplength=900,anchor='center',justify='center')
        self.onboarding_result_detail.pack(fill='x',pady=(6,0))
        self.onboarding_remember=tk.Frame(self.onboarding_result,bg='#d2a825',padx=3,pady=3)
        remember_inner=tk.Frame(self.onboarding_remember,bg='#fff8cf',padx=22,pady=13)
        remember_inner.pack(fill='both',expand=True)
        tk.Label(remember_inner,text='REMEMBER:',font=(FONT,12,'bold'),fg='#8a6816',bg='#fff8cf',anchor='w').pack(fill='x')
        tk.Label(remember_inner,text='Δh = h₂ − h₁',font=(FONT,15,'bold'),fg=INK,bg='#fff8cf',anchor='w').pack(fill='x',pady=(9,4))
        tk.Label(remember_inner,text='Q̇ = ṁ Δh',font=(FONT,15,'bold'),fg=INK,bg='#fff8cf',anchor='w').pack(fill='x',pady=(4,0))

        actions=ttk.Frame(body);actions.pack(fill='x',pady=(12,0));self.onboarding_actions=actions
        self.onboarding_return_title=ttk.Button(actions,text='Return to Title',command=self.return_to_title)
        self.onboarding_return_title.pack(side='left',padx=(0,12),ipadx=12,ipady=7)
        self.onboarding_run_button=ttk.Button(actions,text='TEST MY FRIDGE',style='TestFridge.TButton',command=self.run_onboarding)
        self.onboarding_run_button.pack(anchor='center',ipadx=58,ipady=15)
        self.onboarding_retry_button=ttk.Button(actions,text='↶  Try Again',style='SecondaryRetry.TButton',command=self.retry_onboarding)
        self.onboarding_restart_button=ttk.Button(actions,text='Restart onboarding',style='Accent.TButton',command=self.start_onboarding)
        self.onboarding_continue_button=ttk.Button(actions,text='Continue  →',style='PrimaryContinue.TButton',command=self.start_progression)
        self.calculator_window=None;self.hints_window=None

    def build_charcuterie_story(self):
        """Three small story beats before the first post-onboarding challenge."""
        page=self.pages['charcuterie_brief']
        card=ttk.Frame(page,padding=(55,42),relief='solid',borderwidth=1)
        card.place(relx=.5,rely=.49,anchor='center',relwidth=.78)
        ttk.Label(card,text='THE POST-SHOW CHARCUTERIE CHALLENGE',font=(FONT,25,'bold'),anchor='center').pack(fill='x')
        story=("Taylor's team has restocked every water bottle and placed a charcuterie board with an "
               'assortment of fine meats and cheeses in the green-room refrigerator.\n\n'
               'Taylor performs for 3.5 hours. Before she returns, the meats, cheeses, and water must be '
               'cooled to the safe target range of 36–41°F.\n\n'
               'Start with the control you already know: global mass flow rate.')
        ttk.Label(card,text=story,font=(FONT,15),anchor='center',wraplength=880,justify='center').pack(fill='x',pady=(26,28))
        ttk.Button(card,text='→',style='Accent.TButton',command=lambda:self.show_charcuterie_demo('success'),width=10).pack(anchor='center',ipadx=28,ipady=9)

        success=self.pages['charcuterie_success_demo']
        success_card=ttk.Frame(success,padding=(45,30),relief='solid',borderwidth=1)
        success_card.place(relx=.5,rely=.5,anchor='center',relwidth=.80,relheight=.82)
        ttk.Label(success_card,text='A SAFE POST-SHOW SNACK',font=(FONT,24,'bold'),foreground=TARGET_COLOR,anchor='center').pack(fill='x')
        ttk.Label(success_card,text='If the charcuterie board reaches 36–41°F, Taylor can safely enjoy it after the show.',
                  font=(FONT,15),wraplength=850,justify='center',anchor='center').pack(fill='x',pady=(14,10))
        self.charcuterie_success_canvas=tk.Canvas(success_card,height=250,bg='#f2fbf6',highlightthickness=1,highlightbackground='#a7d8c1')
        self.charcuterie_success_canvas.pack(fill='both',expand=True,pady=8)
        ttk.Button(success_card,text='→',style='Accent.TButton',command=lambda:self.show_charcuterie_demo('failure'),width=10).pack(ipadx=28,ipady=8,pady=(8,0))

        failure=self.pages['charcuterie_failure_demo']
        failure_card=ttk.Frame(failure,padding=(45,30),relief='solid',borderwidth=1)
        failure_card.place(relx=.5,rely=.5,anchor='center',relwidth=.80,relheight=.82)
        ttk.Label(failure_card,text='MISS THE SAFE TEMPERATURE?',font=(FONT,24,'bold'),foreground=HOT_COLOR,anchor='center').pack(fill='x')
        failure_text=("If the meats and cheeses finish outside the 36–41°F target range, Taylor gets sick and your refrigeration "
                      'company goes OUT OF BUSINESS.')
        ttk.Label(failure_card,text=failure_text,font=(FONT,15),wraplength=850,justify='center',anchor='center').pack(fill='x',pady=(14,10))
        self.charcuterie_failure_canvas=tk.Canvas(failure_card,height=250,bg='#fff4f3',highlightthickness=1,highlightbackground='#e4aaa7')
        self.charcuterie_failure_canvas.pack(fill='both',expand=True,pady=8)
        ttk.Button(failure_card,text='Begin',style='Accent.TButton',command=self.start_charcuterie,width=16).pack(ipadx=30,ipady=9,pady=(8,0))

    def show_charcuterie_demo(self,mood):
        self.charcuterie_demo_started=time.monotonic()
        self.show_screen('charcuterie_success_demo' if mood=='success' else 'charcuterie_failure_demo')
        self.draw_charcuterie_demo(mood)

    def draw_charcuterie_demo(self,mood):
        cv=self.charcuterie_success_canvas if mood=='success' else self.charcuterie_failure_canvas
        cv.delete('all');w=max(760,cv.winfo_width());h=max(250,cv.winfo_height());ground=h-34
        bg='#f2fbf6' if mood=='success' else '#fff4f3';cv.configure(bg=bg)
        elapsed=time.monotonic()-getattr(self,'charcuterie_demo_started',time.monotonic())
        # Let the failure consequence land: Taylor remains visibly sick for
        # three seconds before that storyboard animation begins again.
        progress=(min(1.,(elapsed%11.)/8.) if mood=='failure' else min(1.,elapsed/8.))
        cv.create_text(w/2,24,text='Taylor performs for 3.5 hours…' if progress<.68 else 'Taylor heads to the green room for a snack…',fill=INK,font=(FONT,14,'bold'))
        cv.create_rectangle(34,ground-72,225,ground,fill='#ece3f5',outline='#8b6aae',width=2)
        cv.create_text(130,ground-88,text='STAGE',fill=INK,font=(FONT,10,'bold'))
        self.draw_elapsed_clock(cv,w/2,92,40,progress,3.5)
        rx=w-245;self.draw_room_fridge_load(cv,rx+100,ground,'charcuterie',
                                            TARGET_COLOR if mood=='success' else HOT_COLOR,1.)
        message=('36–41°F • READY TO EAT' if mood=='success' else 'OUTSIDE TARGET • TAYLOR GETS SICK')
        cv.create_text(rx+100,ground-158,text=message,fill=TARGET_COLOR if mood=='success' else HOT_COLOR,font=(FONT,10,'bold'))
        travel=max(0.,min(1.,(progress-.62)/.30));sx=130+(rx+55-130)*travel;sy=ground-42
        sick=mood=='failure' and progress>.93;face='#8fcf88' if sick else '#f2cf67'
        cv.create_oval(sx-22,sy-25,sx+22,sy+19,fill=face,outline='#4d7c45' if sick else '#8b6822',width=2)
        cv.create_polygon(sx-21,sy-15,sx-10,sy-32,sx,sy-19,sx+12,sy-34,sx+21,sy-13,fill='#d7a92f',outline='#9c741c')
        for dx in (-8,8):cv.create_oval(sx+dx-2,sy-8,sx+dx+2,sy-4,fill=INK,outline='')
        if sick:cv.create_arc(sx-11,sy+2,sx+11,sy+16,start=20,extent=140,style='arc',outline=INK,width=2);cv.create_text(sx+32,sy-5,text='SICK',fill=HOT_COLOR,font=(FONT,8,'bold'))
        else:cv.create_arc(sx-11,sy-7,sx+11,sy+10,start=200,extent=140,style='arc',outline=INK,width=2)
        if progress>.86:
            cv.create_oval(sx+18,sy-1,sx+32,sy+9,fill='#c87d65',outline='#8b4938');cv.create_line(sx+16,sy+4,sx+10,sy+4,fill=INK,width=2)
        cv.create_line(sx,sy+19,sx,ground-4,fill='#8b5cc7',width=9)
        cv.create_line(18,ground,w-18,ground,fill='#c9b99a',width=2)

    def build_charcuterie_evaporator_lesson(self):
        page=self.pages['charcuterie_evaporator_lesson']
        frame=ttk.Frame(page,padding=(55,34));frame.pack(fill='both',expand=True)
        self.charcuterie_lesson_back=ttk.Button(frame,text='←  Back',command=self.previous_charcuterie_lesson)
        self.charcuterie_lesson_back.pack(anchor='w',pady=(0,10))
        self.charcuterie_lesson_title=ttk.Label(frame,text='',font=(FONT,28,'bold'),anchor='center',justify='center');self.charcuterie_lesson_title.pack(fill='x')
        self.charcuterie_lesson_text=ttk.Label(frame,text='',font=(FONT,16),wraplength=980,anchor='center',justify='center');self.charcuterie_lesson_text.pack(fill='x',pady=(16,18))
        self.charcuterie_lesson_canvas=tk.Canvas(frame,bg='#f1f7f4',highlightthickness=2,highlightbackground='#b8d4ca',cursor='')
        self.charcuterie_lesson_canvas.pack(fill='both',expand=True,pady=(0,18));self.charcuterie_lesson_canvas.bind('<Button-1>',self.charcuterie_lesson_click)
        self.charcuterie_lesson_instruction=ttk.Label(frame,text='',font=(FONT,14,'bold'),anchor='center',foreground='#9b7415');self.charcuterie_lesson_instruction.pack(fill='x',pady=(0,10))
        self.charcuterie_lesson_continue=ttk.Button(frame,text='Continue',style='Accent.TButton',command=self.next_charcuterie_lesson)
        self.charcuterie_lesson_continue.pack(anchor='center',ipadx=38,ipady=10)

    def show_charcuterie_evaporator_lesson(self):
        self.charcuterie_lesson_step=0;self.show_screen('charcuterie_evaporator_lesson');self.render_charcuterie_lesson()

    def next_charcuterie_lesson(self):
        if getattr(self,'charcuterie_lesson_step',0)>=4:
            self.charcuterie_evaporator_callout=False;self.show_screen('charcuterie');self.render_charcuterie_state();return
        self.charcuterie_lesson_step+=1;self.render_charcuterie_lesson()

    def previous_charcuterie_lesson(self):
        if getattr(self,'charcuterie_lesson_step',0)>0:
            self.charcuterie_lesson_step-=1;self.render_charcuterie_lesson()
        else:
            self.show_screen('charcuterie');self.root.update_idletasks();self.render_charcuterie_state()

    def render_charcuterie_lesson(self):
        pages=(
            ('MASS FLOW HAS REACHED ITS LIMIT',
             'You moved as much refrigerant as possible, but increasing mass flow is no longer improving the refrigerator.\n\nMass flow tells us how much refrigerant moves each second. Another device controls how quickly thermal energy can enter the refrigerant.'),
            ('MEET THE EVAPORATOR',
             'The evaporator receives cold, low-pressure refrigerant. Thermal energy leaves the meats, cheeses, and water and enters the refrigerant here. The refrigerant boils as it absorbs that energy.'),
            ('TWO CONTROLS WORK TOGETHER',''),
            ('TWO WAYS TO LOOK INSIDE',''),
            ('NOW EXPLORE THE DEVICE',
             'The evaporator is now available in the component tray. In the challenge, drag its card out of the left tray and drop the visible symbol into the blank PLACE DEVICE HERE rectangle. The refrigerant begins moving only after the device is connected.'))
        title,text=pages[self.charcuterie_lesson_step];self.charcuterie_lesson_title.configure(text=title);self.charcuterie_lesson_text.configure(text=text)
        final=self.charcuterie_lesson_step==4
        self.charcuterie_lesson_instruction.configure(text='')
        self.charcuterie_lesson_continue.configure(text='Continue to challenge' if final else 'Continue')
        if not self.charcuterie_lesson_continue.winfo_manager():self.charcuterie_lesson_continue.pack(anchor='center',ipadx=38,ipady=10)
        self.charcuterie_lesson_canvas.configure(cursor='')
        self.draw_charcuterie_lesson()

    def draw_charcuterie_lesson(self):
        if not hasattr(self,'charcuterie'):return
        cv=self.charcuterie_lesson_canvas;cv.delete('all');w=max(900,cv.winfo_width());h=max(420,cv.winfo_height())
        x0,y0,x1,y1=95,85,w-95,h-85;cv.create_line(x0,y0,x1,y0,x1,y1,x0,y1,x0,y0,fill='#398f7d',width=16,joinstyle='round')
        fraction=(self.charcuterie.mass_flow-CharcuterieSession.MIN_MASS_FLOW)/(CharcuterieSession.MAX_MASS_FLOW-CharcuterieSession.MIN_MASS_FLOW)
        count=7+round(20*fraction);speed=.025+.10*fraction
        for index in range(count):
            phase=(self.clock*speed+index/count)%1;x,y=self.onboarding_loop_point(phase,x0,y0,x1,y1)
            cv.create_oval(x-7,y-7,x+7,y+7,fill=self.refrigerant_state_color(phase),outline='#28444f',width=2)
        cv.create_text(w/2,35,text=f'{self.charcuterie.mass_flow:.4f} kg/s circulating',fill=MASS_FLOW_COLOR,font=(FONT,15,'bold'))
        if self.charcuterie_lesson_step==0:
            cv.create_text(w/2,h/2,text='MORE FLOW ALONE IS NOT ENOUGH\nTHE EVAPORATOR SETTING ALSO MATTERS',fill=HOT_COLOR,font=(FONT,22,'bold'),justify='center')
            self.charcuterie_lesson_evaporator_box=None
        elif self.charcuterie_lesson_step==2:
            self.charcuterie_lesson_evaporator_box=None
            panel_top,panel_bottom=h/2-145,h/2+145
            cv.create_rectangle(w/2-350,panel_top,w/2+350,panel_bottom,fill='#fffdf9',outline='#d2a825',width=4)
            cv.create_text(w/2,panel_top+38,text='REMEMBER, ALL TUNABLE PARAMETERS:',fill=INK,font=(FONT,17,'bold'))
            cv.create_text(w/2,panel_top+95,text='ṁ',fill=MASS_FLOW_COLOR,font=(FONT,31,'bold'))
            cv.create_text(w/2,panel_top+136,text='AND',fill=INK,font=(FONT,12,'bold'))
            cv.create_text(w/2,panel_top+180,text='Q̇',fill=HOT_COLOR,font=(FONT,31,'bold'))
            cv.create_text(w/2,panel_top+242,text='WILL DETERMINE YOUR REFRIGERATOR\'S SUCCESS',fill=INK,font=(FONT,16,'bold'),justify='center')
        elif self.charcuterie_lesson_step==3:
            self.charcuterie_lesson_evaporator_box=None
            panel_top,panel_bottom=h/2-150,h/2+150
            cv.create_rectangle(w/2-390,panel_top,w/2+390,panel_bottom,fill='#fffdf9',outline='#398f7d',width=4)
            cv.create_text(w/2,panel_top+34,text='OPEN AN INTRODUCED COMPONENT TWO WAYS',fill=INK,font=(FONT,17,'bold'))
            left_x,right_x=w/2-190,w/2+190
            cv.create_rectangle(left_x-145,panel_top+68,left_x+145,panel_bottom-28,fill='#f1f7f4',outline='#55746b',width=3)
            self.draw_detailed_evaporator(cv,left_x-56,panel_top+95,112,52)
            cv.create_text(left_x,panel_top+173,text='CLICK THE DEVICE\nON THE REFRIGERANT LOOP',fill=INK,font=(FONT,13,'bold'),justify='center')
            cv.create_rectangle(right_x-145,panel_top+68,right_x+145,panel_bottom-28,fill='#dff3ec',outline='#398f7d',width=4)
            self.draw_detailed_evaporator(cv,right_x-56,panel_top+89,112,52)
            cv.create_text(right_x,panel_top+158,text='EVAPORATOR',fill=INK,font=(FONT,12,'bold'))
            cv.create_text(right_x,panel_top+202,text='SELECT ITS ACTIVE CARD IN THE\nCOMPONENT TRAY ON THE LEFT',fill='#398f7d',font=(FONT,12,'bold'),justify='center')
        else:
            ex,ey,ew,eh=w/2-155,h/2-75,310,150;self.charcuterie_lesson_evaporator_box=(ex,ey,ex+ew,ey+eh)
            pulse=5+3*math.sin(self.clock*5);cv.create_rectangle(ex-pulse,ey-pulse,ex+ew+pulse,ey+eh+pulse,fill='#fff8cf',outline='#d2a825',width=5)
            self.draw_detailed_evaporator(cv,ex,ey,ew,eh)
            cv.create_text(w/2,ey+eh+35,text='EVAPORATOR',fill=INK,font=(FONT,17,'bold'))
            cv.create_line(x0+130,y1-18,ex-18,ey+eh/2,fill=HOT_COLOR,width=6,arrow='last')
            cv.create_text((x0+130+ex)/2,ey+eh/2-28,text='THERMAL ENERGY FROM\nFOOD + WATER',fill=HOT_COLOR,font=(FONT,11,'bold'),justify='center')

    def charcuterie_lesson_click(self,event):
        return

    def build_charcuterie_evaporator_detail(self):
        page=self.pages['charcuterie_evaporator_detail']
        header=ttk.Frame(page,padding=(28,18,28,8));header.pack(fill='x')
        ttk.Button(header,text='←  Back to Main Screen',command=self.close_charcuterie_evaporator_detail).pack(side='left',ipadx=12,ipady=6)
        ttk.Label(header,text='LOOK INSIDE THE EVAPORATOR',font=(FONT,25,'bold'),anchor='center').place(relx=.5,rely=.5,anchor='center')
        ttk.Button(header,text='TEST MY FRIDGE',style='TestFridge.TButton',command=self.run_charcuterie_from_evaporator).pack(side='right')
        ttk.Label(page,text='Watch the refrigerant absorb thermal energy and change as it flows through the evaporator.',
                  font=(FONT,14,'bold'),foreground=HOT_COLOR,anchor='center').pack(fill='x',pady=(5,8))
        self.charcuterie_detail_canvas=tk.Canvas(page,bg='#f1f7f4',highlightthickness=2,highlightbackground='#b8d4ca')
        self.charcuterie_detail_canvas.pack(fill='both',expand=True,padx=28,pady=(0,12))
        self.charcuterie_visual_guide_button=ttk.Button(self.charcuterie_detail_canvas,text='Visual Guide',
            style='Callout.TButton',command=lambda:self.open_device_visual_guide('evaporator'))
        control_border=tk.Frame(page,bg=HOT_COLOR,padx=4,pady=4)
        control_border.pack(padx=250,pady=(0,12),fill='x')
        control=tk.Frame(control_border,bg='#fff8f1',padx=20,pady=10);control.pack(fill='both',expand=True)
        parameter_row=tk.Frame(control,bg='#fff8f1');parameter_row.pack(fill='x',pady=(0,6))
        self.charcuterie_detail_mass_flow_text=tk.StringVar(value='ṁ = 0.0010 kg/s')
        tk.Label(parameter_row,textvariable=self.charcuterie_detail_mass_flow_text,font=(FONT,13,'bold'),fg=MASS_FLOW_COLOR,bg='#fff8f1').pack(side='left',expand=True)
        self.charcuterie_evaporator_capacity_text=tk.StringVar(value='Q̇ = 130 W')
        tk.Label(parameter_row,textvariable=self.charcuterie_evaporator_capacity_text,font=(FONT,13,'bold'),fg=HOT_COLOR,bg='#fff8f1').pack(side='left',expand=True)
        tk.Label(control,text='EVAPORATOR HEAT-ABSORPTION SETTING',font=(FONT,12,'bold'),fg=HOT_COLOR,bg='#fff8f1').pack()
        slider_row=tk.Frame(control,bg='#fff8f1');slider_row.pack(fill='x')
        self.charcuterie_evaporator_capacity=tk.DoubleVar(value=130.0)
        slider_shell=tk.Frame(slider_row,bg='#8f2f2f',relief='raised',bd=3,padx=4,pady=4);slider_shell.pack(side='left',fill='x',expand=True)
        self.charcuterie_evaporator_slider=tk.Scale(slider_shell,from_=100,to=220,orient='horizontal',length=500,
            variable=self.charcuterie_evaporator_capacity,command=self.change_charcuterie_evaporator_capacity,
            showvalue=False,resolution=5,bg='#fff1f0',troughcolor='#ef9994',activebackground=HOT_COLOR,
            highlightbackground='#ef9994',highlightcolor=HOT_COLOR,highlightthickness=2,bd=3,relief='raised')
        self.charcuterie_evaporator_slider.pack(fill='x',expand=True)
        self.charcuterie_evaporator_notches=tk.Canvas(slider_shell,height=25,bg='#fff1f0',highlightthickness=0)
        self.charcuterie_evaporator_notches.pack(fill='x')
        self.charcuterie_evaporator_notches.bind('<Configure>',self.draw_evaporator_slider_notches)
        value_border=tk.Frame(slider_row,bg=HOT_COLOR,padx=3,pady=3);value_border.pack(side='left',padx=(16,0))
        self.charcuterie_evaporator_slider_value=tk.StringVar(value='130 W')
        tk.Label(value_border,textvariable=self.charcuterie_evaporator_slider_value,font=(FONT,16,'bold'),fg=HOT_COLOR,
                 bg='#fffdf9',padx=18,pady=9).pack()
        note=tk.Frame(page,bg='#fff8cf',highlightbackground='#d2a825',highlightthickness=3,padx=24,pady=13)
        note.pack(fill='x',padx=170,pady=(0,22))
        tk.Label(note,text='WHAT TO NOTICE',font=(FONT,12,'bold'),fg='#8a6816',bg='#fff8cf',anchor='center').pack(fill='x')
        tk.Label(note,text=('Cold, low-pressure liquid enters on the left. Thermal energy from the food and water enters the refrigerant.\n'
                            'Warmer, low-pressure vapor leaves on the right. Higher power is not automatically a better solution.'),
                 font=(FONT,13,'bold'),fg=INK,bg='#fff8cf',justify='center',anchor='center').pack(fill='x',pady=(7,0))

    def close_charcuterie_evaporator_detail(self):
        if self.evaporator_detail_return_screen=='component_round':
            self.show_screen('component_round');self.root.update_idletasks();self.render_component_round()
        else:
            self.show_screen('charcuterie');self.root.update_idletasks();self.render_charcuterie_state()

    def run_charcuterie_from_evaporator(self):
        if self.evaporator_detail_return_screen=='component_round':
            self.show_screen('component_round');self.root.update_idletasks();self.run_component_round()
        else:
            self.show_screen('charcuterie');self.root.update_idletasks();self.render_charcuterie_state();self.run_charcuterie()

    def change_charcuterie_evaporator_capacity(self,value):
        session=self.current_evaporator_session()
        if session is None:return
        if session.set_evaporator_capacity(float(value)):
            self.charcuterie_evaporator_capacity_text.set(f'Q̇ = {session.evaporator_capacity_w:.0f} W')
            self.charcuterie_evaporator_slider_value.set(f'{session.evaporator_capacity_w:.0f} W')
            self.draw_charcuterie_evaporator_detail()

    def draw_evaporator_slider_notches(self,event=None):
        cv=self.charcuterie_evaporator_notches;cv.delete('all');w=max(220,cv.winfo_width());left,right=18,w-18
        values=tuple(range(100,221,5))
        for index,value in enumerate(values):
            x=left+(right-left)*index/(len(values)-1)
            height=13 if value%10==0 else 8
            cv.create_line(x,1,x,height,fill=HOT_COLOR,width=3 if value%10==0 else 2)
            if value in (100,120,140,160,180,200,220):cv.create_text(x,21,text=str(value),fill=INK,font=(FONT,8,'bold'))

    def open_device_visual_guide(self,name):
        """Explain the state-first visual language shared by every device."""
        titles={'evaporator':'EVAPORATOR','compressor':'COMPRESSOR','condenser':'CONDENSER','valve':'EXPANSION VALVE'}
        states=(
            ('Liquid',LIQUID_COLOR,'Blue particles are high-pressure liquid refrigerant.'),
            ('Liquid–vapor mixture',MIXTURE_COLOR,'Teal particles represent liquid and vapor existing together.'),
            ('Vapor',VAPOR_COLOR,'Gold particles are low-pressure refrigerant vapor.'),
            ('Superheated vapor',SUPERHEATED_COLOR,'Orange particles are vapor heated above saturation.'))
        device_cue={
            'evaporator':('Control effect','A higher setting makes boiling happen earlier, so more of the coil contains vapor.'),
            'compressor':('Control effect','More compressor power spins the shaft faster and creates superheated vapor earlier.'),
            'condenser':('Control effect','The slider changes Δz. At 0 m the inlet and outlet align; increasing Δz raises the outlet so the elevation change is visible.'),
            'valve':('Control effect','Opening is effective flow area. It changes the throat width and the outlet jet speed.')}
        win=tk.Toplevel(self.root);win.title(f'{titles[name]} visual guide');win.geometry('700x650');win.configure(bg=CREAM);win.transient(self.root)
        card=ttk.Frame(win,padding=26);card.pack(fill='both',expand=True)
        ttk.Label(card,text=f'{titles[name]} • VISUAL GUIDE',font=(FONT,20,'bold'),anchor='center').pack(fill='x')
        ttk.Label(card,text='Particle color always identifies refrigerant state. Motion and position show the qualitative effect of your controls.',
                  font=(FONT,11,'bold'),foreground=MUTED,wraplength=570,justify='center').pack(fill='x',pady=(8,18))
        rows=[(heading,copy,color) for heading,color,copy in states]+[(device_cue[name][0],device_cue[name][1],None)]
        for heading,copy,color in rows:
            row=tk.Frame(card,bg='#fffdf9',highlightbackground='#c7d7d2',highlightthickness=1,padx=14,pady=10);row.pack(fill='x',pady=4)
            swatch=tk.Canvas(row,width=38,height=38,bg='#fffdf9',highlightthickness=0);swatch.pack(side='left',padx=(0,12))
            if color:
                swatch.create_oval(4,4,34,34,fill=color,outline=INK,width=2)
            else:
                swatch.create_line(4,29,30,9,fill='#fffdf9',width=9,arrow='last',arrowshape=(15,17,8))
                swatch.create_line(4,29,30,9,fill='#8b5cc7',width=3,arrow='last',arrowshape=(12,14,6))
            text=tk.Frame(row,bg='#fffdf9');text.pack(side='left',fill='x',expand=True)
            tk.Label(text,text=heading,font=(FONT,11,'bold'),fg=INK,bg='#fffdf9',anchor='w').pack(fill='x')
            tk.Label(text,text=copy,font=(FONT,10),fg=INK,bg='#fffdf9',anchor='w',justify='left',wraplength=500).pack(fill='x')
        ttk.Button(card,text='Back to animation',style='Accent.TButton',command=win.destroy).pack(pady=(18,0),ipadx=20,ipady=7)

    def open_refrigerant_state_guide(self):
        """State-color key available from every main refrigerator screen."""
        win=tk.Toplevel(self.root);win.title('Refrigerant state visual guide');win.geometry('690x560');win.configure(bg=CREAM);win.transient(self.root)
        card=ttk.Frame(win,padding=26);card.pack(fill='both',expand=True)
        ttk.Label(card,text='REFRIGERANT STATE • VISUAL GUIDE',font=(FONT,20,'bold'),anchor='center').pack(fill='x')
        ttk.Label(card,text='On the teaching screens, particle color identifies the refrigerant state as it travels through the cycle.',
                  font=(FONT,11,'bold'),foreground=MUTED,wraplength=600,justify='center').pack(fill='x',pady=(8,18))
        states=(('Liquid',LIQUID_COLOR,'Blue • condensed refrigerant'),
                ('Liquid–vapor mixture',MIXTURE_COLOR,'Teal • liquid and vapor together'),
                ('Vapor',VAPOR_COLOR,'Gold • fully vaporized refrigerant'),
                ('Superheated vapor',SUPERHEATED_COLOR,'Orange • vapor heated above saturation'))
        for title,color,copy in states:
            row=tk.Frame(card,bg='#fffdf9',highlightbackground='#c7d7d2',highlightthickness=1,padx=16,pady=11);row.pack(fill='x',pady=4)
            icon=tk.Canvas(row,width=42,height=42,bg='#fffdf9',highlightthickness=0);icon.pack(side='left',padx=(0,14))
            icon.create_oval(4,4,38,38,fill=color,outline='#28444f',width=3)
            labels=tk.Frame(row,bg='#fffdf9');labels.pack(side='left',fill='x',expand=True)
            tk.Label(labels,text=title,font=(FONT,12,'bold'),fg=INK,bg='#fffdf9',anchor='w').pack(fill='x')
            tk.Label(labels,text=copy,font=(FONT,10),fg=INK,bg='#fffdf9',anchor='w').pack(fill='x')
        ttk.Button(card,text='Back to the refrigerator',style='Accent.TButton',command=win.destroy).pack(pady=(18,0),ipadx=20,ipady=7)

    def build_charcuterie(self):
        """The sequel intentionally mirrors the onboarding screen."""
        page=self.pages['charcuterie'];body=ttk.Frame(page,padding=(42,12));body.pack(fill='both',expand=True)
        temperature=tk.Frame(body,bg='#fff9f3',highlightbackground='#dfc7b4',highlightthickness=1,padx=20,pady=12)
        temperature.pack(fill='x',pady=(0,12))
        self.charcuterie_temperature=tk.StringVar(value='Starting charcuterie temperature: 72.0°F')
        tk.Label(temperature,text="COOL TAYLOR SWIFT'S POST-SHOW CHARCUTERIE SAFELY",font=(FONT,9,'bold'),fg=MASS_FLOW_COLOR,bg='#fff9f3').grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,4))
        tk.Label(temperature,textvariable=self.charcuterie_temperature,font=(FONT,23,'bold'),fg=INK,bg='#fff9f3').grid(row=1,column=0,sticky='w')
        target_border=tk.Frame(temperature,bg=TARGET_COLOR,padx=3,pady=3);target_border.grid(row=1,column=1,sticky='w',padx=(24,0))
        tk.Label(target_border,text='SAFE TARGET  36–41°F',font=(FONT,15,'bold'),fg=TARGET_COLOR,bg='#e8f6ef',padx=17,pady=8).pack()
        self.charcuterie_hints_button=tk.Frame(temperature,bg='#111111',padx=5,pady=5,takefocus=1,cursor='hand2')
        hint_face=tk.Frame(self.charcuterie_hints_button,bg='#f6d85b',padx=16,pady=8);hint_face.pack(fill='both',expand=True)
        hint_icon=tk.Canvas(hint_face,width=40,height=34,bg='#f6d85b',highlightthickness=0,cursor='hand2');hint_icon.pack(side='left',padx=(0,10))
        hint_icon.create_oval(11,5,29,22,outline='#111111',width=3);hint_icon.create_line(14,21,16,27,24,27,27,21,fill='#111111',width=3,smooth=True);hint_icon.create_line(16,31,24,31,fill='#111111',width=3)
        for ray in ((20,0,20,4),(4,8,9,11),(31,10,37,7),(5,24,10,20),(30,21,36,25)):hint_icon.create_line(*ray,fill='#111111',width=2)
        hint_label=tk.Label(hint_face,text='hints',font=(FONT,13,'bold'),fg='#111111',bg='#f6d85b',cursor='hand2',width=8)
        hint_label.pack(side='left')
        for widget in (self.charcuterie_hints_button,hint_face,hint_icon,hint_label):widget.bind('<Button-1>',lambda e:self.open_charcuterie_hints())
        self.charcuterie_hints_button.grid(row=1,column=2,sticky='e',padx=(28,0));self.charcuterie_hints_button.grid_remove();temperature.columnconfigure(2,weight=1)

        self.charcuterie_gauge=tk.Canvas(body,height=158,bg=CREAM,highlightthickness=0);self.charcuterie_gauge.pack(fill='x',pady=(0,8))
        self.charcuterie_story=tk.Canvas(body,height=150,bg='#fff8e8',highlightthickness=0)
        self.charcuterie_speed_button=ttk.Button(self.charcuterie_story,textvariable=self.decision_speed_text,width=7,
            style='Speed.TButton',command=self.toggle_decision_speed)
        play=ttk.Frame(body);play.pack(fill='both',expand=True);self.charcuterie_play=play
        play.columnconfigure(0,minsize=140);play.columnconfigure(1,weight=1);play.columnconfigure(2,minsize=250);play.rowconfigure(0,weight=1)

        component_tray=tk.Frame(play,bg='#d8e8e3',highlightbackground='#55746b',highlightthickness=3,padx=5,pady=7);self.charcuterie_component_tray=component_tray
        component_tray.grid(row=0,column=0,sticky='nsew',padx=(0,10))
        tk.Label(component_tray,text='COMPONENTS',font=(FONT,11,'bold'),fg=INK,bg='#d8e8e3').pack(fill='x',pady=(0,7))
        tk.Label(component_tray,text='Select an available device\nto look inside.',font=(FONT,8,'bold'),fg=MUTED,bg='#d8e8e3',justify='center').pack(fill='x',pady=(0,8))
        self.charcuterie_component_rows={}
        for name,label in (('evaporator','EVAPORATOR'),('compressor','COMPRESSOR'),('condenser','CONDENSER'),('valve','EXPANSION\nVALVE')):
            row=tk.Frame(component_tray,bg='#e1e4e3',highlightbackground='#a9afad',highlightthickness=2,padx=4,pady=4,cursor='arrow')
            row.pack(fill='x',pady=3)
            icon=tk.Canvas(row,width=40,height=34,bg='#e1e4e3',highlightthickness=0);icon.pack(side='left',padx=(0,4))
            if name=='evaporator':
                icon.create_rectangle(3,4,37,30,outline='#7e8784',width=2)
                icon.create_line(7,9,33,9,33,17,7,17,7,25,33,25,fill='#7e8784',width=3,smooth=True)
            elif name=='compressor':icon.create_oval(6,3,34,31,outline='#7e8784',width=3);icon.create_polygon(15,9,30,17,15,25,outline='#7e8784',fill='',width=2)
            elif name=='condenser':icon.create_line(4,7,36,7,4,17,36,17,4,27,36,27,fill='#7e8784',width=3)
            else:icon.create_polygon(5,6,20,17,5,28,35,6,20,17,35,28,outline='#7e8784',fill='',width=2)
            text_frame=tk.Frame(row,bg='#e1e4e3');text_frame.pack(side='left',fill='both',expand=True)
            name_label=tk.Label(text_frame,text=label,font=(FONT,8,'bold'),fg='#777d7b',bg='#e1e4e3',justify='left',anchor='w');name_label.pack(fill='x')
            status=tk.Label(text_frame,text='LOCKED',font=(FONT,7,'bold'),fg='#969c9a',bg='#e1e4e3',anchor='w');status.pack(fill='x')
            self.charcuterie_component_rows[name]=(row,icon,text_frame,name_label,status)
            for widget in (row,icon,text_frame,name_label,status):
                widget.bind('<ButtonPress-1>',lambda event,n=name:self.begin_device_drag(event,n,'charcuterie'))
                widget.bind('<B1-Motion>',self.move_device_drag);widget.bind('<ButtonRelease-1>',self.end_device_drag)
        self.charcuterie_cycle=tk.Canvas(play,bg='#f1f7f4',highlightthickness=1,highlightbackground='#b8d4ca',height=520,cursor='')
        self.charcuterie_state_guide_button=ttk.Button(self.charcuterie_cycle,text='Visual Guide',style='Callout.TButton',command=self.open_refrigerant_state_guide)
        self.charcuterie_cycle.grid(row=0,column=1,sticky='nsew',padx=(0,18));self.charcuterie_cycle.bind('<Button-1>',self.charcuterie_cycle_click)
        self.charcuterie_look_inside_button=ttk.Button(self.charcuterie_cycle,text='LOOK INSIDE EVAPORATOR',
            style='Callout.TButton',command=self.open_charcuterie_evaporator_detail)

        control_border=tk.Frame(play,bg=MASS_FLOW_COLOR,padx=3,pady=3);control_border.grid(row=0,column=2,sticky='nsew')
        control=tk.Frame(control_border,bg='#fff8f1',padx=20,pady=14);control.pack(fill='both',expand=True)
        tk.Label(control,text='CONTROL DECK',font=(FONT,9,'bold'),fg=MUTED,bg='#fff8f1').pack()
        tk.Label(control,text='GLOBAL MASS FLOW',font=(FONT,14,'bold'),fg=MASS_FLOW_COLOR,bg='#fff8f1').pack(pady=(2,6))
        self.charcuterie_flow=tk.DoubleVar(value=CharcuterieSession.DEFAULT_MASS_FLOW)
        slider_border=tk.Frame(control,bg='#9b4613',relief='raised',bd=3,padx=4,pady=4);slider_border.pack(pady=5)
        self.charcuterie_slider=tk.Scale(slider_border,from_=CharcuterieSession.MAX_MASS_FLOW,to=CharcuterieSession.MIN_MASS_FLOW,
            variable=self.charcuterie_flow,command=self.change_charcuterie_flow,orient='vertical',length=250,width=66,sliderlength=76,
            showvalue=False,resolution=.0001,takefocus=1,bg='#fff0e2',troughcolor='#f2ae76',activebackground=MASS_FLOW_COLOR,
            highlightbackground='#f7c59f',highlightcolor=MASS_FLOW_COLOR,highlightthickness=2,bd=3,relief='raised')
        self.charcuterie_slider.pack()
        self.charcuterie_flow_text=tk.StringVar(value=f'{CharcuterieSession.DEFAULT_MASS_FLOW:.4f} kg/s')
        value_border=tk.Frame(control,bg=MASS_FLOW_COLOR,padx=3,pady=3);value_border.pack(fill='x',pady=(5,2))
        tk.Label(value_border,textvariable=self.charcuterie_flow_text,font=(FONT,15,'bold'),fg=MASS_FLOW_COLOR,bg='#fffdf9',pady=7).pack(fill='x')

        self.charcuterie_evaporator_controls=tk.Frame(control,bg='#fff8cf',highlightbackground='#d2a825',highlightthickness=3,padx=9,pady=8)
        tk.Label(self.charcuterie_evaporator_controls,text='EVAPORATOR PACKAGE',font=(FONT,11,'bold'),fg='#8a6816',bg='#fff8cf').pack()
        tk.Label(self.charcuterie_evaporator_controls,text='How much thermal energy can it absorb?',font=(FONT,8,'bold'),fg=INK,bg='#fff8cf',wraplength=220).pack(pady=(2,5))
        self.charcuterie_package_buttons={}
        packages=tk.Frame(self.charcuterie_evaporator_controls,bg='#fff8cf');packages.pack(fill='x')
        for package,label in (('small','SMALL\n220 W'),('medium','MEDIUM\n255 W'),('large','LARGE\n340 W')):
            button=tk.Button(packages,text=label,font=(FONT,8,'bold'),command=lambda p=package:self.change_charcuterie_package(p),
                             bg='#e7eceb',fg=INK,activebackground='#f6d85b',relief='raised',bd=2,padx=5,pady=4)
            button.pack(side='left',fill='x',expand=True,padx=2);self.charcuterie_package_buttons[package]=button

        self.charcuterie_calculator_button=tk.Frame(control,bg='#111111',padx=3,pady=3,takefocus=1,cursor='hand2')
        calc_face=tk.Frame(self.charcuterie_calculator_button,bg='#e7eceb',padx=12,pady=6);calc_face.pack(fill='both',expand=True)
        calc_icon=tk.Canvas(calc_face,width=32,height=32,bg='#e7eceb',highlightthickness=0,cursor='hand2');calc_icon.pack(side='left',padx=(0,8))
        calc_icon.create_rectangle(5,2,27,30,outline='#111111',width=3);calc_icon.create_rectangle(9,6,23,12,outline='#111111',width=2)
        for x,y in ((10,17),(19,17),(10,24),(20,24)):calc_icon.create_oval(x-2,y-2,x+2,y+2,fill='#111111',outline='')
        calc_label=tk.Label(calc_face,text='Open calculator',font=(FONT,10,'bold'),fg=INK,bg='#e7eceb',cursor='hand2');calc_label.pack(side='left',expand=True)
        for widget in (self.charcuterie_calculator_button,calc_face,calc_icon,calc_label):widget.bind('<Button-1>',lambda e:self.open_charcuterie_calculator())
        self.charcuterie_calculator_button.pack(fill='x',pady=(9,0))

        self.charcuterie_result=ttk.Frame(body,padding=(18,12))
        self.charcuterie_result_detail=ttk.Label(self.charcuterie_result,text='',font=(FONT,15,'bold'),wraplength=900,anchor='center',justify='center');self.charcuterie_result_detail.pack(fill='x')
        remember=tk.Frame(self.charcuterie_result,bg='#d2a825',padx=3,pady=3);remember.pack(fill='x',pady=(14,0));self.charcuterie_remember=remember;remember_inner=tk.Frame(remember,bg='#fff8cf',padx=22,pady=12);remember_inner.pack(fill='both',expand=True)
        tk.Label(remember_inner,text='REMEMBER:',font=(FONT,12,'bold'),fg='#8a6816',bg='#fff8cf',anchor='w').pack(fill='x')
        tk.Label(remember_inner,text='Q̇ carried by refrigerant = ṁ(h₂ − h₁)',font=(FONT,14,'bold'),fg=INK,bg='#fff8cf',anchor='w').pack(fill='x',pady=(8,3))
        tk.Label(remember_inner,text='Actual cooling is limited by the evaporator package.',font=(FONT,14,'bold'),fg=INK,bg='#fff8cf',anchor='w').pack(fill='x',pady=(3,0))

        actions=ttk.Frame(body);actions.pack(fill='x',pady=(12,0))
        ttk.Button(actions,text='Return to Title',command=self.return_to_title).pack(side='left',padx=(0,12),ipadx=12,ipady=7)
        # The offset dark backing reads as a drop shadow and makes this moving
        # primary action feel like the same physical control wherever it appears.
        self.charcuterie_run_shell=tk.Frame(actions,bg='#42665b',padx=5,pady=5)
        self.charcuterie_run_button=ttk.Button(self.charcuterie_run_shell,text='TEST MY FRIDGE',
                                               style='CharTest.TButton',command=self.run_charcuterie)
        self.charcuterie_run_button.grid(row=0,column=0,ipadx=28,ipady=2)
        self.charcuterie_run_shell.pack(anchor='center')
        self.charcuterie_retry_button=ttk.Button(actions,text='↶  Try Again',style='SecondaryRetry.TButton',command=self.retry_charcuterie)
        self.charcuterie_continue_button=ttk.Button(actions,text='Continue  →',style='PrimaryContinue.TButton',command=self.finish_charcuterie_sequence)
        self.charcuterie_calculator_window=None;self.charcuterie_hints_window=None;self.charcuterie_device_window=None;self.charcuterie_detail_window=None
        self.charcuterie_evaporator_callout=False

    def build_component_progression(self):
        """One reusable, paced shell for compressor, condenser and valve."""
        brief=self.pages['component_brief'];card=ttk.Frame(brief,padding=(55,42),relief='solid',borderwidth=1)
        card.place(relx=.5,rely=.49,anchor='center',relwidth=.78)
        self.component_brief_title=tk.StringVar();self.component_brief_story=tk.StringVar()
        ttk.Label(card,textvariable=self.component_brief_title,font=(FONT,25,'bold'),anchor='center').pack(fill='x')
        ttk.Label(card,textvariable=self.component_brief_story,font=(FONT,15),anchor='center',wraplength=900,justify='center').pack(fill='x',pady=(26,28))
        ttk.Button(card,text='→',style='Accent.TButton',command=lambda:self.show_component_demo('success'),width=10).pack(ipadx=28,ipady=9)

        for name,mood,color,bg,next_command in (
                ('component_success_demo','success',TARGET_COLOR,'#f2fbf6',lambda:self.show_component_demo('failure')),
                ('component_failure_demo','failure',HOT_COLOR,'#fff4f3',self.show_component_lesson)):
            page=self.pages[name];demo=ttk.Frame(page,padding=(45,30),relief='solid',borderwidth=1)
            demo.place(relx=.5,rely=.5,anchor='center',relwidth=.80,relheight=.84)
            title=tk.StringVar();copy=tk.StringVar();setattr(self,f'component_{mood}_title',title);setattr(self,f'component_{mood}_copy',copy)
            ttk.Label(demo,textvariable=title,font=(FONT,24,'bold'),foreground=color,anchor='center').pack(fill='x')
            ttk.Label(demo,textvariable=copy,font=(FONT,15),wraplength=880,justify='center',anchor='center').pack(fill='x',pady=(14,10))
            canvas=tk.Canvas(demo,height=300,bg=bg,highlightthickness=1,highlightbackground=color);canvas.pack(fill='both',expand=True,pady=8)
            setattr(self,f'component_{mood}_canvas',canvas)
            next_button=ttk.Button(demo,text='Meet the new device  →' if mood=='failure' else '→',style='Accent.TButton',command=next_command,width=22)
            next_button.pack(ipadx=30,ipady=9,pady=(8,0))
            if mood=='failure':self.component_failure_next_button=next_button

        lesson=self.pages['component_lesson'];lesson_card=ttk.Frame(lesson,padding=(58,38),relief='solid',borderwidth=1)
        lesson_card.place(relx=.5,rely=.5,anchor='center',relwidth=.82,relheight=.84)
        self.component_lesson_back=ttk.Button(lesson_card,text='←  Back',command=self.previous_component_lesson)
        self.component_lesson_back.pack(anchor='w',pady=(0,10))
        self.component_lesson_step=tk.StringVar();self.component_lesson_title=tk.StringVar();self.component_lesson_copy=tk.StringVar()
        ttk.Label(lesson_card,textvariable=self.component_lesson_step,font=(FONT,10,'bold'),foreground=MASS_FLOW_COLOR,anchor='center').pack(fill='x')
        ttk.Label(lesson_card,textvariable=self.component_lesson_title,font=(FONT,27,'bold'),wraplength=900,anchor='center',justify='center').pack(fill='x',pady=(8,10))
        ttk.Label(lesson_card,textvariable=self.component_lesson_copy,font=(FONT,14),wraplength=920,justify='center',anchor='center').pack(fill='x')
        self.component_lesson_canvas=tk.Canvas(lesson_card,height=245,bg='#f1f7f4',highlightthickness=1,highlightbackground='#b8d4ca')
        self.component_lesson_canvas.pack(fill='both',expand=True,pady=18)
        self.component_lesson_next=ttk.Button(lesson_card,text='Continue',style='Accent.TButton',command=self.next_component_lesson)
        self.component_lesson_next.pack(anchor='e',ipadx=28,ipady=9)

        detail=self.pages['component_detail'];header=ttk.Frame(detail,padding=(28,18));header.pack(fill='x')
        ttk.Button(header,text='←  Back to Main Screen',command=self.back_from_component_detail).pack(side='left')
        self.component_detail_title=tk.StringVar();ttk.Label(header,textvariable=self.component_detail_title,font=(FONT,22,'bold'),anchor='center').pack(side='left',expand=True)
        ttk.Button(header,text='TEST MY FRIDGE',style='TestFridge.TButton',command=self.test_from_component_detail).pack(side='right')
        self.component_detail_canvas=tk.Canvas(detail,bg='#f1f7f4',highlightthickness=1,highlightbackground='#b8d4ca',height=430)
        self.component_detail_canvas.pack(fill='both',expand=True,padx=44,pady=(0,12))
        self.component_visual_guide_button=ttk.Button(self.component_detail_canvas,text='Visual Guide',
            style='Callout.TButton',command=lambda:self.open_device_visual_guide(self.component_selected or self.component_session.spec.component))
        self.component_control_panel=tk.Frame(detail,bg='#8b5cc7',padx=4,pady=4);self.component_control_panel.pack(fill='x',padx=230,pady=(0,16))
        self.component_control_inner=tk.Frame(self.component_control_panel,bg='#fff8f1',padx=20,pady=10);self.component_control_inner.pack(fill='both',expand=True)
        self.component_control_label=tk.StringVar();self.component_control_value=tk.StringVar()
        self.component_control_label_widget=tk.Label(self.component_control_inner,textvariable=self.component_control_label,font=(FONT,13,'bold'),fg='#8b5cc7',bg='#fff8f1');self.component_control_label_widget.pack()
        control_row=tk.Frame(self.component_control_inner,bg='#fff8f1');control_row.pack(fill='x',pady=(7,0))
        self.component_control_slider_shell=tk.Frame(control_row,bg='#5e388f',relief='raised',bd=3,padx=4,pady=4);self.component_control_slider_shell.pack(side='left',fill='x',expand=True)
        self.component_control_scale=tk.Scale(self.component_control_slider_shell,orient='horizontal',length=620,showvalue=False,command=self.change_component_control,
            bg='#f3edfa',troughcolor='#b89ad9',activebackground='#8b5cc7',highlightbackground='#b89ad9',highlightcolor='#8b5cc7',highlightthickness=2,bd=3,relief='raised')
        self.component_control_scale.pack(fill='x',expand=True)
        self.component_control_notches=tk.Canvas(self.component_control_slider_shell,height=25,bg='#f3edfa',highlightthickness=0);self.component_control_notches.pack(fill='x')
        self.component_control_notches.bind('<Configure>',lambda e:self.draw_component_control_notches())
        self.component_control_value_border=tk.Frame(control_row,bg='#8b5cc7',padx=3,pady=3);self.component_control_value_border.pack(side='left',padx=(16,0))
        self.component_control_value_widget=tk.Label(self.component_control_value_border,textvariable=self.component_control_value,font=(FONT,16,'bold'),fg='#8b5cc7',bg='#fffdf9',padx=18,pady=9);self.component_control_value_widget.pack()

        page=self.pages['component_round'];body=ttk.Frame(page,padding=(32,12));body.pack(fill='both',expand=True)
        head=tk.Frame(body,bg='#fff9f3',highlightbackground='#dfc7b4',highlightthickness=1,padx=20,pady=12);head.pack(fill='x',pady=(0,9))
        self.component_round_title=tk.StringVar();self.component_temperature=tk.StringVar();self.component_target=tk.StringVar()
        tk.Label(head,textvariable=self.component_round_title,font=(FONT,9,'bold'),fg=MASS_FLOW_COLOR,bg='#fff9f3').grid(row=0,column=0,columnspan=2,sticky='w')
        tk.Label(head,textvariable=self.component_temperature,font=(FONT,22,'bold'),fg=INK,bg='#fff9f3').grid(row=1,column=0,sticky='w',pady=(5,0))
        target_border=tk.Frame(head,bg=TARGET_COLOR,padx=3,pady=3);target_border.grid(row=1,column=1,padx=(24,0),pady=(5,0))
        self.component_target_label=tk.Label(target_border,textvariable=self.component_target,font=(FONT,14,'bold'),fg=TARGET_COLOR,bg='#e8f6ef',padx=16,pady=8)
        self.component_target_label.pack()
        self.component_hint_button=tk.Frame(head,bg='#111111',padx=5,pady=5,takefocus=1,cursor='hand2')
        component_hint_face=tk.Frame(self.component_hint_button,bg='#f6d85b',padx=16,pady=8);component_hint_face.pack(fill='both',expand=True)
        component_hint_icon=tk.Canvas(component_hint_face,width=40,height=34,bg='#f6d85b',highlightthickness=0,cursor='hand2');component_hint_icon.pack(side='left',padx=(0,10))
        component_hint_icon.create_oval(11,5,29,22,outline='#111111',width=3)
        component_hint_icon.create_line(14,21,16,27,24,27,27,21,fill='#111111',width=3,smooth=True)
        component_hint_icon.create_line(16,31,24,31,fill='#111111',width=3)
        for ray in ((20,0,20,4),(4,8,9,11),(31,10,37,7),(5,24,10,20),(30,21,36,25)):component_hint_icon.create_line(*ray,fill='#111111',width=2)
        component_hint_label=tk.Label(component_hint_face,text='hints',font=(FONT,13,'bold'),fg='#111111',bg='#f6d85b',cursor='hand2',width=8)
        component_hint_label.pack(side='left')
        for widget in (self.component_hint_button,component_hint_face,component_hint_icon,component_hint_label):widget.bind('<Button-1>',lambda e:self.open_component_hints())
        self.component_hint_button.bind('<Return>',lambda e:self.open_component_hints());self.component_hint_button.bind('<space>',lambda e:self.open_component_hints())
        self.component_hint_button.grid(row=1,column=2,sticky='e',padx=(24,0));self.component_hint_button.grid_remove();head.columnconfigure(0,weight=1)
        self.component_gauge=tk.Canvas(body,height=112,bg=CREAM,highlightthickness=0);self.component_gauge.pack(fill='x')
        self.component_story=tk.Canvas(body,height=290,bg='#fff8e8',highlightthickness=0)
        self.component_speed_button=ttk.Button(self.component_story,textvariable=self.decision_speed_text,width=7,
            style='Speed.TButton',command=self.toggle_decision_speed)
        self.component_play=ttk.Frame(body);self.component_play.pack(fill='both',expand=True)
        self.component_play.columnconfigure(0,minsize=145);self.component_play.columnconfigure(1,weight=1);self.component_play.columnconfigure(2,minsize=250);self.component_play.rowconfigure(0,weight=1)
        tray=tk.Frame(self.component_play,bg='#d8e8e3',highlightbackground='#55746b',highlightthickness=3,padx=5,pady=7);self.component_tray=tray;tray.grid(row=0,column=0,sticky='nsew',padx=(0,10))
        tk.Label(tray,text='COMPONENTS',font=(FONT,11,'bold'),fg=INK,bg='#d8e8e3').pack(fill='x',pady=(0,5))
        tk.Label(tray,text='Select an active card\nto look inside.',font=(FONT,8,'bold'),fg=MUTED,bg='#d8e8e3').pack(fill='x',pady=(0,7))
        self.component_cards={}
        for name,label in (('evaporator','EVAPORATOR'),('compressor','COMPRESSOR'),('condenser','CONDENSER'),('valve','EXPANSION\nVALVE')):
            row=tk.Frame(tray,bg='#e1e4e3',highlightbackground='#a9afad',highlightthickness=2,padx=5,pady=6)
            row.pack(fill='x',pady=3);icon=tk.Canvas(row,width=36,height=32,bg='#e1e4e3',highlightthickness=0);icon.pack(side='left',padx=(0,5))
            self.draw_component_icon(icon,name,'#7e8784')
            label_widget=tk.Label(row,text=label,font=(FONT,8,'bold'),fg='#777d7b',bg='#e1e4e3',justify='left',anchor='w');label_widget.pack(side='left',fill='x',expand=True)
            status=tk.Label(row,text='LOCKED',font=(FONT,7,'bold'),fg='#969c9a',bg='#e1e4e3');status.pack(side='bottom')
            self.component_cards[name]=(row,icon,label_widget,status)
            for widget in (row,icon,label_widget,status):
                widget.bind('<ButtonPress-1>',lambda event,n=name:self.begin_device_drag(event,n,'component'))
                widget.bind('<B1-Motion>',self.move_device_drag);widget.bind('<ButtonRelease-1>',self.end_device_drag)
        self.component_cycle=tk.Canvas(self.component_play,bg='#f1f7f4',highlightthickness=1,highlightbackground='#b8d4ca',height=515)
        self.component_cycle.grid(row=0,column=1,sticky='nsew',padx=(0,16));self.component_cycle.bind('<Button-1>',self.component_cycle_click)
        self.component_state_guide_button=ttk.Button(self.component_cycle,text='Visual Guide',style='Callout.TButton',command=self.open_refrigerant_state_guide)
        self.component_look_inside_text=tk.StringVar(value='LOOK INSIDE EVAPORATOR')
        self.component_look_inside_button=ttk.Button(self.component_cycle,textvariable=self.component_look_inside_text,
            style='Callout.TButton',command=self.open_component_callout_detail)
        control_border=tk.Frame(self.component_play,bg=MASS_FLOW_COLOR,padx=3,pady=3);control_border.grid(row=0,column=2,sticky='nsew')
        control=tk.Frame(control_border,bg='#fff8f1',padx=20,pady=14);control.pack(fill='both',expand=True)
        tk.Label(control,text='CONTROL DECK',font=(FONT,9,'bold'),fg=MUTED,bg='#fff8f1').pack()
        tk.Label(control,text='GLOBAL MASS FLOW',font=(FONT,13,'bold'),fg=MASS_FLOW_COLOR,bg='#fff8f1').pack(pady=(7,4))
        self.component_mass_flow=tk.DoubleVar(value=.0011)
        component_slider_border=tk.Frame(control,bg='#9b4613',relief='raised',bd=3,padx=4,pady=4);component_slider_border.pack(pady=5)
        self.component_mass_flow_scale=tk.Scale(component_slider_border,from_=.004,to=.0002,resolution=.0001,orient='vertical',
            length=250,width=66,sliderlength=76,showvalue=False,takefocus=1,bg='#fff0e2',troughcolor='#f2ae76',
            activebackground=MASS_FLOW_COLOR,highlightbackground='#f7c59f',highlightcolor=MASS_FLOW_COLOR,
            highlightthickness=2,bd=3,relief='raised',command=self.change_progression_mass_flow)
        self.component_mass_flow_scale.pack()
        self.component_mass_flow_text=tk.StringVar();component_value_border=tk.Frame(control,bg=MASS_FLOW_COLOR,padx=3,pady=3);component_value_border.pack(fill='x',pady=(5,2))
        tk.Label(component_value_border,textvariable=self.component_mass_flow_text,font=(FONT,15,'bold'),fg=MASS_FLOW_COLOR,bg='#fffdf9',pady=7).pack(fill='x')
        actions=ttk.Frame(body);actions.pack(fill='x',pady=(10,0))
        ttk.Button(actions,text='Return to Title',command=self.return_to_title).pack(side='left',ipadx=10,ipady=6)
        self.component_graph_button=ttk.Button(actions,text='SEE LIVE P–v & T–s GRAPHS  →',style='Graphs.TButton',command=self.open_component_graphs)
        self.component_graph_button.pack(side='right',ipadx=18,ipady=7)
        self.component_retry=ttk.Button(actions,text='↶  Try Again',style='SecondaryRetry.TButton',command=self.retry_component_round)
        self.component_learn=ttk.Button(actions,text='Meet the next component  →',style='PrimaryContinue.TButton',command=self.show_component_lesson)
        self.component_continue=ttk.Button(actions,text='Continue  →',style='PrimaryContinue.TButton',command=self.continue_component_progression)
        border=tk.Frame(actions,bg='#42665b',padx=5,pady=5);self.component_test_border=border
        self.component_test=ttk.Button(border,text='TEST MY FRIDGE',style='CharTest.TButton',command=self.run_component_round);self.component_test.pack(ipadx=24,ipady=2);border.pack(anchor='center')
        self.component_result=ttk.Label(body,text='',font=(FONT,14,'bold'),wraplength=1000,anchor='center',justify='center')
        graph_page=self.pages['component_graphs']
        graph_header=ttk.Frame(graph_page,padding=(28,18));graph_header.pack(fill='x')
        ttk.Button(graph_header,text='←  Back to Main Screen',command=self.back_from_component_graphs).pack(side='left')
        ttk.Label(graph_header,text='REFRIGERANT CYCLE DIAGRAMS',font=(FONT,23,'bold'),anchor='center').pack(side='left',expand=True)
        ttk.Button(graph_header,text='Visual Guide',style='Callout.TButton',command=self.open_component_graph_info).pack(side='right')
        self.component_graph_note=tk.StringVar(value='Every SSSF control changes the state points and the cycle shape.')
        ttk.Label(graph_page,textvariable=self.component_graph_note,font=(FONT,12,'bold'),foreground=MUTED,anchor='center').pack(fill='x',pady=(0,8))
        self.component_graph_canvas=tk.Canvas(graph_page,bg='#f1f7f4',highlightthickness=1,highlightbackground='#b8d4ca')
        self.component_graph_canvas.pack(fill='both',expand=True,padx=34,pady=(0,24))
        self.component_callout=False;self.component_lesson_index=0;self.component_selected=None;self.component_hints_window=None
        self.component_graph_info_window=None

    @staticmethod
    def draw_component_icon(canvas,name,color):
        if name=='evaporator':canvas.create_rectangle(2,4,34,28,outline=color,width=2);canvas.create_line(5,9,31,9,31,17,5,17,5,24,31,24,fill=color,width=3)
        elif name=='compressor':canvas.create_oval(4,2,32,30,outline=color,width=3);canvas.create_polygon(13,8,28,16,13,24,outline=color,fill='',width=2)
        elif name=='condenser':canvas.create_line(3,6,33,6,3,16,33,16,3,26,33,26,fill=color,width=3)
        else:canvas.create_polygon(3,5,18,16,3,27,33,5,18,16,33,27,outline=color,fill='',width=2)

    def begin_device_drag(self,event,name,context):
        available=(getattr(self,'charcuterie',None) is not None and
                   getattr(self.charcuterie,'evaporator_revealed',False) and name=='evaporator') if context=='charcuterie' else (
                   hasattr(self,'component_session') and self.component_unlocked(name))
        if not available:return
        self.device_drag={'name':name,'context':context,'active':False,
                          'start':(event.x_root,event.y_root)}
        self.device_drag_xy=None

    def move_device_drag(self,event):
        drag=self.device_drag
        if not drag:return
        tray=self.charcuterie_component_tray if drag['context']=='charcuterie' else self.component_tray
        px,py=self.root.winfo_pointerx(),self.root.winfo_pointery()
        inside=(tray.winfo_rootx()<=px<=tray.winfo_rootx()+tray.winfo_width() and
                tray.winfo_rooty()<=py<=tray.winfo_rooty()+tray.winfo_height())
        if not drag['active'] and not inside:drag['active']=True
        if not drag['active']:return
        canvas=self.charcuterie_cycle if drag['context']=='charcuterie' else self.component_cycle
        self.device_drag_xy=(px-canvas.winfo_rootx(),py-canvas.winfo_rooty())
        self.draw_charcuterie_cycle() if drag['context']=='charcuterie' else self.draw_component_cycle()

    def end_device_drag(self,event):
        drag=self.device_drag
        if not drag:return
        name,context=drag['name'],drag['context'];was_active=drag['active']
        if was_active:
            canvas=self.charcuterie_cycle if context=='charcuterie' else self.component_cycle
            px=self.root.winfo_pointerx()-canvas.winfo_rootx();py=self.root.winfo_pointery()-canvas.winfo_rooty()
            targets=(getattr(self,'charcuterie_device_targets',{}) if context=='charcuterie'
                     else getattr(self,'progression_device_targets',{}))
            landed=next((device for device,box in targets.items()
                         if box[0]<=px<=box[2] and box[1]<=py<=box[3]),None)
            if landed==name:
                if context=='charcuterie':self.charcuterie_devices_placed.add(name)
                else:self.component_devices_placed.add(name)
                self.placement_message=f'{name.replace("valve","expansion valve").upper()} CONNECTED — REFRIGERANT FLOW STARTED'
            else:
                self.placement_message='WRONG LOCATION — DEVICE RETURNED TO THE TRAY'
            self.root.after(1800,self.clear_placement_message)
        else:
            if context=='charcuterie':self.open_charcuterie_component_from_tray(name)
            else:self.open_progression_component(name)
        self.device_drag=None;self.device_drag_xy=None
        if context=='charcuterie':self.render_charcuterie_state()
        else:self.render_component_round()

    def clear_placement_message(self):
        self.placement_message=''
        if self.screen=='charcuterie' and hasattr(self,'charcuterie'):self.draw_charcuterie_cycle()
        elif self.screen=='component_round' and hasattr(self,'component_session'):self.draw_component_cycle()

    def component_placement_complete(self):
        if not hasattr(self,'component_session'):return False
        required={name for name in ('evaporator','compressor','condenser','valve') if self.component_unlocked(name)}
        return required.issubset(getattr(self,'component_devices_placed',set()))

    def draw_dragged_device(self,cv,context):
        if not self.device_drag or not self.device_drag.get('active') or self.device_drag['context']!=context or not self.device_drag_xy:return
        name=self.device_drag['name'];x,y=self.device_drag_xy
        if name=='evaporator':self.draw_main_loop_component(cv,name,x-56,y-31,112,62,'#8b5cc7')
        else:self.draw_main_loop_component(cv,name,x-56,y-31,112,62,'#8b5cc7')

    @staticmethod
    def draw_room_fridge_load(cv,cx,ground,load_key,outline=TARGET_COLOR,scale=1.):
        """Draw the shared story convention: room, refrigerator, then food inside."""
        room_w,room_h=200*scale,122*scale
        cv.create_rectangle(cx-room_w/2,ground-room_h,cx+room_w/2,ground,
                            fill='#dceee8',outline=outline,width=3)
        cv.create_text(cx,ground-room_h-15*scale,text='GREEN ROOM',fill=outline,
                       font=(FONT,max(8,int(9*scale)),'bold'))
        fw,fh=105*scale,94*scale;left=cx-fw/2;top=ground-fh-10*scale
        cv.create_rectangle(left,top,left+fw,top+fh,fill='#bdd9d2',outline='#55746b',width=3)
        cv.create_rectangle(left+10*scale,top+10*scale,left+fw-10*scale,top+fh-10*scale,
                            fill='#eaf7f4',outline='#8db5aa',width=2)
        shelf=top+fh*.62;cv.create_line(left+14*scale,shelf,left+fw-14*scale,shelf,fill='#8db5aa',width=3)
        key=load_key.lower()
        if 'chocolate' in key:
            bx0,by0=left+28*scale,top+25*scale;bx1,by1=left+77*scale,top+75*scale
            cv.create_rectangle(bx0,by0,bx1,by1,fill='#7a4328',outline='#4c2817',width=2)
            for col in range(2):
                for row in range(2):
                    cv.create_rectangle(bx0+(5+col*23)*scale,by0+(5+row*23)*scale,
                                        bx0+(22+col*23)*scale,by0+(22+row*23)*scale,
                                        fill='#9a5a36',outline='#5c301d')
        elif 'charcuterie' in key or 'food' in key or 'party' in key:
            cv.create_oval(left+19*scale,top+31*scale,left+86*scale,top+72*scale,
                           fill='#e6d7b7',outline='#8e6a3d',width=2)
            cv.create_polygon(left+30*scale,top+53*scale,left+46*scale,top+38*scale,left+57*scale,top+59*scale,
                              fill='#f1c64d',outline='#9b7415')
            cv.create_oval(left+59*scale,top+43*scale,left+79*scale,top+62*scale,fill='#c87d65',outline='#8b4938')
        else:
            for col in range(3):
                bx=left+(27+col*25)*scale
                cv.create_rectangle(bx-6*scale,top+37*scale,bx+6*scale,top+70*scale,
                                    fill='#9ed4ea',outline='#4e859d',width=2)
                cv.create_rectangle(bx-3*scale,top+31*scale,bx+3*scale,top+37*scale,
                                    fill='#d8eef7',outline='#4e859d')

    @staticmethod
    def draw_party_people(cv,cx,ground,scale=1.):
        """A same-size backstage crowd, including Travis, behind Taylor."""
        figures=((-132,'#c94242',True),(-70,'#4e859d',False),(70,'#d8903f',False),(132,'#8b5cc7',False),(194,'#3f9b79',False))
        for offset,shirt,is_travis in figures:
            x=cx+offset*scale;head_y=ground-68*scale;r=22*scale
            cv.create_line(x,head_y+r,x,ground-5*scale,fill=shirt,width=max(5,int(6*scale)))
            cv.create_line(x,head_y+25*scale,x-15*scale,head_y+40*scale,fill=shirt,width=max(2,int(3*scale)))
            cv.create_line(x,head_y+25*scale,x+15*scale,head_y+40*scale,fill=shirt,width=max(2,int(3*scale)))
            cv.create_line(x,ground-6*scale,x-9*scale,ground,fill=INK,width=max(2,int(3*scale)))
            cv.create_line(x,ground-6*scale,x+9*scale,ground,fill=INK,width=max(2,int(3*scale)))
            cv.create_oval(x-r,head_y-r,x+r,head_y+r,fill='#f2cf67',outline='#8b6822',width=2)
            if is_travis:
                cv.create_arc(x-r,head_y-r-2*scale,x+r,head_y+5*scale,start=0,extent=180,style='pieslice',fill='#5b3423',outline='#402318')
            else:
                # Small varied hairstyles keep the crowd readable as people
                # while preserving identical figure scale.
                cv.create_arc(x-r,head_y-r-2*scale,x+r,head_y+2*scale,start=0,extent=180,style='pieslice',fill='#7b4e2f' if offset%3 else '#c69a54',outline='#6b492f')
            for eye_dx in (-7,7):
                cv.create_oval(x+(eye_dx-2)*scale,head_y-6*scale,x+(eye_dx+2)*scale,head_y-2*scale,fill=INK,outline='')
            cv.create_arc(x-9*scale,head_y-1*scale,x+9*scale,head_y+12*scale,start=195,extent=150,style='arc',outline=INK,width=max(2,int(2*scale)))

    def start_component_round(self,index):
        previous=getattr(self,'component_session',None)
        self.component_session=ComponentRoundSession(index)
        self.component_devices_placed=set();self.placement_message=''
        if previous is not None:
            self.component_session.mass_flow=previous.mass_flow
            self.component_session.evaporator_capacity_w=previous.evaporator_capacity_w
            if previous.index>=0:self.component_session.compressor_power_w=previous.compressor_power_w
            if previous.index>=1:self.component_session.condenser_elevation_m=previous.condenser_elevation_m
            if previous.index>=2:self.component_session.valve_opening_percent=previous.valve_opening_percent
        spec=self.component_session.spec;self.component_round_index=index
        self.component_brief_title.set(spec.short_title);self.component_brief_story.set(spec.story)
        self.component_success_title.set('A PERFECT RESULT');self.component_success_copy.set(spec.success_story)
        self.component_failure_title.set('MISS THE TARGET?');self.component_failure_copy.set(spec.failure_story)
        self.component_failure_next_button.configure(text=f'Meet the {spec.component}  →')
        self.component_demo_started=time.monotonic();self.show_screen('component_brief')

    def show_component_demo(self,mood):
        self.component_demo_started=time.monotonic();self.show_screen(f'component_{mood}_demo');self.draw_component_demo(mood)

    def draw_component_demo(self,mood):
        if not hasattr(self,'component_session'):return
        cv=self.component_success_canvas if mood=='success' else self.component_failure_canvas;cv.delete('all')
        spec=self.component_session.spec;w=max(760,cv.winfo_width());h=max(280,cv.winfo_height());ground=h-30
        elapsed=time.monotonic()-self.component_demo_started;progress=min(1.,(elapsed%7.)/5.2)
        self.draw_elapsed_clock(cv,w/2,100,44,progress,spec.duration_hours)
        cv.create_text(w/2,25,text='Time passes while the refrigerator works…',fill=INK,font=(FONT,14,'bold'))
        cv.create_rectangle(45,ground-105,220,ground,fill='#ece3f5',outline='#8b6aae',width=3)
        cv.create_text(132,ground-121,text='BEFORE',fill=INK,font=(FONT,10,'bold'))
        room_x=w-210;self.draw_room_fridge_load(cv,room_x,ground,spec.load_name,
                                                TARGET_COLOR if mood=='success' else HOT_COLOR,1.)
        travel=max(0.,min(1.,(progress-.12)/.70));person_x=170+(room_x-205)*travel;person_y=ground-48
        if spec.key=='valve':self.draw_party_people(cv,person_x,ground,1.)
        is_travis=spec.key=='compressor'
        face='#8fcf88' if mood=='failure' and progress>.82 and not is_travis else '#f2cf67'
        cv.create_oval(person_x-22,person_y-25,person_x+22,person_y+19,fill=face,outline='#8b6822',width=2)
        if is_travis:
            cv.create_arc(person_x-22,person_y-29,person_x+22,person_y+7,start=0,extent=180,style='pieslice',fill='#5b3423',outline='#402318',width=2)
            cv.create_line(person_x-14,person_y+1,person_x-9,person_y+13,person_x,person_y+18,person_x+9,person_y+13,person_x+14,person_y+1,fill='#5b3423',width=4,smooth=True)
        else:
            cv.create_polygon(person_x-21,person_y-15,person_x-10,person_y-32,person_x,person_y-19,person_x+12,person_y-34,person_x+21,person_y-13,fill='#d7a92f',outline='#9c741c')
        for dx in (-8,8):cv.create_oval(person_x+dx-2,person_y-8,person_x+dx+2,person_y-4,fill=INK,outline='')
        if mood=='success':cv.create_arc(person_x-11,person_y-7,person_x+11,person_y+10,start=200,extent=140,style='arc',outline=INK,width=3)
        else:cv.create_arc(person_x-11,person_y+2,person_x+11,person_y+16,start=20,extent=140,style='arc',outline=INK,width=3)
        cv.create_line(person_x,person_y+19,person_x,ground-3,fill='#c94242' if is_travis else '#8b5cc7',width=9);cv.create_line(20,ground,w-20,ground,fill='#c9b99a',width=3)

    def begin_component_challenge(self):
        session=self.component_session;spec=session.spec
        self.component_round_title.set(spec.title);self.component_target.set(f'TARGET  {spec.target_min_f:.0f}–{spec.target_max_f:.0f}°F')
        self.component_mass_flow.set(session.mass_flow);self.component_mass_flow_text.set(f'{session.mass_flow:.4f} kg/s')
        self.show_screen('component_round');self.root.update_idletasks();self.render_component_round()

    def component_unlocked(self,name):
        order={'evaporator':-1,'compressor':0,'condenser':1,'valve':2};index=order[name]
        return index<self.component_round_index or (index==self.component_round_index and self.component_session.component_revealed)

    def update_component_cards(self):
        for name,(row,icon,label,status) in self.component_cards.items():
            active=self.component_unlocked(name);bg='#f3edfa' if active else '#e1e4e3';color='#8b5cc7' if active else '#7e8784'
            row.configure(bg=bg,highlightbackground=color,highlightthickness=3 if active else 2,cursor='hand2' if active else 'arrow')
            icon.configure(bg=bg);label.configure(bg=bg,fg=INK if active else '#777d7b');status.configure(bg=bg,fg=color,text='AVAILABLE' if active else 'LOCKED')
            icon.delete('all');self.draw_component_icon(icon,name,color)

    def change_progression_mass_flow(self,value):
        if not hasattr(self,'component_session') or self.component_session.phase!='planning':return
        self.component_session.set_mass_flow(float(value));self.component_mass_flow_text.set(f'{self.component_session.mass_flow:.4f} kg/s');self.draw_component_cycle()

    def run_component_round(self):
        self.reset_decision_speed()
        if not self.component_placement_complete():return
        if self.component_session.start():self.render_component_round()

    def retry_component_round(self):
        if self.component_session.retry():self.render_component_round()

    def show_component_lesson(self):
        self.component_session.reveal_component();self.component_lesson_index=0;self.show_screen('component_lesson');self.render_component_lesson()

    def next_component_lesson(self):
        last_index=5 if self.component_session.spec.component=='valve' else 3
        if self.component_lesson_index<last_index:self.component_lesson_index+=1;self.render_component_lesson()
        else:
            if self.component_session.phase=='result':
                self.component_session.retry();self.show_screen('component_round');self.root.update_idletasks();self.render_component_round()
            else:self.begin_component_challenge()

    def previous_component_lesson(self):
        if self.component_lesson_index>0:
            self.component_lesson_index-=1;self.render_component_lesson()
        else:self.show_component_demo('failure')

    def render_component_lesson(self):
        session=self.component_session;spec=session.spec;i=self.component_lesson_index
        device='EXPANSION VALVE' if spec.component=='valve' else spec.component.upper()
        necessity={
            'compressor':'It is necessary because the cycle needs a pressure rise and shaft work before the refrigerant can reject heat in the condenser.',
            'condenser':'It is necessary because the absorbed thermal energy must leave the refrigerant so it can return to a high-pressure liquid.',
            'valve':'It is necessary because the pressure must drop before the refrigerant can become cold enough to absorb heat in the evaporator.'}[spec.component]
        pages=(
            (f'MEET THE {device}',f'{spec.purpose} {necessity}'),
            (f'WHY THE CYCLE NEEDS THE {device}',f'Mass flow and the devices already introduced cannot solve this round by themselves. {necessity}'),
            (f'THE {device} UNLOCKS {spec.new_term}',f'The {spec.component} makes {spec.new_term} relevant. Its gray strike-through is removed while every term learned earlier stays active.'),
            (f'USE THE {device}',f'Drag every available device from the left tray into its matching PLACE DEVICE HERE rectangle on the loop. Incorrect devices return to the tray. Once the loop starts, adjust mass flow and the available device controls together.'))
        if spec.component=='valve':
            pages+=(
                ('SEE THE CYCLE ON A P–v DIAGRAM','The pressure–specific-volume diagram shows how pressure and refrigerant volume change around the cycle. It makes compression, condensation, expansion, and evaporation visible as four connected legs.'),
                ('SEE THE CYCLE ON A T–s DIAGRAM','The temperature–entropy diagram shows heating, cooling, and phase change around the saturation dome. In this final challenge, every active SSSF parameter can move the numbered states. Use See Graphs to watch both diagrams update.'))
        title,copy=pages[i];self.component_lesson_step.set(f'{i+1} OF 4  •  MEET THE NEW DEVICE');self.component_lesson_title.set(title);self.component_lesson_copy.set(copy)
        total=len(pages);self.component_lesson_step.set(f'{i+1} OF {total}  •  '+('DIAGRAM WALKTHROUGH' if i>=4 else 'MEET THE NEW DEVICE'))
        self.component_lesson_next.configure(text='Continue to challenge' if i==total-1 else 'Continue')
        cv=self.component_lesson_canvas;cv.delete('all');w=max(700,cv.winfo_width());h=max(220,cv.winfo_height())
        x0,y0,x1,y1=42,24,w-42,h-24
        cv.create_line(x0,y0,x1,y0,x1,y1,x0,y1,x0,y0,fill='#398f7d',width=14,joinstyle='round')
        for index in range(18):
            phase=(self.clock*.075+index/18)%1.;px,py=self.onboarding_loop_point(phase,x0,y0,x1,y1)
            cv.create_oval(px-6,py-6,px+6,py+6,fill=self.refrigerant_state_color(phase),outline='#28444f',width=2)
        accent_text=f'YOU MUST USE THE {device} TO SUCCEED.'
        if i==0:
            cy=h/2-30;pulse=5+3*math.sin(self.clock*5)
            cv.create_rectangle(w/2-120-pulse,cy-62-pulse,w/2+120+pulse,cy+62+pulse,fill='#fff8cf',outline='#d2a825',width=5)
            self.draw_large_component(cv,spec.component,w/2,cy,220,105,'#8b5cc7')
            if spec.component=='condenser':self.draw_condenser_heat_rejection(cv,w/2,cy)
            warning_bottom=h-48;warning_top=warning_bottom-64
            cv.create_rectangle(w/2-330,warning_top,w/2+330,warning_bottom,fill='#fff8cf',outline='#d2a825',width=4)
            cv.create_text(w/2,(warning_top+warning_bottom)/2,text=accent_text,fill=spec.term_color,font=(FONT,17,'bold'),justify='center',width=610)
        elif i==1:
            cy=h/2-34;pulse=5+3*math.sin(self.clock*5)
            cv.create_rectangle(w/2-120-pulse,cy-62-pulse,w/2+120+pulse,cy+62+pulse,fill='#fff8cf',outline='#d2a825',width=5)
            self.draw_large_component(cv,spec.component,w/2,cy,220,105,'#8b5cc7')
            if spec.component=='condenser':self.draw_condenser_heat_rejection(cv,w/2,cy)
            cv.create_text(w/2,h-72,text=necessity,fill=INK,font=(FONT,11,'bold'),justify='center',width=min(680,w-150))
        elif i==2:
            cv.create_rectangle(w/2-315,38,w/2+315,h-38,fill='#fffdf9',outline='#d2a825',width=4)
            center_y=h/2
            cv.create_text(w/2,center_y-38,text='Q̇ − Ẇ = ṁ[Δh + Δ(V²/2) + gΔz]',fill=INK,font=(FONT,24,'bold'))
            cv.create_rectangle(w/2-90,center_y+4,w/2+90,center_y+59,fill='#fffdf9',outline=spec.term_color,width=5)
            cv.create_text(w/2,center_y+31,text=spec.new_term,fill=spec.term_color,font=(FONT,25,'bold'))
        elif i==3:
            cv.create_rectangle(w/2-255,28,w/2+255,h-28,fill='#fffdf9',outline='#d2a825',width=4)
            device_rows=(
                ('Ẇ','COMPRESSOR','#8b5cc7'),
                ('gΔz','CONDENSER','#2c8b78'),
                ('Δ(V²/2)','EXPANSION VALVE','#4e859d'))
            available_count={'compressor':1,'condenser':2,'valve':3}[spec.component]
            items=(('ṁ','GLOBAL MASS FLOW',MASS_FLOW_COLOR),('Q̇','EVAPORATOR',TARGET_COLOR))+device_rows[:available_count]
            start_y=h/2-(len(items)-1)*22
            for row,(symbol,label,color) in enumerate(items):
                y=start_y+row*44
                cv.create_rectangle(w/2-205,y-17,w/2+205,y+17,fill='#fffdf9',outline=color,width=3)
                cv.create_text(w/2-130,y,text=symbol,fill=color,font=(FONT,15,'bold'))
                cv.create_text(w/2+35,y,text=label,fill=INK,font=(FONT,11,'bold'))
        else:
            self.draw_lesson_diagram_preview(cv,'pv' if i==4 else 'ts',w,h)

    @staticmethod
    def draw_lesson_diagram_preview(cv,kind,w,h):
        # Leave a clear gutter between the preview and the surrounding loop.
        left,top,right,bottom=w/2-210,42,w/2+210,h-44
        cv.create_rectangle(left,top,right,bottom,fill='#fffdf9',outline='#8b5cc7',width=4)
        cv.create_line(left+48,bottom-35,right-25,bottom-35,fill=INK,width=3,arrow='last')
        cv.create_line(left+48,bottom-35,left+48,top+20,fill=INK,width=3,arrow='last')
        cv.create_text((left+right)/2,bottom-13,text='SPECIFIC VOLUME, v' if kind=='pv' else 'ENTROPY, s',fill=INK,font=(FONT,10,'bold'))
        cv.create_text(left+17,(top+bottom)/2,text='PRESSURE, P' if kind=='pv' else 'TEMPERATURE, T',fill=INK,font=(FONT,10,'bold'),angle=90)
        dome=[];critical_x=left+(145 if kind=='pv' else 165);dome_height=125
        left_width,right_width=((48,118) if kind=='pv' else (78,90))
        for step in range(31):
            t=step/30
            dome.extend((critical_x-left_width*(1-t)**(.55 if kind=='pv' else .72),bottom-36-dome_height*t))
        for step in range(30,-1,-1):
            t=step/30
            dome.extend((critical_x+right_width*(1-t)**(1.28 if kind=='pv' else .82),bottom-36-dome_height*t))
        cv.create_line(*dome,fill='#4e859d',width=3,smooth=True)
        pts=((left+245,bottom-63),(left+270,top+48),(left+115,top+72),(left+128,bottom-72))
        flat=[v for p in pts+(pts[0],) for v in p];cv.create_line(*flat,fill='#8b5cc7',width=4,arrow='last')
        for n,(x,y) in enumerate(pts,1):
            cv.create_oval(x-12,y-12,x+12,y+12,fill='#fff8cf',outline='#8b5cc7',width=3);cv.create_text(x,y,text=str(n),fill=INK,font=(FONT,10,'bold'))
        names=('COMPRESSOR','CONDENSER','EXPANSION VALVE','EVAPORATOR')
        for index,(a,b) in enumerate(zip(pts,pts[1:]+pts[:1])):
            mx,my=(a[0]+b[0])/2,(a[1]+b[1])/2
            vx,vy=b[0]-a[0],b[1]-a[1];length=max(1.,math.hypot(vx,vy))
            # Keep every device name parallel to, and visually attached to,
            # the process leg it identifies.
            side=-1 if index in (0,1) else 1
            dx,dy=side*(-vy/length)*11,side*(vx/length)*11
            angle=-math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))
            if angle>90:angle-=180
            if angle<-90:angle+=180
            cv.create_text(mx+dx,my+dy,text=names[index],fill='#8b5cc7',font=(FONT,7,'bold'),angle=angle)

    @staticmethod
    def draw_large_component(cv,name,cx,cy,w,h,color):
        cv.create_rectangle(cx-w/2,cy-h/2,cx+w/2,cy+h/2,fill='#e7f4f0',outline=color,width=5)
        if name=='compressor':cv.create_oval(cx-48,cy-48,cx+48,cy+48,outline=color,width=9);cv.create_polygon(cx-22,cy-32,cx+36,cy,cx-22,cy+32,fill='',outline=color,width=6)
        elif name=='condenser':
            for j in range(5):cv.create_line(cx-75,cy-38+j*19,cx+75,cy-38+j*19,fill=color,width=7)
        else:cv.create_polygon(cx-75,cy-43,cx,cy,cx-75,cy+43,cx+75,cy-43,cx,cy,cx+75,cy+43,fill='',outline=color,width=7)

    @staticmethod
    def draw_condenser_heat_rejection(cv,cx,cy):
        """Match the evaporator's explicit heat-flow convention."""
        for offset in (-72,-36,0,36,72):
            cv.create_line(cx+offset,cy-58,cx+offset,cy-96,fill=HOT_COLOR,width=5,arrow='last',arrowshape=(13,16,7))
        cv.create_text(cx,cy-116,text='THERMAL ENERGY EXPELLED TO THE ROOM',fill=HOT_COLOR,font=(FONT,11,'bold'))

    def open_component_graphs(self):
        if not hasattr(self,'component_session') or self.component_session.spec.component!='valve':return
        self.show_screen('component_graphs');self.root.update_idletasks();self.draw_component_graphs()

    def back_from_component_graphs(self):
        self.show_screen('component_round');self.root.update_idletasks();self.render_component_round()

    def open_component_graph_info(self):
        if self.component_graph_info_window and self.component_graph_info_window.winfo_exists():
            self.component_graph_info_window.lift();return
        win=tk.Toplevel(self.root);self.component_graph_info_window=win;win.title('Graph visual guide');win.geometry('780x700');win.configure(bg=CREAM);win.transient(self.root)
        outer=tk.Frame(win,bg='#8b5cc7',padx=4,pady=4);outer.pack(fill='both',expand=True,padx=28,pady=28)
        card=tk.Frame(outer,bg='#fffdf9',padx=30,pady=22);card.pack(fill='both',expand=True)
        tk.Label(card,text='CYCLE DIAGRAM • VISUAL GUIDE',font=(FONT,20,'bold'),fg=INK,bg='#fffdf9').pack(fill='x')
        tk.Label(card,text='The saturation dome ends at the critical point. Moving particles change color with refrigerant state.',
                 font=(FONT,11,'bold'),fg=MUTED,bg='#fffdf9',wraplength=670,justify='center').pack(fill='x',pady=(7,12))
        guide=tk.Canvas(card,height=150,bg='#f1f7f4',highlightthickness=1,highlightbackground='#b8d4ca');guide.pack(fill='x')
        gx0,gbase,gcrit=55,125,338
        guide.create_line(30,gbase,650,gbase,fill=INK,width=2,arrow='last');guide.create_line(30,gbase,30,18,fill=INK,width=2,arrow='last')
        dome=[]
        for step in range(31):
            t=step/30;dome.extend((gcrit-105*(1-t)**.72,gbase-96*t))
        for step in range(30,-1,-1):
            t=step/30;dome.extend((gcrit+130*(1-t)**.82,gbase-96*t))
        guide.create_line(*dome,fill='#4e859d',width=4,smooth=True)
        guide.create_text(125,76,text='LIQUID',fill='#4e859d',font=(FONT,10,'bold'))
        guide.create_text(gcrit,88,text='LIQUID + VAPOR',fill='#4e859d',font=(FONT,10,'bold'))
        guide.create_text(545,76,text='VAPOR',fill='#4e859d',font=(FONT,10,'bold'))
        guide.create_oval(gcrit-5,24,gcrit+5,34,fill='#4e859d',outline='');guide.create_text(gcrit+15,29,text='CRITICAL POINT',fill=INK,font=(FONT,8,'bold'),anchor='w')
        states=(('LIQUID',LIQUID_COLOR,'condensed refrigerant'),('LIQUID–VAPOR MIXTURE',MIXTURE_COLOR,'both phases together'),
                ('VAPOR',VAPOR_COLOR,'fully vaporized refrigerant'),('SUPERHEATED VAPOR',SUPERHEATED_COLOR,'vapor above saturation'))
        state_grid=tk.Frame(card,bg='#fffdf9');state_grid.pack(fill='x',pady=(12,8));state_grid.columnconfigure(0,weight=1);state_grid.columnconfigure(1,weight=1)
        for index,(title,color,copy) in enumerate(states):
            row=tk.Frame(state_grid,bg='#fffdf9',highlightbackground='#c7d7d2',highlightthickness=1,padx=10,pady=8);row.grid(row=index//2,column=index%2,sticky='nsew',padx=4,pady=4)
            swatch=tk.Canvas(row,width=34,height=34,bg='#fffdf9',highlightthickness=0);swatch.pack(side='left',padx=(0,9));swatch.create_oval(4,4,30,30,fill=color,outline='#28444f',width=2)
            labels=tk.Frame(row,bg='#fffdf9');labels.pack(side='left',fill='x',expand=True)
            tk.Label(labels,text=title,font=(FONT,9,'bold'),fg=INK,bg='#fffdf9',anchor='w').pack(fill='x')
            tk.Label(labels,text=copy,font=(FONT,9),fg=INK,bg='#fffdf9',anchor='w').pack(fill='x')
        tk.Label(card,text='Particle size is not a thermodynamic variable on these diagrams; only color identifies the state.',
                 font=(FONT,9,'bold'),fg=MUTED,bg='#fffdf9',wraplength=670,justify='center').pack(fill='x',pady=(2,5))
        tk.Label(card,text='P–v uses pressure and specific volume; T–s uses temperature and entropy. Purple legs are the four devices, and states 1–4 match the refrigerator loop.',
                 font=(FONT,10,'bold'),fg=INK,bg='#fffdf9',wraplength=670,justify='center').pack(fill='x',pady=(5,8))
        ttk.Button(card,text='Back to diagrams',style='Accent.TButton',command=win.destroy).pack(pady=(4,0),ipadx=20,ipady=6)
        def close_info():
            if win.winfo_exists():win.destroy()
            self.component_graph_info_window=None
        win.protocol('WM_DELETE_WINDOW',close_info)

    def draw_component_graphs(self):
        if not hasattr(self,'component_session'):return
        cv=self.component_graph_canvas;cv.delete('all');w=max(980,cv.winfo_width());h=max(560,cv.winfo_height())
        gap=28;panel_w=(w-gap*3)/2;top=38;bottom=h-42
        self._draw_component_graph_panel(cv,gap,top,gap+panel_w,bottom,'pv')
        self._draw_component_graph_panel(cv,gap*2+panel_w,top,w-gap,bottom,'ts')

    def _draw_component_graph_panel(self,cv,left,top,right,bottom,kind):
        session=self.component_session;pw=right-left;ph=bottom-top
        cv.create_rectangle(left,top,right,bottom,fill='#fffdf9',outline='#8b5cc7',width=4)
        title='P–v DIAGRAM' if kind=='pv' else 'T–s DIAGRAM';xlabel='SPECIFIC VOLUME, v' if kind=='pv' else 'ENTROPY, s';ylabel='PRESSURE, P' if kind=='pv' else 'TEMPERATURE, T'
        cv.create_text((left+right)/2,top+24,text=title,fill=INK,font=(FONT,16,'bold'))
        ax_l,ax_r=left+66,right-28;ax_t,ax_b=top+58,bottom-55
        cv.create_line(ax_l,ax_b,ax_r,ax_b,fill=INK,width=3,arrow='last');cv.create_line(ax_l,ax_b,ax_l,ax_t,fill=INK,width=3,arrow='last')
        cv.create_text((ax_l+ax_r)/2,bottom-20,text=xlabel,fill=INK,font=(FONT,10,'bold'));cv.create_text(left+21,(ax_t+ax_b)/2,text=ylabel,fill=INK,font=(FONT,10,'bold'),angle=90)
        dome=[];span=ax_r-ax_l;cx=ax_l+span*(.37 if kind=='pv' else .43);height=(ax_b-ax_t)*.72
        left_width=span*(.10 if kind=='pv' else .22);right_width=span*(.39 if kind=='pv' else .25)
        for step in range(41):
            t=step/40
            dome.extend((cx-left_width*(1-t)**(.55 if kind=='pv' else .72),ax_b-height*t))
        for step in range(40,-1,-1):
            t=step/40
            dome.extend((cx+right_width*(1-t)**(1.28 if kind=='pv' else .82),ax_b-height*t))
        cv.create_line(*dome,fill='#4e859d',width=3,smooth=True)
        m=(session.mass_flow-session.MIN_MASS_FLOW)/(session.MAX_MASS_FLOW-session.MIN_MASS_FLOW)
        q=(session.evaporator_capacity_w-100.)/120.;comp=(session.compressor_power_w-40.)/130.;cond=session.condenser_elevation_m/12.;valve=(session.valve_opening_percent-60.)/40.
        if kind=='pv':
            pts=((ax_l+pw*(.67+.03*m),ax_b-ph*(.18+.05*q)),(ax_l+pw*(.72+.03*m),ax_t+ph*(.10+.08*(1-comp))),(ax_l+pw*(.27+.04*cond),ax_t+ph*(.19+.04*cond)),(ax_l+pw*(.31+.05*valve),ax_b-ph*(.20+.06*q)))
        else:
            pts=((ax_l+pw*(.64+.04*m),ax_b-ph*(.22+.04*q)),(ax_l+pw*(.72+.04*comp),ax_t+ph*(.13+.04*(1-comp))),(ax_l+pw*(.31+.04*cond),ax_t+ph*(.23+.03*cond)),(ax_l+pw*(.38+.06*valve),ax_b-ph*(.22+.05*q)))
        names=('COMPRESSOR','CONDENSER','EXPANSION VALVE','EVAPORATOR')
        cycle_color='#8b5cc7'
        for index,(a,b) in enumerate(zip(pts,pts[1:]+pts[:1])):
            cv.create_line(a[0],a[1],b[0],b[1],fill=cycle_color,width=5,arrow='last',arrowshape=(11,14,6))
            mx,my=(a[0]+b[0])/2,(a[1]+b[1])/2
            vx,vy=b[0]-a[0],b[1]-a[1];length=max(1.,math.hypot(vx,vy))
            side=-1 if index in (0,1) else 1
            dx,dy=side*(-vy/length)*16,side*(vx/length)*16
            angle=-math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))
            if angle>90:angle-=180
            if angle<-90:angle+=180
            label_x,label_y=mx+dx,my+dy
            label_font=tkfont.Font(family=FONT,size=8,weight='bold')
            half_w=label_font.measure(names[index])/2+7;half_h=label_font.metrics('linespace')/2+5
            radians=math.radians(angle);cos_a=math.cos(radians);sin_a=math.sin(radians)
            corners=[]
            for local_x,local_y in ((-half_w,-half_h),(half_w,-half_h),(half_w,half_h),(-half_w,half_h)):
                corners.extend((label_x+local_x*cos_a+local_y*sin_a,
                                label_y-local_x*sin_a+local_y*cos_a))
            cv.create_polygon(*corners,fill='#fffdf9',outline=cycle_color,width=2)
            cv.create_text(label_x,label_y,text=names[index],fill=cycle_color,font=label_font,angle=angle)
        for number,(x,y) in enumerate(pts,1):
            cv.create_oval(x-13,y-13,x+13,y+13,fill='#fff8cf',outline='#8b5cc7',width=3);cv.create_text(x,y,text=str(number),fill=INK,font=(FONT,10,'bold'))
        def particle_state_color(leg,u):
            if leg==0:return VAPOR_COLOR if u<.45 else SUPERHEATED_COLOR
            if leg==1:return SUPERHEATED_COLOR if u<.28 else MIXTURE_COLOR if u<.72 else LIQUID_COLOR
            if leg==2:return LIQUID_COLOR if u<.48 else MIXTURE_COLOR
            return MIXTURE_COLOR if u<.62 else VAPOR_COLOR
        # A short parcel train makes each state transition legible while the
        # cycle moves, matching the close-up device animations.
        head=(self.clock*.10)%4
        for trail in range(4,-1,-1):
            phase=(head-trail*.09)%4;leg=int(phase);u=phase-leg;a=pts[leg];b=pts[(leg+1)%4]
            px=a[0]+(b[0]-a[0])*u;py=a[1]+(b[1]-a[1])*u;radius=7
            cv.create_oval(px-radius,py-radius,px+radius,py+radius,fill=particle_state_color(leg,u),outline='#28444f',width=2)

    def open_progression_component(self,name):
        if not self.component_unlocked(name):return
        self.component_selected=name
        if name=='evaporator':
            self.component_session.inspect_component()
            self.open_charcuterie_evaporator_detail('component_round')
            return
        if name==self.component_session.spec.component:self.component_session.inspect_component()
        self.component_callout=False;self.show_screen('component_detail');self.draw_component_detail()

    def back_from_component_detail(self):self.show_screen('component_round');self.root.update_idletasks();self.render_component_round()
    def test_from_component_detail(self):self.show_screen('component_round');self.root.update_idletasks();self.run_component_round()

    def change_component_control(self,value):
        if getattr(self,'setting_component_scale',False) or not hasattr(self,'component_session') or self.component_selected=='evaporator':return
        name=self.component_selected or self.component_session.spec.component
        spec=next(item for item in ROUND_SPECS if item.component==name)
        if self.component_session.set_component_control_for(name,float(value)):
            shown=f'{float(value):.1f}' if name=='compressor' else f'{float(value):.0f}'
            suffix='%' if name=='valve' else f' {spec.control_unit}'
            self.component_control_value.set(f'{shown}{suffix}');self.draw_component_detail()

    def draw_component_detail(self):
        session=self.component_session;spec=session.spec;name=self.component_selected or spec.component
        names={'evaporator':'EVAPORATOR','compressor':'COMPRESSOR','condenser':'CONDENSER','valve':'EXPANSION VALVE'}
        self.component_detail_title.set(f'LOOK INSIDE: {names[name]}')
        self.draw_component_detail_animation()
        if name!='evaporator':
            selected_spec=next(item for item in ROUND_SPECS if item.component==name)
            accent='#8b5cc7'
            pale='#f3edfa'
            dark='#5e388f'
            self.component_control_panel.configure(bg=accent);self.component_control_slider_shell.configure(bg=dark)
            self.component_control_label_widget.configure(fg=accent);self.component_control_value_border.configure(bg=accent);self.component_control_value_widget.configure(fg=accent)
            self.component_control_scale.configure(bg=pale,troughcolor=accent,activebackground=accent,highlightbackground=accent,highlightcolor=accent)
            self.component_control_notches.configure(bg=pale)
            self.component_control_panel.pack(fill='x',padx=230,pady=(0,16));self.component_control_label.set(selected_spec.control_name.upper())
            self.component_control_scale.configure(from_=selected_spec.control_min,to=selected_spec.control_max,
                                                   resolution=.1 if name=='compressor' else .5 if name=='condenser' else 1.)
            if name=='compressor':self.component_control_notches.pack_forget()
            elif not self.component_control_notches.winfo_manager():self.component_control_notches.pack(fill='x')
            value=session.control_for(name)
            self.setting_component_scale=True;self.component_control_scale.set(value);self.setting_component_scale=False
            shown=f'{value:.1f}' if name=='compressor' else f'{value:.0f}'
            suffix='%' if name=='valve' else f' {selected_spec.control_unit}'
            self.component_control_value.set(f'{shown}{suffix}')
            if name!='compressor':self.draw_component_control_notches()
        else:self.component_control_panel.pack_forget()

    def draw_component_control_notches(self):
        if not hasattr(self,'component_control_notches') or not hasattr(self,'component_session'):return
        cv=self.component_control_notches;cv.delete('all');spec=next(item for item in ROUND_SPECS if item.component==(self.component_selected or self.component_session.spec.component));w=max(260,cv.winfo_width());left,right=18,w-18
        accent={'compressor':'#8b5cc7','condenser':'#2c8b78','valve':'#4e859d'}[spec.component]
        steps=10
        for index in range(steps+1):
            x=left+(right-left)*index/steps;value=spec.control_min+(spec.control_max-spec.control_min)*index/steps
            cv.create_line(x,1,x,13 if index%2==0 else 8,fill=accent,width=3 if index%2==0 else 2)
            if index in (0,2,4,6,8,10):cv.create_text(x,21,text=f'{value:.0f}',fill=INK,font=(FONT,8,'bold'))

    def draw_component_detail_animation(self):
        if not hasattr(self,'component_session'):return
        cv=self.component_detail_canvas;cv.delete('all');name=self.component_selected or self.component_session.spec.component
        w=max(900,cv.winfo_width());h=max(410,cv.winfo_height());accent='#8b5cc7'
        selected_spec=next((item for item in ROUND_SPECS if item.component==name),None)
        control_value=self.component_session.control_for(name) if selected_spec else 0.
        control_norm=((control_value-selected_spec.control_min)/max(1.,selected_spec.control_max-selected_spec.control_min)
                      if selected_spec else .5)
        descriptions={'evaporator':'Absorbs thermal energy from the refrigerated load.','compressor':'Shaft work raises refrigerant pressure and enthalpy.',
                      'condenser':'Rejects thermal energy to the room.','valve':'A restriction lowers pressure and changes refrigerant velocity.'}
        conditions={'evaporator':('Liquid–vapor mixture\nLow pressure','Vapor\nLow pressure'),
                    'compressor':('Vapor\nLow pressure','Superheated vapor\nHigh pressure'),
                    'condenser':('Superheated vapor\nHigh pressure','Liquid\nHigh pressure'),
                    'valve':('Liquid\nHigh pressure','Liquid–vapor mixture\nLow pressure')}
        cv.create_text(w/2,30,text=descriptions[name],fill=INK,font=(FONT,14,'bold'),width=w-310)
        cv.create_window(w-82,32,window=self.component_visual_guide_button)
        box_w=205;box_h=145;box_y=h/2-box_h/2;left_box=22;right_box=w-box_w-22
        # The rooftop condenser is the one device whose inlet and outlet are
        # intentionally drawn at different physical elevations.
        elevation_shift=5.5*control_value if name=='condenser' else 0
        inlet_box_y=box_y+elevation_shift;outlet_box_y=box_y-elevation_shift
        cv.create_rectangle(left_box,inlet_box_y,left_box+box_w,inlet_box_y+box_h,fill='#dff3fb',outline='#4e859d',width=3)
        cv.create_text(left_box+box_w/2,inlet_box_y+27,text='INLET CONDITIONS',fill='#376b80',font=(FONT,11,'bold'))
        cv.create_text(left_box+box_w/2,inlet_box_y+83,text=conditions[name][0],fill=INK,font=(FONT,14,'bold'),justify='center')
        cv.create_rectangle(right_box,outlet_box_y,right_box+box_w,outlet_box_y+box_h,fill='#fff0df',outline=MASS_FLOW_COLOR,width=3)
        cv.create_text(right_box+box_w/2,outlet_box_y+27,text='OUTLET CONDITIONS',fill=MASS_FLOW_COLOR,font=(FONT,11,'bold'))
        cv.create_text(right_box+box_w/2,outlet_box_y+83,text=conditions[name][1],fill=INK,font=(FONT,14,'bold'),justify='center')
        ex=left_box+box_w+46;ew=right_box-ex-46;ey=box_y-26;eh=box_h+52;mid_y=ey+eh/2
        cv.create_rectangle(ex-8,ey-8,ex+ew+8,ey+eh+8,fill='#fff8cf',outline='#d2a825',width=5)
        cv.create_rectangle(ex,ey,ex+ew,ey+eh,fill='#e7f4f0',outline=accent,width=4)
        inlet=(left_box+box_w,inlet_box_y+box_h/2);outlet=(right_box,outlet_box_y+box_h/2);path=[]
        if name=='compressor':
            cx,cy=ex+ew/2,mid_y;body_w=min(170,ew*.34);body_h=min(100,eh*.58)
            left=cx-body_w/2;right=cx+body_w/2;top=cy-body_h/2;bottom=cy+body_h/2
            cv.create_rectangle(left,top,right,bottom,fill='#eee7f8',outline=accent,width=6)
            cv.create_oval(left-18,top,left+18,bottom,fill='#d9c6ee',outline=accent,width=5)
            cv.create_oval(right-18,top,right+18,bottom,fill='#d9c6ee',outline=accent,width=5)
            cv.create_line(left+26,top+12,left+26,bottom-12,fill=accent,width=5)
            cv.create_line(right-26,top+12,right-26,bottom-12,fill=accent,width=5)
            shaft_top=ey-42
            cv.create_rectangle(cx-12,shaft_top,cx+12,top,fill='#b89ad9',outline=accent,width=4)
            cv.create_oval(cx-12,shaft_top-7,cx+12,shaft_top+7,fill='#eee7f8',outline=accent,width=4)
            cv.create_line(cx-54,shaft_top-5,cx-28,shaft_top-30,cx+18,shaft_top-30,cx+50,shaft_top-4,
                           fill=accent,width=5,smooth=True,arrow='last',arrowshape=(16,19,8))
            cv.create_text(cx,shaft_top-47,text='SHAFT WORK INPUT',fill=accent,font=(FONT,10,'bold'))
            path=[inlet,(ex+20,mid_y),(left,mid_y),(right,mid_y),(ex+ew-20,mid_y),outlet]
        elif name in ('condenser','evaporator'):
            left=ex+24;right=ex+ew-(80 if name=='condenser' else 24);top,bottom=ey+22,ey+eh-22;points=[]
            if name=='condenser':
                for row in range(5):
                    yy=bottom-(bottom-top)*row/4;points.extend(((left if row%2==0 else right,yy),(right if row%2==0 else left,yy)))
            else:
                for row in range(5):
                    yy=top+(bottom-top)*row/4;points.extend(((left if row%2==0 else right,yy),(right if row%2==0 else left,yy)))
            path=[inlet]+points+[outlet]
            flat=[v for p in path for v in p]
            tube_outer,tube_inner=22,13
            cv.create_line(*flat,fill='#243c4a',width=tube_outer,joinstyle='round',capstyle='round')
            cv.create_line(*flat,fill='#69bfae',width=tube_inner,joinstyle='round',capstyle='round')
            if name=='condenser':
                # Engineering-style vertical dimension: extension lines, end
                # ticks, opposing arrowheads, and a black dimension value.
                dimension_x=ex+ew-36
                cv.create_line(right+8,inlet[1],dimension_x+9,inlet[1],fill=INK,width=2)
                cv.create_line(right+8,outlet[1],dimension_x+9,outlet[1],fill=INK,width=2)
                cv.create_line(dimension_x,inlet[1],dimension_x,outlet[1],fill=INK,width=2,arrow='both',arrowshape=(10,12,5))
                cv.create_line(dimension_x-6,inlet[1],dimension_x+6,inlet[1],fill=INK,width=2)
                cv.create_line(dimension_x-6,outlet[1],dimension_x+6,outlet[1],fill=INK,width=2)
                cv.create_text(dimension_x-13,(inlet[1]+outlet[1])/2,
                               text=f'Δz = {control_value:.0f} m',fill=INK,font=(FONT,9,'bold'),angle=90)
            arrow_color=HOT_COLOR
            arrow_count=5
            for j in range(arrow_count):
                ax=ex+ew*((j+1)/(arrow_count+1))
                if name=='evaporator':cv.create_line(ax,ey+eh+30,ax,ey+eh-5,fill=arrow_color,width=5,arrow='last')
                else:cv.create_line(ax,ey+5,ax,ey-30,fill=arrow_color,width=5,arrow='last')
            cv.create_text(ex+ew/2,ey-42 if name=='condenser' else ey+eh+43,
                           text='THERMAL ENERGY EXPELLED TO THE ROOM' if name=='condenser' else 'THERMAL ENERGY ENTERS',
                           fill=arrow_color,font=(FONT,10,'bold'))
        else:
            cx=ex+ew/2
            cv.create_rectangle(ex+8,ey+12,cx-8,ey+eh-12,fill='#fff0df',outline='#e87522',width=3)
            cv.create_rectangle(cx+8,ey+12,ex+ew-8,ey+eh-12,fill='#dff3fb',outline='#4e859d',width=3)
            cv.create_text((ex+cx)/2,ey+25,text='WARM, HIGH-PRESSURE INLET',fill='#a95117',font=(FONT,8,'bold'))
            cv.create_text((cx+ex+ew)/2,ey+25,text='COLD, LOW-PRESSURE OUTLET',fill='#376b80',font=(FONT,8,'bold'))
            throat_gap=4+18*control_norm
            cv.create_polygon(ex+25,mid_y-52,cx,mid_y-throat_gap,cx-throat_gap,mid_y,ex+25,mid_y+52,fill='#dbe9f5',outline=accent,width=6)
            cv.create_polygon(ex+ew-25,mid_y-52,cx,mid_y+throat_gap,cx+throat_gap,mid_y,ex+ew-25,mid_y+52,fill='#d8eee8',outline=accent,width=6)
            path=[inlet,(ex+25,mid_y),(cx,mid_y),(ex+ew-25,mid_y),outlet]
            cv.create_text(cx,ey+eh+23,text='LARGE, SLOW PARTICLES  →  RESTRICTION  →  SMALL, FAST PARTICLES',fill=accent,font=(FONT,10,'bold'))
            cv.create_text(cx,ey+eh+42,text='Opening = effective valve flow area as a percent of its fully open area',fill=INK,font=(FONT,9,'bold'))
        # Draw the pipe and a clear direction beneath animated particles.
        if name not in ('condenser','evaporator'):
            flat=[v for p in path for v in p];cv.create_line(*flat,fill='#243c4a',width=22,capstyle='round',joinstyle='round');cv.create_line(*flat,fill='#69bfae',width=13,capstyle='round',joinstyle='round',arrow='last')
        segments=[];total=0.
        for a,b in zip(path,path[1:]):length=math.hypot(b[0]-a[0],b[1]-a[1]);segments.append((a,b,length));total+=length
        def particle_at(fraction):
            distance=(fraction%1.)*total;travelled=0.
            for a,b,length in segments:
                if distance<=travelled+length:
                    u=(distance-travelled)/max(1,length)
                    return a[0]+(b[0]-a[0])*u,a[1]+(b[1]-a[1])*u,(travelled+u*length)/max(1,total)
                travelled+=length
            return path[-1][0],path[-1][1],1.
        if name=='valve':
            # The inlet advances slowly with large, widely spaced particles;
            # the outlet advances much faster with clearly smaller particles.
            for index in range(5):
                u=(self.clock*.025+index/5)%1.;px=inlet[0]+(cx-inlet[0])*.47*u;py=mid_y
                cv.create_oval(px-13,py-13,px+13,py+13,fill=LIQUID_COLOR,outline='#28444f',width=3)
            for index in range(11):
                outlet_speed=.24-.11*control_norm;u=(self.clock*outlet_speed+index/11)%1.;px=cx+8+(outlet[0]-cx-8)*u;py=mid_y
                radius=5+(index%3)*2
                cv.create_oval(px-radius,py-radius,px+radius,py+radius,fill=MIXTURE_COLOR,outline='#28444f',width=2)
        else:
            for index in range(18):
                particle_speed=(.07+.13*control_norm) if name=='compressor' else (.08+.16*control_norm)
                px,py,overall=particle_at(self.clock*particle_speed+index/18)
                if name=='compressor':
                    transition=.72-.42*control_norm;color=VAPOR_COLOR if overall<transition else SUPERHEATED_COLOR;radius=9
                else:
                    super_end=.45-.22*control_norm;mix_end=.82-.24*control_norm
                    color=SUPERHEATED_COLOR if overall<super_end else MIXTURE_COLOR if overall<mix_end else LIQUID_COLOR;radius=9
                cv.create_oval(px-radius,py-radius,px+radius,py+radius,fill=color,outline='#28444f',width=2)

    def component_cycle_click(self,event):
        close_box=getattr(self,'component_callout_close_box',None)
        if close_box and close_box[0]<=event.x<=close_box[2] and close_box[1]<=event.y<=close_box[3]:
            self.component_callout=False;self.draw_component_cycle();return
        for name,box in getattr(self,'progression_component_boxes',{}).items():
            if self.component_unlocked(name) and box[0]<=event.x<=box[2] and box[1]<=event.y<=box[3]:
                self.component_callout=name;self.draw_component_cycle();return
        callout_box=getattr(self,'component_callout_box',None)
        if callout_box and callout_box[0]<=event.x<=callout_box[2] and callout_box[1]<=event.y<=callout_box[3]:return
        if self.component_callout:
            self.component_callout=False;self.draw_component_cycle()

    def open_component_callout_detail(self):
        if self.component_callout:self.open_progression_component(self.component_callout)

    def open_component_hints(self):
        if self.component_hints_window and self.component_hints_window.winfo_exists():
            self.component_hints_window.lift();return
        win=tk.Toplevel(self.root);self.component_hints_window=win;win.title('Hints');win.geometry('690x470')
        win.configure(bg=CREAM);win.transient(self.root)
        outer=tk.Frame(win,bg='#9c9991',padx=3,pady=3);outer.pack(fill='both',expand=True,padx=28,pady=28)
        card=tk.Frame(outer,bg='#fffdf9',padx=34,pady=28);card.pack(fill='both',expand=True)
        tk.Label(card,text='HINTS',font=(FONT,22,'bold'),fg=INK,bg='#fffdf9',anchor='center').pack(fill='x')
        tk.Label(card,text=self.component_session.result_guidance,font=(FONT,15,'bold'),fg=INK,bg='#fffdf9',
                 wraplength=590,justify='center',anchor='center').pack(fill='x',pady=(20,18))
        note=tk.Frame(card,bg='#fff8cf',highlightbackground='#d2a825',highlightthickness=3,padx=20,pady=14);note.pack(fill='x')
        tk.Label(note,text='REMEMBER',font=(FONT,12,'bold'),fg='#8a6816',bg='#fff8cf').pack()
        tk.Label(note,text='Q̇ − Ẇ = ṁ[Δh + Δ(V²/2) + gΔz]',font=(FONT,17,'bold'),fg=INK,bg='#fff8cf').pack(pady=(8,0))
        ttk.Button(card,text='Back to challenge',style='Accent.TButton',command=win.destroy).pack(pady=(22,0),ipadx=22,ipady=6)
        def close_hint():
            if win.winfo_exists():win.destroy()
            self.component_hints_window=None
        win.protocol('WM_DELETE_WINDOW',close_hint)

    def continue_component_progression(self):
        if self.component_round_index<2:self.start_component_round(self.component_round_index+1)
        else:self.show_completion()

    def render_component_round(self):
        session=self.component_session;spec=session.spec;self.update_component_cards()
        if spec.component=='valve':
            if not self.component_graph_button.winfo_manager():self.component_graph_button.pack(side='right',ipadx=18,ipady=7)
        else:self.component_graph_button.pack_forget()
        self.component_mass_flow_scale.configure(state='normal' if session.phase=='planning' else 'disabled')
        self.component_test.configure(state='normal' if session.phase=='planning' and self.component_placement_complete() else 'disabled')
        self.component_hint_button.grid() if session.failed_once else self.component_hint_button.grid_remove()
        for widget in (self.component_retry,self.component_learn,self.component_continue):widget.pack_forget()
        self.component_result.pack_forget()
        if session.phase=='planning':
            self.component_temperature.set(f'Starting {spec.load_name} temperature: {spec.initial_f:.1f}°F')
            self.component_story.pack_forget();self.component_play.pack(fill='both',expand=True,after=self.component_gauge);self.component_test_border.pack(anchor='center')
        elif session.phase=='running':
            self.component_temperature.set(f'{spec.load_name.capitalize()} temperature now: {session.temperature_f:.1f}°F')
            self.component_play.pack_forget();self.component_test_border.pack_forget();self.component_story.configure(height=430);self.component_story.pack(fill='both',expand=True,after=self.component_gauge)
            self.root.update_idletasks()
        else:
            self.component_temperature.set(f'Final {spec.load_name} temperature: {session.temperature_f:.1f}°F')
            story_height=360 if session.outcome=='success' and self.component_round_index==2 else 250
            self.component_play.pack_forget();self.component_test_border.pack_forget();self.component_story.configure(height=story_height);self.component_story.pack(fill='both',expand=True,after=self.component_gauge)
            text=spec.success_story if session.outcome=='success' else session.result_guidance
            self.component_result.configure(text=text,wraplength=900)
            self.component_result.pack(fill='x',after=self.component_story,padx=90,pady=(18,8))
            if session.outcome=='success':
                self.component_continue.configure(text='Celebrate  →' if self.component_round_index==2 else 'Continue  →')
                self.component_continue.pack(side='right',padx=8,ipadx=42,ipady=11)
            elif not session.component_revealed:self.component_learn.pack(side='right',padx=8,ipadx=25,ipady=10)
            else:self.component_retry.pack(side='left',padx=(18,8),ipadx=8,ipady=3)
        shown=spec.initial_f if session.phase=='planning' else session.temperature_f
        self.draw_component_gauge(shown);self.draw_component_cycle()
        if session.phase in ('running','result'):self.draw_component_story()

    def draw_component_gauge(self,temperature):
        cv=self.component_gauge;cv.delete('all');spec=self.component_session.spec;w=max(760,cv.winfo_width());x0,x1=52,w-52;y=42
        low=min(spec.target_min_f-18,temperature-5);high=max(spec.initial_f+4,spec.target_max_f+18)
        def xpos(value):return x0+(x1-x0)*(value-low)/(high-low)
        cv.create_rectangle(x0,y,xpos(spec.target_min_f),y+30,fill='#b8d7ea',outline='')
        cv.create_rectangle(xpos(spec.target_min_f),y,xpos(spec.target_max_f),y+30,fill='#8bd0b4',outline=TARGET_COLOR,width=3)
        cv.create_rectangle(xpos(spec.target_max_f),y,x1,y+30,fill='#ef9994',outline='')
        for value,label,color in ((low,'TOO COLD','#4e859d'),(spec.target_min_f,f'{spec.target_min_f:.0f}°F',TARGET_COLOR),(spec.target_max_f,f'{spec.target_max_f:.0f}°F',TARGET_COLOR),(high,'TOO WARM',HOT_COLOR)):
            x=xpos(value);cv.create_line(x,y-5,x,y+37,fill=color if value in (spec.target_min_f,spec.target_max_f) else INK,width=3);cv.create_text(x,y+49,text=label,fill=color,font=(FONT,9,'bold'))
        marker=xpos(max(low,min(high,temperature)));cv.create_polygon(marker-9,y-16,marker+9,y-16,marker,y-2,fill=INK);cv.create_text(marker,y-29,text=f'{temperature:.1f}°F',fill=INK,font=(FONT,13,'bold'))

    def draw_main_loop_component(self,cv,name,x,y,w,h,color):
        """Compact but recognizable loop device, matching the evaporator style."""
        accent='#8b5cc7'
        cv.create_rectangle(x,y,x+w,y+h,fill='#f3edfa',outline=accent,width=4)
        art_bottom=y+h-19
        if name=='evaporator':self.draw_detailed_evaporator(cv,x+7,y+6,w-14,h-30)
        elif name=='compressor':
            r=min(18,(h-25)/2);cx=x+w/2;cy=y+(h-19)/2
            cv.create_oval(cx-r,cy-r,cx+r,cy+r,fill='#eee7f8',outline=accent,width=4);cv.create_polygon(cx-r*.42,cy-r*.58,cx+r*.62,cy,cx-r*.42,cy+r*.58,fill='',outline=accent,width=3)
            for index in range(6):
                u=index/5;px=x+8+u*(w-16)
                particle_color=VAPOR_COLOR if u<.45 else SUPERHEATED_COLOR;radius=4+u
                cv.create_oval(px-radius,cy-radius,px+radius,cy+radius,fill=particle_color,outline=INK,width=1)
        elif name=='condenser':
            for row in range(4):
                yy=y+7+row*(h-30)/3;cv.create_line(x+10,yy,x+w-10,yy,fill='#243c4a',width=6);cv.create_line(x+10,yy,x+w-10,yy,fill='#69bfae',width=3)
            for index in range(6):
                u=index/5;px=x+12+u*(w-24);py=y+7+(index%4)*(h-30)/3;radius=6-u*2
                state_color=SUPERHEATED_COLOR if u<.30 else MIXTURE_COLOR if u<.70 else LIQUID_COLOR
                cv.create_oval(px-radius,py-radius,px+radius,py+radius,fill=state_color,outline=INK,width=1)
        else:
            cy=y+(h-19)/2;cv.create_polygon(x+10,y+7,x+w/2,cy,x+10,art_bottom-2,x+w-10,y+7,x+w/2,cy,x+w-10,art_bottom-2,fill='',outline=accent,width=4)
            for index,(u,radius) in enumerate(((.08,7),(.27,7),(.73,4),(.88,4))):
                px=x+u*w;cv.create_oval(px-radius,cy-radius,px+radius,cy+radius,
                                        fill=LIQUID_COLOR if u<.5 else MIXTURE_COLOR,outline=INK,width=1)
        label='EXPANSION VALVE' if name=='valve' else name.upper()
        cv.create_rectangle(x+3,art_bottom,x+w-3,y+h-3,fill='#fffdf9',outline='');cv.create_text(x+w/2,(art_bottom+y+h-3)/2,text=label,fill=accent,font=(FONT,7,'bold'))

    def draw_component_cycle(self):
        if not hasattr(self,'component_session'):return
        cv=self.component_cycle;cv.delete('all');session=self.component_session;spec=session.spec
        w=max(700,cv.winfo_width());h=max(470,cv.winfo_height());x0,y0,x1,y1=55,58,w-245,h-48
        cv.create_line(x0,y0,x1,y0,x1,y1,x0,y1,x0,y0,fill='#398f7d',width=13,joinstyle='round')
        flowing=self.component_placement_complete()
        title_x=(x0+x1)/2;cv.create_rectangle(title_x-170,y0-43,title_x+170,y0-10,fill='#fff8cf',outline='#d2a825',width=3);cv.create_text(title_x,y0-27,text='REFRIGERANT CIRCULATES' if flowing else 'PLACE AVAILABLE DEVICES TO START THE CYCLE',fill=INK,font=(FONT,10,'bold'))
        fraction=(session.mass_flow-session.MIN_MASS_FLOW)/(session.MAX_MASS_FLOW-session.MIN_MASS_FLOW);count=6+round(17*fraction)
        for i in range(count):
            phase=((self.clock*(.06+.16*fraction) if flowing else 0.)+i/count)%1;x,y=self.onboarding_loop_point(phase,x0,y0,x1,y1)
            cv.create_oval(x-6,y-6,x+6,y+6,fill=self.refrigerant_state_color(phase),outline='#28444f')
        active={'Q̇':True,'Ẇ':self.component_unlocked('compressor'),'Δ(V²/2)':self.component_unlocked('valve'),'gΔz':self.component_unlocked('condenser')}
        content_left=x0+40
        content_right=x1-42
        clue_x=(content_left+content_right)/2;top=y0+42
        cv.create_text(clue_x,top,text='FIRST LAW • STEADY-STATE STEADY-FLOW',fill=INK,font=(FONT,11,'bold'))
        pieces=(('Q̇ − ','Q̇'),('Ẇ','Ẇ'),(' = ',None),('ṁ',None),('[Δh + ',None),('Δ(V²/2)','Δ(V²/2)'),(' + ',None),('gΔz','gΔz'),(']',None))
        font=tkfont.Font(family=FONT,size=17,weight='bold');total=sum(font.measure(t) for t,_ in pieces);sx=clue_x-total/2
        term_colors={'Q̇':TARGET_COLOR,'Ẇ':'#8b5cc7','gΔz':'#2c8b78','Δ(V²/2)':'#4e859d'}
        for text,key in pieces:
            width=font.measure(text);enabled=True if key is None else active[key]
            color=MASS_FLOW_COLOR if text=='ṁ' else INK if key is None else term_colors[key] if enabled else '#858c8b'
            cv.create_text(sx,top+34,text=text,fill=color,font=font,anchor='w')
            if key and not enabled:cv.create_line(sx-2,top+44,sx+width+2,top+24,fill=HOT_COLOR,width=3)
            sx+=width
        constants=(('Refrigerant inlet enthalpy, h₁','240,000 J/kg'),('Refrigerant outlet enthalpy, h₂','400,000 J/kg'))+spec.constants
        definition_x=content_left
        value_x=content_right
        start_y=top+82;planned_ass_top=y1-15-108
        gap=min(27,max(18,(planned_ass_top-start_y-18)/max(1,len(constants)-1)))
        for row,(definition,value) in enumerate(constants):
            yy=start_y+row*gap;cv.create_text(definition_x,yy,text=definition,fill=INK,font=(FONT,10),anchor='w');cv.create_text(value_x,yy,text=value,fill=INK,font=(FONT,10,'bold'),anchor='e')
        ass_left,ass_right=x0+22,x1-22;ass_bottom=y1-15;ass_top=planned_ass_top
        cv.create_rectangle(ass_left,ass_top,ass_right,ass_bottom,fill='#fff8cf',outline='#d2a825',width=2)
        cv.create_text(ass_left+18,ass_top+15,text='ASSUMPTIONS',fill='#9b7415',font=(FONT,9,'bold'),anchor='w')
        inactive=[(term,{'Ẇ':'no shaft work','Δ(V²/2)':'negligible velocity','gΔz':'negligible change in height'}[term]) for term in ('Ẇ','Δ(V²/2)','gΔz') if not active[term]]
        if inactive:
            assumption_font=tkfont.Font(family=FONT,size=11,weight='bold');term_x=ass_left+58;text_x=ass_left+160
            for row,(term,description) in enumerate(inactive):
                yy=ass_top+38+row*27;tw=assumption_font.measure(term);cv.create_text(term_x,yy,text=term,fill='#6f777a',font=assumption_font,anchor='w');cv.create_line(term_x-2,yy+8,term_x+tw+2,yy-8,fill=HOT_COLOR,width=3);cv.create_text(text_x,yy,text=description,fill=INK,font=(FONT,11,'bold'),anchor='w')
        else:cv.create_text((ass_left+ass_right)/2,(ass_top+ass_bottom)/2,text='FULL SSSF FIRST LAW ACTIVE',fill=TARGET_COLOR,font=(FONT,13,'bold'))
        positions={
            'compressor':(x0+25,y0-38,112,62),
            'condenser':(x1-150,y0-38,118,62),
            'valve':(x0-34,y1-33,104,66),
            'evaporator':(x1-56,y1-33,112,66)}
        self.progression_component_boxes={};self.progression_device_targets={}
        for name,(dx,dy,dw,dh) in positions.items():
            if not self.component_unlocked(name):continue
            box=(dx,dy,dx+dw,dy+dh);self.progression_device_targets[name]=box
            if name in getattr(self,'component_devices_placed',set()):
                self.draw_main_loop_component(cv,name,dx,dy,dw,dh,'#8b5cc7');self.progression_component_boxes[name]=box
            else:
                cv.create_rectangle(*box,fill='#fffdf9',outline='#8b5cc7',width=4,dash=(8,5))
                cv.create_text(dx+dw/2,dy+dh/2,text='PLACE\nDEVICE HERE',fill='#8b5cc7',font=(FONT,8,'bold'),justify='center')
        fx,fy,fw,fh=w-205,60,180,h-125;cv.create_rectangle(fx-7,fy-25,fx+fw+7,fy+fh+7,fill='#f1f7f4',outline='#55746b',width=3);cv.create_text(fx+fw/2,fy-12,text='REFRIGERATOR',fill=INK,font=(FONT,11,'bold'))
        cv.create_rectangle(fx,fy,fx+fw,fy+fh,fill='#bdd9d2',outline='#55746b',width=4);cv.create_rectangle(fx+15,fy+18,fx+fw-15,fy+fh-18,fill='#eaf7f4',outline='#8db5aa',width=3)
        cv.create_window(fx+fw/2,fy+45,window=self.component_state_guide_button)
        shelf=fy+fh-55;cv.create_line(fx+22,shelf,fx+fw-22,shelf,fill='#8db5aa',width=6)
        if spec.key=='compressor':
            # A friendly segmented chocolate-bar character replaces the label.
            bx0,by0,bx1,by1=fx+35,shelf-104,fx+145,shelf-18;cv.create_rectangle(bx0-12,by0+8,bx1+12,by1-8,fill='#d5a24c',outline='#8c5a20',width=3);cv.create_rectangle(bx0,by0,bx1,by1,fill='#7a4328',outline='#4c2817',width=4)
            for col in range(3):
                for row in range(2):cv.create_rectangle(bx0+8+col*32,by0+8+row*35,bx0+34+col*32,by0+36+row*35,fill='#9a5a36',outline='#5c301d',width=2)
            cv.create_oval(fx+76,shelf-70,fx+82,shelf-64,fill='#fff',outline='');cv.create_oval(fx+100,shelf-70,fx+106,shelf-64,fill='#fff',outline='');cv.create_arc(fx+80,shelf-62,fx+104,shelf-45,start=200,extent=140,style='arc',outline='#fff',width=2)
        elif spec.key=='condenser':
            for col in range(4):bx=fx+40+col*27;cv.create_rectangle(bx,shelf-76,bx+16,shelf-16,fill='#9fd3e7',outline='#4e859d',width=2)
        else:
            cv.create_oval(fx+24,shelf-64,fx+116,shelf-14,fill='#e6d7b7',outline='#8e6a3d',width=2);cv.create_polygon(fx+38,shelf-38,fx+57,shelf-55,fx+70,shelf-31,fill='#f1c64d',outline='#9b7415')
            for col in range(3):bx=fx+126+col*17;cv.create_rectangle(bx,shelf-60,bx+11,shelf-15,fill='#9fd3e7',outline='#4e859d')
        if self.placement_message:cv.create_text((x0+x1)/2,y1+27,text=self.placement_message,fill=TARGET_COLOR if 'CONNECTED' in self.placement_message else HOT_COLOR,font=(FONT,9,'bold'))
        self.draw_dragged_device(cv,'component')
        if spec.component=='valve':
            state_points=((x0,y0+34),(x0+155,y0),(x1,y0+86),(x0+82,y1))
            for number,(sx_state,sy_state) in enumerate(state_points,1):
                cv.create_oval(sx_state-12,sy_state-12,sx_state+12,sy_state+12,fill='#fff8cf',outline='#8b5cc7',width=3)
                cv.create_text(sx_state,sy_state,text=str(number),fill=INK,font=(FONT,9,'bold'))
        self.component_callout_box=None
        self.component_callout_close_box=None
        if self.component_callout and self.component_callout in self.progression_component_boxes:
            name=self.component_callout;box=self.progression_component_boxes[name];by=max(62,min(h-238,box[1]-18));call_bottom=by+218
            use_right=name=='compressor' or box[0]<390
            if use_right:
                call_left=box[2]+22;call_right=min(w-15,call_left+380)
                if call_right-call_left<300:use_right=False
            if not use_right:
                call_right=box[0]-22;call_left=max(15,call_right-380)
            self.component_callout_box=(call_left,by,call_right,call_bottom)
            anchor_y=(box[1]+box[3])/2
            if use_right:cv.create_polygon(call_left,anchor_y-28,box[2],anchor_y,call_left,anchor_y+28,fill='#fffdf9',outline=INK,width=3)
            else:cv.create_polygon(call_right,anchor_y-28,box[0],anchor_y,call_right,anchor_y+28,fill='#fffdf9',outline=INK,width=3)
            cv.create_rectangle(call_left,by,call_right,call_bottom,fill='#fffdf9',outline=INK,width=4)
            purpose={'evaporator':'Absorbs thermal energy from the load.','compressor':'Adds shaft work and raises pressure.','condenser':'Rejects thermal energy to the surroundings.','valve':'Lowers pressure through a restriction.'}[name]
            display_name='EXPANSION VALVE' if name=='valve' else name.upper()
            self.component_look_inside_text.set(f'LOOK INSIDE {display_name}')
            close_x,close_y=call_left+17,by+17;self.component_callout_close_box=(close_x-12,close_y-12,close_x+12,close_y+12)
            cv.create_oval(close_x-10,close_y-10,close_x+10,close_y+10,fill='#fff0ef',outline=HOT_COLOR,width=2)
            cv.create_text(close_x,close_y,text='×',fill=HOT_COLOR,font=(FONT,12,'bold'))
            cv.create_text(call_left+42,by+24,text=display_name,fill=INK,font=(FONT,13,'bold'),anchor='w')
            cv.create_text(call_left+22,by+56,text=purpose,fill=INK,font=(FONT,10,'bold'),anchor='nw',width=call_right-call_left-44)
            cv.create_window((call_left+call_right)/2,call_bottom-35,window=self.component_look_inside_button)

    def draw_component_story(self):
        cv=self.component_story;cv.delete('all');session=self.component_session;spec=session.spec
        w=max(760,cv.winfo_width());h=max(250,cv.winfo_height());scale=max(1.,min(1.9,h/300.));progress=session.elapsed_seconds/session.duration_seconds if session.phase=='running' else 1.
        failed=session.phase=='result' and session.outcome!='success';succeeded=session.phase=='result' and session.outcome=='success'
        narration=spec.success_story if succeeded else spec.failure_story if failed else 'Time passes while the refrigerator cools the load…'
        narration_y=68 if failed else 28
        cv.create_text(w/2,narration_y,text=narration,fill=TARGET_COLOR if succeeded else HOT_COLOR if failed else INK,
                       font=(FONT,max(13,int(13*scale)),'bold'),width=w-180,justify='center',anchor='n')
        if session.phase=='running':cv.create_window(w-24,26,window=self.component_speed_button,anchor='ne')
        self.draw_elapsed_clock(cv,w/2,108*scale,40*scale,progress,spec.duration_hours)
        ground=h-25*scale;room_x=w-130*scale
        cv.create_rectangle(45*scale,ground-86*scale,180*scale,ground,fill='#ece3f5',outline='#8b6aae',width=3);cv.create_text(112*scale,ground-102*scale,text='BEFORE',fill=INK,font=(FONT,9,'bold'))
        self.draw_room_fridge_load(cv,room_x,ground-5*scale,spec.load_name,
                                   HOT_COLOR if failed else TARGET_COLOR,scale)
        travel=max(0.,min(1.,(progress-.10)/.72));px=195*scale+(room_x-240*scale)*travel;py=ground-47*scale;is_travis=spec.key=='compressor';face='#8fcf88' if failed and not is_travis else '#f2cf67'
        if spec.key=='valve':self.draw_party_people(cv,px,ground,scale)
        cv.create_oval(px-22*scale,py-25*scale,px+22*scale,py+19*scale,fill=face,outline='#8b6822',width=3)
        if is_travis:
            cv.create_arc(px-22*scale,py-29*scale,px+22*scale,py+7*scale,start=0,extent=180,style='pieslice',fill='#5b3423',outline='#402318',width=2)
            cv.create_line(px-14*scale,py+1*scale,px-9*scale,py+13*scale,px,py+18*scale,px+9*scale,py+13*scale,px+14*scale,py+1*scale,fill='#5b3423',width=max(3,int(4*scale)),smooth=True)
        else:
            cv.create_polygon(px-21*scale,py-15*scale,px-10*scale,py-32*scale,px,py-19*scale,px+12*scale,py-34*scale,px+21*scale,py-13*scale,fill='#d7a92f',outline='#9c741c')
        for dx in (-8,8):cv.create_oval(px+(dx-2)*scale,py-8*scale,px+(dx+2)*scale,py-4*scale,fill=INK,outline='')
        cv.create_arc(px-11*scale,py+(2 if failed else -7)*scale,px+11*scale,py+(16 if failed else 10)*scale,start=20 if failed else 200,extent=140,style='arc',outline=INK,width=3);cv.create_line(px,py+19*scale,px,ground-4*scale,fill='#c94242' if is_travis else '#8b5cc7',width=max(9,int(9*scale)));cv.create_line(18,ground,w-18,ground,fill='#c9b99a',width=3)
        if succeeded and spec.key=='valve':
            colors=(SUPERHEATED_COLOR,TARGET_COLOR,'#8b5cc7','#f2cf67')
            for index in range(18):
                confetti_x=room_x-230*scale+(index*29*scale)%430
                confetti_y=145*scale+(index*41+self.clock*35)%max(45,ground-175*scale)
                cv.create_line(confetti_x-4,confetti_y-5,confetti_x+4,confetti_y+5,fill=colors[index%len(colors)],width=3)

    def start_charcuterie(self):
        self.charcuterie=CharcuterieSession();self.charcuterie_flow.set(self.charcuterie.mass_flow)
        self.charcuterie_devices_placed=set();self.placement_message=''
        self.evaporator_detail_return_screen='charcuterie'
        self.charcuterie_evaporator_callout=False
        self.charcuterie_flow_text.set(f'{self.charcuterie.mass_flow:.4f} kg/s')
        self.charcuterie_evaporator_capacity.set(self.charcuterie.evaporator_capacity_w)
        self.charcuterie_detail_mass_flow_text.set(f'ṁ = {self.charcuterie.mass_flow:.4f} kg/s')
        self.charcuterie_evaporator_capacity_text.set(f'Q̇ = {self.charcuterie.evaporator_capacity_w:.0f} W')
        self.charcuterie_evaporator_slider_value.set(f'{self.charcuterie.evaporator_capacity_w:.0f} W')
        self.charcuterie_evaporator_controls.pack_forget();self.show_screen('charcuterie')
        # Let Tk allocate the final canvas width before the first gauge draw.
        # Subsequent slider updates now redraw at exactly the same coordinates.
        self.root.update_idletasks();self.render_charcuterie_state()

    def change_charcuterie_flow(self,value):
        if not hasattr(self,'charcuterie') or self.charcuterie.phase!='planning':return
        self.charcuterie.set_mass_flow(float(value));self.charcuterie_flow_text.set(f'{self.charcuterie.mass_flow:.4f} kg/s')
        self.charcuterie_detail_mass_flow_text.set(f'ṁ = {self.charcuterie.mass_flow:.4f} kg/s')
        self.render_charcuterie_state()

    def open_charcuterie_component_from_tray(self,name):
        if name!='evaporator' or not getattr(self.charcuterie,'evaporator_revealed',False):return
        self.open_charcuterie_evaporator_detail()

    def update_charcuterie_component_tray(self):
        available=getattr(self.charcuterie,'evaporator_revealed',False)
        for name,(row,icon,text_frame,name_label,status) in self.charcuterie_component_rows.items():
            active=name=='evaporator' and available
            bg='#dff3ec' if active else '#e1e4e3';border='#398f7d' if active else '#a9afad';fg=INK if active else '#777d7b'
            row.configure(bg=bg,highlightbackground=border,highlightthickness=3 if active else 2,cursor='hand2' if active else 'arrow')
            icon.configure(bg=bg);text_frame.configure(bg=bg);name_label.configure(bg=bg,fg=fg);status.configure(bg=bg,fg='#398f7d' if active else '#969c9a',text='AVAILABLE' if active else 'LOCKED')
            for item in icon.find_all():
                if icon.type(item)=='line':icon.itemconfigure(item,fill='#398f7d' if active else '#7e8784')
                elif icon.type(item) in ('rectangle','oval','polygon'):icon.itemconfigure(item,outline='#398f7d' if active else '#7e8784')

    def change_charcuterie_package(self,package):
        if self.charcuterie.set_evaporator_package(package):self.render_charcuterie_state()

    def run_charcuterie(self):
        self.reset_decision_speed()
        if (not self.charcuterie.evaporator_revealed and
                self.charcuterie.mass_flow>=self.charcuterie.MAX_MASS_FLOW-.00005):
            self.show_charcuterie_mass_limit();return
        if self.charcuterie.evaporator_revealed and 'evaporator' not in self.charcuterie_devices_placed:return
        if self.charcuterie.start():self.render_charcuterie_state()

    def retry_charcuterie(self):
        if self.charcuterie.retry():self.render_charcuterie_state()

    def finish_charcuterie_sequence(self):
        self.start_component_round(0)

    def show_charcuterie_mass_limit(self):
        if self.charcuterie.evaporator_revealed:return
        self.charcuterie.reveal_evaporator();self.show_charcuterie_evaporator_lesson();return
        win=tk.Toplevel(self.root);win.title('Mass flow is not enough');win.geometry('650x470');win.configure(bg=CREAM);win.transient(self.root)
        card=ttk.Frame(win,padding=26);card.pack(fill='both',expand=True)
        title=ttk.Label(card,text='',font=(FONT,22,'bold'),wraplength=580);title.pack(anchor='w')
        copy=ttk.Label(card,text='',font=(FONT,13),wraplength=580,justify='left');copy.pack(anchor='w',fill='x',pady=(15,8))
        art=tk.Canvas(card,height=145,bg='#f1f7f4',highlightthickness=1,highlightbackground='#b8d4ca');art.pack(fill='x',expand=True,pady=8)
        button=ttk.Button(card,text='Continue',style='Accent.TButton');button.pack(anchor='e',ipadx=24,ipady=7,pady=(8,0))
        pages=(
            ('Mass flow alone is not enough',
             'You moved as much refrigerant as possible, but the food is still too warm.\n\n• Mass flow tells us how much refrigerant moves each second.\n• Another device is limiting how much thermal energy the refrigerator can absorb.'),
            ('Meet the evaporator',
             '• The evaporator receives cold, low-pressure refrigerant.\n• Thermal energy leaves the meats, cheeses, and water and enters the refrigerant here.\n• The refrigerant boils as it absorbs that thermal energy.'),
            ('Your next step',
             'The evaporator has appeared in the refrigeration loop.\n\nIt is highlighted in yellow. Click it to learn what it does, then choose Look Inside Evaporator to inspect its inlet and outlet.'))
        def show_page(index):
            heading,text=pages[index];title.configure(text=heading);copy.configure(text=text);art.delete('all');w=max(560,art.winfo_width())
            if index==0:
                art.create_line(45,75,w-45,75,fill='#d2e3df',width=12,arrow='last')
                for x in range(70,int(w-60),43):art.create_oval(x-6,69,x+6,81,fill='#f2cf67',outline='#7f6828')
                art.create_text(w/2,28,text='MAXIMUM FLOW • STILL TOO WARM',fill=HOT_COLOR,font=(FONT,12,'bold'))
            else:
                art.create_rectangle(w*.60-95,35,w*.60+95,115,fill='#fff8cf',outline='#d2a825',width=4)
                art.create_text(w*.60,75,text='EVAPORATOR',fill=INK,font=(FONT,14,'bold'))
                art.create_oval(45,48,175,106,fill='#e6d7b7',outline='#8e6a3d',width=2);art.create_text(110,77,text='FOOD + WATER',fill=INK,font=(FONT,9,'bold'))
                art.create_line(185,77,w*.60-105,77,fill=HOT_COLOR,width=5,arrow='last')
            if index<len(pages)-1:button.configure(text='Continue',command=lambda:show_page(index+1))
            else:button.configure(text='Show me the evaporator',command=lambda:(win.destroy(),self.render_charcuterie_state()))
        show_page(0);win.lift();win.focus_set()

    def charcuterie_cycle_click(self,event):
        box=getattr(self,'charcuterie_evaporator_box',None)
        if not box or not self.charcuterie.evaporator_revealed or 'evaporator' not in getattr(self,'charcuterie_devices_placed',set()):return
        close_box=getattr(self,'charcuterie_callout_close_box',None)
        if close_box and close_box[0]<=event.x<=close_box[2] and close_box[1]<=event.y<=close_box[3]:
            self.charcuterie_evaporator_callout=False;self.draw_charcuterie_cycle();return
        x,y,xx,yy=box
        if x<=event.x<=xx and y<=event.y<=yy:self.open_charcuterie_device_popup();return
        callout_box=getattr(self,'charcuterie_callout_box',None)
        if callout_box and callout_box[0]<=event.x<=callout_box[2] and callout_box[1]<=event.y<=callout_box[3]:return
        if self.charcuterie_evaporator_callout:
            self.charcuterie_evaporator_callout=False;self.draw_charcuterie_cycle()

    def open_charcuterie_device_popup(self):
        # Keep this information visibly attached to the device instead of
        # opening a detached window. The embedded real button also avoids the
        # unreliable first-click behavior of the old transient popup.
        self.charcuterie_evaporator_callout=True
        self.draw_charcuterie_cycle()

    def charcuterie_cycle_solution(self):
        lv,_,_=make_learning_level(1)
        package=self.charcuterie.evaporator_package
        reference=design_for(lv,capacity=package)
        params=replace(reference,m_dot=self.charcuterie.mass_flow,capacity=package)
        return lv,solve_cycle(params,lv)

    def current_evaporator_session(self):
        if self.evaporator_detail_return_screen=='component_round' and hasattr(self,'component_session'):
            return self.component_session
        return getattr(self,'charcuterie',None)

    def open_charcuterie_evaporator_detail(self,return_screen=None):
        if self.charcuterie_device_window and self.charcuterie_device_window.winfo_exists():self.charcuterie_device_window.destroy()
        self.charcuterie_device_window=None
        self.charcuterie_evaporator_callout=False
        if return_screen is not None:self.evaporator_detail_return_screen=return_screen
        else:self.evaporator_detail_return_screen='component_round' if self.screen=='component_round' else 'charcuterie'
        session=self.current_evaporator_session()
        if session is None:return
        if self.evaporator_detail_return_screen=='charcuterie':session.inspect_evaporator()
        self.charcuterie_evaporator_capacity.set(session.evaporator_capacity_w)
        self.charcuterie_evaporator_slider.configure(state='normal' if session.phase=='planning' else 'disabled')
        self.charcuterie_detail_mass_flow_text.set(f'ṁ = {session.mass_flow:.4f} kg/s')
        self.charcuterie_evaporator_capacity_text.set(f'Q̇ = {session.evaporator_capacity_w:.0f} W')
        self.charcuterie_evaporator_slider_value.set(f'{session.evaporator_capacity_w:.0f} W')
        self.show_screen('charcuterie_evaporator_detail');self.root.update_idletasks();self.draw_charcuterie_evaporator_detail()

    def render_charcuterie_state(self):
        session=self.charcuterie
        self.update_charcuterie_component_tray()
        self.charcuterie_slider.configure(state='normal' if session.phase=='planning' else 'disabled')
        placement_ready=(not session.evaporator_revealed or 'evaporator' in getattr(self,'charcuterie_devices_placed',set()))
        self.charcuterie_run_button.configure(state='normal' if session.phase=='planning' and placement_ready else 'disabled')
        if session.failed_once:self.charcuterie_hints_button.grid()
        else:self.charcuterie_hints_button.grid_remove()
        if session.phase=='planning':
            self.charcuterie_story.configure(height=150)
            self.charcuterie_temperature.set(f'Starting charcuterie temperature: {session.INITIAL_TEMPERATURE_F:.1f}°F')
            if not self.charcuterie_play.winfo_manager():self.charcuterie_play.pack(fill='both',expand=True,after=self.charcuterie_gauge)
            self.charcuterie_story.pack_forget();self.charcuterie_result.pack_forget();self.charcuterie_retry_button.pack_forget();self.charcuterie_continue_button.pack_forget()
            if not self.charcuterie_run_shell.winfo_manager():self.charcuterie_run_shell.pack(anchor='center')
        elif session.phase=='running':
            self.charcuterie_story.configure(height=430)
            self.charcuterie_play.pack_forget();self.charcuterie_result.pack_forget();self.charcuterie_run_shell.pack_forget()
            if not self.charcuterie_story.winfo_manager():self.charcuterie_story.pack(fill='both',expand=True,after=self.charcuterie_gauge,pady=(0,8))
            self.root.update_idletasks()
            self.charcuterie_temperature.set(f'Charcuterie temperature now: {session.temperature_f:.1f}°F')
        else:
            self.charcuterie_story.configure(height=290)
            self.charcuterie_play.pack_forget();self.charcuterie_run_shell.pack_forget()
            if not self.charcuterie_story.winfo_manager():self.charcuterie_story.pack(fill='both',expand=True,after=self.charcuterie_gauge,pady=(0,8))
            self.charcuterie_temperature.set(f'Final charcuterie temperature: {session.temperature_f:.1f}°F')
            detail=('The meats and cheeses reached a safe temperature before Taylor returned.' if session.outcome=='success' else session.result_guidance)
            self.charcuterie_result_detail.configure(text=detail)
            if session.outcome=='success':self.charcuterie_remember.pack_forget()
            elif not self.charcuterie_remember.winfo_manager():self.charcuterie_remember.pack(fill='x',pady=(14,0))
            if not self.charcuterie_result.winfo_manager():self.charcuterie_result.pack(fill='x',after=self.charcuterie_story,pady=(10,0))
            if not self.charcuterie_retry_button.winfo_manager():self.charcuterie_retry_button.pack(side='left',padx=(18,8),ipadx=8,ipady=3)
            if session.outcome=='success' and not self.charcuterie_continue_button.winfo_manager():self.charcuterie_continue_button.pack(side='right',padx=8,ipadx=46,ipady=12)
        shown=session.INITIAL_TEMPERATURE_F if session.phase=='planning' else session.temperature_f
        self.draw_charcuterie_gauge(shown);self.draw_charcuterie_cycle()
        if session.phase in ('running','result'):self.draw_charcuterie_story()

    def draw_charcuterie_gauge(self,temperature):
        cv=self.charcuterie_gauge;cv.delete('all');w=max(760,cv.winfo_width());x0,x1=52,w-52;y=45
        def xpos(value):return x0+(x1-x0)*(value-25.)/55.
        cv.create_rectangle(x0,y,xpos(36),y+31,fill='#b8d7ea',outline='')
        cv.create_rectangle(xpos(36),y,xpos(41),y+31,fill='#8bd0b4',outline=TARGET_COLOR,width=3)
        cv.create_rectangle(xpos(41),y,x1,y+31,fill='#ef9994',outline='')
        for value,label in ((25,'TOO COLD'),(80,'TOO WARM')):
            x=xpos(value);cv.create_line(x,y-5,x,y+39,fill=INK,width=3)
            color=HOT_COLOR if value==80 else '#4e859d'
            cv.create_text(x,y+55,text=label,fill=color,font=(FONT,11,'bold'))
        for value in (36,41):
            x=xpos(value);cv.create_line(x,y-7,x,y+40,fill=TARGET_COLOR,width=3)
        target_x=(xpos(36)+xpos(41))/2
        cv.create_rectangle(target_x-78,y+42,target_x+78,y+69,fill='#e8f6ef',outline=TARGET_COLOR,width=2)
        cv.create_text(target_x,y+56,text='TARGET  36–41°F',fill=TARGET_COLOR,font=(FONT,11,'bold'))
        marker=xpos(max(25,min(80,temperature)));cv.create_polygon(marker-9,y-17,marker+9,y-17,marker,y-2,fill=INK);cv.create_text(marker,y-31,text=f'{temperature:.1f}°F',fill=INK,font=(FONT,14,'bold'))
        cv.create_text(w/2,142,text='CHARCUTERIE TEMPERATURE',fill=INK,font=(FONT,10,'bold'))

    @staticmethod
    def draw_detailed_evaporator(cv,x,y,w,h):
        cv.create_rectangle(x,y,x+w,y+h,fill='#dff3ec',outline='#55746b',width=4)
        side_margin=max(8,min(18,w*.09));vertical_margin=max(7,min(15,h*.18))
        left=x+side_margin;right=x+w-side_margin;top=y+vertical_margin;bottom=y+h-vertical_margin;points=[]
        for row in range(5):
            yy=top+(bottom-top)*row/4
            points.extend(((left if row%2==0 else right,yy),(right if row%2==0 else left,yy)))
        pipe_outer=max(5,min(10,int(h/8)));pipe_inner=max(3,pipe_outer-4)
        cv.create_line(*[value for point in points for value in point],fill=INK,width=pipe_outer,joinstyle='round')
        cv.create_line(*[value for point in points for value in point],fill='#77cdb6',width=pipe_inner,joinstyle='round')
        for index in range(12):
            u=(index/12)%1;bx=left+(right-left)*((index%4)+.5)/4;by=bottom-u*(bottom-top);radius=2+index%3
            cv.create_oval(bx-radius,by-radius,bx+radius,by+radius,
                           fill=MIXTURE_COLOR if u<.55 else VAPOR_COLOR,outline='#28444f',width=2)

    def draw_charcuterie_evaporator_detail(self):
        if not hasattr(self,'charcuterie_detail_canvas'):return
        session=self.current_evaporator_session()
        if session is None:return
        cv=self.charcuterie_detail_canvas;cv.delete('all');w=max(1050,cv.winfo_width());h=max(430,cv.winfo_height())
        ew=min(650,w*.50);eh=min(330,h*.64);ex=(w-ew)/2;ey=(h-eh)/2-5

        # Keep the state descriptions well outside the heat exchanger so the
        # labels remain readable at every supported window size.
        box_w=max(190,ex-65);box_h=150;box_y=h/2-box_h/2
        cv.create_rectangle(24,box_y,24+box_w,box_y+box_h,fill='#dff3fb',outline='#4e859d',width=3)
        cv.create_text(24+box_w/2,box_y+28,text='INLET CONDITIONS',fill='#376b80',font=(FONT,13,'bold'))
        cv.create_text(24+box_w/2,box_y+82,text='Liquid–vapor mixture\nLow pressure',fill=INK,font=(FONT,15,'bold'),justify='center')
        outlet_x=ex+ew+42;outlet_w=max(190,w-outlet_x-24)
        cv.create_rectangle(outlet_x,box_y,outlet_x+outlet_w,box_y+box_h,fill='#fff0df',outline=MASS_FLOW_COLOR,width=3)
        cv.create_text(outlet_x+outlet_w/2,box_y+28,text='OUTLET CONDITIONS',fill=MASS_FLOW_COLOR,font=(FONT,13,'bold'))
        cv.create_text(outlet_x+outlet_w/2,box_y+82,text='Vapor\nLow pressure',fill=INK,font=(FONT,16,'bold'),justify='center')

        cv.create_rectangle(ex-8,ey-8,ex+ew+8,ey+eh+8,fill='#fff8cf',outline='#d2a825',width=5)
        cv.create_rectangle(ex,ey,ex+ew,ey+eh,fill='#dff3ec',outline='#55746b',width=4)
        left=ex+30;right=ex+ew-30;top=ey+32;bottom=ey+eh-32;points=[]
        rows=5
        for row in range(rows):
            yy=top+(bottom-top)*row/(rows-1)
            points.extend(((left if row%2==0 else right,yy),(right if row%2==0 else left,yy)))
        flat=[value for point in points for value in point]
        cv.create_line(*flat,fill='#243c4a',width=24,joinstyle='round',capstyle='round')
        capacity_norm=max(0.,min(1.,(session.evaporator_capacity_w-100.)/120.))
        cv.create_line(*flat,fill=MIXTURE_COLOR,width=15,joinstyle='round',capstyle='round')
        cv.create_line(24+box_w,top,left,top,fill='#243c4a',width=24,capstyle='round')
        cv.create_line(24+box_w,top,left,top,fill=MIXTURE_COLOR,width=15,capstyle='round',arrow='last')
        outlet_y=bottom if (rows-1)%2==0 else bottom
        cv.create_line(right,outlet_y,outlet_x,outlet_y,fill='#243c4a',width=24,capstyle='round')
        cv.create_line(right,outlet_y,outlet_x,outlet_y,fill=VAPOR_COLOR,width=15,capstyle='round',arrow='last')

        path=[(24+box_w,top),(left,top)]+points+[(outlet_x,outlet_y)]
        segments=[];total=0.
        for a,b in zip(path,path[1:]):
            length=math.hypot(b[0]-a[0],b[1]-a[1]);segments.append((a,b,length));total+=length
        fraction=(session.mass_flow-session.MIN_MASS_FLOW)/(session.MAX_MASS_FLOW-session.MIN_MASS_FLOW)
        speed=.018+.052*fraction
        for index in range(22):
            distance=((self.clock*speed+index/22)%1)*total;travelled=0.
            for a,b,length in segments:
                if distance<=travelled+length:
                    u=(distance-travelled)/max(1,length);px=a[0]+(b[0]-a[0])*u;py=a[1]+(b[1]-a[1])*u
                    overall=(travelled+u*length)/max(1,total)
                    vapor_start=.78-.48*capacity_norm
                    color=MIXTURE_COLOR if overall<vapor_start else VAPOR_COLOR
                    radius=9 if color==MIXTURE_COLOR else 12
                    cv.create_oval(px-radius,py-radius,px+radius,py+radius,fill=color,outline='#28444f',width=2)
                    break
                travelled+=length

        arrow_count=3+round(6*capacity_norm)
        for index in range(arrow_count):
            ax=ex+ew*((index+1)/(arrow_count+1));phase=(self.clock*(.11+.12*capacity_norm)+index/max(1,arrow_count))%1;ay=ey+eh+38-phase*(eh+70)
            cv.create_line(ax,ay+24,ax,ay,fill=HOT_COLOR,width=5,arrow='last')
        cv.create_text(w/2,ey-28,text='THERMAL ENERGY ENTERS FROM THE FOOD + WATER',fill=HOT_COLOR,font=(FONT,13,'bold'))
        cv.create_window(w-86,34,window=self.charcuterie_visual_guide_button)

    def draw_charcuterie_cycle(self):
        if not hasattr(self,'charcuterie'):return
        cv=self.charcuterie_cycle;cv.delete('all');w=max(650,cv.winfo_width());h=max(430,cv.winfo_height());x0,y0,x1,y1=55,58,w-310,h-48
        cv.create_line(x0,y0,x1,y0,x1,y1,x0,y1,x0,y0,fill='#398f7d',width=13,joinstyle='round')
        evaporator_placed='evaporator' in getattr(self,'charcuterie_devices_placed',set())
        flowing=not self.charcuterie.evaporator_revealed or evaporator_placed
        title_x=(x0+x1)/2;cv.create_rectangle(title_x-170,y0-43,title_x+170,y0-10,fill='#fff8cf',outline='#d2a825',width=3);cv.create_text(title_x,y0-27,text='REFRIGERANT CIRCULATES' if flowing else 'DRAG THE EVAPORATOR HERE TO START THE CYCLE',fill=INK,font=(FONT,10,'bold'))
        fraction=(self.charcuterie.mass_flow-CharcuterieSession.MIN_MASS_FLOW)/(CharcuterieSession.MAX_MASS_FLOW-CharcuterieSession.MIN_MASS_FLOW)
        count=5+round(18*fraction);particle_speed=.025+.10*fraction
        for index in range(count):
            phase=((self.clock*particle_speed if flowing else 0.)+index/count)%1;x,y=self.onboarding_loop_point(phase,x0,y0,x1,y1)
            cv.create_oval(x-6,y-6,x+6,y+6,fill=self.refrigerant_state_color(phase),outline='#28444f')
        clue_x=(x0+x1)/2;top=y0+42
        cv.create_text(clue_x,top,text='FIRST LAW • STEADY-STATE STEADY-FLOW',fill=INK,font=(FONT,11,'bold'))
        if not hasattr(self,'charcuterie_equation_font'):self.charcuterie_equation_font=tkfont.Font(family=FONT,size=17,weight='bold')
        equation=(
            ('Q̇ − ',INK,False),('Ẇ','#6f777a',True),(' = ',INK,False),('ṁ',MASS_FLOW_COLOR,False),('[',INK,False),
            ('(h₂ − h₁)',INK,False),(' + ',INK,False),('Δ(V²/2)','#6f777a',True),
            (' + ',INK,False),('gΔz','#6f777a',True),(']',INK,False))
        width=sum(self.charcuterie_equation_font.measure(text) for text,_,_ in equation);start=clue_x-width/2
        for text,color,strike in equation:
            part_width=self.charcuterie_equation_font.measure(text)
            cv.create_text(start,top+34,text=text,fill=color,font=self.charcuterie_equation_font,anchor='w')
            if strike:cv.create_line(start-2,top+44,start+part_width+2,top+24,fill=HOT_COLOR,width=3)
            start+=part_width
        constants=(('Refrigerant inlet enthalpy, h₁','240,000 J/kg'),('Refrigerant outlet enthalpy, h₂','400,000 J/kg'),
                   ('Combined food + water heat capacity','120,000 J/K'),('Starting charcuterie temperature','72°F'),
                   ('Cooling time','3.5 hours'),('Maximum evaporator setting, Q̇','220 W'))
        # Keep a deliberate inset from the refrigerant path. Once the
        # evaporator is introduced, pull the values left to clear the device.
        content_left=x0+34;content_right=x1-(128 if self.charcuterie.evaporator_revealed else 34)
        definition_x,value_x=content_left,content_right
        for row,(definition,value) in enumerate(constants):
            yy=top+82+row*27;cv.create_text(definition_x,yy,text=definition,fill=INK,font=(FONT,10),anchor='w');cv.create_text(value_x,yy,text=value,fill=INK,font=(FONT,10,'bold'),anchor='e')
        assumption_left,assumption_right=x0+22,x1-22
        assumption_bottom=y1-15;assumption_top=assumption_bottom-108
        cv.create_rectangle(assumption_left,assumption_top,assumption_right,assumption_bottom,fill='#fff8cf',outline='#d2a825',width=2)
        cv.create_text(assumption_left+18,assumption_top+15,text='ASSUMPTIONS',fill='#9b7415',font=(FONT,9,'bold'),anchor='w')
        if not hasattr(self,'charcuterie_assumption_font'):self.charcuterie_assumption_font=tkfont.Font(family=FONT,size=11,weight='bold')
        assumption_rows=(('Ẇ','no shaft work'),('Δ(V²/2)','negligible velocity'),('gΔz','negligible change in height'))
        term_x,text_x=assumption_left+58,assumption_left+160
        for row,(term,description) in enumerate(assumption_rows):
            row_y=assumption_top+38+row*27;term_width=self.charcuterie_assumption_font.measure(term)
            cv.create_text(term_x,row_y,text=term,fill='#6f777a',font=self.charcuterie_assumption_font,anchor='w')
            cv.create_line(term_x-2,row_y+8,term_x+term_width+2,row_y-8,fill=HOT_COLOR,width=3)
            cv.create_text(text_x,row_y,text=description,fill=INK,font=(FONT,11,'bold'),anchor='w')
        if self.charcuterie.evaporator_revealed:
            # The first of four eventual components sits directly on the
            # refrigerant path, leaving the cycle interior available for the
            # equation and later devices available for future progression.
            ew,eh=104,46;ex,ey=x1-ew/2,y0+145;self.charcuterie_evaporator_box=(ex,ey,ex+ew,ey+eh)
            self.charcuterie_device_targets={'evaporator':self.charcuterie_evaporator_box}
        else:
            self.charcuterie_evaporator_box=None;self.charcuterie_device_targets={}
        # Refrigerator and visible load, matching the onboarding composition.
        fx,fy,fw,fh=w-260,40,215,h-112
        cv.create_rectangle(fx-8,fy-30,fx+fw+8,fy+fh+8,fill='#f1f7f4',outline='#55746b',width=3)
        cv.create_text(fx+fw/2,fy-15,text='REFRIGERATOR',fill=INK,font=(FONT,12,'bold'))
        cv.create_rectangle(fx,fy,fx+fw,fy+fh,fill='#bdd9d2',outline='#55746b',width=4);cv.create_rectangle(fx+17,fy+18,fx+fw-17,fy+fh-18,fill='#eaf7f4',outline='#8db5aa',width=3)
        cv.create_text(fx+fw/2,fy+48,text='CHARCUTERIE + WATER',fill=INK,font=(FONT,8,'bold'))
        cv.create_window(fx+fw/2,fy+86,window=self.charcuterie_state_guide_button)
        if self.charcuterie.evaporator_revealed and evaporator_placed:
            ex,ey,ex2,ey2=self.charcuterie_evaporator_box
            pulse=4+2*math.sin(self.clock*5);cv.create_rectangle(ex-pulse,ey-pulse,ex2+pulse,ey2+pulse,fill='#fff8cf',outline='#d2a825',width=4)
            self.draw_detailed_evaporator(cv,ex,ey,ex2-ex,ey2-ey)
            label_x,label_y=(ex+ex2)/2,ey2+21
            cv.create_rectangle(label_x-58,label_y-14,label_x+58,label_y+14,fill='#fff8cf',outline='#d2a825',width=3)
            cv.create_text(label_x,label_y,text='EVAPORATOR',fill=INK,font=(FONT,9,'bold'))
        elif self.charcuterie.evaporator_revealed:
            ex,ey,ex2,ey2=self.charcuterie_evaporator_box
            cv.create_rectangle(ex,ey,ex2,ey2,fill='#fffdf9',outline='#398f7d',width=4,dash=(8,5))
            cv.create_text((ex+ex2)/2,(ey+ey2)/2,text='PLACE\nDEVICE HERE',fill='#398f7d',font=(FONT,8,'bold'),justify='center')
        shelf=fy+fh-58;cv.create_line(fx+22,shelf,fx+fw-22,shelf,fill='#8db5aa',width=6)
        cv.create_oval(fx+24,shelf-56,fx+112,shelf-13,fill='#e6d7b7',outline='#8e6a3d',width=2);cv.create_polygon(fx+40,shelf-35,fx+57,shelf-50,fx+67,shelf-29,fill='#f1c64d',outline='#9b7415');cv.create_oval(fx+76,shelf-47,fx+101,shelf-23,fill='#c87d65',outline='#8b4938')
        for j in range(3):bx=fx+130+j*22;cv.create_rectangle(bx,shelf-52,bx+14,shelf-12,fill='#9fd3e7',outline='#4e859d')
        if self.charcuterie.evaporator_revealed and evaporator_placed:
            ex,ey,ex2,ey2=self.charcuterie_evaporator_box
            start_x,start_y=fx+68,shelf-35;end_x,end_y=ex2,(ey+ey2)/2
            cv.create_oval(fx+17,shelf-64,fx+119,shelf-5,outline=HOT_COLOR,width=5)
            cv.create_line(start_x,start_y,end_x,end_y,fill=HOT_COLOR,width=7,arrow='last',arrowshape=(20,25,10))
            label_x,label_y=fx+fw/2,fy+fh+34
            cv.create_rectangle(label_x-104,label_y-31,label_x+104,label_y+31,fill='#fffdf9',outline=HOT_COLOR,width=2)
            cv.create_text(label_x,label_y,text='THERMAL ENERGY FROM\nFOOD + WATER ENTERS\nTHE EVAPORATOR',
                           fill=HOT_COLOR,font=(FONT,8,'bold'),justify='center',width=188)
        self.charcuterie_callout_box=None;self.charcuterie_callout_close_box=None
        if self.placement_message:cv.create_text((x0+x1)/2,y1+27,text=self.placement_message,fill=TARGET_COLOR if 'CONNECTED' in self.placement_message else HOT_COLOR,font=(FONT,9,'bold'))
        self.draw_dragged_device(cv,'charcuterie')
        if self.charcuterie_evaporator_callout and self.charcuterie.evaporator_revealed and evaporator_placed:
            ex,ey,ex2,ey2=self.charcuterie_evaporator_box
            callout_x1=ex-34;callout_x0=max(24,callout_x1-430);callout_y0=max(55,ey-70);callout_y1=callout_y0+218
            self.charcuterie_callout_box=(callout_x0,callout_y0,callout_x1,callout_y1)
            anchor_y=(ey+ey2)/2
            cv.create_polygon(callout_x1,anchor_y-30,ex,anchor_y,callout_x1,anchor_y+30,
                              fill='#fffdf9',outline=INK,width=3)
            cv.create_rectangle(callout_x0,callout_y0,callout_x1,callout_y1,fill='#fffdf9',outline=INK,width=4)
            close_x,close_y=callout_x0+17,callout_y0+17
            self.charcuterie_callout_close_box=(close_x-12,close_y-12,close_x+12,close_y+12)
            cv.create_oval(close_x-10,close_y-10,close_x+10,close_y+10,fill='#fff0ef',outline=HOT_COLOR,width=2)
            cv.create_text(close_x,close_y,text='×',fill=HOT_COLOR,font=(FONT,12,'bold'))
            cv.create_text((callout_x0+callout_x1)/2+12,callout_y0+27,text='THIS IS THE EVAPORATOR',fill=INK,font=(FONT,15,'bold'))
            info=('Cold, low-pressure refrigerant enters.\n'
                  'Thermal energy from the food and water enters here.\n'
                  'The refrigerant boils and carries that energy away.\n'
                  'The evaporator setting can reach 220 W; the load does not require the maximum.')
            cv.create_text(callout_x0+22,callout_y0+58,text=info,fill=INK,font=(FONT,10,'bold'),
                           anchor='nw',justify='left',width=callout_x1-callout_x0-44)
            cv.create_window((callout_x0+callout_x1)/2,callout_y1-31,window=self.charcuterie_look_inside_button)

    def draw_charcuterie_story(self):
        cv=self.charcuterie_story;cv.delete('all');w=max(760,cv.winfo_width());h=max(250,cv.winfo_height());scale=max(1.,min(1.9,h/300.))
        progress=self.charcuterie.elapsed_seconds/self.charcuterie.DURATION_SECONDS if self.charcuterie.phase=='running' else 1.
        failed=self.charcuterie.phase=='result' and self.charcuterie.outcome!='success'
        succeeded=self.charcuterie.phase=='result' and self.charcuterie.outcome=='success'
        narration=('The food is safe—Taylor is happy!' if succeeded else
                   'The food is outside the safe range—Taylor gets sick.' if failed else
                   'Taylor performs while the charcuterie cools…' if progress<.72 else
                   'Taylor returns to the green room for her snack…')
        cv.create_text(w/2,28,text=narration,fill=TARGET_COLOR if succeeded else HOT_COLOR if failed else INK,
                       font=(FONT,max(14,int(14*scale)),'bold'))
        if self.charcuterie.phase=='running':cv.create_window(w-24,26,window=self.charcuterie_speed_button,anchor='ne')
        self.draw_elapsed_clock(cv,w/2,105*scale,38*scale,progress,3.5)
        # On the compact result card, stop after the outcome and clock. The
        # full green-room scene belongs to the larger timed animation and
        # would otherwise be visibly cropped by the explanation below.
        if self.charcuterie.phase=='result':return
        ground=h-26*scale
        cv.create_rectangle(35*scale,ground-82*scale,175*scale,ground,fill='#ece3f5',outline='#8b6aae',width=3)
        cv.create_text(105*scale,ground-98*scale,text='STAGE',fill=INK,font=(FONT,max(9,int(9*scale)),'bold'))
        failed=self.charcuterie.phase=='result' and self.charcuterie.outcome!='success'
        room_x=w-125*scale
        self.draw_room_fridge_load(cv,room_x,ground-6*scale,'charcuterie',
                                   HOT_COLOR if failed else TARGET_COLOR,scale)
        travel=max(0.,min(1.,(progress-.10)/.72));star_x=190*scale+(room_x-235*scale)*travel;star_y=ground-47*scale
        face='#8fcf88' if failed else '#f2cf67'
        cv.create_oval(star_x-22*scale,star_y-25*scale,star_x+22*scale,star_y+19*scale,fill=face,
                       outline='#4d7c45' if failed else '#8b6822',width=3)
        cv.create_polygon(star_x-21*scale,star_y-15*scale,star_x-10*scale,star_y-32*scale,star_x,star_y-19*scale,
                          star_x+12*scale,star_y-34*scale,star_x+21*scale,star_y-13*scale,
                          fill='#d7a92f',outline='#9c741c')
        for dx in (-8,8):cv.create_oval(star_x+(dx-2)*scale,star_y-8*scale,star_x+(dx+2)*scale,star_y-4*scale,fill=INK,outline='')
        if failed:
            cv.create_arc(star_x-11*scale,star_y+2*scale,star_x+11*scale,star_y+16*scale,start=20,extent=140,style='arc',outline=INK,width=3)
            cv.create_text(star_x+36*scale,star_y-8*scale,text='☹',fill=HOT_COLOR,font=(FONT,max(19,int(19*scale)),'bold'))
        else:cv.create_arc(star_x-11*scale,star_y-7*scale,star_x+11*scale,star_y+10*scale,start=200,extent=140,style='arc',outline=INK,width=3)
        cv.create_line(star_x,star_y+19*scale,star_x,ground-4*scale,fill='#8b5cc7',width=max(9,int(9*scale)))
        cv.create_line(18,ground,w-18,ground,fill='#c9b99a',width=2)

    def open_charcuterie_calculator(self):
        if self.charcuterie_calculator_window and self.charcuterie_calculator_window.winfo_exists():self.charcuterie_calculator_window.lift();return
        win=tk.Toplevel(self.root);self.charcuterie_calculator_window=win;win.title('Calculator');win.geometry('360x430');win.configure(bg=CREAM);win.transient(self.root)
        frame=ttk.Frame(win,padding=18);frame.pack(fill='both',expand=True);ttk.Label(frame,text='CALCULATOR',font=(FONT,16,'bold'),anchor='center').grid(row=0,column=0,columnspan=5,sticky='ew',pady=(0,10))
        value=tk.StringVar();entry=ttk.Entry(frame,textvariable=value,font=(FONT,15),justify='right');entry.grid(row=1,column=0,columnspan=5,sticky='ew',pady=(0,9),ipady=5)
        def append(token):value.set(value.get()+token)
        def evaluate():
            try:value.set(f'{calculate(value.get()):.8g}')
            except ValueError:messagebox.showerror('Calculator','Use numbers and arithmetic symbols only.',parent=win)
        for row,values in enumerate((('7','8','9','÷','C'),('4','5','6','×','('),('1','2','3','−',')'),('0','.','000','+','=')),start=2):
            for col,label in enumerate(values):ttk.Button(frame,text=label,width=4,command=(lambda:value.set('')) if label=='C' else evaluate if label=='=' else lambda token=label:append(token)).grid(row=row,column=col,padx=3,pady=3,sticky='nsew',ipady=6)
        for col in range(5):frame.columnconfigure(col,weight=1)
        win.protocol('WM_DELETE_WINDOW',lambda:(win.destroy(),setattr(self,'charcuterie_calculator_window',None)));entry.focus_set()

    def open_charcuterie_hints(self):
        if not self.charcuterie.failed_once:return
        if self.charcuterie_hints_window and self.charcuterie_hints_window.winfo_exists():self.charcuterie_hints_window.lift();return
        win=tk.Toplevel(self.root);self.charcuterie_hints_window=win;win.title('Hints');win.geometry('650x430');win.configure(bg=CREAM);win.transient(self.root)
        card=ttk.Frame(win,padding=24);card.pack(fill='both',expand=True);ttk.Label(card,text='HINTS',font=(FONT,20,'bold'),anchor='center').pack(fill='x')
        ttk.Label(card,text=self.charcuterie.result_guidance,font=(FONT,14,'bold'),wraplength=570,justify='left').pack(fill='x',pady=(18,14))
        note=tk.Frame(card,bg='#fff8cf',highlightbackground='#d2a825',highlightthickness=2,padx=18,pady=12);note.pack(fill='x')
        tk.Label(note,text='REMEMBER:',font=(FONT,12,'bold'),fg='#8a6816',bg='#fff8cf',anchor='w').pack(fill='x')
        reminder=('Q̇ carried by refrigerant = ṁ(h₂ − h₁)\n\nIncreasing mass flow moves more refrigerant through the cycle each second.'
                  if not self.charcuterie.evaporator_revealed else
                  'Mass flow controls how much refrigerant moves each second.\nThe evaporator setting controls how much thermal energy can enter, up to 220 W.\nMaximum mass flow and maximum evaporator power are not automatically the best solution.')
        tk.Label(note,text=reminder,font=(FONT,14,'bold'),fg=INK,bg='#fff8cf',justify='left',anchor='w').pack(fill='x',pady=(7,0))
        ttk.Button(card,text='Back to challenge',command=win.destroy).pack(pady=18)
        win.protocol('WM_DELETE_WINDOW',lambda:(win.destroy(),setattr(self,'charcuterie_hints_window',None)))

    def start_onboarding(self):
        """Always enter a fresh first-level onboarding session."""
        self.onboarding=OnboardingSession()
        self.onboarding_flow.set(self.onboarding.mass_flow)
        self.onboarding_flow_text.set(f'{self.onboarding.mass_flow:.4f} kg/s')
        if self.calculator_window and self.calculator_window.winfo_exists():self.calculator_window.destroy()
        if self.hints_window and self.hints_window.winfo_exists():self.hints_window.destroy()
        self.calculator_window=None
        self.hints_window=None
        self.show_screen('onboarding_brief')
        # Prevent one held keyboard press from activating New Game and then
        # immediately skipping the scenario screen when focus moves.
        self.onboarding_brief_next.configure(state='disabled')
        self.root.after(250,self.enable_onboarding_brief_next)

    def enable_onboarding_brief_next(self):
        if self.screen=='onboarding_brief':self.onboarding_brief_next.configure(state='normal')

    def show_onboarding_demo(self,mood):
        self.onboarding_demo_started=time.monotonic()
        self.show_screen('onboarding_success_demo' if mood=='success' else 'onboarding_failure_demo')
        self.draw_onboarding_demo(mood)

    def acknowledge_onboarding(self):
        self.onboarding.acknowledge_scenario();self.onboarding_instruction.pack_forget()
        self.show_screen('onboarding')
        # Draw the gauge only after its frame has its final width so touching
        # the mass-flow slider cannot appear to reposition the temperature bar.
        self.root.update_idletasks();self.render_onboarding_state()

    def change_onboarding_flow(self,value):
        if not hasattr(self,'onboarding') or self.onboarding.phase!='planning' or self.onboarding.prompt_step<2:return
        try:self.onboarding.set_mass_flow(float(value))
        except ValueError:return
        self.onboarding_flow_text.set(f'{self.onboarding.mass_flow:.4f} kg/s')
        self.render_onboarding_state()

    def nudge_onboarding_flow(self,amount):
        if not hasattr(self,'onboarding') or self.onboarding.phase!='planning':return 'break'
        value=max(self.onboarding.MIN_MASS_FLOW,min(self.onboarding.MAX_MASS_FLOW,self.onboarding.mass_flow+amount))
        self.onboarding_flow.set(value);self.onboarding.set_mass_flow(value)
        self.onboarding_flow_text.set(f'{self.onboarding.mass_flow:.4f} kg/s');self.render_onboarding_state()
        return 'break'

    def run_onboarding(self):
        if self.onboarding.prompt_step<3:return
        self.reset_decision_speed()
        if self.calculator_window and self.calculator_window.winfo_exists():self.calculator_window.destroy();self.calculator_window=None
        if self.onboarding.start():self.render_onboarding_state()

    def retry_onboarding(self):
        if self.onboarding.retry():self.render_onboarding_state()

    def return_to_title(self):
        for window_name in ('calculator_window','hints_window','charcuterie_calculator_window','charcuterie_hints_window',
                            'charcuterie_device_window','charcuterie_detail_window','component_hints_window','component_graph_info_window'):
            window=getattr(self,window_name,None)
            if window and window.winfo_exists():window.destroy()
            setattr(self,window_name,None)
        self.show_screen('title')

    def append_calculator(self,value):
        self.calculator_text.set(self.calculator_text.get()+value);self.calculator_status.set('')

    def clear_calculator(self):
        self.calculator_text.set('');self.calculator_status.set('Use the round-number clues.')

    def evaluate_calculator(self):
        try:
            value=calculate(self.calculator_text.get())
            self.calculator_text.set(f'{value:.8g}');self.calculator_status.set('')
        except ValueError as error:self.calculator_status.set(str(error))

    def open_onboarding_calculator(self):
        if self.calculator_window and self.calculator_window.winfo_exists():self.calculator_window.lift();return
        win=tk.Toplevel(self.root);self.calculator_window=win;win.title('Calculator');win.geometry('360x430');win.configure(bg=CREAM);win.transient(self.root)
        calculator=ttk.Frame(win,padding=18);calculator.pack(fill='both',expand=True)
        ttk.Label(calculator,text='CALCULATOR',font=(FONT,16,'bold'),anchor='center').grid(row=0,column=0,columnspan=5,sticky='ew',pady=(0,10))
        self.calculator_text=tk.StringVar(value='')
        self.calculator_entry=ttk.Entry(calculator,textvariable=self.calculator_text,font=(FONT,15),justify='right',width=22)
        self.calculator_entry.grid(row=1,column=0,columnspan=5,sticky='ew',pady=(0,9),ipady=5);self.calculator_entry.bind('<Return>',lambda e:self.evaluate_calculator())
        self.calculator_status=tk.StringVar(value='Use the round-number clues.')
        ttk.Label(calculator,textvariable=self.calculator_status,foreground=MUTED,wraplength=300,anchor='center',justify='center').grid(row=2,column=0,columnspan=5,sticky='ew',pady=(0,8))
        keys=(('7','8','9','÷','C'),('4','5','6','×','('),('1','2','3','−',')'),('0','.','000','+','='))
        for row,values in enumerate(keys,start=3):
            for column,label in enumerate(values):
                command=(self.clear_calculator if label=='C' else self.evaluate_calculator if label=='=' else lambda value=label:self.append_calculator(value))
                ttk.Button(calculator,text=label,width=4,command=command).grid(row=row,column=column,padx=3,pady=3,sticky='nsew',ipady=6)
        for column in range(5):calculator.columnconfigure(column,weight=1)
        win.protocol('WM_DELETE_WINDOW',lambda:(win.destroy(),setattr(self,'calculator_window',None)))
        self.calculator_entry.focus_set()

    def open_onboarding_hints(self):
        if not getattr(self.onboarding,'failed_once',False):return
        if self.hints_window and self.hints_window.winfo_exists():self.hints_window.lift();return
        win=tk.Toplevel(self.root);self.hints_window=win;win.title('Hints');win.geometry('620x420');win.configure(bg=CREAM);win.transient(self.root)
        card=ttk.Frame(win,padding=24);card.pack(fill='both',expand=True)
        ttk.Label(card,text='HINTS',font=(FONT,20,'bold'),anchor='center').pack(fill='x')
        ttk.Label(card,text=self.onboarding.result_guidance,font=(FONT,14,'bold'),wraplength=540,
                  justify='center',anchor='center').pack(fill='x',pady=(18,22))
        remember=tk.Frame(card,bg='#d2a825',padx=3,pady=3)
        remember.pack(fill='x')
        inside=tk.Frame(remember,bg='#fff8cf',padx=22,pady=15);inside.pack(fill='both',expand=True)
        tk.Label(inside,text='REMEMBER:',font=(FONT,12,'bold'),fg='#8a6816',bg='#fff8cf',anchor='w').pack(fill='x')
        tk.Label(inside,text='Δh = h₂ − h₁',font=(FONT,16,'bold'),fg=INK,bg='#fff8cf',anchor='w').pack(fill='x',pady=(12,6))
        tk.Label(inside,text='Q̇ = ṁ Δh',font=(FONT,16,'bold'),fg=INK,bg='#fff8cf',anchor='w').pack(fill='x',pady=(6,0))
        ttk.Button(card,text='Back to the refrigerator',style='Accent.TButton',command=win.destroy).pack(pady=(22,0),ipadx=18,ipady=7)
        win.protocol('WM_DELETE_WINDOW',lambda:(win.destroy(),setattr(self,'hints_window',None)))

    def render_onboarding_state(self):
        session=self.onboarding
        if session.phase=='planning':
            if not self.onboarding_temperature_row.winfo_manager():self.onboarding_temperature_row.pack(fill='x',pady=(0,12),before=self.onboarding_gauge)
            if not self.onboarding_play.winfo_manager():self.onboarding_play.pack(fill='both',expand=True,after=self.onboarding_gauge)
            if not self.onboarding_actions.winfo_manager():self.onboarding_actions.pack(fill='x',pady=(12,0))
            self.onboarding_flow_panel.grid()
            self.onboarding_cycle.configure(height=520);self.onboarding_story.pack_forget()
            self.onboarding_instruction.pack_forget();self.onboarding_begin.pack_forget()
            self.onboarding_temperature.set(f'Starting water temperature: {session.INITIAL_TEMPERATURE_F:.1f}°F')
            self.onboarding_slider.configure(state='normal' if session.prompt_step>=2 else 'disabled')
            self.onboarding_run_button.configure(state='normal' if session.prompt_step>=3 else 'disabled')
            if not self.onboarding_run_button.winfo_manager():self.onboarding_run_button.pack(anchor='center',ipadx=58,ipady=15)
            if session.failed_once:self.onboarding_hints_button.grid()
            else:self.onboarding_hints_button.grid_remove()
            self.onboarding_clock.pack_forget();self.onboarding_result.pack_forget();self.onboarding_retry_button.pack_forget();self.onboarding_restart_button.pack_forget();self.onboarding_continue_button.pack_forget()
        elif session.phase=='running':
            self.onboarding_instruction.pack_forget();self.onboarding_result.pack_forget();self.onboarding_retry_button.pack_forget();self.onboarding_restart_button.pack_forget();self.onboarding_continue_button.pack_forget()
            self.onboarding_temperature_row.pack_forget();self.onboarding_play.pack_forget();self.onboarding_clock.pack_forget();self.onboarding_actions.pack_forget()
            self.onboarding_story.configure(height=430)
            if not self.onboarding_story.winfo_manager():self.onboarding_story.pack(fill='both',expand=True,after=self.onboarding_gauge,pady=(0,8))
            self.root.update_idletasks()
            self.onboarding_temperature.set(f'Water temperature now: {session.water_temperature_f:.1f}°F')
            self.onboarding_slider.configure(state='disabled');self.onboarding_run_button.pack_forget()
            if session.failed_once:self.onboarding_hints_button.grid()
        else:
            self.onboarding_instruction.pack_forget();self.onboarding_clock.pack_forget();self.onboarding_run_button.pack_forget()
            self.onboarding_temperature_row.pack_forget();self.onboarding_actions.pack_forget()
            self.onboarding_hints_button.grid_remove()
            self.onboarding_play.pack_forget()
            self.onboarding_story.pack_forget();self.onboarding_story.configure(height=290)
            self.onboarding_story.pack(fill='x',after=self.onboarding_gauge,pady=(0,8))
            self.onboarding_slider.configure(state='disabled')
            self.onboarding_temperature.set(f'Final water temperature: {session.water_temperature_f:.1f}°F')
            if session.outcome=='success':
                self.onboarding_result_title.configure(text=session.result_message)
                if not self.onboarding_result_title.winfo_manager():
                    self.onboarding_result_title.pack(fill='x',before=self.onboarding_result_detail)
            else:
                self.onboarding_result_title.pack_forget()
            detail={
                'success':('You changed how quickly the refrigerator cooled the water. Increasing mass flow moves more refrigerant '
                           'through the cycle each second, allowing the refrigerator to remove thermal energy faster.'),
                'too_cold':session.result_guidance,
                'too_warm':session.result_guidance}.get(session.outcome,'')
            self.onboarding_result_detail.configure(
                text=detail,
                font=(FONT,11) if session.outcome=='success' else (FONT,15,'bold'))
            if session.outcome=='success':self.onboarding_remember.pack_forget()
            elif not self.onboarding_remember.winfo_manager():
                self.onboarding_remember.pack(fill='x',pady=(16,0),after=self.onboarding_result_detail)
            if not self.onboarding_result.winfo_manager():self.onboarding_result.pack(fill='x',after=self.onboarding_story,pady=(10,0))
            self.onboarding_actions.pack(fill='x',pady=(12,0))
            if not self.onboarding_retry_button.winfo_manager():
                self.onboarding_retry_button.pack(side='left',padx=(18,8),ipadx=8,ipady=3)
            if session.outcome=='success' and not self.onboarding_continue_button.winfo_manager():
                self.onboarding_continue_button.pack(side='right',padx=8,ipadx=46,ipady=12)

        shown=(session.INITIAL_TEMPERATURE_F if session.phase=='planning' else session.water_temperature_f)
        self.draw_onboarding_gauge(shown)
        if session.phase in ('running','result'):self.draw_onboarding_story()

    def draw_onboarding_gauge(self,temperature):
        cv=self.onboarding_gauge;cv.delete('all');w=max(760,cv.winfo_width());x0,x1=34,w-34;y=42
        def xpos(value):return x0+(x1-x0)*(value-35.)/45.
        cv.create_rectangle(x0,y,xpos(55),y+25,fill='#b8d7ea',outline='')
        cv.create_rectangle(xpos(55),y,xpos(60),y+25,fill='#8bd0b4',outline=TARGET_COLOR,width=3)
        cv.create_rectangle(xpos(60),y,x1,y+25,fill='#ef9994',outline='')
        for value,label in ((35,'TOO COLD'),(55,'55°F'),(60,'60°F'),(80,'TOO HOT')):
            x=xpos(value);cv.create_line(x,y-4,x,y+31,fill=INK,width=2)
            color=TARGET_COLOR if value in (55,60) else (HOT_COLOR if value==80 else MUTED)
            cv.create_text(x,y+43,text=label,fill=color,font=(FONT,9,'bold'))
        x=max(x0,min(x1,xpos(temperature)))
        cv.create_polygon(x-10,y-12,x+10,y-12,x,y-1,fill=INK,outline='')
        cv.create_text(x,y-20,text=f'{temperature:.1f}°F',fill=INK,font=(FONT,12,'bold'))

    @staticmethod
    def refrigerant_state_color(fraction):
        """State palette around the clockwise teaching loop."""
        fraction=fraction%1.
        if fraction<.25:return SUPERHEATED_COLOR
        if fraction<.50:return LIQUID_COLOR
        if fraction<.75:return MIXTURE_COLOR
        return VAPOR_COLOR

    @staticmethod
    def onboarding_loop_point(fraction,x0,y0,x1,y1):
        fraction=fraction%1.;width=x1-x0;height=y1-y0;distance=fraction*(2*width+2*height)
        if distance<width:return x0+distance,y0
        distance-=width
        if distance<height:return x1,y0+distance
        distance-=height
        if distance<width:return x1-distance,y1
        return x0,y1-(distance-width)

    def draw_onboarding_cycle(self):
        if not hasattr(self,'onboarding'):return
        cv=self.onboarding_cycle;cv.delete('all');w=max(650,cv.winfo_width());h=max(330,cv.winfo_height())
        # One unlabelled closed loop: the first level teaches flow, not devices.
        x0,y0,x1,y1=55,58,w-355,h-48
        cv.create_line(x0,y0,x1,y0,x1,y1,x0,y1,x0,y0,fill='#398f7d',width=13,joinstyle='round')
        title_x=(x0+x1)/2
        cv.create_rectangle(title_x-142,y0-43,title_x+142,y0-10,fill='#fff8cf',outline='#d2a825',width=3)
        cv.create_text(title_x,y0-27,text='REFRIGERANT CIRCULATES',fill=INK,font=(FONT,11,'bold'))
        fraction=(self.onboarding.mass_flow-OnboardingSession.MIN_MASS_FLOW)/(OnboardingSession.MAX_MASS_FLOW-OnboardingSession.MIN_MASS_FLOW)
        count=5+round(18*fraction)
        for index in range(count):
            phase=(self.clock*.055+index/count)%1;x,y=self.onboarding_loop_point(phase,x0,y0,x1,y1)
            cv.create_oval(x-6,y-6,x+6,y+6,fill=self.refrigerant_state_color(phase),outline='#28444f',width=1)
        if self.onboarding.phase=='planning':
            clue_x=(x0+x1)/2;top=y0+42
            cv.create_text(clue_x,top,text='FIRST LAW • STEADY-STATE STEADY-FLOW',fill=INK,font=(FONT,11,'bold'))
            if not hasattr(self,'onboarding_equation_font'):
                self.onboarding_equation_font=tkfont.Font(family=FONT,size=17,weight='bold')
            equation_parts=(
                ('Q̇ − ',INK,False),('Ẇ','#6f777a',True),(' = ',INK,False),('ṁ',MASS_FLOW_COLOR,False),('[',INK,False),
                ('(h₂ − h₁)',INK,False),(' + ',INK,False),('Δ(V²/2)','#6f777a',True),
                (' + ',INK,False),('gΔz','#6f777a',True),(']',INK,False))
            total_width=sum(self.onboarding_equation_font.measure(text) for text,_,_ in equation_parts);equation_x=clue_x-total_width/2
            for text,color,strike in equation_parts:
                part_width=self.onboarding_equation_font.measure(text)
                cv.create_text(equation_x,top+34,text=text,fill=color,font=self.onboarding_equation_font,anchor='w')
                if strike:
                    cv.create_line(equation_x-2,top+44,equation_x+part_width+2,top+24,fill=HOT_COLOR,width=3)
                equation_x+=part_width
            constants=(
                ('Refrigerant inlet enthalpy, h₁','240,000 J/kg'),
                ('Refrigerant outlet enthalpy, h₂','400,000 J/kg'),
                ('Water mass, m','40 kg'),
                ('Water specific heat, cₚ','4,200 J/(kg·K)'),
                ('Starting water temperature','75°F'))
            definition_x,value_x=clue_x-255,clue_x+255
            for row,(definition,value) in enumerate(constants):
                y=top+82+row*31
                cv.create_text(definition_x,y,text=definition,fill=INK,font=(FONT,12),anchor='w')
                cv.create_text(value_x,y,text=value,fill=INK,font=(FONT,12,'bold'),anchor='e')
            assumption_top=top+224
            cv.create_rectangle(clue_x-270,assumption_top,clue_x+270,assumption_top+112,
                                fill='#fff8cf',outline='#d2a825',width=2)
            cv.create_text(clue_x-250,assumption_top+15,text='ASSUMPTIONS',fill='#9b7415',
                           font=(FONT,9,'bold'),anchor='w')
            if not hasattr(self,'onboarding_assumption_font'):
                self.onboarding_assumption_font=tkfont.Font(family=FONT,size=11,weight='bold')
            assumption_rows=(
                ('Ẇ','no shaft work'),
                ('Δ(V²/2)','negligible velocity'),
                ('gΔz','negligible change in height'))
            term_x,text_x=clue_x-210,clue_x-105
            for row,(term,description) in enumerate(assumption_rows):
                row_y=assumption_top+38+row*29
                term_width=self.onboarding_assumption_font.measure(term)
                cv.create_text(term_x,row_y,text=term,fill='#6f777a',font=self.onboarding_assumption_font,anchor='w')
                cv.create_line(term_x-2,row_y+8,term_x+term_width+2,row_y-8,fill=HOT_COLOR,width=3)
                cv.create_text(text_x,row_y,text=description,fill=INK,font=(FONT,11,'bold'),anchor='w')
            deadline_y=assumption_top+141
            cv.create_rectangle(clue_x-270,deadline_y-23,clue_x+270,deadline_y+23,
                                fill='#e8f6ef',outline=TARGET_COLOR,width=3)
            cv.create_text(clue_x,deadline_y,
                           text='You must cool the water to the desired temperature in two hours.',
                           fill=TARGET_COLOR,font=(FONT,11,'bold'))

        # A visibly enclosed refrigerator, with the bottle pallet inside it.
        fx,fy,fw,fh=w-310,40,265,h-68
        cv.create_text(fx+fw/2,fy-15,text='REFRIGERATOR',fill=INK,font=(FONT,12,'bold'))
        cv.create_rectangle(fx,fy,fx+fw,fy+fh,fill='#bdd9d2',outline='#55746b',width=4)
        cv.create_rectangle(fx+17,fy+18,fx+fw-17,fy+fh-18,fill='#eaf7f4',outline='#8db5aa',width=3)
        cv.create_rectangle(fx+fw-35,fy+35,fx+fw-26,fy+92,fill='#55746b',outline='')
        cv.create_text(fx+fw/2,fy+48,text='WATER BOTTLES INSIDE',fill=INK,font=(FONT,10,'bold'))
        cv.create_window(fx+fw/2,fy+91,window=self.onboarding_state_guide_button)
        shelf_y=fy+fh-58;cv.create_line(fx+30,shelf_y,fx+fw-30,shelf_y,fill='#8db5aa',width=6)
        for row in range(2):
            for column in range(4):
                bx=fx+55+column*43;by=shelf_y-76+row*43
                cv.create_rectangle(bx-12,by-18,bx+12,by+18,fill='#9ed4ea',outline='#4e859d',width=2)
                cv.create_rectangle(bx-5,by-25,bx+5,by-18,fill='#d8eef7',outline='#4e859d')
        cv.create_rectangle(fx+38,shelf_y+9,fx+fw-38,shelf_y+22,fill='#a97845',outline='#73502f')
        # Start at a bottle, cross the refrigerator wall, and land on a
        # representative refrigerant particle at the loop boundary.
        arrow_y=shelf_y-76;start_x=fx+55;end_x=x1+6
        label_x=fx+fw/2
        cv.create_rectangle(label_x-118,arrow_y-55,label_x+118,arrow_y-30,fill='#eaf7f4',outline='')
        cv.create_text(label_x,arrow_y-42,text='THERMAL ENERGY LEAVES THE WATER',fill='#a44046',font=(FONT,9,'bold'))
        cv.create_line(start_x-15,arrow_y,end_x+10,arrow_y,fill='#d65c62',width=5,arrow='last')
        cv.create_oval(start_x-18,arrow_y-22,start_x+18,arrow_y+22,outline='#d65c62',width=3)
        cv.create_oval(end_x-8,arrow_y-8,end_x+8,arrow_y+8,fill='#f2cf67',outline='#a44046',width=2)

    @staticmethod
    def draw_elapsed_clock(cv,cx,cy,r,progress,total_hours):
        """Draw one consistently styled, fully ticked clock for every story."""
        progress=max(0.,min(1.,progress))
        cv.create_oval(cx-r,cy-r,cx+r,cy+r,fill='#fffdf5',outline=INK,width=3)
        for mark in range(12):
            angle=math.radians(mark*30-90)
            tick_outer=max(4,r*.10);tick_inner=max(9,r*.22)
            cv.create_line(cx+(r-tick_inner)*math.cos(angle),cy+(r-tick_inner)*math.sin(angle),
                           cx+(r-tick_outer)*math.cos(angle),cy+(r-tick_outer)*math.sin(angle),fill=INK,width=2)
        elapsed_hours=total_hours*progress
        minute_angle=math.radians((elapsed_hours%1)*360-90)
        hour_angle=math.radians(elapsed_hours*30-90)
        cv.create_line(cx,cy,cx+(r*.78)*math.cos(minute_angle),cy+(r*.78)*math.sin(minute_angle),fill=INK,width=3)
        cv.create_line(cx,cy,cx+(r*.58)*math.cos(hour_angle),cy+(r*.58)*math.sin(hour_angle),fill=HOT_COLOR,width=5)
        cv.create_oval(cx-3,cy-3,cx+3,cy+3,fill=INK,outline='')
        cv.create_text(cx,cy+r+17,text=f'{elapsed_hours:.1f} / {total_hours:.1f} HOURS',fill=INK,font=(FONT,9,'bold'))

    @staticmethod
    def draw_two_hour_clock(cv,cx,cy,r=24,progress=1.):
        App.draw_elapsed_clock(cv,cx,cy,r,progress,2.)

    def draw_onboarding_demo(self,mood):
        """Loop a short consequence animation on the two story cards."""
        cv=(self.onboarding_success_canvas if mood=='success' else self.onboarding_failure_canvas)
        cv.delete('all');w=max(760,cv.winfo_width());h=max(220,cv.winfo_height())
        elapsed=time.monotonic()-getattr(self,'onboarding_demo_started',time.monotonic())
        progress=min(1.,(elapsed%5.0)/3.4)
        ground=h-34;bus_x=95;room_x=w-125

        cv.create_line(24,ground,w-24,ground,fill='#c9b99a',width=3)
        cv.create_rectangle(bus_x-58,ground-78,bus_x+85,ground-14,fill='#8fc9df',outline=INK,width=2)
        cv.create_rectangle(bus_x-45,ground-66,bus_x+25,ground-38,fill='#e8f5fa',outline='')
        cv.create_rectangle(bus_x+40,ground-66,bus_x+72,ground-14,fill='#f6ead4',outline=INK)
        cv.create_text(bus_x+8,ground-91,text='TOUR BUS',fill=INK,font=(FONT,9,'bold'))
        for wheel_x in (bus_x-32,bus_x+58):cv.create_oval(wheel_x-10,ground-24,wheel_x+10,ground-4,fill=INK,outline='')

        room_outline=TARGET_COLOR if mood=='success' else HOT_COLOR
        self.draw_room_fridge_load(cv,room_x,ground-6,'water bottles',room_outline,1.)
        badge='57°F  PERFECT' if mood=='success' else '67°F  TOO HOT'
        cv.create_text(room_x,ground-158,text=badge,fill=room_outline,font=(FONT,12,'bold'))
        self.draw_two_hour_clock(cv,w/2,92,40,progress)

        travel=max(0.,min(1.,(progress-.08)/.68));star_x=185+(room_x-225)*travel;star_y=ground-47
        cv.create_oval(star_x-22,star_y-25,star_x+22,star_y+19,fill='#f2cf67',outline='#8b6822',width=2)
        cv.create_polygon(star_x-21,star_y-15,star_x-10,star_y-32,star_x,star_y-19,star_x+12,star_y-34,star_x+21,star_y-13,fill='#d7a92f',outline='#9c741c')
        cv.create_oval(star_x-10,star_y-8,star_x-6,star_y-4,fill=INK,outline='');cv.create_oval(star_x+6,star_y-8,star_x+10,star_y-4,fill=INK,outline='')
        arrived=progress>.78
        if arrived and mood=='success':
            cv.create_arc(star_x-11,star_y-7,star_x+11,star_y+10,start=200,extent=140,style='arc',outline=INK,width=3)
            cv.create_text(w/2,24,text='Taylor is happy — the show is a hit!',fill=TARGET_COLOR,font=(FONT,15,'bold'))
        elif arrived:
            cv.create_arc(star_x-11,star_y+2,star_x+11,star_y+16,start=20,extent=140,style='arc',outline=INK,width=3)
            cv.create_text(star_x+34,star_y-8,text='☹',fill=HOT_COLOR,font=(FONT,19,'bold'))
            cv.create_text(w/2,24,text='Taylor is sad — your company gets blasted online!',fill=HOT_COLOR,font=(FONT,15,'bold'))
            phone_x=room_x+62;cv.create_rectangle(phone_x-15,ground-101,phone_x+15,ground-61,fill='#fff',outline=HOT_COLOR,width=2)
            cv.create_text(phone_x,ground-81,text='!',fill=HOT_COLOR,font=(FONT,15,'bold'))
        else:
            cv.create_arc(star_x-9,star_y-5,star_x+9,star_y+8,start=200,extent=140,style='arc',outline=INK,width=2)
            cv.create_text(w/2,24,text='Taylor heads to the green room…',fill=INK,font=(FONT,14,'bold'))
        cv.create_line(star_x,star_y+19,star_x,ground-4,fill='#8b5cc7',width=9)

    def draw_onboarding_story(self):
        """Narrate Taylor's trip using the full post-test canvas."""
        cv=self.onboarding_story;cv.delete('all');w=max(760,cv.winfo_width());h=max(250,cv.winfo_height());scale=max(1.,min(1.9,h/300.))
        progress=(self.onboarding.elapsed_seconds/self.onboarding.DURATION_SECONDS
                  if self.onboarding.phase=='running' else 1.)
        if self.onboarding.phase=='result':
            mood=self.onboarding.outcome
            narration={'success':'Right on target—Taylor is happy!',
                       'too_cold':'Brrr! The water is too cold, and Taylor is sad.',
                       'too_warm':'The water is too hot, and Taylor is angry.'}[mood]
        elif progress<.25:
            mood=None;narration='The tour bus pulls in. Taylor steps off…'
        elif progress<.72:
            mood=None;narration='Taylor walks toward the green room while the water cools…'
        else:
            mood=None;narration='Taylor reaches the green room. Time to check the water…'
        cv.create_text(w/2,28,text=narration,fill=INK,font=(FONT,max(14,int(14*scale)),'bold'))
        if self.onboarding.phase=='running':cv.create_window(w-24,26,window=self.onboarding_speed_button,anchor='ne')
        if self.onboarding.phase=='result':
            # The result card needs only the final time and outcome. End the
            # storyboard shortly below the clock instead of clipping partial
            # bus and green-room drawings behind the explanation panel.
            self.draw_two_hour_clock(cv,w/2,132,58,1.)
            return
        # Keep elapsed time visible throughout every deterministic test
        # sequence, not only after the outcome is known.
        self.draw_two_hour_clock(cv,w/2,105*scale,38*scale,progress)
        # Tour bus
        bus_x=95*scale;ground=h-26*scale
        cv.create_rectangle(bus_x-58*scale,ground-78*scale,bus_x+85*scale,ground-14*scale,fill='#8fc9df',outline=INK,width=3)
        cv.create_rectangle(bus_x-45*scale,ground-66*scale,bus_x+25*scale,ground-38*scale,fill='#e8f5fa',outline='')
        cv.create_rectangle(bus_x+40*scale,ground-66*scale,bus_x+72*scale,ground-14*scale,fill='#f6ead4',outline=INK,width=2)
        cv.create_text(bus_x+8*scale,ground-91*scale,text='TOUR BUS',fill=INK,font=(FONT,max(9,int(9*scale)),'bold'))
        for wheel_x in (bus_x-32*scale,bus_x+58*scale):cv.create_oval(wheel_x-10*scale,ground-24*scale,wheel_x+10*scale,ground-4*scale,fill=INK,outline='')
        # Green room and water
        room_x=w-125*scale
        self.draw_room_fridge_load(cv,room_x,ground-6*scale,'water bottles','#679887',scale)
        # The star leaves the bus and crosses the scene at a constant story pace.
        travel=max(0.,min(1.,(progress-.10)/.72));star_x=185*scale+(room_x-225*scale)*travel;star_y=ground-47*scale
        cv.create_oval(star_x-22*scale,star_y-25*scale,star_x+22*scale,star_y+19*scale,fill='#f2cf67',outline='#8b6822',width=3)
        cv.create_polygon(star_x-21*scale,star_y-15*scale,star_x-10*scale,star_y-32*scale,star_x,star_y-19*scale,star_x+12*scale,star_y-34*scale,star_x+21*scale,star_y-13*scale,fill='#d7a92f',outline='#9c741c')
        cv.create_oval(star_x-10*scale,star_y-8*scale,star_x-6*scale,star_y-4*scale,fill=INK,outline='');cv.create_oval(star_x+6*scale,star_y-8*scale,star_x+10*scale,star_y-4*scale,fill=INK,outline='')
        if mood=='success':
            cv.create_arc(star_x-11*scale,star_y-7*scale,star_x+11*scale,star_y+10*scale,start=200,extent=140,style='arc',outline=INK,width=3)
        elif mood=='too_cold':
            cv.create_arc(star_x-11*scale,star_y+2*scale,star_x+11*scale,star_y+16*scale,start=20,extent=140,style='arc',outline=INK,width=3)
            cv.create_text(star_x+34*scale,star_y-8*scale,text='❄',fill='#4e9fc4',font=(FONT,max(17,int(17*scale)),'bold'))
        elif mood=='too_warm':
            cv.create_line(star_x-12*scale,star_y-11*scale,star_x-4*scale,star_y-7*scale,fill=INK,width=3);cv.create_line(star_x+4*scale,star_y-7*scale,star_x+12*scale,star_y-11*scale,fill=INK,width=3)
            cv.create_line(star_x-9*scale,star_y+9*scale,star_x+9*scale,star_y+9*scale,fill=INK,width=4)
            cv.create_text(star_x+34*scale,star_y-6*scale,text='!',fill=RED,font=(FONT,max(19,int(19*scale)),'bold'))
        else:
            cv.create_arc(star_x-10*scale,star_y-5*scale,star_x+10*scale,star_y+9*scale,start=200,extent=140,style='arc',outline=INK,width=3)
        cv.create_line(star_x,star_y+19*scale,star_x,ground-4*scale,fill='#8b5cc7',width=max(9,int(9*scale)))
        cv.create_line(18,ground,w-18,ground,fill='#c9b99a',width=3)

    def draw_onboarding_clock(self):
        cv=self.onboarding_clock;cv.delete('all');w=max(760,cv.winfo_width());cx,cy=w/2,92;r=70
        cv.create_oval(cx-r,cy-r,cx+r,cy+r,fill='#fffdf5',outline=INK,width=4)
        for minute in range(60):
            angle=math.radians(minute*6-90);outer=r-5;inner=r-(14 if minute%5==0 else 8)
            cv.create_line(cx+inner*math.cos(angle),cy+inner*math.sin(angle),cx+outer*math.cos(angle),cy+outer*math.sin(angle),fill=INK,width=2 if minute%5==0 else 1)
        elapsed=self.onboarding.elapsed_seconds;minute_fraction=(elapsed%3600)/3600.;angle=math.radians(minute_fraction*360-90)
        cv.create_line(cx,cy,cx+(r-12)*math.cos(angle),cy+(r-12)*math.sin(angle),fill=INK,width=4,arrow='last')
        hour_angle=math.radians((elapsed/3600.)*30-90)
        cv.create_line(cx,cy,cx+(r-27)*math.cos(hour_angle),cy+(r-27)*math.sin(hour_angle),fill=RED,width=7,arrow='last')
        cv.create_oval(cx-6,cy-6,cx+6,cy+6,fill=INK,outline='')
        minutes=round(elapsed/60);cv.create_text(cx,cy+r+20,text=f'{minutes//60}:{minutes%60:02d}  /  2:00',fill=INK,font=(FONT,14,'bold'))

    def build_level_select(self):
        page=self.pages['levels'];ttk.Label(page,text='Where will your fridge live?',font=(FONT,28,'bold'),anchor='center').pack(fill='x',pady=(65,12))
        ttk.Label(page,text='Start with one clear control, then learn to balance cooling and power.',anchor='center',foreground=MUTED).pack(fill='x')
        row=ttk.Frame(page);row.pack(expand=True)
        for kind,title,body in (('level1','Level 1 • Mass flow','See the whole cycle. Use one slider to deliver enough cooling energy in one hour.'),('level2','Level 2 • Cooling vs. power','Tune the cycle components to meet a cooling target without exceeding the power limit.')):
            card=ttk.Frame(row,padding=30,relief='solid',borderwidth=1);card.pack(side='left',padx=18)
            ttk.Label(card,text=title,font=(FONT,18,'bold')).pack(anchor='w')
            ttk.Label(card,text=body,wraplength=310,foreground=MUTED).pack(anchor='w',pady=20)
            ttk.Button(card,text='Play '+title.split(' • ')[0],style='Accent.TButton',command=lambda k=kind:self.begin_level(k)).pack(fill='x')
        ttk.Button(page,text='← Back to Title',command=lambda:self.show_screen('title')).pack(pady=30)

    def build_information(self):
        content={
          'how':('How to Play',
              'TWO PHASES\nEvery round has a planning phase and a one-hour running phase. Time is frozen while you plan. Press Start cooling round to lock the design and run one fictional hour. The large clock shows the hour passing.\n\n'
              'LEVEL 1 — MASS FLOW\nSee the entire refrigeration loop with no graphs. Use one slider: refrigerant mass flow. The cooling meter immediately shows available cooling energy versus the target. More refrigerant per second carries more cooling through the cycle.\n\n'
              'LEVEL 2 — COOLING AND POWER\nThe food load is larger and the compressor has a power limit. Raising mass flow can meet the cooling target but exceed the power ceiling. Open the component controls and improve the cycle so both requirements pass.\n\n'
              'LOOK INSIDE\nDouble-click a device for its classroom-style control volume. Level 1 keeps these views read-only; component settings unlock in Level 2.\n\n'
              'FOLLOW YOUR PARCEL\nThe gold R-134a character and colored particles move through the full loop during planning and running. Their timing is illustrative. Food time advances only during the one-hour run.\n\n'
              'RETRY\nReview the result, revise the plan, and retry for free.'),
          'proof':('Proof • First-Law Verification',None),
          'ai':('Acknowledgements on AI',None)}
        for name,(title,body) in content.items():
            page=self.pages[name]
            if name=='proof':
                header=ttk.Frame(page,padding=(22,14));header.pack(fill='x')
                ttk.Button(header,text='←  Return to Title',command=lambda:self.show_screen('title')).pack(side='left')
                ttk.Label(header,text=title,font=(FONT,25,'bold'),anchor='center').pack(side='left',expand=True,padx=(0,145))
            else:ttk.Label(page,text=title,font=(FONT,28,'bold'),padding=25).pack(anchor='w')
            text=tk.Text(page,wrap='word',bg=CREAM,fg=INK,font=(FONT,12),relief='flat',padx=35,pady=15,height=20)
            scroll=ttk.Scrollbar(page,orient='vertical',command=text.yview);scroll.pack(side='right',fill='y');text.configure(yscrollcommand=scroll.set)
            text.pack(fill='both',expand=True,padx=20)
            if name=='ai':self.insert_ai_acknowledgements(text)
            elif name=='proof':self.insert_first_law_proof(text)
            else:text.insert('1.0',body)
            text.configure(state='disabled')
            if name!='proof':ttk.Button(page,text='← Back to Title',command=lambda:self.show_screen('title')).pack(pady=20)

    def insert_first_law_proof(self,text):
        """Insert the numerical, level-by-level verification behind gameplay."""
        text.tag_configure('intro',font=(FONT,12),spacing3=10)
        text.tag_configure('section',font=(FONT,18,'bold'),foreground='#5e388f',spacing1=24,spacing3=8)
        text.tag_configure('unlock',font=(FONT,10,'bold'),foreground=MASS_FLOW_COLOR,spacing1=4,spacing3=5)
        text.tag_configure('subhead',font=(FONT,12,'bold'),foreground=INK,spacing1=10,spacing3=4)
        text.tag_configure('equation',font=('Menlo',11,'bold'),foreground=INK,background='#fff8cf',lmargin1=25,lmargin2=25,rmargin=25,spacing1=7,spacing3=7)
        equation_terms=(('eq_heat',TARGET_COLOR),('eq_work','#8b5cc7'),('eq_mass',MASS_FLOW_COLOR),
                        ('eq_enthalpy',INK),('eq_kinetic','#4e859d'),('eq_potential','#2c8b78'))
        for tag,color in equation_terms:text.tag_configure(tag,font=('Menlo',13,'bold'),foreground=color)
        for tag,color in equation_terms:text.tag_configure('sub_'+tag[3:],font=('Menlo',8,'bold'),foreground=color,offset=-5)
        text.tag_configure('calculation',font=('Menlo',10),foreground=INK,background='#f1f7f4',lmargin1=25,lmargin2=25,rmargin=25,spacing1=6,spacing3=6)
        text.tag_configure('result',font=(FONT,12,'bold'),foreground=TARGET_COLOR,lmargin1=25,lmargin2=25,spacing1=5,spacing3=8)
        text.tag_configure('note',font=(FONT,10,'italic'),foreground=MUTED,lmargin1=25,lmargin2=25,spacing1=5,spacing3=7)
        text.tag_configure('rule',foreground=LINE,justify='center',spacing1=15,spacing3=5)
        def add(title,tag=None):text.insert('end',title,tag)
        def equation(parts):
            """Insert a highlighted equation with optional true lowered subscripts."""
            for value,tag in parts:
                tags=('equation',) if not tag else ('equation',tag)
                text.insert('end',value,tags)
            text.insert('end','\n','equation')
        def section(number,title,unlock):
            add('\n'+'─'*96+'\n','rule');add(f'{number}. {title}\n','section');add(f'GAMEFLOW UNLOCK: {unlock}\n','unlock')
        add('WHAT “PROOF” MEANS HERE\n','section')
        add('This page verifies that every adjustable game parameter appears in the steady-state, steady-flow first law, has consistent units, and produces the numerical temperature shown by the game. The game uses a deliberately simple capacity model so each device can be learned one at a time.\n','intro')
        add('Full control-volume first law\n','subhead')
        equation((('Q̇','eq_heat'),(' − ',None),('Ẇ','eq_work'),(' = ',None),('ṁ','eq_mass'),('[ ',None),
                  ('(h₂ − h₁)','eq_enthalpy'),(' + ',None),('(V₂² − V₁²)/2','eq_kinetic'),(' + ',None),
                  ('g(z₂ − z₁)','eq_potential'),(' ]',None)))
        add('Q̇ is heat into the refrigerant control volume. Ẇ is work out; compressor work input is therefore negative Ẇ. Each bracketed term has units J/kg, so multiplying by kg/s gives J/s = W.\n','intro')
        add('The game then applies the cooling energy to the refrigerated load:\n','subhead')
        equation((('Qremoved = ',None),('Q̇effective','eq_heat'),(' t     and     Tfinal = Tinitial − [Qremoved / Cload](9/5)',None)))
        add('Gameplay logic\n','subhead')
        add('1. Mass flow sets the refrigerant transport limit, ṁΔh.\n2. The evaporator setting provides a heat-absorption limit.\n3. Compressor work provides a compressor/COP limit.\n4. Condenser elevation exposes gΔz and provides the qualitative condenser-capacity limit.\n5. Valve area changes velocity and the Δ(V²/2) term, while metering the final cycle capacity.\n6. The smallest active capacity is the bottleneck, so the player must balance all unlocked controls.\n','intro')

        section(1,'MASS FLOW FOUNDATION','Global mass-flow slider')
        add('First law used in this round\n','subhead')
        equation((('Q̇','eq_heat'),(' − 0 = ',None),('ṁ','eq_mass'),('[',None),('Δh','eq_enthalpy'),
                  (' + 0 + 0]     →     ',None),('Q̇','eq_heat'),(' = ',None),('ṁ','eq_mass'),
                  ('(h₂ − h₁)','eq_enthalpy')))
        add('Assumptions\n','subhead')
        add('• Steady state and one inlet/one outlet.\n• No shaft work is exposed yet: Ẇ = 0.\n• Velocity and elevation changes are negligible: Δ(V²/2) = 0 and gΔz = 0.\n• h₁ = 240,000 J/kg and h₂ = 400,000 J/kg, so Δh = 160,000 J/kg.\n','intro')
        add('Representative successful game setting\n','subhead')
        add('ṁ = 0.00125 kg/s\nQ̇ = (0.00125)(400,000 − 240,000) = 200 W\nQremoved = (200 W)(7,200 s) = 1,440,000 J\nCwater = (40 kg)(4,200 J/kg·K) = 168,000 J/K\nΔT = 1,440,000 / 168,000 = 8.571 K = 15.429°F\nTfinal = 75.0 − 15.429 = 59.6°F\n','calculation')
        add('59.6°F lies inside the 55–60°F target. Increasing ṁ increases Q̇ in direct proportion, which validates the first slider’s behavior.\n','result')

        section(2,'EVAPORATOR','Evaporator heat-absorption setting, Q̇')
        add('First law for the evaporator\n','subhead')
        equation((('Q̇','eq_heat'),('evap','sub_heat'),(' − ',None),('Ẇ','eq_work'),('evap','sub_work'),
                  (' = ',None),('ṁ','eq_mass'),('[',None),('Δh','eq_enthalpy'),('evap','sub_enthalpy'),
                  (' + ',None),('Δ(V²/2)','eq_kinetic'),('evap','sub_kinetic'),(' + ',None),
                  ('gΔz','eq_potential'),('evap','sub_potential'),(']',None)))
        equation((('Q̇','eq_heat'),('evap','sub_heat'),(' − 0 = ',None),('ṁ','eq_mass'),
                  ('[',None),('Δh','eq_enthalpy'),('evap','sub_enthalpy'),(' + 0 + 0]     →     ',None),
                  ('Q̇','eq_heat'),('evap','sub_heat'),(' = ',None),('ṁ','eq_mass'),('Δh','eq_enthalpy'),('evap','sub_enthalpy')))
        add('Assumptions\n','subhead')
        add('• No shaft work crosses the evaporator.\n• Changes in kinetic and potential energy are negligible.\n• The evaporator setting is a physical capacity ceiling: Q̇effective = min(ṁΔhavailable, Q̇setting).\n','intro')
        add('Representative successful game setting\n','subhead')
        add('ṁ = 0.00120 kg/s gives ṁΔhavailable = (0.00120)(160,000) = 192 W\nQ̇setting = 170 W, so Q̇effective = min(192, 170) = 170 W\nThe corresponding actual refrigerant rise is Δhevap = 170 / 0.00120 = 141,667 J/kg\nQremoved = (170)(12,600 s) = 2,142,000 J\nΔT = 2,142,000 / 120,000 = 17.850 K = 32.130°F\nTfinal = 72.0 − 32.130 = 39.9°F\n','calculation')
        add('39.9°F lies inside the 36–41°F target. The adjustable Q̇ setting is exactly the heat-transfer term in the first law.\n','result')

        section(3,'COMPRESSOR','Compressor shaft-work input, Ẇ')
        add('First law for an approximately adiabatic compressor\n','subhead')
        equation((('Q̇','eq_heat'),('comp','sub_heat'),(' − ',None),('Ẇ','eq_work'),('comp','sub_work'),
                  (' = ',None),('ṁ','eq_mass'),('[',None),('Δh','eq_enthalpy'),('comp','sub_enthalpy'),
                  (' + ',None),('Δ(V²/2)','eq_kinetic'),('comp','sub_kinetic'),(' + ',None),
                  ('gΔz','eq_potential'),('comp','sub_potential'),(']',None)))
        equation((('0 − (−',None),('Ẇ','eq_work'),('in, comp','sub_work'),(') = ',None),('ṁ','eq_mass'),
                  ('[',None),('Δh','eq_enthalpy'),('comp','sub_enthalpy'),(' + 0 + 0]     →     ',None),
                  ('Ẇ','eq_work'),('in, comp','sub_work'),(' = ',None),('ṁ','eq_mass'),('Δh','eq_enthalpy'),('comp','sub_enthalpy')))
        add('Assumptions\n','subhead')
        add('• Heat transfer from the compressor shell is negligible: Q̇ ≈ 0.\n• Kinetic- and potential-energy changes are negligible.\n• The game uses COP = 2.0 to map compressor input to its cooling-capacity limit: Q̇limit = COP·Ẇin.\n','intro')
        add('Representative successful game setting\n','subhead')
        add('Ẇin = 47 W and ṁ = 0.00110 kg/s\nΔhcompressor = 47 / 0.00110 = 42,727 J/kg\nQ̇limit = (2.0)(47 W) = 94 W\nQremoved = (94)(7,200 s) = 676,800 J\nΔT = 676,800 / 45,000 = 15.040 K = 27.072°F\nTfinal = 88.0 − 27.072 = 60.9°F\n','calculation')
        add('60.9°F lies inside the 60–62°F target. Work input is required by the first law, and COP supplies the separate equipment-performance link used by the game.\n','result')

        section(4,'CONDENSER','Condenser inlet-to-outlet elevation change, Δz')
        add('First law with the potential-energy term exposed\n','subhead')
        equation((('Q̇','eq_heat'),('cond','sub_heat'),(' − ',None),('Ẇ','eq_work'),('cond','sub_work'),
                  (' = ',None),('ṁ','eq_mass'),('[',None),('Δh','eq_enthalpy'),('cond','sub_enthalpy'),
                  (' + ',None),('Δ(V²/2)','eq_kinetic'),('cond','sub_kinetic'),(' + ',None),
                  ('gΔz','eq_potential'),('cond','sub_potential'),(']',None)))
        equation((('Q̇','eq_heat'),('cond','sub_heat'),(' − 0 = ',None),('ṁ','eq_mass'),
                  ('[',None),('Δh','eq_enthalpy'),('cond','sub_enthalpy'),(' + 0 + ',None),
                  ('gΔz','eq_potential'),('cond','sub_potential'),(']',None)))
        add('Assumptions\n','subhead')
        add('• Steady flow; the condenser has no shaft work.\n• The velocity change is neglected in this round.\n• g = 9.81 m/s² and Δz is adjustable from 0 to 12 m.\n• The game also uses Δz as a qualitative equipment-capacity control: Q̇cond,max = 50 + 70(Δz/12) W.\n','intro')
        add('Representative successful game setting\n','subhead')
        add('Δz = 4.4 m\ngΔz = (9.81)(4.4) = 43.16 J/kg\nṁgΔz = (0.00110)(43.16) = 0.047 W\nQ̇cond,max = 50 + 70(4.4/12) = 75.67 W\nQremoved = (75.67)(7,200 s) = 544,800 J\nΔT = 544,800 / 70,000 = 7.783 K = 14.009°F\nTfinal = 72.0 − 14.009 = 58.0°F\n','calculation')
        add('58.0°F lies inside the 55–60°F target. The direct gΔz contribution is small but physically valid; the larger capacity response is an explicit qualitative equipment abstraction used to make the term playable.\n','result')

        section(5,'EXPANSION VALVE','Valve opening as percent of maximum flow area')
        add('First law for an adiabatic throttling device\n','subhead')
        equation((('Q̇','eq_heat'),('valve','sub_heat'),(' − ',None),('Ẇ','eq_work'),('valve','sub_work'),
                  (' = ',None),('ṁ','eq_mass'),('[',None),('Δh','eq_enthalpy'),('valve','sub_enthalpy'),
                  (' + ',None),('Δ(V²/2)','eq_kinetic'),('valve','sub_kinetic'),(' + ',None),
                  ('gΔz','eq_potential'),('valve','sub_potential'),(']',None)))
        equation((('0 − 0 = ',None),('ṁ','eq_mass'),('[',None),('Δh','eq_enthalpy'),('valve','sub_enthalpy'),
                  (' + ',None),('Δ(V²/2)','eq_kinetic'),('valve','sub_kinetic'),(' + 0]     →     ',None),
                  ('h₁','eq_enthalpy'),(' + ',None),('V₁²/2','eq_kinetic'),(' = ',None),
                  ('h₂','eq_enthalpy'),(' + ',None),('V₂²/2','eq_kinetic')))
        add('Assumptions\n','subhead')
        add('• The valve is adiabatic and performs no shaft work.\n• Elevation change through the small valve is negligible.\n• Continuity gives V = ṁ/(ρA), so changing flow area A necessarily changes velocity and kinetic energy.\n• The game meters capacity with Q̇effective = Q̇upstream(opening/100).\n','intro')
        add('Area/velocity verification\n','subhead')
        add('At fixed ṁ and density, reducing area from 100% to 60% gives:\nV60 / V100 = A100 / A60 = 1 / 0.60 = 1.667\nTherefore KE60 / KE100 = (1.667)² = 2.778.\nFor an illustrative V100 = 4.00 m/s, V60 = 6.67 m/s and Δ(V²/2) = 14.2 J/kg.\n','calculation')
        add('Representative successful game setting\n','subhead')
        add('Upstream condenser limit = 120 W; valve opening = 100%\nQ̇effective = (120)(1.00) = 120 W\nQremoved = (120)(12,600 s) = 1,512,000 J\nΔT = 1,512,000 / 85,200 = 17.746 K = 31.944°F\nTfinal = 72.0 − 31.944 = 40.1°F\n','calculation')
        add('40.1°F lies inside the 36–41°F target. The area slider is valid because area controls velocity through continuity, and velocity appears explicitly in the first law.\n','result')
        add('The 4.00 m/s velocity is a normalized teaching example, not a hidden game state. The exact game consequence is the visible 60–100% capacity multiplier shown above.\n','note')

        add('\n'+'─'*96+'\n','rule');add('FINAL CHECK\n','section')
        add('Every control is tied to a distinct first-law quantity: ṁ, Q̇, Ẇ, gΔz, or Δ(V²/2). Every numerical example uses values available in the game and reproduces an in-target final temperature. The gradual unlock order is therefore both mathematically consistent and visible in the gameplay logic.\n','result')

    def insert_ai_acknowledgements(self,text):
        """Build the acknowledgement page with the requested emphasis."""
        text.tag_configure('section',font=(FONT,13,'bold','underline'),spacing1=8,spacing3=5)
        text.tag_configure('responsibility',font=(FONT,12,'bold'),spacing1=8,spacing3=8)
        text.tag_configure('rule',foreground=LINE,justify='center',spacing1=10,spacing3=10)
        text.tag_configure('link',foreground='#2d6f9f',underline=True,font=(FONT,12,'bold'))
        text.tag_configure('pending',foreground=MUTED,font=(FONT,11,'italic'))
        text.insert('end',
            'In order to make a high quality game with story, refrigerant animations, and physics-informed design '
            'that updates in real time, I have opted to use ChatGPT for this project. Utilizing A.I. for this project '
            'also allowed me to focus on the physics and the relevance to the primary content of the course as opposed '
            'to writing code. Below is a breakdown of what I did and what ChatGPT did for this project:\n\n')
        text.insert('end','My Work:\n','section')
        text.insert('end',
            '1. ideation of gameplay flow and verification of thermodynamics details\n'
            '2. decision of all visual choices that update in real-time based on player input (color, size, velocity '
            'of particles, introduction of thermodynamic devices, etc...)\n'
            '3. design of refrigerant loops and close-up device views that matched the visual style of problems we '
            'encounter in the course\n'
            '4. all qualitative information relating to the refrigeration cycle presented in informational '
            'introductions to users for each device, in close-up views for each device, and in P-v and T-s diagrams\n'
            '5. the ideation of the overall project and all judgment-related decisions including information '
            'presented, pacing, story, aesthetic, and visual design\n'
            '6. this “Acknowledgements on A.I. Statement”\n\n')
        text.insert('end','ChatGPT:\n','section')
        text.insert('end','1. writing code to execute changes I explicitly requested\n\n')
        text.insert('end',
            'ChatGPT was used to enable focus on the content of the course. I take full responsibility for all '
            'information and all visual choices presented in the entirety of my project.\n','responsibility')
        text.insert('end','\n' + '─'*92 + '\n','rule')
        text.insert('end',
            'For transparency, all conversations with ChatGPT that are relevant to this project are available below:\n\n')
        text.insert('end','Relevant ChatGPT and Codex Conversation Record\n','section')
        conversations=(
            ('1. “Explain Print Lines”',
             'Foundational thermodynamics questions about steady-flow devices, enthalpy, phase change, and when '
             'property approximations are appropriate. This conversation supported review of the instructional '
             'thermodynamics content.'),
            ('2. “fridge game”',
             'Initial game concept and development, including the R-134a cycle model, component control volumes, '
             'food-cooling mechanics, thermodynamic diagrams, interface planning, testing, and the handoff to '
             'local Mac development.'),
            ('3. “Launch What The Fridge on Mac”',
             'Local Mac setup and launch work, dependency and R-134a validation, interface simplification, graph '
             'and refrigerator-screen revisions, and planning for the progressive onboarding sequence.'),
            ('4. “Add onboarding game mode”',
             'Implementation and iterative refinement of the progressive gameplay rounds, device-placement '
             'mechanic, first-law Proof page, interactive refrigerator view, visual design, accessibility '
             'improvements, Mac packaging, and app icon.'),
            ('5. “Generate refrigerator image”',
             'Image generation and review for refrigerator and component graphics, refrigeration-loop imagery, '
             'phase and particle conventions, and supporting presentation assets, all created in response to '
             'explicit visual direction.'),
        )
        for title,description in conversations:
            text.insert('end',title+'\n','responsibility')
            text.insert('end',description+'\n\n')
        text.insert('end',
            'Conversation titles are reproduced exactly as they appeared in the chat history. Full transcripts '
            'remain in the project chat history; private account identifiers are not embedded in the distributed '
            'game.','pending')

    def build_game(self):
        page=self.pages['game'];hidden=ttk.Frame(page)
        # Compatibility target used by the shared lock() implementation; level selection lives on its own screen.
        self.kindbox=ttk.Combobox(hidden,textvariable=self.kind,state='readonly')
        self.eq=self.equation_widget(hidden)
        self.linkhint=ttk.Label(hidden,text='')
        body=ttk.Frame(page,padding=(16,12));body.pack(fill='both',expand=True)
        body.columnconfigure(0,weight=1,minsize=620);body.columnconfigure(1,minsize=310);body.columnconfigure(2,minsize=205);body.rowconfigure(0,weight=1)
        center=ttk.Frame(body,padding=(0,0,14,0));center.grid(row=0,column=0,sticky='nsew');self.center=center
        fridge=ttk.Frame(body,padding=(0,0,14,0));fridge.grid(row=0,column=1,sticky='nsew');self.fridge_panel=fridge
        connection=tk.Canvas(fridge,height=64,bg=CREAM,highlightthickness=0);connection.pack(fill='x');self.connection_canvas=connection
        connection.create_line(286,38,8,38,fill='#d65c62',width=5,arrow='last')
        connection.create_text(147,15,text='THERMAL ENERGY LEAVES FOOD',fill=INK,font=(FONT,9,'bold'))
        ttk.Label(fridge,text='YOUR FOOD CREW',style='Title.TLabel').pack(anchor='w')
        ttk.Label(fridge,text='Thermal energy leaves the food here.',foreground=MUTED,font=(FONT,9)).pack(anchor='w',pady=3)
        foodholder=ttk.Frame(fridge);foodholder.pack(fill='both',expand=True)
        self.foodcanvas=tk.Canvas(foodholder,width=270,bg=CREAM,highlightthickness=0,scrollregion=(0,0,270,600));self.foodcanvas.pack(side='left',fill='both',expand=True)
        self.hidden_foodcanvas=self.foodcanvas
        fs=ttk.Scrollbar(foodholder,orient='vertical',command=self.foodcanvas.yview);fs.pack(side='right',fill='y');self.foodcanvas.configure(yscrollcommand=fs.set)
        self.foodcanvas.bind('<Motion>',self.food_hover);self.foodcanvas.bind('<Leave>',lambda e:self.defer_hide_tip())
        self.foodcanvas.bind('<MouseWheel>',lambda e:self.foodcanvas.yview_scroll(-1 if e.delta>0 else 1,'units'))
        ttk.Label(fridge,text='Hover food to see its cooling-energy progress.',wraplength=285,foreground=MUTED,font=(FONT,9)).pack(fill='x',pady=5)
        self.guide_head=ttk.Label(center,text='',font=(FONT,16,'bold'),wraplength=650);self.guide_head.pack(anchor='w',pady=(0,5))
        self.canvas=tk.Canvas(center,height=330,bg='#f1f7f4',highlightthickness=1,highlightbackground=LINE);self.canvas.pack(fill='x')
        self.canvas.bind('<Button-1>',self.click_component);self.canvas.bind('<Double-Button-1>',self.doubleclick)
        self.canvas.bind('<Motion>',self.component_hover);self.canvas.bind('<Leave>',lambda e:self.linkhint.configure(text=self.current_hint()))
        tracebar=ttk.Frame(center);self.tracebar=tracebar;tracebar.pack(fill='x',pady=4)
        self.tracebutton=ttk.Button(tracebar,text='Pause parcel',command=self.toggle_trace);self.tracebutton.pack(side='left')
        self.lapbutton=ttk.Button(tracebar,text='Follow one lap',command=self.follow_lap);self.lapbutton.pack(side='left',padx=4)
        ttk.Label(tracebar,text='Speed').pack(side='left',padx=(14,4))
        self.speed_buttons={}
        for value,label in ((.5,'0.5×'),(1.,'1×'),(2.,'2×')):
            button=ttk.Button(tracebar,text=label,width=5,command=lambda v=value:self.set_speed_multiplier(v));button.pack(side='left',padx=2);self.speed_buttons[value]=button
        self.trace_status_label=ttk.Label(center,textvariable=self.trace_status,foreground=MUTED,anchor='center',font=(FONT,9),wraplength=650);self.trace_status_label.pack(fill='x')
        self.feedback=tk.Canvas(center,height=150,bg='#fffaf0',highlightthickness=1,highlightbackground='#d7c99a');self.feedback.pack(fill='x',pady=(7,3))
        self.tutorial_card=ttk.Frame(center,padding=10,relief='solid',borderwidth=2)
        self.tutorial_face=tk.Canvas(self.tutorial_card,width=74,height=74,bg=CREAM,highlightthickness=0);self.tutorial_face.pack(side='left',padx=(0,10))
        tutorial_copy=ttk.Frame(self.tutorial_card);tutorial_copy.pack(side='left',fill='both',expand=True)
        self.tutorial_title=ttk.Label(tutorial_copy,text='',font=(FONT,11,'bold'));self.tutorial_title.pack(anchor='w')
        self.tutorial_text=ttk.Label(tutorial_copy,text='',wraplength=560,font=(FONT,10));self.tutorial_text.pack(anchor='w',fill='x',pady=3)
        self.tutorial_next=ttk.Button(self.tutorial_card,text='Next →',style='Accent.TButton',command=self.next_tutorial_step);self.tutorial_next.pack(side='right',padx=(10,0))
        self.round_actions=ttk.Frame(center);self.round_actions.pack(fill='x',pady=5)
        self.testbutton=ttk.Button(self.round_actions,text='▶ Run the one-hour test',style='Accent.TButton',command=self.start_run);self.testbutton.pack(side='right')
        self.pausebutton=ttk.Button(self.round_actions,text='Pause / resume',command=self.pause);self.pausebutton.pack(side='right',padx=5)
        self.retrybutton=ttk.Button(self.round_actions,text='↺ Revise & retry',command=self.retry);self.retrybutton.pack(side='right',padx=5)
        self.continue_button=ttk.Button(self.round_actions,text='Continue',style='Accent.TButton',command=lambda:self.begin_level('level2'))
        self.review_box=ttk.Frame(center);self.review_box.pack(fill='x',pady=4)
        self.results=ttk.Label(self.review_box,text='',wraplength=700,font=(FONT,10,'bold'));self.results.pack(fill='x')
        self.round_clock=tk.Canvas(center,height=210,bg=CREAM,highlightthickness=0)
        self.guide_footer=ttk.Frame(center);self.guide_footer.pack(fill='x',pady=8)
        self.lesson=ttk.Label(self.guide_footer,wraplength=620,foreground=MUTED,font=(FONT,11));self.lesson.pack(fill='x',pady=8)
        row=ttk.Frame(center);self.guide_nav=row
        self.guide_back=ttk.Button(row,text='← Previous',command=self.previous_guide);self.guide_back.pack(side='left')
        self.guide_next=ttk.Button(row,text='Continue →',style='Accent.TButton',command=self.next_guide);self.guide_next.pack(side='right')
        self.plotframe=ttk.Frame(center)
        self.graphnote=ttk.Label(center,textvariable=self.performance,anchor='center',font=(FONT,9,'bold'))
        right=ttk.Frame(body);right.grid(row=0,column=2,sticky='nsew');self.right_panel=right
        self.fridge_exterior=tk.Canvas(right,width=190,height=205,bg=CREAM,highlightthickness=0,cursor='hand2')
        self.fridge_exterior.pack(fill='x',pady=(0,8));self.fridge_exterior.bind('<Button-1>',lambda e:self.open_fridge_screen())
        self.draw_closed_fridge()
        ttk.Button(right,text='SEE GRAPHS',style='Accent.TButton',command=self.open_graph_screen).pack(fill='x',pady=(0,10),ipady=6)
        speedbox=ttk.Frame(right);speedbox.pack(fill='x',pady=(0,8))
        ttk.Label(speedbox,text='FLOW SPEED',font=(FONT,9,'bold')).pack(anchor='center')
        self.speed_buttons={}
        speedrow=ttk.Frame(speedbox);speedrow.pack(anchor='center',pady=3)
        for value,label in ((.5,'0.5×'),(1.,'1×'),(2.,'2×')):
            button=ttk.Button(speedrow,text=label,width=5,command=lambda v=value:self.set_speed_multiplier(v));button.pack(side='left',padx=2);self.speed_buttons[value]=button
        self.engineering_check=ttk.Checkbutton(right,text='Show engineering values',variable=self.engineering,command=self.toggle_engineering);self.engineering_check.pack(anchor='w',pady=(1,6))
        self.accordion_button=ttk.Button(right,text='Design controls',command=self.toggle_controls);self.accordion_button.pack(fill='x')
        self.controlbody=ttk.Frame(right);self.controlbody.pack(fill='x');self.controls_open=True
        self.actionframe=ttk.Frame(right);self.actionframe.pack(fill='x',pady=6)
        self.action_combo=ttk.Combobox(self.actionframe,values=('Reset starting design','Save current design','Restore saved design'),state='readonly',width=23)
        self.action_combo.set('Design tools');self.action_combo.pack(fill='x');self.action_combo.bind('<<ComboboxSelected>>',self.design_action)
        self.playbackframe=ttk.Frame(center)
        self.status_label=ttk.Label(center,textvariable=self.status,wraplength=700,foreground=MUTED,font=(FONT,9));self.status_label.pack(fill='x',pady=5)
        # The tutorial's main screen is intentionally sparse: target, flow, prompt, and one control.
        fridge.grid_forget();center.grid_configure(column=0,columnspan=2)
        self.guide_head.pack_forget();tracebar.pack_forget();self.trace_status_label.pack_forget();self.status_label.pack_forget()
        self.feedback.pack_forget();self.feedback.configure(height=102);self.feedback.pack(fill='x',before=self.canvas,pady=(0,7))
        self.canvas.pack_configure(fill='both',expand=True)

    def start_progression(self):
        self.level1_complete=False
        self.show_screen('charcuterie_brief')

    def set_speed_multiplier(self,value):
        base_speed=600. if getattr(self,'lesson_level',None)==1 else 120.
        self.speed_multiplier.set(value);self.speed.set(base_speed*value);self.trace_speed.set(value)
        for v,button in self.speed_buttons.items():button.configure(style='Accent.TButton' if v==value else 'TButton')

    def draw_closed_fridge(self):
        cv=self.fridge_exterior;cv.delete('all');w=190
        cv.create_oval(24,184,w-18,201,fill='#dfe8e2',outline='')
        cv.create_rectangle(40,10,158,188,fill='#dce8e4',outline='#55746b',width=3)
        cv.create_rectangle(47,18,151,180,fill='#f6faf8',outline='#9eb8af',width=2)
        cv.create_line(47,75,151,75,fill='#9eb8af',width=2)
        cv.create_rectangle(132,31,141,66,fill='#55746b',outline='',tags='handle')
        cv.create_text(95,198,text='CLICK THE HANDLE TO LOOK INSIDE',anchor='s',fill=MUTED,font=(FONT,8,'bold'))

    def open_fridge_screen(self):
        if self.fridge_window and self.fridge_window.winfo_exists():self.fridge_window.lift();return
        win=tk.Toplevel(self.root);self.fridge_window=win;win.title('Inside the refrigerator')
        win.geometry('720x760');win.configure(bg=CREAM);win.transient(self.root)
        header=ttk.Frame(win,padding=(18,12));header.pack(fill='x')
        ttk.Label(header,text='INSIDE THE REFRIGERATOR',font=(FONT,20,'bold')).pack(side='left')
        ttk.Button(header,text='Back to cycle',command=self.close_fridge_screen).pack(side='right')
        holder=ttk.Frame(win,padding=(80,0,80,20));holder.pack(fill='both',expand=True)
        cv=tk.Canvas(holder,bg=CREAM,highlightthickness=0,scrollregion=(0,0,560,600));cv.pack(side='left',fill='both',expand=True)
        scroll=ttk.Scrollbar(holder,orient='vertical',command=cv.yview);scroll.pack(side='right',fill='y');cv.configure(yscrollcommand=scroll.set)
        self.foodcanvas=cv
        cv.bind('<Motion>',self.food_hover);cv.bind('<Leave>',lambda e:self.defer_hide_tip())
        cv.bind('<MouseWheel>',lambda e:cv.yview_scroll(-1 if e.delta>0 else 1,'units'))
        win.protocol('WM_DELETE_WINDOW',self.close_fridge_screen);self.draw_food()

    def close_fridge_screen(self):
        self.hide_tip();self.foodcanvas=self.hidden_foodcanvas
        if self.fridge_window and self.fridge_window.winfo_exists():self.fridge_window.destroy()
        self.fridge_window=None

    def open_graph_screen(self):
        if not hasattr(self,'c') or not self.c.valid:return
        if self.graph_window and self.graph_window.winfo_exists():self.graph_window.lift();return
        win=tk.Toplevel(self.root);self.graph_window=win;win.title('Refrigerant state graphs')
        win.geometry('1100x700');win.configure(bg=CREAM);win.transient(self.root)
        header=ttk.Frame(win,padding=(18,12));header.pack(fill='x')
        ttk.Label(header,text='FOLLOW ONE R-134a PARTICLE',font=(FONT,20,'bold')).pack(side='left')
        ttk.Button(header,text='Back to cycle',command=self.close_graph_screen).pack(side='right')
        figure,self.graph_markers=learning_figure(self.c,self.lv,self.paths)
        self.graph_canvas=FigureCanvasTkAgg(figure,master=win);self.graph_canvas.get_tk_widget().pack(fill='both',expand=True,padx=12,pady=(0,12));self.graph_canvas.draw()
        win.protocol('WM_DELETE_WINDOW',self.close_graph_screen)

    def close_graph_screen(self):
        if self.graph_window and self.graph_window.winfo_exists():self.graph_window.destroy()
        self.graph_window=None;self.graph_canvas=None;self.graph_markers=[]

    def next_tutorial_step(self):
        self.tutorial_step=min(3,self.tutorial_step+1)
        self.render_tutorial_step();self.lock(self.run is not None)

    def render_tutorial_step(self):
        if self.lesson_level!=1 or self.stage!='plan':self.tutorial_card.pack_forget();return
        messages=(
            ('Try it','Try moving the mass flow rate slider on the right to see how the cycle changes. Watch the energy bar at the top.'),)*4
        title,body=messages[self.tutorial_step];self.tutorial_title.configure(text=title);self.tutorial_text.configure(text=body)
        self.tutorial_face.delete('all');food_character(self.tutorial_face,'produce',37,39,.72,'happy')
        if self.tutorial_step<3:
            if not self.tutorial_next.winfo_manager():self.tutorial_next.pack(side='right',padx=(10,0))
            self.tutorial_next.configure(text='Next →')
        else:self.tutorial_next.pack_forget()
        self.canvas.configure(highlightthickness=3 if self.tutorial_step in (1,2) else 1,highlightbackground='#e2a94f' if self.tutorial_step in (1,2) else LINE)
        self.feedback.configure(highlightthickness=3 if self.tutorial_step==3 else 1,highlightbackground='#e2a94f' if self.tutorial_step==3 else '#d7c99a')
        self.connection_canvas.configure(highlightthickness=0)

    def begin_level(self,kind):
        if kind=='level2' and not self.level1_complete:
            kind='level1'
        if self.pending:self.root.after_cancel(self.pending);self.pending=None
        self.close_focus();self.hide_tip();self.run=None;self.base_run=None;self.future=None;self.running=False;self.phase='design';self.last_eval=None
        self.kind.set(kind);self.lesson_level=1 if kind=='level1' else 2
        self.tutorial_step=3
        self.level1_slider_moved=False;self.level1_success_popup=False;self.level1_coach_window=None
        self.evaporator_revealed=False;self.mass_flow_limit_seen=False;self.device_info_window=None
        self.continue_button.pack_forget()
        self.testbutton.configure(text='▶ Test the 3.5-hour show' if self.lesson_level==1 else '▶ Run the one-hour test')
        if not self.testbutton.winfo_manager():self.testbutton.pack(side='right')
        if not self.pausebutton.winfo_manager():self.pausebutton.pack(side='right',padx=5)
        self.unlocked=True;self.stage='plan';self.guide_index=0;self.visited=set();self.trace=Parcel()
        self.new_level()
        if not hasattr(self,'c') or not self.c.valid:return
        self.level1_start_energy=self.c.Q_evap*self.lv.duration
        self.show_screen('game');self.set_stage('plan')
        self.set_speed_multiplier(1.)
        self.status.set(self.goal.prompt)

    def new_level(self):
        self.level_kind=self.kind.get();self.lv,self.specs,self.goal=make_learning_level(self.lesson_level,310);self.saved=None
        try:self.reset()
        except Exception as e:messagebox.showerror('Cannot start the game',str(e))

    def make_controls(self):
        # Keep numerical variables independent of the currently visible component.
        self.widgets=[];self.controls={};self.groups={};self.open_name=None
        scale=dict(self.lv.capacities)['small']/170.
        for key,lo,hi,value in (
            ('m_dot',*self.lv.flow_bounds,self.p.m_dot),('A_in',*self.lv.area_bounds,self.p.A_in),('A_out',*self.lv.area_bounds,self.p.A_out),
            ('T_cond',self.lv.T_ambient+4,self.lv.T_ambient+25,self.p.T_cond),('dP_valve',50.,1600. if scale>1 else 1000.,self.p.dP_valve/1000)):
            self.controls[key]={'value':tk.DoubleVar(value=value),'text':tk.StringVar(value=sci(value)),'lo':lo,'hi':hi}
        self.render_controls()

    def slider_change(self,key):
        if getattr(self,'lesson_level',None)==1 and key=='m_dot' and self.run is None:
            self.level1_slider_moved=True
            spec=self.controls.get('m_dot')
            if (spec and not self.evaporator_revealed and not self.mass_flow_limit_seen
                    and spec['value'].get()>=spec['hi']*.985):
                self.mass_flow_limit_seen=True
                self.root.after_idle(self.show_mass_flow_limit_lesson)
        super().slider_change(key)

    def render_controls(self):
        for child in self.controlbody.winfo_children():child.destroy()
        self.groups={};self.open_name=None
        if self.lesson_level==1:
            self.add_tutorial_mass_slider(self.controlbody)
            if self.evaporator_revealed:
                ttk.Separator(self.controlbody,orient='horizontal').pack(fill='x',pady=10)
                ttk.Label(self.controlbody,text='EVAPORATOR',font=(FONT,12,'bold'),anchor='center').pack(fill='x',pady=(0,2))
                ttk.Label(self.controlbody,text='Choose how much thermal energy the evaporator can absorb each second.',
                          foreground=MUTED,font=(FONT,9),wraplength=235,justify='center').pack(fill='x',pady=(0,4))
                self.add_device_controls(self.controlbody,'evaporator')
        elif self.stage=='guide':
            name=COMPONENTS[self.guide_index]
            ttk.Label(self.controlbody,text=NAMES[name],font=(FONT,12,'bold')).pack(anchor='w',pady=(8,2))
            self.add_device_controls(self.controlbody,name,global_flow=name=='compressor')
            ttk.Button(self.controlbody,text='Fixed givens for this device',command=self.show_guide_givens).pack(fill='x',pady=7)
        elif self.stage=='review':
            ttk.Label(self.controlbody,text='Round finished. Revise & retry\nto change your design.',foreground=MUTED).pack(anchor='w',pady=8)
        else:
            for name in ('global',*COMPONENTS):
                button=ttk.Button(self.controlbody,text='▸ '+('Global controls' if name=='global' else NAMES[name]),command=lambda n=name:self.open_group(n));button.pack(fill='x',pady=2)
                self.groups[name]=(button,ttk.Frame(self.controlbody,padding=(7,2)))
        self.lock(self.run is not None)

    def add_tutorial_mass_slider(self,parent):
        spec=self.controls['m_dot']
        ttk.Label(parent,text='MASS FLOW RATE',font=(FONT,12,'bold'),anchor='center').pack(fill='x',pady=(8,4))
        ttk.Label(parent,text='MORE',font=(FONT,9,'bold'),foreground='#267f6b',anchor='center').pack(fill='x')
        slider=tk.Scale(parent,from_=spec['hi'],to=spec['lo'],variable=spec['value'],command=lambda v:self.slider_change('m_dot'),
                        orient='vertical',length=430,width=46,sliderlength=78,showvalue=False,resolution=-1,
                        bg=CREAM,troughcolor='#cfe2da',activebackground='#3ca68c',highlightthickness=0,bd=0,relief='flat')
        self.mass_slider=slider
        slider.pack(pady=2,expand=True)
        slider.bind('<ButtonPress-1>',lambda e:self.select_control('m_dot'));self.widgets.append((slider,'normal'))
        ttk.Label(parent,text='LESS',font=(FONT,9,'bold'),foreground=MUTED,anchor='center').pack(fill='x')

    def add_device_controls(self,parent,name,global_flow=False):
        if global_flow:
            ttk.Label(parent,text='Shared by the entire SSSF loop',foreground=MUTED,font=(FONT,9)).pack(anchor='w',pady=(5,0));self.add_control(parent,'m_dot')
        if name=='global':self.add_control(parent,'m_dot')
        elif name=='evaporator':
            ttk.Label(parent,text='Cooling package',font=(FONT,10,'bold')).pack(anchor='w',pady=(8,3))
            cap=ttk.Combobox(parent,textvariable=self.capacity,values=('small','medium','large'),state='readonly',width=18);cap.pack(fill='x')
            cap.bind('<<ComboboxSelected>>',lambda e:self.capacity_change());self.widgets.append((cap,'readonly'))
            info=ttk.Label(parent,wraplength=230,foreground=MUTED,font=(FONT,9));info.pack(fill='x',pady=5);self.cap_info=info
            if hasattr(self,'p'):
                info.configure(text=f'{sci(self.lv.cooling_rate(self.capacity.get()),"W")}\n{equipment_cost(replace(self.p,capacity=self.capacity.get()),self.lv)["evaporator"]:.0f} game credits\nRebalance global flow after changing the package.')
        else:
            for key in self.controls:
                if HELP[key][2]==name:self.add_control(parent,key)

    def add_control(self,parent,key):
        spec=self.controls[key];title,unit,_,_=HELP[key]
        ttk.Label(parent,text=title+(f' [{unit}]' if self.engineering.get() else ''),font=(FONT,10,'bold')).pack(anchor='w',pady=(8,1))
        if self.engineering.get():
            entry=ttk.Entry(parent,textvariable=spec['text'],width=24);entry.pack(fill='x')
            entry.bind('<FocusIn>',lambda e,k=key:self.select_control(k));entry.bind('<Return>',lambda e,k=key:self.apply_entry(k));entry.bind('<FocusOut>',lambda e,k=key:self.apply_entry(k));self.widgets.append((entry,'normal'))
        slider=ttk.Scale(parent,from_=spec['lo'],to=spec['hi'],variable=spec['value'],command=lambda v,k=key:self.slider_change(k));slider.pack(fill='x')
        slider.bind('<ButtonPress-1>',lambda e,k=key:self.select_control(k));self.widgets.append((slider,'normal'))
        lo,hi=QUALITATIVE[key]
        ttk.Label(parent,text=lo+'  ↔  '+hi,wraplength=235,foreground=MUTED,font=(FONT,8)).pack(fill='x')

    def toggle_controls(self):
        if self.stage=='guide':return
        self.controls_open=not self.controls_open
        if self.controls_open:self.controlbody.pack(fill='x',before=self.actionframe)
        else:self.controlbody.pack_forget()
        self.accordion_button.configure(text=('▾' if self.controls_open else '▸')+' Design controls')

    def open_group(self,name):
        if not self.unlocked or self.stage=='review':return
        if not self.controls_open:self.toggle_controls()
        closing=self.open_name==name
        for n,(button,frame) in self.groups.items():
            frame.pack_forget();button.configure(text='▸ '+('Global controls' if n=='global' else NAMES[n]))
            for child in frame.winfo_children():child.destroy()
        self.open_name=None if closing else name;self.selected=None if name=='global' else name
        if not closing:
            button,frame=self.groups[name];frame.pack(fill='x',after=button);button.configure(text='▾ '+('Global controls' if name=='global' else NAMES[name]));self.add_device_controls(frame,name)
            self.select_control('m_dot' if name=='global' else next(k for k,v in HELP.items() if v[2]==name))
        self.lock(self.run is not None)

    def toggle_engineering(self):
        name=self.open_name;self.render_controls()
        if name and self.unlocked:self.open_group(name)
        self.update_plot()

    def design_action(self,event=None):
        choice=self.action_combo.get();self.action_combo.set('Design tools')
        if self.run is not None:self.status.set('Revise & retry before changing the design.');return
        {'Reset starting design':self.reset,'Save current design':self.save_design,'Restore saved design':self.restore_design}[choice]()
        if self.stage=='guide':self.set_stage('guide')

    def recompute(self):
        if self.pending:self.root.after_cancel(self.pending);self.pending=None
        if self.run is not None or not self.controls:return
        try:
            self.p=self.read_params();self.c=solve_cycle(self.p,self.lv);cost=equipment_cost(self.p,self.lv)['total']
            self.cost_text.set(f'Level {self.lesson_level} • '+('3.5-hour charcuterie challenge' if self.lesson_level==1 else 'One-hour cooling challenge'))
            self.performance.set(f'COP {sci(self.c.COP)}  |  Compressor power {sci(self.c.W_in,"W")}' if self.c.valid else 'No valid property solution at these settings.')
            self.paths=sample_paths(self.c,self.lv) if self.c.valid and self.unlocked else ()
            text=self.goal.prompt if self.c.ok else '\n'.join(self.c.messages[:2])
            if self.stage=='guide':text+='\nExploration is allowed even if the full cycle needs adjustment.'
            if cost>self.lv.budget:text+='\nOver budget: revise equipment choices.'
            self.status.set(text);self.results.configure(text='');self.highlight_law(self.eq);self.draw_feedback();self.update_plot(force=True);self.refresh_detail()
            if (self.lesson_level==1 and self.stage=='plan' and self.evaporator_revealed
                    and not self.level1_success_popup and goal_status(self.c,self.goal,duration=self.lv.duration).cooling_ok):
                self.level1_success_popup=True
                self.root.after_idle(self.show_level1_success)
            self.lock(False)
        except Exception as e:self.status.set(str(e));self.paths=()

    def show_mass_flow_limit_lesson(self):
        """Reveal the evaporator only after the familiar control reaches its limit."""
        if self.screen!='game' or self.lesson_level!=1 or self.run is not None:return
        win=tk.Toplevel(self.root);self.level1_coach_window=win
        win.title('A new piece of the refrigerator');win.geometry('650x470');win.configure(bg=CREAM);win.transient(self.root)
        card=ttk.Frame(win,padding=26);card.pack(fill='both',expand=True)
        title=ttk.Label(card,text='',font=(FONT,22,'bold'),wraplength=580,justify='left');title.pack(anchor='w')
        body=ttk.Label(card,text='',font=(FONT,13),wraplength=580,justify='left');body.pack(anchor='w',fill='x',pady=(16,10))
        picture=tk.Canvas(card,height=145,bg='#f1f7f4',highlightthickness=1,highlightbackground='#b8d4ca');picture.pack(fill='x',expand=True,pady=8)
        button=ttk.Button(card,text='Continue',style='Accent.TButton');button.pack(anchor='e',ipadx=24,ipady=7,pady=(10,0))
        pages=(
            ('Mass flow has reached its limit',
             'You moved as much refrigerant as this setup allows—but the charcuterie load is still too large.\n\n'
             '• Mass flow tells us how much refrigerant moves each second.\n'
             '• It cannot make a small heat-absorbing device remove unlimited thermal energy.'),
            ('Meet the evaporator',
             'The evaporator is the cold device inside the refrigeration cycle.\n\n'
             '• Low-pressure refrigerant enters the evaporator.\n'
             '• Thermal energy leaves the charcuterie board and water and enters the refrigerant.\n'
             '• The refrigerant boils as it absorbs that thermal energy.'),
            ('Two controls now work together',
             '• Evaporator package controls how much thermal energy can be absorbed each second.\n'
             '• Mass flow carries that absorbed energy around the cycle.\n'
             '• A larger evaporator still needs a balanced mass flow rate.\n\n'
             'The evaporator control is now unlocked. Click any device in the cycle to learn what it does.'))
        def render(step=0):
            heading,copy=pages[step];title.configure(text=heading);body.configure(text=copy);picture.delete('all')
            w=max(560,picture.winfo_width());cy=74
            if step==0:
                picture.create_line(45,cy,w-45,cy,fill='#d2e3df',width=12,arrow='last')
                for x in range(70,int(w-60),45):picture.create_oval(x-6,cy-6,x+6,cy+6,fill='#f2cf67',outline='#7f6828')
                picture.create_text(w/2,25,text='MORE FLOW ≠ UNLIMITED COOLING',fill=HOT_COLOR,font=(FONT,12,'bold'))
            else:
                ex=w*.62;picture.create_rectangle(ex-90,38,ex+90,112,fill='#dff3ec',outline=TARGET_COLOR,width=3)
                picture.create_text(ex,75,text='EVAPORATOR',fill=INK,font=(FONT,13,'bold'))
                picture.create_oval(55,50,175,105,fill='#e6d7b7',outline='#8e6a3d',width=2)
                picture.create_text(115,77,text='MEATS + CHEESES\n+ WATER',fill=INK,font=(FONT,9,'bold'),justify='center')
                picture.create_line(185,77,ex-102,77,fill=HOT_COLOR,width=5,arrow='last')
                picture.create_text((185+ex-102)/2,53,text='THERMAL ENERGY',fill=HOT_COLOR,font=(FONT,9,'bold'))
            if step<len(pages)-1:button.configure(text='Continue',command=lambda:render(step+1))
            else:button.configure(text='Continue',command=lambda:(win.destroy(),self.reveal_evaporator()))
        render();win.lift();win.focus_set()

    def reveal_evaporator(self):
        if self.lesson_level!=1:return
        self.evaporator_revealed=True;self.selected='evaporator';self.selected_key='capacity'
        self.render_controls();self.recompute()
        self.status.set('Evaporator unlocked. Choose a cooling package, balance mass flow, or click a device to learn what it does.')

    def show_device_info(self,name):
        if self.device_info_window and self.device_info_window.winfo_exists():self.device_info_window.destroy()
        explanations={
            'compressor':('COMPRESSOR',
                '• Uses electrical work to raise the refrigerant pressure.\n'
                '• The refrigerant also becomes hotter, preparing it to release heat to the room.'),
            'condenser':('CONDENSER',
                '• Releases thermal energy from the refrigerant to the room.\n'
                '• As it cools at high pressure, the refrigerant changes toward a liquid.'),
            'valve':('EXPANSION VALVE',
                '• Drops the refrigerant pressure without adding shaft work.\n'
                '• The pressure drop makes the refrigerant cold enough to enter the evaporator.'),
            'evaporator':('EVAPORATOR',
                '• Receives cold, low-pressure refrigerant.\n'
                '• Thermal energy from the charcuterie board and water enters the refrigerant here.\n'
                '• The refrigerant boils while the food and water cool down.')}
        heading,copy=explanations[name]
        win=tk.Toplevel(self.root);self.device_info_window=win;win.title(heading.title());win.geometry('590x390');win.configure(bg=CREAM);win.transient(self.root)
        card=ttk.Frame(win,padding=26);card.pack(fill='both',expand=True)
        ttk.Label(card,text=heading,font=(FONT,22,'bold')).pack(anchor='w')
        ttk.Label(card,text=copy,font=(FONT,13),wraplength=530,justify='left').pack(anchor='w',fill='x',pady=(18,22))
        actions=ttk.Frame(card);actions.pack(fill='x',side='bottom')
        ttk.Button(actions,text='Close',command=win.destroy).pack(side='left')
        ttk.Button(actions,text='Look Inside '+NAMES[name],style='Accent.TButton',
                   command=lambda:(win.destroy(),setattr(self,'device_info_window',None),self.show_focus(name))).pack(side='right',ipadx=18,ipady=6)
        win.lift();win.focus_set()

    def show_level1_success(self):
        if self.screen!='game' or self.lesson_level!=1 or self.run is not None:return
        current=self.c.Q_evap*self.lv.duration
        win=tk.Toplevel(self.root);self.level1_coach_window=win
        win.title('The evaporator can handle the load');win.geometry('580x380');win.configure(bg=CREAM);win.transient(self.root)
        ttk.Label(win,text='The two controls are balanced!',font=(FONT,23,'bold'),padding=(24,22,24,6)).pack(anchor='w')
        ttk.Label(win,text='Your evaporator can now absorb enough thermal energy during the show.',font=(FONT,14,'bold'),wraplength=520,justify='left',padding=(24,6)).pack(anchor='w')
        explanation=(f'Small evaporator: {self.level1_start_energy/1000:.0f} kJ available in 3.5 hours\n'
                     f'Current setup: {current/1000:.0f} kJ available in 3.5 hours\n'
                     f'Target: {self.goal.cooling_required/1000:.0f} kJ\n\n'
                     'The evaporator sets the heat-absorption capacity. Mass flow must be balanced so the refrigerant can carry that energy through the rest of the cycle.')
        ttk.Label(win,text=explanation,wraplength=500,justify='left',padding=(24,8)).pack(anchor='w',fill='x')
        ttk.Button(win,text='Got it — test the 3.5-hour show',style='Accent.TButton',command=win.destroy).pack(pady=16)
        win.lift();win.focus_set()

    def update_plot(self,force=False):
        if not hasattr(self,'c') or not self.unlocked or self.lesson_level==1:return
        if self.c.valid and not self.paths:self.paths=sample_paths(self.c,self.lv)
        key=(id(self.c),self.selected)
        if key==self.plot_key and not force:return
        self.plot_key=key
        if self.figcanvas:self.figcanvas.get_tk_widget().destroy()
        self.figure=cycle_figure(self.c,self.lv,self.selected,paths=self.paths)
        self.trace_markers=add_parcel_markers(self.figure)
        for marker in self.trace_markers:marker.set_animated(True)
        self.plot_background=None
        self.figcanvas=FigureCanvasTkAgg(self.figure,master=self.plotframe);self.figcanvas.get_tk_widget().pack(fill='both',expand=True)
        self.figcanvas.mpl_connect('draw_event',self.cache_plot_background);self.figcanvas.draw()

    def cache_plot_background(self,event):
        if self.figcanvas and event.canvas is self.figcanvas:
            self.plot_background=self.figcanvas.copy_from_bbox(self.figure.bbox)

    def paint_plot_parcel(self,point):
        move_parcel_markers(self.trace_markers,point)
        if self.plot_background is None:self.figcanvas.draw();return
        self.figcanvas.restore_region(self.plot_background)
        for artist in self.trace_markers:
            if artist.get_visible():artist.axes.draw_artist(artist)
        self.figcanvas.blit(self.figure.bbox)

    def set_stage(self,stage):
        self.stage=stage
        self.playbackframe.pack_forget()
        self.tutorial_card.pack_forget()
        self.guide_footer.pack_forget();self.guide_nav.pack_forget();self.plotframe.pack_forget();self.graphnote.pack_forget();self.round_clock.pack_forget()
        if stage=='guide':
            if not self.guide_head.winfo_manager():self.guide_head.pack(anchor='w',pady=(0,5),before=self.canvas)
            name=COMPONENTS[self.guide_index];self.selected=name
            self.guide_head.configure(text=f'{self.guide_index+1} / 4  •  {NAMES[name]}')
            self.guide_nav.pack(fill='x',after=self.guide_head,pady=(0,5));self.guide_footer.pack(fill='x',pady=8);self.lesson.configure(text=PURPOSE[name]+'\n\n'+LESSONS[name]+'\n\nKeep your settings and continue when you are ready; no numerical answer is required.')
            self.guide_back.configure(state='normal' if self.guide_index else 'disabled');self.guide_next.configure(text='Reveal the whole cycle →' if self.guide_index==3 else 'Continue →')
            self.trace.loop_device=self.guide_index;self.trace.reset(self.guide_index);self.trace.paused=False
            self.lapbutton.configure(text='Replay device')
        else:
            self.guide_head.pack_forget()
            self.guide_head.configure(text=self.goal.title if stage=='plan' else 'ONE-HOUR COOLING ROUND' if stage=='run' else 'ROUND REVIEW')
            if stage=='run':self.round_clock.pack(fill='x',pady=4)
            if self.lesson_level>=2 and stage!='run':
                self.plotframe.pack(fill='both',expand=True,pady=(4,0));self.graphnote.pack(fill='x',pady=3)
            self.trace.loop_device=None;self.lapbutton.configure(text='Follow one lap')
        self.render_controls()
        if self.lesson_level==1:
            self.engineering_check.pack_forget();self.accordion_button.pack_forget();self.actionframe.pack_forget()
            if not self.controlbody.winfo_manager():self.controlbody.pack(fill='both',expand=True)
        else:
            if not self.engineering_check.winfo_manager():self.engineering_check.pack(anchor='w',pady=(1,6),before=self.controlbody)
            if not self.accordion_button.winfo_manager():self.accordion_button.pack(fill='x',before=self.controlbody)
            if not self.actionframe.winfo_manager():self.actionframe.pack(fill='x',pady=6)
        if stage=='plan' and not self.controls_open:self.toggle_controls()
        if self.lesson_level==1 and stage=='plan':
            self.tutorial_card.pack(fill='x',pady=5,before=self.round_actions);self.render_tutorial_step()
        self.linkhint.configure(text=self.current_hint());self.lock(self.run is not None)
        self.canvas.configure(height=max(260,min(330,self.root.winfo_height()-580)) if stage=='guide' else (285 if self.root.winfo_height()<850 else 305))
        if stage in ('run','review') and self.controls_open:self.toggle_controls()

    def draw_feedback(self):
        if not hasattr(self,'c') or not self.c.valid:return
        elapsed=self.run.time if self.run else None
        g=goal_status(self.c,self.goal,elapsed,self.lv.duration)
        cv=self.feedback;cv.delete('all');w=max(500,cv.winfo_width());h=max(96,cv.winfo_height())
        shown=g.cooling_energy if self.run else self.c.Q_evap*self.lv.duration
        ratio=min(1.25,shown/g.cooling_required);x0,x1,y=18,w-18,31
        cv.create_rectangle(x0,y,x1,y+24,fill='#e5e8e5',outline='')
        cv.create_rectangle(x0,y,x0+(x1-x0)*min(1.,ratio/1.25),y+24,fill=MINT if ratio>=1 else '#e4b65c',outline='')
        target=x0+(x1-x0)/1.25;cv.create_line(target,y-8,target,y+32,fill=INK,width=2)
        cv.create_text(target,y-11,text=f'REQUIRED  {g.cooling_required/1000:.0f} kJ',anchor='s',fill=INK,font=(FONT,8,'bold'))
        cv.create_text(x0,y+38,anchor='w',text=f'{shown/1000:.0f} kJ available  /  {g.cooling_required/1000:.0f} kJ required',fill=INK,font=(FONT,10,'bold'))
        if ratio>=1:
            message='✓ Enough cooling for the 3.5-hour show' if self.lesson_level==1 else '✓ Enough cooling for the one-hour run'
        elif self.lesson_level==1 and self.evaporator_revealed:
            message=f'Evaporator is {max(0.,g.cooling_required-shown)/1000:.0f} kJ short • choose a package and balance mass flow'
        elif self.lesson_level==1:
            message=f'Try the familiar mass-flow control • {max(0.,g.cooling_required-shown)/1000:.0f} kJ short'
        else:
            message=f'Increase mass flow: {max(0.,g.cooling_required-shown)/1000:.0f} kJ short'
        color=MINT if ratio>=1 else '#a56b24'
        if g.max_power is not None:
            power_ok=g.power_ok
            message+=f'   •   {"✓" if power_ok else "✕"} Power {g.power:.1f} W / {g.max_power:.1f} W max'
            if not power_ok:color=RED
        cv.create_text(x1,h-14,anchor='e',text=message,fill=color,font=(FONT,9,'bold'))

    def draw_round_clock(self):
        cv=self.round_clock;cv.delete('all');w=max(500,cv.winfo_width());h=max(190,cv.winfo_height());cx,cy=w/2,100;r=72
        cv.create_oval(cx-r,cy-r,cx+r,cy+r,fill='#fffdf5',outline=INK,width=4)
        for minute in range(60):
            a=math.radians(minute*6-90);outer=r-5;inner=r-(15 if minute%5==0 else 9)
            cv.create_line(cx+inner*math.cos(a),cy+inner*math.sin(a),cx+outer*math.cos(a),cy+outer*math.sin(a),fill=INK,width=2 if minute%5==0 else 1)
        elapsed=self.run.time if self.run else 0.;fraction=elapsed/self.lv.duration if self.lv.duration else 0.
        minute_angle=math.radians((elapsed%3600)/3600.*360-90)
        hour_angle=math.radians((elapsed/3600.)*30-90)
        cv.create_line(cx,cy,cx+(r-12)*math.cos(minute_angle),cy+(r-12)*math.sin(minute_angle),fill=INK,width=4,arrow='last')
        cv.create_line(cx,cy,cx+(r-28)*math.cos(hour_angle),cy+(r-28)*math.sin(hour_angle),fill=RED,width=6,arrow='last')
        cv.create_oval(cx-6,cy-6,cx+6,cy+6,fill=INK,outline='')
        total_minutes=round(self.lv.duration/60);shown_minutes=round(elapsed/60)
        cv.create_text(cx,cy+r+18,text=f'{shown_minutes//60}:{shown_minutes%60:02d}  /  {total_minutes//60}:{total_minutes%60:02d}',fill=INK,font=(FONT,11,'bold'))

    def draw_charcuterie_heat_overlay(self):
        if not self.evaporator_revealed:return
        evap=getattr(self,'boxes',{}).get('evaporator')
        if not evap:return
        cv=self.canvas;x,y,xx,yy=evap;source_x=xx+110;source_y=(y+yy)/2
        cv.create_oval(source_x-45,source_y-25,source_x+45,source_y+22,fill='#ead9bb',outline='#8e6a3d',width=2)
        cv.create_polygon(source_x-30,source_y-4,source_x-13,source_y-17,source_x-5,source_y+1,
                          fill='#f1c64d',outline='#9b7415')
        cv.create_oval(source_x+8,source_y-13,source_x+29,source_y+5,fill='#c87d65',outline='#8b4938')
        for j in range(2):
            bx=source_x+38+j*16;cv.create_rectangle(bx,source_y-19,bx+10,source_y+10,fill='#9fd3e7',outline='#4e859d')
        cv.create_line(source_x-52,source_y,xx+8,source_y,fill=HOT_COLOR,width=5,arrow='last')
        cv.create_text((source_x+xx)/2,source_y-30,text='THERMAL ENERGY FROM\nBOARD + WATER',
                       fill=HOT_COLOR,font=(FONT,8,'bold'),justify='center')

    def show_guide_givens(self):
        self.show_focus(COMPONENTS[self.guide_index]);self.focus_notebook.select(2)

    def next_guide(self):
        self.visited.add(COMPONENTS[self.guide_index])
        if self.guide_index<3:self.guide_index+=1;self.set_stage('guide')
        else:
            self.unlocked=True;self.selected=None;self.selected_key=None;self.trace.reset();self.set_stage('plan');self.update_plot(force=True)
            self.status.set('Whole cycle unlocked! Visit Global controls to match mass flow to your cooling package. Reset the starting design anytime if you want a fresh baseline.')
    def previous_guide(self):
        self.guide_index=max(0,self.guide_index-1);self.set_stage('guide')

    def click_component(self,event):
        if self.stage=='guide':return
        if self.lesson_level==1:
            name=self.hit_component(event)
            if name and self.evaporator_revealed:self.show_device_info(name)
            return
        super().click_component(event)
    def doubleclick(self,event):
        name=COMPONENTS[self.guide_index] if self.stage=='guide' else self.hit_component(event)
        if self.lesson_level==1 and not self.evaporator_revealed:return
        if name:self.show_focus(name)
    def component_hover(self,event):
        if self.stage=='guide':self.canvas.configure(cursor='hand2');return
        if self.lesson_level==1:
            name=self.hit_component(event)
            self.canvas.configure(cursor='hand2' if name and self.evaporator_revealed else '')
            self.linkhint.configure(text=('Click '+NAMES[name]+' to learn what it does.' if name and self.evaporator_revealed
                                          else 'Raise mass flow to explore the limit.' if not self.evaporator_revealed
                                          else 'Click any device to learn what it does.'))
            return
        super().component_hover(event)

    def show_focus(self,name):
        group=(name,) if isinstance(name,str) else tuple(name)
        if not cvmodel.contiguous(group):raise ValueError('Only adjacent devices can be combined')
        if not self.unlocked and group!=(COMPONENTS[self.guide_index],):return
        self.close_focus();self.focus_group=group;self.focus=group[0]
        win=tk.Toplevel(self.root);self.focuswin=win;win.title(cvmodel.label(group)+' | Control volume')
        w=min(1200,self.root.winfo_screenwidth()-60);h=min(820,self.root.winfo_screenheight()-90)
        win.geometry(f'{w}x{h}');win.minsize(900,min(700,h));win.configure(bg=CREAM);win.protocol('WM_DELETE_WINDOW',self.close_focus)
        header=ttk.Frame(win,padding=(12,8));header.pack(fill='x')
        ttk.Label(header,text='LOOK INSIDE',font=(FONT,17,'bold')).pack(side='left');ttk.Button(header,text='Close',command=self.close_focus).pack(side='right')
        chooser=ttk.Frame(win,padding=(12,0));chooser.pack(fill='x')
        ttk.Label(chooser,text='Control volume / combine adjacent devices:').pack(side='left')
        options=cvmodel.choices() if self.unlocked else (group,);self.volume_options={cvmodel.label(g):g for g in options}
        self.volume_choice=tk.StringVar(value=cvmodel.label(group))
        combo=ttk.Combobox(chooser,textvariable=self.volume_choice,values=tuple(self.volume_options),state='readonly',width=66);combo.pack(side='left',fill='x',expand=True,padx=8)
        combo.bind('<<ComboboxSelected>>',lambda e:self.change_volume(self.volume_options[self.volume_choice.get()]))
        self.detail_canvas=tk.Canvas(win,height=330,bg=CREAM,highlightthickness=0);self.detail_canvas.pack(fill='both',expand=True)
        self.detail_eq=self.equation_widget(win);self.detail_eq.pack(fill='x',padx=10)
        self.detail_balance=ttk.Label(win,anchor='center',wraplength=w-30,font=(FONT,9));self.detail_balance.pack(fill='x',padx=8,pady=4)
        notebook=ttk.Notebook(win);self.focus_notebook=notebook;notebook.pack(fill='x',padx=12,pady=4)
        controls=ttk.Frame(notebook,padding=8);details=ttk.Frame(notebook,padding=8);givens=ttk.Frame(notebook,padding=8)
        notebook.add(controls,text='Design controls');notebook.add(details,text='State details');notebook.add(givens,text='Fixed givens')
        self.detail_controls=controls;self.detail_states=ttk.Label(details,wraplength=w-45,font=(FONT,9));self.detail_states.pack(anchor='w')
        self.detail_fixed=ttk.Label(givens,wraplength=w-45,font=(FONT,9));self.detail_fixed.pack(anchor='w')
        self.populate_focus_controls();self.refresh_detail();self.highlight_law(self.detail_eq)
        ttk.Label(win,text='Red: heat in • Blue: heat out • Purple: work • Gold face: shared representative parcel',anchor='center',foreground=MUTED,font=(FONT,9)).pack(fill='x',pady=4)
        self.lock(self.run is not None);win.bind('<Escape>',lambda e:self.close_focus())

    def change_volume(self,group):
        self.focus_group=tuple(group);self.focus=group[0];self.focuswin.title(cvmodel.label(group)+' | Control volume')
        self.populate_focus_controls();self.refresh_detail()
    def populate_focus_controls(self):
        for child in self.detail_controls.winfo_children():child.destroy()
        names=self.focus_group
        if self.lesson_level==1:
            if self.evaporator_revealed and names==('evaporator',):
                ttk.Label(self.detail_controls,text='The evaporator package sets the heat-absorption limit. Shared mass flow carries that energy through the loop.',
                          wraplength=560,foreground=MUTED).pack(anchor='w',pady=(0,5))
                self.add_device_controls(self.detail_controls,'evaporator')
            else:
                ttk.Label(self.detail_controls,text='For this challenge, adjust shared mass flow and the evaporator package from the main control deck.',wraplength=500,foreground=MUTED).pack(anchor='w')
            return
        if len(names)>2:
            ttk.Label(self.detail_controls,text='Use the main Design controls menu to adjust this larger group. Settings stay locked during a cooling round.',foreground=MUTED).pack(anchor='w');return
        for name in names:
            frame=ttk.Frame(self.detail_controls,padding=(8,0));frame.pack(side='left',fill='both',expand=True)
            ttk.Label(frame,text=NAMES[name],font=(FONT,10,'bold')).pack(anchor='w')
            self.add_device_controls(frame,name)
        self.lock(self.run is not None)
    def refresh_detail(self):
        if not self.focuswin or not self.focuswin.winfo_exists() or not hasattr(self,'c'):return
        self.highlight_law(self.detail_eq)
        if not self.c.valid:self.detail_balance.configure(text='No valid property solution. Revise controls.');return
        b=cvmodel.balance(self.c,self.focus_group)
        if len(self.focus_group)==4:
            formula=f'Whole cycle: ΣQ̇ {sci(b.Q,"W")} − ΣẆ ({sci(b.W,"W")}) = 0 W • No external mass flow'
        else:formula=f'Q̇ {sci(b.Q,"W")} − Ẇ ({sci(b.W,"W")}) = ΔḢ {sci(b.enthalpy,"W")} + ΔKĖ {sci(b.kinetic,"W")} + ΔPĖ {sci(b.potential,"W")}'
        self.detail_balance.configure(text=formula+'\nClosure residual: '+sci(b.residual,'W')+' • Heat in positive; shaft work out positive. Internal streams cancel.')
        ids=list(dict.fromkeys(k for n in self.focus_group for k in cvmodel.PAIRS[n]))
        rows=[]
        for k in ids:
            s=self.c.states[k]
            rows.append(f'{k}: {s.region} | T {sci(s.T,"K")} | P {sci(s.P/1000,"kPa")} | h {sci(s.h/1000,"kJ/kg")} | s {sci(s.s/1000,"kJ/(kg K)")}'
                        +(f' | x {sci(s.x)} (mass fraction)' if s.x is not None else ''))
        self.detail_states.configure(text='\n'.join(rows))
        fixed=[]
        for name in self.focus_group:
            i,o=cvmodel.PAIRS[name];j=COMPONENTS.index(name)
            line=f'{NAMES[name]}: z in {sci(self.lv.z[i-1],"m")}, z out {sci(self.lv.z[o-1],"m")}'
            if name in ('compressor','valve'):line+=' • adiabatic, Q̇ = 0 W'
            if name=='compressor':line+=f' • η_s {sci(self.lv.eta_s)} • inlet — outlet speed limits {sci(self.lv.V_in_max,"m/s")} — {sci(self.lv.V_out_max,"m/s")}'
            if name=='condenser':line+=f' • subcooling {sci(self.lv.subcool,"K")}'
            if name=='evaporator':line+=f' • selected rating {sci(self.c.Q_evap,"W")}'
            fixed.append(line)
        self.detail_fixed.configure(text='\n'.join(fixed))
    def draw_detail(self):
        if self.focuswin and self.focuswin.winfo_exists():
            point=(self.trace.device,self.trace.position(self.c)) if self.c.valid else None
            show_conditions=(self.lesson_level==1 and self.focus_group==('evaporator',)) or self.engineering.get()
            cvmodel.draw(self.detail_canvas,self.c,self.lv,self.focus_group,self.clock,point,engineering=show_conditions)

    def lock(self,locked):
        super().lock(locked)
        ready=self.unlocked and not locked and self.stage=='plan'
        if getattr(self,'lesson_level',None)==1:
            ready=ready and self.tutorial_step>=3 and hasattr(self,'c') and self.c.ok and goal_status(self.c,self.goal,duration=self.lv.duration).cooling_ok
            if hasattr(self,'mass_slider') and self.mass_slider.winfo_exists():self.mass_slider.configure(state='normal' if not locked and self.tutorial_step>=3 else 'disabled')
        self.testbutton.configure(state='normal' if ready else 'disabled')
        self.pausebutton.configure(state='normal' if self.run and self.phase in ('base','reserve') and self.run.time<self.lv.duration else 'disabled')
        self.retrybutton.configure(state='normal' if self.run is not None else 'disabled')
        self.action_combo.configure(state='disabled' if locked else 'readonly')

    def start_run(self):
        if not self.unlocked or self.stage!='plan':return
        super().start_run()
        if self.run:self.set_stage('run');self.lock(True)
    def pause(self):
        if self.run and self.phase in ('base','reserve') and self.run.time<self.lv.duration:self.running=not self.running

    def retry(self):
        if self.future and not self.future.done():self.status.set('Reserve evaluation is finishing.');return
        self.run=None;self.base_run=None;self.future=None;self.last_eval=None;self.phase='design';self.running=False
        self.slots=list(self.initial_slots);self.set_stage('plan');self.recompute();self.lock(False)
    def show_result(self,e):
        if e is None:return
        self.last_eval=e;self.phase='done';self.running=False;self.set_stage('review')
        self.status.set(e.message+'\nRevise & retry keeps the same scenario.');self.lock(True)
        energy=self.base_run.electrical_energy/3.6e6
        self.results.configure(text=f'{"✓ CHALLENGE PASSED" if e.passed else "TRY ANOTHER DESIGN"}\n\nCarnot fraction: {100*e.carnot_fraction:.1f}%\nCooling reserve: {">=" if e.reserve_lower_bound else ""}{e.reserve_factor:.2f}×\nMultiplier: {e.multiplier:.2f}× (cap 2×)\nScore: {e.points:.1f} points\nOriginal-load energy: {sci(energy,"kWh")}')

    def finish_learning_round(self):
        g=goal_status(self.c,self.goal,duration=self.lv.duration)
        self.phase='done';self.running=False;self.set_stage('review');self.lock(True)
        lines=[f'Cooling delivered: {g.cooling_energy/1000:.0f} / {g.cooling_required/1000:.0f} kJ']
        if self.lesson_level==1 and self.run:
            lines.extend(f'{food.spec.name}: {(food.T-273.15)*9/5+32:.1f}°F' for food in self.run.foods)
        if g.max_power is not None:lines.append(f'Compressor power: {g.power:.1f} / {g.max_power:.1f} W maximum')
        food_ok=self.run.passed if self.lesson_level==1 and self.run else True
        passed=g.passed and food_ok
        self.results.configure(text=('✓ ROUND PASSED' if passed else 'TRY ANOTHER PLAN')+'\n\n'+'\n'.join(lines))
        if passed:
            self.status.set('The plan worked. The cooling target'+(' and power constraint were both satisfied.' if g.max_power is not None else ' was satisfied.')+' Revise & retry remains free.')
            if self.lesson_level==1:
                self.level1_complete=True
                self.testbutton.pack_forget();self.pausebutton.pack_forget()
                self.continue_button.pack(side='right')
        else:
            need=[]
            if not g.cooling_ok:need.append('more cooling energy')
            if not g.power_ok:need.append('less compressor power')
            if not food_ok:need.append('the meats, cheeses, and water at 41°F or below')
            self.status.set('This run needs '+' and '.join(need)+'. Revise the plan and try again for free.')

    def toggle_trace(self):self.trace.paused=not self.trace.paused
    def follow_lap(self):
        if self.stage=='guide':
            self.trace.reset(self.guide_index);self.trace.loop_device=self.guide_index;self.trace.paused=False
        else:self.trace.follow_lap()

    def food_geometry(self):return max(260,self.foodcanvas.winfo_width()),600,{0:(self.foodcanvas.winfo_width()*.27,138),1:(self.foodcanvas.winfo_width()*.67,138),2:(self.foodcanvas.winfo_width()*.27,264),3:(self.foodcanvas.winfo_width()*.67,264),4:(self.foodcanvas.winfo_width()*.27,384),5:(self.foodcanvas.winfo_width()*.67,384),6:(self.foodcanvas.winfo_width()*.27,504),7:(self.foodcanvas.winfo_width()*.67,504),8:(self.foodcanvas.winfo_width()*.81,63)}
    def food_event(self,event):
        if getattr(event,'world',False):return event
        return SimpleNamespace(x=event.x,y=self.foodcanvas.canvasy(event.y),world=True)
    def hit_food(self,event):return super().hit_food(self.food_event(event))
    def food_press(self,event):return super().food_press(self.food_event(event))
    def food_drag(self,event):return super().food_drag(self.food_event(event))
    def food_release(self,event):return super().food_release(self.food_event(event))

    @staticmethod
    def draw_loop_device_symbol(cv,name,cx,cy,w=126,h=62):
        """Draw the established device pictogram without a text label."""
        accent='#8b5cc7';left,top=cx-w/2,cy-h/2
        cv.create_rectangle(left,top,left+w,top+h,fill='#f3edfa',outline=accent,width=4)
        if name=='compressor':
            r=min(22,h*.34)
            cv.create_oval(cx-r,cy-r,cx+r,cy+r,fill='#eee7f8',outline=accent,width=4)
            cv.create_polygon(cx-r*.42,cy-r*.58,cx+r*.62,cy,cx-r*.42,cy+r*.58,fill='',outline=accent,width=3)
        elif name in ('condenser','evaporator'):
            rows=4
            for row in range(rows):
                yy=top+10+row*(h-20)/(rows-1)
                cv.create_line(left+10,yy,left+w-10,yy,fill='#243c4a',width=6)
                cv.create_line(left+10,yy,left+w-10,yy,fill='#69bfae',width=3)
            for index in range(6):
                u=index/5;px=left+14+u*(w-28);py=top+10+(index%rows)*(h-20)/(rows-1)
                if name=='condenser':color=SUPERHEATED_COLOR if u<.30 else MIXTURE_COLOR if u<.70 else LIQUID_COLOR
                else:color=MIXTURE_COLOR if u<.65 else VAPOR_COLOR
                cv.create_oval(px-5,py-5,px+5,py+5,fill=color,outline=INK,width=1)
        else:
            cv.create_line(left+15,top+10,left+w-15,top+h-10,fill=accent,width=5)
            cv.create_line(left+15,top+h-10,left+w-15,top+10,fill=accent,width=5)
            for u,radius,color in ((.10,7,LIQUID_COLOR),(.28,7,LIQUID_COLOR),(.72,4,MIXTURE_COLOR),(.90,4,MIXTURE_COLOR)):
                px=left+u*w;cv.create_oval(px-radius,cy-radius,px+radius,cy+radius,fill=color,outline=INK,width=1)

    def draw_title_loop(self):
        """A simplified animated refrigeration cycle framing the title page."""
        if not hasattr(self,'title_loop_canvas'):return
        cv=self.title_loop_canvas;cv.delete('all');w=max(900,cv.winfo_width());h=max(600,cv.winfo_height())
        x0,y0,x1,y1=34,42,w-34,h-38
        cv.create_line(x0,y0,x1,y0,x1,y1,x0,y1,x0,y0,fill='#398f7d',width=14,joinstyle='round')
        # Draw the device bodies before the moving parcels. This keeps every
        # parcel visible as it enters, passes through, and exits each device.
        self.draw_loop_device_symbol(cv,'compressor',x0+70,y0)
        self.draw_loop_device_symbol(cv,'condenser',x1-70,y0)
        self.draw_loop_device_symbol(cv,'valve',x1-70,y1)
        self.draw_loop_device_symbol(cv,'evaporator',x0+70,y1)
        for index in range(24):
            phase=(self.clock*.035+index/24)%1.;px,py=self.onboarding_loop_point(phase,x0,y0,x1,y1)
            cv.create_oval(px-7,py-7,px+7,py+7,fill=self.refrigerant_state_color(phase),outline='#28444f',width=2)

    def show_completion(self):
        self.completion_started=time.monotonic();self.show_screen('completion');self.root.update_idletasks();self.draw_completion()

    def draw_completion(self):
        if not hasattr(self,'completion_canvas'):return
        cv=self.completion_canvas;cv.delete('all');w=max(900,cv.winfo_width());h=max(620,cv.winfo_height())
        x0,y0,x1,y1=55,58,w-55,h-58
        cv.create_line(x0,y0,x1,y0,x1,y1,x0,y1,x0,y0,fill='#398f7d',width=15,joinstyle='round')
        for index in range(30):
            phase=(self.clock*.045+index/30)%1.;px,py=self.onboarding_loop_point(phase,x0,y0,x1,y1)
            cv.create_oval(px-7,py-7,px+7,py+7,fill=self.refrigerant_state_color(phase),outline='#28444f',width=2)
        self.draw_loop_device_symbol(cv,'compressor',x0+76,y0)
        self.draw_loop_device_symbol(cv,'condenser',x1-76,y0)
        self.draw_loop_device_symbol(cv,'valve',x1-76,y1)
        self.draw_loop_device_symbol(cv,'evaporator',x0+76,y1)

        # Animated confetti is deterministic, so it celebrates continuously
        # without accumulating canvas objects between frames.
        confetti_colors=(SUPERHEATED_COLOR,TARGET_COLOR,'#8b5cc7','#f2cf67','#4e859d',MASS_FLOW_COLOR)
        for index in range(54):
            lane=(index*137)%max(1,int(w-180));x=90+lane
            y=80+((index*79+self.clock*(38+index%5*7))%max(1,h-170))
            color=confetti_colors[index%len(confetti_colors)];tilt=-5 if index%2 else 5
            cv.create_line(x-tilt,y-5,x+tilt,y+5,fill=color,width=4)

        card_left,card_right=w*.19,w*.81;card_top,card_bottom=h*.22,h*.73
        cv.create_rectangle(card_left,card_top,card_right,card_bottom,fill='#fffdf9',outline='#8b5cc7',width=6)
        cv.create_text(w/2,h*.34,text='YOU COMPLETED',fill=TARGET_COLOR,font=(FONT,34,'bold'))
        cv.create_text(w/2,h*.43,text='WHAT THE',fill=SUPERHEATED_COLOR,font=(FONT,38,'bold'))
        cv.create_text(w/2,h*.52,text='FRIDGE!',fill='#8b5cc7',font=(FONT,44,'bold'))
        cv.create_text(w/2,h*.605,text='Every device is unlocked and the full SSSF cycle is complete.',fill=INK,font=(FONT,14,'bold'))

        for side in (-1,1):
            base_x=w/2+side*w*.36
            for index,color in enumerate((SUPERHEATED_COLOR,'#f2cf67','#8b5cc7')):
                bx=base_x+side*(index-1)*30;by=h*.37+index*52
                cv.create_oval(bx-25,by-34,bx+25,by+34,fill=color,outline=INK,width=2)
                cv.create_polygon(bx-6,by+34,bx+6,by+34,bx,by+43,fill=color,outline=INK)
                cv.create_line(bx,by+43,bx-side*12,card_bottom-12,fill=INK,width=1)
        cv.create_window(w/2,h*.69,window=self.completion_return)

    def draw_hero(self):
        self.draw_title_loop()
        cv=self.hero;cv.delete('all');w=400;h=390;cx=w/2
        cv.create_oval(38,359,362,382,fill='#e2e8dd',outline='')
        cv.create_rectangle(72,12,328,365,fill='#bddccc',outline='#55746b',width=4)
        cv.create_rectangle(88,28,312,349,fill='#f8fbf8',outline='#8cb29e',width=3)
        cv.create_rectangle(294,48,302,102,fill='#698d7e',outline='')
        for shelf_y in (103,190,277,337):cv.create_line(101,shelf_y,299,shelf_y,fill='#a8cab8',width=5)
        # Four clean, face-free food groups preview the progression without
        # competing with the title or the primary actions.
        # Water bottles.
        for bx in (156,200,244):
            cv.create_rectangle(bx-11,48,bx+11,84,fill='#9ed4ea',outline='#4e859d',width=2)
            cv.create_rectangle(bx-5,41,bx+5,48,fill='#d8eef7',outline='#4e859d',width=2)
            cv.create_line(bx-8,66,bx+8,66,fill='#fffdf9',width=2)

        # Segmented chocolate bar.
        cy=145;cv.create_rectangle(cx-48,cy-28,cx+48,cy+28,fill='#7a4328',outline='#4c2817',width=3)
        for col in range(3):
            for row in range(2):
                x0=cx-43+col*29;y0=cy-23+row*27
                cv.create_rectangle(x0,y0,x0+25,y0+22,fill='#9a5a36',outline='#5c301d',width=1)

        # Charcuterie platter with meat and cheese contained on one board.
        cv.create_oval(132,207,268,259,fill='#e6d7b7',outline='#8e6a3d',width=3)
        for mx,my in ((158,228),(183,240),(218,226)):
            cv.create_oval(mx-11,my-9,mx+11,my+9,fill='#c87d65',outline='#8b4938',width=2)
        cv.create_polygon(220,247,246,216,258,249,fill='#f1c64d',outline='#9b7415',width=2)

        # Party platter and chilled drinks, aligned as a single shelf group.
        cv.create_oval(132,294,213,337,fill='#d9b883',outline='#8e6a3d',width=3)
        cv.create_polygon(150,321,171,299,190,324,fill='#f1c64d',outline='#9b7415',width=2)
        for bx in (231,258):
            cv.create_rectangle(bx-10,297,bx+10,333,fill='#9ed4ea',outline='#4e859d',width=2)
            cv.create_rectangle(bx-4,291,bx+4,297,fill='#d8eef7',outline='#4e859d',width=2)

    def reset_decision_speed(self):
        self.decision_speed=1.;self.decision_speed_text.set('2×')

    def toggle_decision_speed(self):
        self.decision_speed=2. if self.decision_speed<2. else 1.
        self.decision_speed_text.set('1×' if self.decision_speed>1. else '2×')

    def tick(self):
        # Schedule the next frame before drawing. A transient canvas error or
        # a widget being remapped can no longer stop every animation in the
        # current and subsequent component rounds.
        self.root.after(40,self.tick)
        now=time.monotonic();dt=min(.2,now-self.last);self.last=now;self.clock+=dt
        if self.screen=='title':self.draw_hero()
        if self.screen=='completion':self.draw_completion()
        if self.screen=='onboarding_success_demo':self.draw_onboarding_demo('success')
        if self.screen=='onboarding_failure_demo':self.draw_onboarding_demo('failure')
        if self.screen=='charcuterie_success_demo':self.draw_charcuterie_demo('success')
        if self.screen=='charcuterie_failure_demo':self.draw_charcuterie_demo('failure')
        if self.screen=='charcuterie_evaporator_lesson':self.draw_charcuterie_lesson()
        if self.screen=='charcuterie_evaporator_detail':self.draw_charcuterie_evaporator_detail()
        if self.screen=='component_success_demo':self.draw_component_demo('success')
        if self.screen=='component_failure_demo':self.draw_component_demo('failure')
        if self.screen=='component_lesson':self.render_component_lesson()
        if self.screen=='component_detail':self.draw_component_detail_animation()
        if self.screen=='component_graphs':self.draw_component_graphs()
        if self.screen=='onboarding' and hasattr(self,'onboarding'):
            self.draw_onboarding_cycle()
            if self.onboarding.phase=='running':
                self.onboarding.advance(dt*900.*self.decision_speed)
                self.onboarding_temperature.set(f'Water temperature now: {self.onboarding.water_temperature_f:.1f}°F')
                self.draw_onboarding_gauge(self.onboarding.water_temperature_f);self.draw_onboarding_clock();self.draw_onboarding_story()
                if self.onboarding.phase=='result':self.render_onboarding_state()
        if self.screen=='charcuterie' and hasattr(self,'charcuterie'):
            self.draw_charcuterie_cycle()
            if self.charcuterie.phase=='running':
                self.charcuterie.advance(dt*900.*self.decision_speed)
                self.charcuterie_temperature.set(f'Charcuterie temperature now: {self.charcuterie.temperature_f:.1f}°F')
                self.draw_charcuterie_gauge(self.charcuterie.temperature_f);self.draw_charcuterie_story()
                if self.charcuterie.phase=='result':self.render_charcuterie_state()
        if self.screen=='component_round' and hasattr(self,'component_session'):
            self.draw_component_cycle()
            if self.component_session.phase=='running':
                self.component_session.advance(dt*900.*self.decision_speed)
                self.component_temperature.set(f'{self.component_session.spec.load_name.capitalize()} temperature now: {self.component_session.temperature_f:.1f}°F')
                self.draw_component_gauge(self.component_session.temperature_f);self.draw_component_story()
                if self.component_session.phase=='result':self.render_component_round()
        if self.screen=='game' and hasattr(self,'c'):
            if self.run and self.running and self.intro is None:
                self.run.step(dt*self.speed.get())
                if self.run.time>=self.lv.duration:
                    self.finish_learning_round()
            if self.stage=='plan':self.mode.set(f'LEVEL {self.lesson_level} • PLAN • clock paused')
            elif self.stage=='review':self.mode.set('REVIEW • free revisions')
            elif self.run:self.mode.set(f'RUN{" • PAUSED" if not self.running else ""} • {self.run.time/60:.0f} / {self.lv.duration/60:.0f} min')
            if self.intro is None:
                self.trace.speed=self.trace_speed.get();self.trace.advance(dt,self.c)
            self.tracebutton.configure(text='Resume parcel' if self.trace.paused else 'Pause parcel')
            name=COMPONENTS[self.trace.device]
            if self.c.valid:
                u=self.trace.position(self.c)
                self.trace_status.set(f'Gold parcel: {NAMES[name]} • illustrative timing • food clock is separate')
                if self.stage=='guide':
                    cvmodel.draw(self.canvas,self.c,self.lv,(COMPONENTS[self.guide_index],),self.clock,(self.trace.device,u),engineering=self.engineering.get());self.boxes={}
                else:
                    self.boxes=schematic(self.canvas,self.c,self.clock,self.selected,beginner=self.lesson_level==1)
                    if self.lesson_level==1:
                        canvas_w=max(480,self.canvas.winfo_width())
                        self.canvas.create_rectangle(15,37,canvas_w-15,67,fill='#fff8cf',outline='#d2a825')
                        self.canvas.create_text(canvas_w/2,52,
                            text='Click any device to learn what it does.' if self.evaporator_revealed else 'First, test how far mass flow can take you.',
                            fill=INK,font=(FONT,9,'bold'))
                        self.draw_charcuterie_heat_overlay()
                    _,pipes=loop_geometry(max(480,self.canvas.winfo_width()),max(285,self.canvas.winfo_height()))
                    for d in (3,2,1):
                        px,py=parcel_on_loop(self.boxes,pipes,self.trace.device,max(0.,u-d*.035))
                        self.canvas.create_oval(px-2,py-2,px+2,py+2,fill='#d4bb73',outline='')
                    px,py=parcel_on_loop(self.boxes,pipes,self.trace.device,u);cvmodel.avatar(self.canvas,px,py,10,phase=cvmodel.parcel_phase(self.c,self.trace.device,u))
                if self.paths and self.figcanvas and self.unlocked and now-self.last_plot_tick>.06:
                    self.paint_plot_parcel(path_point(self.paths,self.trace.device,min(1.,u/.78)));self.last_plot_tick=now
                if self.paths and self.graph_canvas and self.graph_window and self.graph_window.winfo_exists() and now-self.last_plot_tick>.035:
                    move_learning_markers(self.graph_markers,path_point(self.paths,self.trace.device,min(1.,u/.78)),self.lv.fluid)
                    self.graph_canvas.draw_idle();self.last_plot_tick=now
            else:
                self.trace_status.set('Parcel paused: revise the design to restore valid states.')
                if self.stage=='guide':cvmodel.draw(self.canvas,self.c,self.lv,(COMPONENTS[self.guide_index],),self.clock)
                else:
                    self.boxes=schematic(self.canvas,self.c,self.clock,self.selected,beginner=self.lesson_level==1)
                    if self.lesson_level==1:self.draw_charcuterie_heat_overlay()
            self.draw_food();self.draw_feedback();self.draw_detail()
            if self.stage=='run':self.draw_round_clock()
            # Restore round pause availability immediately when a run ends.
            self.pausebutton.configure(state='normal' if self.run and self.run.time<self.lv.duration and self.phase in ('base','reserve') else 'disabled')
    def brief(self):
        if not hasattr(self,'lv'):return
        win=tk.Toplevel(self.root);win.title(self.goal.title);win.geometry('720x470');win.configure(bg=CREAM);win.transient(self.root)
        ttk.Label(win,text=self.goal.title,font=(FONT,21,'bold'),padding=20).pack(anchor='w')
        ttk.Label(win,text=self.goal.prompt,wraplength=660,font=(FONT,12),padding=(20,5)).pack(anchor='w')
        details=f'Cooling target: {self.goal.cooling_required/1000:.0f} kJ in one fictional hour.'
        if self.goal.max_power is not None:details+=f'\nCompressor power must stay at or below {self.goal.max_power:.0f} W.'
        details+='\n\nPLAN: adjust the available controls and watch the feedback meter. The clock is stopped.\n\nRUN: settings lock for one hour. Watch the large minute hand and the food cool.\n\nREVIEW: pass both visible requirements or revise and retry for free.'
        ttk.Label(win,text=details,wraplength=660,justify='left',padding=20).pack(anchor='w',fill='x')
        ttk.Button(win,text='Back to planning',style='Accent.TButton',command=win.destroy).pack(pady=18)
    def close(self):
        if self.intro:self.intro.close()
        if self.pending:self.root.after_cancel(self.pending)
        self.pool.shutdown(wait=False,cancel_futures=True);self.root.destroy()

if __name__=='__main__':
    root=tk.Tk();App(root);root.mainloop()
