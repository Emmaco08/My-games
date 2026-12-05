#!/usr/bin/env python3
"""Build clothed, rigged, and animated Nigerian protagonist GLB using Blender 5.2 + MPFB2 + gltfpack."""

from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_HERO = REPO_ROOT / "build" / "raw_hero_lagos.glb"
OPT_HERO = REPO_ROOT / "game" / "assets" / "models" / "hero_lagos.glb"


def run_blender_stage() -> None:
    import bmesh
    import bpy
    from mathutils import Matrix, Quaternion, Vector

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    from bl_ext.user_default.mpfb.services.targetservice import TargetService

    macro = TargetService.get_default_macro_info_dict()
    macro["gender"] = 1.0
    macro["age"] = 0.55
    macro["muscle"] = 0.72
    macro["weight"] = 0.45
    macro["height"] = 0.62
    macro["race"] = {"african": 0.90, "asian": 0.05, "caucasian": 0.05}

    # feet_on_ground=False keeps mesh and game_engine rig aligned 1:1 before uniform shift_z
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

    # 2. Remove Armature modifier temporarily so Hide helpers is first, bake shape keys, delete helpers
    bpy.context.view_layer.objects.active = human
    if "Armature" in human.modifiers:
        human.modifiers.remove(human.modifiers["Armature"])
    if human.data.shape_keys is not None:
        bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
    if "Hide helpers" in human.modifiers:
        bpy.ops.object.modifier_apply(modifier="Hide helpers")

    # 3. Shift BOTH mesh vertices and armature edit_bones uniformly so feet rest at Z = 0
    shift_z = -min(v.co.z for v in human.data.vertices)
    for v in human.data.vertices:
        v.co.z += shift_z
    human.data.update()

    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")
    for eb in armature.data.edit_bones:
        eb.head.z += shift_z
        eb.tail.z += shift_z
    bpy.ops.object.mode_set(mode="OBJECT")

    arm_mod = human.modifiers.new("Armature", "ARMATURE")
    arm_mod.object = armature
    bpy.context.view_layer.update()

    # Create PBR character materials
    def make_mat(name: str, rgba: tuple[float, float, float, float], rough: float, metal: float = 0.0):
        m = bpy.data.materials.new(name=name)
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Roughness"].default_value = rough
            bsdf.inputs["Metallic"].default_value = metal
        return m

    mat_skin = make_mat("HeroSkin", (0.16, 0.085, 0.052, 1.0), 0.46)
    mat_hair = make_mat("HeroHair", (0.025, 0.025, 0.03, 1.0), 0.88)
    mat_jacket = make_mat("HeroJacket", (0.04, 0.36, 0.20, 1.0), 0.58)
    mat_tee = make_mat("HeroTee", (0.92, 0.90, 0.84, 1.0), 0.72)
    mat_jeans = make_mat("HeroJeans", (0.07, 0.11, 0.22, 1.0), 0.78)
    mat_sneakers = make_mat("HeroSneakers", (0.91, 0.90, 0.88, 1.0), 0.40)
    mat_gold = make_mat("HeroGoldTrim", (0.85, 0.65, 0.18, 1.0), 0.22, 0.85)

    if not human.data.uv_layers:
        human.data.uv_layers.new(name="UVMap")

    human.data.materials.clear()
    for m in (mat_skin, mat_hair, mat_jacket, mat_tee, mat_jeans, mat_sneakers, mat_gold):
        human.data.materials.append(m)

    # Assign materials cleanly by dominant bone weight + head height for hair
    mw = human.matrix_world
    vg_names = {vg.index: vg.name for vg in human.vertex_groups}
    max_z = max((mw @ v.co).z for v in human.data.vertices)
    shoe_bones = {"foot_l", "foot_r", "ball_l", "ball_r"}
    leg_bones = {"pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r"}
    jacket_bones = {"spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r"}
    hand_bones = {"hand_l", "hand_r"}

    for poly in human.data.polygons:
        c = sum((mw @ human.data.vertices[vi].co for vi in poly.vertices), Vector()) / len(poly.vertices)
        bone_scores: dict[str, float] = {}
        for vi in poly.vertices:
            for g in human.data.vertices[vi].groups:
                bname = vg_names.get(g.group, "")
                if bname in ("body", "HelperGeometry", "JointCubes"):
                    continue
                bone_scores[bname] = bone_scores.get(bname, 0.0) + g.weight
        dom = max(bone_scores, key=bone_scores.get) if bone_scores else "neck_01"

        if dom in shoe_bones:
            poly.material_index = 5  # white sneakers
        elif dom in leg_bones:
            poly.material_index = 4  # dark indigo jeans
        elif dom in jacket_bones:
            if abs(c.x) < 0.068 and c.y < -0.03 and dom in ("spine_02", "spine_03"):
                poly.material_index = 3  # white inner tee
            else:
                poly.material_index = 2  # emerald Lagos street jacket
        elif dom in hand_bones or "01_" in dom or "02_" in dom or "03_" in dom:
            poly.material_index = 0  # hands/fingers skin
        elif c.z > max_z - 0.115 or (c.z > max_z - 0.175 and c.y > 0.005):
            poly.material_index = 1  # short fade haircut
        else:
            poly.material_index = 0  # head & neck skin

    def add_bone_accessory(name: str, bone_name: str, verts_fn, mat):
        mesh = bpy.data.meshes.new(name)
        bm = bmesh.new()
        uv = bm.loops.layers.uv.new("UVMap")
        verts_fn(bm, uv)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        obj.data.materials.append(mat)
        obj.parent = armature
        vg = obj.vertex_groups.new(name=bone_name)
        vg.add([v.index for v in mesh.vertices], 1.0, "REPLACE")
        mod = obj.modifiers.new("Armature", "ARMATURE")
        mod.object = armature
        return obj

    head_pos = armature.data.bones["head"].head_local
    spine3_pos = armature.data.bones["spine_03"].head_local

    def build_shades(bm, uv):
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(0.142, 0.032, 0.034), verts=bm.verts)
        bmesh.ops.translate(bm, vec=head_pos + Vector((0.0, -0.098, 0.072)), verts=bm.verts)
        for f in bm.faces:
            for l in f.loops:
                l[uv].uv = (0.5, 0.5)

    add_bone_accessory("HeroShades", "head", build_shades, mat_hair)

    def build_chain(bm, uv):
        segs = 18
        rx, ry = 0.084, 0.074
        ring_a, ring_b = [], []
        for i in range(segs):
            ang = (i / segs) * 2.0 * math.pi
            cx = math.cos(ang) * rx
            cy = math.sin(ang) * ry - 0.015
            cz = spine3_pos.z + 0.142 - (0.042 if math.sin(ang) < 0 else 0.0)
            ring_a.append(bm.verts.new((cx, cy, cz)))
            ring_b.append(bm.verts.new((cx * 1.07, cy * 1.07, cz + 0.010)))
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((ring_a[i], ring_a[ni], ring_b[ni], ring_b[i]))
            for l in f.loops:
                l[uv].uv = (i / segs, 0.5)

    add_bone_accessory("HeroChain", "spine_03", build_chain, mat_gold)

    # =========================================================================
    # Bake 4 Looping Animations (Idle, Walk, Sprint, Jump) as NLA Tracks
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

    def apply_relaxed_arms(left_swing: float = 0.0, right_swing: float = 0.0, elbow_bend: float = 14.0) -> None:
        set_pose_armature_world("upperarm_l", [(Vector((0, 1, 0)), 36.0), (Vector((1, 0, 0)), left_swing)])
        set_pose_armature_world("upperarm_r", [(Vector((0, 1, 0)), -36.0), (Vector((1, 0, 0)), right_swing)])
        set_pose_armature_world("lowerarm_l", [(Vector((0, 1, 0)), 34.0), (Vector((1, 0, 0)), left_swing + elbow_bend)])
        set_pose_armature_world("lowerarm_r", [(Vector((0, 1, 0)), -34.0), (Vector((1, 0, 0)), right_swing + elbow_bend)])

    def key_all_bones(frame: int) -> None:
        for pb in armature.pose.bones:
            if pb.name in (
                "pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head",
                "upperarm_l", "lowerarm_l", "hand_l", "upperarm_r", "lowerarm_r", "hand_r",
                "thigh_l", "calf_l", "foot_l", "thigh_r", "calf_r", "foot_r",
            ):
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
        armature.pose.bones["pelvis"].location = Vector((0.0, 0.0, 0.006 * breath))
        bpy.context.view_layer.update()
        set_pose_armature_world("spine_01", [(Vector((1, 0, 0)), 1.5 * breath)])
        set_pose_armature_world("spine_02", [(Vector((1, 0, 0)), 1.5 * breath), (Vector((0, 0, 1)), 2.0 * math.sin(phase * 0.5))])
        set_pose_armature_world("head", [(Vector((1, 0, 0)), -1.5 * breath)])
        apply_relaxed_arms(left_swing=2.0 * breath, right_swing=-2.0 * breath, elbow_bend=14.0)

    def pose_walk(phase: float) -> None:
        s = math.sin(phase)
        c = math.cos(phase)
        armature.pose.bones["pelvis"].location = Vector((0.0, 0.0, 0.024 * abs(c)))
        set_pose_armature_world("pelvis", [(Vector((0, 0, 1)), 4.5 * s)])
        set_pose_armature_world("spine_02", [(Vector((1, 0, 0)), 4.0), (Vector((0, 0, 1)), -5.5 * s)])
        apply_relaxed_arms(left_swing=-24.0 * s, right_swing=24.0 * s, elbow_bend=22.0)

        thigh_l_ang = 26.0 * s
        thigh_r_ang = -26.0 * s
        set_pose_armature_world("thigh_l", [(Vector((1, 0, 0)), thigh_l_ang)])
        set_pose_armature_world("thigh_r", [(Vector((1, 0, 0)), thigh_r_ang)])
        set_pose_armature_world("calf_l", [(Vector((1, 0, 0)), thigh_l_ang - max(4.0, 32.0 * max(0.0, -c) + 6.0))])
        set_pose_armature_world("calf_r", [(Vector((1, 0, 0)), thigh_r_ang - max(4.0, 32.0 * max(0.0, c) + 6.0))])

    def pose_sprint(phase: float) -> None:
        s = math.sin(phase)
        c = math.cos(phase)
        armature.pose.bones["pelvis"].location = Vector((0.0, 0.0, 0.042 * abs(c) - 0.02))
        set_pose_armature_world("pelvis", [(Vector((1, 0, 0)), 11.0), (Vector((0, 0, 1)), 7.5 * s)])
        set_pose_armature_world("spine_02", [(Vector((1, 0, 0)), 10.0), (Vector((0, 0, 1)), -9.0 * s)])
        set_pose_armature_world("head", [(Vector((1, 0, 0)), -10.0)])
        apply_relaxed_arms(left_swing=-44.0 * s, right_swing=44.0 * s, elbow_bend=52.0)

        thigh_l_ang = 42.0 * s + 8.0
        thigh_r_ang = -42.0 * s + 8.0
        set_pose_armature_world("thigh_l", [(Vector((1, 0, 0)), thigh_l_ang)])
        set_pose_armature_world("thigh_r", [(Vector((1, 0, 0)), thigh_r_ang)])
        set_pose_armature_world("calf_l", [(Vector((1, 0, 0)), thigh_l_ang - max(8.0, 60.0 * max(0.0, -c) + 12.0))])
        set_pose_armature_world("calf_r", [(Vector((1, 0, 0)), thigh_r_ang - max(8.0, 60.0 * max(0.0, c) + 12.0))])

    def pose_jump(phase: float) -> None:
        s = math.sin(phase * 0.5)
        armature.pose.bones["pelvis"].location = Vector((0.0, 0.0, 0.05 * s))
        set_pose_armature_world("spine_02", [(Vector((1, 0, 0)), 8.0)])
        apply_relaxed_arms(left_swing=36.0 + 10.0 * s, right_swing=20.0 + 10.0 * s, elbow_bend=44.0)
        set_pose_armature_world("thigh_l", [(Vector((1, 0, 0)), 34.0 + 8.0 * s)])
        set_pose_armature_world("calf_l", [(Vector((1, 0, 0)), -20.0)])
        set_pose_armature_world("thigh_r", [(Vector((1, 0, 0)), 14.0 + 6.0 * s)])
        set_pose_armature_world("calf_r", [(Vector((1, 0, 0)), -14.0)])

    bake_cycle("Idle", 40, pose_idle)
    bake_cycle("Walk", 24, pose_walk)
    bake_cycle("Sprint", 16, pose_sprint)
    bake_cycle("Jump", 20, pose_jump)

    # IMPORTANT: Reset to rest bind pose so inverseBindMatrices match rest mesh cleanly
    clear_pose()

    l_sh = armature.matrix_world @ armature.pose.bones["upperarm_l"].head
    l_el = armature.matrix_world @ armature.pose.bones["lowerarm_l"].head
    l_ft = armature.matrix_world @ armature.pose.bones["foot_l"].tail
    print(f"[hero] Aligned rest -> shift_z={shift_z:.3f}m, shoulder={tuple(round(x,2) for x in l_sh)}, elbow={tuple(round(x,2) for x in l_el)}, foot_tail={tuple(round(x,2) for x in l_ft)}, verts={len(human.data.vertices)}")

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
    print(f"[hero] Exported {RAW_HERO} ({RAW_HERO.stat().st_size // 1024} KB)")


def main() -> None:
    if "--blender-mode" in sys.argv:
        run_blender_stage()
    else:
        subprocess.run(
            ["blender", "-b", "--python", str(Path(__file__).resolve()), "--", "--blender-mode"],
            check=True,
        )
        subprocess.run(["gltfpack", "-i", str(RAW_HERO), "-o", str(OPT_HERO), "-noq", "-kn"], check=True)
        RAW_HERO.unlink(missing_ok=True)
        print(f"[hero] Optimized GLB -> {OPT_HERO} ({OPT_HERO.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
