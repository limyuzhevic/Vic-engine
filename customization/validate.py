"""Pure-Python validation for customization specs (no Blender needed)."""
import re
KINDS={"creature","set","animation","prop","effect","character"}
PRIMS={"box","sphere","cylinder","cone","torus"}
HEX=re.compile(r"^#[0-9a-fA-F]{6}$")
def _num(v): return isinstance(v,(int,float)) and not isinstance(v,bool)
def _vec(v,n=3): return isinstance(v,list) and len(v)==n and all(_num(x) for x in v)
def validate(spec):
    e=[]
    if not isinstance(spec,dict): return ["spec must be a JSON object"]
    if spec.get("kind") not in KINDS: e.append(f"kind must be one of {sorted(KINDS)}")
    if not spec.get("name") or not re.fullmatch(r"[a-z0-9_]+",str(spec.get("name",""))): e.append("name must be lowercase_snake_case")
    if not spec.get("description"): e.append("description is required (plain words: what it is)")
    names=set()
    for i,p in enumerate(spec.get("parts",[])):
        w=f"parts[{i}]"
        if p.get("shape") not in PRIMS: e.append(f"{w}.shape must be one of {sorted(PRIMS)}")
        if not p.get("name"): e.append(f"{w}.name required")
        elif p["name"] in names: e.append(f"duplicate part name {p['name']}")
        names.add(p.get("name"))
        if not _vec(p.get("pos",[0,0,0])): e.append(f"{w}.pos must be [x,y,z] numbers (studs, z up, front +y)")
        if not _vec(p.get("size",[1,1,1])) or any(x<=0 for x in p.get("size",[1,1,1])): e.append(f"{w}.size must be 3 positive numbers")
        if not HEX.match(str(p.get("color","#ffffff"))): e.append(f"{w}.color must be #rrggbb")
        if "rot" in p and not _vec(p["rot"]): e.append(f"{w}.rot must be [x,y,z] degrees")
        if p.get("pivot") and not _vec(p["pivot"]): e.append(f"{w}.pivot must be [x,y,z]")
    if spec.get("kind") in ("creature","set","prop","character") and not spec.get("parts"): e.append(f"{spec.get('kind')} needs at least one part")
    anim=spec.get("animation") or (spec if spec.get("kind")=="animation" else None)
    if anim:
        if not _num(anim.get("fps",24)) or anim.get("fps",24)<=0: e.append("animation.fps must be positive")
        for i,t in enumerate(anim.get("tracks",[])):
            if not t.get("target"): e.append(f"tracks[{i}].target required (part or pivot name)")
            if t.get("property","rotation_euler") not in ("location","rotation_euler","scale"): e.append(f"tracks[{i}].property invalid")
            if not t.get("keys"): e.append(f"tracks[{i}].keys required [[frame,[x,y,z]],...]")
            for k in t.get("keys",[]):
                if not (isinstance(k,list) and len(k)==2 and _num(k[0]) and _vec(k[1])): e.append(f"tracks[{i}] key must be [frame,[x,y,z]]")
    if spec.get("kind")=="animation" and not spec.get("tracks"): e.append("animation needs tracks")
    if spec.get("kind")=="effect":
        fx=spec.get("effect",{})
        if fx.get("style","sparkles") not in ("sparkles","fire","smoke","portal","rain","confetti"): e.append("effect.style invalid")
        if not _num(fx.get("count",40)) or not (1<=fx.get("count",40)<=500): e.append("effect.count 1-500")
    return e
