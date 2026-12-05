shader_type sky;

uniform vec3 sky_top_color : source_color = vec3(0.09, 0.36, 0.78);
uniform vec3 sky_horizon_color : source_color = vec3(0.86, 0.78, 0.66);
uniform vec3 ground_color : source_color = vec3(0.32, 0.29, 0.24);
uniform vec3 cloud_lit_color : source_color = vec3(1.0, 0.96, 0.88);
uniform vec3 cloud_shadow_color : source_color = vec3(0.56, 0.60, 0.68);
uniform float cloud_coverage = 0.56;
uniform float sun_energy = 1.0;

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float noise2d(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm(vec2 p) {
	float v = 0.0;
	float a = 0.54;
	mat2 rot = mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8));
	for (int i = 0; i < 4; i++) {
		v += a * noise2d(p);
		p = rot * p * 2.05;
		a *= 0.5;
	}
	return v;
}

void sky() {
	vec3 dir = normalize(EYEDIR);
	float h = clamp(dir.y, 0.0, 1.0);
	float horizon_curve = pow(1.0 - h, 2.4);

	vec3 sun_dir = normalize(LIGHT0_DIRECTION);
	float sun_dot = max(dot(dir, sun_dir), 0.0);

	// Rayleigh + West African Harmattan warm horizon scattering
	vec3 sky_col = mix(sky_top_color, sky_horizon_color, horizon_curve);
	float mie = pow(sun_dot, 10.0) * 0.42 + pow(sun_dot, 220.0) * 1.4;
	float sun_disc = smoothstep(0.9992, 0.99985, sun_dot) * 4.5;
	sky_col += LIGHT0_COLOR * (mie + sun_disc) * sun_energy;

	// High-altitude drifting cumulus clouds visible across daytime horizon & zenith
	if (dir.y > 0.01) {
		vec2 cloud_uv = (dir.xz / (dir.y + 0.14)) * 0.65 + vec2(TIME * 0.008, TIME * 0.004);
		float n = fbm(cloud_uv);
		float low_thresh = clamp(0.88 - cloud_coverage * 0.72, 0.25, 0.72);
		float c_mask = smoothstep(low_thresh, low_thresh + 0.22, n);
		float n_lit = fbm(cloud_uv + sun_dir.xz * 0.08);
		float light_w = clamp(0.45 + (n - n_lit) * 3.0 + sun_dot * 0.35, 0.0, 1.0);
		vec3 c_col = mix(cloud_shadow_color, cloud_lit_color, light_w);
		float fade = smoothstep(0.01, 0.09, dir.y);
		sky_col = mix(sky_col, c_col, c_mask * fade * 0.90);
	}

	// Night stars when sun sets below horizon
	float night_amt = clamp(-sun_dir.y * 5.0, 0.0, 1.0);
	if (night_amt > 0.02 && dir.y > 0.05) {
		vec2 suv = floor(dir.xz / max(0.08, dir.y) * 95.0);
		float s = step(0.992, hash21(suv));
		sky_col += vec3(0.85, 0.92, 1.0) * s * night_amt * smoothstep(0.05, 0.35, dir.y);
	}

	if (dir.y < 0.0) {
		float gt = clamp(-dir.y * 5.0, 0.0, 1.0);
		sky_col = mix(sky_horizon_color * 0.85, ground_color, gt);
	}

	COLOR = sky_col;
}
