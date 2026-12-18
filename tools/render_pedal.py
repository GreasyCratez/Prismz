"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --face=face_second.png --out=pedal_second.png]
[-- --desk] [-- --dry]  (Blender 5.x), after python tools/face_paint.py and python tools/desk_wood.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png and pedal_second.png (the plate,
1280 x 628, RGBA on a transparent film with the pedal's own shadow; make_skin.py lays it over the desk), desk.png (--desk:
the butcher-block desk alone under the same lights, the background of every page) and anchors.json (where every live
part sits on the screen). All geometry, materials and lighting are original.
Positions are in inches (face_geom.py). Same route as Isotopez / Rexz / Junkz 0.2.0 (handbook pedal-3d-process.md).

The pedal stands on the desk with room round it (0.1.1): about 22 px of wood on its left, 31 px above and below, and
the deck beside it. --dry prints where the box lands on the screen and renders nothing (for framing).

The box: a portrait die-cast box in warm off-white satin powder coat, the print (face.png) on the top, the black band
glossy. Eight knobs: a black knurled skirt with a glossy coloured cap (the white pointer is a live film strip in the
skin). Four round grey module buttons, each in a milky light ring (unlit here: the skin lights the ring in the effect's
colour). Four frosted LED bar windows, two lamp domes, two chrome hex-nut footswitches, jacks in the side walls.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
DESK = "--desk" in ARGS          # the desk alone (desk.png)
DRY = "--dry" in ARGS            # print the framing, render nothing
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628


def arg(name, default):
    return float(next((a.split("=")[1] for a in ARGS if a.startswith("--%s=" % name)), default))


def sarg(name, default):
    return next((a.split("=", 1)[1] for a in ARGS if a.startswith("--%s=" % name)), default)


FACE = sarg("face", "face.png")
OUTNAME = sarg("out", "desk.png" if DESK else ("pedal_draft.png" if DRAFT else "pedal.png"))
TILT = math.radians(arg("tilt", 11.0))
DIST = arg("dist", 27.4)
LENS = arg("lens", 70.0)
SHX = arg("shx", 0.0114)
CAMX = arg("camx", 3.75)
SHY = arg("shy", 0.0)
KEY = arg("key", 1.0)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else 220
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
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Soft studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.42, 0.44, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def material(name, color, metal=0.0, rough=0.4, coat=0.0, sss=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.06
    if sss:
        p.inputs["Subsurface Weight"].default_value = sss
        p.inputs["Subsurface Radius"].default_value = (0.08, 0.07, 0.06)
    return m


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


POWDER = srgb((226, 222, 212))     # the powder coat: the print's ground, exactly
chrome = material("Chrome", (0.86, 0.85, 0.82), 1.0, 0.09)
nickel = material("Satin nickel", (0.62, 0.61, 0.58), 1.0, 0.30)
black = material("Black knurl", (0.018, 0.018, 0.020), 0.0, 0.36, 0.25)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
satin = material("Satin cap", (0.80, 0.79, 0.76), 1.0, 0.24)
well = material("Button well", srgb((40, 39, 38)), 0.0, 0.5)
button_grey = material("Grey button", srgb((150, 152, 156)), 0.0, 0.32, 0.5, 0.05)
ring_milk = material("Light ring", srgb((214, 214, 208)), 0.0, 0.30, 0.6, 0.35)
frost = material("Frosted window", srgb((206, 210, 210)), 0.0, 0.55, 0.3, 0.4)
lamp_glass = material("Lamp dome", srgb((190, 186, 176)), 0.0, 0.12, 0.9, 0.2)
CAPMAT = {k: material("Cap " + k, srgb(v), 0.0, 0.20, 0.8, 0.03) for k, v in G.CAPS.items()}

# the powder coat: the painted face on the top, plain powder on the walls; the band glossy
powder = material("Powder coat", POWDER, 0.0, 0.48, 0.18)
nt = powder.node_tree
bsdf = nt.nodes["Principled BSDF"]
tc = nt.nodes.new("ShaderNodeTexCoord")
mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Location"].default_value = (0.5, 0.5, 0)
mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(str(OUT / FACE))
tex.extension = "EXTEND"
tex.interpolation = "Cubic"
gl = nt.nodes.new("ShaderNodeTexImage")
gl.image = bpy.data.images.load(str(OUT / "face_gloss.png"))
gl.image.colorspace_settings.name = "Non-Color"
gl.extension = "EXTEND"
geo = nt.nodes.new("ShaderNodeNewGeometry")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
rng_ = nt.nodes.new("ShaderNodeMapRange")
rng_.inputs["From Min"].default_value = 0.55
rng_.inputs["From Max"].default_value = 0.90
mixn = nt.nodes.new("ShaderNodeMix")
mixn.data_type = "RGBA"
mixn.inputs["A"].default_value = (*POWDER, 1)
nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
nt.links.new(mp.outputs["Vector"], gl.inputs["Vector"])
nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
nt.links.new(sep.outputs["Z"], rng_.inputs["Value"])
nt.links.new(rng_.outputs["Result"], mixn.inputs["Factor"])
nt.links.new(tex.outputs["Color"], mixn.inputs["B"])
nt.links.new(mixn.outputs["Result"], bsdf.inputs["Base Color"])
gmul = nt.nodes.new("ShaderNodeMath")          # gloss only on the top face
gmul.operation = "MULTIPLY"
nt.links.new(gl.outputs["Color"], gmul.inputs[0])
nt.links.new(rng_.outputs["Result"], gmul.inputs[1])
rough = nt.nodes.new("ShaderNodeMapRange")     # satin 0.48 -> gloss 0.14 on the band
rough.inputs["To Min"].default_value = 0.48
rough.inputs["To Max"].default_value = 0.14
nt.links.new(gmul.outputs["Value"], rough.inputs["Value"])
nt.links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
coat = nt.nodes.new("ShaderNodeMapRange")
coat.inputs["To Min"].default_value = 0.18
coat.inputs["To Max"].default_value = 0.9
nt.links.new(gmul.outputs["Value"], coat.inputs["Value"])
nt.links.new(coat.outputs["Result"], bsdf.inputs["Coat Weight"])


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def lathe(name, x, y, z0, profile, mats, seg=160, close_bottom=True):
    """A turned part from a profile [(z, r, material index)], closed with a point on the axis at the top."""
    bm = bmesh.new()
    loops = []
    for z, r, _ in profile:
        loops.append([bm.verts.new((r * math.cos(i * math.tau / seg), r * math.sin(i * math.tau / seg), z)) for i in range(seg)])
    for k, (la, lb) in enumerate(zip(loops, loops[1:])):
        for i in range(seg):
            j = (i + 1) % seg
            f = bm.faces.new((la[i], la[j], lb[j], lb[i]))
            f.material_index = profile[k + 1][2]
    top = bm.verts.new((0, 0, profile[-1][0] + 0.001))
    for i in range(seg):
        f = bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], top))
        f.material_index = profile[-1][2]
    if close_bottom:
        bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    for m in mats:
        me.materials.append(m)
    return o


