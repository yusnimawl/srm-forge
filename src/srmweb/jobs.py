"""Job runner: one thread per lane, FIFO within a lane, progress kept in memory.

The main lane runs search, evaluate, validate, losses, control and hil_flash; the quick lane runs animate, so an
animation never waits behind a map build; the study lane runs study and study_backfill, so a study of hours never
blocks an evaluation."""
from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from pydantic import BaseModel

from srmapp.case import LIMIT_FIELDS, evaluate_design, reference_design, validate_case
from srmapp.evaluate import StageTwoGrid
from srmapp.losses import efficiency_map
from srmapp.pipeline import SearchSettings, run_search
from srmapp.study import (LOW_DISK, MIN_FREE_BYTES, OUTPUT, StudySpec, backfill, check_cache_dir, lock_folder,
                          read_lines, repair_tail, run_all, run_keys, settings_for)
from srmapp.sizing.estimates import J_LIMIT
from srmapp.sizing.winding import Winding
from srmcore.model.design import RegionMaterials
from srmsil import run as sil_run
from srmsil.hil import HilError
from srmsil.hil.build import build_and_flash
from srmsil.tables import MotorData
from srmweb.cases import RATING_BUDGET_S
from srmweb.config import Settings, is_loopback
from srmweb.quick import QuickLane
from srmweb.frames import frame_task
from srmweb.schemas import (AnimateRequest, ControlRequest, EvaluateRequest, HilFlashRequest, LossesRequest, MotorIn,
                             SearchRequest, StudyRequest, ValidateRequest)
from srmweb import thermal_files
from srmweb.serialize import evaluation_json, search_result_json, to_json
from srmweb.store import ACTIVE, FINAL, RESUMABLE, Store  # noqa: F401  (status groups are defined in store)

Progress = dict

_log = logging.getLogger(__name__)

_STORE_INTERVAL_S = 1.0
_INITIAL = dict(status="running", designs_done=0, designs_total=0, points_done=0,
                points_total=0, message="")

STEPS: dict[str, tuple[str, ...]] = {
    "evaluate": ("queued", "mesh", "mapping", "winding", "strokes", "thermal", "saved"),
    "validate": ("queued", "map", "checks", "saved"),
    "animate": ("queued", "frames", "saved"),
    "control": ("queued", "compile", "simulate", "saved"),
    "search": ("queued", "sampling", "designs", "pareto", "saved"),
    "losses": ("queued", "strokes", "fields", "losses", "saved"),
    "hil_flash": ("queued", "build", "flash", "saved"),
    "study": ("queued", "designs", "rating", "saved"),
    "study_backfill": ("queued", "backfill", "saved"),
}
_ETA_MIN_FRACTION = 0.05
_ETA_STEPS = ("mapping", "frames", "fields", "winding", "thermal")   # the steps whose point counts are the work done
_STEP_PACED = ("winding", "thermal")   # the steps whose pace is measured from their own start, not the job's


def initial_progress(kind: str) -> dict:
    """Progress of a job that has not started: its step ids and the first step."""
    steps = list(STEPS.get(kind, ("queued", "saved")))
    return dict(_INITIAL, status="queued", steps=steps, step=steps[0])


class QueueFull(Exception):
    pass


