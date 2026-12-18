"""Run the review workflow without replacing the submitted metrics."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def run(*args):
    subprocess.run([sys.executable, *args], check=True)


def main():
    gold = Path("data/tickets/practice_tickets.json")
    rows = json.loads(gold.read_text(encoding="utf-8"))
    run("-m", "unittest", "-v")
    run("-m", "solution", "index", "--tickets", "data/tickets/past_tickets.json")
    with TemporaryDirectory() as folder:
        inputs = Path(folder, "tickets.jsonl")
        predictions = Path(folder, "predictions.jsonl")
        metrics = Path(folder, "metrics.json")
        with inputs.open("w", encoding="utf-8") as stream:
            for row in rows:
                print(json.dumps(row["input"]), file=stream)
        run("-m", "solution", "predict", "--input", inputs, "--output", predictions)
        with predictions.open(encoding="utf-8") as stream:
            ids = [json.loads(line)["ticket_id"] for line in stream]
        if ids != [row["input"]["ticket_id"] for row in rows]:
            raise ValueError("Prediction IDs do not match the input sequence")
        print(f"Checked {len(ids)} predictions. Example client view:")
        run("-m", "solution", "view", "--predictions", predictions,
            "--ticket-id", ids[0], "--role", "client")
        run("-m", "solution", "evaluate", "--gold", gold, "--out", metrics)
        print("Fresh evaluation:", metrics.read_text(encoding="utf-8"))
        print("Checking committed submission and fresh prediction format:")
        run("validation/validate_submission.py", "--submission", "submission/",
            "--predictions", predictions)


if __name__ == "__main__":
    main()
