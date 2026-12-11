"""The number of attempts of a call is the one of the configuration."""

from coderagent.config.schema import Config
from coderagent.models.router import ModelRouter
from coderagent.run import build_model


def test_the_model_of_the_session_tries_the_number_of_the_configuration():
    config = Config()
    config.model.max_retries = 2
    assert build_model(config).max_retries == 2


def test_the_model_of_the_routing_tries_the_number_too():
    config = Config()
    config.model.max_retries = 2
    assert ModelRouter(config.model).backend_for("openai/gpt-5").max_retries == 2
