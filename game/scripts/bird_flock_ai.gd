extends MultiMeshInstance3D
class_name BirdFlockAI

# Interactive Lagos cattle egrets / seabirds: perched birds dynamically startle into climbing flight
# when the player approaches, runs, or jumps nearby, then soar in boid circles over Lagos Lagoon & Makoko.

const TOTAL_BIRDS := 64
const STATE_PERCHED := 0
const STATE_TAKEOFF := 1
const STATE_SOARING := 2

var _positions: PackedVector3Array
var _velocities: PackedVector3Array
var _home_perches: PackedVector3Array
var _states: PackedInt32Array
var _timers: PackedFloat32Array
var _phases: PackedFloat32Array
var _player: Node3D
var _circle_center := Vector3(-165.0, 26.0, -180.0)


func setup(player: Node3D, bridge_pts: Array, canoe_spawns: Array) -> void:
	_player = player
	var bird_mesh := _build_egret_mesh()
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = bird_mesh
	mm.instance_count = TOTAL_BIRDS
	multimesh = mm

	_positions.resize(TOTAL_BIRDS)
	_velocities.resize(TOTAL_BIRDS)
	_home_perches.resize(TOTAL_BIRDS)
	_states.resize(TOTAL_BIRDS)
	_timers.resize(TOTAL_BIRDS)
	_phases.resize(TOTAL_BIRDS)

	# Build perch candidates right near spawn on Third Mainland Bridge parapets, Makoko stilt edge & canoes
	var perches: Array[Vector3] = []
	for k in range(bridge_pts.size()):
		if k % 3 == 0:
			var pt: Array = bridge_pts[k]
			var bx := float(pt[0])
			var by := float(pt[1]) + 1.05
			var bz := float(pt[2])
			var side := 12.1 if (k % 2 == 0) else -12.1
			perches.append(Vector3(bx + side, by, bz))
	for cs_raw in canoe_spawns:
		var cs: Dictionary = cs_raw
		perches.append(Vector3(float(cs["gx"]), 0.35, float(cs["gz"])))
	# Add curated Makoko & Ebute Metta perch spots so wildlife fills every neighborhood
	perches.append(Vector3(-192.0, 13.7, -304.0))
	perches.append(Vector3(-214.0, 13.7, -318.0))
	perches.append(Vector3(-195.0, 13.7, -280.0))
	perches.append(Vector3(-196.0, 14.0, -342.0))
	perches.append(Vector3(-218.0, 14.0, -356.0))
	perches.append(Vector3(-188.0, 14.0, -368.0))
	perches.append(Vector3(-140.0, 4.2, -820.0))
	perches.append(Vector3(-170.0, 4.4, -760.0))

	if perches.is_empty():
		perches.append(Vector3(-200.0, 13.8, -300.0))

	for i in range(TOTAL_BIRDS):
		_phases[i] = float(i) * 0.37
		if i < 24:
			var p: Vector3 = perches[i % perches.size()]
			p += Vector3(sin(float(i) * 2.1) * 1.6, 0.0, cos(float(i) * 1.7) * 1.6)
			_positions[i] = p
			_home_perches[i] = p
			_velocities[i] = Vector3(cos(float(i)), 0.0, sin(float(i)))
			_states[i] = STATE_PERCHED
			_timers[i] = 0.0
		else:
			var ang := float(i - 24) * (TAU / 40.0)
			var rad := 55.0 + float((i * 19) % 180)
			var h := 20.0 + float((i * 11) % 24)
			var pos := _circle_center + Vector3(cos(ang) * rad, h, sin(ang) * rad)
			var tang := Vector3(-sin(ang), 0.0, cos(ang)) * (11.5 + float(i % 4) * 1.2)
			_positions[i] = pos
			_home_perches[i] = perches[i % perches.size()]
			_velocities[i] = tang
			_states[i] = STATE_SOARING
			_timers[i] = 5.0 + float(i % 7) * 2.5

	_sync_multimesh()


func force_startle_near(pos: Vector3, radius: float = 34.0) -> void:
	for i in range(TOTAL_BIRDS):
		if _states[i] == STATE_PERCHED and _positions[i].distance_to(pos) < radius:
			_trigger_takeoff(i, pos)


func _trigger_takeoff(i: int, threat: Vector3) -> void:
	_states[i] = STATE_TAKEOFF
	_timers[i] = 2.6 + float(i % 3) * 0.4
	var away := (_positions[i] - threat)
	away.y = 0.0
	if away.length_squared() < 0.01:
		away = Vector3(1.0, 0.0, 0.3)
	away = away.normalized()
	_velocities[i] = away * 10.5 + Vector3(sin(float(i)) * 2.0, 5.2, cos(float(i)) * 2.0)


