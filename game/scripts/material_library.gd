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
	normal_scale: float = 1.0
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
	return mat


func _build_all() -> void:
	var tex_dir := "res://assets/textures/"
	_materials["Mat_Road"] = _make_pbr(
		tex_dir + "asphalt_albedo.png",
		tex_dir + "asphalt_normal.png",
		tex_dir + "asphalt_roughness.png",
		Color.WHITE, 0.0, 0.92, 0.9
	)
	_materials["Mat_Sidewalk"] = _make_pbr(
		tex_dir + "paving_albedo.png",
		tex_dir + "paving_normal.png",
		tex_dir + "paving_roughness.png",
		Color(0.95, 0.93, 0.89), 0.0, 0.88, 1.0
	)
	_materials["Mat_Land"] = _make_pbr(
		tex_dir + "paving_albedo.png",
		tex_dir + "paving_normal.png",
		tex_dir + "paving_roughness.png",
		Color(0.84, 0.82, 0.76), 0.0, 0.94, 0.85
	)
	_materials["Mat_Seawall"] = _make_pbr(
		tex_dir + "paving_albedo.png",
		tex_dir + "paving_normal.png",
		tex_dir + "paving_roughness.png",
		Color(0.62, 0.61, 0.58), 0.0, 0.95, 1.1
	)
	(_materials["Mat_Seawall"] as StandardMaterial3D).cull_mode = BaseMaterial3D.CULL_DISABLED
	_materials["Mat_FacadeGlass"] = _make_pbr(
		tex_dir + "facade_glass_albedo.png",
		tex_dir + "facade_glass_normal.png",
		tex_dir + "facade_glass_roughness.png",
		Color.WHITE, 0.35, 0.32, 0.9
	)
	_materials["Mat_FacadeRes"] = _make_pbr(
		tex_dir + "facade_res_albedo.png",
		tex_dir + "facade_res_normal.png",
		tex_dir + "facade_res_roughness.png",
		Color.WHITE, 0.0, 0.88, 1.0
	)
	_materials["Mat_Roof"] = _make_pbr(
		tex_dir + "roof_albedo.png",
		tex_dir + "roof_normal.png",
		tex_dir + "roof_roughness.png",
		Color.WHITE, 0.05, 0.78, 1.0
	)

	var concrete := StandardMaterial3D.new()
	concrete.albedo_color = Color(0.86, 0.85, 0.82)
	concrete.roughness = 0.62
	concrete.normal_enabled = true
	concrete.normal_texture = _load_tex(tex_dir + "paving_normal.png")
	concrete.normal_scale = 0.35
	concrete.cull_mode = BaseMaterial3D.CULL_DISABLED
	_materials["Mat_BridgeConcrete"] = concrete

	var cable := StandardMaterial3D.new()
	cable.albedo_color = Color(0.95, 0.96, 0.98)
	cable.metallic = 0.75
	cable.roughness = 0.25
	_materials["Mat_BridgeCable"] = cable

	var canopy := StandardMaterial3D.new()
	canopy.albedo_color = Color(0.78, 0.82, 0.86)
	canopy.metallic = 0.68
	canopy.roughness = 0.28
	canopy.cull_mode = BaseMaterial3D.CULL_DISABLED
	_materials["Mat_TollCanopy"] = canopy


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
