"""The try-out of the model: what it says when the model does not answer.

The parts that need the coding agent are tested there: the tests of a package
may not import the agent.
"""

from models_access.check import check_litellm_config, greet, report_text
from models_access.check import test_connection as try_out

"""The name is an alias: pytest would take the name of the test for a test."""


def test_the_layer_says_hello_to_the_model():
    class Recording:
        def __init__(self):
            self.messages = []

        def query(self, messages, tools=None, **kwargs):
            self.messages.extend(messages)
            return {"role": "assistant", "content": "你好！"}

    backend = Recording()
    greet(backend)

    assert backend.messages[0]["role"] == "user"
    assert backend.messages[0]["content"] == "你好"
    """The try-out is a real talk: the model is greeted, and it may answer."""


def test_the_report_says_the_answer_of_the_model():
    text = report_text({"resolved": {"model_name": "x/y"}, "content": "你好！有什么可以帮你的吗？"})

    assert "query: 你好" in text
    assert "answer: 你好！有什么可以帮你的吗？" in text
    """What was said and what came back: both are what the user wants to see."""


def test_a_model_that_answers_nothing_is_not_usable():
    class Silent:
        def query(self, messages, tools=None, **kwargs):
            return {"role": "assistant", "content": "", "extra": {}}

    report = try_out({"model_name": "x/y", "model_kwargs": {}}, backend=Silent())

    assert report["ok"] is False
    """No answer means no answer: the state of the model is a red one."""
    assert "the model did not answer" in report_text(report)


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
