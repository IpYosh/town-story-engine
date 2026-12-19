# Town Story Engine

A community fork of [Town Story Engine by CocajolaOffical](https://github.com/CocajolaOffical/town-story-engine). The original engine, bundled cast and story workflow come from that project. The [original MIT license](LICENSE) is preserved.

This edition adds Codex instructions, more characters and sets, camera tracking, reuse of completed shots, and tests for animation and rendering.

Make vertical animated shorts with blocky characters, one-word captions, narration and sound effects. Python plans the shots and Blender draws them.

![Character lineup](assets/cast_lineup.jpg)

## Try the demo

1. Extract the ZIP or clone this repository. Open a terminal in the folder containing this file.
2. Start with Python 3.12. Run the setup check below. The second command tries to install missing tools and packages, including FFmpeg and Blender. Follow any remaining installation prompts and repeat the check.
3. Run the demo. The default Edge voice sends the script to an online speech service. No API key is needed for the demo.

```sh
python setup_check.py
python setup_check.py --fix
python make_video.py demo
```

Look for `bounce/clips/demo/out.mp4`. If you use Codex or Claude Code, you can also open this folder and ask it to set up the engine and run the demo.

## Make your own short

```sh
python make_video.py cast
python make_video.py new first_story --text "In this town, every door leads to school."
```

Edit `bounce/clips/first_story/plan.json` to match your script. Use the [demo plan](examples/demo/plan.json) and [staging guide](bounce/STORY_PIPELINE.md) as references.

```sh
python make_video.py voice first_story --target 30
python make_video.py check first_story
python make_video.py preview first_story
python make_video.py final first_story
```

Resolve any issues reported by the check before drawing the preview. Review the preview before making the full video. Both versions use the same output path.

## Folder guide

| Folder | Contents |
| --- | --- |
| `bounce/` | Animation, camera work, sets, video tools and local clip output |
| `assets/` | Cast, models, textures, fonts and sounds. Keep the bundled cache for offline assets. |
| `avatars/`, `avatars_classic/`, `rbx/`, `blender/`, `tools/` | [Character building](CHARACTERS.md) and asset tools |
| `audio_tools/` | Narration and mixing |
| `examples/` | Demo, chase and gaze examples |
| `config/`, `qa/` | Episode defaults and video checks |

## Before sharing your own copy

Setup creates local `settings.json` and `keys.env` from the example files. Keep credentials out of the examples. Git ignores private settings and clip output, but manually zipping your working folder includes ignored files.

## License

The code and docs are MIT licensed (see [LICENSE](LICENSE)): use them, change them, make money with your videos.
Included third-party assets keep their own terms: Roblox avatar items and models belong to Roblox and their
creators (bundled so the tool works out of the box; use them under Roblox's terms); sound effects are from Kenney
(CC0) and BigSoundBank (free, don't resell the raw sounds), see `assets/sfx/LICENSES.md`; ground textures are
ambientCG (CC0); fonts Fredoka and Montserrat are SIL Open Font License. Not affiliated with Roblox.
