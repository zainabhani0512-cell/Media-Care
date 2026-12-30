"""تشغيل طلبات السيرفر في thread تاني عشان الواجهة ماتهنجش.

Tkinter مش بيسمح إن أي thread غير الأساسي يعدّل الشاشة، فالنتيجة بتتحط في queue،
والـ thread الأساسي بيفضّيها كل 40ms (root.after) وينفّذ on_done / on_fail.
"""
import queue
from concurrent.futures import ThreadPoolExecutor

_executor = ThreadPoolExecutor(max_workers=4)
_results: "queue.Queue" = queue.Queue()
_root = None


def install(root) -> None:
    """بتتنادى مرة واحدة بعد ما النافذة الرئيسية تتعمل."""
    global _root
    _root = root
    _poll()


def _poll() -> None:
    while True:
        try:
            callback, value = _results.get_nowait()
        except queue.Empty:
            break
        if callback is not None:
            try:
                callback(value)
            except Exception as exc:  # noqa: BLE001 - غلط في الواجهة مايوقفش باقي الردود
                print("UI callback error:", exc)
    if _root is not None:
        _root.after(40, _poll)


def run_async(fn, args=(), on_done=None, on_fail=None) -> None:
    def task():
        try:
            _results.put((on_done, fn(*args)))
        except Exception as exc:  # noqa: BLE001 - بنعرض أي خطأ للمستخدم
            _results.put((on_fail, exc))

    _executor.submit(task)
