"""Semantic roles are separate from z order, pigment identity and time."""
import re
from graphlib import TopologicalSorter, CycleError
from core import need, np

ROLES = ("body", "contact", "ornament", "prop", "background")
PASSES = ("base", "shadow", "deep", "light")

def validate_parts(p):
    data = p["parts"]
    need(isinstance(data, list) and type(p["humanize"]) is bool, "humanize: bool, parts: list")
    names = {r["name"] for r in p["regions"]} | {"rest"}
    subjects = {}; by_name = {}; colors = {}
    for item in data:
        need(isinstance(item, dict), "each part must be an object")
        fields = {"name", "subject", "material", "role"}
        need(fields <= set(item) <= fields | set(PASSES) | {"after"}, "missing or unknown part field")
        need(all(isinstance(item[k], str) and item[k].strip() for k in fields), "empty part field")
        name, sub = item["name"], item["subject"]
        need(name in names and name not in by_name, "duplicate or unknown part: "+name)
        need(item["role"] in ROLES, "unknown role: "+name)
        deps = item.get("after", [])
        need(isinstance(deps, list) and all(isinstance(n,str) and n in names for n in deps) and len(set(deps))==len(deps), "bad after: "+name)
        for key in PASSES:
            if key in item:
                need(isinstance(item[key],str) and re.fullmatch(r"#[0-9a-fA-F]{6}",item[key]), "expected #RRGGBB: "+name)
        if "base" in item:
            token = (sub,item["material"])
            base = item["base"].lower()
            need(colors.setdefault(token,base)==base,"conflicting material color: "+name)
        subjects.setdefault(sub,len(subjects)); by_name[name]=item
    if not data:return
    need(p["regions"] and names - {"rest"} <= by_name.keys(), "list every named region in parts")
    graph=TopologicalSorter()
    for name, item in by_name.items():
        deps=item.get("after",[])
        graph.add(name,*deps)
        for dep in deps:
            need(dep in by_name,"dependency needs an explicit part: "+dep)
            parent=by_name[dep]
            if parent["subject"] == item["subject"]:
                need(ROLES.index(parent["role"])<=ROLES.index(item["role"]),"dependency reverses role order: "+name)
            else:
                need(subjects[parent["subject"]] < subjects[item["subject"]],"list prerequisite subjects first: "+name)
    try:list(graph.static_order())
    except CycleError as exc:raise ValueError("cyclic part dependencies") from exc

def resolve(p,z):
    ids={r["name"]:i+1 for i,r in enumerate(p["regions"])};ids["rest"]=0
    visible=set(map(int,np.unique(z)))
    if not p["regions"]:
        return {i:dict(name=f"pigment-{i}", subject="picture", role="body", material=str(i),after=[]) for i in sorted(visible)}
    entries=p["parts"] or [dict(name=r["name"],subject="subject",role="body",material=r["name"]) for r in p["regions"]]
    parts={}
    for entry in entries:
        k=ids[entry["name"]]
        if k not in visible:continue
        deps=[ids[name] for name in entry.get("after",[])]
        need(set(deps)<=visible,"invisible dependency: "+entry["name"])
        parts[k]=dict(entry,after=deps)
    if 0 in visible and 0 not in parts:
        parts[0]=dict(name="rest",subject="unassigned",material="rest",role="background",after=[])
    need(set(parts)==visible,"unassigned visible regions")
    return parts

def ordered(parts, preferred, swatches, layer):
    """Topological selection: finish the subject; reuse ink only among legal moves."""
    rank={int(k):i for i,k in enumerate(preferred)}
    result=[]; last=None
    for subject in dict.fromkeys(v["subject"] for v in parts.values()):
        remain=[k for k,v in parts.items() if v["subject"]==subject]
        while remain:
            legal=[k for k in remain if set(parts[k]["after"])<=set(result)]
            need(legal,"no legal action for "+subject)
            def cost(k):
                here=parts[k]
                return (ROLES.index(here["role"]), (here["material"],tuple(swatches[k][layer]))!=last,rank.get(k,999))
            k=min(legal,key=cost);remain.remove(k);result.append(k)
            last=parts[k]["material"],tuple(swatches[k][layer])
    return result
