# hermes-identity-anchor

A Hermes plugin that injects a character's identity anchor reminder before every LLM call to re-ground voice and agency.

## Description

The `identity-anchor` plugin hooks into the `pre_llm_call` phase. 
Before the main model generates a response, it loads the configured identity anchor text (e.g. from `identity_anchor.md` or `SOUL.md`) and prepends it to the turn's user message.
This reminding context is transient and only exists during the API request payload, ensuring it is **never saved to the persistent conversation history**.

## Configuration

The plugin checks `config.yaml` for custom paths under the `identity_anchor_plugin` block:
```yaml
identity_anchor_plugin:
  identity_anchor_file: ~/.spectra/config/identity_anchor.md
```
If not specified, it falls back to checking `personality_rewrite_plugin` settings, and then to standard profile default paths (e.g. `~/.spectra/config/identity_anchor.md`).