class Reporter:
    """Latest progress of one running job plus its cancel flag."""

    def __init__(self, store: Store, job_id: str, kind: str = ""):
        self.store, self.job_id = store, job_id
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._fields = dict(initial_progress(kind), status="running")
        self._version = 0
        self._t0 = self._step_t0 = time.monotonic()
        self._last_write = float("-inf")

    def progress(self, **fields) -> None:
        """Record the fields. The store is written at most once per interval, except for a step change and for the
        last point of a count, which a reader must not miss: a long step without points may follow either."""
        with self._lock:
            step_changed = "step" in fields and fields["step"] != self._fields["step"]
            if step_changed:
                self._step_t0 = time.monotonic()
            self._fields.update(fields)
            self._version += 1
            done, total = self._fields["points_done"], self._fields["points_total"]
            complete = "points_done" in fields and total > 0 and done >= total
            due = step_changed or complete or time.monotonic() - self._last_write >= _STORE_INTERVAL_S
        if due:
            self.flush()

    def cancel(self) -> None:
        self._cancel.set()

    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def snapshot(self) -> tuple[int, Progress]:
        with self._lock:
            elapsed = time.monotonic() - self._t0
            step_elapsed = time.monotonic() - self._step_t0
            eta = self._fields["eta_s"] if "eta_s" in self._fields else self._eta(elapsed, step_elapsed)
            return self._version, dict(self._fields, elapsed_s=elapsed, step_elapsed_s=step_elapsed, eta_s=eta)

    def _eta(self, elapsed: float, step_elapsed: float) -> float | None:
        """Time left at the average pace so far, once 5 % of the points are done; only in the point-counted steps.
        The pace of the steps in `_STEP_PACED` counts from the start of the step, the others from the job's."""
        done, total = self._fields["points_done"], self._fields["points_total"]
        step = self._fields["step"]
        if total <= 0 or done < _ETA_MIN_FRACTION * total or step not in _ETA_STEPS:
            return None
        return (step_elapsed if step in _STEP_PACED else elapsed) / done * (total - done)

    def flush(self) -> None:
        self._last_write = time.monotonic()
        self.store.set_progress(self.job_id, self.snapshot()[1])


LANE_OF = {"animate": "quick", "study": "study", "study_backfill": "study"}
LANES = ("main", "quick", "study")


def lane_of(kind: str) -> str:
    return LANE_OF.get(kind, "main")


@dataclass(frozen=True)
class JobContext:
    settings: Settings
    quick: QuickLane


