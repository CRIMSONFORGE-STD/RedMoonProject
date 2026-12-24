"""Monta o revolver a partir do concept art e exporta .blend + .glb.

Rodar na raiz do projeto:
  blender -b --factory-startup -P art_source/revolver/build_revolver.py

As medidas estao em pixels do desenho (revolver_concept.png, no Drive do estudio), entao da para
ajustar uma peca olhando a coordenada direto na imagem. SCALE converte para metros.
Eixos no Blender: cano = +Y, cima = +Z  ->  no Godot: cano = -Z, cima = +Y.
"""
import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BLEND_OUT = os.path.join(HERE, "revolver.blend")
GLB_OUT = os.path.join(ROOT, "assets", "weapons", "revolver", "revolver.glb")

SCALE = 0.0003            # metros por pixel (arma com ~31 cm)
ORIGIN = (925.0, 330.0)   # ponto do desenho que vira a origem (topo do cabo)

# O desenho esta ~1.6 grau inclinado; este eixo segue a linha de cima do cano.
_P0 = (600.0, 150.0)
_len = math.hypot(720, 20)
_U = (720 / _len, -20 / _len)
_V = (20 / _len, 720 / _len)


def deskew(px, py):
    dx, dy = px - _P0[0], py - _P0[1]
    return 600 + dx * _U[0] + dy * _U[1], dx * _V[0] + dy * _V[1]


_OX, _OY = deskew(*ORIGIN)


def D(x, y, w=0.0):
    """Coordenada ja alinhada ao cano (y = 0 e o topo da armacao)."""
    return Vector((w * SCALE, -(x - _OX) * SCALE, -(y - _OY) * SCALE))


def P(px, py, w=0.0):
    """Coordenada direto do desenho."""
    return D(*deskew(px, py), w)


# ---------------------------------------------------------------- utilidades
def material(name, color, metallic, roughness):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    m.diffuse_color = (*color, 1)
    return m


def finish(name, bm, mat):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    if mat:
        me.materials.append(mat)
    return ob


def loft(name, rings, mat, closed=False):
    """Liga aneis de pontos com o mesmo numero de vertices."""
    bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(vs[0])
    for i in range(len(vs) if closed else len(vs) - 1):
        a, b = vs[i], vs[(i + 1) % len(vs)]
        for j in range(n):
            bm.faces.new((a[j], a[(j + 1) % n], b[(j + 1) % n], b[j]))
    if not closed:
        bm.faces.new(vs[0])
        bm.faces.new(vs[-1])
    return finish(name, bm, mat)


def plate(name, pts, half, mat, to3d=P):
    """Contorno 2D extrudado para os dois lados."""
    return loft(name, [[to3d(x, y, -half) for x, y in pts],
                       [to3d(x, y, half) for x, y in pts]], mat)


def lathe(name, axis_y, profile, mat, seg=24, off_w=0.0):
    """Peca torneada ao longo do cano. profile = [(x, raio), ...]"""
    rings = []
    for x, r in profile:
        r = max(r, 0.01)
        rings.append([D(x, axis_y - r * math.sin(a), off_w + r * math.cos(a))
                      for a in (math.tau * k / seg for k in range(seg))])
    return loft(name, rings, mat)


def ring(name, cx, cy, rx, ry, thick, half, mat, seg=32):
    """Aro visto de lado (guarda-mato, argola)."""
    sec = [(1, .6), (.6, 1), (-.6, 1), (-1, .6), (-1, -.6), (-.6, -1), (.6, -1), (1, -.6)]
    rings = []
    for k in range(seg):
        a = math.tau * k / seg
        rings.append([P(cx + (rx + thick * s) * math.cos(a),
                        cy + (ry + thick * s) * math.sin(a), half * t) for s, t in sec])
    return loft(name, rings, mat, closed=True)


def bake(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    ob.data = me


def cut(ob, cutter):
    m = ob.modifiers.new("cut", "BOOLEAN")
    m.operation, m.solver, m.object = "DIFFERENCE", "EXACT", cutter
    mats = list(ob.data.materials)
    bake(ob)
    ob.data.materials.clear()      # o corte pode deixar um slot vazio
    for mat in mats:
        ob.data.materials.append(mat)
    ob.data.polygons.foreach_set("material_index", [0] * len(ob.data.polygons))
    bpy.data.objects.remove(cutter)


def bevel(ob, px, seg=2, angle=40):
    m = ob.modifiers.new("bevel", "BEVEL")
    m.width, m.segments = px * SCALE, seg
    m.limit_method, m.angle_limit = "ANGLE", math.radians(angle)
    bake(ob)


def shade(ob, angle=35):
    ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))
    ob.data.set_sharp_from_angle(angle=math.radians(angle))
    m = ob.modifiers.new("normals", "WEIGHTED_NORMAL")
    m.keep_sharp = True
    bake(ob)


