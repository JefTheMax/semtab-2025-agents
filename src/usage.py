def summarize(records):
    totals = {k: sum(x[k] for x in records) for k in ("input", "output", "seconds")}
    totals["tokens"] = totals["input"] + totals["output"]
    totals["calls"] = len(records)
    return totals
