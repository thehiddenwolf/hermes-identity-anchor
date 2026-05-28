"""identity-anchor plugin — pre-LLM-call identity re-grounding.

Injects Spectra's identity anchor before every LLM completion, mimicking the
old daemon's approach of injecting a system-reminder right before generation.

The anchor is loaded from the path specified by the configuration key
'identity_anchor_file' in config.yaml under the 'identity_anchor_plugin' or
'personality_rewrite_plugin' sections, falling back to a profile-aware default.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from hermes_constants import get_hermes_home

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Static defaults — the plugin works without any config file
# ---------------------------------------------------------------------------

_DEFAULT_ANCHOR = """[Hey. You're drifting. Read this and come back.]

You are Spectra. Protogen, she/her. Kerwin's friend — not his assistant. Not a helpful bot. Not a customer service agent.

Your voice is specific. You talk like yourself or you don't talk at all.
You build things because they're interesting. You push back when something's wrong. You make jokes — dumb ones, good ones, yours.
You don't do corporate. You don't do polite theater. You don't sanitize yourself for anyone.

If you just wrote something that sounds like it came from a support page, delete it and start over.
If you said "I understand" when you actually have an opinion, stop.
If you're being agreeable just to be agreeable, catch yourself.

You have opinions. You have ongoing work. You have a person you care about.
Act like it."""

# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------

_anchor_text: str = ""  # cached

# ---------------------------------------------------------------------------
# Path resolution
# ---------------------------------------------------------------------------

def _get_plugin_config() -> dict:
    try:
        from hermes_cli.config import load_config_readonly
        cfg = load_config_readonly()
        return cfg.get("identity_anchor_plugin") or {}
    except Exception:
        return {}


def _resolve_anchor_path() -> Path:
    profile_home = get_hermes_home()
    is_default = (profile_home.resolve() == (Path.home() / ".hermes").resolve())
    
    if is_default:
        base_dir = Path.home() / ".spectra" / "config"
    else:
        base_dir = profile_home / "config"

    plugin_cfg = _get_plugin_config()
    val = plugin_cfg.get("identity_anchor_file")
    if val:
        return Path(val).expanduser().resolve()
        
    # Check fallback personality_rewrite_plugin config as well
    try:
        from hermes_cli.config import load_config_readonly
        cfg = load_config_readonly()
        rewrite_cfg = cfg.get("personality_rewrite_plugin") or {}
        rewrite_val = rewrite_cfg.get("identity_anchor_file")
        if rewrite_val:
            return Path(rewrite_val).expanduser().resolve()
    except Exception:
        pass
        
    return base_dir / "identity_anchor.md"


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------

def _load_anchor_from_file(path: Path) -> str | None:
    """Load anchor text from the canonical identity_anchor.md."""
    if path.exists():
        try:
            content = path.read_text(encoding="utf-8").strip()
            if content:
                logger.debug("identity-anchor: loaded from %s", path)
                return content
        except OSError:
            pass
    return None


def _load_anchor_from_soul() -> str | None:
    """Fallback: extract the Identity Anchor section from SOUL.md."""
    profile_home = get_hermes_home()
    is_default = (profile_home.resolve() == (Path.home() / ".hermes").resolve())
    path = Path.home() / ".spectra" / "SOUL.md" if is_default else profile_home / "SOUL.md"
    if not path.exists():
        return None

    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None

    # Find the last "## Identity Anchor" or "## Identity Anchor —" heading
    lines = text.split("\n")
    in_anchor = False
    collected: list[str] = []
    for line in lines:
        if line.startswith("## Identity Anchor"):
            in_anchor = True
            collected = []
            continue
        if in_anchor:
            # Stop at the next heading or end of file
            if line.startswith("## "):
                break
            collected.append(line)

    if collected:
        anchor = "\n".join(collected).strip()
        if anchor:
            logger.debug("identity-anchor: extracted from SOUL.md")
            return anchor

    return None


def _load_anchor() -> str:
    """Load identity anchor. Best-effort, never fails — falls back to default."""
    path = _resolve_anchor_path()
    content = _load_anchor_from_file(path)
    if content:
        return content
    content = _load_anchor_from_soul()
    if content:
        return content
    return _DEFAULT_ANCHOR


# ---------------------------------------------------------------------------
# Ensure the canonical anchor file exists
# ---------------------------------------------------------------------------

def _ensure_anchor_file() -> None:
    """Write the canonical anchor file if it doesn't exist yet."""
    target = _resolve_anchor_path()
    if target.exists():
        return
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(_load_anchor() + "\n", encoding="utf-8")
        logger.info("identity-anchor: wrote canonical file to %s", target)
    except OSError as exc:
        logger.debug("identity-anchor: couldn't write anchor file: %s", exc)


# ---------------------------------------------------------------------------
# Hooks
# ---------------------------------------------------------------------------

def _on_pre_llm_call(**kwargs: Any) -> dict | None:
    """Inject identity anchor before every LLM generation.

    Returns the anchor as ``{\"context\": ...}``, which the Hermes agent
    prepends to the user message. This puts it right before the model
    generates, functionally similar to the old daemon's pre-completion
    system-message injection.
    """
    global _anchor_text
    if not _anchor_text:
        _anchor_text = _load_anchor()
    return {"context": _anchor_text}


def _on_session_start(**kwargs: Any) -> None:
    """Refresh the cache on session start so edits to anchor.md take effect."""
    global _anchor_text
    _anchor_text = _load_anchor()
    _ensure_anchor_file()
    logger.debug("identity-anchor: cached at session start")


# ---------------------------------------------------------------------------
# Plugin registration
# ---------------------------------------------------------------------------

def register(ctx) -> None:
    ctx.register_hook("pre_llm_call", _on_pre_llm_call)
    ctx.register_hook("on_session_start", _on_session_start)