def set_pivot(ob, p):
    ob.data.transform(Matrix.Translation(-p))
    ob.location = p


# --------------------------------------------------------------------- cena
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.unit_settings.system = "METRIC"

STEEL = material("Aco", (0.20, 0.21, 0.23), 0.9, 0.38)
DARK = material("AcoEscuro", (0.045, 0.045, 0.055), 0.85, 0.45)
WOOD = material("Madeira", (0.085, 0.030, 0.013), 0.0, 0.6)
BRASS = material("Latao", (0.62, 0.40, 0.14), 0.95, 0.35)

BARREL_Y, BARREL_R = 41, 40
CYL_Y, CYL_R = 85.5, 63
HALF = 43                 # meia largura da armacao

body = []

# Armacao, com a janela do tambor
frame = plate("Frame", [(512, 152), (855, 143), (912, 228), (828, 318), (800, 309), (770, 306),
                        (735, 314), (705, 332), (685, 350), (510, 364)], HALF, STEEL)
window = plate("Window", [(555, 24), (558, 21), (772, 21), (788, 27), (798, 43), (798, 128),
                          (788, 144), (772, 150.5), (558, 150.5), (555, 147)], 200, None, D)
bevel(frame, 8)   # antes da janela: os cantos curtos dela travariam o chanfro
cut(frame, window)
body.append(frame)

# Cano com furo, vareta embaixo e botao da vareta
body.append(lathe("Barrel", BARREL_Y, [(210, 0), (210, 17), (131, 17), (127, 21), (127, 35), (132, BARREL_R),
                                       (550, BARREL_R), (550, 0)], STEEL, 28))
body.append(lathe("RodHousing", 97, [(277, 0), (277, 19), (281, 23), (520, 23), (520, 0)], STEEL, 16))
body.append(lathe("RodTip", 90, [(246, 0), (246, 10), (249, 13), (282, 13), (282, 0)], DARK, 12))

# Miras alinhadas: topo da massa e da alca na mesma altura
base = plate("FrontSightBase", [(155, 168), (160, 154), (215, 152), (220, 166)], 11, DARK)
blade = plate("FrontSight", [(178, 158), (182, 140), (198, 139), (203, 158)], 4, DARK)
rear = plate("RearSight", [(783, 150), (783, 127), (838, 122), (855, 108), (851, 150)], 17, DARK)
bevel(rear, 2, 1)
cut(rear, plate("Notch", [(760, -60), (880, -60), (880, -10), (760, -10)], 6, None, D))
body += [base, blade, rear]

# Guarda-mato e trava lateral
body.append(ring("TriggerGuard", 775, 358, 81, 50, 5, 13, STEEL))
latch = plate("Latch", [(806, 215), (809, 205), (825, 203), (838, 196), (856, 197), (862, 210), (860, 228),
                        (848, 236), (835, 232), (822, 235), (810, 231)], HALF + 5, BRASS)
bevel(latch, 2, 1)
pin = plate("LatchPin", [(820 + 4.5 * math.cos(math.tau * k / 8), 219 + 4.5 * math.sin(math.tau * k / 8))
                         for k in range(8)], HALF + 7, DARK)
body += [latch, pin]

# Cabo: (frente, costas, meia espessura) de cima para baixo
GRIP = [((818, 308), (901, 218), 36), ((830, 319), (912, 229), 39), ((845, 338), (955, 248), 40),
        ((862, 364), (1005, 282), 41), ((885, 408), (1060, 335), 41), ((912, 455), (1105, 395), 42),
        ((935, 494), (1135, 448), 43), ((948, 524), (1151, 490), 44), ((960, 548), (1157, 522), 43),
        ((976, 567), (1151, 548), 40), ((998, 583), (1134, 568), 33), ((1030, 594), (1110, 585), 23),
        ((1060, 598), (1085, 596), 9)]


