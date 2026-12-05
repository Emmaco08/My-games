extends Node3D

var _mat_lib: MaterialLibrary
var _streamer: ChunkStreamer
var _player: PlayerController
var _hud: MobileHud
var _birds: BirdFlockAI
var _world_life: WorldLife
var _sun: DirectionalLight3D
var _sky_mat: ShaderMaterial
var _env: Environment
var _water_mat: ShaderMaterial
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
		float(spawn.get("gx", -202.96)),
		float(spawn.get("gy", 12.69)),
		float(spawn.get("gz", -306.3))
	)
	var dir_xz := Vector2(
		float(spawn.get("dir_gx", 0.16)),
		float(spawn.get("dir_gz", -0.98))
	)

	_streamer.force_load_around(spawn_pos)

	_player = PlayerController.new()
	_player.name = "Player"
	_player.position = spawn_pos
	add_child(_player)
	_player.set_initial_facing(dir_xz)
	_player.force_pose_update()

	_birds = BirdFlockAI.new()
	_birds.name = "BirdFlockAI"
	add_child(_birds)
	_birds.setup(_player, _minimap_data.get("bridge", {}).get("pts_xyz", []), _minimap_data.get("canoe_spawns", []))

	_world_life = WorldLife.new()
	_world_life.name = "WorldLife"
	add_child(_world_life)
	_world_life.setup(_player, _minimap_data)

	_hud = MobileHud.new()
	_hud.name = "MobileHud"
	_hud.setup(self, _player, _minimap_data)
	add_child(_hud)

	if _tour_mode:
		_tour_cam = Camera3D.new()
		_tour_cam.fov = 58.0
		_tour_cam.far = 2200.0
		add_child(_tour_cam)


func _load_minimap_data() -> Dictionary:
	var f := FileAccess.open("res://assets/data/minimap_data.json", FileAccess.READ)
	if f == null:
		return {}
	var parsed = JSON.parse_string(f.get_as_text())
	return parsed if parsed is Dictionary else {}


func _setup_sky_and_sun() -> void:
	_sun = DirectionalLight3D.new()
	_sun.name = "LagosSun"
	_sun.rotation_degrees = Vector3(-36.0, 38.0, 0.0)
	_sun.light_color = Color(1.0, 0.91, 0.76)
	_sun.light_energy = 1.55
	_sun.shadow_enabled = true
	_sun.directional_shadow_max_distance = 220.0
	add_child(_sun)

	_env = Environment.new()
	_env.background_mode = Environment.BG_SKY
	var sky := Sky.new()
	_sky_mat = ShaderMaterial.new()
	_sky_mat.shader = load("res://assets/shaders/lagos_sky.gdshader") as Shader
	sky.sky_material = _sky_mat
	_env.sky = sky
	_env.tonemap_mode = Environment.TONE_MAPPER_ACES
	_env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	_env.ambient_light_color = Color(0.56, 0.54, 0.48)
	_env.ambient_light_energy = 0.52
	_env.ambient_light_sky_contribution = 0.42
	_env.glow_enabled = true
	_env.glow_intensity = 0.38
	_env.glow_bloom = 0.08
	_env.fog_enabled = true
	_env.fog_light_color = Color(0.76, 0.80, 0.82)
	_env.fog_density = 0.00042
	_env.fog_sky_affect = 0.25

	var world_env := WorldEnvironment.new()
	world_env.name = "LagosWorldEnv"
	world_env.environment = _env
	add_child(world_env)


