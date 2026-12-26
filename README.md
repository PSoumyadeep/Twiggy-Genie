# Twiggy Genie
Order food over MCP, from any assistant or from Genie, Twiggy's own chat.

## Setup
    pip install -r requirements.txt
    export GEMINI_API_KEY=your_key    # see .env.example
    python -m app.server              # http://localhost:8000
    python tests/smoke.py             # second terminal
    python tests/genie_fake.py        # no key needed

## Logins and tokens
Web demo: demo@twiggy.test / demo1234 (Bengaluru, veg, peanut allergy).

    curl -X POST localhost:8000/api/eval/token -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'

MCP: Streamable HTTP at /mcp with `Authorization: Bearer <token>`.

## Feature status
- Done: sign up/log in, 8 MCP tools, confirmation flow, diet and allergen guardrails, web chat with tool trace and cart, order simulator.
- Partial: M2 commerce logic is exposed through MCP, not as separate REST endpoints. Replies are not streamed token by token.
- Not done: preference memory, live tracking push, bonus features.

## Evals
Not run yet with a real model. Run `python evals/run.py 25` and paste the results here.
It scores one turn per intent with simple checks, so it does not test the "yes" turn.

## AI usage log
Claude (Anthropic) wrote the code and these documents from the problem statement and dataset.
