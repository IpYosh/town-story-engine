# Story pipeline: script to finished "In this world" Short (bounce engine)

This is the template every new video follows. The smallest complete example is `examples/demo/` (script.txt +
plan.json); `python make_video.py demo` renders it. The steps are:

1. Script.
2. Voice + timings.
3. `story.py` (segments).
4. Preview.
5. Fix.
6. Final.
7. Post.

## 0. What every video needs (fixed decisions)

| area | rule |
|---|---|
| animation | Potemer-style spring animation (STYLE.md, ENGINE.md, BOUNCE_ANIMATION_GUIDE.md). Never compromise it. |
| cuts | A cut or camera change at least every 3 s. Hard cuts. A whoosh only when the place changes. |
| scenes | **Every line happens in the place the script names.** School → hallway with lockers and kids. Walking to school → sidewalk with the school behind and a bus passing. Cafeteria → counter, trays, lunch lady. "In the mirror" → bedroom with a real mirror. |
| fullness | Backgrounds are never empty. Extras walk the lanes and stand in groups (moves/crowd.py), set dressing fills every angle. Skip extras only where it makes no sense (alone in a bedroom, at night). |
| captions | ONE word at a time, lowercase. Fredoka Bold, white, thick black outline, soft shadow, pop-in. Cap height 34/540 of the width, baseline 61 % down. No speech bubbles. |
| colour | Vivid but not crunchy: `tools/grade.py` preset `vivid` (v2: slightly brighter, less contrast/saturation than v1). Applied to every frame in post. |
| music | Instrumental only: no sung words. Check a downloaded track with faster-whisper and cut around any vocals. Bed 21 dB under the voice, ducked under speech. |
| sound | Foley on everything visible: footsteps per surface, body falls, cloth, landings. Story accents (sparkle, ding, boing) on the beats. Quality samples only (assets/sfx). **No ambience beds** (street/hallway/park noise reads as hiss): `story_render.py` leaves them out unless `--ambience` is passed. |
| voice | `python make_video.py voice <name>` makes it from script.txt with the voice in settings.json (free Microsoft voice by default; Kokoro offline; ElevenLabs with a key). A recording at `audio/vo_raw.mp3` always wins. |

## 0b. The hook: motion from frame 1 (rule 2026-11-18)

The first 1-2 s must show the rule happening AND be full of motion: the first frames are what stops the swipe.
- The line's action is visible in the first frames, not after a setup (no standing, no slow push-in on a still person).
- Something big and fast happens immediately, and it is **this story's own action** (rule 2026-11-19):
  - Design the hook from the premise. Ask: what is the most eye-catching moment of THIS rule firing? Show that.
    "Every photo makes you fall 10 feet" -> a flash goes off and the kid drops out of frame mid-pose.
    "Followers follow you" -> a flood of kids pours around a corner behind one boy.
  - It does NOT have to be someone running at or past the camera. That is one option among many and must not
    become the default. Don't repeat the previous video's hook action.
  - Other kinds of action: a fall or launch, a transformation at its peak, a crowd surging, an object crashing in,
    a reaction chain (one thing knocks over the next), a sudden reveal, a slam, a collision, a counter exploding.
    Start mid-action at its peak.
  - The test: with the sound off, does the first second make someone stop scrolling, AND hint at the rule?
- Use the strongest camera energy here: a low wide with the action crossing frame, a `kick`/`punch` on the impact,
  a whip or fast follow. One cut inside the first 1.5 s is fine; three static shots are not.
- Sound lands with it from frame 1 (whoosh, impact, sparkle on the rule), on top of the first spoken words.
- Check: export frames 1-12 of the hook segment as a strip. If any of the first 6 frames looks like a still photo,
  restage the hook.

## 0c. Viral hooks: how to design the first 2 seconds

The hook is the most important part of the video. It must stop the swipe in the first frames.

