"""Bike search command: the bike spec file (converted to a study) and the command line around the study engine."""
from __future__ import annotations

import argparse
import http.client
import http.cookiejar
import json
import os
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from srmapp.cooling import CoolingSetup
from srmapp.requirements import Requirements
from srmapp.study import DERIVED, SETTING_KEYS, SpeedSweep, StudySpec


class BikeSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    wheel_rpm: float = Field(gt=0)
    base_share: float = Field(gt=0, le=1)       # base speed / top speed
    requirements: dict
    ratios: tuple[float, ...]
    coolings: dict[str, CoolingSetup]
    seeds: tuple[int, ...]
    settings: dict = {}
    loss_only: bool = False         # no rating in the search; the finalists are rated after each ratio
    finalists: int = Field(5, ge=1, le=10)   # per (ratio, cooling); not part of the run hash
    # single pulses only (`GoalSettings.single_pulse`) for a magnetic-only study made from this spec: the web form's
    # default for Single pulse only. The spec itself converts to a rated study, which keeps continuous conduction.
    single_pulse: bool = False

    @field_validator("requirements")
    @classmethod
    def _requirements(cls, v):
        bad = [k for k in v if k in DERIVED or k not in Requirements.model_fields]
        if bad:
            raise ValueError(f"requirements keys not allowed: {sorted(bad)}")
        return v

    @field_validator("settings")
    @classmethod
    def _settings(cls, v):
        bad = [k for k in v if k not in SETTING_KEYS]
        if bad:
            raise ValueError(f"settings keys not allowed: {sorted(bad)}")
        return v

    @model_validator(mode="after")
    def _no_grid_when_loss_only(self):
        if self.loss_only and "grid" in self.settings:
            raise ValueError("settings.grid is not allowed with loss_only: the finalist rating uses the default grid")
        return self

    @field_validator("ratios")
    @classmethod
    def _ratios(cls, v):
        if not v or any(r <= 0 for r in v):
            raise ValueError("ratios must be non-empty and positive")
        return v

    @field_validator("seeds")
    @classmethod
    def _seeds(cls, v):
        if not v:
            raise ValueError("seeds must be non-empty")
        return v

    @field_validator("coolings")
    @classmethod
    def _coolings(cls, v):
        if not v:
            raise ValueError("coolings must be non-empty")
        import re
        bad = [k for k in v if not re.fullmatch(r"[a-z0-9_]+", k)]
        if bad:
            raise ValueError(f"cooling names must match [a-z0-9_]+: {bad}")
        return v

    def to_study(self, name: str) -> StudySpec:
        if not self.loss_only:
            raise ValueError("only a loss-only bike spec converts to a study")
        return StudySpec(name=name, requirements=self.requirements,
                         speed=SpeedSweep(wheel_rpm=self.wheel_rpm, base_share=self.base_share, ratios=self.ratios),
                         coolings=self.coolings, seeds=self.seeds, settings=self.settings, margin=None,
                         finalists=self.finalists, preset_name="bike")


ENV_FILE = Path.home() / ".srmweb.env"


def default_url(env=os.environ, env_file: Path = ENV_FILE) -> str:
    """SRMWEB_URL, else host and port from the environment, else from the service's env file, else loopback."""
    if env.get("SRMWEB_URL"):
        return env["SRMWEB_URL"]
    vals = {k: env[k] for k in ("SRMWEB_HOST", "SRMWEB_PORT") if env.get(k)}
    if not vals:
        try:
            text = env_file.read_text()
        except (OSError, UnicodeDecodeError):
            text = ""
        for line in text.splitlines():
            k, _, v = line.partition("=")
            k, v = k.strip().removeprefix("export ").strip(), v.strip()
            if len(v) > 1 and v[0] == v[-1] and v[0] in "'\"":
                v = v[1:-1]
            if k in ("SRMWEB_HOST", "SRMWEB_PORT") and v:
                vals.setdefault(k, v)
    return f"http://{vals.get('SRMWEB_HOST', '127.0.0.1')}:{vals.get('SRMWEB_PORT', '8000')}"

TOKEN_FILE = Path.home() / ".srmweb_token"
TIMEOUT_S = 60    # the server sends a keep-alive every 15 s, so a silent minute is a dead connection


