"""Pull stuff from Roblox into customization specs via Open Cloud.

Catalog asset ids, a user's avatar, or a place id -> download through the
connected Open Cloud key (keys.env, legacy-asset:manage; reuses rbx.fetch /
rbx.opencloud, key never printed) -> parse the .rbxm parts (rbx.rbxm) ->
customization JSON (creature/prop/set/character) the builder can build.
Downloaded files cache in assets/cache/<id>.bin (git-ignored for new files);
imported specs land in customization/imported/ (git-ignored too).
"""
import json, math, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
BRICK = json.load(open(os.path.join(ROOT, "rbx", "brickcolors.json")))
PART_CLASSES = {"Part","WedgePart","CornerWedgePart","TrussPart","MeshPart",
                "UnionOperation","Seat","SpawnLocation","VehicleSeat","Accessory"}
SLOT_POS = {"hat":[0,0,5.6],"hair":[0,0,5.5],"face_accessory":[0,0.7,5.0],
            "neck":[0,0,4.4],"shoulders":[0,0,4.3],"front":[0,0.8,3.6],
            "back":[0,-0.8,3.6],"waist":[0,0,2.6],"gear":[1.6,0,3.0],"accessory":[0,0,5.4]}

def slug(text, fallback="roblox_import"):
    s = re.sub(r"[^a-z0-9]+","_",str(text or "").lower()).strip("_")
    return s or fallback

def _hex(color):
    if isinstance(color,str): return color.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}",color) else "#a3a2a5"
    try:
        r,g,b = [max(0,min(255,round(float(c)*255))) if float(c)<=1 else max(0,min(255,round(float(c)))) for c in color[:3]]
        return "#%02x%02x%02x"%(r,g,b)
    except Exception: return "#a3a2a5"

def _euler_deg(rot):
    """Roblox CFrame rotation (9 floats, row-major) -> customization rot degrees.
    Axis map: customization (x, -z_roblox, y_roblox). Approximate; identity stays identity."""
    try:
        m=[float(x) for x in rot]
        if len(m)!=9: return [0,0,0]
        # remap basis rows/cols: new axes = (x, -z, y)
        idx=[0,2,1]; sign=[1,-1,1]
        n=[[sign[i]*sign[j]*m[idx[i]*3+idx[j]] for j in range(3)] for i in range(3)]
        pitch=math.asin(max(-1,min(1,-n[2][0])))
        if abs(math.cos(pitch))>1e-6:
            roll=math.atan2(n[2][1],n[2][2]); yaw=math.atan2(n[1][0],n[0][0])
        else:
            roll=0.0; yaw=math.atan2(-n[0][1],n[1][1])
        out=[round(math.degrees(a),2) for a in (roll,pitch,yaw)]
        return out if any(abs(a)>0.01 for a in out) else [0,0,0]
    except Exception: return [0,0,0]

def parts_from_instances(roots, max_parts=500, offset=(0,0,0), prefix=""):
    """Walk parsed .rbxm instances -> customization parts (studs, z up, front +y)."""
    parts, seen = [], {}
    def walk(inst):
        if len(parts)>=max_parts: return
        cls, p = inst.class_name, getattr(inst,"props",{}) or {}
        size = p.get("size") or p.get("Size"); cf = p.get("CFrame")
        if cls in PART_CLASSES and size and cf:
            tr = p.get("Transparency",0.0) or 0.0
            if tr < 0.98:
                color = p.get("Color3uint8") or p.get("Color")
                if color is None:
                    rgb = BRICK.get(str(p.get("BrickColor",194)),[163,162,165])
                    color = tuple(c/255.0 for c in rgb)
                pos, rot = cf[0], cf[1] if len(cf)>1 else None
                shape = {0:"sphere",2:"cylinder"}.get(p.get("shape",1),"box")
                if cls in ("WedgePart","CornerWedgePart"): shape="box"
                base = slug(prefix + (getattr(inst,"name",None) or cls), "part")
                seen[base]=seen.get(base,0)+1
                name = base if seen[base]==1 else "%s_%d"%(base,seen[base])
                part = {"name":name,"shape":shape,
                        "pos":[round(float(pos[0])+offset[0],3),round(-float(pos[2])+offset[1],3),round(float(pos[1])+offset[2],3)],
                        "size":[max(0.05,round(float(size[0]),3)),max(0.05,round(float(size[2]),3)),max(0.05,round(float(size[1]),3))],
                        "color":_hex(color)}
                r=_euler_deg(rot) if rot else [0,0,0]
                if any(r): part["rot"]=r
                if (p.get("Material") or 0)==288: part["emit"]=1.5  # Neon
                # mesh geometry becomes its bounding box in the spec; keep the
                # mesh id so AI/builder can swap in the real mesh later
                sm=next((ch for ch in getattr(inst,"children",[]) or [] if ch.class_name in ("SpecialMesh","BlockMesh","CylinderMesh")),None)
                mesh_ref=(p.get("MeshId") or p.get("MeshID") or (sm.props.get("MeshId") if sm else None))
                if mesh_ref:
                    import re as _re; m=_re.search(r"(\d{4,})",str(mesh_ref))
                    if m: part["mesh_asset_id"]=int(m.group(1))
                    if sm and sm.props.get("VertexColor"): part["color"]=_hex(sm.props["VertexColor"])
                    if sm and sm.props.get("Scale"):
                        sc=sm.props["Scale"]; part["size"]=[round(part["size"][i]*abs(float(sc[[0,2,1][i]])),3) for i in range(3)]
                parts.append(part)
        for c in getattr(inst,"children",[]) or []: walk(c)
    for r in roots or []: walk(r)
    if parts:  # rest base on z=0, centre x/y
        xs=[p["pos"][0] for p in parts]; ys=[p["pos"][1] for p in parts]
        z0=min(p["pos"][2]-p["size"][2]/2 for p in parts)
        cx,cy=(min(xs)+max(xs))/2,(min(ys)+max(ys))/2
        for p in parts:
            p["pos"]=[round(p["pos"][0]-cx,3),round(p["pos"][1]-cy,3),round(p["pos"][2]-z0,3)]
    return parts

