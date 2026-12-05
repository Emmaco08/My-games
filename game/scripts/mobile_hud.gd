extends CanvasLayer
class_name MobileHud

var _player: PlayerController
var _minimap: Dictionary = {}
var _naira_balance := 250000
var _time_minutes := 16 * 60 + 45  # 16:45 WAT golden afternoon

var _wallet_label: Label
var _street_label: Label
var _clock_label: Label
var _radar: Control
var _sprint_btn: Button

var _joy_touch_id := -1
var _look_touch_id := -1
var _joy_center := Vector2(150.0, 560.0)
var _joy_knob := Vector2(150.0, 560.0)
var _joy_radius := 64.0
var _joy_widget: Control


func setup(player: PlayerController, minimap_data: Dictionary) -> void:
	_player = player
	_minimap = minimap_data


func _ready() -> void:
	_build_ui()


func _build_ui() -> void:
	var root := Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(root)

	# 1. Top-Right GTA Naira Wallet & Location Card
	var card := PanelContainer.new()
	card.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	card.offset_left = -355.0
	card.offset_top = 18.0
	card.offset_right = -18.0
	card.offset_bottom = 128.0
	card.mouse_filter = Control.MOUSE_FILTER_IGNORE

	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.05, 0.08, 0.11, 0.80)
	sb.border_color = Color(0.11, 0.72, 0.42, 0.95)
	sb.border_width_left = 4
	sb.corner_radius_top_left = 10
	sb.corner_radius_top_right = 10
	sb.corner_radius_bottom_left = 10
	sb.corner_radius_bottom_right = 10
	sb.content_margin_left = 14
	sb.content_margin_right = 14
	sb.content_margin_top = 8
	sb.content_margin_bottom = 8
	card.add_theme_stylebox_override("panel", sb)
	root.add_child(card)

	var vbox := VBoxContainer.new()
	vbox.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card.add_child(vbox)

	var top_row := HBoxContainer.new()
	top_row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	vbox.add_child(top_row)

	_wallet_label = Label.new()
	_wallet_label.text = "₦ 250,000"
	_wallet_label.add_theme_font_size_override("font_size", 26)
	_wallet_label.add_theme_color_override("font_color", Color(0.32, 0.96, 0.56))
	_wallet_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top_row.add_child(_wallet_label)

	_clock_label = Label.new()
	_clock_label.text = "16:45 WAT"
	_clock_label.add_theme_font_size_override("font_size", 15)
	_clock_label.add_theme_color_override("font_color", Color(0.95, 0.82, 0.42))
	top_row.add_child(_clock_label)

	_street_label = Label.new()
	_street_label.text = "LEKKI–IKOYI LINK BRIDGE • IKOYI"
	_street_label.add_theme_font_size_override("font_size", 14)
	_street_label.add_theme_color_override("font_color", Color(0.92, 0.95, 0.98))
	vbox.add_child(_street_label)

	var sub_lbl := Label.new()
	sub_lbl.text = "LAGOS STATE • NIGERIA"
	sub_lbl.add_theme_font_size_override("font_size", 11)
	sub_lbl.add_theme_color_override("font_color", Color(0.62, 0.72, 0.78))
	vbox.add_child(sub_lbl)

	# 2. Bottom-Left Circular Real-Time OSM GPS Radar
	_radar = GpsRadar.new()
	_radar.name = "GpsRadar"
	_radar.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	_radar.offset_left = 20.0
	_radar.offset_top = -196.0
	_radar.offset_right = 196.0
	_radar.offset_bottom = -20.0
	_radar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_radar.setup(_minimap)
	root.add_child(_radar)

	# 3. Left Virtual Joystick Overlay (placed right above/beside radar)
	_joy_widget = JoystickOverlay.new()
	_joy_widget.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	_joy_widget.offset_left = 218.0
	_joy_widget.offset_top = -172.0
	_joy_widget.offset_right = 368.0
	_joy_widget.offset_bottom = -22.0
	_joy_widget.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(_joy_widget)

	# 4. Right Touch Action Buttons (SPRINT, JUMP, CAM)
	var btn_box := Control.new()
	btn_box.set_anchors_preset(Control.PRESET_BOTTOM_RIGHT)
	btn_box.offset_left = -260.0
	btn_box.offset_top = -210.0
	btn_box.offset_right = -18.0
	btn_box.offset_bottom = -18.0
	btn_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(btn_box)

	var jump_btn := _make_action_btn("JUMP", Rect2(142, 92, 86, 86), Color(0.11, 0.65, 0.39, 0.85))
	jump_btn.pressed.connect(func():
		if _player != null:
			_player.trigger_jump()
	)
	btn_box.add_child(jump_btn)

	_sprint_btn = _make_action_btn("RUN", Rect2(44, 114, 78, 72), Color(0.84, 0.62, 0.14, 0.85))
	_sprint_btn.toggle_mode = true
	_sprint_btn.toggled.connect(func(on: bool):
		if _player != null:
			_player.touch_sprint = on
	)
	btn_box.add_child(_sprint_btn)

	var cam_btn := _make_action_btn("CAM", Rect2(154, 12, 68, 56), Color(0.16, 0.24, 0.32, 0.82))
	cam_btn.pressed.connect(func():
		if _player != null:
			_player.cycle_camera_mode()
	)
	btn_box.add_child(cam_btn)


