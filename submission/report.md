---
candidate_name: "Pramit Shrivastav"
github_repo: "https://github.com/pramit1506/erp-ticket-assistant"
llm_models: ["Google Gemini 3.1 Flash-Lite (candidate reranking)"]
embedding_model: "TF-IDF + TruncatedSVD (LSA, 48 dimensions)"
retrieval: "Hybrid keyword and LSA similarity with Gemini reranking"
storage: ["SQLite", "JSON files"]
extensions_built: ["smarter_retrieval", "better_testing", "safety", "cost_speed"]
avg_cost_usd_per_ticket: 0.0
p95_latency_seconds: 0.7196885
---

# AI Support Ticket Assistant

## 1. Summary

- Problem: Manually trawling through repetitive ERP support tickets.
- Objective: To automate the analysis, classification and retrieval of solutions for tickets.
- Technologies: Python, SQLite, Scikit-learn and Gemini 3.1 Flash-Lite.
- Big plus: selective use of Gemini, recommendations are evidence based and developer privacy is a major consideration.

## 2. Architecture

```mermaid
flowchart TD
    A["60 past tickets"] --> B["Index preparation"]
    B --> C["SQLite"]
    C --> D["Search index and ML model"]
    E["5 module notes"] --> D
    F["Incoming ticket"] --> G["Text preprocessing"]
    G --> H["Keyword retrieval"]
    G --> I["LSA retrieval"]
    D --> H
    D --> I
    H --> J["Combined ranking"]
    I --> J
    J --> K["Scope and clarity checks"]
    K --> L{"Decision-making logic"}
    L -->|Manual| M["Manual routing"]
    L -->|Reliable match| N["Solution selection"]
    L -->|Eligible ambiguous match| O["Gemini"]
    L -->|Insufficient evidence| P["Request details or review"]
    O -->|Valid selection| N
    O -->|No selection| P
    N --> Q["Developer routing"]
    Q --> R["Prediction JSON"]
    M --> R
    P --> R
    R --> S["Role-based view"]
```

**T-20009**

1. The customer had received 46 units against an order of 40 and wanted to return six.
2. The system identified the procurement module via error code PRC-GR-055.
3. Hybrid retrieval had historical ticket T-10009 at the top.
4. The system noted that the historical customer had requested to accept the additional goods, which was inconsistent with the current request.
5. Gemini reranked the remaining candidates and selected MOD-PROCUREMENT.
6. The assistant advised to return the surplus goods and to only record the quantity that was accepted.
7. No developer intervention was required.

**Design consideration:** Strict error code matching on its own could have led to the wrong advice. The use of selective Gemini reranking was key to both understanding the customer intent and keeping API usage to a minimum.

## 3. How it decides

**R1 – Can AI handle the ticket?**

- Regular expressions are used to identify training requests, hardware issues, licence queries and new feature requests.
- The requests are all routed to a human.
- Any existing ERP related issues are still eligible for the automated assistance.

**R2 – Is the ticket clear?**

- The system looks for meaningful keywords, error codes and expressions that indicate missing information.
- Incomplete tickets get a list of the missing details and a suggested description.
- The more incomplete the information, the less confident you become.

**R4 – Is a developer required?**

- The system looks at the resolved_by_role field of the selected historical ticket.
- Developer resolved issues are escalated to the technical team.
- Support and functional solutions are provided via normal guidance.

**R5 – How are technical fixes protected?**

- Normal solutions and technical fixes are kept separate.
- The view() function checks the viewer's role and assignment via Python conditionals.
- Only developers whose user ID is the one that's been assigned the developer ID can access the technical fixes.
- Clients get an escalation message, support staff get a brief technical status summary.
- Instructions within the ticket description cannot override the access permissions.
- Developer repair details are not included in Gemini requests.

## 4. Finding the right sources

- The KB comprises 60 historical tickets and 5 ERP module notes.
- Historical tickets are stored in SQLite and module notes are split into searchable problem/solution pairs.
- Text pre-processing strips out the common words and normalises the similar ones.
- Keyword matching to identify the key terms and exact error codes.
- Latent Semantic Analysis (LSA) is used to identify the relationships between different descriptions.
- The retrieval score is a combination of 65% keyword similarity and 35% LSA similarity.
- Gemini 3.1 Flash-Lite performs reranking of a selection of ambiguous matches.
- Citations are created using the existing source IDs so as to avoid inventing any references.

**Design reasoning:** Keyword matching on its own is not sufficient to pick the right source. Using local retrieval in conjunction with selective use of Gemini improves the source selection while reducing the number of times we need to hit the Gemini API.

## 5. Techniques and why

| Technique | Simpler option | Why I chose it | Evidence |
|---|---|---|---|
| Hybrid retrieval | Keyword matching alone | Combines exact keyword matching with related concepts to find relevant solutions. | Offline retrieval achieved an 80% citation hit rate. |
| Gemini reranking | Local retrieval alone | Resolves ambiguous descriptions and conflicting customer intent. | Citation hit rate increased from 80% to 100%. |
| Selective Gemini calls | Calling Gemini on every ticket | Reduces the number of unnecessary API calls, reduces processing time and reduces our external dependency. | Only 3 of the 20 tickets actually required a call to Gemini. |
| Role based access control | Prompt based restrictions | Enforces developer privacy via application logic. | All of the unauthorised viewers we tested were denied the technical fixes. |
| Automated testing | Manual verification | Easier to spot errors and verify the behaviour post code change. | All 10 automated tests passed. |

## 6. Results

| Metric | Value on practice_tickets |
|---|---|
| solvability_accuracy | 1.0 |
| clarity_f1 | 1.0 |
| technical_routing_f1 | 1.0 |
| citation_hit_rate | 1.0 |
| avg_cost_usd_per_ticket | 0.0 |

**Testing details:** Windows, Python 3.12, 20 practice tickets and 10 passing automated tests. 95th percentile latency was 0.7197s (measured using time.perf_counter()).

**Three verified near-failures**

- T-20011: The assistant correctly escalated the blank PDF issue, but missed the cancelled payment setting. The technical fix took precedence. A potential improvement would be to deal with the technical and the functional issues in separate instances.

- T-20013: The assistant recommended turning on discount visibility but missed the incorrect document language. Only one of the relevant sources was picked up. Retrieving multiple relevant sources would have fixed both issues.

- T-20014: The assistant escalated the missing PDF lines but missed the rather out of date supplier email address. Splitting the ticket into separate issues prior to retrieval would have been a better approach.

The citation rate hit 100% as the metric only requires one correct source per eligible ticket, regardless of how many issues there still were.

## 7. Limitations and next steps

**Limitations**

- The system can miss further problems when a ticket has multiple issues.
- The small size of the practice dataset means we can't be confident about performance on tickets we haven't seen.
- Manually selected confidence thresholds will likely need further tuning.
- Gemini availability is dependent on internet connection and API limits.

**Improvements to consider with one more week**

- Break up the complex tickets into individual problems and get the solutions for each of those separately.
- Test the system out with some more out of sample tickets.
- Experiment with sentence embeddings to improve the semantic matching.
- Implement authenticated user access rather than using command line identities.

**Assumptions**

- Historical solutions are accurate and appropriate.
- Similar problems generally require similar technical intervention.
- Viewer roles and developer assignments are supplied by a trusted operator.
- Gemini operates under a free-tier account.