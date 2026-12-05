shader_type spatial;
render_mode cull_disabled, depth_draw_opaque;

uniform sampler2D water_normal_tex : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D depth_tex : hint_depth_texture, filter_linear_mipmap;
uniform vec3 deep_color : source_color = vec3(0.028, 0.135, 0.140);
uniform vec3 shallow_color : source_color = vec3(0.11, 0.25, 0.20);
uniform vec3 sky_reflect_color : source_color = vec3(0.56, 0.78, 0.92);
uniform float uv_scale = 0.042;
uniform float time_speed = 0.025;
uniform float wave_scale = 1.0;

varying vec3 world_pos;
varying float crest_factor;

vec3 gerstner_wave(vec2 pos_xz, float t, vec2 dir, float steepness, float wavelength, float speed, inout vec3 tangent, inout vec3 binormal) {
	vec2 d = normalize(dir);
	float k = 6.2831853 / wavelength;
	float c = sqrt(9.8 / k) * speed;
	float f = k * (dot(d, pos_xz) - c * t);
	float a = (steepness / k) * 0.42 * wave_scale;
	float s = sin(f);
	float co = cos(f);

	tangent += vec3(-steepness * d.x * d.x * s * 0.42, steepness * d.x * co * 0.42, -steepness * d.x * d.y * s * 0.42);
	binormal += vec3(-steepness * d.x * d.y * s * 0.42, steepness * d.y * co * 0.42, -steepness * d.y * d.y * s * 0.42);
	return vec3(d.x * (a * co), a * s, d.y * (a * co));
}

void vertex() {
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float cam_dist = length(wp.xz - CAMERA_POSITION_WORLD.xz);
	float dist_atten = clamp(1.0 - smoothstep(460.0, 1250.0, cam_dist), 0.05, 1.0);

	vec3 tangent = vec3(1.0, 0.0, 0.0);
	vec3 binormal = vec3(0.0, 0.0, 1.0);
	vec3 offset = vec3(0.0);

	offset += gerstner_wave(wp.xz, TIME, vec2(0.84, 0.54), 0.10 * dist_atten, 72.0, 1.0, tangent, binormal);
	offset += gerstner_wave(wp.xz, TIME, vec2(-0.42, 0.91), 0.08 * dist_atten, 48.0, 1.2, tangent, binormal);
	offset += gerstner_wave(wp.xz, TIME, vec2(0.28, -0.96), 0.06 * dist_atten, 36.0, 1.4, tangent, binormal);
	offset += gerstner_wave(wp.xz, TIME, vec2(-0.92, -0.39), 0.04 * dist_atten, 28.0, 1.6, tangent, binormal);

	VERTEX += offset;
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	crest_factor = clamp(offset.y * 1.4 + 0.35, 0.0, 1.0);
	NORMAL = normalize(cross(binormal, tangent));
	TANGENT = normalize(tangent);
	BINORMAL = normalize(binormal);
}

void fragment() {
	vec2 uv1 = world_pos.xz * uv_scale + vec2(TIME * time_speed, TIME * time_speed * 0.65);
	vec2 uv2 = world_pos.xz * (uv_scale * 2.15) + vec2(-TIME * time_speed * 0.85, TIME * time_speed * 1.05);

	vec3 n1 = texture(water_normal_tex, uv1).rgb;
	vec3 n2 = texture(water_normal_tex, uv2).rgb;
	vec3 blended_n = normalize(vec3((n1.xy + n2.xy) - 1.0, 1.0));
	NORMAL_MAP = blended_n * 0.5 + 0.5;
	NORMAL_MAP_DEPTH = 0.68;

	float ndotv = clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0);
	float fresnel = pow(1.0 - ndotv, 3.2);

	// Exact Godot 4 Vulkan reverse-Z depth reconstruction for shoreline, pier & stilt foam rings
	float raw_depth = texture(depth_tex, SCREEN_UV).r;
	float shore_foam = 0.0;
	if (raw_depth > 0.0001) {
		vec4 upos = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, raw_depth, 1.0);
		vec3 pixel_view = upos.xyz / max(0.0001, upos.w);
		float water_depth = max(0.0, VERTEX.z - pixel_view.z);
		float depth_edge = 1.0 - smoothstep(0.0, 1.25, water_depth);
		float wave_ring = clamp(sin(water_depth * 14.0 - TIME * 3.0) * 0.5 + 0.5, 0.0, 1.0);
		shore_foam = depth_edge * (0.35 + 0.65 * wave_ring);
	}

	float tint_mix = clamp(0.35 + 0.35 * sin(world_pos.x * 0.012) * cos(world_pos.z * 0.014) + crest_factor * 0.25, 0.0, 1.0);
	vec3 water_col = mix(deep_color, shallow_color, tint_mix);
	vec3 base_col = mix(water_col, sky_reflect_color, fresnel * 0.68);

	ALBEDO = mix(base_col, vec3(0.88, 0.91, 0.89), clamp(shore_foam * 0.82, 0.0, 0.85));
	ROUGHNESS = mix(0.12, 0.05, fresnel) + shore_foam * 0.35;
	METALLIC = 0.06 * (1.0 - shore_foam);
	SPECULAR = 0.88;
}
