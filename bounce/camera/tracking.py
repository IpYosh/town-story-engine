"""Path-driven camera and actor sight lines for the shared beat planner."""
from bisect import bisect_right
from math import atan2, degrees, hypot, isfinite


def ease(u):
    u = min(1., max(0., u))
    return u * u * (3 - 2 * u)


def target(scene, ref, *, for_watch=False):
    """Return a position sampler for a library prop, a creature's centre, or an actor's head."""
    kind, _, name = ref.partition(":")
    if kind == "actor":
        matches = [a for a in scene.actors if a.name == name]
        if len(matches) != 1:
            raise ValueError("Expected one target for %r, found %d" % (ref, len(matches)))
        a = matches[0]
        # Resolve mutual eye contact from both base performances. Following the
        # other actor's gaze layer would keep asking each actor for the other's pose.
        return (lambda t: a.bounds(t, gaze=not for_watch)["head"]), a
    if kind == "creature":
        matches = [p for p in scene.props if p.get("creature_id") == name]
    elif kind == "prop":
        matches = [p for p in scene.props if p.get("kind") == "lib"
                   and name.lower() in (p["name"].lower(), p["prop"].lower())]
    else:
        raise ValueError("Expected actor:<name>, creature:<id> or prop:<name>, got %r" % ref)
    if len(matches) != 1:
        raise ValueError("Expected one target for %r, found %d" % (ref, len(matches)))
    p = matches[0]
    scale = p.get("scale", 1.)
    if kind == "creature":
        height = {"mouse": .39, "cat": .85, "dog": 1.5}.get(p["style"].split(":")[0], 1.4)
    else:
        height = p["size"][2] / (2 * scale)
    path = p.get("path") or [(0, *p["pos"][:2], 0)]
    times = [k[0] for k in path]
    if any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError("%s path times must increase" % ref)
    points = [(k[1], k[2], (k[4] if len(k) > 4 else p["pos"][2])
               + height * (k[6] if len(k) > 6 else scale)) for k in path]

    def sample(t):
        i = bisect_right(times, t)
        if i == 0 or i == len(times):
            return points[0 if i == 0 else -1]
        u = (t - times[i-1]) / (times[i] - times[i-1])
        return tuple(a + (b-a)*u for a, b in zip(points[i-1], points[i]))

    return sample, p


def watch(actor, sample, start, end):
    """Follow a passing object with a small delay and ease back into existing acting."""
    if end <= start:
        raise ValueError("watch must end after it starts")

    @actor.layer
    def gaze(a, t):
        weight = ease((t-start)/.18) * ease((end-t)/.22)
        if not weight:
            return {}
        x, y, z = sample(t-.08)
        dx, dy = x-a.value("root.x", t), y-a.value("root.y", t)
        angle = (degrees(atan2(-dx, dy))-a.value("root.yaw", t)+180) % 360 - 180
        turn = max(-58, min(58, angle)) * weight * ease((155-abs(angle))/45)
        nod = degrees(atan2(4.5+a.value("root.z", t)-z, hypot(dx, dy)))
        return {"head.turn": .78*turn, "torso.twist": .22*turn,
                "head.nod": weight * max(-12, min(34, nod))}
    gaze.is_gaze = True


def shot(scene, spec, start, at, actors):
    """Track with a fixed horizon, bounded lead and an optional rise to a reaction."""
    sample, prop = target(scene, spec["track"])
    distance = float(spec.get("distance", 5))
    lead = float(spec.get("lead", .06))
    end_dist = float(spec.get("end_distance", 6.5))
    if not all(isfinite(v) and v > 0 for v in (distance, end_dist)) or not 0 <= lead <= .25:
        raise ValueError("Tracking needs positive distances and 0 to 0.25 seconds of lead")
    reveal = spec.get("reveal")
    if reveal:
        actor = actors[reveal["who"]]
        begin, end = at(reveal["at"]), at(reveal["until"])
        if not start <= begin < end <= scene.duration + .001:
            raise ValueError("Reaction must begin during tracking and end within the beat")
    cam = scene.cut(start, az=spec.get("az", 0), el=spec.get("el", 7),
                    dist=distance, tz=0, fov=50)
    person = spec["track"].startswith("actor:")
    cam.info = dict(t=start, kind="track", subjects=[], tracked=None if person else prop,
                    tracked_actor=prop if person else None, position=sample,
                    release=begin if reveal else None,
                    reaction=actor if reveal else None, settled=end if reveal else None)

    @cam.layer
    def follow(t):
        x, y, z = sample(t)
        fx, fy, _ = sample(t + lead)
        w = min(1., .065*distance / max(.001, hypot(fx-x, fy-y)))
        # ponytail: 3-tap smoothing on xyz (was z-only); a real damped follower needs
        # stateful integration, layers are sampled statelessly. Upgrade if lock-on feels rigid.
        p0, p1 = sample(t-.08), sample(t+.08)
        x = (p0[0] + 2*x + p1[0]) / 4; y = (p0[1] + 2*y + p1[1]) / 4; z = (p0[2] + 2*z + p1[2]) / 4
        focus = (x+w*(fx-x), y+w*(fy-y), z + spec.get("lift", .12))
        u = ease((t-begin)/(end-begin)) if reveal else 0.
        if u:
            hx, hy, hz = actor.bounds(t)["head"]
            focus = tuple(a+(b-a)*u for a,b in zip(focus, (hx, hy, hz-.48)))
        return dict(tx=focus[0], ty=focus[1], tz=focus[2], dist=u*(end_dist-distance))

    return cam