func _make_action_btn(title: String, rect: Rect2, col: Color) -> Button:
	var b := Button.new()
	b.text = title
	b.position = rect.position
	b.size = rect.size
	b.focus_mode = Control.FOCUS_NONE
	var style := StyleBoxFlat.new()
	style.bg_color = col
	style.border_color = Color(1, 1, 1, 0.55)
	style.border_width_left = 2
	style.border_width_right = 2
	style.border_width_top = 2
	style.border_width_bottom = 2
	style.corner_radius_top_left = 40
	style.corner_radius_top_right = 40
	style.corner_radius_bottom_left = 40
	style.corner_radius_bottom_right = 40
	b.add_theme_stylebox_override("normal", style)
	b.add_theme_stylebox_override("hover", style)
	var pressed_style := style.duplicate() as StyleBoxFlat
	pressed_style.bg_color = col.lightened(0.25)
	b.add_theme_stylebox_override("pressed", pressed_style)
	b.add_theme_font_size_override("font_size", 16)
	return b


func _input(event: InputEvent) -> void:
	var vp_size := get_viewport().get_visible_rect().size
	if event is InputEventScreenTouch:
		var st := event as InputEventScreenTouch
		if st.pressed:
			if st.position.x < vp_size.x * 0.45 and st.position.y > vp_size.y * 0.42 and _joy_touch_id == -1:
				_joy_touch_id = st.index
				_joy_center = st.position
				_joy_knob = st.position
			elif st.position.x >= vp_size.x * 0.45 and _look_touch_id == -1:
				_look_touch_id = st.index
		else:
			if st.index == _joy_touch_id:
				_joy_touch_id = -1
				if _player != null:
					_player.touch_move = Vector2.ZERO
				_joy_widget.set_knob(Vector2.ZERO)
			elif st.index == _look_touch_id:
				_look_touch_id = -1
	elif event is InputEventScreenDrag:
		var sd := event as InputEventScreenDrag
		if sd.index == _joy_touch_id:
			var delta := sd.position - _joy_center
			if delta.length() > _joy_radius:
				delta = delta.normalized() * _joy_radius
			_joy_knob = _joy_center + delta
			var norm := delta / _joy_radius
			if _player != null:
				_player.touch_move = norm
			_joy_widget.set_knob(norm)
		elif sd.index == _look_touch_id and _player != null:
			_player.add_look_delta(sd.relative)