func set_time_preset(idx: int) -> void:
	if _sun == null or _sky_mat == null or _env == null:
		return
	if idx == 0:
		_sun.rotation_degrees = Vector3(-36.0, 38.0, 0.0)
		_sun.light_color = Color(1.0, 0.91, 0.76)
		_sun.light_energy = 1.55
		_sky_mat.set_shader_parameter("sky_top_color", Color(0.09, 0.36, 0.78))
		_sky_mat.set_shader_parameter("sky_horizon_color", Color(0.86, 0.78, 0.66))
		_sky_mat.set_shader_parameter("cloud_lit_color", Color(1.0, 0.96, 0.88))
		_sky_mat.set_shader_parameter("sun_energy", 1.0)
		_env.fog_light_color = Color(0.76, 0.80, 0.82)
		if _water_mat != null:
			_water_mat.set_shader_parameter("sky_reflect_color", Color(0.56, 0.78, 0.92))
	elif idx == 1:
		_sun.rotation_degrees = Vector3(-11.0, 56.0, 0.0)
		_sun.light_color = Color(1.0, 0.58, 0.30)
		_sun.light_energy = 1.25
		_sky_mat.set_shader_parameter("sky_top_color", Color(0.14, 0.16, 0.38))
		_sky_mat.set_shader_parameter("sky_horizon_color", Color(0.96, 0.52, 0.24))
		_sky_mat.set_shader_parameter("cloud_lit_color", Color(1.0, 0.68, 0.38))
		_sky_mat.set_shader_parameter("sun_energy", 1.2)
		_env.fog_light_color = Color(0.82, 0.55, 0.38)
		if _water_mat != null:
			_water_mat.set_shader_parameter("sky_reflect_color", Color(0.92, 0.56, 0.34))
	else:
		_sun.rotation_degrees = Vector3(12.0, 45.0, 0.0)
		_sun.light_color = Color(0.36, 0.48, 0.76)
		_sun.light_energy = 0.28
		_sky_mat.set_shader_parameter("sky_top_color", Color(0.015, 0.025, 0.06))
		_sky_mat.set_shader_parameter("sky_horizon_color", Color(0.05, 0.08, 0.14))
		_sky_mat.set_shader_parameter("cloud_lit_color", Color(0.14, 0.18, 0.26))
		_sky_mat.set_shader_parameter("sun_energy", 0.05)
		_env.fog_light_color = Color(0.04, 0.06, 0.10)
		if _water_mat != null:
			_water_mat.set_shader_parameter("sky_reflect_color", Color(0.08, 0.12, 0.20))


func set_graphics_preset(idx: int) -> void:
	if _streamer != null:
		_streamer.set_graphics_preset(idx)
	if _sun != null:
		_sun.directional_shadow_max_distance = 220.0 if idx == 0 else (150.0 if idx == 1 else 90.0)
	if _env != null:
		_env.glow_enabled = (idx == 0)
	if _water_mat != null:
		_water_mat.set_shader_parameter("wave_scale", 1.0 if idx < 2 else 0.7)


func set_waypoint(has_wp: bool, xz: Vector2) -> void:
	if _world_life != null:
		_world_life.set_waypoint(has_wp, xz)


func get_nearby_kiosk(pos: Vector3) -> Dictionary:
	if _world_life != null:
		return _world_life.get_nearby_kiosk(pos)
	return {}


func fast_travel_to(entry: Dictionary) -> void:
	if _player == null or _streamer == null:
		return
	var target_pos := Vector3(float(entry.get("gx", 0.0)), float(entry.get("gy", 0.3)), float(entry.get("gz", 0.0)))
	var dir_xz := Vector2(float(entry.get("dir_gx", 0.0)), float(entry.get("dir_gz", -1.0)))
	_streamer.force_load_around(target_pos)
	_player.teleport_to(target_pos, dir_xz)
	_player.force_pose_update()


func _setup_lagoon_water() -> void:
	var water_mesh := PlaneMesh.new()
	water_mesh.size = Vector2(3600.0, 4400.0)
	water_mesh.subdivide_width = 180
	water_mesh.subdivide_depth = 220

	_water_mat = ShaderMaterial.new()
	_water_mat.shader = load("res://assets/shaders/lagoon_water.gdshader") as Shader
	_water_mat.set_shader_parameter("water_normal_tex", load("res://assets/textures/water_normal.png"))

	var water := MeshInstance3D.new()
	water.name = "LagosLagoon"
	water.mesh = water_mesh
	water.material_override = _water_mat
	water.position = Vector3(0.0, LagoonWavePhysics.WATER_BASE_Y, 0.0)
	add_child(water)


