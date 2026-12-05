extends Node3D
class_name WorldLife

# Manages living Lagos details:
# - Moving Lagos Yellow Danfo buses & bridge sedans along Third Mainland Bridge
# - Buoyant Makoko wooden canoes pitching & rolling on Gerstner waves
# - Animated neighborhood pedestrians
# - Kickable RigidBody3D highway cones
# - Interactive Nigerian roadside Gala/Zobo kiosks
# - Glowing 3D GPS Waypoint beacon beam

var _player: Node3D
var _bridge_pts: Array = []
var _bridge_cum: PackedFloat32Array = PackedFloat32Array()
var _bridge_total_len := 1.0

var _vehicles: Array = []
var _vehicle_meshes: Dictionary = {}
var _canoes: Array = []
var _ped_mmi: MultiMeshInstance3D
var _ped_agents: Array = []
var _kiosks: Array = []
var _waypoint_beacon: Node3D
var _wave_time := 0.0


func setup(player: Node3D, minimap_data: Dictionary) -> void:
	_player = player
	_bridge_pts = minimap_data.get("bridge", {}).get("pts_xyz", [])
	_precompute_bridge_curve()
	_build_danfo_and_car_meshes()
	_spawn_bridge_traffic()
	_spawn_lagoon_canoes(minimap_data.get("canoe_spawns", []))
	_spawn_kiosks(minimap_data.get("kiosks", []))
	_spawn_pedestrians(minimap_data.get("roads", []))
	_spawn_physics_cones()
	_build_waypoint_beacon()


func get_nearby_kiosk(pos: Vector3) -> Dictionary:
	for k_raw in _kiosks:
		var k: Dictionary = k_raw
		var kpos := Vector3(float(k["gx"]), float(k["gy"]), float(k["gz"]))
		if pos.distance_to(kpos) <= 4.8:
			return k
	return {}


func set_waypoint(has_wp: bool, xz: Vector2) -> void:
	if _waypoint_beacon == null:
		return
	_waypoint_beacon.visible = has_wp
	if has_wp:
		_waypoint_beacon.position = Vector3(xz.x, 0.0, xz.y)


func _precompute_bridge_curve() -> void:
	if _bridge_pts.size() < 2:
		return
	var acc := 0.0
	_bridge_cum.append(0.0)
	for i in range(1, _bridge_pts.size()):
		var p0: Array = _bridge_pts[i - 1]
		var p1: Array = _bridge_pts[i]
		var seg := Vector3(float(p1[0]) - float(p0[0]), float(p1[1]) - float(p0[1]), float(p1[2]) - float(p0[2])).length()
		acc += seg
		_bridge_cum.append(acc)
	_bridge_total_len = maxf(1.0, acc)


func _sample_bridge_frame(dist_m: float) -> Dictionary:
	if _bridge_pts.size() < 2:
		return {"pos": Vector3.ZERO, "fwd": Vector3.FORWARD, "right": Vector3.RIGHT}
	var d := clampf(dist_m, 0.0, _bridge_total_len)
	var idx := 0
	while idx < _bridge_cum.size() - 2 and _bridge_cum[idx + 1] < d:
		idx += 1
	var span := maxf(0.001, _bridge_cum[idx + 1] - _bridge_cum[idx])
	var alpha := (d - _bridge_cum[idx]) / span
	var a: Array = _bridge_pts[idx]
	var b: Array = _bridge_pts[idx + 1]
	var pa := Vector3(float(a[0]), float(a[1]), float(a[2]))
	var pb := Vector3(float(b[0]), float(b[1]), float(b[2]))
	var pos := pa.lerp(pb, alpha)
	var fwd := (pb - pa).normalized()
	var right := fwd.cross(Vector3.UP).normalized()
	return {"pos": pos, "fwd": fwd, "right": right}


