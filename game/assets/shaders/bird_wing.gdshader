shader_type spatial;
render_mode cull_disabled, vertex_lighting;

varying float is_tip;
varying vec4 inst_data;

void vertex() {
	inst_data = INSTANCE_CUSTOM;
	float span = abs(VERTEX.x);
	is_tip = step(0.32, span);
	if (span > 0.05) {
		float wing_arm = span - 0.05;
		float flap_phase = TIME * (7.5 + inst_data.y * 8.5) + inst_data.x * 6.28318;
		float flap_y = sin(flap_phase) * inst_data.y * wing_arm * 0.72;
		// Fold wings snugly beside torso when perched (inst_data.y < 0.08)
		float fold_x = mix(0.28, 1.0, clamp(inst_data.y * 4.0, 0.0, 1.0));
		VERTEX.x *= fold_x;
		VERTEX.y += flap_y;
	}
}

void fragment() {
	// Crisp white Lagos cattle egret plumage with subtle dark primary tips & warm yellow beak cue
	vec3 feather = mix(vec3(0.96, 0.96, 0.94), vec3(0.18, 0.20, 0.24), is_tip * 0.65);
	ALBEDO = feather;
	ROUGHNESS = 0.72;
}