class JobRunner:
    def __init__(self, store: Store, settings: Settings,
                 run_fn: Callable[[str, dict, Reporter, JobContext], dict] | None = None,
                 quick: QuickLane | None = None):
        self._store, self._settings = store, settings
        self.quick = quick or QuickLane()
        self._ctx = JobContext(settings, self.quick)
        self._run_fn = run_fn or run_job
        self._cond = threading.Condition()
        self._queue: dict[str, deque[str]] = {lane: deque() for lane in LANES}
        self._running: dict[str, tuple[str, Reporter] | None] = dict.fromkeys(LANES)
        self._stopping = False
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        self._store.mark_running_interrupted()
        with self._cond:
            for j in reversed(self._store.list_jobs()):
                if j["status"] == "queued":
                    self._queue[lane_of(j["kind"])].append(j["id"])
        for lane in LANES:
            name = "srmweb-jobs" if lane == "main" else f"srmweb-jobs-{lane}"
            thread = threading.Thread(target=self._loop, args=(lane,), name=name, daemon=True)
            self._threads.append(thread)
            thread.start()

    def stop(self, timeout: float = 10.0) -> None:
        with self._cond:
            self._stopping = True
            for running in self._running.values():
                if running:
                    running[1].cancel()
            self._cond.notify_all()
        self.quick.stop()
        for thread in self._threads:
            thread.join(timeout)

    def queue_position(self, job_id: str) -> int | None:
        """1 = next in its lane; None when the job is not waiting."""
        with self._cond:
            for queue in self._queue.values():
                if job_id in queue:
                    return list(queue).index(job_id) + 1
        return None

    def submit(self, kind: str, request: dict) -> str:
        lane = lane_of(kind)
        with self._cond:
            if len(self._queue[lane]) >= self._settings.queue_max:
                raise QueueFull(f"{len(self._queue[lane])} jobs already queued")
            job_id = self._store.create_job(kind, request)
            self._store.set_progress(job_id, dict(initial_progress(kind), elapsed_s=0.0, eta_s=None))
            self._queue[lane].append(job_id)
            self._cond.notify_all()
        return job_id

    def cancel(self, job_id: str) -> bool:
        with self._cond:
            for running in self._running.values():
                if running and running[0] == job_id:
                    running[1].cancel()
                    return True
            for queue in self._queue.values():
                if job_id in queue:
                    queue.remove(job_id)
                    self._store.set_status(job_id, "cancelled")
                    return True
        return False

    def lane_states(self) -> dict[str, tuple[str | None, int]]:
        with self._cond:
            return {lane: (self._running[lane][0] if self._running[lane] else None, len(self._queue[lane]))
                    for lane in LANES}

    def busy(self, lane: str = "main") -> bool:
        with self._cond:
            return self._running[lane] is not None

    def progress(self, job_id: str) -> tuple[int, Progress] | None:
        with self._cond:
            runs = list(self._running.values())
        for running in runs:
            if running and running[0] == job_id:
                return running[1].snapshot()
        return None

    def _loop(self, lane: str) -> None:
        while True:
            with self._cond:
                while not self._queue[lane] and not self._stopping:
                    self._cond.wait()
                if self._stopping:
                    return
                job_id = self._queue[lane].popleft()
                reporter = Reporter(self._store, job_id, self._kind_of(job_id))
                self._running[lane] = (job_id, reporter)
            try:
                self._run(job_id, reporter)
            except Exception as exc:  # a store error must not end the worker
                _log.exception("job %s failed outside its run function", job_id)
                try:
                    self._store.set_status(job_id, "failed", error=f"{type(exc).__name__}: {exc}")
                except Exception:
                    _log.exception("could not mark job %s failed", job_id)
            finally:
                with self._cond:
                    self._running[lane] = None

    def _kind_of(self, job_id: str) -> str:
        job = self._store.get_job(job_id)
        return "" if job is None else job["kind"]

    def _run(self, job_id: str, reporter: Reporter) -> None:
        job = self._store.get_job(job_id)
        if job is None:  # deleted while queued
            return
        self._store.set_status(job_id, "running")
        status, error = "done", None
        try:
            result = self._run_fn(job["kind"], job["request"], reporter, self._ctx)
            cancelled = bool(result.get("cancelled"))
            if cancelled:   # a cancelled evaluation must not mark its case as evaluated
                self._store.put_result(job_id, result, kind=job["kind"])
            elif job["kind"] == "evaluate":
                self._store.attach_evaluation(job["request"]["case_id"], job_id, result)
            else:   # an animation, a control run or a flash belongs to its job
                case_id = None if job["kind"] in ("animate", "control", "hil_flash") else job["request"].get("case_id")
                self._store.put_result(job_id, result, kind=job["kind"], case_id=case_id)
            if cancelled:
                status = "interrupted" if self._stopping else "cancelled"
        except Exception as exc:
            status, error = "failed", f"{type(exc).__name__}: {exc}"
        reporter.progress(status=status, **({"step": "saved"} if status == "done" else {}))
        reporter.flush()
        self._store.set_status(job_id, status, error=error)


def run_job(kind: str, request: dict, reporter: Reporter, ctx: JobContext) -> dict:
    if kind not in KINDS:
        raise ValueError(f"unknown job kind {kind!r}")
    model, fn = KINDS[kind]
    return fn(model.model_validate(request), reporter, ctx)


def run_search_job(req: SearchRequest, reporter: Reporter, ctx: JobContext) -> dict:
    settings = ctx.settings
    s = req.settings
    given = {k: getattr(s, k) for k in LIMIT_FIELDS if getattr(s, k) is not None}
    grid = {"grid": StageTwoGrid(*req.grid)} if req.grid else {}
    ss = SearchSettings(
        n_candidates=s.n_candidates, seed=s.seed, shortlist=s.shortlist, preset=s.preset,
        materials=RegionMaterials(stator=s.stator, rotor=s.rotor), thermal=req.thermal, **grid, **given)

    def on_design(done: int, total: int) -> None:
        reporter.progress(step="pareto" if done == total else "designs", designs_done=done,
                          designs_total=total, message=f"design {done}/{total}")

    def on_point(design: int, designs: int, done: int, total: int) -> None:
        reporter.progress(step="designs", designs_done=design - 1, designs_total=designs, points_done=done,
                          points_total=total, message=f"design {design}/{designs}")

    reporter.progress(step="sampling", message="sampling candidates")
    keys: dict[str, str] = {}

    def on_fields(candidate_id: str, fields) -> None:
        keys[candidate_id] = thermal_files.fields_key(reporter.job_id, candidate_id)
        thermal_files.write(settings.cache_dir, keys[candidate_id], fields)

    result = run_search(req.requirements, ss, workers=settings.workers, cache_dir=settings.cache_dir,
                        progress=on_design, point_progress=on_point, cancel=reporter.cancelled,
                        on_fields=on_fields)
    return search_result_json(result, keys)


