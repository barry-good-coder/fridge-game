"""Skippable lightbox introduction. Reuses focused-component Canvas artwork."""
import tkinter as tk
from tkinter import ttk
from display import sci
from visuals import component,food_character,NAMES,PAIRS,INK,MUTED,CREAM,MINT

class Startup:
    def __init__(self,app):
        self.app=app;self.page=0;self.job=None;self.closed=False;self.font=app.eq.cget('font')
        self.mission_only=getattr(app,'stage',None)=='guide' and not getattr(app,'unlocked',True)
        self.previous_run=app.run;self.was_running=app.running;app.running=False
        self.family=app.root.tk.call('font','actual',self.font,'-family')
        app.root.update_idletasks()
        self.shade=tk.Toplevel(app.root);self.shade.overrideredirect(True);self.shade.configure(bg='#142c28')
        self.shade.geometry(f'{app.root.winfo_width()}x{app.root.winfo_height()}+{app.root.winfo_rootx()}+{app.root.winfo_rooty()}')
        try:self.shade.attributes('-alpha',.32)
        except tk.TclError:pass
        self.win=tk.Toplevel(app.root);self.win.transient(app.root);self.win.title('Meet your refrigerator')
        width=min(1050,app.root.winfo_width()-50);height=min(690,app.root.winfo_height()-70)
        self.win.geometry(f'{width}x{height}+{app.root.winfo_rootx()+(app.root.winfo_width()-width)//2}+{app.root.winfo_rooty()+35}')
        self.win.configure(bg=CREAM);self.win.protocol('WM_DELETE_WINDOW',self.close);self.win.grab_set()
        self.win.bind('<Escape>',lambda e:self.close());self.win.bind('<Left>',lambda e:self.turn(-1));self.win.bind('<Right>',lambda e:self.turn(1))
        head=ttk.Frame(self.win,padding=(22,18));head.pack(fill='x')
        self.count=ttk.Label(head,foreground=MUTED);self.count.pack(side='left')
        ttk.Button(head,text='Skip / close ×',command=self.close).pack(side='right')
        self.title=ttk.Label(self.win,font=(self.family,23,'bold'),padding=(22,0));self.title.pack(anchor='w')
        self.subtitle=ttk.Label(self.win,foreground=MUTED,padding=(22,8),wraplength=950);self.subtitle.pack(fill='x')
        mid=ttk.Frame(self.win,padding=(10,12));mid.pack(fill='both',expand=True)
        self.back=ttk.Button(mid,text='❮',width=3,command=lambda:self.turn(-1));self.back.pack(side='left',padx=(0,10))
        self.next=ttk.Button(mid,text='❯',width=3,command=lambda:self.turn(1));self.next.pack(side='right',padx=(10,0))
        left=ttk.Frame(mid);left.pack(side='left',fill='both',expand=True)
        self.canvas=tk.Canvas(left,width=390,height=290,bg='#eff7f1',highlightthickness=1,highlightbackground='#d7e6dd');self.canvas.pack(fill='both',expand=True)
        self.caption=ttk.Label(left,wraplength=390,foreground=MUTED,padding=(6,10));self.caption.pack(fill='x')
        right=ttk.Frame(mid,padding=(22,0,0,0));right.pack(side='right',fill='both',expand=True)
        self.fixedhead=ttk.Label(right,font=(self.family,13,'bold'),foreground='#328975');self.fixedhead.pack(anchor='w',pady=(5,8))
        self.fixed=ttk.Label(right,wraplength=385,justify='left');self.fixed.pack(anchor='w',fill='x')
        self.controlhead=ttk.Label(right,font=(self.family,13,'bold'),foreground='#9d7532');self.controlhead.pack(anchor='w',pady=(22,8))
        self.control=ttk.Label(right,wraplength=385,justify='left');self.control.pack(anchor='w',fill='x')
        footer=ttk.Frame(self.win,padding=18);footer.pack(fill='x')
        ttk.Button(footer,text='Engineering notes',command=self.notes).pack(side='left')
        self.dots=ttk.Label(footer,foreground=MUTED);self.dots.pack(side='left',padx=20)
        self.advance=ttk.Button(footer,text='Next →',style='Accent.TButton',command=lambda:self.turn(1));self.advance.pack(side='right')
        self.render();self.animate()
        # Map the shade first, then explicitly place the card above it.
        self.shade.update_idletasks();self.win.update_idletasks()
        self.win.lift(self.shade);self.win.focus_set()
        self.win.after_idle(lambda:self.win.lift(self.shade) if not self.closed else None)
    def notes(self):self.close();self.app.reference_notes()
    def turn(self,direction):
        if self.mission_only and direction>0:self.close();return
        if self.page==5 and direction>0:self.close();return
        self.page=max(0,min(5,self.page+direction));self.render()
    def render(self):
        app=self.app;lv=app.lv
        self.count.configure(text=f'YOUR DESIGN BRIEF  •  {self.page+1} / 6')
        self.dots.configure(text=' '.join('●' if j==self.page else '○' for j in range(6)))
        self.back.configure(state='disabled' if self.page==0 else 'normal')
        self.next.configure(text='✓' if self.page==5 else '❯');self.advance.configure(text='Start designing' if self.page==5 else 'Next →')
        self.fixedhead.configure(text='FIXED FOR THIS SCENARIO');self.controlhead.configure(text='YOU CONTROL')
        if self.mission_only:
            self.count.configure(text='YOUR MISSION');self.dots.configure(text='');self.advance.configure(text='Explore the compressor →');self.next.configure(text='❯')
        if self.page==0:
            self.title.configure(text='A little fridge. A hungry household.' if app.level_kind=='home' else 'Tomorrow’s service starts with you.')
            self.subtitle.configure(text='Design a refrigerator that gets your food crew cool on time—and stays within budget.')
            self.fixedhead.configure(text='YOUR CHALLENGE')
            self.fixed.configure(text=f'• Budget: {lv.budget:.0f} fictional game credits\n• Room: {sci(lv.T_ambient,"K")}\n• Cabinet target: {sci(lv.T_cabinet,"K")}\n• Six simulated hours to cool the food\n• Cooked-food checkpoints are on hover cards')
            self.control.configure(text='• Explore your design with time paused\n• Choose settings and arrange your food\n• Test, learn and retry for free')
            self.caption.configure(text='Your food crew needs a cool home. Their bars complete when cooling targets are met.')
        elif self.page==5:
            self.title.configure(text='Explore. Test. Keep them smiling.')
            self.subtitle.configure(text='You can reopen this introduction from Mission / help at any time.')
            self.fixedhead.configure(text='YOUR DASHBOARD')
            self.fixed.configure(text='• First law: energy accounting\n• T–s and P–h: cycle states + Carnot reference\n• Food cabinet: labeled cooling zones\n• Budget: fictional equipment costs')
            self.controlhead.configure(text='YOUR NEXT MOVE')
            self.control.configure(text='• PLAN: arrange food and explore settings\n• RUN: start the cooling round\n• REVIEW: inspect the outcome and retry\n• Double-click for a control volume\n• Follow the gold parcel across both plots')
            self.caption.configure(text='Efficiency earns points. Cooling reserve earns a multiplier up to 2×. Meet the budget and food deadlines first.')
        else:
            name=tuple(NAMES)[self.page-1];j=self.page-1;i,o=PAIRS[name]
            self.title.configure(text=NAMES[name])
            purposes={'compressor':'Work input raises the vapor pressure.','condenser':'The refrigerant sends heat to the room.','valve':'A restriction lowers pressure and produces a liquid–vapor mixture.','evaporator':'The refrigerant absorbs heat from the food cabinet.'}
            self.subtitle.configure(text=purposes[name])
            fixed=[f'Inlet height: {sci(lv.z[i-1],"m")}',f'Outlet height: {sci(lv.z[o-1],"m")}']
            fixed.append('Adiabatic: Q̇ = 0 W' if name in ('compressor','valve') else 'Intended heat exchange only')
            if name=='compressor':fixed.extend([f'Isentropic efficiency: {sci(lv.eta_s)}',f'Port speed limits: {sci(lv.V_in_max,"m/s")} — {sci(lv.V_out_max,"m/s")}'])
            elif name=='condenser':fixed.extend([f'Outlet subcooling: {sci(lv.subcool,"K")}',f'Outlet area: {sci(lv.A3,"m²")}'])
            elif name=='valve':fixed.extend([f'Inlet area: {sci(lv.A3,"m²")}',f'Outlet area: {sci(lv.A4,"m²")}'])
            else:fixed.extend([f'Inlet area: {sci(lv.A4,"m²")}',f'Each package fixes a rated heat-transfer rate'])
            controls={'compressor':['Inlet area [m²]','Outlet area [m²]','Mass flow [kg/s] is under Global controls'],
                      'condenser':['Condensing temperature [K]'], 'valve':['Pressure drop [kPa]'],
                      'evaporator':['Small / medium / large capacity package','Rated cooling and game cost appear in controls']}[name]
            self.fixed.configure(text='\n'.join('• '+v for v in fixed));self.control.configure(text='\n'.join('• '+v for v in controls))
            self.caption.configure(text='This same animated cutaway appears on double-click. Red heat arrows enter the refrigerant; blue arrows leave. Work arrows are purple.')
    def animate(self):
        if self.closed:return
        cv=self.canvas;cv.delete('all');w=max(320,cv.winfo_width());h=max(200,cv.winfo_height());app=self.app
        if 1<=self.page<=4:
            name=tuple(NAMES)[self.page-1]
            component(cv,name,12,16,w-24,h-32,app.clock,app.c,detail=True,selected=True)
        else:
            cv.create_rectangle(w*.16,15,w*.84,h-16,fill='#d9ece3',outline='#8ea99a',width=3)
            cv.create_rectangle(w*.19,25,w*.81,h-26,fill='#f8fcf6',outline='#b5cdbf')
            for y in (.38,.69):cv.create_line(w*.21,h*y,w*.79,h*y,fill='#abcbbb',width=4)
            food_character(cv,'turkey',w*.5,h*.25,.8)
            food_character(cv,'soup',w*.37,h*.55,.65)
            food_character(cv,'produce',w*.65,h*.55,.65)
            food_character(cv,'drinks',w*.5,h*.83,.65)
        self.job=self.win.after(50,self.animate)
    def close(self):
        if self.closed:return
        self.closed=True
        if self.job:self.win.after_cancel(self.job)
        self.win.grab_release();self.win.destroy();self.shade.destroy();self.app.intro=None
        if self.was_running and self.app.run is self.previous_run and self.app.phase in ('base','reserve'):self.app.running=True

def show_startup(app):
    if getattr(app,'intro',None):app.intro.win.lift();return
    app.intro=Startup(app)
