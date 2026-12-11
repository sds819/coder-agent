# The model layer

The part of the coding agent that knows which vendor a model belongs to, where
its key comes from, and how to call it. It stands on its own: it does not
import the coding agent, so any other system may take it.

```bash
pip install model-access
```

The distribution is `model-access`, the import name is `coderagent_models`.

```python
from coderagent_models import LiteLLMBackend, effective_of, provider_of
```

`provider_of` names the vendor, `effective_of` resolves the name, the address
and the key of a model, `LiteLLMBackend` calls it. `litellm` is imported on
demand: importing this package does not pay for it.

## Is it usable here?

The package comes with a command that says:

```bash
model-access check                 # the versions, the keys, the files
model-access check --model gpt-4o  # and what that model resolves to
model-access check --test          # and whether it answers
model-access web                   # the same, in a browser
```

A key is never shown: the report says whether there is one, where it comes
from, and the last four characters of it. The exit code is not zero when the
model cannot be called, so a script can ask.

The license is the one of the coding agent: see the LICENSE.md next to it.
