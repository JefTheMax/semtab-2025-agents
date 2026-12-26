from collections import defaultdict


def measures(correct, submitted, total):
    p = correct / submitted if submitted else 0
    r = correct / total if total else 0
    return dict(
        correct=correct,
        submitted=submitted,
        targets=total,
        precision=p,
        recall=r,
        f1=2 * p * r / (p + r) if p + r else 0,
    )


def compare(gold, answers):
    truth = defaultdict(set)
    for key, value in gold:
        truth[key].add(value)
    predicted = {}
    for key, value in answers:
        if key in predicted:
            raise ValueError(("Duplicate answer", key))
        predicted[key] = value
    errors = []
    for key, allowed in truth.items():
        if predicted.get(key) not in allowed:
            errors.append([*key, "|".join(sorted(allowed)), predicted.get(key, "")])
    n = len(truth)
    result = measures(n - len(errors), len(set(predicted) & set(truth)), n)
    result.update(
        tables=len({k[0] for k in truth}),
        raw_gold=len(gold),
        duplicates=len(gold) - n,
        unscored=len(predicted.keys() - truth.keys()),
        predictions=len(predicted),
    )
    return result, errors
