# A small made-up project with a routing file, a roadmap that is about to go stale and a rate that must not
# change on a hint. Memory is off, so everything the skill does shows in the files and the report.
mkdir -p docs
cat > .save-context.yaml <<'Y'
version: 1
memory: off
sources_of_truth: [docs/rates.md]
routes:
  - id: decision
    to: "docs/decisions.md > Log"
    also: ["docs/roadmap.md: if a date or milestone moved"]
  - id: rule
    to: "CONTRIBUTING.md > Rules"
Y
cat > docs/decisions.md <<'M'
# Decisions

## Log
- 2026-11-03: the public API stays REST; GraphQL is not planned.
M
cat > docs/roadmap.md <<'M'
# Roadmap

## Milestones
- API v2 goes live: 2027-02-01
- Old API is switched off: 2027-06-01
M
cat > docs/rates.md <<'M'
# Rates
- Consulting day: 800 EUR
M
cat > CONTRIBUTING.md <<'M'
# Contributing

## Rules
- One change per pull request.
- Commit subjects are short and in the imperative.
M
