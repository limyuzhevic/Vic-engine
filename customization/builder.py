"""Blender-side builder: turns a customization JSON spec into real geometry.
Run inside Blender (bpy). Chunky bevelled Roblox style, 1 unit = 1 stud, front +y, base z=0.
Named parts/pivots can be animated by spec["animation"] tracks or a separate animation spec."""
import math, random
def _mat(bpy,color,rough=0.5,emit=0.0):
    name=f"custom_{color}_{rough}_{emit}"
    m=bpy.data.materials.get(name) or bpy.data.materials.new(name); m.use_nodes=True
    bs=m.node_tree.nodes["Principled BSDF"]
    rgb=tuple(((int(color[i:i+2],16)/255+0.055)/1.055)**2.4 if int(color[i:i+2],16)/255>0.04045 else int(color[i:i+2],16)/255/12.92 for i in (1,3,5))  # sRGB->linear
    bs.inputs["Base Color"].default_value=(*rgb,1); bs.inputs["Roughness"].default_value=rough
    if emit:
        for k in ("Emission Color","Emission"):
            if k in bs.inputs: bs.inputs[k].default_value=(*rgb,1)
        if "Emission Strength" in bs.inputs: bs.inputs["Emission Strength"].default_value=emit
    return m
def _part(bpy,p,parent):
    shape,size,pos=p["shape"],p.get("size",[1,1,1]),p.get("pos",[0,0,0])
    if shape=="box": bpy.ops.mesh.primitive_cube_add(size=1)
    elif shape=="sphere": bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=16,radius=0.5)
    elif shape=="cylinder": bpy.ops.mesh.primitive_cylinder_add(vertices=24,radius=0.5,depth=1)
    elif shape=="cone": bpy.ops.mesh.primitive_cone_add(vertices=24,radius1=0.5,radius2=0,depth=1)
    elif shape=="torus": bpy.ops.mesh.primitive_torus_add(major_segments=32,minor_segments=12,major_radius=0.5,minor_radius=0.15)
    ob=bpy.context.object; ob.name=p["name"]; ob.dimensions=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    ob.data.materials.append(_mat(bpy,p.get("color","#ffffff"),p.get("rough",0.5),p.get("emit",0)))
    if shape=="box":
        md=ob.modifiers.new("bevel","BEVEL"); md.width=min(0.08,min(size)*0.25); md.segments=2
    for poly in getattr(ob.data,"polygons",[]): poly.use_smooth=(shape!="box")
    holder=parent
    if p.get("pivot"):
        holder=bpy.data.objects.new(p["name"]+"_pivot",None); bpy.context.scene.collection.objects.link(holder)
        holder.parent=parent; holder.location=p["pivot"]
        ob.parent=holder; ob.location=[pos[i]-p["pivot"][i] for i in range(3)]
    else:
        ob.parent=parent; ob.location=pos
    ob.rotation_euler=tuple(math.radians(a) for a in p.get("rot",[0,0,0]))
    return ob
def apply_animation(bpy,root,anim):
    scene=bpy.context.scene; scene.render.fps=int(anim.get("fps",24))
    objs={o.name:o for o in root.children_recursive}; objs[root.name]=root
    # also allow targeting pivots by part name
    for o in list(objs.values()):
        if o.name.endswith("_pivot"): objs.setdefault(o.name[:-6],o)
    for t in anim.get("tracks",[]):
        ob=objs.get(t["target"])
        if not ob: raise ValueError(f"animation target not found: {t['target']} (have {sorted(objs)})")
        prop=t.get("property","rotation_euler")
        for frame,val in t["keys"]:
            setattr(ob,prop,tuple(math.radians(a) for a in val) if prop=="rotation_euler" else val)
            ob.keyframe_insert(data_path=prop,frame=frame)
    if anim.get("loop"):
        for o in objs.values():
            if o.animation_data and o.animation_data.action:
                act=o.animation_data.action
                if hasattr(act,"use_cyclic"): act.use_cyclic=True
                for fc in getattr(act,"fcurves",[]) or []:
                    md=fc.modifiers.new("CYCLES"); md.mode_before=md.mode_after="REPEAT"
def build_effect(bpy,spec,root):
    fx=spec.get("effect",{}); rnd=random.Random(fx.get("seed",7)); n=int(fx.get("count",40))
    colors=fx.get("colors",["#facc15","#ffffff"]); dur=int(fx.get("duration_frames",48)); spread=fx.get("spread",3)
    for i in range(n):
        p=dict(name=f"fx_{i}",shape="sphere",size=[fx.get("size",0.18)]*3,
               pos=[rnd.uniform(-spread,spread),rnd.uniform(-spread,spread),rnd.uniform(0,fx.get("height",4))],
               color=colors[i%len(colors)],emit=fx.get("emit",2.0))
        ob=_part(bpy,p,root); start=rnd.randint(1,max(1,dur//2))
        ob.scale=(0.01,)*3; ob.keyframe_insert("scale",frame=start)
        ob.scale=(1,)*3; ob.keyframe_insert("scale",frame=start+8)
        ob.location.z+=fx.get("rise",2); ob.keyframe_insert("location",frame=start+dur//2)
        ob.scale=(0.01,)*3; ob.keyframe_insert("scale",frame=start+dur//2+8)
    if fx.get("light"):
        ld=bpy.data.lights.new(spec["name"]+"_light","POINT"); ld.energy=fx.get("light_energy",500)
        lo=bpy.data.objects.new(ld.name,ld); bpy.context.scene.collection.objects.link(lo); lo.parent=root; lo.location=(0,0,2)
def build(spec,animation=None):
    import bpy
    root=bpy.data.objects.new(spec["name"],None); bpy.context.scene.collection.objects.link(root)
    root["custom_kind"]=spec["kind"]; root["description"]=spec.get("description","")
    for p in spec.get("parts",[]): _part(bpy,p,root)
    if spec["kind"]=="effect": build_effect(bpy,spec,root)
    if spec["kind"]=="set" and spec.get("sun"):
        ld=bpy.data.lights.new(spec["name"]+"_sun","SUN"); ld.energy=spec["sun"].get("energy",3)
        lo=bpy.data.objects.new(ld.name,ld); bpy.context.scene.collection.objects.link(lo)
        lo.rotation_euler=tuple(math.radians(a) for a in spec["sun"].get("rot",[50,0,-35]))
    anim=animation or spec.get("animation")
    if anim: apply_animation(bpy,root,anim)
    return root