func _spawn_bridge_traffic() -> void:
	if _bridge_pts.size() < 4:
		return
	var total := 22
	for i in range(total):
		var is_danfo := (i % 2 == 0)
		var mi := MeshInstance3D.new()
		mi.mesh = _vehicle_meshes["danfo" if is_danfo else ("sedan_silver" if i % 3 == 0 else "sedan_blue")]
		mi.visibility_range_end = 460.0
		mi.visibility_range_end_margin = 30.0
		add_child(mi)
		var dir_sign := 1.0 if (i % 2 == 0) else -1.0
		# Place lane cleanly inside dual carriageway (+/- 5.8m or +/- 8.4m from median)
		var lane_lat := dir_sign * (5.6 if (i % 4 < 2) else 8.6)
		# Put initial Danfo buses right near player spawn on bridge (~48% along bridge!)
		var start_d := _bridge_total_len * (0.10 + float(i) * (0.82 / float(total)))
		if i == 0:
			start_d = _bridge_total_len * 0.482
			lane_lat = 5.4
			dir_sign = 1.0
		elif i == 1:
			start_d = _bridge_total_len * 0.512
			lane_lat = -5.4
			dir_sign = -1.0
		elif i == 2:
			start_d = _bridge_total_len * 0.525
			lane_lat = 8.2
			dir_sign = 1.0
		_vehicles.append({
			"node": mi,
			"dist": start_d,
			"dir": dir_sign,
			"lane": lane_lat,
			"base_speed": 15.5 + float((i * 7) % 8),
			"cur_speed": 15.5,
		})


func _spawn_lagoon_canoes(spawns: Array) -> void:
	var canoe_mesh := _build_canoe_mesh()
	for i in range(spawns.size()):
		var cs: Dictionary = spawns[i]
		var mi := MeshInstance3D.new()
		mi.mesh = canoe_mesh
		mi.position = Vector3(float(cs["gx"]), LagoonWavePhysics.WATER_BASE_Y, float(cs["gz"]))
		mi.rotation.y = float(cs["yaw"])
		mi.visibility_range_end = 360.0
		add_child(mi)
		_canoes.append({
			"node": mi,
			"home_xz": Vector2(float(cs["gx"]), float(cs["gz"])),
			"yaw": float(cs["yaw"]),
			"drift_amp": 1.2 + float(i % 4) * 0.4,
			"phase": float(i) * 0.85,
		})


func _spawn_kiosks(kiosks: Array) -> void:
	var kiosk_mesh := _build_kiosk_mesh()
	for k_raw in kiosks:
		var k: Dictionary = k_raw
		_kiosks.append(k)
		var mi := MeshInstance3D.new()
		mi.mesh = kiosk_mesh
		mi.position = Vector3(float(k["gx"]), float(k["gy"]), float(k["gz"]))
		mi.visibility_range_end = 260.0
		add_child(mi)


func _spawn_pedestrians(roads: Array) -> void:
	var ped_mesh := _build_pedestrian_mesh()
	var segments: Array = []
	for r_raw in roads:
		var r: Dictionary = r_raw
		if int(r["tier"]) >= 1:
			var pts: Array = r["pts"]
			if pts.size() >= 2:
				var p0 := Vector2(float(pts[0][0]), float(pts[0][1]))
				var p1 := Vector2(float(pts[pts.size() - 1][0]), float(pts[pts.size() - 1][1]))
				if p0.distance_to(p1) > 25.0:
					segments.append([p0, p1])
	if segments.is_empty():
		return

	var count := 36
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = ped_mesh
	mm.instance_count = count

	var colors := [
		Color(0.12, 0.62, 0.34),
		Color(0.88, 0.68, 0.16),
		Color(0.84, 0.24, 0.24),
		Color(0.18, 0.42, 0.84),
		Color(0.92, 0.90, 0.84),
	]
	for i in range(count):
		var seg: Array = segments[i % segments.size()]
		var a: Vector2 = seg[0]
		var b: Vector2 = seg[1]
		var dir2 := (b - a).normalized()
		var nrm2 := Vector2(-dir2.y, dir2.x) * (4.2 if (i % 2 == 0) else -4.2)
		_ped_agents.append({
			"a": a + nrm2,
			"b": b + nrm2,
			"t": fmod(float(i) * 0.23, 1.0),
			"dir": 1.0 if (i % 2 == 0) else -1.0,
			"speed": 1.35 + float(i % 4) * 0.22,
		})
		mm.set_instance_color(i, colors[i % colors.size()])

	_ped_mmi = MultiMeshInstance3D.new()
	_ped_mmi.name = "LagosPedestrians"
	_ped_mmi.multimesh = mm
	_ped_mmi.visibility_range_end = 220.0
	add_child(_ped_mmi)


