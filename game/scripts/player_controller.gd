extends CharacterBody3D
class_name PlayerController

const WALK_SPEED := 4.4
const SPRINT_SPEED := 8.8
const JUMP_SPEED := 6.7
const COYOTE_TIME := 0.14
const JUMP_BUFFER_TIME := 0.15

var touch_move := Vector2.ZERO
var touch_sprint := false
var stamina_boost_timer := 0.0

var _yaw := 0.0
var _pitch := -0.24
var _cam_mode := 0
var _cam_distances := [3.6, 5.8, 2.3]

var _visual_pivot: Node3D
var _cam_pivot: Node3D
var _spring_arm: SpringArm3D
var _camera: Camera3D
var _anim_player: AnimationPlayer
var _current_anim := ""
var _mouse_dragging := false

var _coyote_timer := 0.0
var _jump_buffer_timer := 0.0
var _was_on_floor := true
var _air_peak_fall_vy := 0.0
var _land_spring_y := 0.0
var _land_spring_vel := 0.0
var _prev_visual_yaw := 0.0
var _swim_time := 0.0


func _ready() -> void:
	floor_max_angle = deg_to_rad(48.0)
	floor_snap_length = 0.42

	var col := CollisionShape3D.new()
	var cap := CapsuleShape3D.new()
	cap.radius = 0.34
	cap.height = 1.74
	col.shape = cap
	col.position = Vector3(0.0, 0.87, 0.0)
	add_child(col)

	_visual_pivot = Node3D.new()
	_visual_pivot.name = "VisualPivot"
	add_child(_visual_pivot)

	var hero_scene := load("res://assets/models/hero_lagos.glb") as PackedScene
	if hero_scene != null:
		var hero := hero_scene.instantiate()
		# In hero_lagos.glb, character faces -Y (Blender) -> +Z (Godot); rotate PI so local -Z faces camera forward
		hero.rotation.y = PI
		_visual_pivot.add_child(hero)
		_anim_player = _find_anim_player(hero)
		if _anim_player != null:
			for anim_name in ["Idle", "Walk", "Sprint", "FallLoop"]:
				if _anim_player.has_animation(anim_name):
					_anim_player.get_animation(anim_name).loop_mode = Animation.LOOP_LINEAR
			if _anim_player.has_animation("JumpUp"):
				_anim_player.get_animation("JumpUp").loop_mode = Animation.LOOP_NONE
			_play_anim("Idle", 1.0)

	_cam_pivot = Node3D.new()
	_cam_pivot.name = "CamPivot"
	_cam_pivot.position = Vector3(0.0, 1.50, 0.0)
	add_child(_cam_pivot)

	_spring_arm = SpringArm3D.new()
	_spring_arm.spring_length = _cam_distances[0]
	_spring_arm.margin = 0.25
	_cam_pivot.add_child(_spring_arm)

	_camera = Camera3D.new()
	_camera.name = "PlayerCamera"
	_camera.fov = 60.0
	_camera.far = 2200.0
	_camera.current = true
	_spring_arm.add_child(_camera)


func set_initial_facing(dir_xz: Vector2) -> void:
	if dir_xz.length_squared() < 0.0001:
		dir_xz = Vector2(0.0, -1.0)
	var angle := atan2(-dir_xz.x, -dir_xz.y)
	_yaw = angle
	_prev_visual_yaw = angle
	if _visual_pivot != null:
		_visual_pivot.rotation.y = angle
	if _cam_pivot != null:
		_cam_pivot.rotation = Vector3(_pitch, _yaw, 0.0)


func teleport_to(pos: Vector3, dir_xz: Vector2) -> void:
	global_position = pos
	velocity = Vector3.ZERO
	_coyote_timer = COYOTE_TIME
	_jump_buffer_timer = 0.0
	set_initial_facing(dir_xz)


func add_look_delta(delta_px: Vector2) -> void:
	_yaw -= delta_px.x * 0.0055
	_pitch = clamp(_pitch - delta_px.y * 0.0045, -1.05, 0.42)


