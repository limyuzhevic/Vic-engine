#!/usr/bin/env python3
"""Customization CLI: AI makes creatures/sets/animations/props/effects as JSON, Blender builds them.
  python customization.py list
  python customization.py new creature my_dragon      (scaffolds customization/my_dragon.json)
  python customization.py validate customization/examples/dragon.json
  python customization.py build customization/examples/dragon.json [--render out.png] [--anim customization/examples/dragon_flap.json]
  python customization.py import-roblox 5919566275 [--kind prop]     catalog asset -> spec (Open Cloud key)
  python customization.py import-roblox --from-user SomeName          avatar -> character spec
  python customization.py import-roblox --place 123456789             place -> set spec
Builds a .blend next to the spec (or --out). Blender found via settings.json / PATH / ~/workspace/blender."""
import argparse,glob,json,os,shutil,subprocess,sys
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
from customization.validate import validate
def load(p): return json.load(open(p))
def find_blender():
    try:
        s=json.load(open(os.path.join(HERE,"settings.json")))
        if s.get("blender") and os.path.exists(s["blender"]): return s["blender"]
    except Exception: pass
    if shutil.which("blender"): return shutil.which("blender")
    for p in sorted(glob.glob(os.path.expanduser("~/workspace/blender/*/blender"))): return p
    return None
def cmd_list(a):
    for p in sorted(glob.glob(os.path.join(HERE,"customization","**","*.json"),recursive=True)):
        if os.path.basename(p)=="schema.json": continue
        try: s=load(p); print(f"{s.get('kind','?'):10} {s.get('name','?'):24} {os.path.relpath(p,HERE)}  {s.get('description','')[:60]}")
        except Exception as ex: print("BAD",p,ex)
def cmd_new(a):
    tmpl={"kind":a.kind,"name":a.name,"description":"Describe it in plain words.",
      "parts":[{"name":"body","shape":"box","pos":[0,0,1],"size":[2,2,2],"color":"#22c55e"}]}
    if a.kind=="animation": tmpl={"kind":"animation","name":a.name,"description":"What moves.","applies_to":"dragon","fps":24,"loop":True,
      "tracks":[{"target":"body","property":"location","keys":[[1,[0,0,1]],[12,[0,0,1.4]],[24,[0,0,1]]]}]}
    if a.kind=="effect": tmpl["effect"]={"style":"sparkles","count":40,"colors":["#facc15","#ffffff"],"light":True}
    out=os.path.join(HERE,"customization",a.name+".json")
    if os.path.exists(out): sys.exit(f"exists: {out}")
    json.dump(tmpl,open(out,"w"),indent=1); print("made",out,"— edit parts, then: python customization.py build",os.path.relpath(out,HERE))
def check(p):
    errs=validate(load(p))
    print(("OK  " if not errs else "BAD ")+p)
    for e in errs: print("  -",e)
    return not errs
def cmd_build(a):
    if not check(a.spec): sys.exit(1)
    if a.anim and not check(a.anim): sys.exit(1)
    bl=find_blender() or sys.exit("Blender not found — run python setup_check.py --fix")
    out=a.out or os.path.splitext(os.path.abspath(a.spec))[0]+".blend"
    cmd=[bl,"-b","--factory-startup","--python",os.path.join(HERE,"customization","build_in_blender.py"),"--",os.path.abspath(a.spec),out]
    if a.anim: cmd.append(os.path.abspath(a.anim))
    if a.render: cmd+=["--render",os.path.abspath(a.render)]
    r=subprocess.run(cmd,capture_output=True,text=True,timeout=600)
    print("\n".join(l for l in (r.stdout+r.stderr).splitlines() if "CUSTOM_" in l or "Error" in l))
    if r.returncode or "CUSTOM_BUILD_OK" not in r.stdout: sys.exit("build failed\n"+r.stdout[-2000:]+r.stderr[-2000:])
    print("built",out)
def cmd_import(a):
    from customization import roblox_import as ri
    from customization.validate import validate
    specs=[]
    if a.from_user: specs.append(ri.spec_from_user(a.from_user,name=a.name))
    if a.place: specs.append(ri.spec_from_place(a.place,name=a.name))
    for aid in a.ids: specs.append(ri.spec_from_asset(aid,kind=a.kind,name=a.name if len(a.ids)==1 and not a.from_user and not a.place else None))
    if not specs: sys.exit("give catalog asset ids, --from-user NAME, or --place ID")
    for spec in specs:
        errs=validate(spec)
        if errs: sys.exit("imported spec invalid: "+", ".join(errs))
        out=a.out or os.path.join(HERE,"customization","imported",spec["name"]+".json")
        os.makedirs(os.path.dirname(os.path.abspath(out)),exist_ok=True)
        json.dump(spec,open(out,"w"),indent=1)
        print("imported",spec["kind"],spec["name"],len(spec["parts"]),"parts ->",os.path.relpath(out,HERE))
        print("build it: python customization.py build",os.path.relpath(out,HERE))
if __name__=="__main__":
    ap=argparse.ArgumentParser(); sub=ap.add_subparsers(dest="cmd",required=True)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    n=sub.add_parser("new"); n.add_argument("kind",choices=["creature","set","animation","prop","effect"]); n.add_argument("name"); n.set_defaults(fn=cmd_new)
    v=sub.add_parser("validate"); v.add_argument("spec",nargs="+"); v.set_defaults(fn=lambda a: sys.exit(0 if all([check(p) for p in a.spec]) else 1))
    b=sub.add_parser("build"); b.add_argument("spec"); b.add_argument("--anim"); b.add_argument("--out"); b.add_argument("--render"); b.set_defaults(fn=cmd_build)
    i=sub.add_parser("import-roblox",help="pull catalog asset / avatar / place from Roblox via Open Cloud")
    i.add_argument("ids",nargs="*",type=int,help="catalog asset ids"); i.add_argument("--from-user"); i.add_argument("--place",type=int)
    i.add_argument("--kind",choices=["creature","prop","set","character"],default="prop"); i.add_argument("--name"); i.add_argument("--out")
    i.set_defaults(fn=cmd_import)
    a=ap.parse_args(); a.fn(a)
