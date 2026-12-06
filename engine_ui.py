"""Shared Tk controls, food-cabinet interaction and first-law highlighting.
The screen/round controller lives in main.py; these helpers do not launch a UI.
"""
import math
import sys
import tkinter as tk
import webbrowser
from tkinter import ttk,messagebox
from dataclasses import replace
from levels import design_for,equipment_cost
from food import FoodRun
from display import sci,parse_number
from visuals import food_character,NAMES,INK,MUTED,MINT,RED,BLUE,PURPLE,CREAM,LINE

FONT='Segoe UI' if sys.platform=='win32' else 'Arial'

FDA_CODE='https://www.fda.gov/media/164194/download'
FDA_HOME='https://www.fda.gov/food/people-risk-foodborne-illness/tips-chill-food-food-safety-moms-be'
HELP={
 'm_dot':('Mass flow rate','kg/s','global','ṁ is the same at all four states. Flow changes velocities and each kilogram’s required energy change.'),
 'A_in':('Inlet area','m²','compressor','A → V = ṁv/A → V²/2. A larger inlet reduces inlet velocity for the same flow and state.'),
 'A_out':('Outlet area','m²','compressor','A → V = ṁv/A → V²/2. A larger outlet reduces outlet velocity for the same flow and state.'),
 'T_cond':('Condensing temperature','K','condenser','Changes high-side pressure and enthalpies. Watch states 2 and 3 on both diagrams.'),
 'dP_valve':('Valve pressure drop','kPa','valve','Changes low-side pressure, phase and enthalpy/velocity changes. Watch states 4 and 1.'),
 'capacity':('Capacity package','W','evaporator','Rated evaporator Q in is fixed by the selected package. Larger packages cost more game credits.')}

