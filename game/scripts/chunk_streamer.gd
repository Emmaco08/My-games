extends Node3D
class_name ChunkStreamer

const MANIFEST_PATH := "res://assets/chunks/manifest.json"

var load_radius := 760.0
var unload_radius := 960.0
var detail_range := 185.0
var prop_range := 240.0

var _mat_lib: MaterialLibrary
var _manifest: Array = []
var _loaded: Dictionary = {}      # cid -> Node3D
var _pending: Dictionary = {}     # cid -> entry (threaded async queue)
var _palm_mesh: ArrayMesh
var _lamp_mesh: ArrayMesh
var _timer := 0.0


func setup(mat_lib: MaterialLibrary) -> void:
	_mat_lib = mat_lib
	_build_prop_meshes()
	_load_manifest()


func set_graphics_preset(preset_idx: int) -> void:
	# 0 = ULTRA, 1 = BALANCED, 2 = 60FPS SMOOTH
	if preset_idx == 0:
		load_radius = 860.0
		unload_radius = 1080.0
		detail_range = 210.0
		prop_range = 270.0
	elif preset_idx == 1:
		load_radius = 680.0
		unload_radius = 880.0
		detail_range = 155.0
		prop_range = 200.0
	else:
		load_radius = 520.0
		unload_radius = 680.0
		detail_range = 105.0
		prop_range = 140.0

	for cid in _loaded.keys():
		var chunk_root: Node3D = _loaded[cid]
		_apply_hlod_ranges(chunk_root)


func _load_manifest() -> void:
	var f := FileAccess.open(MANIFEST_PATH, FileAccess.READ)
	if f == null:
		push_error("Missing chunk manifest: " + MANIFEST_PATH)
		return
	var parsed = JSON.parse_string(f.get_as_text())
	if parsed is Dictionary and parsed.has("chunks"):
		_manifest = parsed["chunks"]


func force_load_around(pos: Vector3) -> void:
	var p2 := Vector2(pos.x, pos.z)
	for entry in _manifest:
		var c2 := Vector2(float(entry["gx_center"]), float(entry["gz_center"]))
		if c2.distance_to(p2) <= load_radius:
			var cid: String = entry["id"]
			if _loaded.has(cid):
				continue
			var packed := load(entry["path"]) as PackedScene
			if packed != null:
				_instantiate_chunk(entry, packed)


func update_around(pos: Vector3, delta: float) -> void:
	var p2 := Vector2(pos.x, pos.z)

	# 1. Poll finished background threaded loads first (max 1 per frame for zero main-thread hitching!)
	for cid in _pending.keys():
		var entry: Dictionary = _pending[cid]
		var path: String = entry["path"]
		var status := ResourceLoader.load_threaded_get_status(path)
		if status == ResourceLoader.THREAD_LOAD_LOADED:
			var res := ResourceLoader.load_threaded_get(path)
			_pending.erase(cid)
			if res is PackedScene:
				_instantiate_chunk(entry, res as PackedScene)
			break
		elif status == ResourceLoader.THREAD_LOAD_FAILED or status == ResourceLoader.THREAD_LOAD_INVALID_RESOURCE:
			_pending.erase(cid)

	_timer += delta
	if _timer < 0.20:
		return
	_timer = 0.0

	# 2. Unload distant chunks
	for cid in _loaded.keys():
		var node: Node3D = _loaded[cid]
		var c2: Vector2 = node.get_meta("chunk_center")
		if c2.distance_to(p2) > unload_radius:
			node.queue_free()
			_loaded.erase(cid)

	# 3. Kick off non-blocking background resource loads for missing nearby chunks
	var reqs := 0
	for entry in _manifest:
		var cid: String = entry["id"]
		if _loaded.has(cid) or _pending.has(cid):
			continue
		var c2 := Vector2(float(entry["gx_center"]), float(entry["gz_center"]))
		if c2.distance_to(p2) <= load_radius:
			ResourceLoader.load_threaded_request(entry["path"])
			_pending[cid] = entry
			reqs += 1
			if reqs >= 3:
				break


func _instantiate_chunk(entry: Dictionary, packed: PackedScene) -> void:
	var cid: String = entry["id"]
	if _loaded.has(cid):
		return
	var chunk_root := Node3D.new()
	chunk_root.name = cid
	chunk_root.set_meta("chunk_center", Vector2(float(entry["gx_center"]), float(entry["gz_center"])))
	var scene_inst := packed.instantiate()
	if _mat_lib != null:
		_mat_lib.apply_to_tree(scene_inst)
	chunk_root.add_child(scene_inst)

	_add_multimesh_props(chunk_root, entry.get("palms", []), _palm_mesh, "Palms")
	_add_multimesh_props(chunk_root, entry.get("lamps", []), _lamp_mesh, "Lamps")
	_apply_hlod_ranges(chunk_root)

	add_child(chunk_root)
	_loaded[cid] = chunk_root


func _apply_hlod_ranges(node: Node) -> void:
	if node is GeometryInstance3D:
		var gi := node as GeometryInstance3D
		if "DetailsLOD0" in gi.name:
			gi.visibility_range_end = detail_range
			gi.visibility_range_end_margin = 16.0
		elif gi is MultiMeshInstance3D:
			gi.visibility_range_end = prop_range
			gi.visibility_range_end_margin = 20.0
	for c in node.get_children():
		_apply_hlod_ranges(c)


