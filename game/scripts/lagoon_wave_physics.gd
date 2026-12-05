extends RefCounted
class_name LagoonWavePhysics

const WATER_BASE_Y := -1.38

# 4 synchronized Gerstner swells tuned for calm brackish Lagos Lagoon (no Nyquist aliasing on mesh grid)
const WAVES := [
	{"dir": Vector2(0.84, 0.54), "steepness": 0.10, "wavelength": 72.0, "speed": 1.0},
	{"dir": Vector2(-0.42, 0.91), "steepness": 0.08, "wavelength": 48.0, "speed": 1.2},
	{"dir": Vector2(0.28, -0.96), "steepness": 0.06, "wavelength": 36.0, "speed": 1.4},
	{"dir": Vector2(-0.92, -0.39), "steepness": 0.04, "wavelength": 28.0, "speed": 1.6},
]


static func sample_wave(xz: Vector2, t: float) -> Dictionary:
	var disp := Vector3.ZERO
	var tangent := Vector3(1.0, 0.0, 0.0)
	var binormal := Vector3(0.0, 0.0, 1.0)

	for w in WAVES:
		var d: Vector2 = (w["dir"] as Vector2).normalized()
		var q: float = float(w["steepness"])
		var wl: float = float(w["wavelength"])
		var k := TAU / wl
		var amp := q / k * 0.42
		var c := sqrt(9.8 / k) * float(w["speed"])
		var phase := k * (d.dot(xz) - c * t)
		var s := sin(phase)
		var co := cos(phase)

		disp.x += q * amp * d.x * co
		disp.z += q * amp * d.y * co
		disp.y += amp * s

		tangent.x -= q * d.x * d.x * s * 0.42
		tangent.y += q * d.x * co * 0.42
		tangent.z -= q * d.x * d.y * s * 0.42

		binormal.x -= q * d.x * d.y * s * 0.42
		binormal.y += q * d.y * co * 0.42
		binormal.z -= q * d.y * d.y * s * 0.42

	var n := binormal.cross(tangent).normalized()
	if n.y < 0.0:
		n = -n
	return {
		"y": WATER_BASE_Y + disp.y,
		"disp": disp,
		"normal": n,
	}


static func sample_height(xz: Vector2, t: float) -> float:
	var res := sample_wave(xz, t)
	return float(res["y"])
