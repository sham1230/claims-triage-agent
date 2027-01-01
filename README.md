# Claims Triage Agent
Recommends which team should handle an auto insurance claim, and shows the policy reasoning behind the recommendation.

# How it Works
1. Check: Plain Python looks up the policy record and finds missing details, duplication errors, and conflicting amounts
2. Retrieve: Finds relevant clauses in the Ontario Automobile Policy (OAP 1). The policy's effective date decides which wording is searched.
3. Assess: Model explains the claim, cites clauses and flags what needs reading, such as an injury mentioned in passing
4. Citation check: Each quote must appear word for word in retrieved clause, and a second LLM call judges whether the clauses support the explanation. If not, the claim goes to manual review
5. Route: fixed rules turn the flags, complexity, and amount into a route
6. Human Review: Workflow pauses until a person decides final route decision for current claim


# Project Layout

```
app/
│
├── graph.py             # Connect the steps: check, retrieve, assess, route
├── llm.py               # Call model to assess a claim based on clauses
├── main.py              # API to submit a claim and record human review
├── policies.py          # Read policy PDFs and split them into numbered clauses
├── rag.py               # Index policy clauses and search
├── routing.py           # Turn flags, complexity and amount into a recommended route
├── rules.py             # Completeness and anomaly check
├── schemas.py           # Data shapes shared by every step of the workflow
├── steps.py             # Steps of the triage workflow
├── data/                # Claims data
├── evaluation/          
    ├── baselines.py     # Two forms of routing claim
    ├── compare.py       # Comparing the full workflow with rules alone and a single LLM call
    ├── evaluate.py      # Check all labelled claims, the measure retrieval on tuning claims
├── test/                # unit tests
├── ui/                  # Front end design

```

# Setup 
## Run with Docker
```ruby
docker compose up --build
````
## Run with Python
```ruby
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.rag
.venv/bin/python -m uvicorn app.main:app
```
Start the front end in a second terminal:
```ruby
.venv/bin/python -m streamlit run ui/home.py
```
## Test and Evaluate

```ruby
.venv/bin/python -m pytest                # unit tests, no API calls
.venv/bin/python -m evaluation.evaluate   # check the data and measure search, no API calls
.venv/bin/python -m evaluation.compare    # compare all three versions, uses the paid API
```


