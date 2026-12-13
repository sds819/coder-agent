"""The command of the user, read as the parts it is made of."""

import os
import shlex


def split_command(command: str) -> list[str]:
    """The parts of a command line, the way of this machine.

    The path of Windows is written with backslashes, and the rules of the
    shell of Linux take a backslash for an escape: the backslashes are kept
    there, so the program of the user is found.
    """
    return shlex.split(command.replace("\\", "\\\\") if os.name == "nt" else command)
