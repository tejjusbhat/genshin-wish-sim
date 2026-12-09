"""Command line: python -m wishsim character --primogems 16000 --pity5 30 --guaranteed5"""
from __future__ import annotations

import argparse

from . import Banner, PlayerState, Resources, SimRequest, simulate
from .config import PRIMOGEMS_PER_FATE


def main() -> None:
    ap = argparse.ArgumentParser(prog="wishsim", description=__doc__)
    ap.add_argument("banner", choices=[b.value for b in Banner])
    ap.add_argument("--primogems", type=int, default=0)
    ap.add_argument("--intertwined", type=int, default=0, help="Intertwined Fates (character / weapon)")
    ap.add_argument("--acquaint", type=int, default=0, help="Acquaint Fates (standard)")
    ap.add_argument("--pity5", type=int, default=0)
    ap.add_argument("--pity4", type=int, default=0)
    ap.add_argument("--guaranteed5", action="store_true")
    ap.add_argument("--guaranteed4", action="store_true")
    ap.add_argument("--counter", type=int, default=1, help="Capturing Radiance counter 0-3")
    ap.add_argument("--fate-point", type=int, default=0)
    ap.add_argument("--owned", type=int, default=0, help="copies owned: 1 = C0 / R1, 7 = C6, 5 = R5")
    ap.add_argument("--goal", type=int, help="total copies wanted (max 7 = C6, 5 = R5); omit to just spend the fates")
    ap.add_argument("--trials", type=int, default=50_000)
    ap.add_argument("--seed", type=int)
    a = ap.parse_args()

    req = SimRequest(
        Banner(a.banner), Resources(a.primogems, a.intertwined, a.acquaint),
        PlayerState(pity5=a.pity5, pity4=a.pity4, guaranteed5=a.guaranteed5, guaranteed4=a.guaranteed4,
                    radiance_counter=a.counter, fate_point=a.fate_point, featured_copies=a.owned),
        goal_copies=a.goal, trials=a.trials, seed=a.seed,
    )
    d = simulate(req)
    print(f"{d['banner_label']}: {d['fates_available']} {d['fate_label']}s ({d['primogem_value']:,} primogems)")
    for key, run in d["runs"].items():
        name = key.replace("_", " ")
        if d["mode"] == "budget":
            t = run["target"]
            print(f"  {name:<20} expected copies {t['mean']:.2f}, P(>=1) {t['at_least'][1] if len(t['at_least']) > 1 else 0:.1%}, "
                  + (f"P(max) {t['p_max']:.1%}, past max {run['excess_copies']['mean']:.2f}, " if t["p_max"] is not None else "")
                  + f"bonus wishes {run['bonus_wishes']['mean']:.1f}")
        else:
            p = run["primogems_needed"]
            print(f"  {name:<20} median {p['p50']:,.0f}  p90 {p['p90']:,.0f}  p99 {p['p99']:,.0f} primogems")


if __name__ == "__main__":
    main()
