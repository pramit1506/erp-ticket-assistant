import argparse
import json
import sys
from pathlib import Path

from .assistant import predict, view
from .search import Search, history
from .model import save


def f1(pairs):
    pairs = list(pairs)
    positives = sum(a + b for a, b in pairs)
    return 2 * sum(a and b for a, b in pairs) / positives if positives else 1.0


def evaluate(path):
    search = Search()
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    pairs = [(predict(search, r["input"]), r["gold"]) for r in rows]
    for prediction, _ in pairs:
        if "debug" in prediction:
            print(prediction["ticket_id"], prediction["debug"]["gemini"],
                  prediction["telemetry"], prediction["citations"], file=sys.stderr)
    n = len(pairs)
    if not n:
        raise ValueError("Empty evaluation data")
    hits = [any(c["id"] in g["relevant_source_ids"] for c in p["citations"])
            for p, g in pairs if g["relevant_source_ids"]]
    metrics = {
        "solvability_accuracy": sum(p["solvable_by_ai"]["value"] == g["solvable_by_ai"]
                                    for p, g in pairs) / n,
        "clarity_f1": f1((not p["clarity"]["is_clear"], not g["is_clear"]) for p, g in pairs),
        "technical_routing_f1": f1((p["requires_technical_team"], g["requires_technical_team"])
                                   for p, g in pairs),
        "citation_hit_rate": sum(hits) / len(hits) if hits else 0,
        "avg_cost_usd_per_ticket": sum(p["telemetry"]["cost_usd"] for p, _ in pairs) / n,
    }
    return dict(schema_version="1.0", candidate_name="Pramit Shrivastav", dataset=path.name,
                n_tickets=n, metrics={k: round(v, 4) for k, v in metrics.items()})


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for name, fields in dict(index=["tickets"], predict=["input", "output"],
                             evaluate=["gold", "out"], view=["predictions"]).items():
        cmd = commands.add_parser(name)
        for field in fields:
            cmd.add_argument("--" + field, type=Path, required=True)
        if name == "view":
            cmd.add_argument("--role", choices=["client", "developer", "functional", "support"],
                             required=True)
            cmd.add_argument("--ticket-id", required=True)
            cmd.add_argument("--user")
            cmd.add_argument("--assigned-to")
    args = parser.parse_args()
    if args.command == "index":
        rows = history(args.tickets)
        save(rows)
        Search()
    elif args.command == "evaluate":
        report = evaluate(args.gold)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    elif args.command == "predict":
        search = Search()
        with args.input.open(encoding="utf-8-sig") as src, args.output.open("w", encoding="utf8") as dst:
            for i, line in enumerate(src, 1):
                try:
                    ticket = json.loads(line)
                    if not isinstance(ticket, dict) or "ticket_id" not in ticket:
                        raise ValueError
                except ValueError:
                    print(f"Invalid input at line {i}", file=sys.stderr)
                    ticket = {}
                print(json.dumps(predict(search, ticket)), file=dst)
    else:
        with args.predictions.open(encoding="utf-8-sig") as src:
            for line in src:
                result = json.loads(line)
                if result["ticket_id"] == args.ticket_id:
                    print(json.dumps(view(result, args.role, args.user, args.assigned_to), indent=2))
                    return
        parser.error("Ticket not found")


if __name__ == "__main__":
    main()
