import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from core import cv, np, HERE, read, validate, image
import human, studio, movie
from studio_palette import draw_palette, _selection

class StudioTests(unittest.TestCase):
    def test_panel_and_color(self):
        p=np.zeros((360,640,3),np.uint8);q=p.copy()
        draw_palette(p,(255,0,0),(0,0,255),.5,"base",[],0.)
        np.testing.assert_array_equal(q,p)
        draw_palette(p,(201,0,42),(10,88,255),1.,"base",[(1,2,3)],side="right")
        self.assertTrue(p[:,530:].any());self.assertFalse(p[:,:500].any())
        red=_selection((250,0,10),(250,10,0),.5)
        self.assertLess(min(red[0],1-red[0]),.01)
        for w,h in [(20,60),(54,30),(600,530)]:
            draw_palette(np.zeros((h,w,3),np.uint8),(90,60,25),(0,0,0),1.,"shadow",[])

    def test_stage_alpha(self):
        self.assertAlmostEqual(studio.guide_alpha(2,.2,.17)[1],.17)
        self.assertEqual(studio.guide_alpha(2,.99,.17)[1],0.)
        self.assertLess(studio.guide_alpha(1,.97,.17)[1],studio.guide_alpha(1,.8,.17)[1])

    def test_reject_invalid(self):
        for key,value in [('side','center'),('revisions',9),('rotation',3),('angle_limit',107),('rough_opacity',.9)]:
            p=read(HERE.parent/'assets/plan.json');p['studio'][key]=value
            with self.assertRaises(ValueError):validate(p)

    def test_replay(self):
        p=read(HERE.parent/'assets/plan.json');p.update(real_artist=True,humanize=False,long_edge=320,seconds=45,mode='balanced')
        p['basis']=[256,320];p['loose']=[f'M 72 {y} Q 112 {y+23} 183 {y}' for y in range(25,289,20)]
        validate(p);im=np.full((320,256,3),238,np.uint8)
        cv.rectangle(im,(30,21),(220,289),(189,80,70),-1)
        cv.rectangle(im,(32,23),(218,287),(25,24,34),3)
        for i in range(5):cv.line(im,(44,60+35*i),(207,90+35*i),(28,28,35),3)
        with tempfile.TemporaryDirectory() as t:
            d=Path(t);human.prepare(im,p,d);render=movie.make_scene(d,im,p)
            ops=read(d/'studio.json')['events']
            trials=[e for e in ops if e['op']=='trial']
            self.assertTrue(trials)
            t=next(e for e in trials if e['stage']==1)
            def at(u):return render((u+1.e-7)/p['seconds'],clean=True)
            a=at(t['start_s']);b=at(t['lift_s']);c=at((t['undo_s']+t['end_s'])/2)
            self.assertTrue((a!=b).any());np.testing.assert_array_equal(a,c)
            np.testing.assert_array_equal(b,at(t['lift_s']))
            self.assertTrue((c!=at(t['retry_end_s'])).any())
            for e in ops:
                if e['op']=='mix':
                    u,v=e['start_s'],e['end_s']
                    np.testing.assert_array_equal(at(u+.18*(v-u)),at(u+.92*(v-u)))
            self.assertTrue(any(e['op']=='rotate' for e in ops))
            np.testing.assert_array_equal(render(.98),im)
            self.assertFalse((render(0)<240).any())
            np.testing.assert_array_equal(render(.99),image(d/'finish.png'))
            self.assertTrue(all(row['mixed_frames']==0 for row in read(d/'process.json') if 'mixed_frames' in row))

    def test_small_budget_and_mode(self):
        p=read(HERE.parent/'assets/plan.json');p.pop('real_artist');p.pop('studio');validate(p)
        self.assertFalse(p['real_artist']);self.assertFalse(p['humanize'])
        for mode in ("exact","balanced","diffusion"):
            p.update(mode=mode,real_artist=True);validate(p);self.assertFalse(p['humanize'])
            p['studio'].update(revisions=0,rotation=False,palette=False)
            q=np.array([[25,20,1],[120,80,2],[178,143,1]])
            sched=human.timing([('ink',0,q,1.)]*3);log=[]
            studio.stage_events(2,sched,human.human_plan(p),log,None,None,{0:dict(role='body')},(240,250))
            self.assertFalse(log)
