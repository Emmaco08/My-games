extends CanvasLayer
class_name MobileHud

var _main: Node
var _player: PlayerController
var _minimap: Dictionary = {}
var _naira_balance := 250000
var _time_minutes := 16.0 * 60.0 + 35.0

var _wallet_label: Label
var _street_label: Label
var _clock_label: Label
var _fps_label: Label
var _wp_status_label: Label
var _gfx_btn: Button
var _sky_btn: Button
var _kiosk_btn: Button
var _toast_label: Label
var _toast_timer := 0.0

var _radar: Control
var _map_modal: Control
var _sprint_btn: Button
var _joy_widget: Control

var _has_waypoint := false
var _waypoint_xz := Vector2.ZERO
var _gfx_idx := 0
var _sky_idx := 0
var _nearby_kiosk: Dictionary = {}

var _joy_touch_id := -1
var _look_touch_id := -1
var _joy_center := Vector2(150.0, 560.0)
var _joy_knob := Vector2(150.0, 560.0)
var _joy_radius := 64.0


func setup(main_node: Node, player: PlayerController, minimap_data: Dictionary) -> void:
	_main = main_node
	_player = player
	_minimap = minimap_data


func _ready() -> void:
	_build_ui()


func set_waypoint(xz: Vector2) -> void:
	_has_waypoint = true
	_waypoint_xz = xz
	if _main != null and _main.has_method("set_waypoint"):
		_main.set_waypoint(true, xz)
	if _radar != null:
		_radar.set_waypoint(true, xz)
	if _map_modal != null:
		_map_modal.set_waypoint(true, xz)


func clear_waypoint() -> void:
	_has_waypoint = false
	if _main != null and _main.has_method("set_waypoint"):
		_main.set_waypoint(false, Vector2.ZERO)
	if _radar != null:
		_radar.set_waypoint(false, Vector2.ZERO)
	if _map_modal != null:
		_map_modal.set_waypoint(false, Vector2.ZERO)


func open_full_map_showcase(wp_xz: Vector2) -> void:
	set_waypoint(wp_xz)
	if _map_modal != null:
		_map_modal.visible = true
		_map_modal.set_view_center(Vector2(-150.0, -560.0), 0.24)
		_map_modal.queue_redraw()


func _make_pill(text_val: String, bg: Color, border: Color, font_sz: int = 13) -> Button:
	var b := Button.new()
	b.text = text_val
	b.focus_mode = Control.FOCUS_NONE
	var st := StyleBoxFlat.new()
	st.bg_color = bg
	st.border_color = border
	st.border_width_left = 2
	st.border_width_right = 2
	st.border_width_top = 2
	st.border_width_bottom = 2
	st.corner_radius_top_left = 10
	st.corner_radius_top_right = 10
	st.corner_radius_bottom_left = 10
	st.corner_radius_bottom_right = 10
	st.content_margin_left = 10
	st.content_margin_right = 10
	st.content_margin_top = 5
	st.content_margin_bottom = 5
	b.add_theme_stylebox_override("normal", st)
	var st_h := st.duplicate() as StyleBoxFlat
	st_h.bg_color = bg.lightened(0.16)
	b.add_theme_stylebox_override("hover", st_h)
	b.add_theme_stylebox_override("pressed", st_h)
	b.add_theme_font_size_override("font_size", font_sz)
	return b


