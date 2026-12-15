"""Run the offline DM editor on the Windows or local machine's loopback interface."""

import argparse
import hashlib
import json
import re
import secrets
import webbrowser
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from .bundle import MAX_BUNDLE, MAX_JSON as MAX_BUNDLE_JSON, read_bundle, token_from_file, write_bundle
from .dice import RollLog
from . import dm_commands, schema, targeting, npc_sequence, npc_plan, handoff, campaign_publication, mechanical_history
from .engine import EncounterEngine, RevisionConflict
from .images import Artwork, MAX_BYTES
from .move_bridge import DEFAULT_BRIDGE_PORT, BridgeError, MoveBridge, open_bridge_key
from .player_view import player_view
from .png_backup import MAX_BACKUP_PNG, read_backup, tactical_backup
from .recap import recap_plan, recap_state
from .presets import Presets
from .schema import ValidationError, encounter_id, fields, new_encounter, revision
from .rulesets import DEFAULT_NEW_RULESET, LEGACY_RULESET, RULESETS, metadata
from .storage import SaveConflict, SaveError, reject_constant, unique_object


WEB = Path(__file__).with_name("web")
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/editor.css": ("editor.css", "text/css; charset=utf-8"),
    "/editor.js": ("editor.js", "text/javascript; charset=utf-8"),
    "/board.js": ("board.js", "text/javascript; charset=utf-8"),
    "/rulesets.js": ("rulesets.js", "text/javascript; charset=utf-8"),
    "/geometry.js": ("geometry.js", "text/javascript; charset=utf-8"),
    "/terrain-paint.js": ("terrain-paint.js", "text/javascript; charset=utf-8"),
    "/statuses.js": ("statuses.js", "text/javascript; charset=utf-8"),
    "/direct-attack.js": ("direct-attack.js", "text/javascript; charset=utf-8"),
    "/actions.js": ("actions.js", "text/javascript; charset=utf-8"),
    "/combatant.js": ("combatant.js", "text/javascript; charset=utf-8"),
    "/character-reconciliation.js": ("character-reconciliation.js", "text/javascript; charset=utf-8"),
    "/workspace.js": ("workspace.js", "text/javascript; charset=utf-8"),
    "/mechanical-history.js": ("mechanical-history.js", "text/javascript; charset=utf-8"),
    "/environment.js": ("environment.js", "text/javascript; charset=utf-8"),
    "/medium.js": ("medium.js", "text/javascript; charset=utf-8"),
    "/advanced-status.js": ("advanced-status.js", "text/javascript; charset=utf-8"),
    "/exception-status.js": ("exception-status.js", "text/javascript; charset=utf-8"),
    "/resources.js": ("resources.js", "text/javascript; charset=utf-8"),
    "/movement.js": ("movement.js", "text/javascript; charset=utf-8"),
    "/ruler.js": ("ruler.js", "text/javascript; charset=utf-8"),
    "/reach.js": ("reach.js", "text/javascript; charset=utf-8"),
    "/effects.js": ("effects.js", "text/javascript; charset=utf-8"),
    "/side-view.js": ("side-view.js", "text/javascript; charset=utf-8"),
    "/renderer.js": ("renderer.js", "text/javascript; charset=utf-8"),
    "/player.js": ("player.js", "text/javascript; charset=utf-8"),
    "/png-backup.js": ("png-backup.js", "text/javascript; charset=utf-8"),
    "/recap.js": ("recap.js", "text/javascript; charset=utf-8"),
    "/player-labels.js": ("player-labels.js", "text/javascript; charset=utf-8"),
    "/conditions.js": ("conditions.js", "text/javascript; charset=utf-8"),
    "/tactical-map.js": ("tactical-map.js", "text/javascript; charset=utf-8"),
}
MAX_JSON = 256 * 1024
RECOVERED_ROUTE = re.compile(r"/recovered/([0-9a-f]{12})(/.*)")


