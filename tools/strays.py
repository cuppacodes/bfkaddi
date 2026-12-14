import bpy, bmesh
for o in bpy.data.objects:
    if o.type!="MESH" or o.name.startswith(("wheel_r","wheel_lr","preview")): continue
    bm=bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table()
    seen=set()
    for v in bm.verts:
        if v.index in seen: continue
        st=[v]; comp=[]; seen.add(v.index)
        while st:
            a=st.pop(); comp.append(a)
            for e in a.link_edges:
                b=e.other_vert(a)
                if b.index not in seen: seen.add(b.index); st.append(b)
        lo=[min(c.co[i] for c in comp) for i in range(3)]; hi=[max(c.co[i] for c in comp) for i in range(3)]
        if hi[2]>1.40 or lo[1]<-2.35 or hi[0]>1.0 or lo[0]<-1.0 or lo[2]<-0.6:
            mats={o.data.materials[f.material_index].name for c in comp for f in c.link_faces}
            print(o.name, len(comp), [round(a,2) for a in lo],[round(a,2) for a in hi], mats)
