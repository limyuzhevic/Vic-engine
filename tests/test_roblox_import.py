import os,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,ROOT)
from customization import roblox_import as ri
from customization.validate import validate
class Inst:
    def __init__(s,cls,name,props=None,children=None): s.class_name,s.name,s.props,s.children=cls,name,props or {},children or []
def fake_roots():
    return [Inst("Model","Dragon",children=[
        Inst("Part","Body",{"size":(2,2,4),"CFrame":((0,2,0),(1,0,0,0,1,0,0,0,1)),"Color":(0,1,0)}),
        Inst("Part","Wing",{"size":(3,0.2,1),"CFrame":((2,3,0),(1,0,0,0,1,0,0,0,1)),"BrickColor":21,"Material":288}),
        Inst("Part","Ghost",{"size":(1,1,1),"CFrame":((0,5,0),(1,0,0,0,1,0,0,0,1)),"Transparency":1})])]
# monkeypatch rbxm.load via fetch returning sentinel handled below
import rbx.rbxm as rbxm
orig=rbxm.load; rbxm.load=lambda data: fake_roots()
try:
    spec=ri.spec_from_asset(12345,kind="creature",fetch_fn=lambda aid:b"x",
        meta_fn=lambda aid:{"name":"Cool Dragon!","asset_type_id":10,"slot":"model"})
    assert spec["name"]=="cool_dragon" and spec["kind"]=="creature",spec
    assert len(spec["parts"])==2 and not validate(spec),spec  # transparent skipped
    assert spec["parts"][0]["color"]=="#00ff00" and spec["roblox"]["asset_id"]==12345
    assert spec["parts"][1].get("emit")==1.5
    place=ri.spec_from_place(999,fetch_fn=lambda aid:b"x",meta_fn=lambda aid:{"name":"Place","slot":"place"})
    assert place["kind"]=="set" and place["roblox"]["source"]=="place" and not validate(place)
    user=ri.spec_from_user("SomeName",fetch_fn=lambda aid:b"x",user_fn=lambda u:{
        "source_user":"SomeName","body_colors":{"head":"#F5CD30","torso":"#0D69AB"},
        "shirt_asset_id":1,"pants_asset_id":2,"face":3,
        "accessories":[{"asset_id":777,"name":"Hat","slot":"hat"}]})
    assert user["kind"]=="character" and not validate(user),user
    assert any(p["name"]=="head" and p["color"]=="#f5cd30" for p in user["parts"])
    assert len(user["parts"])>6 and user["roblox"]["worn"][0]["asset_id"]==777
finally: rbxm.load=orig
print("ALL PASSED")