def run_evaluate_job(req: EvaluateRequest, reporter: Reporter, ctx: JobContext) -> dict:
    settings = ctx.settings
    t0 = time.monotonic()
    last = scan_start = scan_end = rating_start = None
    counts = (0, 0)

    def on_point(done: int, total: int) -> None:
        nonlocal last, counts
        last, counts = time.monotonic(), (done, total)
        reporter.progress(step="mapping" if done < total else "winding", points_done=done, points_total=total,
                          message="mapping" if done < total else "choosing the winding")

    def on_scan() -> None:   # the map is complete, built or cached
        nonlocal scan_start
        scan_start = time.monotonic()
        reporter.progress(step="winding", points_done=0, points_total=0, message="choosing the winding")

    def on_winding(done: int, total: int) -> None:
        reporter.progress(step="winding", points_done=done, points_total=total,
                          message=f"choosing the winding, {done} of {total} drive evaluations")

    def on_thermal(step: str, done: int, total: int) -> None:
        nonlocal scan_end, rating_start
        if scan_end is None:   # the scan time leaves out the rating
            scan_end = rating_start = time.monotonic()
        if step == "strokes":   # the stroke count is not known up front, so total = done
            reporter.progress(step="strokes", points_done=done, points_total=total,
                              message=f"rating: {done} stroke solves")
        elif step == "thermal":
            reporter.progress(step="thermal", points_done=done, points_total=total,
                              message=f"rating: speed {done} of {total}")
        else:   # the winding checks run inside whichever step is current; the stepper never moves back
            reporter.progress(message=f"rating the windings, {done} of {total}")

    key = None

    def on_fields(fields) -> None:
        nonlocal key
        key = thermal_files.fields_key(reporter.job_id, req.case_id)
        thermal_files.write(settings.cache_dir, key, fields)

    reporter.progress(step="mesh", message="meshing")
    grid = {"grid": StageTwoGrid(*req.grid)} if req.grid else {}
    ev = evaluate_design(req.inputs, case_id=req.case_id, workers=settings.workers, cache_dir=settings.cache_dir,
                         progress=on_point, cancel=reporter.cancelled, on_scan=on_scan, scan_progress=on_winding,
                         thermal_progress=on_thermal, thermal=req.thermal, fields_out=on_fields, **grid)
    if ev.status == "cancelled":
        return {"cancelled": True}
    if last is not None and counts[0] == counts[1]:  # a cached or partial map is no timing
        reporter.store.add_map_time(req.inputs.design.mesh.preset, last - t0)
    if scan_start is not None:
        mode = "auto" if req.inputs.winding == "auto" else "fixed"
        reporter.store.add_scan_time(mode, (time.monotonic() if scan_end is None else scan_end) - scan_start)
    if rating_start is not None and ev.rating is not None and ev.thermal_check is not None \
            and ev.thermal_check.holds:
        reporter.store.add_rating_time(req.inputs.design.mesh.preset, time.monotonic() - rating_start)
    return evaluation_json(ev, fields_key=key, requirements=req.inputs.requirements)


def run_validate_job(req: ValidateRequest, reporter: Reporter, ctx: JobContext) -> dict:
    settings = ctx.settings
    reporter.progress(step="map", message="validating (about 1 h)")
    return to_json(validate_case(req.inputs, workers=settings.workers, cache_dir=settings.cache_dir,
                                 on_checks=lambda: reporter.progress(step="checks")))


