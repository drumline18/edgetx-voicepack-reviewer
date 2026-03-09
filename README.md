# Voicepack Reviewer

Small local web app for reviewing generated voice clips.

## What It Does

- Indexes packs from a workspace `SOUNDS/` folder
- Reads matching CSV metadata from a workspace `voices/` folder
- Plays clips in the browser
- Filters by pack, path, search text, and review status
- Stores review notes in browser local storage
- Optionally edits a clip's CSV translation and runs a single-pack synthesis command

## Workspace Layout

The default workspace shape is:

```text
your-workspace/
  SOUNDS/
    fr_ca-sylvie/
      ...wav files...
  voices/
    fr-CA.csv
```

## Run It

```bash
python review_server.py --workspace "R:\aiDev\qc-voicepack"
```

Then open:

```text
http://127.0.0.1:8008/review
```

## Optional Synthesis

If your workspace has a `reviewer.json` file, the app can edit the CSV text for a clip and run a synthesis command.

Example `reviewer.json`:

```json
{
  "packs": {
    "fr_ca-sylvie": {
      "csv": "voices/fr-CA.csv",
      "synth_command": [
        "python",
        "voice-gen.py",
        "voices/fr-CA.csv",
        "fr-CA-Sylvie:DragonHDLatestNeural",
        "fr_ca-sylvie",
        "--rate",
        "0.96",
        "--delay",
        "1"
      ]
    }
  }
}
```

Notes:

- Paths in `reviewer.json` are relative to the workspace root
- The synth command reruns the pack command; your generator should skip already-existing files
- The reviewer deletes the target WAV first so only the edited clip gets regenerated

## Publish It

- Create a fresh GitHub repo
- Push this project by itself
- Point it at your private or local voicepack workspace when you use it
