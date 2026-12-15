# Evals

`uv run python evals/run.py --agent fixture` scores the reference scripts. It does not drive a live MCP tool loop. The fixture agent returns the reference script, and the runner executes that script once in the sandbox. Tasks 6, 7, 8, and 10 load an authored before-XML, edit that model, and are scored against the before and after. Live agents (`anthropic`, `openai`) are stubs and do not call a network model. Task 9 stays skipped.

The predicates can fail. A two-block shell, a deck with nothing below `y = 0`, a number link that does not join the seat to the motor, or a from-scratch script that lacks the imported marker does not score 1.00.