func _setup_bridge() -> void:
	var bridge_packed := load("res://assets/models/third_mainland_bridge.glb") as PackedScene
	if bridge_packed == null:
		push_warning("Missing third_mainland_bridge.glb")
		return
	var bridge := bridge_packed.instantiate()
	bridge.name = "ThirdMainlandBridge"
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
		# Frame 0: Close 3/4 view of the realistic Nigerian protagonist on Third Mainland Bridge,
		# with striped Jersey median, green Nigerian highway gantry, Yellow Danfo bus & soaring egrets!
		var bpts: Array = _minimap_data.get("bridge", {}).get("pts_xyz", [])
		var idx := 48
		if bpts.size() > idx + 1:
			var p0 := Vector3(float(bpts[idx][0]), float(bpts[idx][1]), float(bpts[idx][2]))
			var p1 := Vector3(float(bpts[idx + 1][0]), float(bpts[idx + 1][1]), float(bpts[idx + 1][2]))
			var fwd := (p1 - p0).normalized()
			var right := fwd.cross(Vector3.UP).normalized()
			var lane_pos := p0 + right * 7.8 + Vector3(0.0, 0.08, 0.0)
			_player.visible = true
			_player.position = lane_pos
			_player.velocity = Vector3.ZERO
			var face_dir := (-fwd * 0.65 + right * 0.76).normalized()
			_player.set_initial_facing(Vector2(face_dir.x, face_dir.z))
			_player.force_pose_update()
			_streamer.force_load_around(lane_pos)
			if _birds != null:
				_birds.force_startle_near(lane_pos, 220.0)
				_birds._process(0.65)
			if _world_life != null:
				_world_life._process(0.20)
			_tour_cam.position = lane_pos - fwd * 2.8 + right * 1.65 + Vector3(0.0, 1.48, 0.0)
			_tour_cam.current = true
			_tour_cam.look_at(lane_pos + Vector3(0.0, 1.15, 0.0) + fwd * 4.0, Vector3.UP)
			_hud._process(0.016)

	elif _tour_step == 2:
		# Frame 1: Authentic Nigerian houses in Ebute Metta (walled compounds, iron gates, verandas, pitched roofs, GeePee tanks, tenements)
		_player.visible = true
		var ft_arr: Array = _minimap_data.get("fast_travel", [])
		var eb := Vector3(-452.5, 0.25, -1145.4)
		var dir2 := Vector2(1.0, 0.0)
		for ftr in ft_arr:
			var ft: Dictionary = ftr
			if str(ft.get("id", "")) == "ebute":
				eb = Vector3(float(ft["gx"]), float(ft["gy"]), float(ft["gz"]))
				dir2 = Vector2(float(ft["dir_gx"]), float(ft["dir_gz"])).normalized()
				break
		_streamer.force_load_around(eb)
		_player.teleport_to(eb, dir2)
		_player.force_pose_update()
		_tour_cam.position = eb - Vector3(dir2.x, 0.0, dir2.y) * 5.2 + Vector3(0.0, 3.8, 0.0)
		_tour_cam.current = true
		_tour_cam.look_at(eb + Vector3(dir2.x, 0.0, dir2.y) * 26.0 + Vector3(0.0, 2.8, 0.0), Vector3.UP)
		_hud._process(0.016)

	elif _tour_step == 3:
		# Frame 2: Scenic Makoko Waterfront view — timber stilt houses over water, buoyant canoes & Third Mainland Bridge concrete piers!
		var focus := Vector3(-135.0, 2.0, -835.0)
		_streamer.force_load_around(focus)
		_player.visible = false
		_player.position = Vector3(-185.0, 20.0, -760.0)
		if _birds != null:
			_birds.force_startle_near(focus, 140.0)
			_birds._process(0.75)
		if _world_life != null:
			_world_life._process(0.45)
		_tour_cam.position = Vector3(-185.0, 5.4, -760.0)
		_tour_cam.current = true
		_tour_cam.look_at(Vector3(-80.0, 3.5, -860.0), Vector3.UP)
		_hud._process(0.016)

	elif _tour_step == 4:
		# Frame 3: Full-Screen Interactive Lagos GPS Map with active Waypoint & Fast-Travel bar
		_player.visible = true
		_hud.open_full_map_showcase(Vector2(-452.5, -1145.4))
		_hud._process(0.016)
