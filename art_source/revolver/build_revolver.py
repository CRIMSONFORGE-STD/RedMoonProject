"""Monta o revolver (v2, estilo "Peacemaker") e exporta .blend + .glb.

Rodar na raiz do projeto:
  blender -b --factory-startup -P art_source/revolver/build_revolver.py

As medidas estao em pixels da foto de referencia (500 x 233), entao da para ajustar
uma peca olhando a coordenada direto na imagem. SCALE converte para metros.
Eixos no Blender: cano = +Y, cima = +Z  ->  no Godot: cano = -Z, cima = +Y.
A v1, feita sobre o desenho, esta no historico do Git (commit 80b7b45).
"""
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BLEND_OUT = os.path.join(HERE, "revolver.blend")
GLB_OUT = os.path.join(ROOT, "assets", "weapons", "revolver", "revolver.glb")

SCALE = 0.00065           # metros por pixel (arma com ~30 cm)
ORIGIN = (381.0, 101.0)   # ponto da foto que vira a origem (topo do cabo, igual a v1)
LANYARD_RING = True       # argola do concept original na base do cabo


def P(px, py, w=0.0):
    """Pixel da foto (x, y) + deslocamento lateral w -> metros."""
    return Vector((w * SCALE, -(px - ORIGIN[0]) * SCALE, -(py - ORIGIN[1]) * SCALE))


# ---------------------------------------------------------------- texturas
rng = np.random.default_rng(7)


def noise(size, cu, cv):
    """Ruido suave com cu x cv celulas, entre 0 e 1, que se repete sem emenda."""
    grid = rng.random((cv + 1, cu + 1))
    grid[-1], grid[:, -1] = grid[0], grid[:, 0]
    u, v = np.linspace(0, cu, size, endpoint=False), np.linspace(0, cv, size, endpoint=False)
    iu, iv = u.astype(int), v.astype(int)
    fu, fv = u - iu, (v - iv)[:, None]
    fu, fv = fu * fu * (3 - 2 * fu), fv * fv * (3 - 2 * fv)
    a = grid[iv][:, iu] * (1 - fu) + grid[iv][:, iu + 1] * fu
    b = grid[iv + 1][:, iu] * (1 - fu) + grid[iv + 1][:, iu + 1] * fu
    return a * (1 - fv) + b * fv


def ramp(t, stops):
    t = np.clip(t, 0, 1)
    xs = [s[0] for s in stops]
    return np.stack([np.interp(t, xs, [s[1][c] / 255 for s in stops]) for c in range(3)], -1)


def image(name, rgb):
    size = rgb.shape[0]
    img = bpy.data.images.new(name, size, size)
    img.pixels.foreach_set(np.concatenate([rgb, np.ones((size, size, 1))], -1).astype(np.float32).ravel())
    img.pack()
    return img


def wood_texture(size=512):
    """Nogueira avermelhada, com os veios ao longo do cabo (eixo V)."""
    t = .35 * noise(size, 34, 2) + .40 * noise(size, 90, 3) + .25 * noise(size, 12, 2)
    t = (t - .5) * 1.6 + .5
    pores = noise(size, 240, 10)
    rgb = ramp(t, [(0, (40, 17, 12)), (.45, (76, 33, 22)), (.75, (98, 45, 29)), (1, (118, 58, 38))])
    return image("MadeiraCor", rgb * (1 - .25 * np.clip((pores - .62) * 4, 0, 1))[..., None])


def case_texture(size=256):
    """Aco temperado: castanho-acinzentado com manchas bem discretas."""
    t = .45 * noise(size, 6, 6) + .30 * noise(size, 14, 14) + .25 * noise(size, 40, 40)
    t = (t - .5) * 1.5 + .5
    return image("ArmacaoCor", ramp(t, [(0, (84, 75, 78)), (.4, (100, 84, 82)), (.7, (114, 93, 87)),
                                        (1, (130, 107, 96))]))


# ---------------------------------------------------------------- utilidades
def material(name, color, metallic, roughness, img=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    if img:
        tex = m.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = img
        m.node_tree.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    m.diffuse_color = (*color, 1)
    return m


def spline(pts, k=3):
    """Curva suave (Catmull-Rom) passando por todos os pontos."""
    out = []
    for i in range(len(pts) - 1):
        p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, len(pts) - 1)]
        for s in range(k):
            t = s / k
            out.append(tuple(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                                   + (3 * b - a - 3 * c + d) * t ** 3) for a, b, c, d in zip(p0, p1, p2, p3)))
    return out + [tuple(pts[-1])]


