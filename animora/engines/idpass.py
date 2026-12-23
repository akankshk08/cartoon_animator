"""Exact pictures of who covers whom: every body and object is drawn once by the real 2D renderer on an empty sheet, in the pose, the
order and the held drawing of the film, and only its solid parts count (a glow is not the lantern). Used for the frames that decide
whether an action is seen."""
from __future__ import annotations
import numpy as np
import skia
from . import render2d

SHEET = 180                      # height of the picture in these masks
SOLID = 200                      # of 255


def owners(scene, chars, bake, cam, i: int, ci: int, first: int, look: str = "cartoon", rows: int = SHEET):
    """Same answer as masks.masks: (owner, ids, full), with a margin of one picture around the frame."""
    W, H = int(rows * cam.aspect), rows
    shape = (H + 2 * rows, W + 2 * rows)
    owner, ids, full = np.zeros(shape, np.uint8), {}, {}
    sheet = skia.Surface(shape[1], shape[0])
    open_ = []

    def finish():
        if open_:
            name = open_.pop()
            solid = sheet.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)[:, :, 3] > SOLID
            n = ids.setdefault(name, len(ids) + 1)
            full[name] = full.get(name, np.zeros(shape, bool)) | solid
            owner[solid] = n

    def canvas(name):
        finish()
        cv = sheet.getCanvas()
        cv.restoreToCount(1)
        cv.clear(0)
        cv.save()
        cv.translate(rows + (W - rows * cam.aspect) / 2, rows)
        open_.append(name)
        return cv
    render2d.people(canvas, scene, chars, bake, cam, i, ci, W, H, first, look)
    finish()
    return owner, ids, full