def run_animate_job(req: AnimateRequest, reporter: Reporter, ctx: JobContext) -> dict:
    """Phase A from the unaligned to the aligned position, one cached field frame per angle."""
    n_r = req.inputs.design.machine.n_rotor_poles
    design = reference_design(req.inputs)
    angles = np.linspace(math.pi / n_r, 2 * math.pi / n_r, req.frames)
    psi, torque, status = [], [], []
    probes: dict[str, list[float]] = {}
    for n, angle in enumerate(angles, 1):
        if reporter.cancelled():
            return {"cancelled": True}
        reporter.progress(step="frames", points_done=n - 1, points_total=req.frames, message=f"frame {n}/{req.frames}")
        frame = ctx.quick.run(frame_task, design, float(angle), req.coil_current, ctx.settings.cache_dir)
        psi.append(frame.psi * req.k)
        torque.append(frame.torque)
        status.append(frame.status)
        for zone, value in frame.probes.items():
            probes.setdefault(zone, []).append(value)
    reporter.progress(points_done=req.frames, points_total=req.frames, message=f"frame {req.frames}/{req.frames}")
    return {"case_id": req.case_id, "current_a": req.current_a, "angles": [float(a) for a in angles],
            "psi": psi, "torque": torque, "status": status, "probes": probes}


def run_control_job(req: ControlRequest, reporter: Reporter, ctx: JobContext) -> dict:
    """Compile the controller and run the scenario in a child process; the run is stored beside the cache."""
    if req.controller not in sil_run.REFERENCE and not is_loopback(ctx.settings.host):
        raise ValueError(CUSTOM_REFUSED)
    m = motor_data(req.motor)
    reporter.progress(step="compile", message="compiling the controller")
    try:
        res = sil_run.run(m, req.controller, req.scenario, cache_dir=ctx.settings.cache_dir,
                          on_compiled=lambda: reporter.progress(step="simulate", message="simulating"),
                          cancel=reporter.cancelled)
    except sil_run.SimCancelled:
        return {"cancelled": True}
    run_file = ctx.settings.cache_dir / "sil" / "runs" / f"{reporter.job_id}.npz"
    run_file.parent.mkdir(parents=True, exist_ok=True)
    sil_run.save(res, run_file)
    return {"case_id": req.case_id, "controller": res.controller, "summary": to_json(res.summary),
            "source_hash": res.source_hash, "compile_log": res.compile_log, "run_file": str(run_file)}


CUSTOM_REFUSED = "custom controllers run only when srmweb is bound to a loopback host"
HIL_REFUSED = "the HIL rig runs only when srmweb is bound to a loopback host"
LOG_TAIL = 4000


def motor_data(motor: MotorIn) -> MotorData:
    return MotorData(np.asarray(motor.angles), np.asarray(motor.currents), np.asarray(motor.psi),
                     np.asarray(motor.torque), motor.resistance, motor.n_phases, motor.n_rotor_poles,
                     motor.bus_voltage)


def run_hil_flash_job(req: HilFlashRequest, reporter: Reporter, ctx: JobContext) -> dict:
    """Compile both firmwares, then compile and upload them (PlatformIO, srmsil.hil.build). A failed build or upload
    fails the job with the end of the PlatformIO log."""
    if not is_loopback(ctx.settings.host):
        raise ValueError(HIL_REFUSED)
    m = motor_data(req.motor)
    for step, upload in (("build", False), ("flash", True)):
        if reporter.cancelled():
            return {"cancelled": True}
        reporter.progress(step=step, message="compiling the firmware" if step == "build" else "flashing both boards")
        res = build_and_flash(req.controller, m, req.scenario, req.modes, cache_dir=ctx.settings.cache_dir,
                              upload=upload)
        if not res.ok:
            raise HilError(f"{step} failed:\n{res.log[-LOG_TAIL:]}")
    return {"case_id": req.case_id, "controller": req.controller, "modes": req.modes.model_dump(),
            "firmware_hash": res.firmware_hash, "log": res.log[-LOG_TAIL:]}


