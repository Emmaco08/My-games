extends Node3D

var _mat_lib: MaterialLibrary
var _streamer: ChunkStreamer
var _player: PlayerController
var _hud: MobileHud
var _minimap_data: Dictionary = {}

var _tour_mode := false
var _tour_step := 0
var _tour_cam: Camera3D


func _ready() -> void:
	_tour_mode = "--showcase-tour" in OS.get_cmdline_user_args()
	_minimap_data = _load_minimap_data()

	_mat_lib = MaterialLibrary.new()
	_setup_sky_and_sun()
	_setup_lagoon_water()
	_setup_bridge()

	_streamer = ChunkStreamer.new()
	_streamer.name = "ChunkStreamer"
	add_child(_streamer)
	_streamer.setup(_mat_lib)

	var spawn: Dictionary = _minimap_data.get("spawn", {})
	var spawn_pos := Vector3(
		float(spawn.get("gx", -548.0)),
		0.55,
		float(spawn.get("gz", -185.0))
	)
	var dir_xz := Vector2(
		float(spawn.get("dir_gx", 1.0)),
		float(spawn.get("dir_gz", 0.0))
	)

	_streamer.force_load_around(spawn_pos)

	_player = PlayerController.new()
	_player.name = "Player"
	_player.position = spawn_pos
	add_child(_player)
	_player.set_initial_facing(dir_xz)
	_player.force_pose_update()

	_hud = MobileHud.new()
	_hud.name = "MobileHud"
	_hud.setup(_player, _minimap_data)
	add_child(_hud)

	if _tour_mode:
		_tour_cam = Camera3D.new()
		_tour_cam.fov = 62.0
		_tour_cam.far = 1800.0
		add_child(_tour_cam)


func _load_minimap_data() -> Dictionary:
	var f := FileAccess.open("res://assets/data/minimap_data.json", FileAccess.READ)
	if f == null:
		return {}
	var parsed = JSON.parse_string(f.get_as_text())
	return parsed if parsed is Dictionary else {}


func _setup_sky_and_sun() -> void:
	var sun := DirectionalLight3D.new()
	sun.name = "LagosSun"
	sun.rotation_degrees = Vector3(-34.0, 42.0, 0.0)
	sun.light_color = Color(1.0, 0.90, 0.74)
	sun.light_energy = 1.45
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 220.0
	add_child(sun)

	var env := Environment.new()
	env.background_mode = Environment.BG_SKY
	var sky := Sky.new()
	var sky_mat := ProceduralSkyMaterial.new()
	sky_mat.sky_top_color = Color(0.14, 0.42, 0.78)
	sky_mat.sky_horizon_color = Color(0.88, 0.78, 0.64)
	sky_mat.ground_bottom_color = Color(0.10, 0.20, 0.25)
	sky_mat.ground_horizon_color = Color(0.70, 0.68, 0.62)
	sky_mat.sun_angle_max = 18.0
	sky.sky_material = sky_mat
	env.sky = sky
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_sky_contribution = 0.65
	env.fog_enabled = true
	env.fog_light_color = Color(0.76, 0.79, 0.82)
	env.fog_density = 0.00055
	env.fog_sky_affect = 0.35

	var world_env := WorldEnvironment.new()
	world_env.name = "LagosWorldEnv"
	world_env.environment = env
	add_child(world_env)


func _setup_lagoon_water() -> void:
	var water_mesh := PlaneMesh.new()
	water_mesh.size = Vector2(2600.0, 2600.0)
	water_mesh.subdivide_width = 16
	water_mesh.subdivide_depth = 16

	var mat := ShaderMaterial.new()
	mat.shader = load("res://assets/shaders/lagoon_water.gdshader") as Shader
	mat.set_shader_parameter("water_normal_tex", load("res://assets/textures/water_normal.png"))

	var water := MeshInstance3D.new()
	water.name = "FiveCowriesLagoon"
	water.mesh = water_mesh
	water.material_override = mat
	water.position = Vector3(0.0, -1.35, 0.0)
	add_child(water)


