extends Node3D

func _ready() -> void:
	_setup_environment()
	_load_model("res://assets/models/lagos_sample_block.glb", Vector3.ZERO)
	_load_model("res://assets/models/hero_mobile.glb", Vector3(0.0, 0.05, 6.0))


func _setup_environment() -> void:
	var sun := DirectionalLight3D.new()
	sun.name = "LagosSun"
	sun.rotation_degrees = Vector3(-48.0, 32.0, 0.0)
	sun.light_color = Color(1.0, 0.94, 0.84)
	sun.light_energy = 1.35
	sun.shadow_enabled = true
	add_child(sun)

	var env := Environment.new()
	env.background_mode = Environment.BG_SKY
	var sky := Sky.new()
	var sky_mat := ProceduralSkyMaterial.new()
	sky_mat.sky_top_color = Color(0.18, 0.45, 0.78)
	sky_mat.sky_horizon_color = Color(0.84, 0.78, 0.68)
	sky_mat.ground_horizon_color = Color(0.32, 0.30, 0.28)
	sky.sky_material = sky_mat
	env.sky = sky
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY

	var world_env := WorldEnvironment.new()
	world_env.name = "LagosWorldEnv"
	world_env.environment = env
	add_child(world_env)

	var cam := Camera3D.new()
	cam.name = "ShowcaseCamera"
	cam.position = Vector3(14.0, 10.0, 22.0)
	add_child(cam)
	cam.look_at(Vector3(0.0, 2.0, 4.0), Vector3.UP)


func _load_model(res_path: String, spawn_pos: Vector3) -> void:
	var packed := load(res_path) as PackedScene
	if packed == null:
		push_warning("Could not load model: %s" % res_path)
		return
	var inst := packed.instantiate()
	if inst is Node3D:
		(inst as Node3D).position = spawn_pos
	add_child(inst)