func _spawn_physics_cones() -> void:
	if _bridge_pts.size() < 12:
		return
	var cone_mesh := _build_cone_mesh()
	var cone_shape := CylinderShape3D.new()
	cone_shape.radius = 0.22
	cone_shape.height = 0.68

	for k in range(8):
		var dist_m := _bridge_total_len * (0.46 + float(k) * 0.012)
		var f := _sample_bridge_frame(dist_m)
		var pos: Vector3 = f["pos"] + (f["right"] as Vector3) * (10.5 if k % 2 == 0 else -10.5) + Vector3(0.0, 0.42, 0.0)
		var rb := RigidBody3D.new()
		rb.mass = 2.5
		rb.position = pos
		var col := CollisionShape3D.new()
		col.shape = cone_shape
		rb.add_child(col)
		var mi := MeshInstance3D.new()
		mi.mesh = cone_mesh
		mi.visibility_range_end = 150.0
		rb.add_child(mi)
		add_child(rb)


func _build_waypoint_beacon() -> void:
	_waypoint_beacon = Node3D.new()
	_waypoint_beacon.visible = false
	var pillar := MeshInstance3D.new()
	var cyl := CylinderMesh.new()
	cyl.top_radius = 0.65
	cyl.bottom_radius = 0.95
	cyl.height = 120.0
	pillar.mesh = cyl
	pillar.position = Vector3(0.0, 60.0, 0.0)
	var mat := StandardMaterial3D.new()
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.albedo_color = Color(0.98, 0.78, 0.16, 0.34)
	mat.emission_enabled = true
	mat.emission = Color(0.98, 0.78, 0.16)
	mat.emission_energy_multiplier = 1.8
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	pillar.material_override = mat
	_waypoint_beacon.add_child(pillar)
	add_child(_waypoint_beacon)