class DashboardTools:
    def equation_widget(self,parent):
        t=tk.Text(parent,height=1,wrap='none',bg='#eff5f1',fg=INK,font=(FONT,12),relief='flat',padx=10,pady=10,highlightthickness=0)
        for name,color in (('Q',RED),('W',PURPLE),('ṁ',MINT),('h','#b78034'),('KE','#4c91b2'),('PE','#879844')):
            t.tag_configure(name,foreground=color,font=(FONT,12,'bold'))
        t.tag_configure('active',background='#fce5a6',font=(FONT,12,'bold'))
        parts=[('Q̇','Q'),(' − ',None),('Ẇ','W'),(' = ',None),('ṁ','ṁ'),(' [ ',None),('h_out − h_in','h'),(' + ',None),('(V_out² − V_in²)/2','KE'),(' + ',None),('g(z_out − z_in)','PE'),(' ]',None)]
        for text,tag in parts:t.insert('end',text,tag or ())
        t.configure(state='disabled');return t

    def highlight_law(self,widget):
        widget.configure(state='normal');widget.tag_remove('active','1.0','end')
        tags={'m_dot':('ṁ','h','KE','PE'),'A_in':('KE',),'A_out':('KE',),'T_cond':('h',),'dP_valve':('h','KE'),'capacity':('Q',)}.get(self.selected_key,())
        for tag in tags:
            ranges=widget.tag_ranges(tag)
            for a,b in zip(ranges[::2],ranges[1::2]):widget.tag_add('active',a,b)
        widget.configure(state='disabled')

    def reset(self):
        if self.run is not None:return
        try:
            self.close_focus();self.p=design_for(self.lv);self.capacity.set(self.p.capacity)
            self.slots=[2,3,4,5][:len(self.specs)];self.initial_slots=list(self.slots)
            self.selected=None;self.selected_key=None
            self.make_controls();self.recompute()
        except Exception as e:
            self.status.set(str(e));messagebox.showerror('Model / dependencies',str(e))

    def slider_change(self,key):
        if self.run is not None:return
        self.controls[key]['text'].set(sci(self.controls[key]['value'].get()))
        self.select_control(key,plot=False)
        if self.pending:self.root.after_cancel(self.pending)
        self.pending=self.root.after(200,self.recompute)

    def apply_entry(self,key):
        if self.run is not None:return
        try:
            spec=self.controls[key]
            if spec['text'].get()==sci(spec['value'].get()):return
            v=parse_number(spec['text'].get())
            if not math.isfinite(v) or not spec['lo']<=v<=spec['hi']:
                raise ValueError(f'Use {sci(spec["lo"])} to {sci(spec["hi"])} {HELP[key][1]}.')
            spec['value'].set(v);spec['text'].set(sci(v));self.recompute()
        except (ValueError,OverflowError) as e:self.status.set('Check '+HELP[key][0].lower()+': '+str(e))

    def select_control(self,key,plot=True):
        self.selected_key=key;name=HELP[key][2];self.selected=None if name=='global' else name
        self.highlight_law(self.eq);self.linkhint.config(text=self.current_hint())
        if self.focuswin and self.focuswin.winfo_exists():self.highlight_law(self.detail_eq)
        if plot:self.update_plot()

    def current_hint(self):
        return HELP[self.selected_key][3] if self.selected_key else 'Click a component for controls. Double-click to look inside.'

    def capacity_change(self):
        self.select_control('capacity');self.recompute()

    def read_params(self):
        v={k:s['value'].get() for k,s in self.controls.items()}
        return replace(self.p,m_dot=v['m_dot'],A_in=v['A_in'],A_out=v['A_out'],T_cond=v['T_cond'],dP_valve=v['dP_valve']*1000,capacity=self.capacity.get())

    def hit_component(self,event):
        for name,(x,y,xx,yy) in getattr(self,'boxes',{}).items():
            if x<=event.x<=xx and y<=event.y<=yy:return name
        return None

    def click_component(self,event):
        name=self.hit_component(event)
        if name:
            if self.open_name!=name:self.open_group(name)
            else:self.selected=name

    def component_hover(self,event):
        name=self.hit_component(event)
        purpose={'compressor':'Work input raises vapor pressure.','condenser':'Refrigerant releases heat to the room.','valve':'A restriction lowers refrigerant pressure.','evaporator':'Refrigerant absorbs heat from the food cabinet.'}
        self.canvas.configure(cursor='hand2' if name else '')
        self.linkhint.configure(text=(NAMES[name]+': '+purpose[name]) if name else self.current_hint())

    def close_focus(self):
        if self.focuswin and self.focuswin.winfo_exists():self.focuswin.destroy()
        self.focuswin=None;self.focus=None
        self.widgets=[(w,s) for w,s in self.widgets if w.winfo_exists()]

    def zones(self):return tuple(self.slot_zone(s) for s in self.slots)

    @staticmethod
    def slot_zone(slot):return 'boost' if slot<2 else 'normal' if slot<6 else 'door' if slot<8 else 'blocked'

    def food_status(self,j):
        spec=self.specs[j];f=self.run.foods[j] if self.run else None
        if not f:return 1.,'Ready to cool','happy',False
        if f.failed:return 0.,'Deadline missed','sad',False
        if f.reach5 is not None:return 1.,'✓ Cooling complete','happy',True
        if getattr(self,'lesson_level',None) in (1,2):
            target=278.15
            initial=max(1.,f.mass*spec.cp*(spec.T_initial-target))
            remaining=max(0.,f.mass*spec.cp*(f.T-target))
            progress=max(0.,min(1.,1.-remaining/initial))
            elapsed=self.run.time/max(1.,self.lv.duration)
            behind=progress+0.08<elapsed
            mood='sad' if elapsed>.75 and behind else 'worried' if behind else 'happy'
            return progress,f'{remaining/1000:.0f} kJ left',mood,False
        if spec.cooked and f.start57 is not None:
            deadline=f.start57+(7200 if f.reach21 is None else 21600)
            span=7200 if f.reach21 is None else 21600
            label='To '+sci(294.15 if f.reach21 is None else 278.15,'K')
        else:deadline=self.lv.duration;span=self.lv.duration;label='To '+sci(278.15,'K')
        remaining=max(0.,deadline-self.run.time);fraction=min(1.,remaining/span)
        return fraction,f'{remaining/3600:.2f} h left',('sad' if fraction<.12 else 'worried' if fraction<.35 else 'happy'),False

    def draw_food(self):
        if not hasattr(self,'specs'):return
        cv=self.foodcanvas;cv.delete('all');w,h,slots=self.food_geometry()
        cv.create_rectangle(3,3,w-3,h-3,fill='#d7eae5',outline='#8ca9a1',width=3)
        cv.create_rectangle(14,13,w-14,h-14,fill='#f6fcf9',outline='#b9d2c8',width=2)
        cv.create_text(25,29,text='OPEN FRIDGE',anchor='w',fill=INK,font=(FONT,11,'bold'))
        cv.create_text(25,49,text=f'Cabinet target {sci(self.lv.T_cabinet,"K")}',anchor='w',fill=MUTED,font=(FONT,9))
        labels=[(h*.145,'COOLING SPOTS • faster airflow'),(h*.355,'MAIN SHELVES • normal cooling'),(h*.78,'DOOR SHELVES • slower cooling')]
        for y,text in labels:cv.create_text(w/2,y,text=text,fill='#438b79' if 'SPOTS' in text else MUTED,font=(FONT,9,'bold'))
        for y in (h*.32,h*.53,h*.73,h*.94):cv.create_line(22,y,w-22,y,fill='#b3cdc4',width=5)
        # Explicit vent and obstruction target, visible during dragging.
        vx,vy=slots[8];cv.create_rectangle(vx-27,vy-12,vx+27,vy+12,fill='#d8e9e8',outline='#91b4aa')
        for k in range(4):cv.create_line(vx-18,vy-7+k*4,vx+18,vy-7+k*4,fill='#77a99a')
        cv.create_text(vx,vy,text='VENT',fill=INK,font=(FONT,8,'bold'))
        for slot in (0,1):
            x,y=slots[slot]
            cv.create_rectangle(x-54,y-40,x+54,y+58,fill='#e1f4ec',outline='#b2d7ca',dash=(3,3))
            for k in range(3):
                yy=y-32+k*8;xx=x-35+(self.clock*15+k*5)%40
                cv.create_line(xx,yy,xx+20,yy,fill='#8dc6b6',arrow='last')
        if self.drag is not None:
            for slot,(x,y) in slots.items():
                if slot not in self.slots or slot==self.slots[self.drag]:
                    cv.create_oval(x-12,y-12,x+12,y+12,outline=MINT if slot!=8 else RED,width=2,dash=(2,3))
        self.food_boxes={}
        for j,spec in enumerate(self.specs):
            x,y=slots[self.slots[j]]
            if self.drag==j and self.dragxy:x,y=self.dragxy
            fraction,label,mood,complete=self.food_status(j);f=self.run.foods[j] if self.run else None
            failed=bool(f and f.failed)
            food_character(cv,spec.name,x,y-5,.78 if self.slots[j]!=8 else .5,mood,failed,decline=(1-fraction) if self.run and not complete else 0.)
            name=spec.name.replace('Cooked ','')
            cv.create_text(x,y+29,text=name,fill=INK,font=(FONT,9,'bold'))
            T=f.T if f else spec.T_initial
            cv.create_text(x,y+42,text=sci(T,'K'),fill=MUTED,font=(FONT,8))
            color=RED if failed else MINT if complete or self.run is None else '#e4b65c' if fraction<.35 else '#74b4c3'
            cv.create_rectangle(x-49,y+51,x+49,y+58,fill='#e0e8e4',outline='')
            cv.create_rectangle(x-49,y+51,x-49+98*fraction,y+58,fill=color,outline='')
            cv.create_text(x,y+68,text=label,fill=color if failed else MUTED,font=(FONT,8,'bold'))
            self.food_boxes[j]=(x-50,y-35,x+50,y+76)
        if 8 in self.slots:
            cv.create_text(w/2,h-18,text='Vent blocked! Move this food to a shelf.',fill=RED,font=(FONT,9,'bold'))

    def hit_food(self,event):
        for j,(x,y,xx,yy) in reversed(list(getattr(self,'food_boxes',{}).items())):
            if x<=event.x<=xx and y<=event.y<=yy:return j
        return None

    def food_press(self,event):
        self.hide_tip()
        if self.phase in ('reserve','done') or self.future:return
        self.drag=self.hit_food(event)
        if self.drag is not None:self.dragxy=(event.x,event.y)

    def food_drag(self,event):
        if self.drag is not None:self.dragxy=(event.x,event.y)

    def food_release(self,event):
        if self.drag is None:return
        _,_,slots=self.food_geometry();j=self.drag
        slot=min(slots,key=lambda s:math.hypot(slots[s][0]-event.x,slots[s][1]-event.y))
        if slot not in self.slots or slot==self.slots[j]:
            self.slots[j]=slot
            if self.run:self.run.move(j,self.slot_zone(slot))
            else:self.initial_slots=list(self.slots)
            self.status.set('Vent blocked: airflow is reduced. Move the food to a shelf.' if slot==8 else 'Placement updated. Deadlines and elapsed time are unchanged.')
        self.drag=None;self.dragxy=None

    def food_hover(self,event):
        if self.drag is not None:return
        j=self.hit_food(event);self.foodcanvas.configure(cursor='hand2' if j is not None else '')
        if j==self.hovered:return
        if j is None and self.tooltip:
            self.defer_hide_tip();return
        self.hide_tip();self.hovered=j
        if j is not None:self.tip_job=self.root.after(450,lambda:self.show_tip(j))

    def defer_hide_tip(self):
        self.root.after(200,self.hide_tip_unless_inside)

    def hide_tip_unless_inside(self):
        if self.tooltip and self.tooltip.winfo_exists():
            x,y=self.root.winfo_pointerxy();tip=self.tooltip
            if tip.winfo_rootx()<=x<=tip.winfo_rootx()+tip.winfo_width() and tip.winfo_rooty()<=y<=tip.winfo_rooty()+tip.winfo_height():return
        self.hide_tip()

    def hide_tip(self):
        if getattr(self,'tip_job',None):self.root.after_cancel(self.tip_job);self.tip_job=None
        if self.tooltip and self.tooltip.winfo_exists():self.tooltip.destroy()
        self.tooltip=None;self.hovered=None

    def show_tip(self,j):
        self.tip_job=None
        if self.drag is not None:return
        self.hide_tip();self.hovered=j
        spec=self.specs[j];f=self.run.foods[j] if self.run else None
        T=f.T if f else spec.T_initial
        tip=tk.Toplevel(self.root);self.tooltip=tip;tip.overrideredirect(True);tip.configure(bg='#e5eee6')
        x=min(self.root.winfo_screenwidth()-380,self.foodcanvas.winfo_rootx()+70);y=min(self.root.winfo_screenheight()-350,self.foodcanvas.winfo_rooty()+80)
        tip.geometry(f'+{max(0,x)}+{max(0,y)}')
        frame=ttk.Frame(tip,padding=12);frame.pack(fill='both')
        ttk.Label(frame,text=spec.name,font=(FONT,13,'bold')).pack(anchor='w')
        ttk.Label(frame,text=f'Current temperature: {sci(T,"K")}\nMass: {sci(f.mass if f else spec.mass,"kg")}',wraplength=335).pack(anchor='w',pady=5)
        target=278.15;mass=f.mass if f else spec.mass
        initial=max(1.,mass*spec.cp*(spec.T_initial-target));remaining=max(0.,mass*spec.cp*(T-target));progress=max(0.,min(1.,1.-remaining/initial))
        ttk.Label(frame,text=f'Cooling target: {sci(target,"K")}\nThermal energy still to remove: {remaining/1000:.0f} kJ',wraplength=335,justify='left').pack(anchor='w',pady=(4,6))
        ttk.Progressbar(frame,maximum=1.,value=progress,length=320).pack(fill='x')
        ttk.Label(frame,text=f'{100*progress:.0f}% of required cooling completed',foreground=MUTED).pack(anchor='w',pady=(3,7))
        ttk.Label(frame,text='The refrigerator must carry this thermal energy away from the food before the round ends.',wraplength=335,justify='left').pack(anchor='w')
        if f:
            _,status,_,_=self.food_status(j);ttk.Label(frame,text='Status: '+status,wraplength=335,font=(FONT,10,'bold')).pack(anchor='w',pady=6)
        tip.bind('<Leave>',lambda e:self.defer_hide_tip())

    def lock(self,locked):
        alive=[]
        for w,normal in self.widgets:
            if w.winfo_exists():w.configure(state='disabled' if locked else normal);alive.append((w,normal))
        self.widgets=alive;self.kindbox.configure(state='disabled' if locked else 'readonly')
        self.testbutton.configure(state='disabled' if locked else 'normal')

    def start_run(self):
        if self.run is not None:return
        # Commit visible typed values before locking the design.
        for key in self.controls:
            try:
                spec=self.controls[key]
                if spec['text'].get()==sci(spec['value'].get()):continue
                v=parse_number(spec['text'].get())
                if not math.isfinite(v) or not spec['lo']<=v<=spec['hi']:raise ValueError('out of bounds')
                spec['value'].set(v)
            except (ValueError,OverflowError):self.status.set('Check the typed value for '+HELP[key][0]+'.');return
        self.recompute()
        if not self.c.ok:self.status.set('Revise the cycle warnings before testing.');return
        if equipment_cost(self.p,self.lv)['total']>self.lv.budget:self.status.set('Bring the design within budget before testing.');return
        self.initial_slots=list(self.slots)
        self.run=FoodRun(self.lv,self.c,self.specs,initial_zones=self.zones());self.base_run=self.run
        self.phase='base';self.running=True;self.lock(True);self.hide_tip();self.results.configure(text='')
        if self.controls_open:self.toggle_controls()
        self.status.set('Testing! You may move food, including while paused. Settings stay fixed.')

    def save_design(self):
        if self.run is None:
            self.saved=(self.read_params(),tuple(self.slots));self.status.set('Design and food layout saved for this session.')

    def restore_design(self):
        if self.run is not None or self.saved is None:return
        self.p,slots=self.saved;self.slots=list(slots);self.capacity.set(self.p.capacity)
        values={'m_dot':self.p.m_dot,'A_in':self.p.A_in,'A_out':self.p.A_out,'T_cond':self.p.T_cond,'dP_valve':self.p.dP_valve/1000}
        for key,v in values.items():self.controls[key]['value'].set(v);self.controls[key]['text'].set(sci(v))
        self.recompute()

    def reference_notes(self):
        win=tk.Toplevel(self.root);win.title('Your refrigerator mission');win.geometry('720x620');win.configure(bg=CREAM)
        ttk.Label(win,text='A fridge for your '+self.level_kind,font=(FONT,19,'bold'),padding=16).pack(anchor='w')
        text=tk.Text(win,wrap='word',bg=CREAM,fg=INK,font=(FONT,11),padx=18,pady=10,relief='flat');text.pack(fill='both',expand=True)
        body=f'You have {self.lv.budget:.0f} game credits to design a refrigerator that cools your food crew within six simulated hours.\n\nRoom: {sci(self.lv.T_ambient,"K")}\nCabinet: {sci(self.lv.T_cabinet,"K")}\n\n'
        body+='\n'.join(f'• {s.name}: {sci(s.mass,"kg")} at {sci(s.T_initial,"K")}' for s in self.specs)
        body+='\n\nDESIGN: time is paused. Open one control group at a time. Click a component for controls; double-click to look inside. Yellow equation highlights follow the selected control.\n\nTEST: settings lock; food cools. Pause or move food to the labeled cooling spots. Clear the vent. Cooling spots redistribute finite cooling capacity.\n\nRETRY: food and time reset. No attempt penalties. Your fixed scenario and budget stay the same.\n\nCooked-food benchmark: 3.301 × 10² K → 2.941 × 10² K within two hours; 2.781 × 10² K or below within six hours total, measured from 3.301 × 10² K. FDA Food Code §3-501.14; an educational benchmark in the home level. Hover food for sources. Produce/drinks use a separate game cooling target. Turkey represents shallow containers of portions.\n\nScore = 100 × (refrigerator COP / Carnot COP) × min(cooling reserve, 2). Budget, cycle constraints and food deadlines must pass first. Reserve tests replay your food-placement timeline.\n\nRelative motion illustrates computed endpoints. Internal phase and velocity patterns are not a solved flow field. Food faces indicate game status, not a microbial safety prediction.'
        text.insert('1.0',body);text.configure(state='disabled')
        ttk.Button(win,text='Let’s design',command=win.destroy).pack(pady=12)

