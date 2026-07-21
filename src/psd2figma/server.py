from __future__ import annotations

import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class ProjectHandler(SimpleHTTPRequestHandler):
    project_root: Path

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        targets = {
            "/api/state": self.project_root / "state.json",
            "/api/report": self.project_root / "validation-report.json",
        }
        target = targets.get(self.path.split("?", 1)[0])
        if target is None:
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        payload = self.rfile.read(length)
        try:
            data = json.loads(payload.decode("utf-8"))
        except Exception:
            self.send_error(400, "Invalid JSON")
            return
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.send_response(204)
        self.end_headers()


def serve(project_root: Path, host: str = "127.0.0.1", port: int = 8765) -> None:
    project_root = project_root.resolve()
    if not (project_root / "project.json").is_file():
        raise FileNotFoundError(f"project.json not found in {project_root}")
    ProjectHandler.project_root = project_root
    handler = partial(ProjectHandler, directory=str(project_root))
    server = ThreadingHTTPServer((host, port), handler)
    print(f"Serving {project_root} at http://localhost:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
