# Demo Mode Evaluation Guide

Demo Mode (`OPERATING_MODE=demo`) is enabled by default for zero-cost local evaluation.

## What is Simulated?
- `DemoProvider` returns deterministic, clearly labeled `[SIMULATED DEMO RESPONSE]` completions.
- Model pricing for `demo-chat`, `demo-reasoner`, and `demo-fast` uses explicitly fictional rates.
- `seed_demo_database` populates 3 programs, 50 fictional participants, 30 days of synthetic request history, and 2 example unresolved accounting entries.

## 9-Step End-to-End Verification Flow
1. Open `http://localhost:3000` and click **Explore Participant Demo** (signed in as Maya Patel).
2. Observe your remaining balance (`$14.9x`) on **Overview**.
3. Open **API Keys** → click **Generate API Key** → copy/save it (auto-filled in Playground).
4. Open **Playground** → click **Execute Request**.
5. Return to **Overview** and confirm your remaining balance decreased and the new request appears in **Recent Requests**.
6. Click **Switch to Admin Demo** in the sidebar.
7. Open **Request Logs** and locate the same `req_...` ID.
8. Open **API Keys** and click **Revoke** on Maya's new key.
9. Switch back to **Participant Demo**, open **Playground**, and submit again — confirm the gateway rejects the revoked key (`401`).
