# ReUtsav AI setup

## Requirements

- Python 3.11 or 3.12
- Groq API access
- Dependencies in `requirements.txt`

## Install

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `GROQ_API_KEY` and `GROQ_MODEL_ID` in `.env`. Select a model currently enabled for your Groq account; the application does not assume a fixed model. Keep `.env` out of Git and never place this key in a frontend variable. `GROQ_BASE_URL` defaults to Groq's OpenAI-compatible API URL. `AGENT_TIMEOUT_SECONDS` and `AGENT_RATE_LIMIT_PER_MINUTE` have safe development defaults.

## Local use

Pure parsing, guidance and adapter tools can be imported without model credentials. The Strands agent is initialized per authenticated actor when chat is requested. `create_agent(actor, services)` uses Strands' OpenAI-compatible `OpenAIModel` with Groq and fails with a safe configuration error when credentials are missing.

Run tests with `python -m pytest`. The suite uses fake service callables and does not invoke Groq. To exercise a real chat call, mount the router in an authenticated FastAPI app and provide the environment variables above.

## Limitations

This repository does not include authentication middleware or the backend's listing, matching, or request services. The router requires trusted middleware to set `request.state.actor_context` and backend adapters to be supplied through `app.state.reutsav_ai_services`. It intentionally returns an unavailable error when matching integration is absent. The in-memory rate limiter is suitable only for a single-process hackathon deployment; use the API gateway or shared rate limit store in a multi-worker deployment.
