"""Elitist NSGA-II selection at matched mean field torque with mixed continuous and topology variables."""
import math

import numpy as np

from srmapp.pareto import pareto_mask
from srmcore.model.design import RadialSRMParams
from .geometry import Shape, baseline, section
from .screen import options
from .study import publish, store_section


def rank_and_distance(values):
    v = np.asarray(values, dtype=float)
    if v.ndim != 2 or not np.isfinite(v).all():
        raise ValueError("expected a finite objective matrix")
    remaining = np.arange(len(v))
    ranks, crowd = np.zeros(len(v), int), np.zeros(len(v))
    rank = 0
    while remaining.size:
        mask = pareto_mask(v[remaining], [False]*v.shape[1])
        members = remaining[mask]
        ranks[members] = rank
        if len(members) < 3:
            crowd[members] = np.inf
        for column in v.T:
            order = members[np.argsort(column[members], kind="stable")]
            sorted_values = column[order]
            span = sorted_values[-1]-sorted_values[0]
            if span > 0:
                crowd[order[[0,-1]]] = np.inf
                crowd[order[1:-1]] += (sorted_values[2:]-sorted_values[:-2])/span
        remaining = remaining[~mask]
        rank += 1
    return ranks, crowd


def match(m, em, target, stacks, rms_cap):
    """The shortest stack reaching the target under imposed currents, within this sweep."""
    length = m.stack_length*1000*target/em["torque_nm"]
    if not (min(stacks) <= length <= max(stacks)):
        return None
    point, = options(m,em,[length],rms_cap)
    # The stack grid and matched search have different objective sets.
    point.pop("front")
    return None if point["excluded"] else point


def breed(a, b, rng, diameter):
    """Blend continuous genes and mutate both dimensions and the existence of pockets."""
    def blend(x, y, lo, hi, sigma):
        z = x + rng.uniform(-.25,1.25)*(y-x)
        if rng.random() < .45:
            z += rng.normal(0,sigma)
        return round(float(np.clip(z,lo,hi)),2)

    def pocket(x, y, maximum):
        z = rng.choice([x,y])
        if rng.random() < .25:
            z = rng.uniform(1,maximum) if z == 0 else 0
        return blend(z,z,.9,maximum,.3) if z else 0.

    def flank(x,y,stator):
        z = blend(x,y,0 if stator else -2.2,3.0 if stator else 1.9,.65)
        if rng.random() < .24:
            z = rng.uniform(1.5,2.5) if stator else rng.choice([-1,1])*rng.uniform(1.,1.7)
        return round(float(z),2) if abs(z)>=(1.25 if stator else .85) else 0.

    od = blend(a.od_mm,b.od_mm,*diameter,5.)
    return Shape(od,blend(a.rotor_od_mm,b.rotor_od_mm,.43*od,.59*od,4.),
                 blend(a.stator_arc_deg,b.stator_arc_deg,17.,25.,1.3),
                 blend(a.rotor_arc_deg,b.rotor_arc_deg,15.1,21.,1.2),
                 flank(a.stator_inset,b.stator_inset,True),flank(a.rotor_inset,b.rotor_inset,False),
                 pocket(a.stator_window,b.stator_window,3.),pocket(a.rotor_window,b.rotor_window,2.))


def scores(item):
    p = item["matched"]
    return [p["mass_kg"], p["iron_w"]+p["dc_w"], p["ripple"], -p["saliency"]]


def select(pool, size):
    eligible = [s for s in pool if s.get("matched")]
    if len(eligible)<2:
        raise ValueError("need two survivors at matched torque")
    rank, distance = rank_and_distance([scores(s) for s in eligible])
    for s,r,d in zip(eligible,rank,distance):
        s["rank"] = int(r)
        s["distance"] = float(d) if np.isfinite(d) else None
    return [eligible[i] for i in np.lexsort((-distance,rank))[:size]]


def _genes(s):
    m = baseline()
    return Shape(**(s["shape"] | dict(od_mm=s["od"], rotor_od_mm=s["rotor"],
                  stator_arc_deg=s["shape"]["stator_arc_deg"] or math.degrees(m.stator_pole_arc),
                  rotor_arc_deg=s["shape"]["rotor_arc_deg"] or math.degrees(m.rotor_pole_arc))))


def evolve(report,path,generations,children,seed,diameter,workers,solve_pending):
    sections = report["sections"]
    if not sections or sections[0]["name"] != "Reference" or sections[0]["status"] != "solved":
        raise ValueError("missing solved reference")
    rng = np.random.default_rng(seed)
    base = baseline()
    target = sections[0]["torque_nm"]

    def evaluate_matches(items):
        for s in items:
            if s["status"] == "solved":
                m = RadialSRMParams.model_validate_json((path.parent/(s["key"]+".json")).read_bytes())
                s["matched"] = match(m,s,target,report["stacks"],report["rms_cap"])

    evaluate_matches(sections)
    population = select(sections,len(sections))
    size = len(population)
    seen = {_genes(s) for s in sections}
    for generation in range(1,generations+1):
        population = select(population,size)
        report["state"] = "preparing"
        batch = []
        for attempt in range(children*15):
            if len(batch)==children:
                break
            # Population order is rank ascending, crowding descending.
            def winner():
                i,j = rng.choice(len(population),2,replace=False)
                return population[min(i,j)]
            a,b = winner(),winner()
            child = breed(_genes(a),_genes(b),rng,diameter)
            if child in seen:
                continue
            seen.add(child)
            try:
                m = section(base,child)
                for loop in (m.iron.stator_bore,m.iron.rotor_outer,*m.iron.stator_holes,*m.iron.rotor_holes):
                    if any(abs(math.dist(e.start,e.center)-math.dist(e.end,e.center)) >= 1e-7
                           for e in loop if e.kind=="arc"):
                        raise ValueError("CAD arc radius mismatch")
            except ValueError as exc:
                report["rejected"].append(f"G{generation} trial {attempt+1} — {exc}")
                continue
            item = store_section(path,len(sections),f"G{generation} · {len(batch)+1:02}",child,m)
            item.update(parents=[a["key"],b["key"]],generation=generation)
            batch.append(item)
            sections.append(item)
            publish(report,path)
        if not batch:
            raise ValueError("no valid offspring in the proposal budget")
        solve_pending(report,path,report["stacks"],report["rms_cap"],report["samples"],workers)
        evaluate_matches(batch)
        population = select(population+batch,size)
        report.setdefault("generations",[]).append([s["key"] for s in population])
        publish(report,path)