def _download_parts(aid, fetch_fn=None, prefix=""):
    from rbx import fetch, rbxm
    data = (fetch_fn or fetch.fetch)(int(aid))  # Open Cloud via keys.env, cached
    if isinstance(data,str): data=open(data,"rb").read()
    return parts_from_instances(rbxm.load(data), prefix=prefix)

def spec_from_asset(aid, kind="prop", name=None, fetch_fn=None, meta_fn=None):
    aid=int(aid)
    if meta_fn is None:
        import sets as sets_mod; meta_fn=sets_mod.asset_meta
    meta=meta_fn(aid) or {}
    title=meta.get("name") or "Roblox asset %d"%aid
    try: parts=_download_parts(aid,fetch_fn)
    except Exception as e: parts=[]; note=str(e)[:200]
    else: note="" if parts else "no readable parts (clothing/image asset?)"
    if not parts:
        parts=[{"name":"imported_item","shape":"box","pos":[0,0,1],"size":[2,2,2],"color":"#38bdf8"}]
    spec={"kind":kind,"name":slug(name or title,"roblox_%d"%aid),
          "description":"Imported from Roblox: %s (asset %d, %s).%s"%(title,aid,meta.get("slot","catalog")," "+note if note else ""),
          "parts":parts,
          "roblox":{"source":"catalog","asset_id":aid,"asset_name":meta.get("name"),
                    "asset_type_id":meta.get("asset_type_id"),"slot":meta.get("slot"),
                    "cache":"assets/cache/%d.bin"%aid}}
    return spec

def spec_from_place(place_id, name=None, fetch_fn=None, meta_fn=None):
    spec=spec_from_asset(place_id,kind="set",name=name or "roblox_place_%d"%int(place_id),
                         fetch_fn=fetch_fn,meta_fn=meta_fn)
    spec["roblox"]["source"]="place"; spec["sun"]={"energy":3}
    # drop a giant flat baseplate slab if present
    spec["parts"]=[p for p in spec["parts"] if not (p["size"][0]>200 and p["size"][1]>200 and p["size"][2]<2)] or spec["parts"]
    return spec

def spec_from_user(username, name=None, fetch_fn=None, user_fn=None):
    """Avatar -> character spec: R6 blocky body in their colours + worn items
    downloaded via Open Cloud and placed by slot."""
    if user_fn is None:
        import sets as sets_mod; user_fn=sets_mod.set_from_user
    data=user_fn(username); bc=data.get("body_colors") or {}
    def c(k): return _hex(bc.get(k) or "#F5CDB0")
    parts=[{"name":"head","shape":"box","pos":[0,0,5.0],"size":[1.2,1.2,1.2],"color":c("head")},
           {"name":"torso","shape":"box","pos":[0,0,3.5],"size":[2,1,2],"color":c("torso")},
           {"name":"left_arm","shape":"box","pos":[-1.5,0,3.5],"size":[1,1,2],"color":c("left_arm")},
           {"name":"right_arm","shape":"box","pos":[1.5,0,3.5],"size":[1,1,2],"color":c("right_arm")},
           {"name":"left_leg","shape":"box","pos":[-0.5,0,1.0],"size":[1,1,2],"color":c("left_leg")},
           {"name":"right_leg","shape":"box","pos":[0.5,0,1.0],"size":[1,1,2],"color":c("right_leg")}]
    worn=[]
    for a in data.get("accessories",[]):
        worn.append({"asset_id":a["asset_id"],"name":a.get("name"),"slot":a.get("slot")})
        try:
            got=_download_parts(a["asset_id"],fetch_fn,prefix=slug(a.get("slot") or "item")+"_")
        except Exception: got=[]
        # recentre accessory parts onto its slot position
        if got:
            cx=sum(p["pos"][0] for p in got)/len(got); cy=sum(p["pos"][1] for p in got)/len(got)
            cz=min(p["pos"][2] for p in got); tx,ty,tz=SLOT_POS.get(a.get("slot"),[0,0,5.4])
            for p in got:
                p["pos"]=[round(p["pos"][0]-cx+tx,3),round(p["pos"][1]-cy+ty,3),round(p["pos"][2]-cz+tz,3)]
            existing={p["name"] for p in parts}
            for p in got:
                n,i=p["name"],2
                while p["name"] in existing: p["name"]="%s_%d"%(n,i); i+=1
                existing.add(p["name"]); parts.append(p)
    return {"kind":"character","name":slug(name or data.get("source_user") or username),
            "description":"Roblox avatar of %s imported via Open Cloud (R6 blocky + worn items)."%username,
            "parts":parts,
            "roblox":{"source":"avatar","username":data.get("source_user") or username,
                      "shirt_asset_id":data.get("shirt_asset_id"),"pants_asset_id":data.get("pants_asset_id"),
                      "face_asset_id":data.get("face") if isinstance(data.get("face"),int) else None,
                      "worn":worn}}
