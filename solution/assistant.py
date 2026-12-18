import re
import time

from .gemini import choose
from .search import CODE, description, module_for, terms

MANUAL = re.compile(
    r"\b(training|train (?:our|the|my|new|us)|workshop|demo|vpn|hardware|"
    r"migration|migrate|webshop|integration|new (?:\w+ ){0,3}(?:dashboard|feature|report|screen|module)|"
    r"licen[sc]e (?:price|cost|renewal)|renewal|subscription|customi[sz]ation|"
    r"outside (?:the )?erp|text editor|notepad)\b|"
    r"(?:build|develop|design|create|add).{0,35}(?:dashboard|custom report|new field)|"
    r"licen[sc]e.{0,50}(?:cost|quote|price)|(?:connect|integrate).{0,30}(?:shop|website)", re.I)


def analyze(search, ticket, stats):
    text = description(ticket)
    words = terms(text)
    ranked = search.rank(words, text)
    module = module_for(words, ticket.get("module"))
    scope = not MANUAL.search(text)
    gaps = re.search(
        r"(?:don['’]?t|do not|didn['’]?t|doesn['’]?t) (?:have|know)|"
        r"no (?:sample|example|screenshot|details|log|file)|"
        r"still deciding|not sure|unknown|yet to (?:decide|confirm)", text, re.I)
    clear = not gaps and (not scope or bool(CODE.search(text)) or len(words) >= 4)
    if not scope and re.search(r"workshop|licen[sc]e|vpn|hardware", text, re.I):
        module = "other"
    missing = []
    if not clear:
        if module == "other":
            missing.append("affected module or screen")
        if gaps:
            for pattern, detail in [
                (r"file|sample|upload", "redacted sample of the affected file"),
                (r"status|statuses", "current processing and approval status"),
                (r"number|identifier", "relevant record identifiers"),
                (r"list|rate", "active list and effective dates"),
                (r"training|workshop", "topic and participant count"),
            ]:
                if re.search(pattern, text, re.I):
                    missing.append(detail)
            if not missing:
                missing.append("unconfirmed details or a redacted example")
        else:
            missing.extend(["action attempted", "expected and actual result or exact error"])
    rewrite = f"In [{module} / screen], I tried [action]. I expected [result] but saw [message]."
    if not scope:
        rewrite = "Please arrange [request] for [team] by [date]."
    if missing:
        rewrite += " Details: [" + ", ".join(missing) + "]."
    result = {
        "ticket_id": ticket["ticket_id"],
        "solvable_by_ai": {"value": scope, "confidence": .9 if not scope else .8 if clear else .5,
                           "reason": "Possible ERP support issue." if scope else
                                     "This request needs a person outside routine ERP support."},
        "clarity": {"is_clear": clear, "missing_information": missing,
                    "suggested_rewrite": None if clear else rewrite},
        "classification": {"module": module}, "requires_technical_team": False,
        "visibility": "manual", "solution": None, "technical_solution": None,
        "citations": [], "similar_ticket_ids": [], "confidence": 0.0,
    }
    if not scope:
        return result
    result["visibility"] = "direct"
    result["solution"] = {
        "summary": "No reliable match. Please ask support to review." if clear else
                   "More details are needed before suggesting a fix.",
        "steps": [] if clear else ["Provide " + item for item in missing], "audience": "client"}
    if not ranked or (not clear and not gaps):
        return result
    score, _, count, exact, category, source, row = ranked[0]
    margin = score - ranked[1][0] if len(ranked) > 1 else score
    unknown_code = CODE.search(text) and not exact
    if unknown_code:
        return result
    refusal = re.search(r"refus|reject|(?:not|never|cannot|don't) accept|send back", text, re.I)
    def conflicts(item):
        return refusal and re.search(r"should be accepted|accept all", description(item[-1]), re.I)

    weak = (not exact and (count < 3 or score < .32)) or margin < .015
    conflict = conflicts(ranked[0])
    # A complete ticket with no strong match may describe an unsupported issue.
    # Only request tentative advice for explicit gaps or contradictory precedents.
    if weak and not (gaps or conflict):
        return result
    if conflict or weak:
        options = [item for item in ranked[:8] if item[0] >= .15 and item[2] >= 1
                   and item[-1]["resolved_by_role"] != "developer" and not conflicts(item)
                   and (not exact or item[4] == category)]
        if row["resolved_by_role"] == "developer":
            return result
        choice = choose(description({k: ticket.get(k) for k in ("subject", "description")}),
                        options, stats)
        if choice is None:
            return result
        score, _, count, exact, category, source, row = choice
        margin = 0
    result["classification"]["module"] = category
    note = source.startswith("MOD-")
    result["citations"] = [{"source_type": "module_note" if note else "ticket",
                            "id": source, "relevance": round(score, 4)}]
    result["similar_ticket_ids"] = [] if note else [source]
    result["confidence"] = round(min(.99, score * (.75 + min(.25, margin))), 4)
    if not clear:
        result["confidence"] *= .5
    role = row["resolved_by_role"]
    if role == "developer":
        result["requires_technical_team"] = True
        result["visibility"] = "technical_restricted"
        result["solution"] = {"summary": "Escalated to the technical team.",
                              "steps": [], "audience": "client"}
        result["technical_solution"] = {"root_cause_hypothesis": row["root_cause"],
                                        "fix_steps": row["resolution_steps"]}
    else:
        result["solution"] = {"summary": "Check whether this applies: " + row["solution"],
                              "steps": row["resolution_steps"], "audience": role}
    if not clear:
        result["solution"]["summary"] = "Confirm missing details first. " + result["solution"]["summary"]
    return result


def predict(search, ticket):
    start = time.perf_counter()
    stats = dict(model=search.model.name, input_tokens=0, output_tokens=0, cost_usd=0)
    try:
        if not ticket.get("ticket_id"):
            raise ValueError("Missing ticket ID")
        result = analyze(search, ticket, stats)
    except Exception:
        result = dict(ticket_id=ticket.get("ticket_id", ""), confidence=0,
                      classification={"module": "other"}, requires_technical_team=False,
                      technical_solution=None, citations=[], similar_ticket_ids=[],
                      clarity=dict(is_clear=False, missing_information=["valid input"],
                                   suggested_rewrite="Provide a valid subject and description."))
        result.update(visibility="manual", solution=None,
                      solvable_by_ai=dict(value=False, confidence=0, reason="Processing failed."))
    if "gemini" in stats:
        result["debug"] = {"gemini": stats.pop("gemini")}
    result["telemetry"] = dict(stats, latency_ms=round((time.perf_counter()-start)*1000, 4))
    return result


def view(result, role, user=None, assigned=None):
    public = {k: result[k] for k in ("ticket_id", "solution", "clarity", "visibility")}
    if result["requires_technical_team"]:
        if role == "developer" and user and user.strip() and user == assigned:
            public["technical_solution"] = result["technical_solution"]
        elif role != "client":
            area = result["classification"]["module"].replace("_", " ")
            public["summary"] = f"Technical review required for this {area} issue."
    return public
