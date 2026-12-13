"""The settings of the model: the names that still resolve, and the dead ones that do not."""

from coderagent.models import settings


def test_the_settings_module_carries_no_dead_code():
    """A name that nobody calls is a name that rots."""
    assert not hasattr(settings, "effective_api_key")
    assert "effective_api_key" not in settings.__all__


def test_the_names_of_the_layer_still_resolve():
    """The old path of the moved half: the names are the same."""
    assert settings.backend_of.__name__ == "backend_of"
    assert "provider_of" in settings.__all__
