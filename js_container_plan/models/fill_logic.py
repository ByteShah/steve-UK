import math

from odoo.tools import float_round

EPS = 1e-9

# what happens to a line
WHOLE = "whole"          # the whole unplanned quantity fits
PARTIAL = "partial"      # only a part fits
NO_ROOM = "no_room"      # not even one step fits in the free space
NO_SPLIT = "no_split"    # the product may not be split and the line does not fit
NO_VOLUME = "no_volume"  # the product has no volume


def split_step(split_type, pack_size, rounding):
    """Smallest quantity that may be loaded, or None when the line must go whole."""
    if split_type == "decimal":
        return rounding or 0.01
    if split_type == "pack":
        return pack_size or 1.0
    if split_type == "none":
        return None
    return 1.0


def plan_fill(free, lines):
    """Fill `free` volume from `lines`, in the order given (oldest first).

    Every line is tried in turn: loaded whole when it fits, loaded partly when it does not
    (a whole number of steps), skipped when nothing fits. Later lines still get the gap that
    an earlier line left, so the container carries as many products as possible.

    lines: list of dicts with key, unplanned, unit_volume, split_type, pack_size, rounding
    returns {key: (quantity, class)}
    """
    result = {}
    for line in lines:
        key, unplanned, unit_volume = line["key"], line["unplanned"], line["unit_volume"]
        if unit_volume <= EPS:
            result[key] = (0.0, NO_VOLUME)
            continue
        if free <= EPS:
            result[key] = (0.0, NO_ROOM)
            continue
        if unplanned * unit_volume <= free + EPS:
            result[key] = (unplanned, WHOLE)
            free -= unplanned * unit_volume
            continue
        step = split_step(line["split_type"], line["pack_size"], line["rounding"])
        if step is None:
            result[key] = (0.0, NO_SPLIT)
            continue
        steps = math.floor(free / unit_volume / step + EPS)
        qty = min(unplanned, float_round(steps * step, precision_rounding=line["rounding"] or 0.01))
        if qty <= EPS:
            result[key] = (0.0, NO_ROOM)
            continue
        result[key] = (qty, PARTIAL)
        free -= qty * unit_volume
    return result
