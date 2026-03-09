# Voicepack Reviewer

Small local web app for reviewing generated voice clips.

## What It Does

- Indexes packs from a workspace `SOUNDS/` folder
- Reads matching CSV metadata from a workspace `voices/` folder
- Plays clips in the browser
- Filters by pack, path, search text, and review status
- Stores review notes in browser local storage
- Creates a brand new pack by duplicating an existing one
- Optionally edits a clip's CSV translation and runs a single-pack synthesis command
- Can trigger full-pack generation from the UI when synthesis is configured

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

If the required environment variables are missing, the review UI stays visible but the synthesis controls are hidden.

Example `reviewer.json`:

```json
{
  "packs": {
    "fr_ca-sylvie": {
      "csv": "voices/fr-CA.csv",
      "required_env": [
        "COGNITIVE_SERVICE_API_KEY",
        "SERVICE_REGION"
      ],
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
- `required_env` is optional; use it when synthesis depends on credentials or local tools
- The synth command reruns the pack command; your generator should skip already-existing files
- The reviewer deletes the target WAV first so only the edited clip gets regenerated

## Creating A New Pack

Use the `Create New Pack` section in the sidebar to duplicate an existing pack.

This will:

- copy the source CSV to a new CSV path
- create a new pack entry in `reviewer.json`
- create an empty `SOUNDS/<new-pack>/` folder
- clone the source synth command, replacing the pack id and CSV path
- optionally replace the voice if you enter a new one

That gives you a starting point for a brand new language, accent variant, or alternate voice.

## Generate Entire Pack

When the selected pack has a valid `synth_command` and all `required_env` variables are present, the sidebar shows a `Generate Entire Pack` action.

Use it to build the initial audio set for a newly duplicated pack, or to fill in any missing clips after editing.

## Publish It

- Create a fresh GitHub repo
- Push this project by itself
- Point it at your private or local voicepack workspace when you use it