def demo_encounter():
    state = new_encounter(18, 13)
    state["terrain"] = [
        {"id": "balcony", "x": 10, "y": 2, "width": 5, "height": 4, "elevation_ft": 20},
        {"id": "lower-yard", "x": 2, "y": 8, "width": 5, "height": 3, "elevation_ft": -5},
    ]
    for token_id, name, x, y, z, support, hp, ac in (
        ("scout", "Scout", 5.5, 6.5, 0, "ground", 18, 15),
        ("sentinel", "Sentinel", 12.5, 3.5, 20, "terrain", 24, 17),
        ("wyvern", "Wyvern", 10.5, 9.5, 30, "air", 34, 16),
    ):
        state["tokens"].append({
            "id": token_id, "name": name, "x": x, "y": y, "absolute_z_ft": z, "support": support,
            "footprint": {"w": 1, "h": 1}, "hp": {"current": hp, "max": hp}, "ac": ac,
        })
    return state


class RequestError(ValueError):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


class EditorServer(ThreadingHTTPServer):
    def __init__(self, port, engine, save_path, bridge=None):
        super().__init__(("127.0.0.1", port), EditorHandler)
        self.engine = engine
        self.save_path = save_path
        self.presets = Presets(save_path)
        self.recovered = {}
        self.recovered_lock = Lock()
        self.bridge = bridge
        self.artwork = Artwork(save_path.with_name(save_path.name + ".assets"))
        self.session_key = secrets.token_urlsafe(24)
        self.authority = f"127.0.0.1:{self.server_port}"
        self.url = f"http://{self.authority}"


class BridgeServer(ThreadingHTTPServer):
    def __init__(self, port, bridge, key, save_path=None, *, publication_campaign=None, publication_encounter=None, publication_repository=None):
        self.publication_binding = campaign_publication.configure(bridge.engine, save_path, publication_campaign, publication_encounter, publication_repository)
        super().__init__(("127.0.0.1", port), BridgeHandler)
        self.bridge = bridge
        self.save_path = save_path
        self.authorization = f"Bearer {key}".encode()
        self.authority = f"127.0.0.1:{self.server_port}"


class LocalHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(15)
        super().setup()

    def log_message(self, format, *args):
        pass

    def reply(self, status, raw, mime):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "img-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; "
                         "base-uri 'none'; form-action 'none'")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(raw)

    def send_json(self, status, value):
        self.reply(status, json.dumps(value, allow_nan=False).encode(), "application/json")

    def read_body(self, mime, maximum):
        if self.headers.get("Content-Type") != mime or self.headers.get("Transfer-Encoding"):
            raise RequestError(415, f"Expected {mime}")
        length = self.headers.get("Content-Length", "")
        if not length.isascii() or not length.isdecimal() or len(length) > 10:
            raise RequestError(400, "Expected a valid content length")
        if not 1 <= int(length) <= maximum:
            raise RequestError(413, "Request exceeds the allowed size")
        raw = self.rfile.read(int(length))
        if len(raw) != int(length):
            raise RequestError(400, "Request ended before the full body arrived")
        return raw

    def read_json(self, maximum=MAX_JSON):
        raw = self.read_body("application/json", maximum)
        try:
            return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                              parse_constant=reject_constant)
        except (ValueError, RecursionError) as error:
            raise RequestError(400, "Invalid JSON request") from error

    def do_GET(self):
        self.dispatch(self.get)

    def do_POST(self):
        self.dispatch(self.post)

    def dispatch(self, action):
        try:
            if self.headers.get_all("Host") != [self.server.authority]:
                raise RequestError(403, "Use the editor's printed localhost address")
            action(urlsplit(self.path))
        except (RequestError, BridgeError) as error:
            self.send_json(error.status, {"error": str(error)})
        except RevisionConflict as error:
            self.send_json(409, self.revision_error(error))
        except SaveConflict as error:
            self.send_json(409, {"error": f"{error}. Reopen the editor if another process changed the save."})
        except ValidationError as error:
            self.send_json(422, {"error": str(error)})
        except SaveError as error:
            self.send_json(500, {"error": str(error)})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        except OSError:
            self.send_json(500, {"error": "The editor could not access a local file"})

    def revision_error(self, error):
        return {"error": str(error)}


