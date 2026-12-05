#!/usr/bin/env python3
"""Build realistic normal-proportioned Nigerian protagonist GLB with 3D layered clothing, eyes, fade hair, and natural animations."""

from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_HERO = REPO_ROOT / "build" / "raw_hero_lagos.glb"
OPT_HERO = REPO_ROOT / "game" / "assets" / "models" / "hero_lagos.glb"
TEX_DIR = REPO_ROOT / "game" / "assets" / "textures"


def ensure_hero_textures() -> dict[str, Path]:
    """Generate crisp 512x512 Nigerian woven shirt + chino fabric albedo textures."""
    import numpy as np
    from PIL import Image
    from scipy.ndimage import gaussian_filter

    TEX_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(77)
    s = 512

    # 1. Deep Nigerian Emerald & Warm Gold subtle Ankara/Linen street shirt pattern
    yy, xx = np.mgrid[0:s, 0:s]
    weave = gaussian_filter(rng.normal(0.0, 1.0, (s, s)).astype(np.float32), sigma=0.7, mode="wrap")
    weave = (weave - weave.min()) / max(float(weave.max() - weave.min()), 1e-6)
    twill = 0.5 + 0.5 * np.sin((xx + yy) * (2.0 * math.pi / 6.0))
    # Subtle geometric diamond Nigerian motif woven softly into deep emerald green
    gx = np.abs(((xx * 8) % s) / float(s) - 0.5) * 2.0
    gy = np.abs(((yy * 8) % s) / float(s) - 0.5) * 2.0
    diamond = np.abs(gx + gy - 0.85) < 0.08
    pin_dot = (gx * gx + gy * gy) < 0.03

    r = 18.0 + twill * 8.0 + (weave - 0.5) * 10.0
    g = 94.0 + twill * 16.0 + (weave - 0.5) * 12.0
    b = 62.0 + twill * 10.0 + (weave - 0.5) * 10.0
    rgb_shirt = np.stack([r, g, b], axis=-1)
    rgb_shirt[diamond] = np.array([28.0, 126.0, 82.0])
    rgb_shirt[pin_dot] = np.array([196.0, 158.0, 62.0])

    shirt_path = TEX_DIR / "hero_shirt_albedo.png"
    Image.fromarray(np.clip(rgb_shirt, 0, 255).astype(np.uint8), mode="RGB").save(shirt_path)

    # 2. Dark Charcoal Tailored Chino Trouser weave
    rgb_pants = np.stack([
        34.0 + twill * 6.0 + (weave - 0.5) * 8.0,
        38.0 + twill * 6.0 + (weave - 0.5) * 8.0,
        46.0 + twill * 7.0 + (weave - 0.5) * 8.0,
    ], axis=-1)
    pants_path = TEX_DIR / "hero_pants_albedo.png"
    Image.fromarray(np.clip(rgb_pants, 0, 255).astype(np.uint8), mode="RGB").save(pants_path)

    return {"shirt": shirt_path, "pants": pants_path}


