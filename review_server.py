#!/usr/bin/env python3
import argparse
import csv
import json
import os
import posixpath
import subprocess
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


APP_ROOT = Path(__file__).resolve().parent
REVIEW_DIR = APP_ROOT / "review"


def normalize_clip_id(path_part: str, filename: str) -> str:
    return f"{path_part}/{filename}" if path_part else filename


def clone_value(value, source_csv: str, new_csv: str):
    if isinstance(value, str):
        return value.replace(source_csv, new_csv)
    if isinstance(value, list):
        return [clone_value(item, source_csv, new_csv) for item in value]
    if isinstance(value, dict):
        return {
            key: clone_value(item, source_csv, new_csv)
            for key, item in value.items()
        }
    return value


class ReviewWorkspace:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.sounds_dir = self.root / "SOUNDS"
        self.voices_dir = self.root / "voices"
        self.config = self._load_config()

    def _load_config(self) -> dict:
        config_path = self.root / "reviewer.json"
        if not config_path.exists():
            return {"packs": {}}
        return json.loads(config_path.read_text(encoding="utf-8"))

    def pack_configs(self) -> dict:
        return self.config.get("packs", {})

    def save_config(self) -> None:
        config_path = self.root / "reviewer.json"
        config_path.write_text(json.dumps(self.config, indent=2) + "\n", encoding="utf-8")

    def missing_env_for_pack(self, pack_id: str) -> list[str]:
        config = self.pack_configs().get(pack_id, {})
        required_env = config.get("required_env", [])
        return [name for name in required_env if not os.environ.get(name)]

    def can_synthesize_pack(self, pack_id: str) -> bool:
        config = self.pack_configs().get(pack_id, {})
        command = config.get("synth_command")
        return bool(command) and not self.missing_env_for_pack(pack_id)

    def discover_packs(self) -> list[dict]:
        packs = []
        pack_ids = set(self.pack_configs().keys())
        if self.sounds_dir.exists():
            pack_ids.update(path.name for path in self.sounds_dir.iterdir() if path.is_dir())

        for pack_id in sorted(pack_ids):
            pack_dir = self.sounds_dir / pack_id
            wav_count = sum(1 for _ in pack_dir.rglob("*.wav")) if pack_dir.exists() else 0
            config = self.pack_configs().get(pack_id, {})
            packs.append(
                {
                    "id": pack_id,
                    "name": config.get("name", pack_id),
                    "wavCount": wav_count,
                    "hasAudio": pack_dir.exists(),
                    "canSynthesize": self.can_synthesize_pack(pack_id),
                    "missingEnv": self.missing_env_for_pack(pack_id),
                }
            )
        return packs

    def infer_csv_for_pack(self, pack_id: str) -> Path | None:
        config = self.pack_configs().get(pack_id, {})
        csv_rel = config.get("csv")
        if csv_rel:
            candidate = (self.root / csv_rel).resolve()
            if candidate.exists():
                return candidate

        direct = self.voices_dir / f"{pack_id}.csv"
        if direct.exists():
            return direct

        aliases = {
            "fr_ca-sylvie": "fr-CA.csv",
            "fr": "fr-FR.csv",
        }
        alias = aliases.get(pack_id)
        if alias:
            candidate = self.voices_dir / alias
            if candidate.exists():
                return candidate
        return None

    def pack_output_path(self, pack_id: str, path_part: str, filename: str) -> Path:
        pack_root = self.sounds_dir / pack_id
        return pack_root / path_part / filename if path_part else pack_root / filename

    def build_clip_index(self, pack_id: str) -> dict:
        csv_path = self.infer_csv_for_pack(pack_id)
        sound_root = self.sounds_dir / pack_id
        clips = []

        if not sound_root.exists() and not (csv_path and csv_path.exists()):
            return {"pack": pack_id, "csv": None, "clips": [], "missingPack": True}

        if csv_path and csv_path.exists():
            with csv_path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                for row in reader:
                    filename = (row.get("Filename") or "").strip()
                    if not filename:
                        continue
                    path_part = (row.get("Path") or "").strip()
                    rel_dir = posixpath.join(pack_id, path_part.replace("\\", "/")) if path_part else pack_id
                    rel_path = posixpath.join(rel_dir, filename)
                    file_path = self.sounds_dir / rel_path
                    clips.append(
                        {
                            "id": normalize_clip_id(path_part, filename),
                            "stringId": (row.get("String ID") or "").strip(),
                            "source": (row.get("Source text") or "").strip(),
                            "translation": (row.get("Translation") or "").strip(),
                            "context": (row.get("Context") or "").strip(),
                            "path": path_part,
                            "filename": filename,
                            "url": f"/audio/{rel_path}",
                            "exists": file_path.exists(),
                            "canEdit": csv_path is not None,
                            "canSynthesize": self.can_synthesize_pack(pack_id),
                            "missingEnv": self.missing_env_for_pack(pack_id),
                        }
                    )
        else:
            for file_path in sorted(sound_root.rglob("*.wav")):
                rel_path = file_path.relative_to(self.sounds_dir).as_posix()
                path_part = file_path.parent.relative_to(sound_root).as_posix()
                if path_part == ".":
                    path_part = ""
                clips.append(
                    {
                        "id": normalize_clip_id(path_part, file_path.name),
                        "stringId": "",
                        "source": "",
                        "translation": "",
                        "context": "",
                        "path": path_part,
                        "filename": file_path.name,
                        "url": f"/audio/{rel_path}",
                        "exists": True,
                        "canEdit": False,
                        "canSynthesize": False,
                        "missingEnv": [],
                    }
                )

        return {
            "pack": pack_id,
            "csv": csv_path.name if csv_path else None,
            "clips": clips,
            "missingPack": False,
        }

    def update_clip_translation(self, pack_id: str, clip_id: str, translation: str) -> Path:
        csv_path = self.infer_csv_for_pack(pack_id)
        if not csv_path:
            raise FileNotFoundError(f"No CSV found for pack '{pack_id}'")

        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            fieldnames = reader.fieldnames
            rows = list(reader)

        if not fieldnames:
            raise ValueError(f"CSV '{csv_path.name}' is missing headers")

        updated_row = None
        for row in rows:
            filename = (row.get("Filename") or "").strip()
            path_part = (row.get("Path") or "").strip()
            if normalize_clip_id(path_part, filename) == clip_id:
                row["Translation"] = translation
                updated_row = row
                break

        if updated_row is None:
            raise FileNotFoundError(f"Clip '{clip_id}' not found in {csv_path.name}")

        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames, quoting=csv.QUOTE_ALL)
            writer.writeheader()
            writer.writerows(rows)

        output_file = self.pack_output_path(
            pack_id,
            (updated_row.get("Path") or "").strip(),
            (updated_row.get("Filename") or "").strip(),
        )
        if output_file.exists():
            output_file.unlink()
        return output_file

    def create_pack(
        self,
        source_pack: str,
        new_pack: str,
        new_name: str,
        new_csv_rel: str,
        new_voice: str,
    ) -> dict:
        source_csv = self.infer_csv_for_pack(source_pack)
        if not source_csv:
            raise FileNotFoundError(f"No source CSV found for pack '{source_pack}'")
        if new_pack in self.pack_configs() or (self.sounds_dir / new_pack).exists():
            raise ValueError(f"Pack '{new_pack}' already exists")
        if not new_pack:
            raise ValueError("New pack id is required")

        new_csv_path = (self.root / new_csv_rel).resolve()
        if not str(new_csv_path).startswith(str(self.root)):
            raise ValueError("CSV path must stay inside the workspace")
        if new_csv_path.exists():
            raise ValueError(f"CSV '{new_csv_rel}' already exists")

        new_csv_path.parent.mkdir(parents=True, exist_ok=True)
        new_csv_path.write_text(source_csv.read_text(encoding="utf-8"), encoding="utf-8")
        (self.sounds_dir / new_pack).mkdir(parents=True, exist_ok=True)

        source_config = self.pack_configs().get(source_pack, {})
        source_csv_rel = str(
            Path(source_config.get("csv", source_csv.relative_to(self.root).as_posix())).as_posix()
        )
        cloned = clone_value(source_config, source_csv_rel, new_csv_rel.replace("\\", "/"))
        cloned["name"] = new_name or new_pack
        cloned["csv"] = new_csv_rel.replace("\\", "/")

        if cloned.get("synth_command"):
            cloned["synth_command"] = [
                new_pack if item == source_pack else item
                for item in cloned.get("synth_command", [])
            ]

        if new_voice and cloned.get("synth_command"):
            source_command = source_config.get("synth_command", [])
            try:
                source_voice = source_command[3]
                cloned["synth_command"] = [
                    new_voice if item == source_voice else item
                    for item in cloned.get("synth_command", [])
                ]
            except IndexError:
                pass

        self.config.setdefault("packs", {})[new_pack] = cloned
        self.save_config()
        self.config = self._load_config()
        return {
            "pack": new_pack,
            "config": self.pack_configs().get(new_pack, {}),
            "csv": str(new_csv_path.relative_to(self.root)).replace("\\", "/"),
        }

    def synthesize_pack_clip(self, pack_id: str) -> str:
        config = self.pack_configs().get(pack_id, {})
        command = config.get("synth_command")
        if not command:
            raise ValueError(f"Pack '{pack_id}' is not configured for synthesis")
        missing_env = self.missing_env_for_pack(pack_id)
        if missing_env:
            raise ValueError(
                "Missing required environment variables: " + ", ".join(missing_env)
            )

        completed = subprocess.run(
            command,
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError((completed.stderr or completed.stdout or "Synthesis failed").strip())
        return completed.stdout.strip()

    def synthesize_pack(self, pack_id: str) -> str:
        return self.synthesize_pack_clip(pack_id)


class ReviewHandler(SimpleHTTPRequestHandler):
    workspace: ReviewWorkspace | None = None

    def __init__(self, *args, directory=None, **kwargs):
        super().__init__(*args, directory=str(APP_ROOT), **kwargs)

    def _send_json(self, payload, status=HTTPStatus.OK):
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _serve_audio(self, rel_path: str):
        assert self.workspace is not None
        file_path = (self.workspace.sounds_dir / rel_path).resolve()
        if not str(file_path).startswith(str(self.workspace.sounds_dir.resolve())) or not file_path.exists():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        self.path = str(file_path.relative_to(APP_ROOT))
        return SimpleHTTPRequestHandler.do_GET(self)

    def do_GET(self):
        assert self.workspace is not None
        parsed = urlparse(self.path)

        if parsed.path == "/api/config":
            self._send_json(
                {
                    "workspace": str(self.workspace.root),
                    "packsConfigured": list(self.workspace.pack_configs().keys()),
                }
            )
            return

        if parsed.path == "/api/packs":
            self._send_json({"packs": self.workspace.discover_packs()})
            return

        if parsed.path == "/api/clips":
            query = parse_qs(parsed.query)
            pack_id = query.get("pack", [""])[0]
            if not pack_id:
                self._send_json({"error": "Missing pack query parameter."}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json(self.workspace.build_clip_index(pack_id))
            return

        if parsed.path.startswith("/audio/"):
            rel_path = unquote(parsed.path.removeprefix("/audio/"))
            file_path = (self.workspace.sounds_dir / rel_path).resolve()
            if not str(file_path).startswith(str(self.workspace.sounds_dir.resolve())) or not file_path.exists():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(file_path.stat().st_size))
            self.end_headers()
            with file_path.open("rb") as handle:
                self.wfile.write(handle.read())
            return

        if parsed.path in {"/", "/review"}:
            self.path = "/review/index.html"

        super().do_GET()

    def do_POST(self):
        assert self.workspace is not None
        parsed = urlparse(self.path)

        if parsed.path == "/api/synthesize-clip":
            try:
                payload = self._read_json_body()
                pack_id = (payload.get("pack") or "").strip()
                clip_id = (payload.get("clipId") or "").strip()
                translation = (payload.get("translation") or "").strip()
                if not pack_id or not clip_id:
                    self._send_json({"error": "Missing pack or clipId."}, status=HTTPStatus.BAD_REQUEST)
                    return
                self.workspace.update_clip_translation(pack_id, clip_id, translation)
                self.workspace.synthesize_pack_clip(pack_id)
                clips = self.workspace.build_clip_index(pack_id)["clips"]
                refreshed = next((clip for clip in clips if clip["id"] == clip_id), None)
                self._send_json({"ok": True, "clip": refreshed})
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if parsed.path == "/api/save-clip":
            try:
                payload = self._read_json_body()
                pack_id = (payload.get("pack") or "").strip()
                clip_id = (payload.get("clipId") or "").strip()
                translation = (payload.get("translation") or "").strip()
                if not pack_id or not clip_id:
                    self._send_json({"error": "Missing pack or clipId."}, status=HTTPStatus.BAD_REQUEST)
                    return
                self.workspace.update_clip_translation(pack_id, clip_id, translation)
                clips = self.workspace.build_clip_index(pack_id)["clips"]
                refreshed = next((clip for clip in clips if clip["id"] == clip_id), None)
                self._send_json({"ok": True, "clip": refreshed})
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if parsed.path == "/api/create-pack":
            try:
                payload = self._read_json_body()
                source_pack = (payload.get("sourcePack") or "").strip()
                new_pack = (payload.get("newPack") or "").strip()
                new_name = (payload.get("newName") or "").strip()
                new_csv_rel = (payload.get("newCsv") or "").strip()
                new_voice = (payload.get("newVoice") or "").strip()
                if not source_pack or not new_pack or not new_csv_rel:
                    self._send_json(
                        {"error": "Missing sourcePack, newPack, or newCsv."},
                        status=HTTPStatus.BAD_REQUEST,
                    )
                    return
                result = self.workspace.create_pack(
                    source_pack, new_pack, new_name, new_csv_rel, new_voice
                )
                self._send_json({"ok": True, **result})
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if parsed.path == "/api/synthesize-pack":
            try:
                payload = self._read_json_body()
                pack_id = (payload.get("pack") or "").strip()
                if not pack_id:
                    self._send_json({"error": "Missing pack."}, status=HTTPStatus.BAD_REQUEST)
                    return
                output = self.workspace.synthesize_pack(pack_id)
                pack_data = self.workspace.build_clip_index(pack_id)
                self._send_json({"ok": True, "pack": pack_id, "output": output, "clips": pack_data["clips"]})
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)


def main():
    parser = argparse.ArgumentParser(description="Local web reviewer for generated voice packs")
    parser.add_argument("--workspace", default=".", help="Workspace containing SOUNDS/ and voices/")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind")
    parser.add_argument("--port", type=int, default=8008, help="Port to bind")
    args = parser.parse_args()

    if not REVIEW_DIR.exists():
        raise SystemExit("review directory not found")

    workspace = ReviewWorkspace(Path(args.workspace))
    ReviewHandler.workspace = workspace
    server = ThreadingHTTPServer((args.host, args.port), ReviewHandler)
    print(f"Workspace: {workspace.root}")
    print(f"Review app running at http://{args.host}:{args.port}/review")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping review app...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
