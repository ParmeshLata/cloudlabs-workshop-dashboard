"""LangChain + Ollama adapter for the optional at-risk summary."""

from __future__ import annotations

import json
import os

from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama


AT_RISK_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["alerts"],
    "properties": {
        "alerts": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "severity", "reason"],
                "properties": {
                    "id": {"type": "string"},
                    "severity": {"type": "string", "enum": ["medium", "high"]},
                    "reason": {"type": "string"},
                },
            },
        },
    },
}

PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "You are assisting an instructor during a live technical workshop. Review only the supplied candidate lab records. "
        "Use only facts present in those records and do not invent causes. Return one alert for every supplied lab ID "
        "with a concise, evidence-based reason. Failed labs must have high severity. A long step time is a signal for instructor "
        "review, not proof that the learner is incapable. Do not recommend infrastructure upgrades or destructive actions.",
    ),
    ("human", "Candidate records (JSON):\n{candidates_json}"),
])


def summarize_candidates(candidates: list[dict]) -> dict:
    """Invoke the configured local Ollama model and return schema-shaped data."""
    model_name = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
    base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    model = ChatOllama(
        model=model_name,
        base_url=base_url,
        temperature=0,
        validate_model_on_init=False,
        client_kwargs={"timeout": 120.0},
    )
    structured_model = model.with_structured_output(AT_RISK_SCHEMA, method="json_schema")
    chain = PROMPT | structured_model
    result = chain.invoke({"candidates_json": json.dumps(candidates, ensure_ascii=False)})
    if not isinstance(result, dict):
        raise ValueError("Ollama returned an unexpected structured response")
    return result
