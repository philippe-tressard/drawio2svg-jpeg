# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Suite de `reference_javascript` : le calcul des sauts de ligne, transcrit de la partie mxGraphView
de Graph.js (updateLineJumps, updateCurveLineJumps, getLineJumpSegments) et de mxGraphView.js."""
from __future__ import annotations

import math

from .reference_javascript import P, get_edge_curve_points, intersects, js_eq, pt_line_dist, pt_seg_dist_sq, unscale
from .sources_communes import CURVE_POINT_STEPS, getValue, intersection

MAX_LINE_JUMP_TESTS = 150000000


def is_line_jump_edge(state):
    return (not js_eq(state.style.get('curved'), 1)) or js_eq(getValue(state.style, 'curveGeometry', '0'), '1')


def get_line_jump_curve(state):
    return get_edge_curve_points(state) if js_eq(getValue(state.style, 'curveGeometry', '0'), '1') else None


def get_line_jump_bounds(p0, p1):
    m = 1e-5 * (abs(p1.x - p0.x) + abs(p1.y - p0.y)) + 1
    return {'x0': min(p0.x, p1.x) - m, 'x1': max(p0.x, p1.x) + m, 'y0': min(p0.y, p1.y) - m, 'y1': max(p0.y, p1.y) + m}


def is_line_jump_apart(a, b):
    return a['x0'] > b['x1'] or a['x1'] < b['x0'] or a['y0'] > b['y1'] or a['y1'] < b['y0']


def get_line_jump_segments(view, state, merge):
    key = 'lineJumpSegments' if merge else 'lineJumpRawSegments'
    if key not in state.cache:
        curve = state.lineJumpCurve
        pts = curve if curve is not None else state.absolutePoints
        segments = []
        bounds = None
        pl = None
        j = 0
        while pts is not None and j < len(pts) - 1:
            p3 = pts[j + 1]
            p2 = pts[j]
            pn = pts[j + 2] if j + 2 < len(pts) else None
            while (merge and curve is None and j < len(pts) - 2
                   and pt_seg_dist_sq(p2.x, p2.y, pn.x, pn.y, p3.x, p3.y) < 1 * view.scale * view.scale):
                p3 = pn
                j += 1
                pn = pts[j + 2] if j + 2 < len(pts) else None
            b = get_line_jump_bounds(p2, p3)
            segments.append({'p2': p2, 'p3': p3, 'pn': pn, 'pl': pl, 'bounds': b})
            pl = p2
            bounds = dict(b) if bounds is None else {
                'x0': min(bounds['x0'], b['x0']), 'x1': max(bounds['x1'], b['x1']),
                'y0': min(bounds['y0'], b['y0']), 'y1': max(bounds['y1'], b['y1'])}
            j += 1
        state.cache[key] = {'segments': segments, 'bounds': bounds}
    return state.cache[key]


def update_line_jumps(view, state):
    pts = state.absolutePoints
    s = view.scale
    if pts is not None and view.validEdges is not None and getValue(state.style, 'jumpStyle', 'none') != 'none':
        curve = get_line_jump_curve(state)
        if curve is not None:
            return update_curve_line_jumps(view, state, curve)
    actual = None
    if (pts is not None and view.validEdges is not None and getValue(state.style, 'jumpStyle', 'none') != 'none'
            and view.lineJumpTests <= MAX_LINE_JUMP_TESTS):
        thresh = 0.5 * view.scale
        actual = []
        layer = state.layer if js_eq(getValue(state.style, 'jumpLayers', '1'), '0') else None
        edges = view.validEdges
        near = []
        for state2 in edges:
            pts2 = state2.lineJumpCurve if state2.lineJumpCurve is not None else state2.absolutePoints
            view.lineJumpTests += 1
            if (pts2 is not None and intersects(state, state2) and not js_eq(state2.style.get('noJump'), '1')
                    and (layer is None or state2.layer == layer)):
                near.append(state2)

        def addPoint(type_, x, y):
            rpt = P(unscale(x, s, 0), unscale(y, s, 0))
            rpt.type = type_
            actual.append(rpt)

        i = 0
        while i < len(pts) - 1 and actual is not None:
            p1 = pts[i + 1]
            p0 = pts[i]
            lst = []
            pn = pts[i + 2] if i + 2 < len(pts) else None
            while i < len(pts) - 2 and pt_seg_dist_sq(p0.x, p0.y, pn.x, pn.y, p1.x, p1.y) < 1 * view.scale * view.scale:
                p1 = pn
                i += 1
                pn = pts[i + 2] if i + 2 < len(pts) else None
            addPoint(0, p0.x, p0.y)
            bounds = get_line_jump_bounds(p0, p1)
            e = 0
            while e < len(near) and actual is not None:
                segments = get_line_jump_segments(view, near[e], True)
                view.lineJumpTests += 1
                if segments['bounds'] is None or is_line_jump_apart(bounds, segments['bounds']):
                    e += 1
                    continue
                segments = segments['segments']
                view.lineJumpTests += len(segments)
                for seg in segments:
                    if is_line_jump_apart(bounds, seg['bounds']):
                        continue
                    p2, p3, pl, pn = seg['p2'], seg['p3'], seg['pl'], seg['pn']
                    view.lineJumpTests += 4
                    pt = intersection(p0.x, p0.y, p1.x, p1.y, p2.x, p2.y, p3.x, p3.y, P)
                    if (pt is not None and (abs(pt.x - p0.x) > thresh or abs(pt.y - p0.y) > thresh)
                            and (abs(pt.x - p1.x) > thresh or abs(pt.y - p1.y) > thresh)
                            and (pl is None or pt_line_dist(p0.x, p0.y, p1.x, p1.y, pl.x, pl.y) > thresh
                                 or pt_line_dist(p0.x, p0.y, p1.x, p1.y, p2.x, p2.y) > thresh)
                            and (pn is None or pt_line_dist(p0.x, p0.y, p1.x, p1.y, pn.x, pn.y) > thresh
                                 or pt_line_dist(p0.x, p0.y, p1.x, p1.y, p3.x, p3.y) > thresh)):
                        dx = pt.x - p0.x
                        dy = pt.y - p0.y
                        temp = {'distSq': dx * dx + dy * dy, 'x': pt.x, 'y': pt.y}
                        idx = 0
                        hi = len(lst)
                        while idx < hi:
                            mid = (idx + hi) >> 1
                            if lst[mid]['distSq'] > temp['distSq']:
                                hi = mid
                            else:
                                idx = mid + 1
                        if ((idx == 0 or abs(lst[idx - 1]['x'] - temp['x']) > thresh
                             or abs(lst[idx - 1]['y'] - temp['y']) > thresh)
                                and (idx == len(lst) or abs(lst[idx]['x'] - temp['x']) > thresh
                                     or abs(lst[idx]['y'] - temp['y']) > thresh)):
                            lst.insert(idx, temp)
                if view.lineJumpTests > MAX_LINE_JUMP_TESTS:
                    actual = None
                e += 1
            j = 0
            while j < len(lst) and actual is not None:
                addPoint(1, lst[j]['x'], lst[j]['y'])
                view.lineJumpTests += 100
                j += 1
            i += 1
        if actual is not None:
            pt = pts[len(pts) - 1]
            addPoint(0, pt.x, pt.y)
    state.routedPoints = actual


def update_curve_line_jumps(view, state, curve):
    s = view.scale
    thresh = 0.5 * s
    jumps = []
    layer = state.layer if js_eq(getValue(state.style, 'jumpLayers', '1'), '0') else None
    edges = view.validEdges if view.lineJumpTests <= MAX_LINE_JUMP_TESTS else None
    curveBounds = []
    i = 0
    while edges is not None and i < len(curve) - 1:
        curveBounds.append(get_line_jump_bounds(curve[i], curve[i + 1]))
        i += 1
    e = 0
    while edges is not None and e < len(edges):
        state2 = edges[e]
        pts2 = state2.lineJumpCurve if state2.lineJumpCurve is not None else state2.absolutePoints
        view.lineJumpTests += 1
        if (pts2 is not None and intersects(state, state2) and not js_eq(state2.style.get('noJump'), '1')
                and (layer is None or state2.layer == layer)):
            segments = get_line_jump_segments(view, state2, False)
            i = 0
            while i < len(curve) - 1 and segments['bounds'] is not None:
                p0 = curve[i]
                p1 = curve[i + 1]
                bounds = curveBounds[i]
                view.lineJumpTests += 1
                if is_line_jump_apart(bounds, segments['bounds']):
                    i += 1
                    continue
                dx = p1.x - p0.x
                dy = p1.y - p0.y
                len2 = dx * dx + dy * dy
                view.lineJumpTests += len(segments['segments'])
                for seg in segments['segments']:
                    if is_line_jump_apart(bounds, seg['bounds']):
                        continue
                    p2, p3 = seg['p2'], seg['p3']
                    view.lineJumpTests += 4
                    pt = intersection(p0.x, p0.y, p1.x, p1.y, p2.x, p2.y, p3.x, p3.y, P)
                    if pt is not None:
                        jumps.append({'pos': i + (((pt.x - p0.x) * dx + (pt.y - p0.y) * dy) / len2 if len2 > 0 else 0),
                                      'x': pt.x, 'y': pt.y})
                if view.lineJumpTests > MAX_LINE_JUMP_TESTS:
                    jumps = []
                    edges = None
                    break
                i += 1
        e += 1
    jumps.sort(key=lambda a: a['pos'])      # Array.sort est stable (ES2019), comme list.sort
    actual = []
    start = curve[0]
    end = curve[len(curve) - 1]

    def addPoint(type_, x, y):
        rpt = P(unscale(x, s, 0), unscale(y, s, 0))
        rpt.type = type_
        actual.append(rpt)

    def near(p, x, y):
        px, py = (p['x'], p['y']) if isinstance(p, dict) else (p.x, p.y)
        return abs(px - x) <= thresh and abs(py - y) <= thresh

    addPoint(0, start.x, start.y)
    last = start
    for jump in jumps:
        if not near(last, jump['x'], jump['y']) and not near(end, jump['x'], jump['y']):
            addPoint(1, jump['x'], jump['y'])
            view.lineJumpTests += 100
            last = jump
            actual[len(actual) - 1].segment = math.floor(jump['pos'] / CURVE_POINT_STEPS)
    addPoint(0, end.x, end.y)
    state.routedPoints = actual


def validate(view, state):
    """mxGraphView.validateCellState pour une arête : sauts, puis ajout aux arêtes validées."""
    if is_line_jump_edge(state):
        update_line_jumps(view, state)
        state.lineJumpCurve = get_line_jump_curve(state)
        state.cache = {}
        view.validEdges.append(state)
