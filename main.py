#!/usr/bin/env python3
"""One wordless picture: Santa's reindeer caught napping on the job.

Pure-stdlib flat illustration renderer. Writes a 1024x1024 PNG to
/output/entry.png (override with ENTRY_OUTPUT for local runs).
The gag, readable at thumbnail size: a huge reindeer flopped asleep
in the snow, head pillowed on a squashed present, harness half
buckled with the loose strap trailing, reins slack in the snow,
while Santa waits in the loaded sleigh, pocket watch in hand.
"""
import math
import os
import struct
import zlib

SS = 2            # supersampling factor, downsampled at the end
W = H = 1024      # final image size

# palette
INK = (38, 42, 74)
SKY_TOP = (16, 27, 68)
SKY_MID = (31, 55, 105)
SKY_LOW = (62, 102, 143)
MOON = (250, 238, 196)
MOON_GLOW = (88, 110, 150)
STAR = (255, 246, 205)
PINE = (18, 58, 66)
PINE_LIT = (27, 82, 82)
SNOW = (238, 244, 252)
SNOW_SHADE = (196, 216, 240)
SNOW_DEEP = (164, 193, 228)
DEER = (166, 106, 66)
DEER_DARK = (128, 76, 44)
DEER_LIGHT = (206, 150, 98)
CREAM = (244, 222, 190)
ANTLER = (96, 62, 42)
NOSE = (226, 52, 58)
NOSE_GLOW = (250, 150, 130)
RED = (198, 40, 48)
RED_DARK = (152, 28, 40)
GOLD = (246, 184, 64)
GOLD_DARK = (196, 132, 34)
GREEN = (34, 128, 84)
GREEN_DARK = (24, 96, 64)
SKIN = (250, 198, 164)
WHITE = (255, 252, 246)
BROWN = (92, 56, 36)
PINK = (244, 160, 150)


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w * SS, h * SS
        self.buf = bytearray(self.w * self.h * 3)

    def _row_span(self, y, x0, x1, color):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        self.buf[i:i + n * 3] = bytes(color) * n

    def polygon(self, pts, color):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = max(0, int(min(ys))), min(self.h - 1, int(max(ys)) + 1)
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._row_span(y, xs[i], xs[i + 1], color)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        if rot == 0.0:
            for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
                t = ((yy / SS) - cy) / ry
                if abs(t) >= 1:
                    continue
                dx = rx * math.sqrt(1 - t * t)
                self._row_span(yy, (cx - dx) * SS, (cx + dx) * SS, color)
        else:
            self.polygon(ellipse_pts(cx, cy, rx, ry, rot), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def rect(self, x, y, w, h, color):
        self.polygon([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], color)

    def line(self, pts, width, color, cap=True):
        r = width / 2
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]
            dx, dy = x2 - x1, y2 - y1
            length = math.hypot(dx, dy) or 1
            nx, ny = -dy / length * r, dx / length * r
            self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
            if cap:
                self.circle(x1, y1, r, color)
        if cap and pts:
            self.circle(pts[-1][0], pts[-1][1], r, color)

    def ring(self, cx, cy, rx, ry, width, color, rot=0.0, a0=0.0, a1=360.0):
        pts = []
        steps = max(12, int(abs(a1 - a0) / 6))
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            x, y = rx * math.cos(a), ry * math.sin(a)
            if rot:
                r = math.radians(rot)
                x, y = x * math.cos(r) - y * math.sin(r), x * math.sin(r) + y * math.cos(r)
            pts.append((cx + x, cy + y))
        self.line(pts, width, color)

    def gradient_sky(self):
        for yy in range(self.h):
            t = yy / self.h
            if t < 0.55:
                color = lerp(SKY_TOP, SKY_MID, t / 0.55)
            else:
                color = lerp(SKY_MID, SKY_LOW, (t - 0.55) / 0.45)
            self._row_span(yy, 0, self.w - 1, color)

    def downsample_png(self):
        out = bytearray()
        stride = self.w * 3
        for y in range(H):
            out.append(0)
            r0 = (2 * y) * stride
            r1 = r0 + stride
            for x in range(W):
                i = x * 2 * 3
                for c in range(3):
                    out.append((self.buf[r0 + i + c] + self.buf[r0 + i + 3 + c]
                                + self.buf[r1 + i + c] + self.buf[r1 + i + 3 + c] + 2) // 4)
        raw = bytes(out)

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data
                    + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def ellipse_pts(cx, cy, rx, ry, rot=0.0, n=64):
    r = math.radians(rot)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        x, y = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + x * math.cos(r) - y * math.sin(r),
                    cy + x * math.sin(r) + y * math.cos(r)))
    return pts


