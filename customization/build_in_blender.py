"""Run by customization.py build inside Blender headless. Args after --: spec.json out.blend [anim.json] [--render png]"""
import sys,json,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import bpy
from builder import build
argv=sys.argv[sys.argv.index("--")+1:]; render=None
if "--render" in argv: i=argv.index("--render"); render=argv[i+1]; argv=argv[:i]
spec=json.load(open(argv[0])); anim=json.load(open(argv[2])) if len(argv)>2 else None
bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete()
root=build(spec,anim)
print("CUSTOM_BUILD_OK",spec["name"],len(root.children_recursive),"objects")
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(argv[1]))
if render:
    sc=bpy.context.scene; sc.render.engine="BLENDER_EEVEE" if hasattr(sc,"eevee") else sc.render.engine
    sc.render.resolution_x,sc.render.resolution_y=540,960; sc.render.filepath=os.path.abspath(render)
    cam=bpy.data.cameras.new("cam"); co=bpy.data.objects.new("cam",cam); sc.collection.objects.link(co)
    co.location=(11,15,8); co.rotation_euler=(1.12,0,2.51); sc.camera=co
    ld=bpy.data.lights.new("sun","SUN"); ld.energy=4; lo=bpy.data.objects.new("sun",ld); sc.collection.objects.link(lo); lo.rotation_euler=(0.9,0,-0.6)
    sc.frame_set(int(spec.get("preview_frame",12)))
    bpy.ops.render.render(write_still=True); print("CUSTOM_RENDER_OK",render)