func _add_multimesh_props(parent: Node3D, items: Array, mesh: Mesh, label: String) -> void:
	if items.is_empty() or mesh == null:
		return
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = mesh
	mm.instance_count = items.size()
	for i in range(items.size()):
		var pt: Array = items[i]
		var basis := Basis(Vector3.UP, float(pt[3]))
		var xf := Transform3D(basis, Vector3(float(pt[0]), float(pt[1]), float(pt[2])))
		mm.set_instance_transform(i, xf)
	var mmi := MultiMeshInstance3D.new()
	mmi.name = label
	mmi.multimesh = mm
	parent.add_child(mmi)


func _build_prop_meshes() -> void:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var bark_mat := StandardMaterial3D.new()
	bark_mat.albedo_color = Color(0.42, 0.30, 0.19)
	bark_mat.roughness = 0.9
	st.set_material(bark_mat)

	var trunk_segs := 5
	var sides := 6
	var h_step := 1.4
	var x_bend := 0.0
	for s in range(trunk_segs):
		var y0 := s * h_step
		var y1 := (s + 1) * h_step
		var xb0 := x_bend
		var xb1 := x_bend + 0.14 * (s + 1) * 0.3
		x_bend = xb1
		var r0 := 0.24 - s * 0.025
		var r1 := 0.24 - (s + 1) * 0.025
		for k in range(sides):
			var a0 := (float(k) / sides) * TAU
			var a1 := (float(k + 1) / sides) * TAU
			var v0 := Vector3(xb0 + cos(a0) * r0, y0, sin(a0) * r0)
			var v1 := Vector3(xb0 + cos(a1) * r0, y0, sin(a1) * r0)
			var v2 := Vector3(xb1 + cos(a1) * r1, y1, sin(a1) * r1)
			var v3 := Vector3(xb1 + cos(a0) * r1, y1, sin(a0) * r1)
			st.add_triangle_fan([v0, v1, v2])
			st.add_triangle_fan([v0, v2, v3])
	st.generate_normals()
	_palm_mesh = st.commit()

	var leaf_st := SurfaceTool.new()
	leaf_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var leaf_mat := StandardMaterial3D.new()
	leaf_mat.albedo_color = Color(0.13, 0.44, 0.16)
	leaf_mat.roughness = 0.68
	leaf_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	leaf_st.set_material(leaf_mat)

	var crown := Vector3(x_bend, trunk_segs * h_step, 0.0)
	var frond_count := 7
	for f in range(frond_count):
		var ang := (float(f) / frond_count) * TAU
		var dir := Vector3(cos(ang), 0.0, sin(ang))
		var side_v := Vector3(-dir.z, 0.0, dir.x)
		var p_mid := crown + dir * 1.4 + Vector3(0.0, 0.55, 0.0)
		var p_tip := crown + dir * 2.8 - Vector3(0.0, 0.55, 0.0)
		leaf_st.add_triangle_fan([crown, p_mid + side_v * 0.55, p_tip])
		leaf_st.add_triangle_fan([crown, p_tip, p_mid - side_v * 0.55])
	leaf_st.generate_normals()
	_palm_mesh = leaf_st.commit(_palm_mesh)

	# Neighborhood Galvanized Streetlamp
	var pole_st := SurfaceTool.new()
	pole_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var steel_mat := StandardMaterial3D.new()
	steel_mat.albedo_color = Color(0.55, 0.58, 0.62)
	steel_mat.metallic = 0.72
	steel_mat.roughness = 0.35
	pole_st.set_material(steel_mat)

	var psides := 6
	var pr0 := 0.11
	var pr1 := 0.07
	var ph := 7.2
	for k in range(psides):
		var a0 := (float(k) / psides) * TAU
		var a1 := (float(k + 1) / psides) * TAU
		var b0 := Vector3(cos(a0) * pr0, 0.0, sin(a0) * pr0)
		var b1 := Vector3(cos(a1) * pr0, 0.0, sin(a1) * pr0)
		var t1 := Vector3(cos(a1) * pr1, ph, sin(a1) * pr1)
		var t0 := Vector3(cos(a0) * pr1, ph, sin(a0) * pr1)
		pole_st.add_triangle_fan([b0, b1, t1])
		pole_st.add_triangle_fan([b0, t1, t0])
	pole_st.add_triangle_fan([Vector3(-0.07, ph, 0.0), Vector3(0.07, ph, 0.0), Vector3(0.06, ph + 0.35, 1.5)])
	pole_st.add_triangle_fan([Vector3(-0.07, ph, 0.0), Vector3(0.06, ph + 0.35, 1.5), Vector3(-0.06, ph + 0.35, 1.5)])
	pole_st.generate_normals()
	_lamp_mesh = pole_st.commit()

	var bulb_st := SurfaceTool.new()
	bulb_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var bulb_mat := StandardMaterial3D.new()
	bulb_mat.albedo_color = Color(1.0, 0.92, 0.72)
	bulb_mat.emission_enabled = true
	bulb_mat.emission = Color(1.0, 0.85, 0.55)
	bulb_mat.emission_energy_multiplier = 2.2
	bulb_st.set_material(bulb_mat)
	var h0 := Vector3(0.0, ph + 0.25, 1.45)
	bulb_st.add_triangle_fan([h0 + Vector3(-0.22, 0, -0.35), h0 + Vector3(0.22, 0, -0.35), h0 + Vector3(0.22, 0, 0.35)])
	bulb_st.add_triangle_fan([h0 + Vector3(-0.22, 0, -0.35), h0 + Vector3(0.22, 0, 0.35), h0 + Vector3(-0.22, 0, 0.35)])
	bulb_st.generate_normals()
	_lamp_mesh = bulb_st.commit(_lamp_mesh)