def dome(R, h, z0=0.0, mat=0, n=10, flat=0.0):
    """A domed top as profile points: from radius R at z0 up to the centre at z0 + h."""
    pts = []
    for i in range(1, n + 1):
        t = i / n
        a = t * math.pi / 2
        pts.append((z0 + h * math.sin(a) ** (1.0 - flat * 0.5), R * math.cos(a), mat))
    return pts


def fluted(name, x, y, z0, r, h, flutes, depth, mat, bevel=0.010):
    """A knurled skirt: a prism whose rim waves in and out `flutes` times."""
    bm = bmesh.new()
    seg = flutes * 4
    ring0, ring1 = [], []
    for i in range(seg):
        a = i * math.tau / seg
        rr = r * (1.0 - depth * (0.5 + 0.5 * math.cos(flutes * a)))
        ring0.append(bm.verts.new((rr * 1.015 * math.cos(a), rr * 1.015 * math.sin(a), 0)))
        ring1.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), h)))
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
    bm.faces.new(list(reversed(ring0)))
    bm.faces.new(ring1)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = len(f.vertices) == 4
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    return finish(o, name, mat, bevel, 3)


# the desk: an oiled butcher-block top (tools/desk_wood.py draws the colour and the relief, 192 px per inch).
# Under the pedal it is the shadow catcher, so the plate carries the pedal's real shadow and the wood's warm bounce;
# with --desk it is rendered by itself, as the page background.
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, 3.9
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
wcol = wn.nodes.new("ShaderNodeTexImage")
wcol.image = bpy.data.images.load(str(OUT / "desk_albedo.png"))
wcol.interpolation = "Cubic"
whgt = wn.nodes.new("ShaderNodeTexImage")
whgt.image = bpy.data.images.load(str(OUT / "desk_height.png"))
whgt.image.colorspace_settings.name = "Non-Color"
wbump = wn.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.22
wbump.inputs["Distance"].default_value = 0.012
wrough = wn.nodes.new("ShaderNodeMapRange")       # pores and seams stay matt, the sanded wood takes the oil
wrough.inputs["To Min"].default_value = 0.68
wrough.inputs["To Max"].default_value = 0.50
wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.34