func _process(delta: float) -> void:
	if _player == null:
		return
	var p := _player.global_position
	var yaw := _player.get_camera_yaw()
	if _radar != null:
		_radar.update_state(Vector2(p.x, p.z), yaw)
	_update_street_name(p.x, p.z)
	_time_minutes += delta * 0.6
	var total_m := int(_time_minutes) % (24 * 60)
	_clock_label.text = "%02d:%02d WAT" % [total_m / 60, total_m % 60]
	var fps := Engine.get_frames_per_second()
	_wallet_label.text = "₦ %s" % _format_naira(_naira_balance)
	_wallet_label.tooltip_text = "%d FPS" % fps


func _format_naira(val: int) -> String:
	var s := str(val)
	var out := ""
	var count := 0
	for i in range(s.length() - 1, -1, -1):
		out = s[i] + out
		count += 1
		if count % 3 == 0 and i != 0:
			out = "," + out
	return out


func _update_street_name(gx: float, gz: float) -> void:
	var district := "LEKKI PHASE 1" if gx >= 50.0 else ("IKOYI" if gz < 260.0 else "VICTORIA ISLAND")
	var best_name := ""
	var best_d2 := 9999999.0

	# Check proximity to Lekki-Ikoyi Link Bridge first
	var bridge: Dictionary = _minimap.get("bridge", {})
	var bpts: Array = bridge.get("pts", [])
	for pt in bpts:
		var dx := gx - float(pt[0])
		var dz := gz - float(pt[1])
		var d2 := dx * dx + dz * dz
		if d2 < 2400.0:
			_street_label.text = "LEKKI–IKOYI LINK BRIDGE • FIVE COWRIES CREEK"
			return

	for lbl in _minimap.get("labels", []):
		var dx := gx - float(lbl["gx"])
		var dz := gz - float(lbl["gz"])
		var d2 := dx * dx + dz * dz
		if d2 < best_d2:
			best_d2 = d2
			best_name = str(lbl["name"]).to_upper()

	if best_name != "" and best_d2 < 90000.0:
		_street_label.text = "%s • %s" % [best_name, district]
	else:
		_street_label.text = "WATERFRONT BOULEVARD • %s" % district


class JoystickOverlay extends Control:
	var _knob_norm := Vector2.ZERO

	func set_knob(norm: Vector2) -> void:
		_knob_norm = norm
		queue_redraw()

	func _draw() -> void:
		var center := size * 0.5
		var rad := minf(size.x, size.y) * 0.44
		draw_circle(center, rad, Color(0.05, 0.08, 0.11, 0.45))
		draw_arc(center, rad, 0.0, TAU, 40, Color(0.16, 0.78, 0.48, 0.72), 2.5)
		draw_circle(center + _knob_norm * (rad * 0.65), rad * 0.36, Color(0.24, 0.88, 0.56, 0.78))


