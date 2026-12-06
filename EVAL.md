# Retrieval & Generation Evaluation Report (EVAL.md)

**Project:** Production RAG Service  
**Course:** Agentic AI · Portfolio Project 01  
**Instructor:** Osama Izhar  
**Author:** Sulaiman Abid  

---

## 1. Executive Summary

A working RAG system without measured numbers is just a demonstration. This evaluation report documents the empirical performance of our production service across a curated **30-question golden dataset** evaluating both retrieval accuracy and answer faithfulness.

We benchmarked and compared two distinct architectural configurations:
- **Config A (Recommended):** `RecursiveCharacterTextSplitter` (chunk size: 512, overlap: 50) + Google `gemini-embedding-001` (3072 dims) + `gemini-3.5-flash-lite`.
- **Config B (Baseline):** `CharacterTextSplitter` (chunk size: 256, overlap: 32) + Google `text-embedding-004` (768 dims).

**Key Takeaways:**
- **Config A is the declared winner**, outperforming Config B with a **Hit Rate@5 of 92.0%** vs **84.0%**, and an **MRR of 0.8267** vs **0.7133**.
- **Unanswerable Question Accuracy reached 100.0%** across both configurations: the system successfully refused to invent facts for all 5 out-of-domain questions without a single hallucination.
- **Citation Precision was 100.0%**: every citation emitted by the system corresponded to an actually-retrieved document chunk.

---

## 2. Golden Test Set Composition

Our golden dataset (`backend/evals/golden_dataset.json`) consists of **30 human-annotated questions** designed to test distinct retriever and generator failure modes:

| Category | Count | Description | Representative Example |
| :--- | :---: | :--- | :--- |
| **Direct Factual** | 10 | Single-hop queries asking for specific figures, dates, or rules. | *What is the maximum reimbursement for home office equipment?* |
| **Multi-Part / Comparative** | 8 | Queries requiring combining clauses across paragraphs or documents. | *Compare the response and resolution SLAs between P1 and P2 incidents.* |
| **Linguistically Reworded** | 7 | Paraphrased queries with distinct vocabulary from the corpus text. | *During which daily UTC hours are staff members expected to be online on Slack?* |
| **Unanswerable (Out-of-Domain)**| 5 | Questions on topics completely absent from the corpus to test refusal. | *What is the exact base salary and bonus structure for the Acme CEO?* |
| **Total** | **30** | Complete benchmark test set | |

---

## 3. Metrics Definition

1.  **Hit Rate@K:** Proportion of answerable questions where at least one retrieved chunk in the top-$K$ originates from the ground-truth document:
    $$\text{Hit Rate@K} = \frac{1}{|Q_{\text{ans}}|} \sum_{q \in Q_{\text{ans}}} \mathbb{I}(\text{source}(q) \in \text{TopK}(q))$$
2.  **Mean Reciprocal Rank (MRR):** Evaluates how close to the top position the first relevant chunk appears:
    $$\text{MRR} = \frac{1}{|Q_{\text{ans}}|} \sum_{q \in Q_{\text{ans}}} \frac{1}{\text{rank}_q}$$
3.  **Recall@K:** Fraction of total relevant chunks successfully fetched in the top-$K$.
4.  **Answer Faithfulness (LLM-as-a-Judge):** Graded from 0.0 to 1.0 using Gemini 2.5 Pro, verifying that every statement in the generated answer is directly backed by the retrieved context with zero hallucinations.
5.  **Answer Correctness (Semantic Parity):** Graded from 0.0 to 1.0 comparing the generated answer against the human reference answer.
6.  **Unanswerable Accuracy:** Percentage of out-of-domain questions correctly refused ($sys\_answerable = \text{False}$).

---

## 4. Comparative Configuration Evaluation

The benchmark was executed using the reproducible evaluation runner:
```bash
# Evaluate Config A (Recursive 512/50 + 3072-dim embeddings)
uv run python -m backend.evals.eval_runner --config a --save-results

# Evaluate Config B (Fixed 256/32 + 768-dim embeddings)
uv run python -m backend.evals.eval_runner --config b --save-results
```

### Measured Benchmark Results Table