def run_losses_job(req: LossesRequest, reporter: Reporter, ctx: JobContext) -> dict:
    """Efficiency map of an evaluated case. `efficiency_map` reads only the status, the winding and the current-density
    limit of the evaluation, which are rebuilt from the stored one."""
    body = reporter.store.case_result(req.case_id, "evaluate")
    if body is None or body.get("status") != "ok" or not body.get("winding"):
        raise ValueError("the case has no evaluation")
    evaluation = SimpleNamespace(status=body["status"], winding=Winding(**body["winding"]),
                                 j_limit=body.get("j_limit") or J_LIMIT)

    def on_progress(step: str, done: int, total: int) -> None:
        reporter.progress(step=step, points_done=done, points_total=total, message=f"{step} {done}/{total}")

    try:
        result = efficiency_map(req.inputs, evaluation, n_speeds=req.n_speeds, n_torques=req.n_torques,
                                workers=ctx.settings.workers, cache_dir=ctx.settings.cache_dir,
                                progress=on_progress, cancel=reporter.cancelled)
    except InterruptedError:
        return {"cancelled": True}
    return to_json(result)


def _numbers(xs) -> list[float]:
    return [x for x in xs if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)]


def study_eta(own: list[float], earlier: list[float], designs_left: int, rating_s: float,
              finalists_left: int) -> float | None:
    """Time left: the mean design time (this study's once it has 3 designs, else earlier studies') per design left
    plus the rating time per finalist left; None with no design time at all."""
    own, earlier = _numbers(own), _numbers(earlier)
    pool = own if len(own) >= 3 else earlier
    if not pool:
        return None
    return sum(pool) / len(pool) * max(designs_left, 0) + rating_s * max(finalists_left, 0)


