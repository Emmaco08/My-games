extends CharacterBody3D
class_name PlayerController

const WALK_SPEED := 4.8
const SPRINT_SPEED := 9.2
const JUMP_SPEED := 5.6

var touch_move := Vector2.ZERO
var touch_sprint := false

var _yaw := 0.0
var _pitch := -0.24
var _cam_mode := 0
var _cam_distances := [3.9, 6.2, 2.5]

var _visual_pivot: Node3D
var _cam_pivot: Node3D
var _spring_arm: SpringArm3D
var _camera: Camera3D
var _anim_player: AnimationPlayer
var _current_anim := ""
var _mouse_dragging := false


func _ready() -> void:
	floor_max_angle = deg_to_rad(48.0)
	floor_snap_length = 0.4

	var col := CollisionShape3D.new()
	var cap := CapsuleShape3D.new()
	cap.radius = 0.35
	cap.height = 1.72
	col.shape = cap
	col.position = Vector3(0.0, 0.86, 0.0)
	add_child(col)

	_visual_pivot = Node3D.new()
	_visual_pivot.name = "VisualPivot"
	add_child(_visual_pivot)

	var hero_scene := load("res://assets/models/hero_lagos.glb") as PackedScene
	if hero_scene != null:
		var hero := hero_scene.instantiate()
		# In hero_lagos.glb, character faces +Z; rotate PI so local -Z is forward
		hero.rotation.y = PI
		_visual_pivot.add_child(hero)
		_anim_player = _find_anim_player(hero)
		if _anim_player != null:
			for anim_name in ["Idle", "Walk", "Sprint"]:
				if _anim_player.has_animation(anim_name):
					_anim_player.get_animation(anim_name).loop_mode = Animation.LOOP_LINEAR
			_play_anim("Idle")

	_cam_pivot = Node3D.new()
	_cam_pivot.name = "CamPivot"
	_cam_pivot.position = Vector3(0.0, 1.48, 0.0)
	add_child(_cam_pivot)

	_spring_arm = SpringArm3D.new()
	_spring_arm.spring_length = _cam_distances[0]
	_spring_arm.margin = 0.25
	_cam_pivot.add_child(_spring_arm)

	_camera = Camera3D.new()
	_camera.name = "PlayerCamera"
	_camera.fov = 62.0
	_camera.far = 1600.0
	_camera.current = true
	_spring_arm.add_child(_camera)


func set_initial_facing(dir_xz: Vector2) -> void:
	var angle := atan2(-dir_xz.x, -dir_xz.y)
	_yaw = angle
	if _visual_pivot != null:
		_visual_pivot.rotation.y = angle
	if _cam_pivot != null:
		_cam_pivot.rotation = Vector3(_pitch, _yaw, 0.0)


func add_look_delta(delta_px: Vector2) -> void:
	_yaw -= delta_px.x * 0.0055
	_pitch = clamp(_pitch - delta_px.y * 0.0045, -1.05, 0.42)


func trigger_jump() -> void:
	if is_on_floor():
		velocity.y = JUMP_SPEED
		_play_anim("Jump")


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
		_anim_player.advance(0.05)


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_RIGHT or mb.button_index == MOUSE_BUTTON_LEFT:
			_mouse_dragging = mb.pressed
	elif event is InputEventMouseMotion and _mouse_dragging:
		var mm := event as InputEventMouseMotion
		add_look_delta(mm.relative)


func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity += get_gravity() * delta

	if Input.is_key_pressed(KEY_SPACE):
		trigger_jump()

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

	var sprinting := touch_sprint or Input.is_key_pressed(KEY_SHIFT)
	var target_speed := SPRINT_SPEED if (sprinting or move_in.length() > 0.86) else WALK_SPEED

	var cam_basis := Basis(Vector3.UP, _yaw)
	var move_dir := (cam_basis * Vector3(move_in.x, 0.0, move_in.y))
	move_dir.y = 0.0

	if move_dir.length() > 0.05:
		var horiz := move_dir.normalized() * (target_speed * move_in.length())
		velocity.x = lerpf(velocity.x, horiz.x, clampf(delta * 12.0, 0.0, 1.0))
		velocity.z = lerpf(velocity.z, horiz.z, clampf(delta * 12.0, 0.0, 1.0))
		var target_yaw := atan2(-move_dir.x, -move_dir.z)
		_visual_pivot.rotation.y = lerp_angle(_visual_pivot.rotation.y, target_yaw, clampf(delta * 11.0, 0.0, 1.0))
	else:
		velocity.x = lerpf(velocity.x, 0.0, clampf(delta * 12.0, 0.0, 1.0))
		velocity.z = lerpf(velocity.z, 0.0, clampf(delta * 12.0, 0.0, 1.0))

	move_and_slide()

	if _cam_pivot != null:
		_cam_pivot.rotation = Vector3(_pitch, _yaw, 0.0)

	# Prevent falling below lagoon floor
	if global_position.y < -3.0:
		global_position.y = 2.0
		velocity = Vector3.ZERO

	# Update animation state
	var h_speed := Vector2(velocity.x, velocity.z).length()
	if not is_on_floor():
		_play_anim("Jump")
	elif h_speed > 6.2:
		_play_anim("Sprint")
	elif h_speed > 0.45:
		_play_anim("Walk")
	else:
		_play_anim("Idle")


func _play_anim(anim_name: String) -> void:
	if _anim_player == null or _current_anim == anim_name:
		return
	if _anim_player.has_animation(anim_name):
		_anim_player.play(anim_name, 0.16)
		_current_anim = anim_name


func _find_anim_player(node: Node) -> AnimationPlayer:
	if node is AnimationPlayer:
		return node as AnimationPlayer
	for c in node.get_children():
		var found := _find_anim_player(c)
		if found != null:
			return found
	return null