func _setup_bridge() -> void:
	var bridge_packed := load("res://assets/models/lekki_ikoyi_bridge.glb") as PackedScene
	if bridge_packed == null:
		push_warning("Missing lekki_ikoyi_bridge.glb")
		return
	var bridge := bridge_packed.instantiate()
	bridge.name = "LekkiIkoyiBridge"
	_mat_lib.apply_to_tree(bridge)
	add_child(bridge)


func _process(delta: float) -> void:
	if _tour_mode:
		_step_showcase_tour()
		return
	if _player != null and _streamer != null:
		_streamer.update_around(_player.global_position, delta)


func _step_showcase_tour() -> void:
	_tour_step += 1
	if _tour_step == 1:
		# Frame 0: Hero standing on eastbound lane of Lekki-Ikoyi Link Bridge looking toward the 90m pylon
		var bpts: Array = _minimap_data.get("bridge", {}).get("pts", [])
		if bpts.size() > 10:
			var idx := 6
			var t := float(idx) / float(bpts.size() - 1)
			var p0 := Vector2(float(bpts[idx][0]), float(bpts[idx][1]))
			var p1 := Vector2(float(bpts[idx + 1][0]), float(bpts[idx + 1][1]))
			var dir2 := (p1 - p0).normalized()
			var nrm2 := Vector2(-dir2.y, dir2.x)
			var deck_y := 11.5 * pow(sin(PI * t), 0.85) + 0.10
			var lane_pos := p0 + nrm2 * 4.5
			_player.position = Vector3(lane_pos.x, deck_y, lane_pos.y)
			_player.velocity = Vector3.ZERO
			_player.set_initial_facing(dir2)
			_player.force_pose_update()
			_streamer.force_load_around(_player.position)
			_tour_cam.position = _player.position - Vector3(dir2.x, 0.0, dir2.y) * 3.4 + Vector3(nrm2.x * 0.6, 1.78, nrm2.y * 0.6)
			_tour_cam.current = true
			_tour_cam.look_at(_player.position + Vector3(dir2.x, 0.0, dir2.y) * 18.0 + Vector3(0.0, 1.9, 0.0), Vector3.UP)
			_hud._process(0.016)
		else:
			var pcam := _player.get_active_camera()
			if pcam != null:
				pcam.current = true
	elif _tour_step == 2:
		# Frame 1: Elevated panoramic view of the 1.36km cable bridge over Five Cowries Creek
		var mid := Vector3(142.5, 24.0, -230.0)
		_streamer.force_load_around(Vector3(100.0, 0.0, -150.0))
		_tour_cam.position = Vector3(-160.0, 96.0, 140.0)
		_tour_cam.current = true
		_tour_cam.look_at(mid, Vector3.UP)
		_hud._process(0.016)
	elif _tour_step == 3:
		# Frame 2: Street-level view along real Ikoyi Alexander Avenue corridor
		var cam_pos := Vector3(-545.0, 4.2, 115.0)
		var look_target := Vector3(-565.0, 5.0, -20.0)
		for r_raw in _minimap_data.get("roads", []):
			var r: Dictionary = r_raw
			if str(r.get("name", "")) == "Alexander Avenue" and r.get("pts", []).size() >= 2:
				var pts: Array = r["pts"]
				var a := Vector2(float(pts[0][0]), float(pts[0][1]))
				var b := Vector2(float(pts[pts.size() - 1][0]), float(pts[pts.size() - 1][1]))
				if a.distance_to(b) > 40.0:
					var d := (b - a).normalized()
					var s := a.lerp(b, 0.25)
					cam_pos = Vector3(s.x, 4.2, s.y)
					look_target = Vector3(s.x + d.x * 75.0, 5.2, s.y + d.y * 75.0)
					break
		_streamer.force_load_around(cam_pos)
		_player.position = Vector3(cam_pos.x, 0.1, cam_pos.z)
		_tour_cam.position = cam_pos
		_tour_cam.current = true
		_tour_cam.look_at(look_target, Vector3.UP)
		_hud._process(0.016)
