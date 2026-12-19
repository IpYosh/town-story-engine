"""Background life: extras walking the set's lanes and idle groups chatting (core/setinfo.py lanes / spots).

    import crowd
    crowd.walkers(S, t0, t1, n=6, seed=1)                 # extras walk the set's lanes, both directions
    crowd.groups(S, t0, t1, n=3, seed=2)                  # idle extras at the set's spots: alive, look, gesture
    crowd.walkers(S, t0, t1, lanes=[(-40, -5, 40, -5)], gait="scurry")   # explicit lanes / gait (fire drill)

Times are scene-local seconds. Extras are named x0, x1 ... (never collide with story actors). They start spread
along the lane so some are in frame on the first frame, walk at their own pace, and keep walking past the end of
the segment (lanes are long). Main actors stay inside info["stage"]; lanes sit outside the acting line.
"""
import random

import setinfo
import walk as W
import act as A
import sit as SI

EXTRAS = ["ben", "zoe", "theo", "nora", "kai", "lily", "milo", "ivy", "dex", "teacher", "principal", "mayor", "jax"]
_count = {}


def clear_paths(S, candidates):
    """Drop auto extras for the whole beat if their route crosses the cast or pets."""
    if not candidates:
        return
    times = [i/12 for i in range(int(S.duration*12)+1)]
    occupied = [[] for _ in times]
    for p in S.props:
        if p.get("kind") == "turkey" and p.get("path"):
            for i, row in enumerate(occupied):
                key = p["path"][min(i, len(p["path"])-1)]
                row.append((key[1], key[2], 1.7 + 1.2*p.get("scale", 1)))
    for a in S.actors[:]:
        route = [(a.value("root.x", t), a.value("root.y", t)) for t in times]
        if a in candidates and any((x-px)**2 + (y-py)**2 < gap**2
                                   for (x,y), row in zip(route, occupied) for px,py,gap in row):
            S.actors.remove(a)
            continue
        for (x,y), row in zip(route, occupied):
            row.append((x, y, 3.45))


def _name(S):
    k = _count.get(id(S), 0)
    _count[id(S)] = k + 1
    return "x%d" % k


def _pick(rng, avatars, avoid):
    pool = [a for a in (avatars or EXTRAS) if a not in avoid] or EXTRAS
    return rng.choice(pool)


def walkers(S, t0, t1, n=6, seed=1, lanes=None, avatars=None, gait="walk", avoid=None, speed=4.6,
            keep_out=None):
    """n extras on the lanes. keep_out=(x0, y0, x1, y1): never start inside this box (e.g. the hero's mark).
    avoid=None (default) excludes every avatar already in the scene — extras never clone a lead."""
    if avoid is None:
        avoid = tuple({getattr(a, "avatar", "") for a in S.actors} - {""})
    info = setinfo.get(S.set)
    lanes = lanes or info["lanes"]
    if not lanes:
        return []
    rng = random.Random(seed)
    out = []
    dur = t1 - t0
    for i in range(n):
        x0, y0, x1, y1 = lanes[i % len(lanes)]
        front = (y0 + y1) / 2 > 0.5            # lane between the actors and the default camera
        if rng.random() < 0.5:
            x0, y0, x1, y1 = x1, y1, x0, y0
        for _ in range(40):
            u = rng.uniform(0.15, 0.85)
            sx, sy = x0 + (x1 - x0) * u, y0 + (y1 - y0) * u
            if keep_out and keep_out[0] <= sx <= keep_out[2] and keep_out[1] <= sy <= keep_out[3]:
                continue
            if front and abs(sx) < 11.0:
                continue
            break
        if front and (x1 - x0) * sx < 0:       # front-lane extras always walk AWAY from the action
            x0, y0, x1, y1 = x1, y1, x0, y0
        yaw = W._heading(sx, sy, x1, y1) if hasattr(W, "_heading") else 0.0
        a = S.actor(_name(S), avatar=_pick(rng, avatars, avoid), x=sx, y=sy, yaw=yaw)
        # walk far enough to stay moving through the whole segment
        L = max(8.0, speed * (dur + 1.0) * rng.uniform(0.85, 1.15))
        dx, dy = x1 - sx, y1 - sy
        d = max(1e-6, (dx * dx + dy * dy) ** 0.5)
        ex, ey = sx + dx / d * L, sy + dy / d * L
        W.walk(a, t0 + rng.uniform(0.0, 0.25), ex, ey, scene=S, gait=gait, stop_at_end=False)
        if rng.random() < 0.5:
            a.face(t0, rng.choice(("happy", "neutral", "smug", "blank")))
        a.extra = True
        out.append(a)
    return out


def groups(S, t0, t1, n=3, seed=2, spots=None, avatars=None, avoid=None):
    """Idle extras standing at spots, breathing, looking around, now and then a gesture."""
    if avoid is None:
        avoid = tuple({getattr(a, "avatar", "") for a in S.actors} - {""})
    info = setinfo.get(S.set)
    spots = list(spots or info["spots"])
    rng = random.Random(seed)
    rng.shuffle(spots)
    out = []
    for i, (x, y, yaw) in enumerate(spots[:n]):
        a = S.actor(_name(S), avatar=_pick(rng, avatars, avoid), x=x, y=y, yaw=yaw)
        SI.hold(a, t0, t1, kind="alive")
        tt = t0 + rng.uniform(0.2, 0.8)
        while tt < t1 - 0.6:
            r = rng.random()
            if r < 0.35:
                A.look(a, tt, turn=rng.uniform(-40, 40), nod=rng.uniform(-6, 8))
            elif r < 0.55:
                A.nod(a, tt)
            elif r < 0.7:
                A.pose(a, tt, rng.choice(("shrug", "hips", "arms_crossed")))
            tt += rng.uniform(0.9, 1.8)
        a.face(t0, rng.choice(("happy", "neutral", "joy", "smug")))
        a.extra = True
        out.append(a)
    return out
