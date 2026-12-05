extends RefCounted
class_name MaterialLibrary

var _materials: Dictionary = {}


func _init() -> void:
	_build_all()


func _load_tex(path: String) -> Texture2D:
	return load(path) as Texture2D


func _make_pbr(
	albedo_path: String,
	normal_path: String,
	rough_path: String,
	tint: Color = Color.WHITE,
	metallic: float = 0.0,
	rough_scale: float = 1.0,
	normal_scale: float = 1.0,
	cull_disabled: bool = false
) -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.albedo_color = tint
	if albedo_path != "":
		mat.albedo_texture = _load_tex(albedo_path)
	if normal_path != "":
		mat.normal_enabled = true
		mat.normal_texture = _load_tex(normal_path)
		mat.normal_scale = normal_scale
	if rough_path != "":
		mat.roughness_texture = _load_tex(rough_path)
	mat.roughness = rough_scale
	mat.metallic = metallic
	if cull_disabled:
		mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	return mat


func _build_all() -> void:
	var t := "res://assets/textures/"

	# Ground & Infrastructure
	_materials["Mat_Road"] = _make_pbr(t + "tmb_asphalt_albedo.png", t + "tmb_asphalt_normal.png", t + "tmb_asphalt_roughness.png", Color.WHITE, 0.0, 0.90, 0.95)
	_materials["Mat_Sidewalk"] = _make_pbr(t + "paving_albedo.png", t + "paving_normal.png", t + "paving_roughness.png", Color(0.95, 0.93, 0.89), 0.0, 0.88, 1.0)
	_materials["Mat_Land"] = _make_pbr(t + "paving_albedo.png", t + "paving_normal.png", t + "paving_roughness.png", Color(0.84, 0.80, 0.72), 0.0, 0.94, 0.85)
	_materials["Mat_Seawall"] = _make_pbr(t + "paving_albedo.png", t + "paving_normal.png", t + "paving_roughness.png", Color(0.60, 0.59, 0.56), 0.0, 0.95, 1.0, true)

	# Third Mainland Bridge
	_materials["Mat_BridgeConcrete"] = _make_pbr(t + "paving_albedo.png", t + "paving_normal.png", "", Color(0.88, 0.86, 0.82), 0.0, 0.72, 0.35, true)
	_materials["Mat_JerseyKerb"] = _make_pbr(t + "tmb_kerb_albedo.png", t + "tmb_kerb_normal.png", t + "tmb_kerb_roughness.png", Color.WHITE, 0.0, 0.78, 0.75, true)

	var sign_mat := StandardMaterial3D.new()
	sign_mat.albedo_texture = _load_tex(t + "tmb_sign_albedo.png")
	sign_mat.roughness = 0.42
	sign_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_materials["Mat_HighwaySign"] = sign_mat

	var steel := StandardMaterial3D.new()
	steel.albedo_color = Color(0.58, 0.62, 0.66)
	steel.metallic = 0.78
	steel.roughness = 0.32
	_materials["Mat_Steel"] = steel

	var lamp_glow := StandardMaterial3D.new()
	lamp_glow.albedo_color = Color(1.0, 0.94, 0.76)
	lamp_glow.emission_enabled = true
	lamp_glow.emission = Color(1.0, 0.86, 0.52)
	lamp_glow.emission_energy_multiplier = 2.4
	_materials["Mat_LampGlow"] = lamp_glow

	# Authentic Nigerian Building Walls
	_materials["Mat_NgPlasterCream"] = _make_pbr(t + "ng_plaster_albedo.png", t + "ng_plaster_normal.png", t + "ng_plaster_roughness.png", Color(0.98, 0.93, 0.82), 0.0, 0.88, 1.1)
	_materials["Mat_NgPlasterPeach"] = _make_pbr(t + "ng_plaster_albedo.png", t + "ng_plaster_normal.png", t + "ng_plaster_roughness.png", Color(0.96, 0.78, 0.66), 0.0, 0.88, 1.1)
	_materials["Mat_NgPlasterWhite"] = _make_pbr(t + "ng_plaster_albedo.png", t + "ng_plaster_normal.png", t + "ng_plaster_roughness.png", Color(0.98, 0.98, 0.96), 0.0, 0.85, 1.0)
	_materials["Mat_NgTenement"] = _make_pbr(t + "ng_tenement_albedo.png", t + "ng_tenement_normal.png", t + "ng_tenement_roughness.png", Color.WHITE, 0.0, 0.90, 1.15)
	_materials["Mat_NgCommercial"] = _make_pbr(t + "ng_commercial_albedo.png", t + "ng_commercial_normal.png", t + "ng_commercial_roughness.png", Color.WHITE, 0.18, 0.55, 1.05)
	_materials["Mat_NgTimber"] = _make_pbr(t + "ng_timber_albedo.png", t + "ng_timber_normal.png", t + "ng_timber_roughness.png", Color.WHITE, 0.0, 0.92, 1.1)
	_materials["Mat_CompoundFence"] = _make_pbr(t + "ng_fence_albedo.png", t + "ng_fence_normal.png", t + "ng_fence_roughness.png", Color.WHITE, 0.0, 0.90, 1.05)

	var white_pop := StandardMaterial3D.new()
	white_pop.albedo_color = Color(0.95, 0.95, 0.93)
	white_pop.roughness = 0.68
	_materials["Mat_WhitePOP"] = white_pop

	var iron_gate := StandardMaterial3D.new()
	iron_gate.albedo_color = Color(0.11, 0.12, 0.14)
	iron_gate.metallic = 0.75
	iron_gate.roughness = 0.36
	_materials["Mat_IronGate"] = iron_gate

	# Nigerian Roofs & Overhead Water Tanks
	_materials["Mat_RoofBurgundy"] = _make_pbr(t + "ng_roof_tile_albedo.png", t + "ng_roof_tile_normal.png", t + "ng_roof_tile_roughness.png", Color(0.62, 0.14, 0.15), 0.18, 0.62, 1.15, true)
	_materials["Mat_RoofGreen"] = _make_pbr(t + "ng_roof_tile_albedo.png", t + "ng_roof_tile_normal.png", t + "ng_roof_tile_roughness.png", Color(0.10, 0.42, 0.22), 0.18, 0.62, 1.15, true)
	_materials["Mat_RoofCharcoal"] = _make_pbr(t + "ng_roof_tile_albedo.png", t + "ng_roof_tile_normal.png", t + "ng_roof_tile_roughness.png", Color(0.22, 0.24, 0.28), 0.20, 0.62, 1.15, true)
	_materials["Mat_RoofRust"] = _make_pbr(t + "ng_roof_rust_albedo.png", t + "ng_roof_rust_normal.png", t + "ng_roof_rust_roughness.png", Color.WHITE, 0.15, 0.78, 1.2, true)

	var tank_blk := StandardMaterial3D.new()
	tank_blk.albedo_color = Color(0.07, 0.08, 0.09)
	tank_blk.roughness = 0.36
	_materials["Mat_TankBlack"] = tank_blk

	var tank_blu := StandardMaterial3D.new()
	tank_blu.albedo_color = Color(0.07, 0.34, 0.74)
	tank_blu.roughness = 0.36
	_materials["Mat_TankBlue"] = tank_blu


func apply_to_tree(root: Node) -> void:
	if root is MeshInstance3D:
		var mi := root as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var src_mat := mi.mesh.surface_get_material(s)
				if src_mat != null:
					var key := src_mat.resource_name
					if _materials.has(key):
						mi.set_surface_override_material(s, _materials[key])
	for child in root.get_children():
		apply_to_tree(child)
