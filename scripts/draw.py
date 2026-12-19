import argparse, sys
from pathlib import Path
from core import init, validate, need, read, dump, image, size, new_run, sha, cv, sp

def main():
    parser=argparse.ArgumentParser(description='Agent Draw | local speedpaint')
    sub=parser.add_subparsers(dest='cmd',required=True)
    sub.add_parser('doctor')
    for cmd in ('init','line','preview','render','verify'):
        c=sub.add_parser(cmd); c.add_argument('project',type=Path)
        if cmd=='init':
            c.add_argument('source',type=Path)
            for k in ('seconds','fps','long-edge','seed'):c.add_argument('--'+k,type=int)
            c.add_argument('--style',choices=['clean','paper','soft'])
            c.add_argument('--mode',choices=['exact','balanced','diffusion'])
            c.add_argument('--humanize','--拟人笔法',dest='humanize',action='store_true',help='Layered ink and single-pigment passes / 拟人笔法')
            c.add_argument('--real-artist','--真人笔法',dest='real_artist',action='store_true',help='Studio workflow: revisions, mixing, view rotation')
            c.add_argument('--finish',choices=['source','redraw'])
            g=c.add_mutually_exclusive_group();g.add_argument('--audio',type=Path);g.add_argument('--silent',action='store_true')
        elif cmd=='render':c.add_argument('--reviewed',required=True)
        elif cmd=='verify':c.add_argument('movie',type=Path)
    args=parser.parse_args();cmd=args.cmd
    if cmd=='doctor':
        import layers, strokes, movie, score, audit, legacy, balanced, human, pigments, pen_order, subjects
        import studio, studio_palette, studio_history, studio_view
        for tool in ('ffprobe','ffmpeg'):
            print(sp.check_output([tool,'-version']).splitlines()[0].decode())
        enc=sp.check_output(['ffmpeg','-hide_banner','-encoders'])
        need(b'libx264 ' in enc and b' aac ' in enc,'need libx264 + AAC')
        print(sys.version, 'OK');return
    if cmd=='init':return init(args)
    root=args.project.resolve(strict=True);master=root/'master.png';p=read(root/'plan.json');validate(p)
    need(sha(master)==read(root/'source.json')['master'],'master changed: start a new project')
    if cmd=='verify':
        from audit import verify
        movie=args.movie.resolve(strict=True);reference=master
        if movie.parent.parent==root/'runs' and (movie.parent/'finish.png').is_file():
            reference=movie.parent/'finish.png'
            need(sha(reference)==read(movie.parent/'proof.json')['files']['finish.png'],'changed finish')
        target=new_run(root);print(target,flush=True);r=verify(movie,reference,p,target);print('OK',r['mae']);return
    if cmd=='render':
        from movie import encode
        from audit import verify
        import re
        need(re.fullmatch(r'r[0-9]{4}',args.reviewed),'specify reviewed run id, e.g. r0001')
        folder=(root/'runs'/args.reviewed).resolve(strict=True)
        need(folder.parent.parent==root and folder.name==args.reviewed,'invalid run location')
        info=read(folder/'proof.json')
        need(sha(folder/'plan.json')==info['files']['plan.json'],'reviewed plan snapshot changed')
        snapshot=read(folder/'plan.json');validate(snapshot)
        need(p==snapshot and sha(master)==info['master'],'plan or master changed: redo preview')
        need(info.get('engine')==3,'old preview: run preview again')
        for name in ('line.png','flat.png','shadow.png','light.png','motion.npz','preview.jpg','regions.png','finish.png','line-audit.json','process.json'):
            need(sha(folder/name)==info['files'][name], 'preview asset changed: '+name)
        if p['humanize'] or p['real_artist']:
            need(info.get('humanize')==p['humanize'] and info.get('real_artist',False)==p['real_artist'],'preview options changed')
            if p['real_artist']:
                for name in ('studio.json','studio-review.jpg'):
                    need(sha(folder/name)==info['files'][name], 'studio plan changed: '+name)
            for name in ('events.json','palette.json','ink-alpha.png','underpaint.png','deep.png'):
                need(sha(folder/name)==info['files'][name], 'preview asset changed: '+name)
        if p['audio']=='wav':need(sha(root/'music.wav')==info['wav'],'audio changed: redo preview')
        need(not (folder/'drawing.mp4').exists() and not (folder/'audit').exists(),'already rendered: make a new preview')
        target=folder/'audit';target.mkdir();mp4=encode(folder,root,image(master),p)
        r=verify(mp4,folder/'finish.png',p,target);print('OK',mp4,'finish MAE',r['mae']);return
    from layers import regions
    if p['humanize'] or p['real_artist']:
        from human import prepare
        from movie import proof
        folder=new_run(root);print('run',folder,flush=True);dump(folder/'plan.json',p)
        original=image(master);counts=prepare(original,p,folder,cmd=='line')
        if cmd=='line':print(folder/'line.png');return
        proof(folder,original,p)
    else:
        if p['mode']=='diffusion':
            from layers import separate
            from strokes import plan_motion
        elif p['mode']=='exact':from legacy import separate,plan_motion
        else:from balanced import separate,plan_motion
        original=image(master);h,w=original.shape[:2];rgb=original
        if cmd!='line' and max(h,w)>1800:rgb=cv.resize(original,size(w,h,1800),interpolation=cv.INTER_AREA)
        folder=new_run(root);print('run',folder,flush=True);dump(folder/'plan.json',p)
        data=separate(rgb,p,folder,cmd=='line')
        if cmd=='line':print(folder/'line.png');return
        from movie import proof
        ink,clean,labels,stages=data;z,order=regions(clean,p,labels,folder)
        counts=plan_motion(p,stages,ink,z,order,folder);proof(folder,original,p)
    missing=[k for k in (['guides','loose','regions','parts'] if (p['humanize'] or p['real_artist']) else ['guides','loose','regions']) if not p[k]]
    files={f.name:sha(f) for f in folder.iterdir() if f.is_file()}
    dump(folder/'proof.json',dict(engine=3,real_artist=p['real_artist'],humanize=p['humanize'],mode=p['mode'],master=sha(master),files=files,counts=counts,automatic=missing,wav=sha(root/'music.wav') if p['audio']=='wav' else None))
    print(counts,'automatic:',missing,folder/'preview.jpg')

if __name__=='__main__':
    try:main()
    except (ValueError,FileNotFoundError,KeyError,FileExistsError) as e:sys.exit('agent-draw: '+str(e))