func _process(delta: float) -> void:
	var dt := minf(delta, 0.05)
	_wave_time += dt
	var ppos := _player.global_position if _player != null else Vector3(1e6, 0, 1e6)

	# 1. Animate Third Mainland Bridge Danfo Buses & Cars
	for v_raw in _vehicles:
		var v: Dictionary = v_raw
		var node: MeshInstance3D = v["node"]
		var target_spd: float = float(v["base_speed"])
		if node.global_position.distance_to(ppos) < 12.0:
			target_spd = 0.0
		v["cur_speed"] = lerpf(float(v["cur_speed"]), target_spd, clampf(dt * 4.5, 0.0, 1.0))
		var d: float = float(v["dist"]) + float(v["dir"]) * float(v["cur_speed"]) * dt
		if d > _bridge_total_len - 20.0:
			d = 20.0
		elif d < 20.0:
			d = _bridge_total_len - 20.0
		v["dist"] = d

		var fr := _sample_bridge_frame(d)
		var f_fwd: Vector3 = fr["fwd"] * float(v["dir"])
		var f_right: Vector3 = fr["right"]
		var f_up := f_right.cross(fr["fwd"]).normalized()
		var pos: Vector3 = (fr["pos"] as Vector3) + f_right * float(v["lane"]) + Vector3(0.0, 0.06, 0.0)
		var basis := Basis(f_fwd.cross(f_up).normalized(), f_up, -f_fwd)
		node.global_transform = Transform3D(basis, pos)

	# 2. Buoyant Makoko Canoes pitching & rolling smoothly on 3D Gerstner waves!
	for c_raw in _canoes:
		var c: Dictionary = c_raw
		var cnode: MeshInstance3D = c["node"]
		var hxz: Vector2 = c["home_xz"]
		var drift := Vector2(sin(_wave_time * 0.4 + float(c["phase"])), cos(_wave_time * 0.32 + float(c["phase"]))) * float(c["drift_amp"])
		var cur_xz := hxz + drift
		var w := LagoonWavePhysics.sample_wave(cur_xz, _wave_time)
		var up: Vector3 = w["normal"]
		var yaw: float = float(c["yaw"]) + sin(_wave_time * 0.5 + float(c["phase"])) * 0.14
		var base_fwd := Vector3(-sin(yaw), 0.0, -cos(yaw))
		var right := base_fwd.cross(up).normalized()
		var fwd := up.cross(right).normalized()
		cnode.global_transform = Transform3D(Basis(right, up, -fwd), Vector3(cur_xz.x, float(w["y"]) + 0.06, cur_xz.y))

	# 3. Animate Pedestrians
	if _ped_mmi != null and _ped_mmi.multimesh != null:
		var mm := _ped_mmi.multimesh
		for i in range(_ped_agents.size()):
			var ag: Dictionary = _ped_agents[i]
			var a: Vector2 = ag["a"]
			var b: Vector2 = ag["b"]
			var seg_len := maxf(1.0, a.distance_to(b))
			var t_val: float = float(ag["t"]) + (float(ag["dir"]) * float(ag["speed"]) / seg_len) * dt
			if t_val >= 1.0:
				t_val = 1.0
				ag["dir"] = -1.0
			elif t_val <= 0.0:
				t_val = 0.0
				ag["dir"] = 1.0
			ag["t"] = t_val
			var pos2 := a.lerp(b, t_val)
			var d2 := (b - a).normalized() * float(ag["dir"])
			var yaw := atan2(-d2.x, -d2.y)
			var bob := absf(sin((_wave_time * 7.5 + float(i)))) * 0.05
			mm.set_instance_transform(i, Transform3D(Basis(Vector3.UP, yaw), Vector3(pos2.x, 0.08 + bob, pos2.y)))

	if _waypoint_beacon != null and _waypoint_beacon.visible:
		_waypoint_beacon.rotate_y(dt * 0.8)