H = G.PED_H
bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK
box("Die-cast box", (0, 0, H / 2), (G.PED_W, G.PED_L, H), powder, 0.16, 14)
box("Base plate", (0, 0, 0.012), (G.PED_W - 0.04, G.PED_L - 0.04, 0.05), rubber, 0.01)

anchors = {}
SKIRT_H, CAP_UP = 0.36, 0.05


# ---- eight knobs: a black knurled skirt, a glossy coloured cap set in its top ----
for name, (u, v, cap, _, _) in G.KNOBS.items():
    x, y = G.model_xy(u, v)
    R = G.KNOB_R * G.UNIT
    Rc = G.CAP_R * G.UNIT
    cyl("Pot nut", (x, y, H + 0.012), R * 0.75, 0.024, nickel, bevel=0.004, n=6)
    fluted("Knob skirt " + name, x, y, H + 0.024, R, SKIRT_H, 44, 0.035, black)
    zs = H + 0.024 + SKIRT_H
    prof = [(0.0, Rc * 0.98, 0), (CAP_UP * 0.55, Rc, 0), (CAP_UP * 0.9, Rc * 0.97, 0)] + dome(Rc * 0.95, 0.018, CAP_UP * 0.9, 0, 8, 0.7)
    lathe("Knob cap " + name, x, y, zs - 0.01, prof, [CAPMAT[cap]])
    ztop = zs - 0.01 + CAP_UP * 0.9 + 0.012
    anchors[name] = dict(c=(x, y, ztop), ex=(x + Rc, y, ztop), ey=(x, y + Rc, ztop), ez=(x, y, ztop - Rc),
                         skirt_top=zs - ztop, skirt_bot=H + 0.03 - ztop, skirt_r=R / Rc)

# ---- module buttons: a dark well, a milky light ring, a grey domed button ----
RINGS = {}
for i, u in enumerate(G.COLX):
    x, y = G.model_xy(u, G.BTN_Y)
    rr = G.RING_R * G.UNIT
    rb = G.BTN_R * G.UNIT
    lathe("Light ring %d" % i, x, y, H, [(0.0, rr, 0), (0.026, rr, 0), (0.034, rr * 0.96, 0), (0.034, rb * 1.04, 0)], [ring_milk], 96)
    prof = [(0.0, rb, 0), (0.05, rb, 0)] + dome(rb, 0.05, 0.05, 0, 10, 0.4)
    lathe("Module button %d" % i, x, y, H, prof, [button_grey], 96)
    RINGS[i] = (x, y, rr, rb, H + 0.034)

# ---- lamps: small domes in the printed circles; the skin lights them ----
LAMPS = {}
for name, (u, v) in G.LAMPS.items():
    x, y = G.model_xy(u, v)
    rr = G.LAMP_R * G.UNIT
    lathe("Lamp " + name, x, y, H, [(0.0, rr, 0), (0.012, rr, 0)] + dome(rr, rr * 0.7, 0.012, 0, 8), [lamp_glass], 64)
    LAMPS[name] = (x, y, rr, H + 0.012 + rr * 0.35)

# ---- the LED bars: frosted windows a little proud of the face ----
BAR_Z = H + 0.03
for i, (bu, bv) in enumerate(G.BARS):
    x0, y0 = G.model_xy(bu, bv)
    x1, y1 = G.model_xy(bu + G.BAR_W, G.BAR_Y1)
    box("LED bar %d" % i, ((x0 + x1) / 2, (y0 + y1) / 2, H + 0.015), (x1 - x0, y0 - y1, 0.03), frost, 0.008, 3)

# ---- footswitches: washer, hex nut, threaded bushing, a satin plunger ----
FSX = {}
for name, (u, v) in G.FS.items():
    fx, fy = G.model_xy(u, v)
    FSX[name] = (fx, fy)
    cyl("Switch washer", (fx, fy, H + 0.010), 0.34, 0.020, nickel, bevel=0.004)
    o = cyl("Switch nut", (fx, fy, H + 0.058), 0.335, 0.076, chrome, bevel=0.013, n=6)
    o.rotation_euler = (0, 0, math.radians(21 + G.FS_ROT[name]))
    cyl("Switch bushing", (fx, fy, H + 0.14), 0.19, 0.11, chrome, bevel=0.012)
    cyl("Switch plunger", (fx, fy, H + 0.27), 0.15, 0.20, satin, bevel=0.040)

