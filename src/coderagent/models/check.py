"""The try-out of the model: the code lives in the model layer now.

The old path still works: this module is the door to `models_access.check`.
One implementation, two names.
"""

from models_access.check import check_litellm_config, check_tools, report_text, test_connection

__all__ = ["check_litellm_config", "check_tools", "report_text", "test_connection"]
"""The old path of the moved code: the names still resolve, the code lives in the new package."""
