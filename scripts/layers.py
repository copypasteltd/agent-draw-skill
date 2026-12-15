"""Image-dependent ink, palette and pigment passes; no semantic weights."""
from core import cv, np, Image, need, save, dump

def blend(a,b,t):
    if isinstance(t,np.ndarray) and t.ndim==2: t=t[...,None]
    return np.clip(a*(1-t)+b*t+.5,0,255).astype('uint8')

def blur(x,s):
    return cv.GaussianBlur(x,(0,0),s)

def separate(rgb,p,folder,only_ink=False):
    h,w=rgb.shape[:2]
    paper=p['style']=='paper'
    clean=cv.bilateralFilter(rgb,9 if paper else 5,39 if paper else 20,4)
    from ink import vectorize,rasterize
    paths=vectorize(rgb,p);need(paths,'no contours found; review strength and style')
    mask=rasterize(paths,(h,w));a=mask.astype(np.float32)/255
    _,_,stats,_=cv.connectedComponentsWithStats((mask>=40).astype('uint8'))
    areas=stats[1:,4];tiny=areas<=12
    dump(folder/'line-audit.json',dict(strokes=len(paths),islands=len(areas),tiny=int(tiny.sum()),tiny_share=float(areas[tiny].sum()/max(1,areas.sum()))))
    need((a>.15).sum()>25,'too little linework: inspect the image, increase strength or use soft')
    line=blend(255,np.array([41,34,52],np.float32),a)
    save(folder/'line.png',line);save(folder/'ink-alpha.png',a*255)
    if only_ink:return
    gray=cv.cvtColor(clean,cv.COLOR_RGB2GRAY)
    contact=(cv.dilate(mask,disk3:=np.ones((3,3),'uint8'))>32)
    darkstroke=cv.morphologyEx(gray,cv.MORPH_BLACKHAT,cv.getStructuringElement(cv.MORPH_ELLIPSE,(7,7)))>22
    under=cv.inpaint(clean,(contact|darkstroke).astype('uint8'),3,cv.INPAINT_NS)
    under=cv.bilateralFilter(under,11,45,6)
    # Quantize a smoothed, inpainted field, not the ink. Preserve source hue.
    pal=Image.fromarray(under).quantize(colors=p['colors'],method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE)
    ids=cv.medianBlur(np.array(pal),5)
    colors=np.asarray(pal.getpalette(),np.float32).reshape(-1,3)
    field=blur(colors[ids],.7)
    paper=np.array([41,34,52],np.float32)
    flat=blend(field,paper,a)
    luma=cv.cvtColor(under,cv.COLOR_RGB2GRAY).astype('float32')
    residual=blur(luma,12)-luma
    shape=blur(cv.morphologyEx((residual>6).astype('float32'),cv.MORPH_OPEN,disk3),.75)
    dark=blend(np.maximum(0,field-shape[...,None]*[20,19,13]),paper,a)
    light=blend(blend(dark,under,.53),paper,.8*a)
    for name,img in [('flat',flat),('shadow',dark),('light',light)]:save(folder/(name+'.png'),img)
    finish=rgb if p['finish']=='source' else blend(blend(under,clean,.25),paper,.93*a)
    save(folder/'finish.png',finish)
    return paths,clean,ids,[line,flat,dark,light,finish]

def regions(clean,p,labels,out):
    h,w=labels.shape;names=['rest'];z=np.zeros_like(labels)
    if not p['regions']:
        # Proof only: sort a palette by first occurrence, not semantic categories.
        z=labels.copy();names=['pigment-'+str(i) for i in range(256)]
    else:
        scale=np.array([w-1,h-1])/np.array(p['basis'])
        for item in p['regions']:
            key=len(names);names.append(item['name'])
            mode,=set(item)-{'name'}
            q=np.rint(np.array(item[mode]).reshape(-1,2)*scale).astype('int32')
            if mode=='poly':cv.fillPoly(z,[q],key)
            elif mode=='box':cv.rectangle(z,tuple(q[0]),tuple(q[1]),key,-1)
            else:cv.ellipse(z,tuple(q.sum(0)//2),tuple((q[1]-q[0])//2),0,0,360,key,-1)
        k=cv.getStructuringElement(cv.MORPH_ELLIPSE,(7,7))
        seeds=(z.astype('int32')+1);seeds[cv.dilate(z,k)!=cv.erode(z,k)]=0
        cv.watershed(clean.copy(),seeds);z[seeds>0]=seeds[seeds>0]-1
        for i,n in enumerate(names[1:],1):need((z==i).sum()>=4,'region missing or covered by later shapes: '+n)
    lut=np.random.default_rng(876).integers(40,237,(256,3),dtype=np.uint8)
    save(out/'regions.png',z);save(out/'map.png',blend(clean,lut[z],.54))
    keys=list(map(int,np.unique(z)))
    dump(out/'regions.json',{str(i):names[i] for i in keys})
    def order(phase):
        first=[names.index(n) for n in p['order'][phase] if n in names]
        return [i for i in dict.fromkeys(first+keys[1:]+keys[:1]) if i in keys] if 0 in keys else list(dict.fromkeys([i for i in first if i in keys]+keys))
    return z,{k:order(k) for k in ('ink','flat','finish')}
