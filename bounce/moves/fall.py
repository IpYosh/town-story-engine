"""FALLING and HITS move family (bounce style, STYLE.md section 3 "Fall / death / collapse", "Hit reaction").

Every function: name(actor, t, ..., scene=None) -> end time (seconds). Timings in the docstrings are reference
frames (fr, 1/30 s) counted from t. Tunables live in P. Round 2: runs on the core (no private patches):
- `a.nospring(groups, t0, t1)`: falls, hits and lying limbs are hand-keyed with the spring off (hard stops, exact
  rebounds, no limb overshooting into the floor, exact zero motion on corpses).
- `a.set_pivot(t, v)`: falls/death pivot on the feet (3), hits/sits on the hips (1); get_up returns to 0.
- `a.event(t, name)`: "hit" (contact), "impact" (body on the floor), "flop" (legs on the floor), "sit", "dead",
  "up".
Living characters never freeze: hit_react ends in a stagger + crying heave, collapse_sit in a sway (both are
cancelled by the next fall.* move; call `cancel(a, t)` before starting a move from another module).
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import anim  # noqa: E402

F = 1 / 30.0
ALLG = ["root", "torso", "head", "arms", "legs"]

P = dict(
    # ---- trip_fall / fall_back (ref 6B f136-149)
    fall_lean=20.0, fall_lean_fr=5.0,   # visible lean first (linear), then the drop
    fall_drop_fr=4.0,                   # drop from the lean to the floor (ease-in) -> impact 9 fr (~0.30s) after t:
                                      # smooth TweenService-style topple, never a 1-frame snap (Gemini QA)
    fall_rebound=2.0,                   # deg the body rebounds after the hard stop
    legs_up=(-74.0, -64.0),             # leg swing in the air (face-down; mirrored for back falls)
    legs_hang_fr=5.0, legs_flop_fr=2.0, legs_gap_fr=1.0, legs_thud_fr=1.25, legs_rest=-8.0,
    lie_arms=((-4.0, -2.0), (118.0, 104.0)),   # face-down rest: (swing l/r, raise l/r): forward splay by the head
    # ---- death_drop (ref wQ f312-318)
    slump_fr=2.5, slump_z=-0.2, slump_pitch=22.0, slump_nod=32.0, drop_fr=1.5, drop_pow=2.5,
    death_rebound=4.0, death_twist=-20.0,
    # ---- hit_react (ref wQ f13.5-24)
    hit_recoil=(-18.0, -24.0, -14.0),   # torso pitch, roll, twist (x side for roll/twist)
    hit_head=(-38.0, -32.0, -22.0),     # nod, turn, tilt at the snap (x side for turn/tilt)
    hit_hunch=20.0, hit_hunch_rest=14.0, hit_shove=0.45, hit_kick=35.0, hit_plant=-13.0,
    stagger=((11, 7.0, 17.0), (16, -5.0, 12.0), (21, 3.0, 15.0), (26, 0.0, 14.0)),  # (fr, roll x side, pitch)
    heave_deg=1.5, heave_fr=4.0, hurt=2.0,
    # ---- collapse_sit (ref wQ f39-65)
    sit_drop_fr=1.5, sit_fold=30.0, sit_back=-9.0, sit_rest=6.0, sit_head=40.0, sit_head_over=-14.0,
    sit_squash=-0.15, sit_bounce=0.22, sway_deg=4.5, sway_period_fr=22.0,
    # ---- get_up
    push_pitch=60.0, push_arms=62.0, stand_hop=0.3, stand_spring="pop",
)


# ------------------------------------------------------------------ eases

def _out(p):
    return lambda u: 1.0 - (1.0 - u) ** p


def _in(p):
    return lambda u: u ** p


SMOOTH = "smooth"


# ------------------------------------------------------------------ per-actor state: cancelable keys and loops

def _st(a):
    st = a.__dict__.get("_fallst")
    if st is None:
        st = a._fallst = dict(soft=[], loops=[])
        a.layers.append(_loop_layer)
    return st


def rigid(a, t0, t1):
    """Spring off for the whole body in [t0, t1] (core nospring)."""
    a.nospring(ALLG, t0, t1)


def _soft_key(a, t, pose, ease=SMOOTH):
    """Keys that a later move may cancel (staggers, settles that run past the move's end time)."""
    st = _st(a)
    for c, v in anim._expand(pose).items():
        a.ch[c].key(t, v, ease)
        st["soft"].append((c, t))


def cancel(a, t):
    """Stop this family's leftovers at t: remove cancelable keys after t (holding the current value) and end
    the heave/sway loops (4-fr fade). Every fall.* move calls this first."""
    st = _st(a)
    keep = []
    for c, kt in st["soft"]:
        if kt > t + 1e-6:
            ch = a.ch[c]
            v = ch.sample(t)
            ch.keys = [k for k in ch.keys if abs(k[0] - kt) > 1e-6]
            ch.key(t, v, SMOOTH)
        else:
            keep.append((c, kt))
    st["soft"] = keep
    for lp in st["loops"]:
        if lp["t0"] <= t < lp["t1"]:
            lp["t1"] = t + 4 * F


def _loop_layer(actor, t):
    out = {}
    for lp in actor._fallst["loops"]:
        if not (lp["t0"] <= t <= lp["t1"]):
            continue
        u = t - lp["t0"]
        env = min(1.0, u / (6 * F), max(0.0, (lp["t1"] - t) / (4 * F)))
        if lp["kind"] == "sway":
            ph = 2 * math.pi * u / (P["sway_period_fr"] * F)
            s = math.sin(ph)
            sh = math.sin(ph - 2 * math.pi * 1.5 / P["sway_period_fr"])
            d = {"torso.roll": P["sway_deg"] * env * math.copysign(abs(s) ** 0.6, s),
                 "head.tilt": -2.5 * env * math.copysign(abs(sh) ** 0.6, sh),
                 "torso.pitch": 1.2 * env * math.sin(ph * 0.73 + 0.8),
                 "head.nod": 1.5 * env * math.sin(ph * 0.73 + 0.2)}
        else:   # heave: crying shoulder heave, 4-fr period
            ph = 2 * math.pi * u / (P["heave_fr"] * F) + math.pi / 4   # off the 30-fps zero crossings
            d = {"torso.pitch": P["heave_deg"] * env * math.sin(ph),
                 "head.nod": 0.8 * P["heave_deg"] * env * math.sin(ph - 1.6)}
        for c, v in d.items():
            out[c] = out.get(c, 0.0) + v
    return out


def _fwd(a, t):
    y = math.radians(a.value("root.yaw", t))
    return -math.sin(y), math.cos(y)


def _right(a, t):
    y = math.radians(a.value("root.yaw", t))
    return math.cos(y), math.sin(y)


def _impact(scene, a, t, along, beside=2.2, n=4, burst=1.6):
    """Impact lines (2 fr) at the body centre and two small puffs beside it (not inside it)."""
    if scene is None:
        return
    fx, fy = _fwd(a, t)
    rx, ry = _right(a, t)
    x = a.value("root.x", t) + fx * along
    y = a.value("root.y", t) + fy * along
    if burst:
        scene.effect(t, "impact", pos=(x, y, 0.6), radius=burst, n=7, style="burst", frames=2)
    for s in (-1, 1):
        scene.effect(t, "dust", pos=(x + rx * beside * s, y + ry * beside * s, 0.0), n=n, size=0.35, spread=1.0,
                     dur=0.1)


# ------------------------------------------------------------------ falls

def _fall(a, t, d, scene, slip):
    """Shared topple. d = 1 face-down forward, -1 onto the back. Face swap at t; the body moves from t (first
    visible change t+1 fr)."""
    cancel(a, t)
    a.set_pivot(t, 3.0)                                # pivot on the feet
    lean_t = P["fall_lean_fr"] * F
    ti = t + lean_t + P["fall_drop_fr"] * F            # impact
    a.face(t, "scream" if d > 0 else "shock")
    if slip:                                           # feet shoot out first (legs lead 1.5 fr)
        a.move(t, 1.5 * F, {"lleg.swing": 55, "rleg.swing": 45}, _out(2))
        a.move(t + 0.5 * F, ti - t - 0.5 * F, {"torso.pitch": -90.0}, _in(2.5))
    else:
        a.move(t, lean_t, {"torso.pitch": P["fall_lean"] * d}, "linear")
        a.move(t + lean_t, ti - t - lean_t, {"torso.pitch": 90.0 * d}, _in(2))
    rb = P["fall_rebound"]
    a.key(ti + F, {"torso.pitch": (90.0 - rb) * d}, _out(2))
    a.key(ti + 2 * F, {"torso.pitch": 90.0 * d}, _in(2))
    # arms (1-fr lag): thrust out on t (visible t+1), flat on the floor, splayed forward by the head, by impact
    if d > 0:
        a.move(t, 1.5 * F, {"arms.swing": 75, "arms.raise": 40}, _out(2))
        sw, ra = P["lie_arms"]
    else:
        a.move(t, 1.5 * F, {"arms.swing": (120, 100), "arms.raise": (55, 45)}, _out(2))
        sw, ra = (0.0, 0.0), (110.0, 96.0)
    a.move(t + 1.5 * F, ti - t - 2.5 * F, {"arms.swing": sw, "arms.raise": ra}, _in(1.5))
    # head (1-fr lag): looks along the fall, plants 1 fr after the chest, tiny bounce
    a.move(t, 2 * F, {"head.nod": -30.0 * d, "head.tilt": 6}, _out(2))
    a.move(ti - F, F, {"head.nod": 0, "head.tilt": 0}, _in(2))
    a.key(ti + F, {"head.nod": -5.0 * d}, _out(2))
    a.key(ti + 2 * F, {"head.nod": 0}, _in(2))
    # legs: in line with the body until 1 fr before impact, fully up ON the impact frame (slip: they lead)
    l_up, r_up = P["legs_up"]
    if slip:
        a.move(t + 1.5 * F, ti - t - 1.5 * F, {"lleg.swing": -l_up, "rleg.swing": -r_up}, _out(1.5))
    else:
        a.move(ti - F, F, {"lleg.swing": l_up * d, "rleg.swing": r_up * d}, _out(2))
    th = ti + P["legs_hang_fr"] * F
    a.key(th, {"lleg.swing": (l_up + 5) * d, "rleg.swing": (r_up + 4) * d}, SMOOTH)
    a.move(ti + F, th - ti - F, {"legs.raise": 6}, SMOOTH)
    fl, thud = P["legs_flop_fr"] * F, P["legs_thud_fr"] * F
    for leg, t0 in (("lleg", th), ("rleg", th + P["legs_gap_fr"] * F)):
        ch = a.ch[leg + ".swing"]
        ch.key(t0, ch.sample(t0), SMOOTH)
        ch.key(t0 + fl, 0.0, _in(2))                  # thud: on the floor ...
        ch.key(t0 + fl + thud, 0.0, "linear")         # ... held >= 1.25 fr so 24 fps shows it too
        ch.key(t0 + fl + thud + 1.75 * F, P["legs_rest"] * d, _out(2))   # rests slightly lifted (ref 12 %)
        a.event(t0 + fl, "flop", leg=leg)
    a.face(ti + 3 * F, "pain" if d > 0 else "dizzy")
    a.event(ti, "impact", what="body", direction=d)
    end = th + P["legs_gap_fr"] * F + fl + thud + 1.75 * F
    rigid(a, t, end + 2 * F)
    _impact(scene, a, ti, 3.0 * d)
    return end


def trip_fall(a, t, direction=1, scene=None):
    """Trip and fall flat. direction 1 = face-down forward, -1 = onto the back (topple, no slip).
    Timing (fr from t): face swap 0; arms thrust out 0-1.5 (visible 1, 1-fr lag); lean 0-3 (linear to 20 deg,
    7/13/20 per fr), drop 3-5 (ease-in) = IMPACT at 5, feet pivot; 2-deg rebound 6-7; head plants 6; legs stay in
    line with the body until 4 and are fully up (-74/-64) on the impact frame; hang to 10; flop left 10-12,
    right 11-13 (contacts on whole frames), each held on the floor 1.25 fr, then rests 8 deg lifted by ~15; still
    from ~16. Arms land splayed forward beside the head (raise 118/104). Events impact 5, flop 12/13.
    Ref 6B f136-149: lean 137-139, impact 141.5, legs up 141-147, flop 147.5-149, legs 0.5-1 fr apart."""
    return _fall(a, t, 1 if direction >= 0 else -1, scene, slip=False)


def fall_back(a, t, scene=None):
    """Slip onto the back: feet shoot out first on t (legs lead the body by 1.5 fr, the body drops as they go),
    topple back 0.5-5 fr (ease-in), hard stop at 5, legs up in the air, hang 5 fr, flop 1 fr apart, as trip_fall."""
    return _fall(a, t, -1, scene, slip=True)


def death_drop(a, t, scene=None, still=None):
    """Hit, slump, drop dead face-down (feet pivot).
    Timing (fr from t): face swap 0; slump 0-2.5 (lean 22 deg, roll 10, head bowed 32, one arm up, root -0.2:
    the top sinks ~0.5 stud mostly from the lean, ease-out); drop 2.5-4 (90 deg, ease-out power 2.5 = 64/94/100 %
    per half frame, with a 20-deg yaw twist toward the slump side); contact 4; rebound 4 deg 4-5 (~0.15 stud at the
    head end), down 5-6; EXACTLY zero motion from 6 on (spring off for everything until t + still, default
    forever). Events impact 4, dead 6. Ref wQ f312-318: slump 312-314.5, drop 314.5-316, still by 318."""
    cancel(a, t)
    a.set_pivot(t, 3.0)
    s1 = t + P["slump_fr"] * F
    tc = s1 + P["drop_fr"] * F
    a.face(t, "pain")
    a.move(t, s1 - t, {"root.z": P["slump_z"], "torso.pitch": P["slump_pitch"], "torso.roll": 10,
                       "legs.swing": 12}, _out(2))
    # head/arms lag 1 fr, so key them 1 fr early: they land with the body, nothing moves after contact+2
    a.move(t - F, s1 - t, {"head.nod": P["slump_nod"], "head.tilt": 12}, _out(2))
    a.move(t - F, s1 - t, {"rarm.raise": 50, "rarm.swing": 30, "larm.raise": 8}, _out(2))
    yaw = a.value("root.yaw", s1)
    a.move(s1, tc - s1, {"torso.pitch": 90, "torso.roll": 0, "root.z": 0, "legs.swing": 0, "legs.raise": 4,
                         "root.yaw": yaw + P["death_twist"]}, _out(P["drop_pow"]))
    a.move(s1 - F, tc - s1, {"head.nod": -4, "head.tilt": 0, "arms.swing": (-3, -2), "arms.raise": (14, 18)},
           _out(P["drop_pow"]))
    a.key(tc, {"head.nod": 0}, _in(2))
    rb = P["death_rebound"]
    a.key(tc + F, {"torso.pitch": 90 - rb}, _out(2))
    a.key(tc + 2 * F, {"torso.pitch": 90}, _in(2))
    a.face(tc, "dizzy")
    end = tc + 2 * F
    a.event(tc, "impact", what="body", direction=1)
    a.event(end, "dead")
    rigid(a, t, 1e9 if still is None else end + still)
    _impact(scene, a, tc, 3.0)
    return end


# ------------------------------------------------------------------ hits / collapses

def _legs(pitch, roll, wl, wr, sl=0.0, sr=0.0):
    """Leg channels for world leg angles under a hips-pivoted torso: legs counter the torso pitch/roll exactly
    (feet stay put), wl/wr = world outward splay of the left/right leg, sl/sr = extra forward swing."""
    return {"lleg.swing": pitch + sl, "rleg.swing": pitch + sr, "lleg.raise": wl - roll, "rleg.raise": wr + roll}


def hit_react(a, t, side=1, scene=None, hurt=None):
    """Slap/hit reaction, t = contact. side 1 = hit arrives from the actor's right (pushed to its left).
    Timing (fr from t): face swap 0 (event "hit"); body shoved 0.45 stud 0.5-2 while the far leg kicks out (35
    deg) and the near foot stays planted (hips pivot); torso recoils ~32 deg (back + away + twist) 0.5-2.5;
    head (1-fr lag) snaps back ~54 deg, peak 2.5, still back at 3.5; hit-side arm flung back/out (-70/70, below
    the head) 1-2.5; torso swings through upright (~4) into a 20-deg forward hunch (peak 5, ~60 % of the recoil),
    settles to the 14-deg hurt pose by 8; head bows 18 -> 14 so the pain face shows under the hands; hands to the
    face 2.5-5 (+5 % over). Then it never freezes: a 2-swing stagger (roll +7/-5/+3/0 at 11/16/21/26, trapezoid:
    2-3 fr travel, 2-3 fr hold, std springs) and a 1.5-deg crying heave on a 4-fr period for `hurt` s.
    Ref wQ f13.5-24 (contact 13.5-14, head back f15-16.5, torso out f14-16, back f16-18, hunch f18-19, rocking
    f19-24)."""
    cancel(a, t)
    a.set_pivot(t, 1.0)                                # hips
    s = 1 if side >= 0 else -1
    c = t
    a.face(c, "pain")
    a.event(c, "hit", side=s)
    rp, rr, rt = P["hit_recoil"]
    rr, rt = rr * s, rt * s
    # world splay: planted leg (on the push side) tilts in under the moving hips; the other kicks out
    def wsplit(planted, kicked):
        return (planted, kicked) if s > 0 else (kicked, planted)
    legch = ["lleg.swing", "rleg.swing", "lleg.raise", "rleg.raise"]
    a.hold(c + 0.5 * F, ["torso.pitch", "torso.roll", "torso.twist", "root.z"] + legch)
    pose = {"torso.pitch": rp, "torso.roll": rr, "torso.twist": rt, "root.z": -0.2}
    pose.update(_legs(rp, rr, *wsplit(P["hit_plant"], P["hit_kick"])))
    a.key(c + 2.5 * F, pose, _out(2))
    hh, hr = P["hit_hunch"], P["hit_hunch_rest"]
    pose = {"torso.pitch": hh, "torso.roll": 4 * s, "torso.twist": 4 * s, "root.z": -0.1}
    wl, wr = wsplit(-6, 4)
    sl, sr = (-4, 12) if s > 0 else (12, -4)            # the kicked leg is pulled back under
    pose.update(_legs(hh, 4 * s, wl, wr, sl, sr))
    a.key(c + 5 * F, pose, SMOOTH)
    wl, wr = wsplit(-4, 6)
    sl, sr = (-3, 8) if s > 0 else (8, -3)
    rest = {"torso.pitch": hr, "torso.roll": 3 * s, "torso.twist": 2 * s, "root.z": -0.08}
    rest.update(_legs(hr, 3 * s, wl, wr, sl, sr))
    a.key(c + 8 * F, rest, SMOOTH)
    # shove (root has no spring): 0.45 stud in 1.5 fr while the kicked leg is in the air
    rx, ry = _right(a, c)
    x, y = a.value("root.x", c), a.value("root.y", c)
    a.key(c + 0.5 * F, {"root.x": x, "root.y": y}, SMOOTH)
    a.key(c + 2 * F, {"root.x": x - rx * s * P["hit_shove"], "root.y": y - ry * s * P["hit_shove"]}, _out(2))
    # head (1-fr lag: keys at c..c+1.5 show at c+1..c+2.5)
    hn, ht, hl = P["hit_head"]
    a.hold(c, ["head.nod", "head.turn", "head.tilt"])
    a.key(c + 1.5 * F, {"head.nod": hn, "head.turn": ht * s, "head.tilt": hl * s}, _out(2))
    a.key(c + 2.5 * F, {"head.nod": hn + 4, "head.turn": ht * s * 0.95, "head.tilt": hl * s * 0.95}, SMOOTH)
    a.key(c + 4.5 * F, {"head.nod": 18, "head.turn": -8 * s, "head.tilt": 6 * s}, SMOOTH)
    a.key(c + 7.5 * F, {"head.nod": 14, "head.turn": -6 * s, "head.tilt": 4 * s}, SMOOTH)
    # arms (1-fr lag): hit-side arm flung back/out (stays below the head), other out; then both to the face
    hit, far = ("rarm", "larm") if s > 0 else ("larm", "rarm")
    a.hold(c, [g + "." + ch for g in ("larm", "rarm") for ch in ("swing", "raise", "twist")])
    a.key(c + 1 * F, {hit + ".swing": -70, hit + ".raise": 70, far + ".swing": 15, far + ".raise": 45}, _out(2))
    a.key(c + 1.5 * F, {hit + ".swing": -72, hit + ".raise": 72, far + ".swing": 18, far + ".raise": 48}, SMOOTH)
    a.key(c + 4 * F, {"arms.swing": 122, "arms.raise": -30}, SMOOTH)
    a.key(c + 5 * F, {"arms.swing": 128, "arms.raise": -34}, SMOOTH)
    a.key(c + 7 * F, {"arms.swing": 122, "arms.raise": -30}, SMOOTH)
    rigid(a, c, c + 10 * F)
    # stagger (sprung, cancelable): trapezoid keys, legs keep the feet planted, head tilt counters 1 fr later
    prev = 8
    for fr, roll, pitch in P["stagger"]:
        hold = dict(rest)
        hold.update({k: a.value(k, c + prev * F) for k in list(rest) + ["head.tilt"]})
        _soft_key(a, c + (prev + 1) * F, hold)
        pose = dict(rest)
        pose.update({"torso.pitch": pitch, "torso.roll": roll * s})
        wl, wr = wsplit(-4, 6)
        pose.update(_legs(pitch, roll * s, wl, wr, *((-3, 8) if s > 0 else (8, -3))))
        pose["head.tilt"] = 4 * s - 0.6 * roll * s
        _soft_key(a, c + fr * F, pose)
        prev = fr
    hurt = P["hurt"] if hurt is None else hurt
    if hurt > 0:
        _st(a)["loops"].append(dict(kind="heave", t0=c + 8 * F, t1=c + 8 * F + hurt))
    return c + 9 * F


def collapse_sit(a, t, idle=1.5, scene=None):
    """Legs give out: drop to a sit (hips pivot: the butt lands where the hips were).
    Timing (fr from t): face swap 0; legs shoot forward from 0 (visible 1) and the butt lands at 1.5 (R6 geometry
    drops ~1.5 stud; event "sit"/"impact"); torso folds 30 deg (peak 3) with a 0.15 squash, head whips down 40
    (1-fr lag, peak ~3.5): head top ~0.9 stud below rest; rebound: butt leaves the floor 0.22, torso -9 (peak 5),
    head 14 back (peak 5) = ~27 % overshoot of the rebound; settle to a 6-deg hunch by ~8.5; arms flail out then
    hang at the sides. Sitting sway from 9: torso roll +-4.5 deg about the hips (+-0.25 stud at the head) on a
    22-fr flattened sine, head tilt 1.5 fr behind, for `idle` s. Ref wQ f39-65 (legs f39-40.5, head whip
    f41.5-42, overshoot f43.5-44.5 = 27 %, still f48, sway f48+)."""
    cancel(a, t)
    a.set_pivot(t, 1.0)
    st = _st(a)
    tc = t + P["sit_drop_fr"] * F
    a.face(t, "cry")
    sb, sf, sk, sr = -6.0, P["sit_fold"], P["sit_back"], P["sit_rest"]

    def legs(p):          # keep the legs flat on the floor: world leg angle 90 = swing - pitch
        return {"lleg.swing": 90 + p - 1, "rleg.swing": 90 + p + 1}

    pose = {"torso.pitch": sb, "legs.raise": 22, "root.z": 0}
    pose.update(legs(sb))
    a.move(t, tc - t, pose, _out(1.5))
    pose = {"torso.pitch": sf, "root.z": P["sit_squash"]}
    pose.update(legs(sf))
    a.move(tc, 1.5 * F, pose, _out(2))
    pose = {"torso.pitch": sk, "root.z": P["sit_bounce"]}
    pose.update(legs(sk))
    a.key(tc + 3.5 * F, pose, SMOOTH)
    pose = {"torso.pitch": sr, "root.z": 0}
    pose.update(legs(sr))
    a.key(tc + 7 * F, pose, SMOOTH)
    # head (1-fr lag)
    a.move(t - F, F, {"head.nod": -8}, _out(2))
    a.move(tc - 0.5 * F, 1.5 * F, {"head.nod": P["sit_head"]}, _out(2))
    a.key(tc + 2.5 * F, {"head.nod": P["sit_head_over"]}, SMOOTH)
    a.key(tc + 5.5 * F, {"head.nod": 4}, SMOOTH)
    # arms (1-fr lag)
    a.move(t - F, 1.5 * F, {"arms.swing": 25, "arms.raise": 32}, _out(2))
    a.move(tc - 0.5 * F, 1.5 * F, {"arms.swing": 18, "arms.raise": 14}, _out(2))
    a.key(tc + 2 * F, {"arms.swing": 24, "arms.raise": 10}, SMOOTH)
    a.key(tc + 4.5 * F, {"arms.swing": 14, "arms.raise": 18}, SMOOTH)
    end = tc + 7.5 * F
    rigid(a, t, end + F)
    a.event(tc, "sit")
    a.event(tc, "impact", what="butt")
    if idle and idle > 0:
        st["loops"].append(dict(kind="sway", t0=end, t1=end + idle))
    _impact(scene, a, tc, 0.0, beside=1.6, n=3, burst=None)
    return end


# ------------------------------------------------------------------ get up

def get_up(a, t, scene=None):
    """Get up from whatever pose the falls left: face-down, on the back, sitting, or a hurt stand.
    Face-down: push-up 0-3 fr (torso 90 -> 60, arms 62 = hands planted, head up), hold 1; pop up 4-6 with a 0.3
    hop (torso on the "pop" spring: overshoots back, settles ~0.35 s), face -> neutral at 4. On the back: sit up
    0-3, hold 2, then as sitting. Sitting: lean forward and pull the legs under 0-3 (crouch), hold 1, pop up 4-6.
    Hurt stand: straighten 0-3 on the default springs. Cancels staggers/sways, returns the pivot to 0, event "up"."""
    cancel(a, t)
    p = a.value("torso.pitch", t)
    ls = 0.5 * (a.value("lleg.swing", t) + a.value("rleg.swing", t))
    zero = {"torso.pitch": 0, "torso.roll": 0, "torso.twist": 0, "head.nod": 0, "head.turn": 0, "head.tilt": 0,
            "arms.swing": 0, "arms.raise": 0, "arms.twist": 0, "legs.swing": 0, "legs.raise": 0, "legs.twist": 0}
    a.hold(t)

    def pop_up(tt):
        prev = a._spec_at("torso.pitch", tt)
        a.spring_at(tt, "torso", P["stand_spring"])
        a.spring_at(tt + 14 * F, "torso", prev)
        a.hold(tt)
        a.move(tt, 2 * F, zero, SMOOTH)
        a.move(tt, 1.5 * F, {"root.z": P["stand_hop"]}, _out(2))
        a.key(tt + 4 * F, {"root.z": 0}, SMOOTH)
        a.face(tt, "neutral")
        return tt + 2 * F, tt + 14 * F

    if p > 45:                                          # face-down
        a.face(t, "pain")
        a.move(t, 3 * F, {"torso.pitch": P["push_pitch"], "arms.swing": P["push_arms"], "arms.raise": 14,
                          "head.nod": -25, "legs.swing": 0, "legs.raise": 4}, _out(2))
        rigid(a, t, t + 4 * F)
        end, settle = pop_up(t + 4 * F)
    elif p < -45 or ls > 45:
        tt = t
        if p < -45:                                     # on the back: sit up first
            a.face(t, "pain")
            a.move(t, 3 * F, {"torso.pitch": -30, "legs.swing": 60, "legs.raise": 6, "arms.swing": -30,
                              "arms.raise": 12, "head.nod": 18}, _out(2))
            rigid(a, t, t + 5 * F)
            tt = t + 5 * F
        a.hold(tt)                                      # sitting -> crouch -> pop up
        a.move(tt, 3 * F, {"torso.pitch": 30, "legs.swing": 30, "legs.raise": 4, "root.z": -0.5,
                           "arms.swing": 45, "arms.raise": 10, "head.nod": -10, "torso.roll": 0}, _out(2))
        rigid(a, tt, tt + 4 * F)
        end, settle = pop_up(tt + 4 * F)
    else:                                               # hurt stand -> neutral
        zero["root.z"] = 0
        a.move(t, 3 * F, zero, SMOOTH)
        a.face(t + 3 * F, "neutral")
        end, settle = t + 3 * F, t + 10 * F
    a.event(end, "up")
    a.set_pivot(settle, 0.0)
    return end
