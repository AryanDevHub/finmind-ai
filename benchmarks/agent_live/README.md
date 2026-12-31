# FinMind AI — Live-Model Agent Evaluation (`benchmarks/agent_live/`)

This directory holds the **frozen 80-question independent holdout dataset** (`holdout_dataset_v1.json`) and the reproducible live-model evaluation runner (`run_live_eval.py`).

## Run Live Groq Evaluation (Outside Offline Sandbox)

```bash
export GROQ_API_KEY="your-groq-api-key"
export LLM_MODEL="openai/gpt-oss-120b"

# Full 80-question holdout (1 run)
python benchmarks/agent_live/run_live_eval.py --provider groq --model "$LLM_MODEL" --repeat 1

# Repeated nondeterminism check on first 20 prompts
python benchmarks/agent_live/run_live_eval.py --provider groq --model "$LLM_MODEL" --limit 20 --repeat 3
```

Windows PowerShell:

```powershell
$env:GROQ_API_KEY = "your-groq-api-key"
.\venv\Scripts\python.exe benchmarks\agent_live\run_live_eval.py --provider groq --model openai/gpt-oss-120b --repeat 1
```

## Rules
- Never log, commit, or embed `GROQ_API_KEY` in reports.
- Never replace live-provider results with scripted-provider or `--provider none` runs.
- Do not modify `holdout_dataset_v1.json` expected outputs to inflate scores.
