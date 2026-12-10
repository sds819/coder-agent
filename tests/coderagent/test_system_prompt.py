"""What the agent is told about itself."""

from coderagent.config.schema import Config
from coderagent.run import build_loop
from coderagent.testing.scripted_model import ScriptedModel


def test_the_agent_knows_which_model_it_is(tmp_path):
    """The user asks the agent which model it is: the prompt says so."""
    loop = build_loop(Config(), tmp_path, model=ScriptedModel())
    assert "You are the model scripted." in loop.system_prompt


def test_the_prompt_of_the_project_is_kept(tmp_path):
    """The line of the model is added, not a replacement of the prompt."""
    config = Config()
    config.agent.system_prompt = "You are a coding agent."
    loop = build_loop(config, tmp_path, model=ScriptedModel())
    assert loop.system_prompt.startswith("You are a coding agent.")