def smooth(rows):
    """Um ponto extra (Catmull-Rom) entre cada par, para arredondar o contorno."""
    out = []
    for i, b in enumerate(rows):
        out.append(b)
        if i + 1 < len(rows):
            a, c, d = rows[max(i - 1, 0)], rows[i + 1], rows[min(i + 2, len(rows) - 1)]
            out.append(tuple((9 * (q + s) - p - u) / 16 for p, q, s, u in zip(a, b, c, d)))
    return out


rings = []
for fx, fy, bx, by, t in smooth([(*a, *b, t) for a, b, t in GRIP]):
    r = []
    for k in range(20):
        a = math.tau * k / 20
        c, s = math.cos(a), math.sin(a)
        c = math.copysign(abs(c) ** 0.7, c)
        s = math.copysign(abs(s) ** 0.7, s)
        r.append(P((fx + bx) / 2 + (bx - fx) / 2 * c, (fy + by) / 2 + (by - fy) / 2 * c, t * s))
    rings.append(r)
body.append(loft("Grip", rings, WOOD))

# Argola na base do cabo
body.append(ring("LanyardRing", 1113, 638, 27, 27, 15, 9, BRASS, 24))
neck = plate("LanyardNeck", [(1074, 588), (1106, 578), (1116, 604), (1084, 614)], 12, BRASS)
bevel(neck, 3, 1)
body.append(neck)

# Tambor: 6 camaras e 6 caneluras na parte da frente (faixa escura do desenho)
cyl = lathe("Cylinder", CYL_Y, [(558, 0), (558, 58), (563, CYL_R), (632, CYL_R), (635, 60), (643, 60),
                                (646, CYL_R), (788, CYL_R), (795, 57), (795, 0)], STEEL, 36)
for k in range(6):
    a = math.radians(90 + 60 * k)
    cut(cyl, lathe("c", CYL_Y - 40 * math.sin(a), [(540, 0), (540, 14), (640, 14), (640, 0)],
                   None, 12, 40 * math.cos(a)))
    a += math.radians(30)
    cut(cyl, lathe("f", CYL_Y - 74 * math.sin(a), [(540, 0), (540, 20), (600, 20), (612, 17), (621, 10), (625, 0)],
                   None, 16, 74 * math.cos(a)))
cyl.data.materials.append(DARK)
limit = D(640, 0).y
for f in cyl.data.polygons:
    f.material_index = 1 if f.center.y > limit else 0
set_pivot(cyl, D(676, CYL_Y))

# Cao e gatilho separados, com pivo no eixo de rotacao
hammer = plate("Hammer", [(850, 160), (862, 149), (886, 149), (937, 122), (931, 150), (916, 188), (914, 226),
                          (896, 236), (872, 215)], 11, DARK)
bevel(hammer, 3, 1)
set_pivot(hammer, P(893, 215))
trigger = plate("Trigger", [(733, 308), (752, 326), (766, 350), (770, 386), (777, 386), (790, 366), (828, 312)], 7, DARK)
bevel(trigger, 2, 1)
set_pivot(trigger, P(790, 312))

# Junta o que nao se mexe em um objeto so
bpy.ops.object.select_all(action="DESELECT")
for o in body:
    o.select_set(True)
bpy.context.view_layer.objects.active = frame
bpy.ops.object.join()
frame.name = frame.data.name = "Body"

root = bpy.data.objects.new("Revolver", None)
muzzle = bpy.data.objects.new("MuzzlePoint", None)
muzzle.location = D(122, BARREL_Y)
for e in (root, muzzle):
    e.empty_display_size = 0.02
    bpy.context.collection.objects.link(e)
for o in (frame, cyl, hammer, trigger, muzzle):
    o.parent = root
for o in (frame, cyl, hammer, trigger):
    shade(o)
bpy.data.orphans_purge(do_recursive=True)
for o in (frame, cyl, hammer, trigger):
    o.data.name = o.name

tris = 0
for o in (frame, cyl, hammer, trigger):
    o.data.calc_loop_triangles()
    print("PART", o.name, len(o.data.loop_triangles), [round(v, 4) for v in o.dimensions])
    tris += len(o.data.loop_triangles)
print("TOTAL_TRIS", tris)

os.makedirs(os.path.dirname(GLB_OUT), exist_ok=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
bpy.ops.export_scene.gltf(filepath=GLB_OUT, export_format="GLB", export_yup=True, export_apply=True)
print("EXPORTED", GLB_OUT)
