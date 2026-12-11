import ctypes
import threading
from dataclasses import dataclass, replace

from PySide6.QtCore import QObject, Signal

from src.adapters.uia_detector import ReasoningEffortDetector
from src.adapters.vision_detector import VisionDetector
from src.adapters.window_detector import ChatGPTWindowDetector
from src.core.state import Evidence
from src.services.codex_work import CodexWorkReader, WorkSnapshot


@dataclass(frozen=True)
class Request:
    identity: tuple[int, int] | None
    uia: bool = False
    effort_ids: tuple[str, ...] = ()
    model_ids: tuple[str, ...] = ()
    vision_spec: tuple | None = None
    context_revision: int = 0
    activity: bool = False
    activity_uia: bool = False


class EffortWorker(QObject):
    observed = Signal(object, object, object, str, object, object)
    calibrated = Signal(bool, int)

    def __init__(self):
        super().__init__()
        self.changed = threading.Event()
        self.stopping = threading.Event()
        self.request = Request(None)
        self.calibration = None
        self.clear_templates = False
        self.thread = threading.Thread(target=self.run, name="ThoughtSprite UIA", daemon=True)
        self.thread.start()

    def configure(self, request):
        if request != self.request:
            self.request = request
            self.changed.set()

    def calibrate(self, identity, spec, label):
        self.calibration = identity, spec, label
        self.changed.set()

    def reset_vision(self):
        self.clear_templates = True
        self.changed.set()

    def close(self):
        self.stopping.set()
        self.changed.set()
        self.thread.join(timeout=4)

    def run(self):
        ole32 = ctypes.windll.ole32
        initialized = ole32.CoInitializeEx(None, 0) in (0, 1)
        uia = None
        selectors = None
        context = None
        vision = VisionDetector()
        detector = ChatGPTWindowDetector()
        work_reader = None
        try:
            interval = None
            while not self.stopping.is_set():
                signaled = self.changed.wait(interval)
                self.changed.clear()
                if self.stopping.is_set():
                    break
                if signaled and self.stopping.wait(0.09):
                    break
                request = self.request
                use_uia = request.uia or request.activity_uia
                identity_context = request.identity, request.context_revision
                target = detector.read(request.identity[0]) if request.identity else None
                if target and target.pid != request.identity[1]:
                    target = None
                codex_window = target if request.activity_uia else None
                if target and not target.visible:
                    target = None
                if request.activity:
                    if work_reader is None:
                        work_reader = CodexWorkReader()
                    work = work_reader.read()
                else:
                    work_reader = None
                    work = WorkSnapshot()
                if self.clear_templates:
                    self.clear_templates = False
                    vision.reset()
                if self.calibration:
                    identity, spec, label = self.calibration
                    self.calibration = None
                    current = detector.read(identity[0])
                    success = bool(current and current.pid == identity[1] and vision.calibrate(current, spec, label))
                    self.calibrated.emit(success, len(vision.templates))
                if (not target or not use_uia or context != identity_context
                        or selectors != (request.effort_ids, request.model_ids)):
                    if uia:
                        uia.close()
                    uia = None
                context = identity_context
                if not target:
                    # A conversation switch may briefly leave the provider or
                    # its window unavailable while the request stays the same.
                    interval = .75 if request.activity or request.identity and (use_uia or request.vision_spec) else None
                    if request == self.request and request.activity:
                        status = ("Codex 窗口不可见 · 跟踪本地任务" if codex_window
                                  else "Codex 正在后台运行 · 跟踪本地任务")
                        self.observed.emit(request, Evidence(), [], status, None, work)
                    continue
                detected = Evidence()
                nodes = []
                working = None
                status = "UI Automation 已关闭"
                interval = 3.0 if use_uia or request.vision_spec else None
                if use_uia:
                    try:
                        selectors = request.effort_ids, request.model_ids
                        if not uia:
                            uia = ReasoningEffortDetector(self.changed.set, *selectors)
                        detected = uia.read(target, watch_activity=request.activity_uia, read_effort=request.uia)
                        working = uia.working
                        nodes = uia.nodes
                        status = "UIA 事件监听" if uia.event_mode else "UIA 低频轮询"
                        if uia.menu_visible:
                            # A number of legacy providers expose a checked state without emitting its event.
                            interval = 0.4
                        elif target.active and uia.panel_trigger_visible:
                            # The desktop's reasoning panel can show on hover without a structure event.
                            interval = 0.65
                        elif detected.effort and uia.event_mode:
                            interval = 2.5
                        if not detected.effort:
                            status += (" · 已找到推理浮层入口，等待可读取的档位" if uia.panel_trigger_visible
                                       else " · 未确认档位")
                    except Exception as error:
                        # COM failures are reported by type only, with no provider text.
                        status = f"UIA 不可用 · {type(error).__name__}"
                        interval = 5.0
                if request.activity:
                    interval = min(interval or 1., 1.)
                if request.vision_spec and not detected.effort:
                    visual = vision.read(target, request.vision_spec)
                    if visual.effort:
                        detected = replace(visual, model=detected.model, work_codex=detected.work_codex)
                if request == self.request:
                    self.observed.emit(request, detected, nodes, status, working, work)
        finally:
            if uia:
                uia.close()
            if initialized:
                ole32.CoUninitialize()
