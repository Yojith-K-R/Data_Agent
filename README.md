Packages to install with uv
langchain, langgraph, openai

## Evaluation quality gate

The GitHub Actions workflow runs the evaluation harness for pull requests targeting
`main` and pushes to `main`. It passes only when Execution Accuracy is greater than
85% and p95 Latency is less than 5000 ms.

Configure these repository Actions secrets for the workflow:

- `DB_HOST`
- `DB_PORT`
- `DB_USER`
- `DB_PASSWORD`
- `DB_NAME`
- `OPENAI_API_KEY`

The database must already contain the evaluation schema and data. Use a dedicated,
non-production evaluation database: the harness includes schema details and sample
rows in prompts sent to the configured OpenAI model.

To block merges when the gate fails, configure `main` branch protection or a ruleset
to require the **Evaluation quality gate** status check and disallow direct-push
bypasses. A workflow triggered by a push runs after that push has already happened.