func _process(delta: float) -> void:
	var dt := minf(delta, 0.05)
	var player_pos := _player.global_position if _player != null else Vector3(-203.0, 12.7, -306.0)
	_circle_center = player_pos.lerp(Vector3(-165.0, player_pos.y + 18.0, -240.0), 0.35)
	var is_jumping := (_player != null and _player is CharacterBody3D and not (_player as CharacterBody3D).is_on_floor())
	var alert_r := 21.0 if is_jumping else 15.5

	for i in range(TOTAL_BIRDS):
		var st := _states[i]
		var pos := _positions[i]
		var vel := _velocities[i]

		if st == STATE_PERCHED:
			if pos.distance_to(player_pos) < alert_r:
				_trigger_takeoff(i, player_pos)
			else:
				# Gentle idle head look turn
				_timers[i] += dt
				if fmod(_timers[i] + float(i), 4.0) < 0.05:
					vel = Vector3(sin(float(i) + _timers[i]), 0.0, cos(float(i) + _timers[i])).normalized()
					_velocities[i] = vel
		elif st == STATE_TAKEOFF:
			_timers[i] -= dt
			vel.y = lerpf(vel.y, 3.6, dt * 1.5)
			pos += vel * dt
			if _timers[i] <= 0.0:
				_states[i] = STATE_SOARING
				_timers[i] = 16.0 + float(i % 9)
		else:
			# Boid circling flight over Third Mainland Bridge & Lagoon
			_timers[i] -= dt
			var target_alt := _circle_center.y + 12.0 + sin(float(i) * 0.7) * 9.0
			var to_center := _circle_center - pos
			var horiz := Vector3(to_center.x, 0.0, to_center.z)
			var dist_c := horiz.length()
			var orbit_r := 48.0 + float((i * 13) % 130)
			var tang := Vector3(-horiz.z, 0.0, horiz.x).normalized() if dist_c > 1.0 else Vector3(1.0, 0.0, 0.0)
			var radial_pull := horiz.normalized() * clampf((dist_c - orbit_r) * 0.04, -1.2, 1.5)
			var desired := (tang + radial_pull).normalized() * (11.5 + float(i % 5) * 0.9)
			desired.y = clampf((target_alt - pos.y) * 0.65, -2.5, 2.8)
			vel = vel.lerp(desired, clampf(dt * 1.8, 0.0, 1.0))
			pos += vel * dt

			# Occasionally return to home perch if far from player threat
			if i < 24 and _timers[i] <= 0.0 and _home_perches[i].distance_to(player_pos) > 28.0:
				pos = pos.lerp(_home_perches[i], clampf(dt * 0.85, 0.0, 1.0))
				if pos.distance_to(_home_perches[i]) < 1.2:
					pos = _home_perches[i]
					vel = Vector3(cos(float(i)), 0.0, sin(float(i)))
					_states[i] = STATE_PERCHED

		_positions[i] = pos
		_velocities[i] = vel

	_sync_multimesh()


func _sync_multimesh() -> void:
	if multimesh == null:
		return
	for i in range(TOTAL_BIRDS):
		var pos := _positions[i]
		var fwd := _velocities[i]
		var st := _states[i]
		if st == STATE_PERCHED:
			fwd.y = 0.0
		if fwd.length_squared() < 0.001:
			fwd = Vector3(0.0, 0.0, -1.0)
		fwd = fwd.normalized()
		var up := Vector3.UP
		if absf(fwd.dot(up)) > 0.95:
			up = Vector3.RIGHT
		var right := fwd.cross(up).normalized()
		var ortho_up := right.cross(fwd).normalized()
		# Godot Transform3D: +X right, +Y up, -Z forward
		var basis := Basis(right, ortho_up, -fwd)
		var sc := 1.45 if (i % 3 == 0) else 1.25
		multimesh.set_instance_transform(i, Transform3D(basis.scaled(Vector3(sc, sc, sc)), pos))
		var flap_amp := 0.02 if st == STATE_PERCHED else (1.0 if st == STATE_TAKEOFF else 0.65)
		multimesh.set_instance_custom_data(i, Color(_phases[i], flap_amp, float(st), 1.0))


func _build_egret_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var shader_mat := ShaderMaterial.new()
	shader_mat.shader = load("res://assets/shaders/bird_wing.gdshader") as Shader
	st.set_material(shader_mat)

	# Slender white body aligned along -Z forward, wingtips at +/-0.55 X
	var nose := Vector3(0.0, 0.02, -0.34)
	var chest := Vector3(0.0, -0.02, -0.10)
	var back := Vector3(0.0, 0.06, 0.02)
	var tail := Vector3(0.0, 0.03, 0.28)
	var r_body := Vector3(0.07, 0.01, -0.02)
	var l_body := Vector3(-0.07, 0.01, -0.02)

	# Body prism
	st.add_triangle_fan([nose, r_body, back])
	st.add_triangle_fan([nose, back, l_body])
	st.add_triangle_fan([nose, chest, r_body])
	st.add_triangle_fan([nose, l_body, chest])
	st.add_triangle_fan([back, r_body, tail])
	st.add_triangle_fan([back, tail, l_body])

	# Left & Right tapered wings (VERTEX.x magnitude drives GPU wing flap!)
	var lw_root_f := Vector3(-0.05, 0.04, -0.09)
	var lw_root_b := Vector3(-0.05, 0.03, 0.08)
	var lw_mid_f := Vector3(-0.28, 0.05, -0.05)
	var lw_mid_b := Vector3(-0.26, 0.03, 0.09)
	var lw_tip := Vector3(-0.56, 0.04, 0.06)
	st.add_triangle_fan([lw_root_f, lw_mid_f, lw_mid_b])
	st.add_triangle_fan([lw_root_f, lw_mid_b, lw_root_b])
	st.add_triangle_fan([lw_mid_f, lw_tip, lw_mid_b])

	var rw_root_f := Vector3(0.05, 0.04, -0.09)
	var rw_root_b := Vector3(0.05, 0.03, 0.08)
	var rw_mid_f := Vector3(0.28, 0.05, -0.05)
	var rw_mid_b := Vector3(0.26, 0.03, 0.09)
	var rw_tip := Vector3(0.56, 0.04, 0.06)
	st.add_triangle_fan([rw_root_f, rw_mid_b, rw_mid_f])
	st.add_triangle_fan([rw_root_f, rw_root_b, rw_mid_b])
	st.add_triangle_fan([rw_mid_f, rw_mid_b, rw_tip])

	st.generate_normals()
	return st.commit()