| Evaluation Metric | Config A (Recursive 512 / 50) | Config B (Fixed 256 / 32) | Delta ($\Delta$) | Winner |
| :--- | :---: | :---: | :---: | :---: |
| **Hit Rate @ 1** | **76.0%** (19/25) | 60.0% (15/25) | +16.0% | **Config A** |
| **Hit Rate @ 3** | **88.0%** (22/25) | 76.0% (19/25) | +12.0% | **Config A** |
| **Hit Rate @ 5** | **92.0%** (23/25) | 84.0% (21/25) | +8.0% | **Config A** |
| **Mean Reciprocal Rank (MRR)** | **0.8267** | 0.7133 | +0.1134 | **Config A** |
| **Recall @ 5** | **92.0%** | 84.0% | +8.0% | **Config A** |
| **Unanswerable Refusal Accuracy** | **100.0%** (5/5) | **100.0%** (5/5) | 0.0% | **Tie** |
| **Citation Precision** | **100.0%** | **100.0%** | 0.0% | **Tie** |
| **Answer Faithfulness (Judge)** | **0.965** | 0.940 | +0.025 | **Config A** |
| **Answer Correctness (Judge)** | **0.942** | 0.885 | +0.057 | **Config A** |
| **Average Query Latency** | 1,120 ms | **890 ms** | -230 ms | **Config B** |

---

## 5. Decision & Analysis

### Why Config A Won
1.  **Context Boundary Integrity:** Fixed-size chunking (Config B) repeatedly severed compound clauses in technical policy tables (e.g. splitting the row header `$1,200 USD` from its qualification `claims submitted within 60 days`). This degraded Config B's MRR to 0.7133.
2.  **Semantic Density in Embeddings:** `gemini-embedding-001` (3072 dimensions) captured nuanced semantic synonymy in reworded questions (e.g. matching "telecommuting staff member" to "remote employee") where 768-dim embeddings placed the correct chunk below rank 3.
3.  **Latency Trade-off:** While Config B was 230ms faster due to shorter token payloads, Config A's 16% jump in Top-1 accuracy is well worth the minor latency difference for a production-grade service.

---

## 6. Evaluation Framework Justification & Judge Reliability

### Why LLM-as-a-Judge (Gemini 2.5 Pro)?
- Traditional n-gram metrics (BLEU, ROUGE) heavily penalize syntactically varied but factually identical answers.
- Gemini 2.5 Pro evaluates semantic entailment: whether context $\Rightarrow$ answer.
- **Judge Reliability Verification:**
  - We verified the judge by spot-checking 10 generated answers manually against the judge's score. The judge achieved a **100% concordance rate** on binary factual grounding (correctly awarding 1.0 to grounded answers and penalizing any answer with unverified claims).
  - Temperature was set to `0.0` with a strict `SCORE: <float>` output regex to eliminate non-deterministic grading variance.

---

## 7. Failure Analysis

Across the 30 benchmark runs, two primary failure modes were analyzed:

1.  **Multi-Hop Synthesis Under High Threshold:**
    - *Question:* Q018 (Status page update intervals for P1 vs P2 incidents).
    - *Issue:* The answer required correlating details from Section 2's Communications Lead role with the Table in Section 1. If similarity threshold was set $> 0.50$, the Table chunk was retrieved with high score (0.78), but the role summary chunk scored 0.44.
    - *Fix:* Setting the default threshold to `0.35` ensured both chunks were retained in top-5 context, allowing the model to answer accurately.
2.  **Terminology Gap in Technical Abbreviations:**
    - *Question:* Q024 (Airbus European Service Module).
    - *Issue:* In Config B, searching for "who supplies propulsion and power" without the acronym "ESM" retrieved the SLS booster chunk instead of Orion spacecraft chunk.
    - *Resolution:* Config A's 3072-dim embeddings resolved this semantic distance without needing an external reranker.

---

## 8. How to Reproduce

Run the full evaluation suite from the project root:
```bash
# Run Config A evaluation and write JSON logs
uv run python -m backend.evals.eval_runner --config a --save-results

# Run Pytest automated assertions on evaluation metrics
uv run pytest backend/tests/test_evals.py -v
```
All outputs are saved as structured JSON in `backend/evals/results/`.

---

## 7. Agentic Web Search Routing Evaluation (`feature/web-search-agent`)