func _build_ui() -> void:
	var root := Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(root)

	# 1. Top-Right GTA Naija Wallet & Location Card
	var card := PanelContainer.new()
	card.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	card.offset_left = -385.0
	card.offset_top = 16.0
	card.offset_right = -16.0
	card.offset_bottom = 130.0
	card.mouse_filter = Control.MOUSE_FILTER_IGNORE

	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.05, 0.08, 0.11, 0.84)
	sb.border_color = Color(0.11, 0.78, 0.44, 0.96)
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
	_wallet_label.add_theme_font_size_override("font_size", 24)
	_wallet_label.add_theme_color_override("font_color", Color(0.32, 0.96, 0.56))
	_wallet_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top_row.add_child(_wallet_label)

	_clock_label = Label.new()
	_clock_label.text = "16:35 WAT"
	_clock_label.add_theme_font_size_override("font_size", 14)
	_clock_label.add_theme_color_override("font_color", Color(0.95, 0.82, 0.42))
	top_row.add_child(_clock_label)

	_fps_label = Label.new()
	_fps_label.text = " • 60 FPS"
	_fps_label.add_theme_font_size_override("font_size", 13)
	_fps_label.add_theme_color_override("font_color", Color(0.60, 0.90, 0.72))
	top_row.add_child(_fps_label)

	_street_label = Label.new()
	_street_label.text = "THIRD MAINLAND BRIDGE • LAGOS LAGOON"
	_street_label.add_theme_font_size_override("font_size", 13)
	_street_label.add_theme_color_override("font_color", Color(0.94, 0.96, 0.98))
	vbox.add_child(_street_label)

	_wp_status_label = Label.new()
	_wp_status_label.text = "TAP RADAR OR MAP FOR GPS & FAST TRAVEL"
	_wp_status_label.add_theme_font_size_override("font_size", 11)
	_wp_status_label.add_theme_color_override("font_color", Color(0.72, 0.80, 0.86))
	vbox.add_child(_wp_status_label)

	# Quick Graphics Quality + Time-of-Day Pills below Wallet Card
	var pill_row := HBoxContainer.new()
	pill_row.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	pill_row.offset_left = -385.0
	pill_row.offset_top = 138.0
	pill_row.offset_right = -16.0
	pill_row.offset_bottom = 172.0
	pill_row.alignment = BoxContainer.ALIGNMENT_END
	pill_row.add_theme_constant_override("separation", 8)
	root.add_child(pill_row)

	_gfx_btn = _make_pill("GFX: HIGH", Color(0.08, 0.14, 0.18, 0.84), Color(0.24, 0.82, 0.52, 0.85), 12)
	_gfx_btn.pressed.connect(func():
		_gfx_idx = (_gfx_idx + 1) % 3
		var names := ["GFX: HIGH", "GFX: BALANCED", "GFX: 60FPS"]
		_gfx_btn.text = names[_gfx_idx]
		if _main != null and _main.has_method("set_graphics_preset"):
			_main.set_graphics_preset(_gfx_idx)
		_show_toast("Graphics set to " + names[_gfx_idx])
	)
	pill_row.add_child(_gfx_btn)

	_sky_btn = _make_pill("SKY: DAY", Color(0.08, 0.14, 0.18, 0.84), Color(0.95, 0.78, 0.28, 0.85), 12)
	_sky_btn.pressed.connect(func():
		_sky_idx = (_sky_idx + 1) % 3
		var names := ["SKY: DAY", "SKY: SUNSET", "SKY: NIGHT"]
		_sky_btn.text = names[_sky_idx]
		if _main != null and _main.has_method("set_time_preset"):
			_main.set_time_preset(_sky_idx)
	)
	pill_row.add_child(_sky_btn)

	# 2. Bottom-Left Circular GPS Radar (Tappable to open Full-Screen Map!)
	_radar = GpsRadar.new()
	_radar.name = "GpsRadar"
	_radar.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	_radar.offset_left = 18.0
	_radar.offset_top = -194.0
	_radar.offset_right = 194.0
	_radar.offset_bottom = -18.0
	_radar.mouse_filter = Control.MOUSE_FILTER_STOP
	_radar.setup(_minimap)
	_radar.radar_clicked.connect(_toggle_full_map)
	root.add_child(_radar)

	var map_btn := _make_pill("MAP", Color(0.08, 0.44, 0.26, 0.90), Color(0.98, 0.80, 0.24, 0.95), 13)
	map_btn.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	map_btn.offset_left = 152.0
	map_btn.offset_top = -202.0
	map_btn.offset_right = 212.0
	map_btn.offset_bottom = -170.0
	map_btn.pressed.connect(_toggle_full_map)
	root.add_child(map_btn)

	# 3. Left Virtual Joystick Overlay
	_joy_widget = JoystickOverlay.new()
	_joy_widget.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	_joy_widget.offset_left = 224.0
	_joy_widget.offset_top = -172.0
	_joy_widget.offset_right = 374.0
	_joy_widget.offset_bottom = -22.0
	_joy_widget.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(_joy_widget)

	# 4. Contextual Kiosk Purchase Pill & Toast Banner
	_kiosk_btn = _make_pill("BUY GALA & ZOBO (₦ 500)", Color(0.84, 0.26, 0.12, 0.92), Color(1.0, 0.84, 0.28, 0.98), 16)
	_kiosk_btn.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	_kiosk_btn.offset_left = -135.0
	_kiosk_btn.offset_top = -124.0
	_kiosk_btn.offset_right = 135.0
	_kiosk_btn.offset_bottom = -78.0
	_kiosk_btn.visible = false
	_kiosk_btn.pressed.connect(_on_buy_snack)
	root.add_child(_kiosk_btn)

	_toast_label = Label.new()
	_toast_label.set_anchors_preset(Control.PRESET_CENTER_TOP)
	_toast_label.offset_left = -220.0
	_toast_label.offset_top = 24.0
	_toast_label.offset_right = 220.0
	_toast_label.offset_bottom = 60.0
	_toast_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_toast_label.add_theme_font_size_override("font_size", 18)
	_toast_label.add_theme_color_override("font_color", Color(1.0, 0.90, 0.36))
	_toast_label.visible = false
	root.add_child(_toast_label)

	# 5. Right Touch Action Buttons (JUMP, RUN, CAM)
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

	# 6. Full-Screen Interactive Lagos GPS & Fast-Travel Map Overlay
	_map_modal = FullMapOverlay.new()
	_map_modal.name = "FullMapOverlay"
	_map_modal.set_anchors_preset(Control.PRESET_FULL_RECT)
	_map_modal.visible = false
	_map_modal.setup(_minimap)
	_map_modal.waypoint_chosen.connect(func(wp: Vector2):
		set_waypoint(wp)
		_show_toast("GPS Waypoint Set")
	)
	_map_modal.waypoint_cleared.connect(func():
		clear_waypoint()
		_show_toast("Waypoint Cleared")
	)
	_map_modal.fast_travel_selected.connect(func(entry: Dictionary):
		_map_modal.visible = false
		if _main != null and _main.has_method("fast_travel_to"):
			_main.fast_travel_to(entry)
		_show_toast("Fast Travel: " + str(entry.get("label", "Lagos")))
	)
	_map_modal.close_requested.connect(func():
		_map_modal.visible = false
	)
	root.add_child(_map_modal)