func _add_box(st: SurfaceTool, center: Vector3, sz: Vector3) -> void:
	var h := sz * 0.5
	var c := [
		center + Vector3(-h.x, -h.y, -h.z), center + Vector3(h.x, -h.y, -h.z),
		center + Vector3(h.x, -h.y, h.z), center + Vector3(-h.x, -h.y, h.z),
		center + Vector3(-h.x, h.y, -h.z), center + Vector3(h.x, h.y, -h.z),
		center + Vector3(h.x, h.y, h.z), center + Vector3(-h.x, h.y, h.z),
	]
	for q in [
		[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [4, 5, 6, 7], [3, 2, 1, 0]
	]:
		st.add_triangle_fan([c[q[0]], c[q[1]], c[q[2]]])
		st.add_triangle_fan([c[q[0]], c[q[2]], c[q[3]]])


func _build_danfo_and_car_meshes() -> void:
	# 1. Iconic Lagos Yellow Danfo Bus (Yellow body + TWO iconic black side stripes + glass + wheels)
	var m_danfo: ArrayMesh = null
	var parts := [
		{"col": Color(0.96, 0.72, 0.02), "rough": 0.36, "boxes": [[Vector3(0, 1.05, 0), Vector3(1.88, 1.48, 4.65)]]},
		{"col": Color(0.06, 0.06, 0.07), "rough": 0.45, "boxes": [
			[Vector3(0, 0.88, 0), Vector3(1.92, 0.12, 4.68)],
			[Vector3(0, 0.62, 0), Vector3(1.92, 0.12, 4.68)],
			[Vector3(0, 0.34, 2.34), Vector3(1.86, 0.24, 0.14)],
			[Vector3(0, 0.34, -2.34), Vector3(1.86, 0.24, 0.14)],
			[Vector3(-0.84, 0.34, 1.42), Vector3(0.24, 0.68, 0.68)],
			[Vector3(0.84, 0.34, 1.42), Vector3(0.24, 0.68, 0.68)],
			[Vector3(-0.84, 0.34, -1.42), Vector3(0.24, 0.68, 0.68)],
			[Vector3(0.84, 0.34, -1.42), Vector3(0.24, 0.68, 0.68)],
		]},
		{"col": Color(0.10, 0.16, 0.22), "rough": 0.15, "boxes": [
			[Vector3(0, 1.38, -2.33), Vector3(1.68, 0.56, 0.06)],
			[Vector3(0, 1.38, 0.1), Vector3(1.91, 0.44, 3.8)],
		]},
		{"col": Color(1.0, 0.94, 0.75), "rough": 0.2, "emit": Color(1.0, 0.9, 0.6), "boxes": [
			[Vector3(-0.68, 0.68, -2.35), Vector3(0.28, 0.18, 0.06)],
			[Vector3(0.68, 0.68, -2.35), Vector3(0.28, 0.18, 0.06)],
		]},
		{"col": Color(0.88, 0.12, 0.10), "rough": 0.2, "emit": Color(0.9, 0.1, 0.08), "boxes": [
			[Vector3(-0.72, 0.68, 2.35), Vector3(0.24, 0.18, 0.06)],
			[Vector3(0.72, 0.68, 2.35), Vector3(0.24, 0.18, 0.06)],
		]},
	]
	for p in parts:
		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		var mat := StandardMaterial3D.new()
		mat.albedo_color = p["col"]
		mat.roughness = float(p["rough"])
		if p.has("emit"):
			mat.emission_enabled = true
			mat.emission = p["emit"]
			mat.emission_energy_multiplier = 2.0
		st.set_material(mat)
		for bx in p["boxes"]:
			_add_box(st, bx[0], bx[1])
		st.generate_normals()
		m_danfo = st.commit(m_danfo)
	_vehicle_meshes["danfo"] = m_danfo

	# 2. Sedans (Silver & Lagos Deep Blue)
	var sedan_defs := [
		{"key": "sedan_silver", "col": Color(0.76, 0.78, 0.80)},
		{"key": "sedan_blue", "col": Color(0.11, 0.26, 0.56)},
	]
	for sd_def in sedan_defs:
		var key: String = sd_def["key"]
		var body_col: Color = sd_def["col"]
		var st_s := SurfaceTool.new()
		st_s.begin(Mesh.PRIMITIVE_TRIANGLES)
		var smat := StandardMaterial3D.new()
		smat.albedo_color = body_col
		smat.metallic = 0.55
		smat.roughness = 0.28
		st_s.set_material(smat)
		_add_box(st_s, Vector3(0, 0.64, 0), Vector3(1.82, 0.64, 4.35))
		_add_box(st_s, Vector3(0, 1.15, 0.15), Vector3(1.56, 0.50, 2.25))
		st_s.generate_normals()
		var car_m := st_s.commit()

		var st_w := SurfaceTool.new()
		st_w.begin(Mesh.PRIMITIVE_TRIANGLES)
		var wmat := StandardMaterial3D.new()
		wmat.albedo_color = Color(0.08, 0.09, 0.11)
		wmat.roughness = 0.72
		st_w.set_material(wmat)
		for wx in [-0.82, 0.82]:
			for wz in [-1.35, 1.35]:
				_add_box(st_w, Vector3(wx, 0.30, wz), Vector3(0.22, 0.60, 0.60))
		_add_box(st_w, Vector3(0, 1.16, 0.15), Vector3(1.59, 0.38, 1.95))
		st_w.generate_normals()
		_vehicle_meshes[key] = st_w.commit(car_m)


func _build_canoe_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var wood := StandardMaterial3D.new()
	wood.albedo_color = Color(0.32, 0.21, 0.12)
	wood.roughness = 0.88
	wood.cull_mode = BaseMaterial3D.CULL_DISABLED
	st.set_material(wood)

	# Tapered Makoko dugout plank canoe (4.8m long along Z)
	var bow := Vector3(0, 0.44, -2.45)
	var stern := Vector3(0, 0.42, 2.45)
	var keels := [Vector3(0, -0.14, -1.35), Vector3(0, -0.16, 0.0), Vector3(0, -0.14, 1.35)]
	var port := [Vector3(-0.36, 0.32, -1.35), Vector3(-0.46, 0.30, 0.0), Vector3(-0.34, 0.32, 1.35)]
	var stbd := [Vector3(0.36, 0.32, -1.35), Vector3(0.46, 0.30, 0.0), Vector3(0.34, 0.32, 1.35)]

	st.add_triangle_fan([bow, stbd[0], keels[0]])
	st.add_triangle_fan([bow, keels[0], port[0]])
	st.add_triangle_fan([stern, keels[2], stbd[2]])
	st.add_triangle_fan([stern, port[2], keels[2]])
	for k in range(2):
		st.add_triangle_fan([port[k], keels[k], keels[k + 1]])
		st.add_triangle_fan([port[k], keels[k + 1], port[k + 1]])
		st.add_triangle_fan([keels[k], stbd[k], stbd[k + 1]])
		st.add_triangle_fan([keels[k], stbd[k + 1], keels[k + 1]])
	# Cross wooden thwarts
	_add_box(st, Vector3(0, 0.24, -0.55), Vector3(0.76, 0.06, 0.24))
	_add_box(st, Vector3(0, 0.24, 0.55), Vector3(0.74, 0.06, 0.24))
	st.generate_normals()
	return st.commit()


func _build_kiosk_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var wood := StandardMaterial3D.new()
	wood.albedo_color = Color(0.46, 0.30, 0.16)
	wood.roughness = 0.85
	st.set_material(wood)
	_add_box(st, Vector3(0, 0.55, 0), Vector3(1.85, 1.1, 1.2))
	_add_box(st, Vector3(0, 1.35, 0), Vector3(0.08, 2.5, 0.08))
	st.generate_normals()
	var km := st.commit()

	var ust := SurfaceTool.new()
	ust.begin(Mesh.PRIMITIVE_TRIANGLES)
	var um := StandardMaterial3D.new()
	um.albedo_color = Color(0.92, 0.22, 0.14)
	um.roughness = 0.55
	um.cull_mode = BaseMaterial3D.CULL_DISABLED
	ust.set_material(um)
	var top := Vector3(0, 2.88, 0)
	for s in range(6):
		var a0 := (float(s) / 6.0) * TAU
		var a1 := (float(s + 1) / 6.0) * TAU
		ust.add_triangle_fan([top, Vector3(cos(a0) * 1.45, 2.38, sin(a0) * 1.45), Vector3(cos(a1) * 1.45, 2.38, sin(a1) * 1.45)])
	ust.generate_normals()
	return ust.commit(km)


func _build_pedestrian_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var mat := StandardMaterial3D.new()
	mat.vertex_color_use_as_albedo = true
	mat.roughness = 0.72
	st.set_material(mat)
	# Silhouette figure taking instance color for vibrant outfit + head/legs
	_add_box(st, Vector3(-0.10, 0.42, 0), Vector3(0.14, 0.84, 0.16))
	_add_box(st, Vector3(0.10, 0.42, 0), Vector3(0.14, 0.84, 0.16))
	_add_box(st, Vector3(0, 1.14, 0), Vector3(0.42, 0.62, 0.24))
	_add_box(st, Vector3(0, 1.59, 0), Vector3(0.22, 0.24, 0.22))
	st.generate_normals()
	return st.commit()


func _build_cone_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var cmat := StandardMaterial3D.new()
	cmat.albedo_color = Color(0.96, 0.40, 0.04)
	cmat.roughness = 0.42
	st.set_material(cmat)
	_add_box(st, Vector3(0, 0.03, 0), Vector3(0.44, 0.06, 0.44))
	_add_box(st, Vector3(0, 0.36, 0), Vector3(0.24, 0.60, 0.24))
	st.generate_normals()
	return st.commit()