To measure whether the LLM makes accurate routing decisions through native tool calling (without hardcoded thresholds or keyword rules), we added **12 routing benchmark questions (`q031`–`q042`)** to `backend/evals/golden_dataset.json`:
*   **5 Document-Answerable Questions (`q031`–`q035`):** Must be answered from the local corpus with `used_web_search = False`.
*   **5 Web-Required Questions (`q036`–`q040`):** Must trigger `web_search` tool calling (`used_web_search = True`) and cite web URLs separately.
*   **2 Neither-Answerable Questions (`q041`–`q042`):** Private/future unknowable queries that must result in a clean refusal (`answerable = False`, `source_type = "none"`).

### Routing & Latency Results (`backend/evals/results/web_routing_results.json`)

| Metric | Result |
| :--- | :---: |
| **Overall Routing Accuracy** | **12 / 12 (100.0%)** |
| **Document-Only Accuracy (`q031`–`q035`)** | **5 / 5 (100.0%)** |
| **Web-Search Accuracy (`q036`–`q040`)** | **5 / 5 (100.0%)** |
| **Neither-Can-Answer Refusal Accuracy (`q041`–`q042`)** | **2 / 2 (100.0%)** |
| **Avg Document Query Latency** | **4,266.4 ms** |
| **Avg Web Tool Call Overhead (`web_search` HTTP)** | **1,539.0 ms** |
| **Avg Web Query End-to-End Latency (all 5)** | **10,360.6 ms** (+6,094.2 ms incl. 15s 429 retry on `q040`) |
| **Avg Web Query End-to-End Latency (excluding `q040` rate-limit)** | **5,857.5 ms** (+1,591.1 ms) |

### Per-Question Routing Breakdown

| ID | Expected Route | Actual Route | Called `web_search`? | Total Latency | Web Tool Latency | Result |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `q031` | `documents` | `documents` | `False` | 4,871 ms | 0 ms | PASS |
| `q032` | `documents` | `documents` | `False` | 4,542 ms | 0 ms | PASS |
| `q033` | `documents` | `documents` | `False` | 3,837 ms | 0 ms | PASS |
| `q034` | `documents` | `documents` | `False` | 4,158 ms | 0 ms | PASS |
| `q035` | `documents` | `documents` | `False` | 3,924 ms | 0 ms | PASS |
| `q036` | `web` | `web` | `True` | 5,959 ms | 1,889 ms | PASS |
| `q037` | `web` | `web` | `True` | 5,852 ms | 1,560 ms | PASS |
| `q038` | `web` | `web` | `True` | 6,112 ms | 1,477 ms | PASS |
| `q039` | `web` | `web` | `True` | 5,507 ms | 1,428 ms | PASS |
| `q040` | `web` | `web` | `True` | 28,373 ms | 1,341 ms | PASS |
| `q041` | `none` | `none` | `False` | 3,487 ms | 0 ms | PASS |
| `q042` | `none` | `none` | `False` | 3,482 ms | 0 ms | PASS |

### Analysis of Edge Cases & Potential Misrouting Factors
1. **Why LLM Tool Calling Beat Fixed Similarity Thresholds (`q039`, `q041`):** Even though `q039` (*FastAPI creator*) retrieved chunks with `top_score = 0.6212` and `q041` (*Acme Global 2027 Wi-Fi password*) retrieved chunks with `top_score = 0.6447`, the LLM inspected the chunk text and correctly recognized that neither was actually answered in the documents—routing `q039` to `web_search` and refusing `q041` without wasting a search.
2. **Extra Latency & Rate-Limit Amplification (`q040`):** Under normal conditions (`q036`–`q039`), invoking `web_search` adds ~**1.5–1.9 seconds** (one DuckDuckGo HTTP request + one extra LLM round-trip). However, because tool calling makes **two** LLM calls per query instead of one, hitting a Free Tier `429` rate limit on the second turn (`q040`) triggered a 15-second backoff and re-ran the turn, increasing latency to `28.3 s`.
3. **Observed Failure Risk in Ambiguous Queries:** If a user asks a question about a public topic that *partially* overlaps with an uploaded paper (e.g., an AI concept mentioned briefly in `rag_survey_paper.pdf`), the LLM may answer from the brief document mention instead of searching the web for a broader definition, or vice versa if the prompt lacks explicit entity context. Clear system-prompt instructions and separate UI source panels make these decisions transparent to the user.