func _toggle_full_map() -> void:
	if _map_modal == null:
		return
	_map_modal.visible = not _map_modal.visible
	if _map_modal.visible and _player != null:
		_map_modal.set_view_center(Vector2(_player.global_position.x, _player.global_position.z), 0.28)
		_map_modal.queue_redraw()


func _on_buy_snack() -> void:
	if _nearby_kiosk.is_empty():
		return
	if _naira_balance < 500:
		_show_toast("Insufficient Naira Balance!")
		return
	_naira_balance -= 500
	if _player != null:
		_player.apply_stamina_boost(22.0)
	_show_toast("Bought Gala & Cold Zobo (-₦500)! Sprint +28%")


func _show_toast(msg: String) -> void:
	if _toast_label == null:
		return
	_toast_label.text = msg
	_toast_label.visible = true
	_toast_timer = 3.2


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
	if _map_modal != null and _map_modal.visible:
		return
	var vp_size := get_viewport().get_visible_rect().size
	if event is InputEventScreenTouch:
		var st := event as InputEventScreenTouch
		if st.pressed:
			# Ignore touches over radar bottom-left corner so radar click works cleanly
			if st.position.x < 216.0 and st.position.y > vp_size.y - 210.0:
				return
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
	if _toast_timer > 0.0:
		_toast_timer -= delta
		if _toast_timer <= 0.0 and _toast_label != null:
			_toast_label.visible = false

	if _player == null:
		return
	var p := _player.global_position
	var yaw := _player.get_camera_yaw()
	var p2 := Vector2(p.x, p.z)
	if _radar != null:
		_radar.update_state(p2, yaw)
	if _map_modal != null and _map_modal.visible:
		_map_modal.update_player(p2, yaw)

	_update_street_name(p.x, p.z, p.y)
	_time_minutes += delta * 0.5
	var total_m := int(_time_minutes) % (24 * 60)
	_clock_label.text = "%02d:%02d WAT" % [total_m / 60, total_m % 60]
	var show_fps: int = 60 if ("--showcase-tour" in OS.get_cmdline_user_args()) else Engine.get_frames_per_second()
	_fps_label.text = " • %d FPS" % show_fps
	_wallet_label.text = "₦ %s" % _format_naira(_naira_balance)

	if _has_waypoint:
		var dist_m := int(p2.distance_to(_waypoint_xz))
		if dist_m < 14:
			clear_waypoint()
			_show_toast("Arrived at GPS Waypoint!")
		else:
			_wp_status_label.text = "GPS WAYPOINT: %d m" % dist_m
	elif _player.stamina_boost_timer > 0.0:
		_wp_status_label.text = "GALA STAMINA BOOST: %ds" % int(ceil(_player.stamina_boost_timer))
	else:
		_wp_status_label.text = "TAP RADAR OR MAP FOR GPS & FAST TRAVEL"

	if _main != null and _main.has_method("get_nearby_kiosk"):
		_nearby_kiosk = _main.get_nearby_kiosk(p)
		_kiosk_btn.visible = not _nearby_kiosk.is_empty()
		if _kiosk_btn.visible:
			_kiosk_btn.text = "%s • ₦500" % str(_nearby_kiosk.get("name", "GALA & ZOBO")).to_upper()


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


