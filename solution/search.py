import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

PAST = Path("data/tickets/past_tickets.json")
from .model import CACHE, LocalModel, read
CODE = re.compile(r"\b[a-z]{2,6}(?:-[a-z]+)*-\d{3,}\b", re.I)
PREFIX = dict(fin="finance", inv="inventory", sal="sales", prc="procurement",
              hr="hr_payroll", sys="other")
VOCAB = {
    "finance": "cash voucher payment account ledger bank balance expense receipt bill finance month",
    "inventory": "stock store warehouse loan tool shelf batch pallet serial count inventory reservation",
    "sales": "customer sales credit delivery packing picking salesperson invoice discount government",
    "procurement": "supplier buyer buying procurement purchase approver vendor quotation",
    "hr_payroll": "employee hr attendance salary staff payroll leave badge payslip pay department joining",
    "other": "portal profile auditor attachment export company timezone",
}
STOP = set("""a the and of or for on if in to this that it is was be are have had has can
cannot cant not from do does by at an with my our i we you he after but before as
when into then still since please pls help need check issue problem working work
urgent again wrong today yesterday now system erp error fix getting showing shows
says screen page there here what why how me us all only will no so its just""".split())
ALIASES = dict(wage="pay", salary="pay", slip="payslip", vendor="supplier",
               quotation="quote", cancelled="cancel", stopped="stop", telephone="phone",
               contactable="contact", warehouse="store", printing="print", printed="print",
               download="export", missing="empty", blank="empty", blocked="block",
               valuation="value", updated="update", box="carton", day="date", voided="cancel", expired="expiry",
               beyond="past", surplus="extra", duplicate="twice", doubled="twice")


def terms(text):
    words = re.findall(r"[a-z]+(?:-[a-z]+)*-\d+|[a-z]+|\d+\.\d+\.\d+", text.lower().replace("use-by", "expiry"))
    result = set()
    for w in words:
        if w in STOP:
            continue
        if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us")):
            w = w[:-1]
        result.add(ALIASES.get(w, w))
    return result


def module_for(words, fallback):
    for w in sorted(words):
        if CODE.fullmatch(w) and w.split("-")[0] in PREFIX:
            return PREFIX[w.split("-")[0]]
    scores = {m: len(words & terms(v)) for m, v in VOCAB.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] else fallback if fallback in VOCAB else "other"


def description(row):
    return " ".join(row.get(k) or "" for k in ("subject", "description", "attachments_text"))


def history(path):
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    if not rows or any("resolution_steps" not in r or "gold" in r for r in rows):
        raise ValueError("Expected resolved historical tickets")
    return rows


class Search:
    def __init__(self):
        self.docs = []
        self.postings = defaultdict(list)
        for row in (read() if CACHE.exists() else history(PAST)):
            words = terms(description(row) + " " + row["root_cause"] + " " + row["solution"])
            module = module_for(words, row["module"])
            self.add(words, module, row["ticket_id"], row)
        for path in sorted(Path("data/modules").glob("*.txt")):
            for line in path.read_text(encoding="utf8").splitlines():
                if line.startswith("- "):
                    issue, advice = line[2:].split(":", 1)
                    self.add(terms(issue.replace("use-by", "expiry")), path.stem, "MOD-" + path.stem.upper(),
                             dict(solution=issue, resolution_steps=[advice.strip()],
                                  resolved_by_role="functional", error_codes=[]))
        self.weights = {w: 1 + math.log(len(self.docs) / len(ids))
                        for w, ids in self.postings.items()}

        self.model = LocalModel([
            description(row) + " " + row.get("root_cause", "") + " " + row["solution"]
            for _, _, _, row in self.docs])

    def add(self, words, module, source, row):
        for w in words:
            self.postings[w].append(len(self.docs))
        self.docs.append((words, module, source, row))

    def rank(self, words, text):
        hits = Counter(i for w in words for i in self.postings.get(w, ()))
        def weight(ws):
            return math.fsum(self.weights.get(w, 3) for w in ws)
        total = weight(words)
        matches = []
        semantic = self.model.scores(text)
        candidates = set(hits)
        if semantic is not None:
            candidates.update(int(i) for i in semantic.argsort()[-5:])
        for i in candidates:
            doc, module, source, row = self.docs[i]
            exact = any(c.lower() in words for c in row["error_codes"])
            overlap = weight(words & doc)
            score = overlap / math.sqrt(total * weight(doc))
            if semantic is not None:
                score = .65 * score + .35 * float(semantic[i])
            if exact:
                score = .65 + .35 * score
            matches.append((score, i, hits[i], exact, module, source, row))
        return sorted(matches, reverse=True)
