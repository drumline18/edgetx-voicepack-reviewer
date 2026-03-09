#!/usr/bin/env python3
import argparse
import csv
import json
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

    def discover_packs(self) -> list[dict]:
        packs = []
        if not self.sounds_dir.exists():
            return packs
        for pack_dir in sorted(path for path in self.sounds_dir.iterdir() if path.is_dir()):
            wav_count = sum(1 for _ in pack_dir.rglob("*.wav"))
            config = self.pack_configs().get(pack_dir.name, {})
            packs.append(
                {
                    "id": pack_dir.name,
                    "name": config.get("name", pack_dir.name),
                    "wavCount": wav_count,
                    "canSynthesize": bool(config.get("synth_command")),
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

        if not sound_root.exists():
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
                            "canSynthesize": bool(self.pack_configs().get(pack_id, {}).get("synth_command")),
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

    def synthesize_pack_clip(self, pack_id: str) -> str:
        config = self.pack_configs().get(pack_id, {})
        command = config.get("synth_command")
        if not command:
            raise ValueError(f"Pack '{pack_id}' is not configured for synthesis")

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
            self._send_json({"workspace": str(self.workspace.root), "packsConfigured": list(self.workspace.pack_configs().keys())})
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
