"""Optional art bake: blender -b -P tools/render_deck.py [-- --draft] (Blender 5.x).

The control deck's knobs, seen from above (orthographic, tilted 12 degrees): the pedal's knob (a black knurled skirt, a
glossy cap) once per cap colour, and the module button in its milky ring. Written to tools/chassis/deck_knob_<cap>.png
and deck_button.png (RGBA, 300 x 300, the part centred, its soft shadow included). make_skin.py turns the white pointer
in 2D. The build never calls Blender. Same materials and numbers as render_pedal.py; all original.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
OUT = TOOLS / "chassis"
RES = 300
DECK_KNOB_R = 30 * G.UNIT          # the deck knob is drawn a little bigger than the pedal's (same shape)

src = (TOOLS / "render_pedal.py").read_text(encoding="utf-8")
defs = src[src.index("def material("):src.index("POWDER = srgb")]
defs2 = src[src.index("def finish("):src.index("H = G.PED_H")]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
exec(defs)          # material, srgb
exec(defs2)         # finish, box, cyl, lathe, dome, fluted

scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else 160
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x = scene.render.resolution_y = RES
scene.render.film_transparent = True
scene.render.image_settings.color_mode = "RGBA"
scene.world = bpy.data.worlds.new("Soft studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.42, 0.44, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
scene.view_settings.view_transform = "Standard"

bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
bpy.context.object.is_shadow_catcher = True


def area(name, loc, power, color, size, aim=(0, 0, 0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.size = size


area("Key", (-4.0, 3.0, 6), 380, (1.0, 0.97, 0.92), 4)
area("Fill", (1.5, -5, 4), 110, (1.0, 0.98, 0.95), 4)
area("Rim", (4, 2, 3), 80, (0.86, 0.92, 1.0), 3)

TILT = math.radians(12)
bpy.ops.object.camera_add(location=(0, -math.sin(TILT) * 20, math.cos(TILT) * 20))
cam = bpy.context.object
cam.rotation_euler = (Vector((0, 0, 0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "ORTHO"
scene.camera = cam
SCALE = DECK_KNOB_R * 2 * 1.45


def shot(name, objs):
    cam.data.ortho_scale = SCALE
    scene.render.filepath = str(OUT / name)
    bpy.ops.render.render(write_still=True)
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)


black = material("Black knurl", (0.018, 0.018, 0.020), 0.0, 0.36, 0.25)
SKIRT_H, CAP_UP = 0.36, 0.05
for cap, col in G.CAPS.items():
    capm = material("Cap " + cap, srgb(col), 0.0, 0.20, 0.8, 0.03)
    R = DECK_KNOB_R
    Rc = R * G.CAP_R / G.KNOB_R
    a = fluted("Knob skirt", 0, 0, 0.0, R, SKIRT_H, 44, 0.035, black)
    prof = [(0.0, Rc * 0.98, 0), (CAP_UP * 0.55, Rc, 0), (CAP_UP * 0.9, Rc * 0.97, 0)] + dome(Rc * 0.95, 0.018, CAP_UP * 0.9, 0, 8, 0.7)
    b = lathe("Knob cap", 0, 0, SKIRT_H - 0.01, prof, [capm])
    shot("deck_knob_%s.png" % cap, [a, b])
print("deck parts rendered")
