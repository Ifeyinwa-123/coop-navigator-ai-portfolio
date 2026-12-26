"""Synthetic provider outputs for the pre-release grounding cases."""
import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from app import rag_ai
from app.agent_types import Interview
from app.documents import Report
from app.specialists import enforce_gap


@pytest.mark.parametrize("phrase,quote,verified", [
    ("SQL required.", "I have no SQL experience.", False),
    ("SQL", "Never used SQL in a project.", False),
    ("SQL", "I haven't worked with SQL.", False),
    ("SQL", "I am learning SQL.", False),
    ("SQL", "Developed a NoSQL service.", False),
    ("Python and SQL required.", "Built a Python test suite.", False),
    ("Python and SQL required.", "Used Python but not SQL.", False),
    ("Python and SQL required.", "Used Python and SQL for reports.", True),
    ("Python, SQL & C++", "Used Python, SQL and C.", False),
    ("Python, SQL & C++", "Built tools with Python, SQL and C++.", True),
    ("Proficient in SQL", "Used SQL for reports.", False),
    ("Advanced SQL", "Advanced Python and basic SQL.", False),
    ("Advanced SQL", "Advanced SQL for analytics.", True),
    ("3 years of SQL", "3 years of Python and some SQL.", False),
    ("3 years of SQL", "3 months of SQL development.", False),
    ("3 years of SQL", "3 years of SQL development.", True),
    ("AWS Certified Developer", "Studying for AWS Certified Developer.", False),
    ("AWS Certified Developer", "Finished AWS Certified Developer training.", False),
    ("Advanced SQL", "Completed Advanced SQL course.", False),
    ("AWS Certified Developer", "Earned AWS Certified Developer.", True),
    ("AWS certification", "Completed an AWS workshop.", False),
    ("Python required", "Built a Python test suite.", True),
])
def test_claims(monkeypatch, phrase, quote, verified):
    findings = dict(matches=[dict(qualification=phrase, quote=quote, ref=0)], unverified=[])
    response = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(findings)}}]}
    provider = AsyncMock(return_value=response)
    monkeypatch.setattr(rag_ai, "_openai", provider)
    report = asyncio.run(rag_ai.analyze(phrase, [dict(content=quote, page=2, chunk_index=1)],
                                        dict(id="fixture", filename="fictional.pdf")))
    assert bool(report["matches"]) == verified
    assert report["unverified"] == ([] if verified else [phrase])
    if verified:
        assert report["matches"][0]["citation"]["quote"] == quote
    provider.assert_awaited_once()


def test_quote_must_preserve_context():
    assert not rag_ai.shares_evidence("SQL", "SQL experience", "NoSQL experience")
    assert not rag_ai.shares_evidence("3 years of SQL", "3 years of SQL", "13 years of SQL")
    assert not rag_ai.shares_evidence("SQL", "SQL experience", "I have no SQL experience.")
    assert not rag_ai.shares_evidence("SQL", "SQL experience", "SQL experience. No SQL experience.")
    assert rag_ai.shares_evidence("SQL", "Used SQL", "Used SQL. No Rust experience.")


def findings():
    return Report(matches=[dict(qualification="Python", citation=dict(
        document_id="11111111-1111-4111-8111-111111111111", filename="demo.pdf",
        page=2, chunk_index=1, quote="Built a Python test suite"))],
        unverified=["SQL preferred."], recommendations=[])


@pytest.mark.parametrize("unsafe", [
    "How would you improve the SQL pipeline you designed last year?",
    "How would you optimize your existing SQL pipeline?",
    "What would you change about the SQL code you wrote?",
    "Tell me about your previous SQL internship?",
    "How would you apply your prior SQL expertise?",
])
def test_rewrite_assumptions(unsafe):
    safe = "Tell me about a time you used Python?"
    output = enforce_gap(Interview(technical=unsafe, behavioural=safe,
        objectives=["Explain how you built the SQL pipeline.", "Describe your previous SQL job."]),
        findings(), "Python required. SQL preferred.")
    assert output.technical != unsafe and output.technical.startswith("How would you")
    assert "SQL" in output.technical and output.behavioural == safe
    assert output.objectives == ["Practice explaining how to approach “SQL”."]


def test_standalone_without_resume():
    result = enforce_gap(Interview(technical="What SQL databases did you manage?",
        behavioural="Describe a time you led a team?", objectives=["Explain your previous deployment."]),
        None, "SQL preferred.")
    assert result.technical.startswith("How would you")
    assert result.behavioural.startswith("How would you")
    assert "previous" not in result.objectives[0]


def test_keep_grounded_prompts_and_objectives():
    original = Interview(technical="How would you query SQL tables?",
        behavioural="Tell me about a time you built a Python test suite?",
        objectives=["Explain SQL joins.", "Describe your previous certification."])
    result = enforce_gap(original, findings(), "Python required. SQL preferred.")
    assert result.behavioural == original.behavioural and result.technical == original.technical
    assert result.objectives == ["Explain SQL joins."]
