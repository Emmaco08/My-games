shader_type spatial;
render_mode cull_disabled, depth_draw_opaque;

uniform sampler2D water_normal_tex : hint_normal, filter_linear_mipmap, repeat_enable;
uniform vec3 deep_color : source_color = vec3(0.03, 0.21, 0.28);
uniform vec3 shallow_color : source_color = vec3(0.08, 0.38, 0.42);
uniform vec3 sky_reflect_color : source_color = vec3(0.56, 0.78, 0.94);
uniform float uv_scale = 0.025;
uniform float time_speed = 0.022;

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 uv1 = world_pos.xz * uv_scale + vec2(TIME * time_speed, TIME * time_speed * 0.65);
	vec2 uv2 = world_pos.xz * (uv_scale * 1.85) + vec2(-TIME * time_speed * 0.8, TIME * time_speed * 0.95);

	vec3 n1 = texture(water_normal_tex, uv1).rgb;
	vec3 n2 = texture(water_normal_tex, uv2).rgb;
	vec3 blended_n = normalize(vec3((n1.xy + n2.xy) - 1.0, 1.0));
	NORMAL_MAP = blended_n * 0.5 + 0.5;
	NORMAL_MAP_DEPTH = 0.65;

	float ndotv = clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0);
	float fresnel = pow(1.0 - ndotv, 3.2);

	vec3 base_col = mix(deep_color, shallow_color, clamp(0.35 + 0.35 * sin(world_pos.x * 0.015) * cos(world_pos.z * 0.015), 0.0, 1.0));
	ALBEDO = mix(base_col, sky_reflect_color, fresnel * 0.72);
	ROUGHNESS = mix(0.14, 0.04, fresnel);
	METALLIC = 0.12;
	SPECULAR = 0.88;
}
