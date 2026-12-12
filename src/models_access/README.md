# The model layer

The part of the coding agent that knows which vendor a model belongs to, where
its key comes from, and how to call it. It stands on its own: it does not
import the coding agent, so any other system may take it.

```bash
pip install model-access
```

The distribution is `model-access`, the import name is `models_access`.

```python
from models_access import LiteLLMBackend, effective_of, provider_of
```

`provider_of` names the vendor, `effective_of` resolves the name, the address
and the key of a model, `LiteLLMBackend` calls it. `litellm` is imported on
demand: importing this package does not pay for it.

## What is in it

| module | what it knows |
|---|---|
| `provider` | which vendor a model belongs to, which key and which endpoint it uses |
| `litellm_config` | the file of the aliases of litellm |
| `switcher` | the relay that cc-switch has selected |
| `env` | the keys of the models, from the files of the user and from cc-switch |
| `settings` | the name, the address, the key and the parameters of a model |
| `backends` | the call to the model, its retries and its cache control |
| `streaming` | the events of an answer that arrives in pieces |
| `gateway` | the bookkeeping of the calls of one model |
| `diagnose` | the state of the layer, for the systems that took it alone |
| `config` | the file of the settings of the layer, and who writes it |

## Is it usable here?

The package comes with a command that says:

```bash
model-access check                 # the versions, the keys, the files
model-access check --model gpt-4o  # and what that model resolves to
model-access check --aliases a.yaml  # and whether the alias file is read
model-access check --test          # and whether it answers
model-access check --json          # the same, for a script
model-access model                 # the models the layer knows
model-access model cheap --api-base https://api.deepseek.com --api-key sk-xxx
model-access model cheap --delete
model-access web                   # the page that writes the settings
```

`python -m models_access` is the same command.

A key is never shown: the report says whether there is one, where it comes
from, and the last four characters of it. The exit code is not zero when the
model cannot be called, so a script can ask.

## Where the keys come from

The layer runs in a process of its own, so it looks for the keys itself:

```bash
~/.model-access/.env   # the file of the layer
~/.coderagent/.env     # the file of the coding agent
```

and last cc-switch, the program that switches the relay of a client: what it
has selected fills the gaps. The shell of the user comes first — a key that is
already in the environment is never overwritten.

## The settings of the layer

The settings of a model live in a file of their own, in a home of their own:

```
~/.model-access/settings.yaml        # or $MSWEA_MODEL_HOME/settings.yaml
~/.model-access/states.yaml          # the answer of the last try-out of every model
```

The layer owns that file: `models_access.config` reads it and writes it. The
coding agent reads it as one more layer of its own configuration, so a model
that is written down here is the model the agent calls.

```python
from models_access.config import read, settings, write

write({"model_name": "openai/gpt-4o", "api_base": "https://api.openai.com/v1"})
read()  # the settings that are written down
settings()  # the same, as the access layer takes them
```

A setting that is the default is not written: the default may change, and a
user who never touched the setting must get the new one. A key that is not
given keeps the one that is set, an empty key takes it away.

## The registry of the models

The layer knows more than one model. A model of the registry is a model with
its own address and its own key, and it is written in the same file:

```yaml
# ~/.model-access/settings.yaml
model_name: anthropic/MiniMax-M2.7
api_base: https://api.nengpa.com/anthropic
api_key: sk-xxx

models:
  openai/gpt-4o-mini:
    api_base: https://api.openai.com/v1
    api_key: sk-yyy
  cheap:
    model_name: deepseek/deepseek-chat
    api_key: sk-zzz
```

The key of an entry is the name the routing uses. An entry that names a
`model_name` stands for that model; an entry that does not is the model of its
own key. A field that is not written is the one of the session, so a model
that does not need an address of its own keeps the one of the session.

**An entry wins over the model of the session, the session wins over the file
of the aliases, and the environment fills the last gap.** A model that is not
in the registry is not touched at all: it keeps the address and the key of the
session, as it always did.

```python
from models_access.config import delete_model, models, write_model

write_model("cheap", {"api_base": "https://api.deepseek.com", "api_key": "sk-zzz"})
models()  # the registry, as it is written down
delete_model("cheap")
```

The coding agent has a second home for the registry: `model.models` in
`~/.coderagent/config.yaml`. Both count, and the one of the layer wins, like
every other layer of the configuration of the agent.

The page of the layer writes the file:

```bash
model-access web
```

