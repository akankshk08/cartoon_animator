"""Draws a small cut-out figure: one transparent PNG per body part, all on the same canvas, facing right."""
import io
from PIL import Image, ImageDraw

SIZE = (600, 1000)
INK, SKIN, COAT, LEG = "#2A2030", "#F2C39A", "#3E7CB1", "#5B4B8A"


def layers() -> dict[str, bytes]:
    out = {}

    def part(name, draw):
        im = Image.new("RGBA", SIZE, (0, 0, 0, 0))
        draw(ImageDraw.Draw(im))
        b = io.BytesIO()
        im.save(b, "PNG")
        out[name] = b.getvalue()

    def bar(a, b, w, c):
        def f(d):
            for r, q in ((w + 6, INK), (w, c)):
                d.line([a, b], fill=q, width=2 * r)
                for x, y in (a, b):
                    d.ellipse([x - r, y - r, x + r, y + r], fill=q)
        return f
    part("body", lambda d: d.rounded_rectangle([220, 400, 380, 680], 60, fill=COAT, outline=INK, width=6))
    part("head", lambda d: (d.ellipse([170, 120, 430, 420], fill=SKIN, outline=INK, width=6), d.pieslice([165, 100, 435, 380], 180, 360, fill="#8A3B1E", outline=INK, width=6)))
    for side, dx, c in (("near", -30, COAT), ("far", 40, "#2F5F88")):
        part(f"{side}_arm", bar((300 + dx, 450), (300 + dx, 560), 24, c))
        part(f"{side}_forearm", bar((300 + dx, 560), (300 + dx, 660), 20, SKIN))
        part(f"{side}_leg", bar((300 + dx * .8, 650), (300 + dx * .8, 790), 30, LEG))
        part(f"{side}_shin", lambda d, dx=dx: (bar((300 + dx * .8, 790), (300 + dx * .8, 920), 25, LEG)(d), d.ellipse([270 + dx * .8, 915, 385 + dx * .8, 975], fill="#7A2E1E", outline=INK, width=6)))
    part("eyes_open", lambda d: [d.ellipse([x, 255, x + 34, 305], fill=INK) for x in (300, 370)])
    part("eyes_closed", lambda d: [d.arc([x, 265, x + 36, 295], 0, 180, fill=INK, width=7) for x in (300, 370)])
    part("mouth_closed", lambda d: d.arc([310, 320, 390, 370], 20, 160, fill=INK, width=7))
    part("mouth_open", lambda d: d.ellipse([315, 325, 385, 390], fill="#6A1020", outline=INK, width=6))
    part("mouth_round", lambda d: d.ellipse([335, 330, 372, 378], fill="#6A1020", outline=INK, width=6))
    return out
