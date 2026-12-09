"""Vision tools: look at the screen or through the webcam, only when the user asks.

Manual trigger only: nothing here runs in the background. Both tools are blocked by privacy mode, show a
HUD indicator for the whole capture-and-analyse time, and ask for confirmation whenever the image would
leave the PC (or, for the camera, always). Images are never written to disk.
"""
from __future__ import annotations

from tools.registry import Tool, ToolContext, ToolRegistry
from core.vision import to_jpeg


def grab_screen():
    from PIL import ImageGrab

    return ImageGrab.grab()  # primary monitor only


def grab_camera():
    try:
        import cv2
        from PIL import Image
    except ImportError as e:
        raise RuntimeError("Camera support needs OpenCV. Install it with: pip install opencv-python-headless") from e
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    try:
        if not cap.isOpened():
            raise RuntimeError("I couldn't open the camera. Is it in use, or blocked in Windows Privacy settings?")
        frame = None
        for _ in range(8):  # let auto-exposure settle
            ok, f = cap.read()
            if ok:
                frame = f
        if frame is None:
            raise RuntimeError("The camera didn't give me a picture.")
        return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    finally:
        cap.release()


def _look(ctx: ToolContext, source: str, grab, question: str) -> str:
    if ctx.vision is None or not ctx.cfg.get("vision.enabled", True):
        raise RuntimeError("Vision is turned off in config.yaml.")
    ctx.indicate(source, True)
    try:
        jpeg = to_jpeg(grab())
        return ctx.vision.describe(jpeg, question, source)
    finally:
        ctx.indicate(source, False)


def look_at_screen(ctx: ToolContext, question: str = "") -> str:
    return _look(ctx, "screen", grab_screen, question)


def look_through_camera(ctx: ToolContext, question: str = "") -> str:
    return _look(ctx, "camera", grab_camera, question)


def _confirm_screen(ctx_getter):
    def confirm(_args: dict) -> str | None:
        v = ctx_getter().vision
        if v is not None and v.is_remote:
            return "I'll capture your screen and send the image to Claude to describe it. Go ahead?"
        return None

    return confirm


def register(reg: ToolRegistry) -> None:
    q = {"question": {"type": "string", "description": "What to look for or answer about the image."}}
    reg.register(Tool(
        "look_at_screen",
        "Capture the user's screen once and describe it or answer a question about it. Only when the user "
        "explicitly asks you to look at their screen.",
        q, [], look_at_screen, confirm=_confirm_screen(lambda: reg.ctx), sensitive=True, side_effect=True,
        untrusted="screen", audit_kind="vision_result",
    ))
    reg.register(Tool(
        "look_through_camera",
        "Take one photo with the webcam and describe it or answer a question about it. Only when the user "
        "explicitly asks you to look through the camera.",
        q, [], look_through_camera,
        confirm=lambda _a: (
            "I'll take one photo with your webcam and send it to Claude to describe it. Go ahead?"
            if reg.ctx.vision is not None and reg.ctx.vision.is_remote
            else "I'll take one photo with your webcam and analyse it on this PC. Go ahead?"
        ),
        sensitive=True, side_effect=True, untrusted="camera", audit_kind="vision_result",
    ))