class BridgeHandler(LocalHandler):
    def authorize(self):
        if (self.headers.get("Origin") is not None
                or not secrets.compare_digest(self.headers.get("Authorization", "").encode(),
                                               self.server.authorization)):
            raise RequestError(403, "Battleboard bridge key required")

    def get(self, url):
        self.authorize()
        bridge = self.server.bridge
        if url.path == "/bridge/state":
            self.send_json(200, bridge.read())
        elif url.path == "/bridge/range":
            arguments = parse_qs(url.query, keep_blank_values=True)
            keys = ("source_token_id", "target_token_id")
            if arguments.keys() != set(keys) or any(len(arguments[key]) != 1 for key in keys):
                raise ValidationError("Expected one source_token_id and one target_token_id")
            self.send_json(200, bridge.measure_range(*(arguments[key][0] for key in keys)))
        elif url.path.startswith("/bridge/edits/"):
            self.send_json(200, bridge.status(url.path.removeprefix("/bridge/edits/")))
        elif url.path.startswith("/bridge/proposals/"):
            self.send_json(200, bridge.status(url.path.removeprefix("/bridge/proposals/")))
        else:
            raise RequestError(404, "Unknown bridge route")

    def post(self, url):
        self.authorize()
        if url.path in ("/bridge/dm/state", "/bridge/dm/edit", "/bridge/dm/turn",
                        "/bridge/dm/undo", "/bridge/dm/redo", "/bridge/dm/roll-log", "/bridge/dm/recover", "/bridge/dm/targeting", "/bridge/dm/npc-sequence", "/bridge/dm/npc-plan", "/bridge/dm/events", "/bridge/dm/handoff", "/bridge/dm/handoff-publication", "/bridge/dm/handoff-publication-receipt"):
            if self.server.save_path is None:
                raise RequestError(503, "The DM command service is unavailable")
            body = self.read_json()
            fields(body, "DM request", {"encounter_id", "arguments"})
            engine = self.server.bridge.engine
            state = engine.snapshot()
            encounter = body["encounter_id"]
            if encounter != state["encounter_id"]:
                raise RequestError(409, "The bridge is serving a different encounter")
            args = body["arguments"]
            action = url.path.rsplit("/", 1)[1]
            if action in ("edit", "turn"):
                result = dm_commands.submit(engine, self.server.save_path, encounter, args, turn=action == "turn",
                                            artwork=self.server.bridge.artwork)
            elif action == "events":
                fields(args, "journal read", {"expected_revision", "after_revision"}, {"limit"})
                result = engine.journal_page(encounter, args["expected_revision"], args["after_revision"], args.get("limit",10))
            elif action == "handoff":
                result = handoff.submit(engine, self.server.save_path, encounter, args)
            elif action in ("handoff-publication", "handoff-publication-receipt"):
                result = campaign_publication.submit(engine, self.server.save_path, encounter,
                                                     self.server.publication_binding, args,
                                                     acknowledge=action == "handoff-publication-receipt")
            elif action == "npc-sequence":
                result = npc_sequence.submit(engine, self.server.save_path, encounter, args)
            elif action == "npc-plan":
                result = npc_plan.submit(engine, encounter, args)
            elif action == "targeting":
                result = targeting.preview(state, args)
            elif action == "recover":
                fields(args, "PNG recovery", {"filename", "request_id"}, {"preview_only", "dm_confirmed", "preview_digest"})
                encounter_id(args["request_id"], "request_id")
                preview = args.get("preview_only", False)
                if type(preview) is not bool:
                    raise ValidationError("preview_only: expected a boolean")
                if not preview:
                    dm_commands.approved(args)
                raw = dm_commands.input_png(self.server.save_path, args["filename"], backup=True)
                recovered = read_backup(raw)
                digest = hashlib.sha256(raw).hexdigest()
                result = {"filename": args["filename"], "tokens": [token["name"] for token in recovered["tokens"]],
                          "arena": recovered["arena"], "status": "preview", "preview_digest": digest}
                if not preview:
                    if args.get("preview_digest") != digest:
                        raise ValidationError("Preview this recovery first and include the returned preview_digest")
                    recovery_id = args["request_id"].replace("-", "")[:12]
                    path = self.server.save_path.with_name(f"recovered-{recovery_id}.json")
                    EncounterEngine.create(path, recovered)
                    result.update(status="recovered", url=f"/recovered/{recovery_id}/",
                                  encounter_id=recovered["encounter_id"])
            elif action in ("undo", "redo"):
                fields(args, "history command", {"expected_revision", "dm_confirmed"}, {"steps"})
                dm_commands.approved(args)
                edit = engine.undo if action == "undo" else engine.redo
                result = {"state": edit(expected_revision=args["expected_revision"], steps=args.get("steps", 1))}
            else:
                fields(args, "arguments", set())
                result = {"state": state} if action == "state" else {
                    "entries": RollLog(self.server.save_path, encounter).recent()}
                if action=="state" and schema.ruleset_for(state).ID=="mystaria":
                    from .rulesets.advanced_status import summary as advanced_summary
                    effects=[d for t in state["tokens"] if (d:=advanced_summary(t,state)) is not None]
                    if effects:result["advanced_statuses"]=effects
                    from .rulesets.exception_summary import summary as exception_summary
                    exceptions=[d for t in state["tokens"] if (d:=exception_summary(t)) is not None]
                    if exceptions:result["status_exceptions"]=exceptions
            self.send_json(200, result)
            return
        if url.path in ("/bridge/dice", "/bridge/dice/attack"):
            if self.server.save_path is None:
                raise RequestError(503, "The encounter dice log is unavailable")
            body = self.read_json()
            fields(body, "bridge dice request", {"encounter_id", "request_id", "arguments"})
            state = self.server.bridge.engine.snapshot()
            encounter = state["encounter_id"]
            if body.pop("encounter_id") != encounter:
                raise RequestError(409, "The bridge is serving a different encounter")
            attack = url.path.endswith("/attack")
            rule = schema.require_capability(state, "pf1e_attack") if attack else None
            log = RollLog(self.server.save_path, encounter)
            self.send_json(200, log.record("attack" if attack else "roll", body, "ChatGPT",
                                          attack_resolver=rule.attack if rule else None))
            return
        if url.path in ("/bridge/presets/list", "/bridge/presets/save", "/bridge/presets/load", "/bridge/hypothetical"):
            bridge = self.server.bridge
            body = self.read_json()
            fields(body, "bridge request", {"encounter_id", "arguments"})
            if body["encounter_id"] != bridge.engine.snapshot()["encounter_id"]:
                raise RequestError(409, "The bridge is serving a different encounter")
            arguments = body["arguments"]
            if url.path == "/bridge/hypothetical":
                self.send_json(200, hypothetical_request(bridge.engine, arguments))
            elif bridge.presets is None:
                raise RequestError(503, "Preset folders are unavailable")
            else:
                self.send_json(200, bridge.presets.dispatch(url.path.rsplit("/", 1)[1],
                                                           bridge.engine, bridge.artwork, arguments))
        elif url.path == "/bridge/edits":
            self.send_json(200, self.server.bridge.apply(self.read_json(32 * 1024)))
        elif url.path == "/bridge/proposals":
            raise RequestError(410, "The proposal queue has been removed. Update your bridge client to apply edits.")
        elif url.path == "/bridge/portraits":
            self.send_json(200, self.server.bridge.stage_portrait(self.read_body("image/png", MAX_BYTES)))
        else:
            raise RequestError(404, "Unknown bridge route")