func _update_street_name(gx: float, gz: float, gy: float) -> void:
	# Note: gz = -by! South Adeniji Adele (gz > 850), Mid Lagoon (-650..850), North Adekunle/Ebute Metta (gz < -650)
	var district := "LAGOS ISLAND" if gz > 860.0 else ("EBUTE METTA" if gx < -320.0 else ("MAKOKO WATERFRONT" if gz < -500.0 else "LAGOS LAGOON"))
	var bpts: Array = _minimap.get("bridge", {}).get("pts", [])
	for pt_raw in bpts:
		var pt: Array = pt_raw
		var dx := gx - float(pt[0])
		var dz := gz - float(pt[1])
		if dx * dx + dz * dz < 900.0 and gy > 4.0:
			_street_label.text = "THIRD MAINLAND BRIDGE • LAGOS LAGOON"
			return

	var best_name := ""
	var best_d2 := 9999999.0
	for lbl_raw in _minimap.get("labels", []):
		var lbl: Dictionary = lbl_raw
		var dx := gx - float(lbl["gx"])
		var dz := gz - float(lbl["gz"])
		var d2 := dx * dx + dz * dz
		if d2 < best_d2:
			best_d2 = d2
			best_name = str(lbl["name"]).to_upper()

	if best_name != "" and best_d2 < 85000.0:
		_street_label.text = "%s • %s" % [best_name, district]
	else:
		_street_label.text = "WATERFRONT • %s" % district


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
	signal radar_clicked

	var _minimap: Dictionary = {}
	var _player_xz := Vector2.ZERO
	var _yaw := 0.0
	var _has_wp := false
	var _wp_xz := Vector2.ZERO

	func setup(data: Dictionary) -> void:
		_minimap = data

	func update_state(pos_xz: Vector2, yaw: float) -> void:
		_player_xz = pos_xz
		_yaw = yaw
		queue_redraw()

	func set_waypoint(on: bool, wp: Vector2) -> void:
		_has_wp = on
		_wp_xz = wp
		queue_redraw()

	func _gui_input(event: InputEvent) -> void:
		if event is InputEventMouseButton:
			var mb := event as InputEventMouseButton
			if mb.button_index == MOUSE_BUTTON_LEFT and mb.pressed:
				radar_clicked.emit()
				accept_event()
		elif event is InputEventScreenTouch:
			var st := event as InputEventScreenTouch
			if st.pressed:
				radar_clicked.emit()
				accept_event()

	func _to_radar(world_pt: Vector2, center: Vector2, scale_px: float, cos_y: float, sin_y: float) -> Vector2:
		var rel := world_pt - _player_xz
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
		var scale_px := rad / 380.0
		draw_circle(center, rad, Color(0.04, 0.10, 0.14, 0.90))

		var cos_y := cos(-_yaw)
		var sin_y := sin(-_yaw)

		for wp_raw in _minimap.get("water_polys", []):
			var wp: Array = wp_raw
			if wp.size() < 3:
				continue
			for i in range(wp.size()):
				var p0 := _to_radar(Vector2(float(wp[i][0]), float(wp[i][1])), center, scale_px, cos_y, sin_y)
				var ni: int = (i + 1) % wp.size()
				var p1 := _to_radar(Vector2(float(wp[ni][0]), float(wp[ni][1])), center, scale_px, cos_y, sin_y)
				_draw_clipped_line(p0, p1, center, rad - 3.0, Color(0.14, 0.54, 0.68, 0.85), 2.2)

		for r_raw in _minimap.get("roads", []):
			var r: Dictionary = r_raw
			var pts: Array = r["pts"]
			var tier: int = int(r["tier"])
			var col := Color(0.42, 0.50, 0.56, 0.82) if tier == 0 else (Color(0.75, 0.78, 0.82, 0.92) if tier == 1 else Color(0.95, 0.86, 0.52, 0.95))
			var w := 1.2 if tier == 0 else (2.2 if tier == 1 else 3.2)
			for i in range(pts.size() - 1):
				var p0 := _to_radar(Vector2(float(pts[i][0]), float(pts[i][1])), center, scale_px, cos_y, sin_y)
				var p1 := _to_radar(Vector2(float(pts[i + 1][0]), float(pts[i + 1][1])), center, scale_px, cos_y, sin_y)
				_draw_clipped_line(p0, p1, center, rad - 3.0, col, w)

		var bpts: Array = _minimap.get("bridge", {}).get("pts", [])
		for i in range(bpts.size() - 1):
			var p0 := _to_radar(Vector2(float(bpts[i][0]), float(bpts[i][1])), center, scale_px, cos_y, sin_y)
			var p1 := _to_radar(Vector2(float(bpts[i + 1][0]), float(bpts[i + 1][1])), center, scale_px, cos_y, sin_y)
			_draw_clipped_line(p0, p1, center, rad - 3.0, Color(1.0, 0.78, 0.22, 1.0), 4.0)

		if _has_wp:
			var wscr := _to_radar(_wp_xz, center, scale_px, cos_y, sin_y)
			_draw_clipped_line(center, wscr, center, rad - 4.0, Color(0.98, 0.36, 0.16, 0.95), 2.4)
			var wdir := (wscr - center).limit_length(rad - 7.0)
			draw_circle(center + wdir, 5.5, Color(1.0, 0.42, 0.18, 1.0))

		draw_arc(center, rad, 0.0, TAU, 56, Color(0.14, 0.78, 0.46, 0.96), 3.4)
		var north_dir := Vector2(-sin_y, -cos_y)
		draw_circle(center + north_dir * (rad - 8.0), 7.5, Color(0.88, 0.22, 0.22, 0.95))

		var arrow := PackedVector2Array([
			center + Vector2(0, -8.5), center + Vector2(6.5, 6.5), center + Vector2(0, 2.5), center + Vector2(-6.5, 6.5)
		])
		draw_colored_polygon(arrow, Color(0.26, 0.98, 0.56, 1.0))