class Client:
    """The web API over urllib: a cookie jar, and a login with the token file when it exists."""

    def __init__(self, url: str, token_file: Path = TOKEN_FILE):
        self.url = url.rstrip("/")
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        if token_file.exists():
            self._open("POST", "/api/login", {"token": token_file.read_text().strip()})

    def _open(self, method: str, path: str, body: object = None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.url + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"} if data else {})
        try:
            return self._opener.open(req, timeout=TIMEOUT_S)
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read()).get("detail", "")
            except (ValueError, AttributeError):
                detail = ""
            raise SystemExit(f"HTTP {e.code} {method} {path}: {detail}") from None
        except urllib.error.URLError as e:
            raise SystemExit(f"cannot reach {self.url}: {e.reason} (set SRMWEB_URL or pass --url)") from None

    def get(self, path: str) -> object:
        with self._open("GET", path) as r:
            return json.load(r)

    def post(self, path: str, body: object) -> object:
        with self._open("POST", path, body) as r:
            return json.load(r)

    def download(self, path: str) -> bytes:
        with self._open("GET", path) as r:
            return r.read()

    def events(self, path: str) -> Iterator[tuple[str, dict]]:
        """(event, data) pairs of a server-sent event stream; comment lines are skipped."""
        with self._open("GET", path) as r:
            name = None
            for raw in r:
                line = raw.decode().rstrip("\r\n")
                if line.startswith("event:"):
                    name = line[6:].strip()
                elif line.startswith("data:") and name:
                    yield name, json.loads(line[5:])
                    name = None


def _line_text(d: dict) -> str | None:
    if d["kind"] == "design":
        return (f"ratio {d['ratio']:g} {d['cooling']} seed {d['seed']}: {d['id']} {d['status']} "
                f"feasible={d['feasible']} {d['seconds']:.0f} s")
    if d["kind"] == "rated":
        return (f"ratio {d['ratio']:g} {d['cooling']}: rated {d['id']} rank {d['rank']} {d['status']} "
                f"feasible={d['feasible']}")
    return None


def _study_body(path: str) -> dict:
    try:
        return BikeSpec.model_validate_json(Path(path).read_text()).to_study(Path(path).stem).model_dump(mode="json")
    except ValueError as e:
        raise SystemExit(f"{path}: {e}") from None


def _run(c: Client, args) -> None:
    body = _study_body(args.spec)
    if args.name:
        body["name"] = args.name
    sid = c.post("/api/studies", body)["study_id"]
    print(f"study {sid}", flush=True)
    try:
        for event, data in c.events(f"/api/studies/{sid}/events"):
            if event == "design" and (text := _line_text(data)):
                print(text, flush=True)
            elif event == "end":
                if data.get("status") == "done":
                    return
                raise SystemExit(f"study {sid} ended {data.get('status', 'without a job')}"
                                 + (f": {data['error']}" if data.get("error") else ""))
    except KeyboardInterrupt:
        print("stopped following; the study keeps running")
        return
    except (http.client.HTTPException, OSError):
        pass
    raise SystemExit(f"event stream closed before the study ended; it may still be running: {sid}")


def _export(c: Client, args) -> None:
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for w in c.get(f"/api/studies/{args.study_id}")["winners"]:
        base = f"r{w['ratio']:g}-{w['cooling']}"
        files = [(f"{base}-{f['rank']}-{f['key'].rsplit('-', 1)[1]}", f["key"]) for f in w["finalists"]]
        if w["winner"]:
            files.append((f"{base}-winner", w["winner"]))
        for stem, key in files:
            (out / f"{stem}.srm-setup.json").write_bytes(c.download(f"/api/studies/{args.study_id}/designs/{key}/setup"))


def _import(c: Client, args) -> None:
    body = {"path": str(Path(args.path).resolve()), "name": args.name}
    if args.spec:
        body["spec"] = _study_body(args.spec)
    print(f"study {c.post('/api/studies/import', body)['study_id']}")


def _backfill(c: Client, args) -> None:
    print(f"backfill job {c.post(f'/api/studies/{args.study_id}/backfill', {})['job_id']}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="bike_search", description="a client of the web API; the studies show in the web app")
    sub = ap.add_subparsers(dest="command", required=True)

    def command(name: str, help: str, *positional: str):
        p = sub.add_parser(name, help=help)
        for a in positional:
            p.add_argument(a)
        p.add_argument("--url", default=None, help="web app address (default: SRMWEB_URL, SRMWEB_HOST/PORT, ~/.srmweb.env, else 127.0.0.1:8000)")
        return p

    command("run", "start a study from a spec file and follow it", "spec").add_argument("--name")
    command("report", "print each ratio's winner side by side", "study_id")
    command("export", "write the finalists and winners as setup files to OUT_DIR", "study_id", "out_dir")
    command("import", "import a finished bike search folder as a study", "path", "name").add_argument("--spec")
    command("backfill", "add the stage-2 goal fields to a study's old lines from the cached maps", "study_id")
    args = ap.parse_args(argv)
    c = Client(args.url or default_url(), TOKEN_FILE)
    if args.command == "report":
        print(c.get(f"/api/studies/{args.study_id}")["report"])
    else:
        {"run": _run, "export": _export, "import": _import, "backfill": _backfill}[args.command](c, args)


if __name__ == "__main__":
    main()