It shows a table of the models the layer knows — the model of the session
first — and a form below it. The form has a name: the name of the model in the
registry. **Save** writes it down, **Test** tries the model out and writes
nothing, **Delete** takes a model away. The answer of a test comes in a window
of its own, so that the table does not grow under the reader. The table has an
**Add** of its own: it empties the form, so that a new model can be written in
it. Every row has an **Edit** that fills the form with that model. The field of
the key comes up empty: the page says whether a key is set, never what it is.

The table has a **State** column: the answer of the last try-out of that
model. Green when it answered, red when it did not, gray when nobody tried it
out. The states live in `states.yaml`, so that the page of tomorrow still
knows how the model answered today.

The try-out is a real talk: the layer says **你好** to the model and the window
shows what the model answered, with the latency and the cost of the call. The
word that was said is in the window too. A model that answers nothing is a red
one: it did not answer.

```python
from models_access.state import set_state, state_of, states

set_state("cheap", True)  # the model answered
state_of("cheap")  # "ok"
states()  # every model that was tried out
```

The page is the settings page of the coding agent: the same glass over a soft
background, the same fields, the same words. The state of the layer and the
check-up of the model are the business of `model-access check`.

## Name the vendor, find the key

```python
from models_access import env_var, provider_of

provider_of("gpt-4o")  # "openai"
provider_of("MiniMax-M2.7")  # "minimax": the family of the name says it
provider_of("gpt-4o", "https://relay.test/v1")  # "openai": the address says the protocol
env_var("openai")  # "OPENAI_API_KEY"
```

The key of a model is the key of its provider in the environment
(`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, … — `PROVIDERS` has the whole list),
unless the caller gives one. The endpoint comes from `OPENAI_API_BASE` or
`ANTHROPIC_BASE_URL` when nothing else says where to go.

## Call a model

```python
from models_access import LiteLLMBackend

backend = LiteLLMBackend("gpt-4o")
answer = backend.query([{"role": "user", "content": "hello"}])

answer["content"]
```

The answer arrives in pieces when it is asked for:

```python
for event in backend.query_stream([{"role": "user", "content": "hello"}]):
    if event.type == "text":
        print(event.content, end="")
```

`event.type` is one of `text`, `reasoning`, `tool_call_delta`, `tool_call_done`,
`usage`, `error`. `query()` folds the stream back into one assistant message:
the `content`, the `tool_calls`, and the `extra` that counts the cost and the
tokens.

The parameters of the call belong to the caller of the model: `model`,
`messages`, `tools`, `stream` and `stream_options` may not be put into
`model_kwargs` — the package refuses them.

## Feed it your own settings

`effective_of` takes a model that says seven things. It does not have to be the
configuration of the coding agent:

```python
from dataclasses import dataclass, field

from models_access import effective_of


@dataclass
class MyModel:
    model_name: str = "gpt-4o"
    model_kwargs: dict = field(default_factory=dict)
    api_key: str = ""
    api_base: str = ""
    litellm_config: str = ""
    reasoning_effort: str = ""
    max_retries: int = 0


effective_of(MyModel(), {})
```

What comes back is the model to talk to and the kwargs to talk with: the name
the alias file resolved to, the provider, the endpoint, the key and the
parameters.

## The aliases of a file

```python
from models_access import deployments, locate, resolve_alias

deployments("aliases.yaml")  # the entries of the file, by their alias
resolve_alias("aliases.yaml", "mine")  # the real model and the parameters of that alias
```

A relative path is looked for in the home of the coder (`~/.coderagent`, or
`MSWEA_CODER_HOME`) first, in the home of the layer (`~/.model-access`, or
`MSWEA_MODEL_HOME`) after it, and in the working directory last.

## The relay of cc-switch

```python
from models_access import switcher

switcher.model_name()  # the model of the entry that is selected
switcher.entries()  # the endpoint and the key, in the names of the agent
switcher.apply()  # put them in the environment of this process
```

`apply()` does not overwrite what the shell of the user already has.

## The state of the layer

`status()` is the diagnosis that the command and the page show: the versions,
the vendors, the keys that are set, the alias file, the relay, and the models
the layer knows — the model of the session first, then the ones of the
registry. It never holds the value of a key.

```python
from models_access import status

status()
```

The coding agent shows the same diagnosis on its `/settings` page, read from
the configuration that the agent really uses. That page does not write the
settings of a model any more: the page of the layer does.

The diagnosis says the state of every model as well: whether it answered the
last time it was tried out. The state is not a setting and does not live in the
file of the settings: it is the answer of the last call, and it changes on its
own.

The license is the one of the coding agent: see the LICENSE.md next to it.