# ---- jacks in the side walls: input on the right, output on the left (black nuts), DC at the back ----
for side, ys in ((1, (0.9, -0.2)), (-1, (0.9, -0.2))):
    for jy in ys:
        jx = side * G.PED_W / 2
        rot = (0, side * math.pi / 2, 0)
        cyl("Jack washer", (jx + side * 0.008, jy, 0.82), 0.25, 0.016, rubber, rot, bevel=0.004)
        cyl("Jack nut", (jx + side * 0.045, jy, 0.82), 0.23, 0.060, rubber, rot, bevel=0.012, n=6)
        cyl("Jack sleeve", (jx + side * 0.11, jy, 0.82), 0.15, 0.08, nickel, rot, bevel=0.012)
        cyl("Jack bore", (jx + side * 0.152, jy, 0.82), 0.10, 0.004, rubber, rot, bevel=0)


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-7.5, 4.0, 12), 1500 * KEY, (1.0, 0.97, 0.92), 9, 7)
area("Front fill", (1.5, -11, 7.0), 420 * KEY, (1.0, 0.98, 0.95), 10, 3)
area("Right edge", (9, 1, 5.5), 420 * KEY, (0.86, 0.92, 1.0), 4, 6)
area("Back strip", (0, 11, 7.0), 380 * KEY, (1.0, 0.92, 0.82), 10, 1.2)

# camera: in front of and above the pedal, the pedal framed on the left of the screen
target = Vector((CAMX, 0.0, H * 0.55))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = LENS
cam.data.shift_x = SHX
cam.data.shift_y = SHY
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


layout = {"knobs": {}}
for k, d in anchors.items():
    layout["knobs"][k] = {n: pixel(p) for n, p in d.items() if isinstance(p, tuple)}
    layout["knobs"][k].update(skirt_top=d["skirt_top"] / (G.CAP_R * G.UNIT), skirt_bot=d["skirt_bot"] / (G.CAP_R * G.UNIT),
                              skirt_r=d["skirt_r"])
layout["rings"] = {}
for i, (x, y, rr, rb, z) in RINGS.items():
    layout["rings"][str(i)] = dict(c=pixel((x, y, z)), ex=pixel((x + rr, y, z)), ey=pixel((x, y + rr, z)), inner=rb / rr,
                                   top=pixel((x, y + rb, H + 0.10)))
layout["lamps"] = {}
for name, (x, y, rr, z) in LAMPS.items():
    layout["lamps"][name] = dict(c=pixel((x, y, z)), ex=pixel((x + rr, y, z)), ey=pixel((x, y + rr, z)))
layout["footswitch"] = {}
for name, (fx, fy) in FSX.items():
    layout["footswitch"][name] = dict(c=pixel((fx, fy, H + 0.23)), top=pixel((fx, fy + 0.30, H + 0.37)), bottom=pixel((fx, fy - 0.31, H)),
                                      left=pixel((fx - 0.36, fy, H + 0.1)), right=pixel((fx + 0.36, fy, H + 0.1)))


def quad(u0, v0, w, h, z):
    return [pixel((*G.model_xy(u, v), z)) for u, v in ((u0, v0), (u0 + w, v0), (u0 + w, v0 + h), (u0, v0 + h))]


layout["bars"] = [quad(bu, bv, G.BAR_W, G.BAR_Y1 - bv, BAR_Z + 0.001) for bu, bv in G.BARS]     # tl tr br bl
# the effect lists and every label line, flat on the face (for touch areas and the second page's overlays)
layout["lists"] = [quad(cx + G.SQ_DX - 4, G.LIST_Y0 - G.LIST_DY / 2, 2 * G.CARD_HW - 10, 5 * G.LIST_DY, H) for cx in G.COLX]
layout["squares"] = [[pixel((*G.model_xy(cx + G.SQ_DX + G.SQ / 2, G.LIST_Y0 + j * G.LIST_DY), H)) for j in range(5)] for cx in G.COLX]
layout["sq_unit"] = [pixel((*G.model_xy(G.COLX[0] + G.SQ_DX, G.LIST_Y0), H)), pixel((*G.model_xy(G.COLX[0] + G.SQ_DX + G.SQ, G.LIST_Y0), H))]
layout["face_quad"] = quad(0, 0, G.FW, G.FH, H)
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
print("BOX", layout["box"])
if DRY:
    sys.exit(0)
if OUTNAME in ("pedal.png", "pedal_draft.png"):
    (OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
if DESK:
    for ob in scene.objects:
        if ob.type == "MESH" and ob is not catcher:
            ob.hide_render = True
scene.render.filepath = str(OUT / OUTNAME)
bpy.ops.render.render(write_still=True)