def run_blender_stage() -> None:
    import bmesh
    import bpy
    from mathutils import Matrix, Quaternion, Vector
    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    from bl_ext.user_default.mpfb.services.targetservice import TargetService

    tex_paths = {"shirt": TEX_DIR / "hero_shirt_albedo.png", "pants": TEX_DIR / "hero_pants_albedo.png"}

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    macro = TargetService.get_default_macro_info_dict()
    macro["gender"] = 1.0
    macro["age"] = 0.42
    macro["muscle"] = 0.36
    macro["weight"] = 0.40
    macro["height"] = 0.56
    macro["proportions"] = 0.55
    macro["race"] = {"african": 0.96, "asian": 0.02, "caucasian": 0.02}

    human = HumanService.create_human(
        mask_helpers=True,
        detailed_helpers=False,
        extra_vertex_groups=False,
        feet_on_ground=False,
        scale=0.1,
        macro_detail_dict=macro,
    )

    # 1. Bind game_engine rig weights FIRST on exact original vertex indices
    armature = HumanService.add_builtin_rig(human, "game_engine", import_weights=True)

    # 2. Bake shape keys and apply Hide helpers
    bpy.context.view_layer.objects.active = human
    if "Armature" in human.modifiers:
        human.modifiers.remove(human.modifiers["Armature"])
    if human.data.shape_keys is not None:
        bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
    if "Hide helpers" in human.modifiers:
        bpy.ops.object.modifier_apply(modifier="Hide helpers")

    # 3. Align BOTH mesh and armature so feet + 18mm sneaker outsole rest cleanly at Z = 0.0
    shift_z = -min(v.co.z for v in human.data.vertices) + 0.018
    for v in human.data.vertices:
        v.co.z += shift_z
    human.data.update()

    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")
    for eb in armature.data.edit_bones:
        eb.head.z += shift_z
        eb.tail.z += shift_z
    bpy.ops.object.mode_set(mode="OBJECT")

    # Keep clean full skin copy for weight transfer & cloning 3D layered garments
    human_ref = human.copy()
    human_ref.data = human.data.copy()
    bpy.context.collection.objects.link(human_ref)

    # Helpers to create textured/PBR materials with uv_keep protection
    def make_tex_mat(name: str, rgba: tuple[float, float, float, float], rough: float, metal: float = 0.0, img_path: Path | None = None, sss: float = 0.0):
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Roughness"].default_value = rough
            bsdf.inputs["Metallic"].default_value = metal
            if sss > 0.0 and "Subsurface Weight" in bsdf.inputs:
                bsdf.inputs["Subsurface Weight"].default_value = sss
                if "Subsurface Scale" in bsdf.inputs:
                    bsdf.inputs["Subsurface Scale"].default_value = 0.015
            if img_path is not None and img_path.exists():
                img = bpy.data.images.load(str(img_path))
                img.pack()
                tex = nt.nodes.new("ShaderNodeTexImage")
                tex.image = img
                nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
            else:
                img = bpy.data.images.get("uv_keep")
                if img is None:
                    img = bpy.data.images.new("uv_keep", width=2, height=2, alpha=True)
                    img.pixels = [1.0, 1.0, 1.0, 1.0] * 4
                    img.pack()
                tex = nt.nodes.new("ShaderNodeTexImage")
                tex.image = img
                mix = nt.nodes.new("ShaderNodeMix")
                mix.data_type = "RGBA"
                mix.blend_type = "MULTIPLY"
                mix.inputs["Factor"].default_value = 1.0
                mix.inputs["B"].default_value = rgba
                nt.links.new(tex.outputs["Color"], mix.inputs["A"])
                nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
        return mat

    mat_skin = make_tex_mat("HeroSkin", (0.23, 0.13, 0.082, 1.0), 0.44, sss=0.10)
    mat_lips = make_tex_mat("HeroLips", (0.14, 0.072, 0.062, 1.0), 0.36, sss=0.12)
    mat_brows = make_tex_mat("HeroBrows", (0.025, 0.022, 0.022, 1.0), 0.78)
    mat_hair = make_tex_mat("HeroHair", (0.022, 0.020, 0.022, 1.0), 0.90)
    mat_shirt = make_tex_mat("HeroShirt", (0.07, 0.36, 0.24, 1.0), 0.76, img_path=tex_paths["shirt"])
    mat_shirt.use_backface_culling = False
    mat_shirt_collar = make_tex_mat("HeroShirtCollar", (0.05, 0.24, 0.16, 1.0), 0.74)
    mat_shirt_collar.use_backface_culling = False
    mat_trousers = make_tex_mat("HeroTrousers", (0.14, 0.16, 0.19, 1.0), 0.80, img_path=tex_paths["pants"])
    mat_belt = make_tex_mat("HeroBelt", (0.12, 0.07, 0.04, 1.0), 0.48)
    mat_gold = make_tex_mat("HeroGoldBuckle", (0.85, 0.65, 0.20, 1.0), 0.24, 0.88)
    mat_shoe_upper = make_tex_mat("HeroShoeUpper", (0.90, 0.91, 0.89, 1.0), 0.46)
    mat_shoe_sole = make_tex_mat("HeroShoeSole", (0.82, 0.72, 0.52, 1.0), 0.65)
    mat_sclera = make_tex_mat("HeroEyeSclera", (0.90, 0.89, 0.86, 1.0), 0.14)
    mat_iris = make_tex_mat("HeroEyeIris", (0.08, 0.045, 0.028, 1.0), 0.06)

    # Helper: compute dominant bone per polygon on human_ref
    vg_names = {vg.index: vg.name for vg in human_ref.vertex_groups}

    def poly_dom_bone(obj, poly) -> str:
        scores: dict[str, float] = {}
        for vi in poly.vertices:
            for g in obj.data.vertices[vi].groups:
                bn = vg_names.get(g.group, "")
                if bn in ("body", "HelperGeometry", "JointCubes"):
                    continue
                scores[bn] = scores.get(bn, 0.0) + g.weight
        return max(scores, key=scores.get) if scores else "spine_02"

    def transfer_weights_and_bind(obj, keep_static_bone: str | None = None) -> None:
        obj.parent = armature
        if keep_static_bone is not None:
            vg = obj.vertex_groups.new(name=keep_static_bone)
            vg.add([v.index for v in obj.data.vertices], 1.0, "REPLACE")
        else:
            dt = obj.modifiers.new("DTWeights", "DATA_TRANSFER")
            dt.object = human_ref
            dt.use_vert_data = True
            dt.data_types_verts = {"VGROUP_WEIGHTS"}
            dt.vert_mapping = "POLYINTERP_NEAREST"
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.datalayout_transfer(modifier="DTWeights")
            bpy.ops.object.modifier_apply(modifier="DTWeights")
        mod = obj.modifiers.new("Armature", "ARMATURE")
        mod.object = armature

    def extract_garment_shell(
        name: str,
        select_fn,
        push_fn,
        mats: list,
        smooth_iters: int = 3,
        box_uv_scale: float = 0.45,
        rim_thickness: float = 0.008,
    ):
        mesh = human_ref.data.copy()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        del_faces = [f for f in bm.faces if not select_fn(f, bm)]
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")

        bm.normal_update()
        # Smooth base body BEFORE pushing outward so convex regions never shrink inside underlying skin!
        for _ in range(smooth_iters):
            new_pos = {}
            for v in bm.verts:
                nbrs = [e.other_vert(v).co for e in v.link_edges]
                if nbrs and not v.is_boundary:
                    avg = sum(nbrs, Vector()) / len(nbrs)
                    new_pos[v.index] = v.co.lerp(avg, 0.35)
            for v in bm.verts:
                if v.index in new_pos:
                    v.co = new_pos[v.index]
        # Clean sawtooth sleeve/hem borders along connected boundary vertices
        for _ in range(4):
            b_pos = {}
            for v in bm.verts:
                if v.is_boundary:
                    bnbrs = [e.other_vert(v).co for e in v.link_edges if e.other_vert(v).is_boundary]
                    if len(bnbrs) >= 2:
                        avg = sum(bnbrs, Vector()) / len(bnbrs)
                        b_pos[v.index] = v.co.lerp(avg, 0.55)
            for v in bm.verts:
                if v.index in b_pos:
                    v.co = b_pos[v.index]

        bm.normal_update()
        for v in bm.verts:
            v.co += push_fn(v)

        bm.normal_update()
        uv_layer = bm.loops.layers.uv.verify()
        for f in bm.faces:
            f.material_index = 0
            n = f.normal
            for l in f.loops:
                co = l.vert.co
                if abs(n.y) > abs(n.x):
                    l[uv_layer].uv = (co.x / box_uv_scale + 0.5, co.z / box_uv_scale)
                else:
                    l[uv_layer].uv = (co.y / box_uv_scale + 0.5, co.z / box_uv_scale)

        bm.to_mesh(obj.data)
        bm.free()

        if rim_thickness > 0.0:
            sol = obj.modifiers.new("Sol", "SOLIDIFY")
            sol.thickness = rim_thickness
            sol.offset = 0.0
            sol.use_rim = True
            sol.use_even_offset = False
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier="Sol")

        obj.data.materials.clear()
        for m in mats:
            obj.data.materials.append(m)
        return obj

    ua_head = armature.data.bones["upperarm_l"].head_local
    ua_axis = (armature.data.bones["lowerarm_l"].head_local - ua_head).normalized()
    spine3_head = armature.data.bones["spine_03"].head_local

    # =========================================================================
    # A. 3D Layered Nigerian Collared Casual Shirt (Full shoulders + collar!)
    # =========================================================================
    shirt_bones = {"pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "neck_01"}
    ref_dom = {p.index: poly_dom_bone(human_ref, p) for p in human_ref.data.polygons}

    def sel_shirt(f, bm):
        dom = ref_dom.get(f.index, "")
        if dom not in shirt_bones:
            return False
        c = f.calc_center_median()
        if c.z < 0.960 or c.z > 1.500:
            return False
        # Clean circular neckline tighter than retained body skin + crisp perpendicular sleeve cuff
        r_neck = math.hypot(c.x, c.y + 0.022)
        neck_cut_z = 1.442 if c.y > -0.02 else 1.415
        if r_neck < 0.064 and c.z > neck_cut_z:
            return False
        if dom in ("upperarm_l", "upperarm_r") and (Vector((abs(c.x), c.y, c.z)) - ua_head).dot(ua_axis) > 0.145:
            return False
        return True

    def push_shirt(v):
        extra_waist = max(0.0, (1.12 - v.co.z) * 0.036)
        n = v.normal.copy()
        if n.length > 1e-4:
            n.normalize()
        return n * (0.013 + extra_waist)

    shirt_obj = extract_garment_shell("HeroShirt", sel_shirt, push_shirt, [mat_shirt, mat_shirt_collar], smooth_iters=2, box_uv_scale=0.45, rim_thickness=0.004)
    # Add folded 3D polo collar cleanly tucked inside neck and flared slightly outside shirt!
    bm_sh = bmesh.new()
    bm_sh.from_mesh(shirt_obj.data)
    uv_sh = bm_sh.loops.layers.uv.verify()
    segs = 24
    r_in, r_out = 0.055, 0.098
    ring_top, ring_bot = [], []
    for i in range(segs):
        ang = (i / segs) * 2.0 * math.pi
        cx = math.sin(ang) * r_in
        cy = -0.022 + math.cos(ang) * (r_in * 0.86)
        ox = math.sin(ang) * r_out
        oy = -0.022 + math.cos(ang) * (r_out * 0.88)
        front_dip = 0.016 * max(0.0, -math.cos(ang))
        z_t = 1.464 - front_dip
        z_b = 1.418 - front_dip * 1.15
        ring_top.append(bm_sh.verts.new((cx, cy, z_t)))
        ring_bot.append(bm_sh.verts.new((ox, oy, z_b)))
    collar_faces = []
    for i in range(segs):
        ni = (i + 1) % segs
        f = bm_sh.faces.new((ring_top[i], ring_top[ni], ring_bot[ni], ring_bot[i]))
        f.material_index = 1
        collar_faces.append(f)
        for l in f.loops:
            l[uv_sh].uv = (i / segs, 0.5)
    bmesh.ops.recalc_face_normals(bm_sh, faces=collar_faces)
    bm_sh.to_mesh(shirt_obj.data)
    bm_sh.free()
    transfer_weights_and_bind(shirt_obj)

    # =========================================================================
    # B. 3D Tailored Chino Trousers + 3D Leather Belt
    # =========================================================================
    pants_bones = {"pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r"}

    def sel_pants(f, bm):
        dom = ref_dom.get(f.index, "")
        c = f.calc_center_median()
        if dom not in pants_bones:
            return False
        if c.z > 0.995 or c.z < 0.095:
            return False
        return True

    def push_pants(v):
        n = v.normal.copy()
        n.z *= 0.2
        if v.co.z < 0.84 and v.co.x * n.x < 0.0:
            n.x *= 0.25
        if n.length > 1e-4:
            n.normalize()
        return n * 0.011

    pants_obj = extract_garment_shell("HeroTrousers", sel_pants, push_pants, [mat_trousers, mat_belt, mat_gold], smooth_iters=3, box_uv_scale=0.55, rim_thickness=0.005)
    bm_pt = bmesh.new()
    bm_pt.from_mesh(pants_obj.data)
    uv_pt = bm_pt.loops.layers.uv.verify()
    belt_segs = 24
    rx_b, ry_b = 0.168, 0.126
    ra, rb = [], []
    for i in range(belt_segs):
        ang = (i / belt_segs) * 2.0 * math.pi
        bx = math.sin(ang) * rx_b
        by = 0.002 + math.cos(ang) * ry_b
        ra.append(bm_pt.verts.new((bx, by, 0.960)))
        rb.append(bm_pt.verts.new((bx, by, 0.996)))
    for i in range(belt_segs):
        ni = (i + 1) % belt_segs
        f = bm_pt.faces.new((ra[i], ra[ni], rb[ni], rb[i]))
        f.material_index = 1
        for l in f.loops:
            l[uv_pt].uv = (i / belt_segs, 0.5)
    res = bmesh.ops.create_cube(bm_pt, size=1.0)
    bverts = res["verts"]
    bmesh.ops.scale(bm_pt, vec=(0.044, 0.016, 0.040), verts=bverts)
    bmesh.ops.translate(bm_pt, vec=(0.0, -ry_b + 0.002, 0.978), verts=bverts)
    for f in bm_pt.faces:
        if all(v in bverts for v in f.verts):
            f.material_index = 2
            for l in f.loops:
                l[uv_pt].uv = (0.5, 0.5)
    bm_pt.to_mesh(pants_obj.data)
    bm_pt.free()
    transfer_weights_and_bind(pants_obj)

    # =========================================================================
    # C. 3D Chunky Sneakers (Smooth convex shell without Solidify spikes, sole flat at Z = 0.0)
    # =========================================================================
    shoe_bones = {"foot_l", "foot_r", "ball_l", "ball_r"}

    def sel_shoes(f, bm):
        dom = ref_dom.get(f.index, "")
        c = f.calc_center_median()
        return dom in shoe_bones or (dom in ("calf_l", "calf_r") and c.z < 0.132)

    def push_shoes(v):
        n = v.normal.copy()
        n.z *= 0.35
        if n.length > 1e-4:
            n.normalize()
        # Clean sneaker shell with extra toe/forefoot puff so no foot mesh clips through
        return n * 0.018

    shoes_obj = extract_garment_shell("HeroSneakers", sel_shoes, push_shoes, [mat_shoe_upper, mat_shoe_sole], smooth_iters=3, box_uv_scale=0.25, rim_thickness=0.0)
    for v in shoes_obj.data.vertices:
        if v.co.z < 0.030:
            v.co.z = max(0.0, v.co.z - 0.015)
    shoes_obj.data.update()
    for poly in shoes_obj.data.polygons:
        c = poly.center
        if c.z < 0.032:
            poly.material_index = 1
    transfer_weights_and_bind(shoes_obj)

    # =========================================================================
    # D. 3D Sculpted Low-Taper Fade Haircut & 3D Eyeballs
    # =========================================================================
    def sel_hair(f, bm):
        c = f.calc_center_median()
        if c.z < 1.655:
            return False
        if c.z > 1.725 and c.y > -0.135:
            return True
        if c.z > 1.680 and c.y > -0.055 and abs(c.x) < 0.088:
            return True
        if c.z > 1.655 and c.y > -0.008:
            return True
        return False

    def push_hair(v):
        n = v.normal.copy()
        if n.length > 1e-4:
            n.normalize()
        taper = max(0.0, min(1.0, (v.co.z - 1.67) / 0.08))
        ripple = 0.002 * math.sin(v.co.x * 160.0) * math.cos(v.co.y * 160.0)
        return n * (0.004 + 0.011 * taper + ripple)

    hair_obj = extract_garment_shell("HeroHair", sel_hair, push_hair, [mat_hair], smooth_iters=1, box_uv_scale=0.18, rim_thickness=0.0)
    transfer_weights_and_bind(hair_obj, keep_static_bone="head")

    # 3D Eyeballs (Sclera + Dark Brown Iris) weighted to head
    eye_mesh = bpy.data.meshes.new("HeroEyesMesh")
    bm_eye = bmesh.new()
    uv_eye = bm_eye.loops.layers.uv.new("UVMap")
    for sx in (-0.0322, 0.0322):
        res = bmesh.ops.create_uvsphere(bm_eye, u_segments=14, v_segments=10, radius=0.0124)
        verts = res["verts"]
        c_pos = Vector((sx, -0.138, 1.675))
        bmesh.ops.translate(bm_eye, vec=c_pos, verts=verts)
        for f in bm_eye.faces:
            if all(v in verts for v in f.verts):
                fc = f.calc_center_median()
                f.material_index = 1 if (fc.y < c_pos.y - 0.0086) else 0
                for l in f.loops:
                    l[uv_eye].uv = (0.5, 0.5)
    bm_eye.to_mesh(eye_mesh)
    bm_eye.free()
    eyes_obj = bpy.data.objects.new("HeroEyes", eye_mesh)
    bpy.context.collection.objects.link(eyes_obj)
    eyes_obj.data.materials.append(mat_sclera)
    eyes_obj.data.materials.append(mat_iris)
    transfer_weights_and_bind(eyes_obj, keep_static_bone="head")

    # =========================================================================
    # E. Clean Interior Skin & Shade Facial Features on Hero Body
    # =========================================================================
    bm_body = bmesh.new()
    bm_body.from_mesh(human.data)
    bm_body.faces.ensure_lookup_table()
    del_inner = []
    for f in bm_body.faces:
        dom = ref_dom.get(f.index, "")
        c = f.calc_center_median()
        r_neck = math.hypot(c.x, c.y + 0.022)
        if dom in ("thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r", "pelvis") or c.z < 0.130:
            del_inner.append(f)
        elif dom in ("spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "neck_01") and not (r_neck < 0.098 and c.z > 1.395):
            del_inner.append(f)
        elif dom in ("upperarm_l", "upperarm_r") and (Vector((abs(c.x), c.y, c.z)) - ua_head).dot(ua_axis) < 0.115:
            del_inner.append(f)
    bmesh.ops.delete(bm_body, geom=del_inner, context="FACES")
    bm_body.to_mesh(human.data)
    bm_body.free()

    human.data.materials.clear()
    human.data.materials.append(mat_skin)
    human.data.materials.append(mat_lips)
    human.data.materials.append(mat_brows)
    for poly in human.data.polygons:
        c = poly.center
        if 1.610 <= c.z <= 1.638 and abs(c.x) < 0.026 and c.y < -0.145:
            poly.material_index = 1  # Lips
        elif 1.688 <= c.z <= 1.703 and 0.014 <= abs(c.x) <= 0.048 and c.y < -0.142:
            poly.material_index = 2  # Eyebrows
        else:
            poly.material_index = 0

    body_arm = human.modifiers.new("Armature", "ARMATURE")
    body_arm.object = armature
    human.parent = armature

    # Delete reference mesh cleanly
    bpy.data.objects.remove(human_ref, do_unlink=True)
    bpy.context.view_layer.update()

    # =========================================================================
    # F. Natural Human Pose & Biomechanic Animation Cycles (NO A-Pose Stance!)
    # =========================================================================
    armature.animation_data_create()
    rest_mats = {b.name: b.matrix_local.to_3x3() for b in armature.data.bones}

    def set_pose_armature_world(bone_name: str, world_eulers: list[tuple[Vector, float]]) -> None:
        if bone_name not in armature.pose.bones:
            return
        pb = armature.pose.bones[bone_name]
        pb.rotation_mode = "QUATERNION"
        r_arm_delta = Matrix.Identity(3)
        for axis, deg in world_eulers:
            r_arm_delta = Quaternion(axis, math.radians(deg)).to_matrix() @ r_arm_delta
        r_target = r_arm_delta @ rest_mats[bone_name]
        if pb.parent is not None:
            r_parent_cur = pb.parent.matrix.to_3x3()
            r_parent_rest = rest_mats[pb.parent.name]
            r_rel_rest = r_parent_rest.transposed() @ rest_mats[bone_name]
            r_local = (r_parent_cur @ r_rel_rest).transposed() @ r_target
        else:
            r_local = rest_mats[bone_name].transposed() @ r_target
        pb.rotation_quaternion = r_local.to_quaternion()
        bpy.context.view_layer.update()

    def clear_pose() -> None:
        for pb in armature.pose.bones:
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
            pb.location = Vector((0, 0, 0))
        bpy.context.view_layer.update()

    def apply_natural_hands() -> None:
        # MPFB2 resting fingers already curve naturally; keep subtle symmetrical curl on distal phalanges only
        for side in ("l", "r"):
            for finger in ("index", "middle", "ring", "pinky"):
                bn = f"{finger}_02_{side}"
                if bn in armature.pose.bones:
                    pb = armature.pose.bones[bn]
                    pb.rotation_mode = "QUATERNION"
                    pb.rotation_quaternion = Quaternion(Vector((1, 0, 0)), math.radians(10.0))

    def apply_natural_arms(left_swing: float = 0.0, right_swing: float = 0.0, elbow_bend: float = 18.0) -> None:
        # Limbs point -Z: +deg around +Y adducts left arm inward (-Z -> -X? No, +X -> -Z!); -deg around +X swings forward (-Y)
        set_pose_armature_world("clavicle_l", [(Vector((0, 1, 0)), 4.0)])
        set_pose_armature_world("clavicle_r", [(Vector((0, 1, 0)), -4.0)])
        set_pose_armature_world("upperarm_l", [(Vector((0, 1, 0)), 38.0), (Vector((1, 0, 0)), left_swing)])
        set_pose_armature_world("upperarm_r", [(Vector((0, 1, 0)), -38.0), (Vector((1, 0, 0)), right_swing)])
        # Rest lowerarm is already ~45deg forward; positive elbow_bend lowers it naturally in Idle, negative raises it in Sprint!
        set_pose_armature_world("lowerarm_l", [(Vector((0, 1, 0)), 40.0), (Vector((1, 0, 0)), left_swing + elbow_bend)])
        set_pose_armature_world("lowerarm_r", [(Vector((0, 1, 0)), -40.0), (Vector((1, 0, 0)), right_swing + elbow_bend)])
        apply_natural_hands()

    def apply_natural_legs(left_hip: float = 0.0, right_hip: float = 0.0, left_knee: float = 0.0, right_knee: float = 0.0, left_foot: float = 0.0, right_foot: float = 0.0) -> None:
        # For -Z leg bones: negative X angle lifts knee FORWARD (-Y); positive knee adds BACKWARD bend (+Y)
        set_pose_armature_world("thigh_l", [(Vector((0, 1, 0)), 5.4), (Vector((1, 0, 0)), left_hip)])
        set_pose_armature_world("thigh_r", [(Vector((0, 1, 0)), -5.4), (Vector((1, 0, 0)), right_hip)])
        set_pose_armature_world("calf_l", [(Vector((0, 1, 0)), 5.8), (Vector((1, 0, 0)), left_hip + left_knee)])
        set_pose_armature_world("calf_r", [(Vector((0, 1, 0)), -5.8), (Vector((1, 0, 0)), right_hip + right_knee)])
        set_pose_armature_world("foot_l", [(Vector((1, 0, 0)), left_foot)])
        set_pose_armature_world("foot_r", [(Vector((1, 0, 0)), right_foot)])

    key_bones = {
        "pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head",
        "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l",
        "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r",
        "thigh_l", "calf_l", "foot_l", "thigh_r", "calf_r", "foot_r",
    }
    for pb in armature.pose.bones:
        if any(f in pb.name for f in ("index_", "middle_", "ring_", "pinky_")):
            key_bones.add(pb.name)

    def key_all_bones(frame: int) -> None:
        for pb in armature.pose.bones:
            if pb.name in key_bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=frame)
                if pb.name == "pelvis":
                    pb.keyframe_insert(data_path="location", frame=frame)

    def bake_cycle(action_name: str, total_frames: int, pose_fn) -> None:
        act = bpy.data.actions.new(name=action_name)
        armature.animation_data.action = act
        step = 2
        frames = list(range(1, total_frames + 1, step))
        if frames[-1] != total_frames + 1:
            frames.append(total_frames + 1)
        for fr in frames:
            phase = ((fr - 1) / float(total_frames)) * 2.0 * math.pi
            clear_pose()
            pose_fn(phase)
            key_all_bones(fr)
        track = armature.animation_data.nla_tracks.new()
        track.name = action_name
        strip = track.strips.new(action_name, 1, act)
        strip.action_frame_start = 1
        strip.action_frame_end = total_frames + 1
        armature.animation_data.action = None

    def pose_idle(phase: float) -> None:
        breath = math.sin(phase)
        sway = math.sin(phase * 0.5)
        armature.pose.bones["pelvis"].location = Vector((0.0, 0.0, 0.005 * breath))
        set_pose_armature_world("spine_01", [(Vector((1, 0, 0)), 1.2 * breath)])
        set_pose_armature_world("spine_02", [(Vector((1, 0, 0)), 1.2 * breath), (Vector((0, 0, 1)), 1.8 * sway)])
        set_pose_armature_world("head", [(Vector((1, 0, 0)), -1.5 * breath)])
        apply_natural_arms(left_swing=2.0 * breath, right_swing=-2.0 * breath, elbow_bend=24.0)
        apply_natural_legs(left_hip=-1.5, right_hip=1.5, left_knee=3.5, right_knee=2.0)

    def pose_walk(phase: float) -> None:
        s = math.sin(phase)
        c = math.cos(phase)
        armature.pose.bones["pelvis"].location = Vector((0.0, 0.0, 0.022 * abs(c) - 0.010))
        set_pose_armature_world("pelvis", [(Vector((0, 0, 1)), -4.5 * s), (Vector((0, 1, 0)), 2.0 * c)])
        set_pose_armature_world("spine_02", [(Vector((1, 0, 0)), 3.5), (Vector((0, 0, 1)), 5.5 * s)])
        # Negative arm swing = arm swings forward (-Y) when opposite thigh swings forward (-hip)!
        apply_natural_arms(left_swing=22.0 * s, right_swing=-22.0 * s, elbow_bend=14.0)

        hip_l = -26.0 * s  # s>0 -> left thigh forward (-Y)
        hip_r = 26.0 * s   # s<0 -> right thigh forward (-Y)
        knee_l = max(4.0, 38.0 * max(0.0, -c) + 5.0)
        knee_r = max(4.0, 38.0 * max(0.0, c) + 5.0)
        foot_l = 12.0 * c if s > 0 else -6.0 * s
        foot_r = -12.0 * c if s < 0 else 6.0 * s
        apply_natural_legs(left_hip=hip_l, right_hip=hip_r, left_knee=knee_l, right_knee=knee_r, left_foot=foot_l, right_foot=foot_r)

    def pose_sprint(phase: float) -> None:
        s = math.sin(phase)
        c = math.cos(phase)
        armature.pose.bones["pelvis"].location = Vector((0.0, 0.0, 0.042 * abs(c) - 0.024))
        set_pose_armature_world("pelvis", [(Vector((1, 0, 0)), 11.0), (Vector((0, 0, 1)), -7.5 * s)])
        set_pose_armature_world("spine_02", [(Vector((1, 0, 0)), 9.0), (Vector((0, 0, 1)), 9.5 * s)])
        set_pose_armature_world("head", [(Vector((1, 0, 0)), -11.0)])
        apply_natural_arms(left_swing=44.0 * s, right_swing=-44.0 * s, elbow_bend=-28.0)

        hip_l = -44.0 * s - 8.0
        hip_r = 44.0 * s - 8.0
        knee_l = max(8.0, 68.0 * max(0.0, -c) + 12.0)
        knee_r = max(8.0, 68.0 * max(0.0, c) + 12.0)
        apply_natural_legs(left_hip=hip_l, right_hip=hip_r, left_knee=knee_l, right_knee=knee_r, left_foot=10.0 * s, right_foot=-10.0 * s)

    def pose_jump_up(phase: float) -> None:
        s = math.sin(phase * 0.5)
        armature.pose.bones["pelvis"].location = Vector((0.0, 0.0, 0.04 * s))
        set_pose_armature_world("spine_02", [(Vector((1, 0, 0)), 7.0)])
        apply_natural_arms(left_swing=-28.0 - 10.0 * s, right_swing=-14.0 - 8.0 * s, elbow_bend=-22.0)
        apply_natural_legs(left_hip=-36.0 - 8.0 * s, right_hip=-12.0, left_knee=52.0, right_knee=26.0, left_foot=14.0, right_foot=10.0)

    def pose_fall_loop(phase: float) -> None:
        s = math.sin(phase)
        armature.pose.bones["pelvis"].location = Vector((0.0, 0.0, 0.02))
        set_pose_armature_world("spine_02", [(Vector((1, 0, 0)), 6.0)])
        apply_natural_arms(left_swing=-22.0 - 6.0 * s, right_swing=-18.0 + 6.0 * s, elbow_bend=-16.0)
        apply_natural_legs(left_hip=-24.0 - 4.0 * s, right_hip=-10.0 + 4.0 * s, left_knee=34.0, right_knee=22.0, left_foot=10.0, right_foot=10.0)

    bake_cycle("Idle", 44, pose_idle)
    bake_cycle("Walk", 28, pose_walk)
    bake_cycle("Sprint", 18, pose_sprint)
    bake_cycle("JumpUp", 16, pose_jump_up)
    bake_cycle("FallLoop", 24, pose_fall_loop)

    # Verify natural posture coordinates inside Idle frame before clearing back to rest
    clear_pose()
    pose_idle(0.0)
    sh = armature.matrix_world @ armature.pose.bones["upperarm_l"].head
    el = armature.matrix_world @ armature.pose.bones["lowerarm_l"].head
    wr = armature.matrix_world @ armature.pose.bones["hand_l"].head
    ank = armature.matrix_world @ armature.pose.bones["foot_l"].head
    knee_pos = armature.matrix_world @ armature.pose.bones["calf_l"].head
    print(f"[hero] Natural Idle: sh=({sh.x:.3f},{sh.y:.3f}), el=({el.x:.3f},{el.y:.3f}), wr=({wr.x:.3f},{wr.y:.3f}), knee=({knee_pos.x:.3f},{knee_pos.y:.3f}), ank=({ank.x:.3f},{ank.y:.3f})")
    assert abs(el.x) < 0.24, f"Elbows flared outward! elbow_x={el.x}"
    assert abs(ank.x) < 0.145, f"Ankles splayed wide! ankle_x={ank.x}"

    # Clear back to rest bind pose so inverseBindMatrices match rest geometry cleanly
    clear_pose()

    RAW_HERO.parent.mkdir(parents=True, exist_ok=True)
    OPT_HERO.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(RAW_HERO),
        export_format="GLB",
        export_yup=True,
        export_materials="EXPORT",
        export_skins=True,
        export_animations=True,
        export_nla_strips=True,
        export_def_bones=True,
    )
    print(f"[hero] Exported raw hero ({RAW_HERO.stat().st_size // 1024} KB)")


def main() -> None:
    if "--blender-mode" in sys.argv:
        run_blender_stage()
    else:
        ensure_hero_textures()
        subprocess.run(
            ["blender", "-b", "--python", str(Path(__file__).resolve()), "--", "--blender-mode"],
            check=True,
        )
        subprocess.run(["gltfpack", "-i", str(RAW_HERO), "-o", str(OPT_HERO), "-noq", "-kn"], check=True)
        RAW_HERO.unlink(missing_ok=True)
        print(f"[hero] Optimized GLB -> {OPT_HERO} ({OPT_HERO.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
