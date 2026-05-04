from __future__ import annotations

import queue
import threading
import traceback
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .core import (
    detect_black_frames,
    parse_timestamp,
    plan_black_frame_segments,
    plan_equal_segments,
    plan_fixed_duration_segments,
    probe_duration,
    run_split,
)


class VidSplitterApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Vid Splitter")
        self.geometry("680x430")
        self.resizable(True, False)
        self.events: queue.Queue[str] = queue.Queue()

        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.mode_var = tk.StringVar(value="parts")
        self.parts_var = tk.StringVar(value="2")
        self.segment_var = tk.StringVar(value="60")
        self.duration_var = tk.StringVar()
        self.black_min_var = tk.StringVar(value="0.5")
        self.black_pic_var = tk.StringVar(value="0.98")
        self.black_pixel_var = tk.StringVar(value="0.1")
        self.min_content_var = tk.StringVar(value="0.25")
        self.reencode_var = tk.BooleanVar(value=False)
        self.dry_run_var = tk.BooleanVar(value=False)

        self._build_ui()
        self.after(150, self._drain_events)

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        ttk.Label(frame, text="Input video").grid(row=0, column=0, sticky="w", **pad)
        ttk.Entry(frame, textvariable=self.input_var, width=68).grid(row=0, column=1, sticky="ew", **pad)
        ttk.Button(frame, text="Browse", command=self._pick_input).grid(row=0, column=2, **pad)

        ttk.Label(frame, text="Output folder").grid(row=1, column=0, sticky="w", **pad)
        ttk.Entry(frame, textvariable=self.output_var, width=68).grid(row=1, column=1, sticky="ew", **pad)
        ttk.Button(frame, text="Browse", command=self._pick_output).grid(row=1, column=2, **pad)

        mode_box = ttk.LabelFrame(frame, text="Split mode")
        mode_box.grid(row=2, column=0, columnspan=3, sticky="ew", **pad)
        ttk.Radiobutton(mode_box, text="Equal parts", variable=self.mode_var, value="parts").grid(row=0, column=0, padx=10, pady=8)
        ttk.Entry(mode_box, textvariable=self.parts_var, width=8).grid(row=0, column=1, padx=4)
        ttk.Radiobutton(mode_box, text="Fixed duration", variable=self.mode_var, value="duration").grid(row=0, column=2, padx=20)
        ttk.Entry(mode_box, textvariable=self.segment_var, width=12).grid(row=0, column=3, padx=4)
        ttk.Radiobutton(mode_box, text="Black frames", variable=self.mode_var, value="black").grid(row=0, column=4, padx=20)

        black_box = ttk.LabelFrame(frame, text="Black frame detection")
        black_box.grid(row=3, column=0, columnspan=3, sticky="ew", **pad)
        ttk.Label(black_box, text="Min black").grid(row=0, column=0, padx=8, pady=8)
        ttk.Entry(black_box, textvariable=self.black_min_var, width=8).grid(row=0, column=1, padx=4)
        ttk.Label(black_box, text="pic_th").grid(row=0, column=2, padx=8)
        ttk.Entry(black_box, textvariable=self.black_pic_var, width=8).grid(row=0, column=3, padx=4)
        ttk.Label(black_box, text="pix_th").grid(row=0, column=4, padx=8)
        ttk.Entry(black_box, textvariable=self.black_pixel_var, width=8).grid(row=0, column=5, padx=4)
        ttk.Label(black_box, text="Min clip").grid(row=0, column=6, padx=8)
        ttk.Entry(black_box, textvariable=self.min_content_var, width=8).grid(row=0, column=7, padx=4)

        opts = ttk.LabelFrame(frame, text="Options")
        opts.grid(row=4, column=0, columnspan=3, sticky="ew", **pad)
        ttk.Label(opts, text="Known duration override").grid(row=0, column=0, padx=10, pady=8)
        ttk.Entry(opts, textvariable=self.duration_var, width=14).grid(row=0, column=1, padx=4)
        ttk.Checkbutton(opts, text="Re-encode / accurate cuts", variable=self.reencode_var).grid(row=0, column=2, padx=20)
        ttk.Checkbutton(opts, text="Dry run", variable=self.dry_run_var).grid(row=0, column=3, padx=10)

        self.run_button = ttk.Button(frame, text="Split Video", command=self._start)
        self.run_button.grid(row=5, column=0, sticky="w", **pad)
        self.status = ttk.Label(frame, text="Ready")
        self.status.grid(row=5, column=1, sticky="w", **pad)

        self.log = tk.Text(frame, height=9, wrap="word")
        self.log.grid(row=6, column=0, columnspan=3, sticky="ew", **pad)
        frame.columnconfigure(1, weight=1)

    def _pick_input(self) -> None:
        path = filedialog.askopenfilename(title="Choose video")
        if path:
            self.input_var.set(path)
            if not self.output_var.get():
                p = Path(path)
                self.output_var.set(str(p.with_name(f"{p.stem}_clips")))

    def _pick_output(self) -> None:
        path = filedialog.askdirectory(title="Choose output folder")
        if path:
            self.output_var.set(path)

    def _start(self) -> None:
        try:
            input_path = Path(self.input_var.get()).expanduser()
            if not input_path.exists():
                raise ValueError("Input file does not exist")
            output_dir = Path(self.output_var.get() or input_path.with_name(f"{input_path.stem}_clips"))
            duration = parse_timestamp(self.duration_var.get()) if self.duration_var.get().strip() else None
            if self.mode_var.get() == "parts":
                parts = int(self.parts_var.get())
                if parts <= 0:
                    raise ValueError("Parts must be positive")
                mode = ("parts", parts)
            elif self.mode_var.get() == "duration":
                mode = ("duration", parse_timestamp(self.segment_var.get()))
            else:
                mode = (
                    "black",
                    parse_timestamp(self.black_min_var.get()),
                    float(self.black_pic_var.get()),
                    float(self.black_pixel_var.get()),
                    parse_timestamp(self.min_content_var.get()),
                )
        except Exception as exc:
            messagebox.showerror("Invalid settings", str(exc))
            return

        self.run_button.configure(state="disabled")
        self.status.configure(text="Working…")
        self.log.delete("1.0", "end")
        thread = threading.Thread(target=self._worker, args=(input_path, output_dir, duration, mode), daemon=True)
        thread.start()

    def _worker(self, input_path: Path, output_dir: Path, duration: float | None, mode: tuple) -> None:
        try:
            total_duration = duration if duration is not None else probe_duration(input_path)
            if mode[0] == "parts":
                plan = plan_equal_segments(total_duration, int(mode[1]))
            elif mode[0] == "duration":
                plan = plan_fixed_duration_segments(total_duration, float(mode[1]))
            else:
                detections = detect_black_frames(
                    input_path,
                    min_black_duration=float(mode[1]),
                    picture_black_ratio=float(mode[2]),
                    pixel_black_threshold=float(mode[3]),
                )
                plan = plan_black_frame_segments(
                    total_duration,
                    detections,
                    min_content_duration=float(mode[4]),
                )
            commands = run_split(
                input_path=input_path,
                output_dir=output_dir,
                plan=plan,
                reencode=self.reencode_var.get() or mode[0] == "black",
                dry_run=self.dry_run_var.get(),
            )
            self.events.put("\n".join(" ".join(cmd) for cmd in commands))
            self.events.put(f"DONE:{len(commands)} clip(s) {'planned' if self.dry_run_var.get() else 'written'}")
        except Exception:
            self.events.put("ERROR:" + traceback.format_exc())

    def _drain_events(self) -> None:
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event.startswith("DONE:"):
                self.status.configure(text=event[5:])
                self.run_button.configure(state="normal")
            elif event.startswith("ERROR:"):
                self.log.insert("end", event[6:])
                self.status.configure(text="Failed")
                self.run_button.configure(state="normal")
            else:
                self.log.insert("end", event + "\n")
        self.after(150, self._drain_events)


def main() -> None:
    app = VidSplitterApp()
    app.mainloop()


if __name__ == "__main__":  # pragma: no cover
    main()
