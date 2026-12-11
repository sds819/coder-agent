"""The try-out of the model: what it says when the model does not answer.

The parts that need the coding agent are tested there: the tests of a package
may not import the agent.
"""

from coderagent_models.check import check_litellm_config, report_text


def test_the_report_says_the_error():
    text = report_text({"resolved": {"model_name": "x/y"}, "error": "AuthenticationError: no key"})

    assert "model: x/y" in text
    assert "error: AuthenticationError: no key" in text


def test_the_report_says_the_tools_and_the_latency():
    text = report_text(
        {
            "resolved": {"model_name": "x/y", "provider": "openai"},
            "latency_ms": 123,
            "cost": 0.5,
            "tools": {"ok": True},
        }
    )

    assert "latency: 123 ms" in text
    assert "the model calls the tools" in text


def test_the_file_of_the_aliases_is_reported():
    assert check_litellm_config("")["ok"] is True
    assert check_litellm_config("/nope/there.yaml")["error"] == "the file does not exist"