def bez(p0, p1, p2, p3, n=36):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def sparkle(cv, cx, cy, r, color=STAR):
    cv.polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
                (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
                (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
                (cx - r * 0.28, cy - r * 0.28)], color)


def pine(cv, cx, base, h, color=PINE):
    w = h * 0.34
    cv.rect(cx - h * 0.035, base - h * 0.12, h * 0.07, h * 0.12, BROWN)
    for i, (fy, fw) in enumerate([(0.0, 1.0), (0.34, 0.78), (0.62, 0.52)]):
        yb = base - h * 0.08 - h * fy
        yt = yb - h * 0.46
        cv.polygon([(cx - w * fw, yb), (cx + w * fw, yb), (cx, yt)],
                   PINE_LIT if i == 2 else color)
    cv.polygon([(cx - w * 0.09, base - h * 0.92), (cx + w * 0.09, base - h * 0.92),
                (cx, base - h * 1.02)], SNOW)


def draw():
    cv = Canvas(W, H)
    cv.gradient_sky()

    # moon + stars
    cv.circle(150, 138, 92, MOON_GLOW)
    cv.circle(150, 138, 68, MOON)
    cv.circle(126, 118, 13, (238, 222, 172))
    cv.circle(172, 162, 10, (238, 222, 172))
    cv.circle(158, 104, 8, (238, 222, 172))
    stars = [(300, 90, 10), (430, 150, 8), (560, 80, 11), (690, 140, 8),
             (820, 80, 10), (940, 170, 8), (360, 240, 7), (640, 250, 7),
             (90, 320, 8), (980, 300, 7), (520, 200, 6), (760, 220, 6)]
    for x, y, r in stars:
        sparkle(cv, x, y, r)
    for x, y in [(250, 180), (480, 60), (610, 170), (880, 120), (70, 220),
                 (420, 300), (720, 320), (950, 60)]:
        cv.circle(x, y, 4, STAR)

    # distant pines on the horizon
    for cx, base, h in [(40, 700, 300), (120, 690, 220), (960, 700, 320),
                        (880, 685, 210), (560, 672, 150), (640, 678, 180)]:
        pine(cv, cx, base, h)

    # snow ground: layered drifts
    cv.polygon([(0, 668), (220, 636), (470, 656), (720, 630), (1024, 660),
                (1024, 1024), (0, 1024)], SNOW_SHADE)
    cv.polygon([(0, 726), (260, 692), (560, 716), (820, 694), (1024, 720),
                (1024, 1024), (0, 1024)], SNOW)
    cv.ellipse(420, 880, 430, 120, SNOW)
    cv.ellipse(880, 940, 300, 110, (246, 250, 255))

    # hoof prints that shuffle to a stop beside the sleeper
    for x, y, rot in [(700, 905, 20), (650, 928, -15), (596, 908, 18),
                      (548, 932, -12)]:
        cv.ellipse(x, y, 17, 10, SNOW_DEEP, rot)

    # ---------- sleigh + Santa, waiting at right ----------
    # runners
    cv.line(bez((648, 648), (760, 676), (920, 676), (986, 628)), 13, GOLD_DARK)
    cv.line(bez((986, 628), (1006, 600), (1000, 566), (966, 560)), 13, GOLD_DARK)
    cv.line([(700, 640), (712, 596)], 11, GOLD_DARK)
    cv.line([(905, 640), (892, 596)], 11, GOLD_DARK)
    # sack of gifts behind Santa
    cv.ellipse(928, 452, 74, 92, GREEN_DARK, -12)
    cv.ellipse(928, 452, 74, 92, GREEN_DARK, -12)
    cv.polygon(ellipse_pts(928, 452, 74, 92, -12), GREEN)
    cv.line(bez((880, 392), (910, 360), (950, 360), (972, 396)), 10, GREEN_DARK)
    for (x, y, c) in [(896, 356, RED), (946, 340, GOLD), (922, 382, (90, 150, 230))]:
        cv.rect(x - 24, y - 20, 48, 42, c)
        cv.rect(x - 5, y - 20, 10, 42, WHITE)
        cv.rect(x - 24, y - 5, 48, 10, WHITE)
    # sleigh body
    body = [(648, 520), (700, 596), (790, 622), (900, 610), (962, 548),
            (970, 492), (916, 520), (820, 540), (716, 536), (660, 500)]
    cv.polygon([(x, y + 8) for x, y in body], RED_DARK)
    cv.polygon(body, RED)
    cv.line(bez((662, 508), (780, 548), (900, 540), (962, 498)), 14, GOLD)
    cv.circle(700, 566, 13, GOLD)
    cv.circle(806, 584, 13, GOLD)
    cv.circle(902, 562, 13, GOLD)
    sparkle(cv, 752, 574, 16, GOLD)

    # Santa seated, leaning toward the reindeer, watch in hand
    cv.ellipse(792, 486, 66, 78, RED, -8)                    # torso
    cv.rect(778, 420, 30, 128, WHITE)                        # coat trim
    cv.rect(734, 512, 118, 26, INK)                          # belt
    cv.rect(782, 514, 26, 22, GOLD)                          # buckle
    cv.circle(796, 372, 52, SKIN)                            # face
    cv.ellipse(796, 430, 58, 62, WHITE)                      # beard
    cv.ellipse(796, 404, 44, 34, WHITE)
    cv.circle(772, 370, 6, INK)                              # eyes, wide awake,
    cv.circle(812, 370, 6, INK)                              # glaring down-left
    cv.line([(758, 344), (786, 336)], 9, WHITE)              # raised brows
    cv.line([(806, 336), (834, 344)], 9, WHITE)
    cv.circle(796, 388, 11, PINK)                            # nose
    cv.ellipse(752, 392, 14, 10, PINK)                       # cheeks
    cv.ellipse(840, 392, 14, 10, PINK)
    cv.polygon([(744, 344), (848, 344), (884, 262), (800, 292), (756, 300)], RED)  # hat
    cv.rect(738, 330, 116, 28, WHITE)
    cv.circle(888, 258, 22, WHITE)                           # pompom
    # arm holding slack reins out toward the reindeer
    cv.line(bez((748, 462), (712, 472), (688, 490), (672, 512)), 34, RED)
    cv.circle(668, 516, 19, SKIN)
    # lantern hanging off the sleigh front, still lit and waiting
    cv.line([(664, 492), (646, 528)], 6, GOLD_DARK)
    cv.circle(644, 552, 30, (250, 214, 140))
    cv.rect(628, 532, 32, 42, GOLD_DARK)
    cv.rect(634, 538, 20, 30, (255, 226, 150))
    cv.polygon([(624, 532), (664, 532), (644, 514)], INK)
    # other arm dangling a pocket watch
    cv.line(bez((846, 466), (884, 492), (892, 520), (886, 548)), 34, RED)
    cv.circle(884, 552, 18, SKIN)
    cv.line([(884, 566), (884, 596)], 5, GOLD_DARK)
    cv.circle(884, 622, 27, GOLD)
    cv.circle(884, 622, 20, WHITE)
    cv.line([(884, 622), (884, 608)], 5, INK)
    cv.line([(884, 622), (896, 628)], 5, INK)
    # (slack reins are drawn after the reindeer so they stay visible)

    # ---------- the reindeer, flopped asleep ----------
    cv.ellipse(408, 856, 300, 52, SNOW_SHADE)                # shadow hollow
    # far legs, folded
    cv.line(bez((300, 790), (250, 836), (200, 848), (150, 840)), 44, DEER_DARK)
    cv.ellipse(140, 838, 30, 20, INK, -10)
    cv.line(bez((560, 796), (620, 836), (676, 842), (724, 828)), 44, DEER_DARK)
    cv.ellipse(734, 824, 30, 20, INK, 8)
    # one hind leg draped lazily over the belly, hoof dangling
    cv.line(bez((560, 664), (612, 700), (626, 748), (612, 792)), 42, DEER_DARK)
    cv.ellipse(608, 806, 24, 30, INK, -8)

    # tail
    cv.ellipse(642, 648, 40, 30, CREAM, 32)
    # body, a big warm loaf
    cv.ellipse(428, 712, 252, 138, DEER, -4)
    cv.ellipse(452, 796, 186, 62, DEER_LIGHT, -4)            # belly light
    for x, y, r in [(330, 648, 20), (408, 622, 15), (486, 646, 18),
                    (540, 700, 13), (300, 706, 12)]:
        cv.circle(x, y, r, DEER_LIGHT)                       # spots
    # near foreleg stretched out, hoof through the loose strap loop
    cv.line(bez((300, 776), (238, 820), (176, 842), (122, 838)), 48, DEER)
    cv.ellipse(112, 836, 32, 21, INK, -8)
    # near hind leg folded under
    cv.line(bez((540, 800), (596, 844), (652, 858), (700, 850)), 48, DEER)
    cv.ellipse(712, 848, 32, 21, INK, 6)

    # squashed present used as a pillow
    cv.polygon([(88, 742), (268, 728), (282, 824), (96, 842)], GREEN_DARK)
    cv.polygon([(88, 742), (268, 728), (274, 806), (94, 824)], GREEN)
    cv.polygon([(168, 736), (198, 734), (204, 818), (174, 822)], GOLD)
    cv.polygon([(90, 776), (272, 762), (274, 788), (92, 802)], GOLD)
    cv.ellipse(150, 724, 30, 14, GOLD, -24)                  # squashed bow
    cv.ellipse(222, 718, 30, 14, GOLD, 20)

    # antlers (behind head), one tangled in string lights
    cv.line(bez((268, 560), (240, 470), (214, 402), (176, 348)), 17, ANTLER)
    cv.line(bez((238, 474), (196, 448), (162, 448), (132, 470)), 13, ANTLER)
    cv.line(bez((218, 414), (186, 378), (160, 368), (130, 372)), 13, ANTLER)
    cv.line(bez((330, 548), (338, 452), (362, 382), (404, 330)), 17, ANTLER)
    cv.line(bez((344, 458), (388, 432), (420, 434), (448, 458)), 13, ANTLER)
    cv.line(bez((362, 390), (398, 356), (428, 348), (456, 356)), 13, ANTLER)
    wire = bez((176, 348), (250, 420), (330, 420), (404, 330))
    cv.line(wire, 5, INK)
    for i, c in enumerate([RED, GOLD, (90, 200, 140), (90, 150, 230), PINK]):
        x, y = wire[6 + i * 6]
        cv.circle(x, y + 14, 13, c)
        cv.circle(x - 4, y + 9, 4, WHITE)

    # head resting sideways on the present
    cv.ellipse(272, 646, 118, 92, DEER, -14)
    cv.ellipse(196, 692, 76, 54, DEER_LIGHT, -16)            # muzzle
    cv.ellipse(372, 588, 40, 19, DEER_DARK, 42)              # flopped ear
    cv.ellipse(372, 588, 22, 10, PINK, 42)
    cv.circle(138, 676, 30, NOSE_GLOW)                       # nose glow
    cv.circle(138, 676, 21, NOSE)                            # the famous nose, dimmed
    cv.circle(131, 668, 6, (255, 190, 180))
    # closed eye: one contented curve, plus lashes
    cv.line(bez((238, 632), (262, 650), (292, 650), (312, 630)), 9, INK)
    cv.line([(252, 644), (244, 658)], 6, INK)
    cv.line([(282, 646), (278, 662)], 6, INK)
    cv.ellipse(300, 690, 22, 14, PINK)                       # cheek
    # small open smile + drool drop
    cv.line(bez((168, 724), (190, 738), (214, 736), (228, 722)), 7, INK)
    cv.polygon([(196, 742), (210, 742), (203, 770)], (150, 200, 245))
    cv.circle(203, 742, 8, (150, 200, 245))

    # crooked collar, slipped halfway down the neck, bells askew:
    # a curved band hugging the neck, tilted like it was put on in a hurry
    collar = bez((346, 600), (392, 632), (394, 688), (342, 738))
    cv.line(collar, 40, RED)
    cv.line(bez((358, 604), (398, 636), (398, 686), (352, 732)), 10, RED_DARK)
    for x, y in [(374, 630), (378, 672), (360, 710)]:
        cv.circle(x, y, 16, GOLD)
        cv.circle(x - 5, y - 5, 5, (255, 230, 170))
    cv.circle(404, 622, 14, GOLD)                            # one bell escaped
    cv.line([(392, 616), (404, 622)], 5, GOLD_DARK)

    # harness strap across the body, following its curve: fastened at
    # the top with an open buckle, loose end trailing into the snow
    strap = bez((490, 608), (514, 684), (502, 766), (452, 822))
    cv.line(strap, 38, RED)
    cv.line(bez((504, 612), (526, 684), (514, 762), (466, 818)), 9, RED_DARK)
    cv.polygon([(462, 618), (512, 630), (506, 672), (456, 660)], GOLD)  # open buckle
    cv.polygon([(474, 632), (500, 638), (497, 658), (471, 652)], RED)
    cv.line([(506, 644), (540, 624)], 8, GOLD_DARK)          # buckle tongue, unlatched
    loose = bez((448, 800), (420, 862), (330, 892), (238, 878)) + \
        bez((238, 878), (180, 868), (150, 852), (128, 838))[1:]
    cv.line(loose, 26, RED)
    cv.line(loose, 26, RED)
    cv.ring(112, 836, 34, 24, 10, GOLD, -8)                  # strap loop round the hoof
    cv.rect(214, 856, 40, 30, GOLD)                          # trailing buckle in snow
    cv.rect(224, 864, 20, 14, SNOW)
    # a second strap hanging open off the shoulder
    hang = bez((392, 640), (420, 716), (414, 786), (382, 838))
    cv.line(hang, 24, RED_DARK)
    cv.circle(380, 852, 15, GOLD)

    # slack reins from Santa's hand, sagging across the snow and the
    # belly up to the crooked collar: nobody is pulling anything
    rein = bez((668, 516), (626, 690), (584, 852), (472, 884)) + \
        bez((472, 884), (406, 880), (372, 806), (368, 726))[1:]
    cv.line(rein, 10, BROWN)

    # sleep bubbles rising from the nose (no letters, just bubbles)
    for x, y, r in [(130, 606, 17), (104, 548, 24), (88, 478, 33)]:
        cv.ring(x, y, r, r, 7, (190, 220, 250))
        cv.circle(x - r * 0.35, y - r * 0.35, max(4, r * 0.22), WHITE)
    sparkle(cv, 150, 540, 13)
    sparkle(cv, 96, 430, 11)

    # foreground snow sparkles
    for x, y in [(120, 940), (330, 962), (560, 946), (820, 968), (950, 900),
                 (210, 900), (660, 980)]:
        sparkle(cv, x, y, 9, WHITE)

    return cv


def main():
    out = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")
    parent = os.path.dirname(out)
    if parent:
        os.makedirs(parent, exist_ok=True)
    data = draw().downsample_png()
    with open(out, "wb") as fh:
        fh.write(data)
    print(f"wrote {out} ({len(data)} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
