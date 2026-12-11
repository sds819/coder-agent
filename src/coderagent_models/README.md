# The model access layer

The part of the coding agent that knows which vendor a model belongs to and
where its key comes from. It stands on its own: it does not import the coding
agent, so any other system may take it.

```python
from coderagent_models import effective_of, provider_of
```

The license is the one of the coding agent: see the LICENSE.md next to it.
