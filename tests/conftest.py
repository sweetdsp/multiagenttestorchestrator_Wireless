import os

# Hard rule: tests and evals never touch a real API.
os.environ["LLM_MODE"] = "offline"
for _k in ("OPENAI_API_KEY", "GEMINI_API_KEY", "JIRA_API_TOKEN", "JIRA_BASE_URL", "JIRA_EMAIL"):
    os.environ.pop(_k, None)