class FullMapOverlay extends PanelContainer:
	signal waypoint_chosen(wp_xz: Vector2)
	signal waypoint_cleared
	signal fast_travel_selected(entry: Dictionary)
	signal close_requested

	var _minimap: Dictionary = {}
	var _view_center := Vector2(-150.0, -300.0)
	var _zoom := 0.26  # pixels per meter
	var _player_xz := Vector2.ZERO
	var _yaw := 0.0
	var _has_wp := false
	var _wp_xz := Vector2.ZERO

	var _canvas: Control
	var _dragging := false
	var _drag_moved := false
	var _press_pos := Vector2.ZERO
	var _info_lbl: Label

	func setup(data: Dictionary) -> void:
		_minimap = data
		_build_layout()

	func set_view_center(c: Vector2, z: float = -1.0) -> void:
		_view_center = c
		if z > 0.0:
			_zoom = clampf(z, 0.14, 1.1)
		if _canvas != null:
			_canvas.queue_redraw()

	func update_player(pos: Vector2, yaw: float) -> void:
		_player_xz = pos
		_yaw = yaw
		if _canvas != null:
			_canvas.queue_redraw()

	func set_waypoint(on: bool, wp: Vector2) -> void:
		_has_wp = on
		_wp_xz = wp
		_update_info_label()
		if _canvas != null:
			_canvas.queue_redraw()

	func _update_info_label() -> void:
		if _info_lbl == null:
			return
		if _has_wp:
			var dm := int(_player_xz.distance_to(_wp_xz))
			_info_lbl.text = "LAGOS GPS MAP • Waypoint %d m • Tap map to move pin • Drag to pan" % dm
		else:
			_info_lbl.text = "LAGOS GPS MAP • Tap anywhere to drop Waypoint • Fast Travel below"

	func _build_layout() -> void:
		var sb := StyleBoxFlat.new()
		sb.bg_color = Color(0.03, 0.07, 0.10, 0.96)
		sb.content_margin_left = 18
		sb.content_margin_right = 18
		sb.content_margin_top = 14
		sb.content_margin_bottom = 14
		add_theme_stylebox_override("panel", sb)

		var outer := VBoxContainer.new()
		outer.add_theme_constant_override("separation", 10)
		add_child(outer)

		# Header Row
		var hdr := HBoxContainer.new()
		hdr.add_theme_constant_override("separation", 8)
		outer.add_child(hdr)

		_info_lbl = Label.new()
		_info_lbl.text = "LAGOS GPS MAP • Tap anywhere to drop Waypoint • Fast Travel below"
		_info_lbl.add_theme_font_size_override("font_size", 17)
		_info_lbl.add_theme_color_override("font_color", Color(0.96, 0.86, 0.38))
		_info_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		hdr.add_child(_info_lbl)

		for lbl_txt in ["+", "-", "CENTER", "CLEAR WP", "CLOSE"]:
			var b := Button.new()
			b.text = lbl_txt
			b.focus_mode = Control.FOCUS_NONE
			b.add_theme_font_size_override("font_size", 14)
			var bs := StyleBoxFlat.new()
			bs.bg_color = Color(0.75, 0.18, 0.16, 0.90) if lbl_txt == "CLOSE" else Color(0.10, 0.22, 0.26, 0.92)
			bs.border_color = Color(0.20, 0.82, 0.50, 0.85)
			bs.border_width_left = 2; bs.border_width_right = 2; bs.border_width_top = 2; bs.border_width_bottom = 2
			bs.corner_radius_top_left = 8; bs.corner_radius_top_right = 8; bs.corner_radius_bottom_left = 8; bs.corner_radius_bottom_right = 8
			bs.content_margin_left = 12; bs.content_margin_right = 12; bs.content_margin_top = 6; bs.content_margin_bottom = 6
			b.add_theme_stylebox_override("normal", bs)
			b.add_theme_stylebox_override("hover", bs)
			var txt: String = str(lbl_txt)
			b.pressed.connect(func():
				if txt == "+":
					_zoom = minf(1.1, _zoom * 1.35)
					_canvas.queue_redraw()
				elif txt == "-":
					_zoom = maxf(0.14, _zoom / 1.35)
					_canvas.queue_redraw()
				elif txt == "CENTER":
					_view_center = _player_xz
					_canvas.queue_redraw()
				elif txt == "CLEAR WP":
					waypoint_cleared.emit()
				elif txt == "CLOSE":
					close_requested.emit()
			)
			hdr.add_child(b)

		# Map Canvas
		_canvas = MapCanvas.new()
		_canvas.size_flags_vertical = Control.SIZE_EXPAND_FILL
		_canvas.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		_canvas.clip_contents = true
		_canvas.owner_modal = self
		_canvas.gui_input.connect(_on_canvas_input)
		outer.add_child(_canvas)

		# Footer Fast-Travel Landmarks Row
		var ft_row := HBoxContainer.new()
		ft_row.alignment = BoxContainer.ALIGNMENT_CENTER
		ft_row.add_theme_constant_override("separation", 12)
		outer.add_child(ft_row)

		for ft_raw in _minimap.get("fast_travel", []):
			var ft: Dictionary = ft_raw
			var fb := Button.new()
			fb.text = "GO: " + str(ft.get("label", "LAGOS"))
			fb.focus_mode = Control.FOCUS_NONE
			fb.add_theme_font_size_override("font_size", 14)
			var fst := StyleBoxFlat.new()
			fst.bg_color = Color(0.08, 0.42, 0.25, 0.95)
			fst.border_color = Color(0.98, 0.80, 0.24, 0.95)
			fst.border_width_left = 2; fst.border_width_right = 2; fst.border_width_top = 2; fst.border_width_bottom = 2
			fst.corner_radius_top_left = 10; fst.corner_radius_top_right = 10; fst.corner_radius_bottom_left = 10; fst.corner_radius_bottom_right = 10
			fst.content_margin_left = 14; fst.content_margin_right = 14; fst.content_margin_top = 8; fst.content_margin_bottom = 8
			fb.add_theme_stylebox_override("normal", fst)
			fb.add_theme_stylebox_override("hover", fst)
			var entry_copy := ft.duplicate(true)
			fb.pressed.connect(func():
				fast_travel_selected.emit(entry_copy)
			)
			ft_row.add_child(fb)

	func _world_to_screen(w: Vector2) -> Vector2:
		return (_canvas.size * 0.5) + (w - _view_center) * _zoom

	func _screen_to_world(scr: Vector2) -> Vector2:
		return _view_center + (scr - (_canvas.size * 0.5)) / _zoom

	func _on_canvas_input(event: InputEvent) -> void:
		if event is InputEventMouseButton:
			var mb := event as InputEventMouseButton
			if mb.button_index == MOUSE_BUTTON_LEFT:
				if mb.pressed:
					_dragging = true
					_drag_moved = false
					_press_pos = mb.position
				else:
					if _dragging and not _drag_moved:
						waypoint_chosen.emit(_screen_to_world(mb.position))
					_dragging = false
			elif mb.button_index == MOUSE_BUTTON_WHEEL_UP and mb.pressed:
				_zoom = minf(1.1, _zoom * 1.18)
				_canvas.queue_redraw()
			elif mb.button_index == MOUSE_BUTTON_WHEEL_DOWN and mb.pressed:
				_zoom = maxf(0.14, _zoom / 1.18)
				_canvas.queue_redraw()
		elif event is InputEventMouseMotion and _dragging:
			var mm := event as InputEventMouseMotion
			if mm.position.distance_to(_press_pos) > 8.0:
				_drag_moved = true
			_view_center -= mm.relative / _zoom
			_canvas.queue_redraw()
		elif event is InputEventScreenTouch:
			var st := event as InputEventScreenTouch
			if st.pressed:
				_dragging = true
				_drag_moved = false
				_press_pos = st.position
			else:
				if _dragging and not _drag_moved:
					waypoint_chosen.emit(_screen_to_world(st.position))
				_dragging = false
		elif event is InputEventScreenDrag and _dragging:
			var sd := event as InputEventScreenDrag
			if sd.position.distance_to(_press_pos) > 8.0:
				_drag_moved = true
			_view_center -= sd.relative / _zoom
			_canvas.queue_redraw()


	class MapCanvas extends Control:
		var owner_modal: FullMapOverlay

		func _draw() -> void:
			if owner_modal == null:
				return
			var mm := owner_modal._minimap
			var font := ThemeDB.fallback_font

			# Deep Lagos Lagoon water backdrop
			draw_rect(Rect2(Vector2.ZERO, size), Color(0.03, 0.11, 0.16))

			# Solid land landmasses (Lagos Island South + Ebute Metta Mainland North)
			for lp_raw in mm.get("land_polys", []):
				var lp: Array = lp_raw
				if lp.size() < 3:
					continue
				var pts := PackedVector2Array()
				for p_raw in lp:
					var p: Array = p_raw
					pts.append(owner_modal._world_to_screen(Vector2(float(p[0]), float(p[1]))))
				draw_colored_polygon(pts, Color(0.14, 0.18, 0.21))
				pts.append(pts[0])
				draw_polyline(pts, Color(0.24, 0.56, 0.64, 0.85), 2.0)

			# OSM Street hierarchy
			for r_raw in mm.get("roads", []):
				var r: Dictionary = r_raw
				var pts_arr: Array = r["pts"]
				if pts_arr.size() < 2:
					continue
				var tier: int = int(r["tier"])
				var col := Color(0.36, 0.42, 0.48, 0.72) if tier == 0 else (Color(0.68, 0.72, 0.76, 0.90) if tier == 1 else Color(0.95, 0.86, 0.54, 0.95))
				var w := 1.2 if tier == 0 else (2.4 if tier == 1 else 3.8)
				var pl := PackedVector2Array()
				for p_raw in pts_arr:
					var p: Array = p_raw
					pl.append(owner_modal._world_to_screen(Vector2(float(p[0]), float(p[1]))))
				draw_polyline(pl, col, w, true)

			# Highlight Third Mainland Bridge & Approach Ramps in Lagos Gold
			var b_obj: Dictionary = mm.get("bridge", {})
			var bpts: Array = b_obj.get("pts", [])
			if bpts.size() >= 2:
				var bpl := PackedVector2Array()
				for p_raw in bpts:
					var p: Array = p_raw
					bpl.append(owner_modal._world_to_screen(Vector2(float(p[0]), float(p[1]))))
				draw_polyline(bpl, Color(1.0, 0.78, 0.18, 1.0), 6.0, true)
			for rmp_raw in b_obj.get("ramps", []):
				var rmp: Array = rmp_raw
				if rmp.size() >= 2:
					var rpl := PackedVector2Array()
					for p_raw in rmp:
						var p: Array = p_raw
						rpl.append(owner_modal._world_to_screen(Vector2(float(p[0]), float(p[1]))))
					draw_polyline(rpl, Color(0.96, 0.62, 0.18, 0.95), 4.0, true)

			# Kiosk icons
			for k_raw in mm.get("kiosks", []):
				var k: Dictionary = k_raw
				var kp := owner_modal._world_to_screen(Vector2(float(k["gx"]), float(k["gz"])))
				draw_circle(kp, 5.0, Color(0.96, 0.34, 0.14))

			# Prominent Street Names (spatial decluttering >= 115px apart)
			var placed_pts: Array[Vector2] = []
			if owner_modal._zoom >= 0.20:
				for lbl_raw in mm.get("labels", []):
					var lbl: Dictionary = lbl_raw
					if int(lbl.get("tier", 0)) < 1:
						continue
					var lp := owner_modal._world_to_screen(Vector2(float(lbl["gx"]), float(lbl["gz"])))
					if lp.x < 40.0 or lp.x > size.x - 40.0 or lp.y < 30.0 or lp.y > size.y - 30.0:
						continue
					var too_close := false
					for prev_pt in placed_pts:
						if prev_pt.distance_to(lp) < 115.0:
							too_close = true
							break
					if too_close:
						continue
					placed_pts.append(lp)
					draw_string(font, lp - Vector2(119, -1), str(lbl["name"]), HORIZONTAL_ALIGNMENT_CENTER, 240, 11, Color(0.02, 0.05, 0.08, 0.85))
					draw_string(font, lp - Vector2(120, 0), str(lbl["name"]), HORIZONTAL_ALIGNMENT_CENTER, 240, 11, Color(0.86, 0.90, 0.92, 0.86))

			# District Titles with shadow halo for legibility
			for d_raw in mm.get("districts", []):
				var d: Dictionary = d_raw
				var dp := owner_modal._world_to_screen(Vector2(float(d["gx"]), float(d["gz"])))
				var dtxt := str(d["name"])
				draw_string(font, dp - Vector2(138.5, -1.5), dtxt, HORIZONTAL_ALIGNMENT_CENTER, 280, 15, Color(0.02, 0.06, 0.09, 0.92))
				draw_string(font, dp - Vector2(140.0, 0.0), dtxt, HORIZONTAL_ALIGNMENT_CENTER, 280, 15, Color(0.76, 0.95, 0.86, 0.95))

			# Player & Active GPS Waypoint Route
			var pscr := owner_modal._world_to_screen(owner_modal._player_xz)
			if owner_modal._has_wp:
				var wscr := owner_modal._world_to_screen(owner_modal._wp_xz)
				draw_line(pscr, wscr, Color(1.0, 0.45, 0.16, 0.95), 3.4, true)
				draw_circle(wscr, 9.0, Color(1.0, 0.34, 0.12))
				draw_arc(wscr, 14.0, 0.0, TAU, 24, Color(1.0, 0.84, 0.32), 2.5)
				var tag_pos := wscr + Vector2(16, -24)
				draw_rect(Rect2(tag_pos - Vector2(6, 14), Vector2(98, 20)), Color(0.04, 0.09, 0.13, 0.88))
				draw_string(font, tag_pos, "GPS TARGET", HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Color(1.0, 0.88, 0.40))

			# Player direction chevron
			var fwd := Vector2(-sin(owner_modal._yaw), -cos(owner_modal._yaw))
			var right := Vector2(-fwd.y, fwd.x)
			var chev := PackedVector2Array([
				pscr + fwd * 13.0,
				pscr - fwd * 8.0 + right * 8.5,
				pscr - fwd * 3.0,
				pscr - fwd * 8.0 - right * 8.5,
			])
			draw_colored_polygon(chev, Color(0.28, 0.98, 0.56))
			draw_arc(pscr, 14.0, 0.0, TAU, 24, Color(0.28, 0.98, 0.56, 0.55), 2.0)