1. **Show the rule's payoff, not its setup.** Start at the most visual moment of the premise, the one that makes
   a viewer think "wait, what?". For example, if the rule were "you earn a coin per step": a kid sprints with
   coins spraying out behind him. (Example only; don't reuse.) **Every video gets its own hook action, invented
   from its premise. Never default to "character runs into or past the camera"; vary it from video to video.**
2. **Motion fills the frame within 6 frames.** Whatever action fits this premise: a fall, a launch, a crowd
   surge, a transformation in progress, a crash, a chain reaction, a reveal. Plus a camera hit on the peak (kick
   or punch).
3. **Close and tight.** Medium or close framing, a low or wide angle with depth, the subject big in frame. No
   establishing wides.
4. **Sound on frame 1.** A whoosh, impact or sparkle under the first spoken words.
5. **It connects instantly.** The action IS the rule from the first sentence, so the narration and the picture
   say the same thing within 1 s.
6. **Fast.** At least two cuts or one continuous fast move in the first 2.5 s. Nothing holds still.

In plan.json, the first beat starts its main action at "w0", in frame and close to the camera. `make_video.py check`
passes the hook if, in the first second, a person moves 2.5+ studs from where they started (run, fall, launch,
crowd surge), a moving prop with a `path` travels 2.5+ studs (crash, thrown object, vehicle), or a body changes
size (girth 0.3+). Otherwise it fails the hook and prints what it measured.

## 0d. Making and keeping new sets

When no set in `core/setinfo.py` or `render/setlib/*.json` fits the line's place, build one:

1. Create `render/setlib/<name>.py` with `build(rng, lk)`. Use the helpers from `sets.py` and `sets_school.py`:
   - `Batch` boxes;
   - `grass_mat` / `concrete_mat` / `asphalt_mat` and `checker_mat`;
   - `text`, `place(model_id, ..., occ=True)` for free-standing props;
   - `cutaway(...)` for indoor walls;
   - `school_bus`.
   Model `render/setlib/north_pole.py` on these. Actors stand around the origin and the camera comes from +y: keep
   that side clear.
2. Write `render/setlib/<name>.json` with use, look, surface, stage, lanes and spots (copy `north_pole.json`).
3. Check every catalogue model with `tools/model_preview.py` before using it, since many are broken.
4. Run `SET=<name> python bounce/run.py bounce/scenes/settest.py --sheet-only --out <tmp>` and look at the 6
   stills: full background, no camera inside props, no empty sky or void.
5. Keep it. It is now in the catalogue for every future video.

Saved sets: `north_pole` (Santa's Workshop, snow, tree, sleigh, reindeer).

## 0e. Characters

`python make_video.py cast` lists every character (picture: `assets/cast_lineup.jpg`). 33 come bundled, in real
catalogue clothing:
- **Kids:** red (Leo), mia, jax, nora, theo, zoe, ben, kai, lily, remy, tess, skye, rosa, milo, ivy, dex.
- **Adults:** mom, dad, dad_rain, teacher, principal, lunchlady, mayor, grandma, doctor, doctor_suit, fogg, gary,
  pizza_guy.
- **Christmas:** santa, mrsclaus, and the elves pip and holly.

To add a character: `python new_character.py` (see CHARACTERS.md).

## 1. Script

Use the `roblox-story-scripts` skill. In the script's beat table, name the **place** of every beat. The place
decides the set (section 3).

## 2. Voice and timings

```
python make_video.py voice <name> --target <seconds>
```

This makes `audio/vo_raw.*` (if there is none yet), tightens pauses, speeds the voice to the target length and force-aligns every word into `timings.json`.

## 3. Staging: `plan.json` (automatic) or a hand-written `story.py`

The normal path is `plan.json`: per beat, give the line, the set, the marks and the actions. `bounce/tools/plan_story.py` turns it into segments, with automatic shots, extras, a bus and sound. Its docstring is the format reference. Hand-write `story.py` only for something the verbs can't do.

### Segments on sets

`SEGMENTS = [(name, t0, t1, set_name, builder), ...]`. Each segment is one place and one beat group (0.9-8 s),
built fresh: actors, moves, shots and extras. Times in builders are absolute video seconds; `L(t)` makes them local.

### Sets (render/sets.py + render/sets_school.py; metadata in core/setinfo.py)

| set | use it for | surface | ambience |
|---|---|---|---|
| `school_hall` | inside school, lockers, between classes, running, fire drill | tile | hallway murmur |
| `school_hall_night` | same hallway after hours (lights off, moonlight, exit signs) | tile | hallway murmur |
| `cafeteria` | lunch, lunch lady, food | tile | hallway murmur |
| `school_front` | walking to school, sidewalk, bus, outside the school, street | concrete | street |
| `driveway` | home: house, front yard, driveway, mornings, family | concrete/grass | suburb |
| `bedroom` | at home inside, mirror, getting ready, alone | wood/carpet | house |
| `park` | park, playground, weekend | grass/path | park |
| `baseplate` / `baseplate_night` | abstract Roblox world, rule explainers | grass | park / night |

- Coordinates are in studs. Actors stay near the origin, inside `setinfo.get(set)["stage"]`. The default camera sits
  on the +y side.
- In `school_front` the road and the school are behind the actors (−y). In `school_hall` the hallway runs along x,
  with lockers at y = ±7.7.
- Indoor sets cut away any wall the camera is behind, so every shot angle works inside.

### Background life (moves/crowd.py)

New plans have top-level `"life": "auto"`. Where lanes or spots exist, the planner tries
five walkers and two bystanders and removes routes too close to the cast or pets.
Beat-level `"life": [0, 0]` keeps a private scene empty. Explicit counts keep manual control.
Check the preview for actual visibility. Extras can be outside a tight shot.

### Following the action (examples/chase/plan.json)

When an object drives a joke, show where it goes before cutting to a speaker.
Use the shared planner for these shots. Custom episode render scripts need to call it
or use `bounce/camera/tracking.py` directly.

- Add a creature to the beat's existing `turkeys` list. Styles include `mouse`, `cat`,
  and coat variants like `cat:#94745e`. Set an id, starting mark, walk path and speed.
- A shot like `{"track":"creature:pip","az":-23,"distance":4.5,"el":7}` travels
  alongside the creature. Use `"track":"prop:soccer_ball"` for a named library prop with
  a path. Give repeated props unique names. The camera holds its angle through turns.
- Add `"reveal":{"at":1.62,"until":2.5,"who":"leo"}` inside that shot to rise to the
  reaction. Leave a moment before the next cut. Times are beat-local seconds or word marks.
  Optional shot controls are `lead` (0 to 0.25 seconds), `lift` (vertical offset in studs)
  and `end_distance` (default 6.5). Keep a clear path for the camera.
- In the beat's actions, use `{"who":"leo","do":"watch","target":"creature:pip","at":0,"until":2.6}`
  to turn the head and shoulders. Avoid overlapping explicit head poses. Use ordinary held
  shots for dialogue between actions. Check the rise visually, especially around doorways.
- Run `python examples/chase/test_tracking.py` for the tests and
  `python bounce/run.py examples/chase/story.py --res 360x640 --samples 5 --out bounce/out/chase_review`
  for the silent demo.

### Actor tracking and appearance

- Use `"track":"actor:kai"` in a shot or `"target":"actor:kai"` in a watch action.
  Two actors can watch each other. Watch uses the underlying pose to avoid feedback.
  Keep both faces visible when staging dialogue. Check the actual frames after baking.
- `{"who":"kai","do":"bald","at":"w4"}` hides all mesh accessories attached to
  the head, including hats or glasses. Use an avatar with hair as its only head accessory.
  Optional `until` restores them. Repeat in later beats where the state persists.
- `{"who":"kai","do":"hold","item":"clippers"}` puts hair clippers in the hand.
  Stage the change of appearance separately. See `examples/chase/reaction.py`.
- A bedroom alone no longer passes the mirror check. Show the reflection explicitly.
  The checker inspects plan entries, so custom drawing scripts may need a documented
  waiver for effects they implement independently. Always review the actual video.

### Manual crowd placement

```python
life(S, walkers=4, groups=2, seed=11, keep_out=(x0, y0, x1, y1))   # helper in story.py
crowd.walkers(S, 0, S.duration, n=8, gait="scurry", speed=7.0)     # fire drill
```

- Walkers use the set's lanes. Front-lane walkers start away from the action and walk away from it, so they never
  block the hero.
- Groups idle at the set's spots: they breathe, look around and gesture.
- Use a different seed per segment.

### Prop library (real props, 2026-11-19)

Never use a coloured box for an object the line names. Real props live in `render/proplib.py` (geometry: chunky,
bevelled, Roblox-style) and `core/propinfo.py` (sizes, which can be held, furniture surfaces per set).

- Place: `"props": [{"prop": "cookie_jar", "on": "dining_table", "x": 2}]` (sits on the table top) or
  `{"prop": "lamp_broken", "name": "lamp", "pos": [x, y, z], "yaw": 25}`. `name` is the word the line uses.
- Hold: `{"who": "leo", "do": "hold", "item": "controller", "at": "w2", "until": "w9"}` puts it in the right hand
  with the classic Roblox tool hold (arm out front). `"arm": "down"` keeps the arm at the side.
- Frame it: a shot `"on": ["leo", "prop:controller"]` or `"on": "prop:night-lights"`. `check` fails a prop the line
  names that is never clearly in frame (PROP).
- Have: controller, mug, knife, soda, toothbrush, ticket, remote, cookie, pizza_slice, homework, tray (hand);
  lamp, lamp_broken, mud, cookie_jar, plates_broken, plate_stack, pizza_box, nest, night_light, homework_desk,
  console (TV + game), skateboard, bike, swing_set, bleachers, stairs (placed).
- Add one: a builder in proplib.py + a size line in propinfo.py, then check it with
  `HANDS=1 python bounce/run.py bounce/scenes/proptest.py --fps 24 --sheet-only` (hand items) or without HANDS (all).
- Keep props off walls by ~0.8 studs (the wall is thick) and above rugs (z 0.1).

### Using the set: actions (2026-11-19)

Characters use the furniture and do the thing the line says, instead of standing in a line-up:

| verb | plan.json | notes |
|---|---|---|
| sit | `{"do": "sit", "on": "chair3"}` | seats in `core/propinfo.py` SEATS: dining_room chair1-5 (behind the table), park bench1-4, school_front bench, bedroom bed (edge); `"floor"`; `"swing1"`/`"swing2"` on a swing_set prop in the beat (hands go up on the chains) |
| stand | `{"do": "stand"}` | gets up from sitting |
| lie / sleep | `{"do": "sleep", "on": "bed"}` or `{"do": "lie", "x", "y", "z", "yaw"}` | on the back; sleep adds the closed-eye `sleep` face and breathing |
| eat | `{"do": "eat", "item": "cookie", "until": "w9"}` | hand to mouth, repeated |
| ride | `{"do": "ride", "to": [x, y], "until": "w9"}` | pedals a library bike that follows him |
| give | `{"do": "give", "to": "mia", "item": "pizza_slice"}` | they turn to each other, the item changes hands |
| hold | `{"do": "hold", "item": "controller"}` | classic Roblox tool hold (see Prop library) |

Also automatic now: everyone in a beat gets a small always-on drift (no statues between actions), and a held
reaction `pose` relaxes back to rest after ~1.6 s unless the next action comes first (`"keep": true` holds it,
`"hold": s` changes the time). New face: `sleep`. Test them with
`SET=dining_room|bedroom|park python bounce/run.py bounce/scenes/actiontest.py --fps 24 --sheet-only`.

### Moving props

`bus_pass(S, t_mid)` drives a school bus along the road behind the action, with its sound. Any converted Roblox
model can be a prop: `S.props.append(dict(kind="model", id=..., pos=..., yaw=..., path=[(t, x, y, yaw), ...]))`.
Preview models with `python bounce/tools/model_preview.py out.png <id> ...`; the catalogue is in
`assets/models/*/model.json`.

### Sound in the story

Only the accents go in the story: `sfx(S, t, "sparkle" | "ding" | "boing" | "rise" | "thud" | "fire_alarm", gain, dur=None)`.

Footsteps, falls, landings, cloth, whooshes at place changes and ambience are automatic (`tools/foley.py`). They
come from the baked events (`step`, `impact`, `land`, `takeoff`, `flop`, `up`, `sit`), the surface under each
actor and the distance to the camera.

### Automatic protections (built in, nothing to write)

- **Cutaways:** inside rooms, any wall (with everything mounted on it) and the ceiling are hidden on frames where
  the camera is behind them. Floors and ceilings run past the walls, so wide shots never see the void.
- **Occluders:** free-standing props (tables, benches, lamps, bins, vending machines; `place(..., occ=True)`) are
  hidden on frames where they stand between the camera and the shot's subject.
- **Extras:** an extra within 5.5 studs of the lens, or inside the view, nearer than the subject and within
  10 studs, is hidden for those frames (`anim._hide_blocking_extras`). Foley skips hidden extras.
- **First frame:** a segment's first shot is clamped to t = 0, so frame 1 never shows the default camera.

### Staging lessons (from the "fall for you" video)

- Mirrors: EEVEE planar reflections did not work here. Do the film trick instead: a side shot as he walks up to
  the mirror, then the reverse shot from inside the mirror (camera behind the cut-away wall, he points at us).
- Counters and tables hide people behind them. Put the lunch lady in front of the serving line.
- A slide or a run toward a low camera fills the lens. Shoot slides from the side (az ~100).
- Moving vehicles: time a pass for shots whose camera is on the +y side; never during a high wide shot that
  hangs over the road.
- Pick props with `tools/model_preview.py`. Many catalogue "rooms" are closed boxes, so build interiors.

### v3 rules (review 2026-11-18): apply to every video

- **Roblox clothing:** actors render from `assets/avatars_classic/<name>` (real catalogue shirts/pants, built by
  `tools/classic_cast.py`) when it exists; painted outfits only as a fallback (`PAINTED=1` forces them).
  New cast members get classic clothing too.
- **Textured ground:** lawns, sidewalks and roads use `sets.grass_mat / concrete_mat / asphalt_mat` (CC0 ambientCG
  textures in `assets/textures`, tinted to Roblox greens and greys). Never flat noise for ground.
- **Collisions:** run `S.collisions()` on every segment before rendering and fix every pair it reports. Falls need
  their body length (~5 studs) clear in the fall direction. Side-by-side falls need about 5 studs between them.
  Someone helping a fallen person stands ~6 studs from the faller's start mark.
- **Vehicles:** use the procedural `school_bus()` (sets_school), not catalogue vehicle models (they render broken).
  Before using any other catalogue model, check it with `tools/model_preview.py`.
- **Signs:** keep window sills, trims and other boxes out of the area in front of text.
- **Dark scenes:** night looks must keep faces readable (hall_night: ambient 0.9, lights 0.4).
- **Sound balance:** effects calibrated to peak about 5 dB over the voice RMS. Footsteps are light (walk 0.14), the
  music bed is 21 dB under the voice, ambience 26-34 dB under. Effects support the voice and never compete with it.

### Plan features added for cold_turkey (2026-11-18)

- **Turkeys / creatures:** `"turkeys": [{"id", "at": [x, y, yaw] | actor, "walk": [["w4", x, y]], "speed",
  "pecks": ["w9"], "z", "trail": actor}]`. Verbs `turkey` (the person poofs into it) and `unturkey` (they pop back).
  `trail` glues the creature to an actor's path, which is how the hook's poof-mid-sprint works.
- **Spot shots:** `"on": {"x", "y", "yaw"}` frames a place or creature (an invisible stand-in). Spot shots are never
  "close".
- **Box props:** `"props": [{"pos", "size", "color"}]` (pizza box, mug, homework).
- **`loop` verb:** a repeated arm motion (sharpening, stirring).
- **Moving props hide per frame** whenever they would block the lens or the subject (`sets.MOVERS`), like extras.
- **Extras never wear a cast member's avatar.**
- **Saved sets now:** north_pole, dining_room (Thanksgiving table with the ham). The bedroom has a beanbag.

### Follower crowds (followers video, 2026-11-18)

`"followers": [{"leader": "jax", "n": 28, "cols": 4, "gap": 2.2, "back": 2.6, "row": 2.3, "gait": "walk"|"run",
"appear": "w13", "appear_step": 0.03, "leave": "w14", "leave_step": 0.07, "loop": "scrub", "loop_at": "w5"}]`.

- A block of extras stands behind the leader. They walk where he walks, pop in on a cue (`appear`), copy an action
  (`loop`), or turn around one by one and leave (`leave`).
- Keep n at 40 or fewer per beat (render time). A high wide shot sells "hundreds".
- Pigeons: a turkey with `"style": "pigeon", "scale": 0.35`.

### Translated versions (dubs)

1. Make `bounce/clips/<name>_<lang>/beats_<lang>.json`: a list with the translation of every plan.json beat, in the
   same order. Translate per beat. Keep it tight, because Spanish runs about 25 % longer when spoken.
2. Record the translated narration (same narrator) to `audio/vo_raw.mp3`, or let `make_video.py dub` make it.
3. Run `python bounce/tools/dub.py bounce/clips/<name> bounce/clips/<name>_<lang> --lang es --retime --target <s>`.
   This tightens pauses, applies a mild speed-up, times every word with faster-whisper, and re-stages the plan on
   the new words (every "wN" maps to the matching translated word).
4. Run `python make_video.py check` and then `final` on the new clip. Captions come out in the new language
   (Fredoka covers accents, and ¿ ¡ are stripped).

Without `--retime`, dub.py keeps the original frames and squeezes the dub into the original cuts. Only use that when
the translation runs within about 15 % of the original length.

### selfie_pound additions (2026-11-18)

- **No phasing (rule):** nothing may pop in or out mid-shot. Extras, occluding props and moving creatures that
  would block a shot are hidden for that WHOLE shot, so changes only happen on cuts (`fr["cut"]` in the bake,
  `sets.precompute_shot_hides`). Story-driven pop-ins (poofs, appear) still use a sparkle so they read as magic.
- **Line of sight:** every plan shot checks whether another cast member stands between the lens and the subject
  and rotates the angle (+-45, +-90, +-135 degrees) until it's clear. Facing pairs never show the back of a head.
- **Verbs:**
  - `sink` (`to` depth in studs, or `by`): heavy characters sink into the floor. A 4th value in `place` starts them
    already sunk.
  - `selfie` (arm up, flash, shutter; `sink` per snap).
  - `photo` (camera to the eye, flash; the `target` rises by `lift`).
- **Characters:** 26 in catalogue clothing. New this video: remy, tess, skye, rosa, milo, ivy, dex. Milo, ivy and dex
  also join the crowd pool. Reuse a few familiar faces per video, but give every new story its own leads.

### Hand props and belly (2026-11-18)

- `selfie` puts a phone in the right hand around the snap. `photo` does the same with a camera. Use
  `{"do": "hold", "item": "phone"|"camera", "at", "until"}` to keep one in hand for a whole beat.
  These come from the bake's `held` field and are built in blender_render.
- Belly: `sink` also sets a girth (sink depth / 2.6, so full at 2.6 studs), and the renderer widens a copy of the
  torso (same shirt texture) to match. It slims back down as the character rises. Limbs and head are untouched.

- **Holes (rule):** nobody may go into the floor invisibly. Anyone below floor level stands in a visible pit
  (a dark hole and cracked chunks around the rim). It follows them and grows with depth.

### Cooties kit: bugs, flying, new verbs, sets (2026-11-19)

Built for the "cooties" video; reusable for any creature or transformation premise.

- **Bug stages on a person** (rendered on their own body): `{"who": "lily", "do": "bug", "to": 1|2|3, "dur"}`.
  0-1: green spots climb from the left arm over the torso and legs to the head (over `dur`, default 0.9 s);
  2: antennae pop out; 3: buzzing wings. `{"do": "cure"}` clears everything at once (sparkle) and lands a flyer.
  Start a beat already infected with `"bugs": {"lily": 2}`.
- **Flying:** `{"do": "fly", "h": 5}` hovers at that height with a buzz bob; `{"do": "land"}`. Start a beat in
  the air with `"flying": {"fogg": 5}`. Pair with bug stage 3 for wings.
- **Bug creatures** (`render/creatures.py`), through the turkey system (`"turkeys": [...]` + `turkey`/`unturkey`
  verbs to poof a person into one and back): styles `beetle` (`"beetle:#ef4444"` = wearing a cap in that colour),
  `ladybug` (`"ladybug:sash"` = the mayor), `firefly` (glowing tail, flapping wings; use `"z"` or `"hover"`),
  `cootie` (small bug; scale 0.3-0.5 for swarms), `queen` (the Cootie Queen, scale 3.5-4.5). Extra keys:
  `"z_keys": [["w3", -14], ["w5", 0]]` (rise out of the ground / dive), `"scale_keys": [["w9", 1], ["w11", 0.2]]`
  (shrink / grow), `"hover": 0.3` (bob). Wings flap automatically.
- **New verbs:** `hug` (`"to"`), `high_five` (`"to"`, slap + sparkle), `draw` (`"on"` a person, marker in hand,
  small circles; pair with `cure` on the target), `scoop` (`"target"`: lifts a person into his arms).
- **New props:** marker, pool_noodle, oven_mitt, mailbag (hand); microphone, soccer_ball, cereal_bowl, wedding_arch,
  rocking_chair, shelf_photo, sandbox, slide, jungle_gym, exam_bed, medical_cabinet (placed).
- **New sets:** `playground` (night by default; sandbox at (0, -10) right behind the stage, slide, jungle gym,
  swings, fence, lamps; `"look": "day"` for daytime) and `doctor_office` (exam bed, cabinet, eye and height charts).
- **New cast:** grandma, doctor, fogg (Mr. Fogg the mailman).
- **Checks:** `picture_words.json` knows spots, antennae, wings, beetle, ladybug, firefly, bug/cooties, queen,
  marker, draw, high-five, fly, sandbox, doctor, wedding, noodles, mitts, tv, announcements, soccer, breakfast.
- **Tests:** `python bounce/run.py bounce/scenes/bugtest.py --fps 24 --sheet-only` (stages + every bug);
  `ONLY=marker,sandbox python bounce/run.py bounce/scenes/proptest.py --fps 24 --sheet-only` (any props).

### Maze kit: maze sets, the Gatekeeper, moving walls (2026-11-20)

Built for "the maze". Shared pieces live in `render/maze_kit.py` (36-stud block-stone
walls with ivy, a real random grid maze, lanterns, moon fills, houses, the tiny door wall).
- **Sets** (all saved in `render/setlib/`):
  - `maze_gate`: the town plaza at the great gate. Start line at y -6. Looks day, `dusk`, night.
  - `maze_hall`: a long hall along y, 20 wide, with corners at left y -36..-24 and right y 20..32. Night by default.
    The side walls are cutaways.
  - `maze_deadend`: the hall stops at the outer wall, which holds the tiny door and a NO RUNNING plaque.
  - `maze_exit`: outside the wall at sunrise (dusk look), with a pizza shop. Its open window at x 11..17 shows a
    person standing at (14, -3.6).
  - `maze_aerial`: the town ringed by the maze.
  - `map_room`: desk (`"on": "desk"`), seat `chair`, map stacks.
- **New look** `dusk`: an orange-pink sky and a low warm sun (LOOKS in sets.py). Any look can now set `sky` and
  `clouds` colour stops.
- **The Gatekeeper**: creature style `gatekeeper[:reach|:wide][:red]` in a beat's `turkeys`.
  - Use scale 3.2, which makes it about 23 studs tall and fits a 20-wide hall. At scale 4 its arms vanish into the
    walls.
  - To change pose or eye colour, swap variants with show/hide.
  - `walk` moves it; `pecks` makes it lean down (the sniff).
  - Frame it with spot shots (`"on": {"x", "y"}`) or on the kid with the giant behind. Never use `wide` on the
    giant box from the side: the camera ends up inside a wall.
- **Props**:
  - `maze_door`: a gate leaf. It slides from x ±10.6 to ±3.7 at y -15.5.
  - `maze_slab`: a moving wall segment.
  - `door_leaf`: hinged at its x 0 edge. Swing it with a path yaw of -100.
  - The rest: `statue_broken`, `puddle`, `fallen_slab`, `map_paper` (hand), `map_stack`, `map_pile`,
    `pizza_box_open` (hand), `finish_ribbon`.
  - Every prop takes a `path` of `[t, x, y, yaw, z, pitch]`. Use it for throws, slides and swings.
- **Verb** `rock_race`: `{"to": [x, y], "dur": 3}`. The person sits in a rocking chair that rocks itself along.
- **Aerial**: add a beat `"frames": [{"name": "maze_ring", "pos": [0, 0, 0], "size": [470, 470, 36]}]`. It is an
  invisible framing box. Shoot it with `{"on": "prop:maze_ring", "size": "wide", "height": "top"}`.
- **Cast**: `gary` (long grey beard) and `pizza_guy` (red cap, beard).
- **Test**: `python bounce/run.py bounce/scenes/gktest.py ...` renders the Gatekeeper.

## 4. Render

```
python bounce/tools/story_render.py bounce/clips/<name> --res 540x960 --samples 8 --jobs 4         # preview
python bounce/tools/story_render.py bounce/clips/<name> --res 1080x1920 --samples 32 --quality final --jobs 3
python bounce/tools/story_render.py bounce/clips/<name> --only-post        # re-grade / re-caption / re-mix only
```

Steps, in order:

1. Reuse matching shots and draw the others in parallel.
2. Put the frames in order and collect the sound effects.
3. Apply color and one-word captions together, saving each finished frame once.
4. Mix the voice, music and effects.
5. Write `out.mp4` and the full episode contact sheets.

The raw segment frames stay in `segs/` without grading or captions, so the look and the captions can change without
re-rendering.

### Faster revisions

The usual `make_video.py preview` and `final` commands keep a small
`render-cache.json` next to each shot's frames. A repeat checks the baked animation,
visual assets, drawing code, Blender executable, settings and frame contents.
Missing or changed frames trigger a redraw of that shot. Switching preview to final
also redraws the shots. Only the most recent version lives in each segment folder.
Use `--force-render` after changing external resources the project cannot track.
Use `post` for a sound or caption edit when the pictures and timing are already correct.
The individual debugging plots and sheets are still available through `bounce/run.py`
without `--segment`.

For custom Blender episodes with one baked JSON per shot, use `tools/draw_shots.py`
from this folder. It draws two shots at a time. Set `--jobs 1` if memory is tight.
Use separate preview and final output folders. The example below matches the specific
full-HD settings used for Up Top. For standard final quality leave off the last three options.

```
python tools/draw_shots.py clips/<name>/first.json clips/<name>/hall.json --out clips/<name>/drawn --quality preview --samples 3 --dof -1
```

Read frames from `drawn/first/frames/0001.png` and `drawn/hall/frames/0001.png`.
Keep the episode's checks and final sound and caption edit. Split long sequences
at independent cuts so an interruption costs at most the in-progress shots.

For episodes using the custom 3D stage, reuse the shot loop in
`clips/one_more_dance/draw.py`. On Windows it can draw four independent shots at
once for long runs with at least four logical processors and 5 GiB of free memory.
Use `--jobs 2` to leave the PC more responsive. Keep the chosen width and shutter samples. Use
`--redo` with the start frames of edited shots, or `--force` after changing shared
scenery. This separate local workflow checks saved video dimensions, speed and length.
For remote rendering, see the [Colab instructions](../cloud/README.md).

## 5. Check before delivering

**The picture shows what the line says (rule 2026-11-19).** Every object, place and action a line names is on
screen in that line's shots, used the way the line says: the controller is in his hand, he is on the swing, the bike
goes down the stairs. A stand-in (a coloured box, the wrong place, a generic fall, someone standing with arms out)
does not count. Crowd sizes are the exception: "three thousand" only needs to look like a lot. Background:
the review of earlier videos.

`python make_video.py check <name>` now enforces it, together with the camera and collision problems from that review:

| tag | what it means | fix |
|---|---|---|
| PICTURE | the line names a word from `core/picture_words.json` and the beat stages none of its evidence | stage it (set, named prop, `hold` item, verb, face, creature); if it can't be built, rewrite the line BEFORE voicing. A beat may waive a word with `"not_shown": {"word": "why"}` (e.g. "the remote went missing"); every waiver is printed for the user |
| BACK | the subject's face is turned more than 80 deg from the lens | turn the subject toward the camera or move the camera (`waz` in front of the face) |
| BLOCK | a cast member or a box prop is between the lens and a subject | move the camera or the blocker |
| INSIDE | the camera is inside a body or prop | move the camera |
| EDGE / TINY | head out of frame or at the edge / subject under 12 % of the frame height | tighter size, recentre |
| CLIP | extras, crowd members or creatures pass through someone | spread the crowd (`gap`, `row`), move the creature |

Name props in `plan.json` (`"name": "lamp"`) so the check can see them; a named plain box is reported as a
placeholder. `preview` also runs `tools/frame_qc.py`, which flags frames that are almost one flat colour (the camera
inside a wall or counter). Then:

- Look at the contact sheets (`sheet_*.jpg`). Check that every shot shows the place the line names, that extras
  never block the hero, that no camera sits inside a wall or prop, and that the bus and other moving props read.
- Check `sfx.json` and `amb.json` exist. Run `ffprobe` on `out.mp4` and confirm 1080x1920, 24 fps, the right
  duration and an audio stream.
- You cannot hear the audio: say so, and list what was placed.

## 6. Assets added for this pipeline

| path | what |
|---|---|
| `assets/sfx/` | 141 sounds: CC0 Kenney packs and BigSoundBank. See `LICENSES.md`; rebuild with `tools/build_sfx_lib.py`. |
| `assets/fonts/Fredoka-var.ttf` | Caption font (OFL, Google Fonts). |
| `bounce/clips/<name>/audio/music.(wav|mp3)` | Optional. Your own instrumental. Without one, a soft synth bed is made automatically. |

## 7. Translated versions (dubs)

A dub reuses the finished clip's staging and its music (never regenerate the music). Make `bounce/clips/<name>_es/`
with `beats_es.json`: `{"source": "<name>", "lang": "es", "signs": {"3 DAYS": "3 DÍAS"}, "beats": [one translated line
per source beat]}`. Put the same narrator's translated voice at `audio/vo_raw.mp3` (or pick a voice that speaks that language in
settings.json, e.g. edge `es-MX-JorgeNeural`; dubs also need `pip install faster-whisper`), then:

    python make_video.py dub <name>_es      # tidy voice, align words (faster-whisper), stretch the staging per beat
    python make_video.py check <name>_es    # stretched beats can break the 3 s shot limit or end a hug early: fix in
    python make_video.py final <name>_es    # <name>_es/plan.json (a copy; the source stays as it was)

Captions come from `captions.json` (the spoken language); `timings.json` keeps the source words so every `wN` still
lands in its beat. Spanish runs ~15 % longer than English: expect the 1.25x speed cap.