func trigger_jump() -> void:
	_jump_buffer_timer = JUMP_BUFFER_TIME


func apply_stamina_boost(duration_s: float = 22.0) -> void:
	stamina_boost_timer = maxf(stamina_boost_timer, duration_s)


func cycle_camera_mode() -> void:
	_cam_mode = (_cam_mode + 1) % _cam_distances.size()
	if _spring_arm != null:
		_spring_arm.spring_length = _cam_distances[_cam_mode]


func get_camera_yaw() -> float:
	return _yaw


func get_active_camera() -> Camera3D:
	return _camera


func force_pose_update() -> void:
	if _anim_player != null:
		_anim_player.advance(0.06)


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_RIGHT or mb.button_index == MOUSE_BUTTON_LEFT:
			_mouse_dragging = mb.pressed
	elif event is InputEventMouseMotion and _mouse_dragging:
		var mm := event as InputEventMouseMotion
		add_look_delta(mm.relative)


func _physics_process(delta: float) -> void:
	if stamina_boost_timer > 0.0:
		stamina_boost_timer = maxf(0.0, stamina_boost_timer - delta)
	_swim_time += delta

	var water_y := LagoonWavePhysics.sample_height(Vector2(global_position.x, global_position.z), _swim_time)
	var in_water := global_position.y < water_y - 0.55

	if is_on_floor():
		_coyote_timer = COYOTE_TIME
		if not _was_on_floor and _air_peak_fall_vy < -3.5:
			# Crisp biomechanic knee-bend absorption on impact
			var impact := clampf(-_air_peak_fall_vy / 14.0, 0.05, 0.14)
			_land_spring_vel = -impact * 18.0
		_air_peak_fall_vy = 0.0
	else:
		_coyote_timer = maxf(0.0, _coyote_timer - delta)
		_air_peak_fall_vy = minf(_air_peak_fall_vy, velocity.y)

	_was_on_floor = is_on_floor()

	if Input.is_key_pressed(KEY_SPACE):
		_jump_buffer_timer = JUMP_BUFFER_TIME
	else:
		_jump_buffer_timer = maxf(0.0, _jump_buffer_timer - delta)

	# Gravity with realistic asymmetric descent (1.50x) or swim buoyancy in Lagos Lagoon
	if in_water:
		var target_swim_y := water_y - 0.85
		velocity.y = lerpf(velocity.y, (target_swim_y - global_position.y) * 5.0, clampf(delta * 6.0, 0.0, 1.0))
		if _jump_buffer_timer > 0.0:
			velocity.y = 5.4
			_jump_buffer_timer = 0.0
	elif not is_on_floor():
		var g: Vector3 = get_gravity()
		var g_mult := 1.50 if velocity.y <= 0.0 else 1.05
		if velocity.y > 1.2 and not Input.is_key_pressed(KEY_SPACE) and touch_move.length() < 0.01:
			# Subtle apex tightening on quick tap
			g_mult = 1.25
		velocity += g * g_mult * delta

	if _jump_buffer_timer > 0.0 and (_coyote_timer > 0.0 or is_on_floor()):
		velocity.y = JUMP_SPEED
		_jump_buffer_timer = 0.0
		_coyote_timer = 0.0
		_land_spring_vel = 0.65
		_play_anim("JumpUp", 1.15)

	var kb_move := Vector2.ZERO
	if Input.is_key_pressed(KEY_A) or Input.is_key_pressed(KEY_LEFT):
		kb_move.x -= 1.0
	if Input.is_key_pressed(KEY_D) or Input.is_key_pressed(KEY_RIGHT):
		kb_move.x += 1.0
	if Input.is_key_pressed(KEY_W) or Input.is_key_pressed(KEY_UP):
		kb_move.y -= 1.0
	if Input.is_key_pressed(KEY_S) or Input.is_key_pressed(KEY_DOWN):
		kb_move.y += 1.0

	var move_in := touch_move if touch_move.length() > 0.05 else kb_move
	if move_in.length() > 1.0:
		move_in = move_in.normalized()

	var boost_mult := 1.28 if stamina_boost_timer > 0.0 else 1.0
	var sprinting := touch_sprint or Input.is_key_pressed(KEY_SHIFT)
	var target_speed := (SPRINT_SPEED if (sprinting or move_in.length() > 0.86) else WALK_SPEED) * boost_mult
	if in_water:
		target_speed *= 0.62

	var cam_basis := Basis(Vector3.UP, _yaw)
	var move_dir := cam_basis * Vector3(move_in.x, 0.0, move_in.y)
	move_dir.y = 0.0

	var accel := 14.0 if is_on_floor() else 5.5
	var decel := 18.0 if is_on_floor() else 3.0
	if move_dir.length() > 0.05:
		var horiz := move_dir.normalized() * (target_speed * move_in.length())
		velocity.x = lerpf(velocity.x, horiz.x, clampf(delta * accel, 0.0, 1.0))
		velocity.z = lerpf(velocity.z, horiz.z, clampf(delta * accel, 0.0, 1.0))
		var target_yaw := atan2(-move_dir.x, -move_dir.z)
		_visual_pivot.rotation.y = lerp_angle(_visual_pivot.rotation.y, target_yaw, clampf(delta * 11.5, 0.0, 1.0))
		var yaw_delta := angle_difference(_prev_visual_yaw, _visual_pivot.rotation.y)
		_prev_visual_yaw = _visual_pivot.rotation.y
		_visual_pivot.rotation.z = lerpf(_visual_pivot.rotation.z, clampf(-yaw_delta * 2.4, -0.09, 0.09), clampf(delta * 8.0, 0.0, 1.0))
	else:
		velocity.x = lerpf(velocity.x, 0.0, clampf(delta * decel, 0.0, 1.0))
		velocity.z = lerpf(velocity.z, 0.0, clampf(delta * decel, 0.0, 1.0))
		_visual_pivot.rotation.z = lerpf(_visual_pivot.rotation.z, 0.0, clampf(delta * 8.0, 0.0, 1.0))

	move_and_slide()

	# Damped landing spring offset on visual root
	_land_spring_vel += (-_land_spring_y * 220.0 - _land_spring_vel * 22.0) * delta
	_land_spring_y = clampf(_land_spring_y + _land_spring_vel * delta, -0.16, 0.08)
	_visual_pivot.position.y = _land_spring_y

	if _cam_pivot != null:
		_cam_pivot.rotation = Vector3(_pitch, _yaw, 0.0)

	# Lagoon bottom guard
	if global_position.y < water_y - 2.2:
		global_position.y = water_y - 0.8
		velocity.y = 0.0

	# Speed-matched realistic human animation state
	var h_speed := Vector2(velocity.x, velocity.z).length()
	if in_water:
		_play_anim("Walk", 0.85)
	elif not is_on_floor():
		if velocity.y > 0.65:
			_play_anim("JumpUp", 1.1)
		else:
			_play_anim("FallLoop", 1.0)
	elif h_speed > 5.8:
		_play_anim("Sprint", clampf(h_speed / SPRINT_SPEED, 0.82, 1.32))
	elif h_speed > 0.38:
		_play_anim("Walk", clampf(h_speed / WALK_SPEED, 0.65, 1.38))
	else:
		_play_anim("Idle", 1.0)


func _play_anim(anim_name: String, speed_sc: float = 1.0) -> void:
	if _anim_player == null:
		return
	if _current_anim != anim_name:
		if _anim_player.has_animation(anim_name):
			_anim_player.play(anim_name, 0.16)
			_current_anim = anim_name
		elif anim_name == "JumpUp" or anim_name == "FallLoop":
			if _anim_player.has_animation("Jump"):
				_anim_player.play("Jump", 0.14)
				_current_anim = anim_name
	_anim_player.speed_scale = speed_sc


func _find_anim_player(node: Node) -> AnimationPlayer:
	if node is AnimationPlayer:
		return node as AnimationPlayer
	for c in node.get_children():
		var found := _find_anim_player(c)
		if found != null:
			return found
	return null