def run_study_job(req: StudyRequest, reporter: Reporter, ctx: JobContext) -> dict:
    """Run a stored study to its end or until cancelled; run again to resume (the folder's lines are the state)."""
    store, settings = reporter.store, ctx.settings
    study = store.get_study(req.study_id)
    if study is None:
        raise ValueError(f"study {req.study_id} not found")
    if study["spec"] is None:
        raise ValueError("an imported study without a spec cannot run")
    spec = StudySpec.model_validate(study["spec"])
    cache = check_cache_dir(settings.study_cache_path())
    out_dir = Path(study["dir"])
    keys = run_keys(spec)
    ratios = spec.speed.ratios if spec.speed else (1.0,)
    per_ratio = len(spec.seeds) * len(spec.coolings)
    sets = settings_for(spec, spec.seeds[0])
    designs_total = len(keys) * sets.shortlist
    rated_total = len(ratios) * len(spec.coolings) * spec.finalists if spec.rate else 0   # magnetic only: no rating
    rating_s = (lambda t: sum(t) / len(t) if t else RATING_BUDGET_S[sets.preset])(
        _numbers(store.recent_rating_times(sets.preset)))
    earlier = _numbers(store.recent_design_seconds(sets.preset, 20))
    state = SimpleNamespace(own=[], designs=0, rated=0, runs=set(), ratio_runs={}, ratio_rated={}, rating=False,
                            design=None, points=(0, 0))

    def current_key():
        key = next((k for k in keys if tuple(k) not in state.runs), keys[-1])
        return {"ratio": key.ratio, "cooling": key.cooling, "seed": key.seed}

    def publish() -> None:
        left = designs_total - state.designs
        reporter.progress(
            step="rating" if state.rating else "designs", designs_done=state.designs, designs_total=designs_total,
            rated_done=state.rated, rated_total=rated_total, run_key=current_key(), current_design=state.design,
            points_done=state.points[0], points_total=state.points[1],
            eta_s=study_eta(state.own, earlier, left, rating_s, rated_total - state.rated),
            message=f"design {state.designs}/{designs_total}, rated {state.rated}/{rated_total}")

    def tally(line: dict, new: bool) -> None:
        kind, ratio = line.get("kind"), line.get("ratio")
        if kind == "design":
            if line.get("stack_index"):   # a swept stack of a cross-section counted at its stack-0 line
                return
            state.designs += 1
            state.rating = False
            if new and isinstance(line.get("seconds"), (int, float)):
                state.own.append(line["seconds"])
        elif kind == "run":
            state.runs.add((ratio, line["cooling"], line["seed"]))
            state.ratio_runs[ratio] = state.ratio_runs.get(ratio, 0) + 1
            state.rating = state.ratio_runs[ratio] >= per_ratio
        elif kind == "rated":
            state.rated += 1
            state.ratio_rated[ratio] = state.ratio_rated.get(ratio, 0) + 1
            state.rating = state.ratio_rated[ratio] < len(spec.coolings) * spec.finalists

    def safe(fn):
        """The engine calls these inside the evaluator's error handler, so a raise would write a failed line for a
        design or finalist that was fine."""
        def call(*a):
            try:
                fn(*a)
            except Exception:
                _log.exception("study progress callback failed")
        return call

    def on_line(line: dict) -> None:
        tally(line, True)
        publish()

    def on_current(design, done: int, total: int) -> None:
        state.design, state.points = design, (done, total)
        publish()

    path = out_dir / OUTPUT
    with lock_folder(out_dir):
        repair_tail(path)
        for line in read_lines(path):
            tally(line, False)
        safe(publish)()
        finished = run_all(spec, out_dir, cache_dir=cache, workers=settings.workers, stop=reporter.cancelled,
                           on_line=safe(on_line), on_current=safe(on_current))
    if finished:
        return {"study_id": req.study_id, "finished": True}
    if LOW_DISK and not reporter.cancelled():
        raise ValueError(f"stopped: {LOW_DISK[0] / 2**30:.0f} GB free on {cache}, below "
                         f"{MIN_FREE_BYTES / 2**30:.0f} GB; free space and run again to resume")
    return {"cancelled": True}


def run_study_backfill_job(req: StudyRequest, reporter: Reporter, ctx: JobContext) -> dict:
    """Add the stage-2 goal fields to a study's old lines from the maps in the study cache (`srmapp.study.backfill`);
    a map that is not there leaves its line as it is."""
    study = reporter.store.get_study(req.study_id)
    if study is None:
        raise ValueError(f"study {req.study_id} not found")
    if study["spec"] is None:
        raise ValueError("a study without a spec cannot be backfilled")
    spec = StudySpec.model_validate(study["spec"])
    cache = check_cache_dir(ctx.settings.study_cache_path())
    reporter.progress(step="backfill", points_done=0, points_total=0)
    got = backfill(spec, Path(study["dir"]), cache_dir=cache, workers=ctx.settings.workers, stop=reporter.cancelled,
                   progress=lambda i, n: reporter.progress(step="backfill", points_done=i, points_total=n,
                                                           message=f"line {i}/{n}"))
    out = {"study_id": req.study_id, "filled": got.filled, "missing": got.missing, "skipped": got.skipped,
           "skip_reasons": dict(got.reasons)}
    return {**out, "cancelled": True} if reporter.cancelled() else out


KINDS: dict[str, tuple[type[BaseModel], Callable[[BaseModel, Reporter, JobContext], dict]]] = {
    "search": (SearchRequest, run_search_job),
    "evaluate": (EvaluateRequest, run_evaluate_job),
    "validate": (ValidateRequest, run_validate_job),
    "animate": (AnimateRequest, run_animate_job),
    "control": (ControlRequest, run_control_job),
    "losses": (LossesRequest, run_losses_job),
    "hil_flash": (HilFlashRequest, run_hil_flash_job),
    "study": (StudyRequest, run_study_job),
    "study_backfill": (StudyRequest, run_study_backfill_job),
}