def loft(name, rings, mat, closed=False, seg_mats=None):
    """Liga aneis de pontos com o mesmo numero de vertices."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    vs = [[bm.verts.new(p) for p in r] for r in rings]
    n, m = len(vs[0]), len(vs)
    for i in range(m if closed else m - 1):
        a, b = vs[i], vs[(i + 1) % m]
        for j in range(n):
            f = bm.faces.new((a[j], a[(j + 1) % n], b[(j + 1) % n], b[j]))
            if seg_mats:
                f.material_index = seg_mats[j]
            for loop, (du, dv) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
                loop[uv].uv = ((j + du) / n, (i + dv) / m)
    if not closed:
        bm.faces.new(vs[0])
        bm.faces.new(vs[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    for x in (mat if isinstance(mat, (list, tuple)) else [mat]):
        if x:
            me.materials.append(x)
    return ob


def inset(pts, d):
    """Encolhe um contorno fechado em d pixels."""
    n = len(pts)
    area = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    sgn = 1 if area > 0 else -1
    out = []
    for i in range(n):
        a, b, c = Vector(pts[i - 1]), Vector(pts[i]), Vector(pts[(i + 1) % n])
        e1, e2 = (b - a).normalized(), (c - b).normalized()
        n1, n2 = Vector((-e1.y, e1.x)) * sgn, Vector((-e2.y, e2.x)) * sgn
        m = (n1 + n2) / max(1 + n1.dot(n2), .45)
        out.append(tuple(b + m * d))
    return out


def plate(name, pts, half, mat, r=0.0, seg=2, off_w=0.0):
    """Contorno visto de lado, extrudado para os dois lados, com quina arredondada r."""
    layers = [(half, 0.0)]
    if r:
        layers = [(half - r + r * math.sin(a), r - r * math.cos(a))
                  for a in (math.pi / 2 * k / seg for k in range(seg + 1))]
    rows = [(-w, d) for w, d in reversed(layers)] + layers
    return loft(name, [[P(x, y, off_w + w) for x, y in (inset(pts, d) if d else pts)] for w, d in rows], mat)


def lathe(name, axis_y, profile, mat, seg=24, off_w=0.0):
    """Peca torneada ao longo do cano. profile = [(x, raio), ...]"""
    return loft(name, [[P(x, axis_y - max(r, .01) * math.sin(a), off_w + max(r, .01) * math.cos(a))
                        for a in (math.tau * k / seg for k in range(seg))] for x, r in profile], mat)


def sweep(name, path, thick, half, mat, closed=False):
    """Barra de quina arredondada seguindo um caminho visto de lado."""
    sec = [(1, .55), (.55, 1), (-.55, 1), (-1, .55), (-1, -.55), (-.55, -1), (.55, -1), (1, -.55)]
    n, rings = len(path), []
    for i, p in enumerate(path):
        a = path[i - 1] if i or closed else p
        b = path[(i + 1) % n] if i < n - 1 or closed else p
        t = (Vector(b[:2]) - Vector(a[:2])).normalized()
        rings.append([P(p[0] - t.y * thick * s, p[1] + t.x * thick * s, half * q) for s, q in sec])
    return loft(name, rings, mat, closed)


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


def shade(ob, angle=35):
    ob.data.polygons.foreach_set("use_smooth", [True] * len(ob.data.polygons))
    ob.data.set_sharp_from_angle(angle=math.radians(angle))
    m = ob.modifiers.new("normals", "WEIGHTED_NORMAL")
    m.keep_sharp = True
    bake(ob)


def box_uv(ob, skip, size=110):
    """Projeta a textura pelo lado para onde cada face aponta."""
    me = ob.data
    uv = me.uv_layers["UVMap"].data
    for f in me.polygons:
        if me.materials[f.material_index] == skip:
            continue
        ax = max(range(3), key=lambda i: abs(f.normal[i]))
        i, j = ((1, 2), (0, 1), (0, 1))[0 if ax == 0 else 1] if ax != 1 else (0, 2)
        for li in f.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv[li].uv = (co[i] / (size * SCALE), co[j] / (size * SCALE))


def set_pivot(ob, p):
    ob.data.transform(Matrix.Translation(-p))
    ob.location = p


# --------------------------------------------------------------------- cena
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.unit_settings.system = "METRIC"

BLUED = material("AcoOxidado", (0.030, 0.033, 0.045), 0.75, 0.30)
CASE = material("Armacao", (0.18, 0.13, 0.11), 0.65, 0.40, case_texture())
WOOD = material("Madeira", (0.13, 0.03, 0.013), 0.0, 0.42, wood_texture())
SHIELD = material("EscudoEscuro", (0.060, 0.045, 0.043), 0.75, 0.26)
BRIGHT = material("AcoClaro", (0.55, 0.55, 0.53), 0.8, 0.35)
SCREW = material("Parafuso", (0.07, 0.085, 0.13), 0.8, 0.25)
BRASS = material("Latao", (0.62, 0.40, 0.14), 0.9, 0.35)

BARREL_Y, BARREL_R = 33.5, 14
CYL_Y, CYL_R = 56.5, 34     # camaras a 23 px do eixo: a de cima alinha com o cano
HALF = 16.5                 # meia largura da armacao

body = []

# ---- Armacao: contorno, janela do tambor, canaleta da mira e vao do cao
frame = plate("Frame", [(220.5, 19.5), (223, 16.8), (229, 14.8), (237, 13.8), (247, 13.5), (324, 13.5), (331, 14.5),
                        (334.5, 17.5), (336.5, 24), (338.5, 33), (341, 43), (342, 55), (342.3, 65),
                        (344, 70), (348, 71), (355, 71.5), (358.5, 74), (360.3, 78), (360.3, 119.8), (340, 117.6), (300, 112.8),
                        (270, 109), (248, 104.5), (240, 101.5), (235, 97), (232.8, 90), (231.2, 81), (228.3, 74.5),
                        (224, 71), (220.5, 69)], HALF, CASE, r=5, seg=3)
cut(frame, plate("Window", [(247, 21.8), (321.5, 21.8), (321.5, 91.4), (247, 91.4)], 60, None))
cut(frame, plate("SightGroove", [(200, 0), (345, 0), (345, 16), (200, 16)], 2.4, None))
SLOT = [(329, 0), (375, 0), (375, 88), (345, 88), (334, 45)]
cut(frame, plate("HammerSlot", SLOT, 6.8, None))
body.append(frame)

# Escudo de recuo: a "bochecha" redonda atras do tambor
shield = lathe("RecoilShield", 55, [(321.8, 0), (321.8, 31), (322.8, 32), (328, 31.6), (334, 29.8), (340, 26.3),
                                    (345, 21.5), (349, 15.5), (351.8, 8.5), (353, 0)], SHIELD, 40)
cut(shield, plate("HammerSlot2", SLOT, 6.8, None))
body.append(shield)

# ---- Cano, massa de mira, tubo do extrator e eixo do tambor
body.append(lathe("Barrel", BARREL_Y, [(60, 0), (60, 7), (15, 7), (13.6, 8), (13.6, 10.5), (14.6, 12.6), (17, BARREL_R),
                                       (240, BARREL_R), (240, 0)], BLUED, 32))
body.append(plate("FrontSight", spline([(31.5, 21), (33.5, 15.5), (38, 11), (43, 8.6), (48, 7.6)])
                  + spline([(51.5, 8.4), (53.2, 11), (53.3, 21)], 2), 1.9, BRIGHT, r=.6, seg=1))
body.append(lathe("EjectorTube", 52, [(50.5, 0), (50.5, 3), (56, 6.8), (203, 6.8), (205, 5.6), (205, 0)], BLUED, 18, 5))
body.append(lathe("EjectorButton", 58.5, [(69, 0), (69, 5), (71, 7.6), (78, 7.6), (80.5, 5), (80.5, 0)], SCREW, 16, 6))
body.append(lathe("BasePin", 55.5, [(187, 0), (187, 3.4), (189, 5), (202, 5), (204, 3.2), (224, 3.2), (224, 0)],
                  SCREW, 14))

# ---- Guarda-mato e placa que o prende embaixo da armacao
bow = spline([(287.5, 112), (285.6, 121), (285.6, 132), (287.8, 142.5), (293, 151), (302, 157), (313, 159.4),
              (324, 158.8), (333, 154.8), (339.3, 148), (343.4, 140.5), (348.5, 133), (355, 127.5)], 3)
body.append(sweep("TriggerGuard", bow, 2.3, 6.5, BLUED))
body.append(plate("GuardPlate", [(275, 107), (359.5, 116), (359.5, 136.2), (353, 136.4), (349, 138.6), (346, 142.5),
                                 (341.5, 141), (341.3, 134), (338.5, 128), (333, 123.8), (324, 121), (302, 118.2),
                                 (294, 119.5), (290, 124), (284, 123), (282, 116)], 10, BLUED, r=1.6))

# ---- Parafusos da armacao
for x, y, r, deg in ((350, 93, 6.2, -35), (313, 101, 4.8, 65), (324, 106.5, 4.8, 95)):
    s = plate("Screw", [(x + r * math.cos(math.tau * k / 18), y + r * math.sin(math.tau * k / 18)) for k in range(18)],
              HALF + 1.8, SCREW, r=1.2)
    c, d = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    slot = [(x + a * c - b * d, y + a * d + b * c) for a, b in ((-9, -1), (9, -1), (9, 1), (-9, 1))]
    for side in (-1, 1):
        cut(s, plate("Slot", slot, 2, None, off_w=side * (HALF + 2.6)))
    body.append(s)

# ---- Cabo: tira de aco na frente e nas costas, madeira dos lados
#       (frente, costas, meia espessura), da armacao ate a base
GRIP = [((357, 136), (357, 91), 16.0), ((366, 136.5), (376, 90.3), 16.6), ((374, 138.8), (392, 91.6), 17.2),
        ((381, 143), (407, 97), 17.6), ((387, 149.3), (421, 106.3), 17.8), ((391.2, 157.5), (433, 119), 17.8),
        ((393.5, 167), (443, 134), 17.8), ((394, 178), (451.6, 150.5), 18.2), ((393.2, 189), (459.5, 167.3), 19),
        ((391.5, 201), (467, 184), 20.2), ((389.6, 212), (473.6, 199.8), 21.6), ((388.4, 218), (478.4, 212), 22.4),
        ((388.6, 221.8), (480.6, 219.8), 22.4), ((391, 224), (478.5, 224), 21.2)]
STRAP_H, STRAP_T, ARC = 10, 3.0, 9
rows = spline([(*a, *b, t) for a, b, t in GRIP], 2)
rings = []
for fx, fy, bx, by, t in rows:
    mid, axis = Vector(((fx + bx) / 2, (fy + by) / 2)), Vector((bx - fx, by - fy))
    d = axis.length / 2
    axis.normalize()
    side = [(d, STRAP_H - 1.4), (d - 1.2, STRAP_H), (d - STRAP_T, STRAP_H)]
    for k in range(ARC + 1):
        a = math.pi * k / ARC
        side.append(((d - STRAP_T) * math.cos(a), STRAP_H + .9 + (t - STRAP_H - .9) * math.sin(a) ** .75))
    side += [(-u, w) for u, w in reversed(side[:3])]
    loop = side + [(u, -w) for u, w in reversed(side)]
    rings.append([P(*(mid + axis * u), w) for u, w in loop])
n = len(rings[0]) // 2
half_mats = [1, 1] + [0] * (n - 5) + [1, 1]
body.append(loft("Grip", rings, [WOOD, BLUED], seg_mats=half_mats + [1] + half_mats + [1]))
body.append(plate("ButtStrap", [(392, 220), (477.5, 220), (477.5, 225), (392, 225)], STRAP_H, BLUED, r=.8, seg=1))
body.append(plate("BackstrapEars", spline([(358, 76.5), (363, 78.3), (367.5, 82.5), (370.8, 88), (373.5, 91.5),
                                           (381, 92)]) + [(381, 98), (358, 98)], 11, BLUED, r=1.5))

if LANYARD_RING:
    body.append(plate("LanyardNeck", [(429, 222), (439, 222), (437.5, 230), (430.5, 230)], 3, BRASS, r=1, seg=1))
    body.append(sweep("LanyardRing", [(434 + 9 * math.cos(math.tau * k / 24), 237.5 + 9 * math.sin(math.tau * k / 24))
                                      for k in range(24)], 1.9, 1.9, BRASS, closed=True))

# ---- Tambor: 6 camaras, 6 caneluras e os encaixes da trava
cyl = lathe("Cylinder", CYL_Y, [(248, 0), (248, 31), (249, 32.6), (251.5, CYL_R), (316.5, CYL_R), (317.2, 33),
                                (320.8, 33), (320.8, 0)], BLUED, 48)
for k in range(6):
    a = math.radians(90 + 60 * k)
    ca, sa = math.cos(a), math.sin(a)
    cut(cyl, lathe("Chamber", CYL_Y - 23 * sa, [(240, 0), (240, 7.6), (300, 7.6), (300, 0)], None, 16, 23 * ca))
    b = [(CYL_R - 1.5, -3.4), (CYL_R + 4, -3.4), (CYL_R + 4, 3.4), (CYL_R - 1.5, 3.4)]
    cut(cyl, loft("Notch", [[P(x, CYL_Y - (u * sa + v * ca), u * ca - v * sa) for u, v in b] for x in (294, 304)], None))
    a += math.radians(30)
    cut(cyl, lathe("Flute", CYL_Y - 38.2 * math.sin(a), [(240, 0), (240, 9), (281, 9), (286, 8.4), (290, 7), (292.5, 5),
                                                        (293.5, 0)], None, 20, 38.2 * math.cos(a)))
set_pivot(cyl, P(284.5, CYL_Y))

# ---- Cao e gatilho separados, com pivo no parafuso de cada um
spur = spline([(329.5, 14.2), (334, 15.4), (338.5, 19), (343.5, 23.2), (349.5, 26.3), (356.5, 27.3), (363.5, 25.8),
               (369.5, 21.6), (374.5, 17), (379.5, 14), (384, 13.6), (386.8, 16)], 2)
back = spline([(383, 18.6), (379, 22.4), (375, 28.2), (370.5, 34.4), (365, 39.6), (360, 43.2), (358.4, 50),
               (359, 60), (357.8, 70)], 2)
hammer = plate("Hammer", spur + back + [(356, 86), (346, 86), (335.5, 45), (330.5, 20)], 6, CASE, r=1.1)
for v in hammer.data.vertices:      # a crista abre para os lados, onde o polegar apoia
    x = ORIGIN[0] - v.co.y / SCALE
    t = min(max((x - 364) / 14, 0), 1)
    v.co.x *= 1 + .55 * t * t * (3 - 2 * t)
ridges = []
for x, y, deg in ((373.6, 17.9, -42), (376.2, 15.9, -36), (379, 14.3, -26), (381.8, 13.6, -8)):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    ridges.append(plate("Ridge", [(x + a * c - b * s, y + a * s + b * c) for a, b in ((-.6, 1), (.6, 1), (.35, -.7), (-.35, -.7))],
                        7.6, CASE))
trigger = plate("Trigger", spline([(327, 112), (330.4, 124), (331.7, 132), (331, 139), (328, 146.5), (325, 152), (325.6, 155.2)])
                + spline([(328.4, 155), (333, 148.8), (336, 141), (336.6, 132), (335.6, 124), (334, 112)]), 3.8, BLUED, r=1)


def join(parts, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    parts[0].name = name
    return parts[0]


# Junta o que nao se mexe em um objeto so
hammer = join([hammer] + ridges, "Hammer")
frame = join(body, "Body")
parts = (frame, cyl, hammer, trigger)
for o in parts:
    box_uv(o, WOOD)
set_pivot(hammer, P(350, 93))
set_pivot(trigger, P(324, 106.5))

root = bpy.data.objects.new("Revolver", None)
muzzle = bpy.data.objects.new("MuzzlePoint", None)
muzzle.location = P(12, BARREL_Y)
for e in (root, muzzle):
    e.empty_display_size = 0.02
    bpy.context.collection.objects.link(e)
for o in (*parts, muzzle):
    o.parent = root
for o in parts:
    shade(o)
bpy.data.orphans_purge(do_recursive=True)

tris = 0
for o in parts:
    o.data.name = o.name
    o.data.calc_loop_triangles()
    print("PART", o.name, len(o.data.loop_triangles), [round(v, 4) for v in o.dimensions],
          [m.name for m in o.data.materials])
    tris += len(o.data.loop_triangles)
print("TOTAL_TRIS", tris)

os.makedirs(os.path.dirname(GLB_OUT), exist_ok=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
bpy.ops.export_scene.gltf(filepath=GLB_OUT, export_format="GLB", export_yup=True, export_apply=True)
print("EXPORTED", GLB_OUT)
