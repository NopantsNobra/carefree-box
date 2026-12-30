"""Five-second cancellable dry-run UI, never invokes a restart API."""
from dataclasses import dataclass
import time

@dataclass
class Countdown:
    start: float
    duration: float = 5.0
    cancelled: bool = False

    def remaining(self, now: float) -> float:
        return max(0.0, self.duration - (now-self.start))

    def cancel(self):
        self.cancelled = True

    def outcome(self, now):
        if self.cancelled:
            return "cancelled"
        if self.remaining(now) == 0:
            return "dry_run_completed"
        return "waiting"

def open_restart_preview():
    import tkinter as tk
    root=tk.Tk()
    root.title("随盒 · 重启请求（仅测试）")
    root.resizable(False,False)
    root.attributes("-topmost",True)
    countdown=Countdown(time.monotonic())
    outcome="cancelled"
    tk.Label(root,text="安全预演：不会真正重启电脑",font=("Segoe UI",12,"bold")).pack(padx=24,pady=(18,8))
    label=tk.Label(root,text="5.0 秒",font=("Segoe UI",18))
    label.pack(pady=8)
    def cancel():
        countdown.cancel()
        root.destroy()
    tk.Button(root,text="取消",command=cancel,width=16).pack(pady=(8,18))
    root.protocol("WM_DELETE_WINDOW",cancel)
    def tick():
        nonlocal outcome
        now=time.monotonic()
        outcome=countdown.outcome(now)
        if outcome!="waiting":
            root.destroy()
            return
        label.configure(text=f"{countdown.remaining(now):.1f} 秒")
        root.after(50,tick)
    root.after(50,tick)
    root.mainloop()
    return "cancelled" if countdown.cancelled or outcome=="waiting" else outcome
