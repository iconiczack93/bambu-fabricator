"""Generate a one-piece steaming cup stencil in millimetres."""

import argparse
from math import cos, pi, sin
from pathlib import Path

import trimesh
from shapely.affinity import scale
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union


def cup():
    """Keep the handle separate so its centre stays attached to the sheet."""
    angles = [i * pi / 80 for i in range(81)]
    bowl = Polygon(
        [(-55, 3), (43, 3)] + [(-6 + 49 * cos(a), -3 - 39 * sin(a)) for a in angles]
    ).buffer(2)
    handle = LineString(
        [(53 + 14 * sin(a) - 5 * (1 - cos(a)), -14 + 13 * cos(a)) for a in angles]
    ).buffer(3.5)
    saucer = LineString([(-56, -52), (44, -52)]).buffer(3)
    steam = [
        LineString([(x - 4 * sin(2 * a), 16 + height * a / pi) for a in angles]).buffer(
            3.4
        )
        for x, height in [(-27, 29), (-6, 40), (15, 29)]
    ]
    return unary_union([bowl, handle, saucer, *steam])


def stencil(size, tab):
    half = size / 2
    plate = box(-half + 5, -half + 5, half - 5, half - 5).buffer(5)
    grip = box(half - 6, -11, half + tab - 6, 11).buffer(6)
    blank = unary_union([plate, grip, scale(grip, -1, 1, origin=(0, 0))])
    blank = blank.buffer(3).buffer(-3)
    art = scale(cup(), size / 180, size / 180, origin=(0, 0))
    sheet = blank.difference(art).simplify(0.025)
    if not isinstance(sheet, Polygon) or len(sheet.interiors) != 6:
        raise ValueError("Expected one sheet with six distinct openings")
    return sheet


def svg(sheet):
    left, bottom, right, top = sheet.bounds
    width, height = right - left, top - bottom
    paths = []
    for ring in [sheet.exterior, *sheet.interiors]:
        points = [f"{x - left:.3f},{top - y:.3f}" for x, y in ring.coords]
        paths.append("M" + " L".join(points) + " Z")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:g}mm" '
        f'height="{height:g}mm" viewBox="0 0 {width:g} {height:g}">\n'
        f'  <path fill="#96F5CA" fill-rule="evenodd" d="{" ".join(paths)}"/>\n'
        "</svg>\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=float, default=215, help="square side in mm")
    parser.add_argument(
        "--tab", type=float, default=16, help="extension per side in mm"
    )
    parser.add_argument(
        "--thickness", type=float, default=1, help="sheet thickness in mm"
    )
    args = parser.parse_args()
    if not (
        80 <= args.size <= 230 and 8 <= args.tab <= 30 and 0.4 <= args.thickness <= 4
    ):
        parser.error("Use size 80-230, tab 8-30 and thickness 0.4-4 mm")
    if args.size + 2 * args.tab > 247:
        parser.error("Reduce size or tab to keep the overall width at most 247 mm")

    sheet = stencil(args.size, args.tab)
    mesh = trimesh.creation.extrude_polygon(sheet, args.thickness, engine="earcut")
    if not mesh.is_volume or mesh.body_count != 1:
        raise ValueError("Stencil must be a single watertight solid")
    out = Path("work")
    out.mkdir(exist_ok=True)
    mesh.export(out / "stencil.stl")
    (out / "stencil.svg").write_text(svg(sheet), encoding="utf-8")
    print("Wrote work/stencil.stl and work/stencil.svg", mesh.extents, "mm")


if __name__ == "__main__":
    main()
