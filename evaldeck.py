"""Deterministic output contracts, coverage, and paired regressions.

These checks assess the supplied rules, not factual correctness or general
intelligence. No model/provider is called and no data leaves the machine.
"""

import json
import math

RULES = {"exact", "contains_all", "forbidden", "json_keys", "max_words"}


def wilson(successes, count, z=1.95996398454):
    if count <= 0:
        raise ValueError("count must be positive")
    proportion = successes / count
    denominator = 1 + z*z/count
    center = (proportion + z*z/(2*count)) / denominator
    radius = z * math.sqrt(proportion*(1-proportion)/count + z*z/(4*count*count)) / denominator
    return [max(0.0, center-radius), min(1.0, center+radius)]


def indexed(rows, name):
    if not isinstance(rows, list) or len(rows) > 10000:
        raise ValueError(f"{name} must be a list of at most 10000 objects")
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"{name} entries must be objects")
        key = row.get("id")
        if not isinstance(key, str) or not key.strip() or key in result:
            raise ValueError(f"{name} IDs must be nonempty unique strings")
        result[key] = row
    return result


def validate_rules(rules):
    if not isinstance(rules, dict) or not rules or set(rules)-RULES:
        raise ValueError(f"rules must contain supported checks: {sorted(RULES)}")
    for name, value in rules.items():
        if name == "exact" and not isinstance(value, str):
            raise ValueError("exact must be a string")
        if name == "max_words" and (type(value) is not int or value < 0):
            raise ValueError("max_words must be a nonnegative integer")
        if name in {"contains_all","forbidden","json_keys"}:
            if not isinstance(value,list) or not value or not all(isinstance(v,str) and v for v in value):
                raise ValueError(f"{name} must be a nonempty list of nonempty strings")


def check(output, rules):
    failures = []
    if "exact" in rules and output != rules["exact"]:
        failures.append({"check":"exact","detail":"output does not match expected text"})
    if "contains_all" in rules:
        missing = [term for term in rules["contains_all"] if term.casefold() not in output.casefold()]
        if missing:
            failures.append({"check":"contains_all","detail":missing})
    if "forbidden" in rules:
        found = [term for term in rules["forbidden"] if term.casefold() in output.casefold()]
        if found:
            failures.append({"check":"forbidden","detail":found})
    if "max_words" in rules and len(output.split()) > rules["max_words"]:
        failures.append({"check":"max_words","detail":len(output.split())})
    if "json_keys" in rules:
        try:
            parsed = json.loads(output, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
            if not isinstance(parsed,dict) or not all(key in parsed for key in rules["json_keys"]):
                failures.append({"check":"json_keys","detail":"required object keys missing"})
        except (ValueError,TypeError,RecursionError):
            failures.append({"check":"json_keys","detail":"output is not valid JSON"})
    return failures


def evaluate(cases, predictions):
    cases, predictions = indexed(cases,"cases"), indexed(predictions,"predictions")
    if not cases:
        raise ValueError("at least one evaluation case is required")
    unknown = set(predictions)-set(cases)
    if unknown:
        raise ValueError(f"outputs have unknown case IDs: {sorted(unknown)}")
    for case in cases.values():
        validate_rules(case.get("rules"))
    for prediction in predictions.values():
        if not isinstance(prediction.get("output"),str) or len(prediction["output"]) > 100000:
            raise ValueError("outputs must be strings of at most 100000 characters")
        latency = prediction.get("latency_ms")
        if latency is not None and (type(latency) not in (int,float) or not math.isfinite(latency) or latency < 0):
            raise ValueError("latency_ms must be finite and nonnegative")
    rows = []
    failure_counts = {}
    for key, case in cases.items():
        failures = ([{"check":"missing_output","detail":"no output supplied"}]
                    if key not in predictions else check(predictions[key]["output"],case["rules"]))
        for failure in failures:
            failure_counts[failure["check"]] = failure_counts.get(failure["check"],0)+1
        rows.append({"id":key,"passed":not failures,"failures":failures,
                     "latency_ms":predictions.get(key,{}).get("latency_ms")})
    passed = sum(row["passed"] for row in rows)
    latencies = sorted(row["latency_ms"] for row in rows if row["latency_ms"] is not None)
    return {"schema_version":1,"cases":len(cases),"outputs":len(predictions),
            "coverage":len(predictions)/len(cases),"passed":passed,
            "pass_rate":passed/len(cases),"pass_rate_wilson_95":wilson(passed,len(cases)),
            "latency_p95_ms":latencies[max(0,math.ceil(.95*len(latencies))-1)] if latencies else None,
            "failure_counts":failure_counts,"results":rows,
            "limitations":["Rule checks do not establish truth or semantic quality.",
                           "Wilson interval assumes approximately independent binary outcomes.",
                           "Coverage counts supplied outputs, even when they fail checks."]}


def compare_reports(baseline, candidate):
    old = indexed(baseline.get("results"),"baseline results")
    new = indexed(candidate.get("results"),"candidate results")
    if not old or set(old) != set(new):
        raise ValueError("reports must contain the same nonempty set of case IDs")
    if any(type(row.get("passed")) is not bool for row in [*old.values(),*new.values()]):
        raise ValueError("report passed fields must be booleans")
    regressions = sorted(key for key in old if old[key]["passed"] and not new[key]["passed"])
    improvements = sorted(key for key in old if not old[key]["passed"] and new[key]["passed"])
    return {"cases":len(old),"regressions":regressions,"improvements":improvements,
            "pass_rate_delta":(len(improvements)-len(regressions))/len(old),
            "unchanged":len(old)-len(improvements)-len(regressions)}


import argparse
import json
from pathlib import Path
import sys



def read(path, jsonl=False):
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("input exceeds 16 MiB")
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()] if jsonl else json.loads(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Evaluate saved AI outputs without calling a model")
    sub = parser.add_subparsers(dest="command",required=True)
    run = sub.add_parser("run")
    run.add_argument("cases",type=Path)
    run.add_argument("predictions",type=Path)
    run.add_argument("--minimum-pass-rate",type=float,default=0)
    compare = sub.add_parser("compare")
    compare.add_argument("baseline",type=Path)
    compare.add_argument("candidate",type=Path)
    compare.add_argument("--fail-on-regression",action="store_true")
    for command in (run,compare):
        command.add_argument("--output",type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            if not 0 <= args.minimum_pass_rate <= 1:
                raise ValueError("minimum pass rate must be 0..1")
            result = evaluate(read(args.cases,True),read(args.predictions,True))
            failed = result["pass_rate"] < args.minimum_pass_rate
        else:
            result = compare_reports(read(args.baseline),read(args.candidate))
            failed = bool(args.fail_on_regression and result["regressions"])
        output = json.dumps(result,indent=2,allow_nan=False)+"\n"
        if args.output:
            args.output.write_text(output,encoding="utf-8")
        else:
            print(output,end="")
        return int(failed)
    except (OSError,ValueError,TypeError,AttributeError) as error:
        print(f"error: {error}",file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
