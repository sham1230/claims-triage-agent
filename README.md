# Claims Triage Agent
Recommends which team should handle an auto insurance claim, and shows the policy reasoning behind the recommendation.

# How it works
1. Check: plain Python looks up the policy record and finds missing details, date, and duplication errors and conflicting amounts
2. Retrieve: Finds relevant clauses in the Ontario Automobile Policy (OAP 1). The policy's effective date decides which wording is searched.
3. Assess: Model explains the claim, cites clauses and flags what needs reading, such as an injury mentioned in passing
4. Citation check: Each quote must appear word for word in retrieved clause, and a second LLM call judges whether the clauses support the explanation. If not, the claim goes to manual review
5. Route: fixed rules turn the flags, complexity, and amount into a route
6. Human Review: Workflow pauses until a person decides final route decision for current claim


# Project Layout

```
app/
│
├── graph.py
├── llm.py               
├── main.py             
├── policies.py   
├── rag.py
├── routing.py
├── rules.py
├── schemas.py
├── steps.py
├── data/
├── evaluation/
    ├── baselines.py
    ├── compare.py
    ├── evaluate.py
├── test/
├── ui/

```
