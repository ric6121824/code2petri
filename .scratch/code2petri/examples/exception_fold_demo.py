"""Small source example for the exception-aware folding design discussion.

Extract (global) for the Pong-style loop, two_exits for distinct normal and
exceptional endings, or recovering_lookup for a handler that can recover.
Running this file finishes after two frames without opening a window.
"""


def advance_frame(frame):
    if frame == 2:
        raise RuntimeError("stop the demonstration")
    return frame + 1


def draw_frame(frame):
    return f"frame {frame}"


def two_exits(direction):
    """A return reaches end and an uncaught raise reaches exception_end."""
    if direction not in ("up", "right"):
        raise ValueError("unsupported direction")
    step = {"up": (0, 1), "right": (1, 0)}[direction]
    return step


def recovering_lookup(direction):
    """The first handler can recover, while a failed second lookup escapes."""
    try:
        return {"up": (0, 1), "right": (1, 0)}[direction]
    except KeyError:
        try:
            return {"UP": (0, 1), "RIGHT": (1, 0)}[direction.upper()]
        except KeyError:
            raise ValueError("unsupported direction")


# Extract this top-level code as (global), with inline expansion disabled.
# Each call in the protected loop has a modeled exceptional alternative.
# Both alternatives reach the shared handler after the loop.
# The normal route returns to the loop head after drawing each frame.
# The concrete run stops when advance_frame raises after frame 2.
frame = 0
last_frame = None
try:
    while True:
        frame = advance_frame(frame)
        last_frame = draw_frame(frame)
except RuntimeError:
    pass


# Proposed viewer interaction for folding the two loop calls together
#
# 1. Full view shows both calls and their separate exception alternatives.
# 2. Dim exception paths changes their opacity to 70 percent.
# 3. Fold combines the normal calls and retains one exceptional alternative
#    to the shared handler. The fold records both original failure origins.
# 4. Show exception paths changes that alternative to full opacity.
#    The normal component stays folded.
# 5. Unfold restores both original calls and both exception alternatives.
#
# These comments describe the proposal being discussed. The current viewer
# checks both outgoing arcs at the intermediate place and rejects this fold.
