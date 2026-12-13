"""The `/rewind` command: put the files back the way they were before a change."""

from pathlib import Path

from coderagent.core.checkpoint import Checkpoint, CheckpointStore, restore_files
from coderagent.core.context import ContextEngine


def list_checkpoints(store: CheckpointStore, session_id: str) -> list[Checkpoint]:
    """The checkpoints of a session, oldest first."""
    return store.all(session_id)


def rewind(
    context: ContextEngine, checkpoints: CheckpointStore, checkpoint_id: str, cwd: Path
) -> tuple[list[str], list[str]]:
    """Restore the files of a checkpoint and roll the conversation back to it.

    Returns the paths that were changed and the paths that were left alone,
    because their content held a secret. The conversation is not deleted but marked
    as reverted, so the event log stays the source of truth.
    """
    checkpoint = checkpoints.get(context.session.id, checkpoint_id)
    if checkpoint is None:
        raise ValueError(f"no checkpoint '{checkpoint_id}' in this session")
    if checkpoint.turn < context.last_compact_turn:
        raise ValueError("this checkpoint is older than the last compaction: the conversation cannot be rolled back")
    context.rewind_to(checkpoint.messages)
    """The conversation goes back first: when it cannot, the files stay as they are."""
    changed = restore_files(checkpoint, cwd)
    return changed, list(getattr(checkpoint, "redacted", []))