class GpsRadar extends Control:
	var _minimap: Dictionary = {}
	var _player_xz := Vector2.ZERO
	var _yaw := 0.0

	func setup(data: Dictionary) -> void:
		_minimap = data

	func update_state(pos_xz: Vector2, yaw: float) -> void:
		_player_xz = pos_xz
		_yaw = yaw
		queue_redraw()

	func _to_radar(world_pt: Vector2, center: Vector2, scale_px: float, cos_y: float, sin_y: float) -> Vector2:
		var rel := world_pt - _player_xz
		# Rotate opposite to camera yaw so camera forward points UP (-Y in screen)
		var rx := rel.x * cos_y - rel.y * sin_y
		var rz := rel.x * sin_y + rel.y * cos_y
		return center + Vector2(rx, rz) * scale_px

	func _draw_clipped_line(p0: Vector2, p1: Vector2, center: Vector2, rad: float, col: Color, width: float) -> void:
		var a := p0 - center
		var b := p1 - center
		var d := b - a
		var len2 := d.length_squared()
		if len2 < 0.01:
			return
		# Clip segment [0, 1] to circle of radius rad
		var aa := d.dot(d)
		var bb := 2.0 * a.dot(d)
		var cc := a.dot(a) - rad * rad
		var disc := bb * bb - 4.0 * aa * cc
		if disc < 0.0:
			return
		var sq := sqrt(disc)
		var t0 := maxf(0.0, (-bb - sq) / (2.0 * aa))
		var t1 := minf(1.0, (-bb + sq) / (2.0 * aa))
		if t1 > t0:
			draw_line(center + a + d * t0, center + a + d * t1, col, width, true)

	func _draw() -> void:
		var center := size * 0.5
		var rad := minf(size.x, size.y) * 0.48
		var radar_range_m := 340.0
		var scale_px := rad / radar_range_m

		# Base dark circular radar backdrop + water tint band
		draw_circle(center, rad, Color(0.06, 0.11, 0.14, 0.88))

		var cos_y := cos(-_yaw)
		var sin_y := sin(-_yaw)

		# Draw water polygon outlines / subtle water channels
		for wp_raw in _minimap.get("water_polys", []):
			var wp: Array = wp_raw
			if wp.size() < 3:
				continue
			for i in range(wp.size()):
				var p0 := _to_radar(Vector2(float(wp[i][0]), float(wp[i][1])), center, scale_px, cos_y, sin_y)
				var ni: int = (i + 1) % wp.size()
				var p1 := _to_radar(Vector2(float(wp[ni][0]), float(wp[ni][1])), center, scale_px, cos_y, sin_y)
				_draw_clipped_line(p0, p1, center, rad - 3.0, Color(0.14, 0.52, 0.68, 0.90), 2.5)

		# Draw OSM streets
		for r in _minimap.get("roads", []):
			var pts: Array = r["pts"]
			var tier: int = int(r["tier"])
			var col := Color(0.45, 0.52, 0.58, 0.85) if tier == 0 else (Color(0.75, 0.78, 0.82, 0.92) if tier == 1 else Color(0.95, 0.86, 0.52, 0.95))
			var w := 1.4 if tier == 0 else (2.4 if tier == 1 else 3.4)
			for i in range(pts.size() - 1):
				var p0 := _to_radar(Vector2(float(pts[i][0]), float(pts[i][1])), center, scale_px, cos_y, sin_y)
				var p1 := _to_radar(Vector2(float(pts[i + 1][0]), float(pts[i + 1][1])), center, scale_px, cos_y, sin_y)
				_draw_clipped_line(p0, p1, center, rad - 3.0, col, w)

		# Highlight Lekki-Ikoyi Link Bridge in bright Lagos gold
		var bpts: Array = _minimap.get("bridge", {}).get("pts", [])
		for i in range(bpts.size() - 1):
			var p0 := _to_radar(Vector2(float(bpts[i][0]), float(bpts[i][1])), center, scale_px, cos_y, sin_y)
			var p1 := _to_radar(Vector2(float(bpts[i + 1][0]), float(bpts[i + 1][1])), center, scale_px, cos_y, sin_y)
			_draw_clipped_line(p0, p1, center, rad - 3.0, Color(1.0, 0.78, 0.22, 1.0), 4.2)

		# Outer emerald GPS bezel + North marker
		draw_arc(center, rad, 0.0, TAU, 56, Color(0.14, 0.76, 0.45, 0.95), 3.5)
		var north_dir := Vector2(-sin_y, -cos_y)
		var n_pos := center + north_dir * (rad - 8.0)
		draw_circle(n_pos, 9.0, Color(0.88, 0.22, 0.22, 0.95))

		# Player chevron in center pointing UP
		var arrow := PackedVector2Array([
			center + Vector2(0, -9),
			center + Vector2(7, 7),
			center + Vector2(0, 3),
			center + Vector2(-7, 7),
		])
		draw_colored_polygon(arrow, Color(0.26, 0.98, 0.56, 1.0))