def hypothetical_request(engine, arguments):
    if arguments == {"clear": True} and arguments.get("clear") is True:
        return engine.preview_effect(None)
    if not isinstance(arguments, dict) or "radius_ft" not in arguments:
        raise ValidationError("Specify a radius or clear the hypothetical")
    return engine.preview_effect(arguments)


class EditorHandler(LocalHandler):
    def dispatch(self, action):
        self.engine = self.server.engine
        self.artwork = self.server.artwork
        self.recovered_id = None

        def scoped(url):
            match = RECOVERED_ROUTE.fullmatch(url.path)
            if match:
                recovery_id, path = match.groups()
                save_path = self.server.save_path.with_name(f"recovered-{recovery_id}.json")
                with self.server.recovered_lock:
                    if recovery_id not in self.server.recovered:
                        if not save_path.is_file():
                            raise RequestError(404, "Recovered encounter was not found")
                        self.server.recovered[recovery_id] = (
                            EncounterEngine.open(save_path), Artwork(save_path.with_name(save_path.name + ".assets")))
                    self.engine, self.artwork = self.server.recovered[recovery_id]
                self.recovered_id = recovery_id
                url = url._replace(path=path)
            action(url)

        super().dispatch(scoped)

    def revision_error(self, error):
        return {"error": str(error), **self.engine.editor_view()}

    def has_editor_key(self):
        return secrets.compare_digest(self.headers.get("X-Battleboard-Key", "").encode(),
                                      self.server.session_key.encode())

    def local_save_path(self):
        path = self.server.save_path
        if self.recovered_id:
            path = path.with_name(f"recovered-{self.recovered_id}.json")
        return path

    def dice_log(self):
        return RollLog(self.local_save_path(), self.engine.snapshot()["encounter_id"])

    def get(self, url):
        if url.path in STATIC:
            name, mime = STATIC[url.path]
            self.reply(200, (WEB / name).read_bytes(), mime)
        elif url.path == "/api/state":
            after = parse_qs(url.query, keep_blank_values=True).get("after_revision")
            after_revision = None
            if after is not None:
                if len(after) != 1 or len(after[0]) > 16 or not after[0].isascii() or not after[0].isdecimal():
                    raise ValidationError("after_revision: expected a revision number")
                after_revision = int(after[0])
                revision(after_revision, "after_revision")
                if not self.has_editor_key():
                    after_revision = None
            self.send_json(200, {**self.engine.editor_view(after_revision),
                                 "key": self.server.session_key, "bridge_enabled": self.recovered_id is None and self.server.bridge is not None})
        elif url.path == "/api/dice":
            if not self.has_editor_key():
                raise RequestError(403, "Open the editor directly to view rolls")
            self.send_json(200, {"entries": self.dice_log().recent()})
        elif url.path == "/api/encounter-bundle":
            if not self.has_editor_key():
                raise RequestError(403, "Open the editor directly to export a bundle")
            self.reply(200, write_bundle(self.engine.snapshot(), self.artwork.load), "application/zip")
        elif url.path == "/api/art":
            asset_id = parse_qs(url.query).get("id", [""])[0]
            asset = self.engine.snapshot()["assets"].get(asset_id)
            try:
                if asset is None:
                    raise FileNotFoundError(asset_id)
                raw = self.artwork.load(asset["filename"])
            except (FileNotFoundError, ValidationError) as error:
                raise RequestError(404, "Artwork is unavailable") from error
            self.reply(200, raw, "image/png")
        else:
            raise RequestError(404, "Page not found")

    def post(self, url):
        if self.headers.get_all("Origin") != [self.server.url] or not self.has_editor_key():
            raise RequestError(403, "Open the editor directly to edit the board")
        engine = self.engine
        if url.path == "/api/new-encounter":
            body = self.read_json()
            fields(body, "new encounter", set(), {"ruleset", "width_squares", "height_squares", "feet_per_square"})
            fresh = new_encounter(body.get("width_squares", 18), body.get("height_squares", 13),
                                  feet_per_square=body.get("feet_per_square", 5),
                                  ruleset=body.get("ruleset", DEFAULT_NEW_RULESET))
            if "ruleset" not in fresh:
                raise ValidationError("Select an explicit ruleset for new encounters")
            recovery_id = uuid4().hex[:12]
            path = self.server.save_path.with_name(f"recovered-{recovery_id}.json")
            EncounterEngine.create(path, fresh)
            self.send_json(201, {"url": f"/recovered/{recovery_id}/", "encounter_id": fresh["encounter_id"],
                                 "ruleset": fresh["ruleset"], "file": str(path)})
            return
        if url.path == "/api/dice":
            self.send_json(200, self.dice_log().record("roll", self.read_json(), "DM"))
            return
        if url.path == "/api/import-token-file":
            expected = parse_qs(url.query).get("revision", [""])[0]
            if not expected.isascii() or not expected.isdecimal() or len(expected) > 16:
                raise ValidationError("Expected an encounter revision")
            saved = token_from_file(self.read_body("application/json", MAX_BUNDLE_JSON))
            result = self.server.presets.import_state(engine, self.artwork, "token", saved,
                                                      {"expected_revision": int(expected)}, self.server.presets.art.load)
            self.send_json(200, result)
            return
        if url.path == "/api/import-encounter-bundle":
            saved, artwork = read_bundle(self.read_body("application/zip", MAX_BUNDLE))
            result = self.server.presets.import_state(engine, self.artwork, "encounter", saved, {}, artwork.__getitem__)
            self.send_json(200, result)
            return
        if url.path in ("/api/presets/list", "/api/presets/save", "/api/presets/load"):
            result = self.server.presets.dispatch(url.path.rsplit("/", 1)[1], engine, self.artwork, self.read_json())
            self.send_json(200, result)
            return
        elif url.path in ("/api/mechanical-events", "/api/handoff-status", "/api/mechanical-handoff", "/api/handoff-record"):
            body = self.read_json()
            if not isinstance(body, dict) or body.pop("encounter_id", None) != engine.snapshot()["encounter_id"]:
                raise RequestError(409, "The editor is serving a different encounter")
            encounter = engine.snapshot()["encounter_id"]
            if url.path == "/api/mechanical-events":
                fields(body, "mechanical journal read", {"expected_revision","after_revision"}, {"limit"})
                result = engine.journal_page(encounter, body["expected_revision"], body["after_revision"], body.get("limit",10))
            else:
                action = {"/api/handoff-status":mechanical_history.checkpoint,
                          "/api/mechanical-handoff":mechanical_history.submit,
                          "/api/handoff-record":mechanical_history.record}[url.path]
                result = action(engine, self.local_save_path(), encounter, body)
            self.send_json(200, result)
            return
        elif url.path == "/api/targeting":
            body = self.read_json()
            state = engine.snapshot()
            if not isinstance(body, dict) or body.pop("encounter_id", None) != state["encounter_id"]:
                raise RequestError(409, "The editor is serving a different encounter")
            self.send_json(200, targeting.preview(state, body))
            return
        elif url.path == "/api/hypothetical":
            self.send_json(200, hypothetical_request(engine, self.read_json()))
            return
        elif url.path == "/api/commands":
            body = self.read_json()
            state = engine.submit(body)
            if body.get("preview_only"):
                self.send_json(200, {"state": state})
                return
        elif url.path == "/api/player-preview":
            body = self.read_json()
            fields(body, "player preview", {"encounter_id", "expected_revision"}, {"view", "hp_mode"})
            state = engine.snapshot()
            if body["encounter_id"] != state["encounter_id"]:
                raise RequestError(409, "The board has changed. Refresh the editor and try again.")
            expected = body["expected_revision"]
            revision(expected, "expected_revision")
            if expected != state["revision"]:
                raise RequestError(409, "The board has changed. Refresh the editor and try again.")
            view = body.get("view", "overhead")
            hp_mode = body.get("hp_mode")
            if view not in ("overhead", "side") or hp_mode not in (None, "turn", "round"):
                raise ValidationError("Unknown player view or HP mode")
            preview = player_view(state, self.artwork.load, side=view == "side", hp_mode=hp_mode)
            self.send_json(200, {**preview, "backup": tactical_backup(state)})
            return
        elif url.path == "/api/player-recap":
            body = self.read_json()
            fields(body, "player recap", {"encounter_id", "expected_revision"},
                   {"scope", "cadence", "view", "frame"})
            rounds, complete = engine.recap(body["encounter_id"], body["expected_revision"])
            if "scope" not in body:
                self.send_json(200, {"rounds": [{"turns": len(group),
                                                "finished": group[-1]["closes_round"]} for group in rounds],
                                     "from_start": complete})
                return
            cadence = body.get("cadence")
            plan = recap_plan(rounds, cadence, body["scope"])
            if "frame" not in body:
                self.send_json(200, {"frames": [name for name, _ in plan]})
                return
            index = body["frame"]
            view = body.get("view", "overhead")
            if type(index) is not int or not 0 <= index < len(plan) or view not in ("overhead", "side"):
                raise ValidationError("Unknown recap frame or map view")
            frames = plan[index][1]
            preview = player_view(recap_state(frames, cadence), self.artwork.load,
                                  side=view == "side", hp_mode=cadence)
            self.send_json(200, {**preview, "backup": tactical_backup(frames[-1]["state"])})
            return
        elif url.path == "/api/restore-png":
            state = read_backup(self.read_body("image/png", MAX_BACKUP_PNG))
            recovery_id = uuid4().hex[:12]
            path = self.server.save_path.with_name(f"recovered-{recovery_id}.json")
            EncounterEngine.create(path, state)
            self.send_json(201, {"file": str(path), "encounter_id": state["encounter_id"],
                                 "url": f"/recovered/{recovery_id}/"})
            return
        elif url.path in ("/api/undo", "/api/redo"):
            body = self.read_json()
            fields(body, "history command", {"encounter_id", "expected_revision"}, {"steps"})
            if body["encounter_id"] != engine.snapshot()["encounter_id"]:
                raise ValidationError("The board has changed")
            edit = engine.undo if url.path.endswith("/undo") else engine.redo
            edit(expected_revision=body["expected_revision"], steps=body.get("steps", 1))
        elif url.path == "/api/art":
            kind = parse_qs(url.query).get("kind", [""])[0]
            if kind not in ("background", "portrait", "side-map"):
                raise RequestError(400, "Choose a background, portrait, or side map")
            asset_id, asset = self.artwork.save(self.read_body("image/png", MAX_BYTES), kind)
            self.send_json(201, {"id": asset_id, "asset": asset})
            return
        else:
            raise RequestError(404, "Page not found")
        self.send_json(200, engine.editor_view())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, help="JSON encounter file to open or create")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--restore-png", type=Path,
                        help="Recover an original Battleboard PNG into a new save at --file")
    parser.add_argument("--recover-backup", action="store_true", help="Restore a missing or damaged --file from its backup")
    parser.add_argument("--ruleset", choices=tuple(RULESETS), help="Choose the ruleset for a new encounter; cannot switch an existing board")
    parser.add_argument("--demo", action="store_true", help="Seed a new save with a sample encounter")
    parser.add_argument("--open", action="store_true", help="Open the editor in the default browser")
    parser.add_argument("--bridge-key-file", type=Path, help="Enable the local token bridge with this private key file")
    parser.add_argument("--bridge-port", type=int, default=DEFAULT_BRIDGE_PORT)
    parser.add_argument("--publication-campaign", choices=("slate",), help="Opt in to Slate/Lillia campaign publication packages")
    parser.add_argument("--publication-encounter", help="Exact saved encounter UUID approved for campaign publication")
    parser.add_argument("--publication-repository", help="Explicit approved dedicated private MyStalker/mystaria-slate-* repository")
    args = parser.parse_args()
    if (args.publication_repository is not None or args.publication_campaign is not None or args.publication_encounter is not None) and (
            not args.bridge_key_file or not args.publication_campaign or not args.publication_encounter or not args.publication_repository
            or not args.file or not args.file.is_file()):
        parser.error("Publication requires an existing save, bridge key, explicit campaign, exact encounter UUID and dedicated private repository")
    if args.ruleset and (args.restore_png or args.recover_backup):
        parser.error("Recovery preserves the saved ruleset; do not pass --ruleset")
    if args.demo and args.ruleset == DEFAULT_NEW_RULESET:
        parser.error("The existing demo is Pathfinder only; create a blank Mystaria encounter instead")
    if args.recover_backup and (not args.file or args.demo or args.restore_png):
        parser.error("--recover-backup requires --file and cannot be combined with --demo or --restore-png")
    if args.restore_png and (not args.file or args.demo):
        parser.error("--restore-png requires a new --file and cannot be combined with --demo")
    path = (args.file or Path("local-data", "demo.json" if args.demo else "encounter.json")).resolve()
    try:
        if args.restore_png:
            with args.restore_png.open("rb") as source:
                state = read_backup(source.read(MAX_BACKUP_PNG + 1))
            path.parent.mkdir(parents=True, exist_ok=True)
            engine = EncounterEngine.create(path, state)
            print(f"Recovered encounter to {path}", flush=True)
            if not args.open:
                return
        elif args.recover_backup:
            EncounterEngine.recover(path)
            print(f"Recovered encounter from backup: {path}", flush=True)
            return
        elif path.exists():
            engine = EncounterEngine.open(path)
            if args.ruleset and schema.ruleset_for(engine.snapshot()).ID != args.ruleset:
                raise ValidationError("Existing encounter uses a different ruleset; select a new save file")
        else:
            # A missing primary with a backup is recovery, never a fresh save.
            if path.with_name(path.name + ".bak").exists():
                raise ValidationError("A backup exists; recover the existing encounter before creating a new one")
            path.parent.mkdir(parents=True, exist_ok=True)
            state = demo_encounter() if args.demo else new_encounter(18, 13, ruleset=args.ruleset or LEGACY_RULESET)
            if args.demo and args.ruleset:
                state = {**state, "schema_version": schema.SCHEMA_VERSION, "ruleset": metadata(RULESETS[args.ruleset])}
            engine = EncounterEngine.create(path, state)
        with ExitStack() as stack:
            server = stack.enter_context(EditorServer(args.port, engine, path))
            if args.bridge_key_file:
                server.bridge = MoveBridge(engine, server.artwork, presets=server.presets)
                bridge_key = open_bridge_key(args.bridge_key_file)
                listener = stack.enter_context(BridgeServer(args.bridge_port, server.bridge, bridge_key, path,
                                                            publication_campaign=args.publication_campaign,
                                                            publication_encounter=args.publication_encounter,
                                                            publication_repository=args.publication_repository))
                thread = Thread(target=listener.serve_forever, name="battleboard-bridge", daemon=True)
                thread.start()
                stack.callback(thread.join)
                stack.callback(listener.shutdown)
                print(f"Local token bridge is ready at http://{listener.authority}", flush=True)
            print(f"Battleboard is ready at {server.url}", flush=True)
            if args.open:
                webbrowser.open(server.url)
            server.serve_forever()
    except KeyboardInterrupt:
        return
    except (SaveError, ValueError, OSError, OverflowError) as error:
        parser.exit(1, f"Battleboard could not start: {error}\n")


if __name__ == "__main__":
    main()
