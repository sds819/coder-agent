"""The try-out of the model: what it says when the model does not answer.

The parts that need the coding agent are tested there: the tests of a package
may not import the agent.
"""

from models_access.check import check_litellm_config, greet, report_text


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

    assert "answer: 你好！有什么可以帮你的吗？" in text
    """What the model said is what the user wants to see."""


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
