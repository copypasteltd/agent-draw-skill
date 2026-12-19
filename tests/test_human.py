"""Small, original fixtures exercise time, color and file contracts."""
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from core import HERE, cv, image, np, read, validate
from human import PaintReplay, frame_batches, prepare, scene, human_plan
from subjects import resolve, ordered

def example():
    p = read(HERE.parent / 'assets' / 'plan.json')
    p.update(humanize=True, basis=[256, 256], long_edge=256, seconds=30, fps=24, cursor=False,
             regions=[dict(name='body', box=[34, 34, 212, 212]),dict(name='pin', ellipse=[88, 88, 142, 142])],
             parts=[dict(name='body', subject='a', material='cloth',role='body',base='#AB3544'),
                    dict(name='pin', subject='a', material='metal',role='ornament',after=['body'],base='#E1CF44')])
    return p

class PainterTests(unittest.TestCase):
    def test_dependency(self):
        p=example();validate(p)
        z=np.array([[0,1,2]],dtype=np.uint8)
        parts=resolve(p,z)
        sw={i:{'base':[3,5,8]} for i in parts}
        self.assertEqual(ordered(parts,[2,1,0],sw,'base'), [1,2,0])
        p['parts'][0]['after']=['pin']
        with self.assertRaises(ValueError):validate(p)

    def test_old_schema(self):
        p=example();del p['humanize'],p['parts'];validate(p)
        self.assertFalse(p['humanize'])
        for val in (1, 'false', None):
            p['humanize']=val
            with self.assertRaises(ValueError):validate(p)

    def test_palette_conflict(self):
        p=example();p['parts'][1]['material']='cloth'
        with self.assertRaises(ValueError):validate(p)

    def test_single_pigment_even_with_fractional_frame_start(self):
        colors=[(215,18,7),(13,123,211),(84,184,150)]
        actions=[('brush',i,np.array([[x,12,6] for x in range(4,23)]),2) for i in range(3)]
        for shift in [0.,.01,.3,.8,.999]:
            (spans,points,times),n=frame_batches(actions,colors,16.7,shift)
            occupied={};self.assertEqual(n,3)
            for col,row in zip(colors,spans):
                for tick in np.ceil(shift+16.7*times[int(row[4]):int(row[5])]):
                    self.assertEqual(occupied.setdefault(tick,col),col)
        with self.assertRaises(ValueError):frame_batches(actions,colors,2)

    def test_replay_is_clipped_and_same_under_subdivision(self):
        q=np.array([[1,8,4],[6,8,4],[9,8,4],[11,8,4],[15,8,4]],np.float32)
        acts=[('brush',0,q,2),('brush',1,q[::-1],3)]
        colors=[(100,12,11),(25,190,143)]
        timing,n=frame_batches(acts,colors,36)
        clip=np.zeros((16,16),np.int32);clip[:,8:]=1
        under=np.full((16,16,3),255,np.uint8)
        def make():return PaintReplay(3,timing,clip,np.array(colors),under)
        r=make();r.advance(.3);self.assertTrue(np.all(r.field[:,8:]==255))
        r.advance(1.);other=make()
        for t in np.linspace(0,1,49):other.advance(t)
        np.testing.assert_array_equal(r.field,other.field)
        for x,key in [(5,0),(12,1)]:np.testing.assert_array_equal(r.field[8,x],colors[key])
        self.assertTrue(np.all(under==255))

    def test_real_replay_all_modes(self):
        base=np.full((256,256,3),[180,212,236],np.uint8)
        cv.rectangle(base,(34,34),(212,212),(190,61,77),-1)
        cv.rectangle(base,(40,54),(207,120),(120,37,45),-1)
        cv.rectangle(base,(34,34),(212,212),(12,11,21),2)
        cv.circle(base,(115,115),26,(228,208,73),-1);cv.circle(base,(115,115),26,(31,29,22),2)
        for mode in ('balanced','exact','diffusion'):
            p=example();p['mode']=mode;validate(p)
            with tempfile.TemporaryDirectory() as tmp:
                d=Path(tmp);prepare(base,p,d)
                field=image(d/'underpaint.png');zones=image(d/'regions.png')[:,:,0]
                self.assertTrue((field[zones==1]==[171,53,68]).all())
                self.assertTrue((field[zones==2]==[225,207,68]).all())
                self.assertTrue(all(not a.get('missed',0) for a in read(d/'process.json')))
                events=read(d/'events.json');strokes=[k for k in events if k.get('stage')=='ink']
                self.assertTrue(strokes);self.assertEqual(strokes[0]['region'],'body')
                paint=[k for k in events if k.get('stage')=='base']
                self.assertTrue(paint and all(len(x['rgb'])==3 for x in paint))
                render=scene(d,base,p);cuts=human_plan(p)["cuts"]
                for j,key in enumerate(["line","flat","shadow","deep","light","finish"],2):
                    t=cuts[j]+.999*(cuts[j+1]-cuts[j])
                    self.assertLessEqual(cv.absdiff(render(t,clean=True),image(d/(key+'.png'))).max(),1)
                np.testing.assert_array_equal(render(1.),render(.96))
                early=render(.33);render(.83);np.testing.assert_array_equal(early,render(.33))
