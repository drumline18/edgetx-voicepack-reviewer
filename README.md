# Voicepack Reviewer

Local web app for generating, reviewing, and refining voicepacks from CSV-driven prompt lists.

## What It Does

- Opens packs from a workspace with `SOUNDS/` and `voices/`
- Shows the exact CSV text used for each clip
- Plays generated WAV files in the browser
- Lets you duplicate an existing pack to start a new language or accent
- Lets you save CSV edits before audio exists
- Regenerates one clip or an entire pack when synthesis is configured
- Hides generation controls automatically when required env vars are missing

## Quick Start

If you already have a workspace with a generator and CSV files:

```bash
python review_server.py --workspace "R:\aiDev\qc-voicepack"
```

Then open:

```text
http://127.0.0.1:8008/review
```

## Workspace Shape

The reviewer expects a workspace like this:

```text
your-workspace/
  SOUNDS/
    fr_ca-sylvie/
      ...wav files...
  voices/
    fr-CA.csv
  reviewer.json         # optional, enables generation features
```

## Fast Tutorial

This is the shortest path from nothing to a usable custom voicepack.

### 1. Point The App At Your Workspace

Run:

```bash
python review_server.py --workspace "R:\path\to\your-workspace"
```

Open the reviewer in your browser and confirm your existing packs appear in the sidebar.

### 2. Duplicate A Base Pack

In the sidebar:

- open `Create New Pack`
- choose a source pack to copy
- enter a new pack id, like `fr_ca_custom`
- enter a display name
- choose a new CSV path, like `voices/fr-CA-custom.csv`
- optionally enter a different voice name
- click `Create Pack`

This gives you:

- a copied CSV file you can start editing immediately
- a new empty `SOUNDS/<pack>/` folder
- a new pack entry in `reviewer.json`

### 3. Generate The First Full Pack

If synthesis is configured, click `Generate Entire Pack`.

Use this when:

- you just created a new pack
- you want the first full audio pass quickly
- you want to fill in missing clips after a larger text edit

If the button is disabled or hidden, the app is telling you that the current pack is missing synthesis config or required env vars.

### 4. Review Clips Quickly

Once audio exists, use the main review flow:

- click a clip in the list
- listen to it
- mark it `Approved` or `Needs work`
- use search and path filters to focus on problem areas

Helpful shortcuts:

- `Space` play/pause
- `J` next clip
- `K` previous clip
- `1` pending
- `2` approved
- `3` needs work

### 5. Edit Bad Lines

When a clip sounds wrong:

- select the clip
- change the text in `AI Reads This Text`
- click `Save Text` if you only want to update the CSV
- click `Save + Resynthesize` if you want a new WAV right away

This is the fastest loop for pronunciation fixes, localized wording, and replacing phrases that your TTS engine pronounces badly.

### 6. Repeat Until The Pack Feels Right

Typical workflow:

- generate full pack
- review only the rough clips
- rewrite the bad lines
- resynthesize only those clips
- do one final pass on the radio or in the browser

For most projects, this is much faster than repeatedly rebuilding everything from scratch.

## How Generation Is Enabled

Generation features come from `reviewer.json` in your workspace.

### Azure Example

If you are using Azure Speech, your setup usually looks like this:

1. Create an Azure Speech resource
2. Put your credentials in env vars or a `.env` file used by your generator
3. Add `required_env` to `reviewer.json` so the reviewer only shows generation when credentials are available

Example `.env`:

```env
COGNITIVE_SERVICE_API_KEY=your-key-here
SERVICE_REGION=canadacentral
```

Example `reviewer.json` for Azure:

Example:

```json
{
  "packs": {
    "fr_ca-sylvie": {
      "name": "Quebec French Sylvie",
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

- `csv` is relative to the workspace root
- `synth_command` is run from the workspace root
- `required_env` is optional, but useful for Azure keys, regions, or other generator requirements
- if required env vars are missing, review still works but generation controls stay hidden
- single-clip regeneration works by deleting that clip's WAV first, then rerunning the pack command

## When To Use Each Action

- `Create Pack` - start a new language, accent, or voice variant from an existing one
- `Generate Entire Pack` - first build or bulk fill missing clips
- `Save Text` - update the CSV without generating audio yet
- `Save + Resynthesize` - regenerate the current clip immediately

## Tips For Fast Results

- Start from the closest existing language pack instead of building from zero
- Do a full generation once, then switch to single-clip fixes
- Rewrite hard-to-pronounce phrases instead of forcing awkward originals
- Use the review notes to keep track of recurring pronunciation problems
- Test the final pack on the target device, not just in the browser

## Publishing The Reviewer

This repo is just the tool. Your actual voicepack workspace can stay somewhere else.

- keep this repo public if you want to share the reviewer
- keep your voicepack workspace private or local if needed
- run the reviewer against any compatible workspace path
