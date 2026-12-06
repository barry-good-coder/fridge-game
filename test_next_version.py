"""Control-volume, parcel synchronization and diagram regression checks."""
import unittest
from dataclasses import replace
import thermo
import mock_fluid as toy
from levels import make_level,design_for
from control_volume import balance,contiguous,choices
from tracer import Parcel,sample_paths,path_point


def graphic_backend(out,n1,v1,n2,v2,fluid):
    if out=='Tmin':return 200.
    if out=='Tcrit':return toy.Tc
    d={n1:v1,n2:v2}
    if 'T' in d and 'S' in d:
        T,s=d['T'],d['S'];x=(s-toy.sf(T))/(toy.sg(T)-toy.sf(T))
        if out=='P':return toy.Psat(T)
        if out=='H':return toy.hf(T)+x*toy.hfg(T)
    return toy.props(out,n1,v1,n2,v2,fluid)

class VersionTests(unittest.TestCase):
    def setUp(self):
        self.old=thermo._backend;thermo.set_backend(graphic_backend)
        self.lv,self.foods=make_level();self.p=design_for(self.lv);self.c=thermo.solve_cycle(self.p,self.lv)
    def tearDown(self):thermo.set_backend(self.old)
    def test_all_adjacent_control_volumes_close(self):
        for group in choices():
            with self.subTest(group=group):
                self.assertTrue(contiguous(group));b=balance(self.c,group)
                self.assertAlmostEqual(b.residual,0.,places=5)
                if len(group)<4:
                    a,o=self.c.states[b.inlet],self.c.states[b.outlet]
                    self.assertAlmostEqual(b.Q-b.W,self.c.m_dot*(o.total_h-a.total_h),places=5)
                else:
                    self.assertIsNone(b.inlet);self.assertIsNone(b.outlet)
                    for v in (b.enthalpy,b.kinetic,b.potential):self.assertAlmostEqual(v,0.,places=8)
    def test_nonadjacent_or_repeated_devices_rejected(self):
        for group in ((),('compressor','valve'),('compressor','compressor'),('missing',)):
            self.assertFalse(contiguous(group))
            with self.assertRaises(ValueError):balance(self.c,group)
    def test_wraparound_group_uses_correct_boundaries(self):
        b=balance(self.c,('evaporator','compressor'))
        self.assertEqual((b.inlet,b.outlet),(4,2))
    def test_paths_share_exact_connection_states(self):
        paths=sample_paths(self.c,self.lv)
        for j,(i,o) in enumerate(((1,2),(2,3),(3,4),(4,1))):
            self.assertAlmostEqual(paths[j][0][1],self.c.states[i].P,places=5)
            self.assertAlmostEqual(paths[j][-1][2],self.c.states[o].h,places=7)
            self.assertAlmostEqual(paths[j][-1][3],paths[(j+1)%4][0][3],places=7)
            self.assertAlmostEqual(paths[j][-1][4],paths[(j+1)%4][0][4],places=7)
            self.assertEqual(path_point(paths,j,0),paths[j][0])
    def test_pause_and_one_lap_do_not_change_physics(self):
        parcel=Parcel(paused=True);parcel.advance(100,self.c);self.assertEqual(parcel.fraction,0.)
        parcel.follow_lap();parcel.advance(100,self.c)
        self.assertTrue(parcel.paused);self.assertEqual(parcel.laps,1);self.assertEqual(parcel.device,0);self.assertEqual(parcel.fraction,0.)
        self.assertEqual(self.c.m_dot,self.p.m_dot)
    def test_animation_independent_of_frame_subdivision(self):
        a,b=Parcel(),Parcel();a.advance(7.5,self.c)
        for _ in range(150):b.advance(.05,self.c)
        self.assertEqual(a.device,b.device);self.assertAlmostEqual(a.fraction,b.fraction,places=10)
    def test_device_replay_stays_in_device(self):
        parcel=Parcel(device=2,loop_device=2);parcel.advance(60,self.c)
        self.assertEqual(parcel.device,2);self.assertEqual(parcel.laps,0)
    def test_velocity_profile_is_monotonic_and_handles_equal_ports(self):
        parcel=Parcel()
        values=[]
        for fraction in (0.,.1,.4,.7,1.):parcel.fraction=fraction;values.append(parcel.position(self.c))
        self.assertEqual(values,sorted(values));self.assertAlmostEqual(values[0],0);self.assertAlmostEqual(values[-1],1)
        equal=replace(self.c,states={k:replace(s,V=3.) for k,s in self.c.states.items()})
        parcel.fraction=.25;self.assertAlmostEqual(parcel.position(equal),.25)
    def test_schematic_paths_join_without_teleporting(self):
        from visuals import loop_geometry,parcel_on_loop
        boxes,pipes=loop_geometry(700,330)
        for j in range(4):
            end=parcel_on_loop(boxes,pipes,j,1.)
            beginning=parcel_on_loop(boxes,pipes,(j+1)%4,0.)
            for a,b in zip(end,beginning):self.assertAlmostEqual(a,b,places=10)
    def test_two_plot_faces_share_thermodynamic_point(self):
        from plots import cycle_figure,add_parcel_markers,move_parcel_markers
        paths=sample_paths(self.c,self.lv);fig=cycle_figure(self.c,self.lv,('evaporator','compressor'),paths)
        markers=add_parcel_markers(fig);point=path_point(paths,1,.4);move_parcel_markers(markers,point)
        self.assertEqual(markers[0].xy,(point[4]/1000,point[3]))
        self.assertEqual(markers[1].xy,(point[2]/1000,point[1]/1000))
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        canvas=FigureCanvasAgg(fig);canvas.draw()
        for marker in markers:
            box=marker.get_window_extent(canvas.get_renderer())
            expected=marker.axes.transData.transform(marker.xy)
            self.assertAlmostEqual((box.x0+box.x1)/2,expected[0],places=5)
            self.assertAlmostEqual((box.y0+box.y1)/2,expected[1],places=5)
        move_parcel_markers(markers,None);self.assertTrue(all(not m.get_visible() for m in markers))
    def test_default_scenarios_have_only_intended_heat_transfer(self):
        for kind in ('home','restaurant'):
            lv,_=make_level(kind);c=thermo.solve_cycle(design_for(lv),lv)
            self.assertTrue(c.ok,c.messages);self.assertEqual(c.balances['compressor'].Q,0.);self.assertEqual(c.balances['valve'].Q,0.)

if __name__=='__main__':unittest.main(verbosity=2)
