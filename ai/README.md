# Local AI summary

This folder contains the optional LangChain adapter for Ollama. The main dashboard backend imports it only when an at-risk summary is requested. If Ollama, the model, or these Python packages are unavailable, the main app returns rule-based flags instead.

## Setup on Windows

1. Install Ollama from [ollama.com/download/windows](https://ollama.com/download/windows) and keep its local service running.
2. Download the local model if it is not already installed:

   ```powershell
   ollama pull llama3.2:3b
   ```

   The project defaults to `llama3.2:3b`; choose a different installed model with `OLLAMA_MODEL` if you prefer.
3. From the project root, install the Python integration:

   ```powershell
   python -m pip install -r ai/requirements.txt
   ```
4. Start the dashboard from the project root with `python server.py`, then click **Generate at-risk summary**.

## Configuration

- `OLLAMA_MODEL` defaults to `llama3.2:3b`.
- `OLLAMA_BASE_URL` defaults to `http://127.0.0.1:11434`.

The model runs locally. The adapter receives only lab IDs, anonymized learner labels, state, current step, progress, time on step, and failure reason. It does not receive learner email addresses. The request runs only on button click, never during regular dashboard polling.
