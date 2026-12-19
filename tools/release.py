"""Build the same skill archive on Windows and Linux from the Git index."""
from pathlib import Path
import hashlib, subprocess, zipfile, sys, re
tag = sys.argv[1]
if not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+', tag): raise SystemExit('Invalid stable tag')
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
files = ['SKILL.md','agents/openai.yaml','assets/plan.json','references/art.md','references/run.md','references/humanize.md','references/studio.md','references/plan.md','scripts/requirements.txt']
files += ['scripts/'+n+'.py' for n in 'audit balanced legacy human pen_order pigments subjects core draw ink layers movie painting score strokes studio studio_view studio_palette studio_history'.split()]
archive = out / f'agent-draw-{tag}.zip'
with zipfile.ZipFile(archive, 'x') as z:
    for f in sorted(files):
        data = subprocess.check_output(['git','show',':'+f])
        info = zipfile.ZipInfo('agent-draw/'+f)
        info.create_system = 3
        info.external_attr = 0o100644 << 16
        z.writestr(info, data)
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
(out/'SHA256SUMS.txt').write_bytes(f'{digest}  {archive.name}\n'.encode())
print(digest,archive,archive.stat().st_size)
