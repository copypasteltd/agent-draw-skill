import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from core import np, cv, validate, read, HERE
from ink import vectorize, rasterize
from strokes import timing, Replay
from painting import apply, plan_pass

class StrokeTests(unittest.TestCase):
    def test_gap(self):
        z=np.zeros((48,48),np.uint8)
        a=[('ink',0,np.array([[2,y,.8],[38,y,2]]),12) for y in (5,38)]
        s=timing(a);r=Replay(2,s,z)
        r.advance(s[0][0,1]);before=r.mask.copy()
        self.assertIsNone(r.advance((s[0][0,1]+s[0][1,0])/2))
        np.testing.assert_array_equal(before,r.mask)
        r.advance(1);self.assertFalse(r.mask[15:23].any())
        np.testing.assert_array_equal(r.mask,rasterize([v[2] for v in a],z.shape))

    def test_disconnected_fill(self):
        z=np.zeros((12,20),np.uint8);z[:,10]=1;m=np.zeros_like(z)
        apply(m,z,'fill',0,np.array([[4,7,1]]),0)
        self.assertTrue((m[:,:10]==255).all());self.assertFalse(m[:,10:].any())

    def test_sweeps(self):
        rng=np.random.default_rng(91);z=np.zeros((64,96),np.uint8);z[:,48:]=1
        a=rng.integers(0,255,(*z.shape,3),dtype=np.uint8);b=255-a
        for stage in range(4):
            actions=plan_pass(z,[1,0],a,b,rng,stage);r=Replay(stage+3,timing(actions),z)
            for t in np.linspace(0,1,71):r.advance(t)
            self.assertTrue((r.mask==255).all())

    def test_single_line(self):
        rgb=np.full((120,180,3),255,np.uint8)
        cv.line(rgb,(10,60),(160,60),(0,0,0),3)
        paths=vectorize(rgb,{})
        self.assertEqual(len(paths),1)
        self.assertGreater(np.ptp(paths[0][:,2]),.1)

    def test_mode(self):
        p=read(HERE.parent/'assets'/'plan.json');validate(p)
        self.assertEqual((p['mode'],p['finish']),('balanced','source'))
        p.pop('mode');validate(p);self.assertEqual(p['mode'],'diffusion')
        p.pop('mode');p.pop('finish');validate(p);self.assertEqual(p['mode'],'exact')
        p['ink_detail']=0
        with self.assertRaises(ValueError):validate(p)

    def test_sweep_progress(self):
        from balanced import sweeps
        z=np.zeros((100,150),np.uint8);a=np.zeros((100,150,3),np.uint8)
        times,_=sweeps(z,[0],a,255-a,np.random.default_rng(42),0)
        counts=np.histogram(times,bins=30,range=(0,1))[0]
        self.assertGreater(counts.min(),300)
        self.assertLess(counts.max(),650)

    def test_unknown_mode(self):
        p=read(HERE.parent/'assets'/'plan.json');p['mode']='unknown'
        with self.assertRaises(ValueError):validate(p)
