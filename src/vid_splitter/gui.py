from __future__ import annotations

import queue
import shlex
import threading
import traceback
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .core import (
    detect_black_frames,
    discover_video_inputs,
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
        self.geometry("840x600")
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
        self.output_format_var = tk.StringVar(value="source")
        self.recursive_var = tk.BooleanVar(value=False)
        self.progress_var = tk.DoubleVar(value=0)

        self._build_ui()
        self.after(150, self._drain_events)

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        ttk.Label(frame, text="Input video/folder").grid(row=0, column=0, sticky="w", **pad)
        ttk.Entry(frame, textvariable=self.input_var, width=68).grid(row=0, column=1, sticky="ew", **pad)
        ttk.Button(frame, text="File", command=self._pick_input).grid(row=0, column=2, **pad)
        ttk.Button(frame, text="Folder", command=self._pick_input_folder).grid(row=0, column=3, **pad)

        ttk.Label(frame, text="Output folder").grid(row=1, column=0, sticky="w", **pad)
        ttk.Entry(frame, textvariable=self.output_var, width=68).grid(row=1, column=1, sticky="ew", **pad)
        ttk.Button(frame, text="Browse", command=self._pick_output).grid(row=1, column=2, columnspan=2, **pad)

        mode_box = ttk.LabelFrame(frame, text="Split mode")
        mode_box.grid(row=2, column=0, columnspan=4, sticky="ew", **pad)
        ttk.Radiobutton(mode_box, text="Equal parts", variable=self.mode_var, value="parts").grid(row=0, column=0, padx=10, pady=8)
        ttk.Entry(mode_box, textvariable=self.parts_var, width=8).grid(row=0, column=1, padx=4)
        ttk.Radiobutton(mode_box, text="Fixed duration", variable=self.mode_var, value="duration").grid(row=0, column=2, padx=20)
        ttk.Entry(mode_box, textvariable=self.segment_var, width=12).grid(row=0, column=3, padx=4)
        ttk.Radiobutton(mode_box, text="Black frames", variable=self.mode_var, value="black").grid(row=0, column=4, padx=20)

        black_box = ttk.LabelFrame(frame, text="Black frame detection")
        black_box.grid(row=3, column=0, columnspan=4, sticky="ew", **pad)
        ttk.Label(black_box, text="Min black").grid(row=0, column=0, padx=8, pady=8)
        ttk.Entry(black_box, textvariable=self.black_min_var, width=8).grid(row=0, column=1, padx=4)
        ttk.Label(black_box, text="pic_th").grid(row=0, column=2, padx=8)
        ttk.Entry(black_box, textvariable=self.black_pic_var, width=8).grid(row=0, column=3, padx=4)
        ttk.Label(black_box, text="pix_th").grid(row=0, column=4, padx=8)
        ttk.Entry(black_box, textvariable=self.black_pixel_var, width=8).grid(row=0, column=5, padx=4)
        ttk.Label(black_box, text="Min clip").grid(row=0, column=6, padx=8)
        ttk.Entry(black_box, textvariable=self.min_content_var, width=8).grid(row=0, column=7, padx=4)

        opts = ttk.LabelFrame(frame, text="Options")
        opts.grid(row=4, column=0, columnspan=4, sticky="ew", **pad)
        ttk.Label(opts, text="Known duration override").grid(row=0, column=0, padx=10, pady=8)
        ttk.Entry(opts, textvariable=self.duration_var, width=14).grid(row=0, column=1, padx=4)
        ttk.Label(opts, text="Output format").grid(row=0, column=2, padx=(20, 4))
        ttk.Combobox(
            opts,
            textvariable=self.output_format_var,
            values=("source", "mp4", "mkv", "mov", "wmv"),
            width=10,
        ).grid(row=0, column=3, padx=4)
        ttk.Checkbutton(opts, text="Re-encode / accurate cuts", variable=self.reencode_var).grid(row=1, column=0, columnspan=2, padx=10, pady=8, sticky="w")
        ttk.Checkbutton(opts, text="Dry run", variable=self.dry_run_var).grid(row=1, column=2, padx=10, sticky="w")
        ttk.Checkbutton(opts, text="Recursive folder", variable=self.recursive_var).grid(row=1, column=3, padx=10, sticky="w")

        self.run_button = ttk.Button(frame, text="Split Video", command=self._start)
        self.run_button.grid(row=5, column=0, sticky="w", **pad)
        self.status = ttk.Label(frame, text="Ready")
        self.status.grid(row=5, column=1, sticky="w", **pad)

        progress_box = ttk.Frame(frame)
        progress_box.grid(row=6, column=0, columnspan=4, sticky="ew", **pad)
        self.progress = ttk.Progressbar(progress_box, variable=self.progress_var, maximum=100)
        self.progress.pack(side="left", fill="x", expand=True)
        self.progress_label = ttk.Label(progress_box, text="0%")
        self.progress_label.pack(side="left", padx=(8, 0))

        self.log = tk.Text(frame, height=10, wrap="word")
        self.log.grid(row=7, column=0, columnspan=4, sticky="ew", **pad)
        frame.columnconfigure(1, weight=1)

    def _pick_input(self) -> None:
        path = filedialog.askopenfilename(title="Choose video")
        if path:
            self.input_var.set(path)
            if not self.output_var.get():
                p = Path(path)
                self.output_var.set(str(p.with_name(f"{p.stem}_clips")))

    def _pick_input_folder(self) -> None:
        path = filedialog.askdirectory(title="Choose folder of videos")
        if path:
            self.input_var.set(path)
            if not self.output_var.get():
                p = Path(path)
                self.output_var.set(str(p.with_name(f"{p.name}_clips")))

    def _pick_output(self) -> None:
        path = filedialog.askdirectory(title="Choose output folder")
        if path:
            self.output_var.set(path)

    def _start(self) -> None:
        try:
            root_input = Path(self.input_var.get()).expanduser()
            if not root_input.exists():
                raise ValueError("Input file or folder does not exist")
            recursive = self.recursive_var.get()
            input_paths = discover_video_inputs(root_input, recursive=recursive)
            if not input_paths:
                raise ValueError("No supported video files found")
            output_dir = Path(self.output_var.get() or root_input.with_name(f"{root_input.name}_clips" if root_input.is_dir() else f"{root_input.stem}_clips"))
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
            dry_run = self.dry_run_var.get()
            reencode = self.reencode_var.get()
            output_format = self.output_format_var.get().strip() or "source"
        except Exception as exc:
            messagebox.showerror("Invalid settings", str(exc))
            return

        self.run_button.configure(state="disabled")
        self.status.configure(text="Working…")
        self.progress_var.set(0)
        self.progress_label.configure(text="0%")
        self.log.delete("1.0", "end")
        thread = threading.Thread(
            target=self._worker,
            args=(root_input, input_paths, output_dir, duration, mode, reencode, dry_run, output_format),
            daemon=True,
        )
        thread.start()

    def _worker(
        self,
        root_input: Path,
        input_paths: list[Path],
        output_dir: Path,
        duration: float | None,
        mode: tuple,
        reencode: bool,
        dry_run: bool,
        output_format: str,
    ) -> None:
        try:
            batch = root_input.is_dir()
            total_commands = 0
            all_commands: list[list[str]] = []
            for video_index, input_path in enumerate(input_paths, start=1):
                video_output_dir = output_dir / f"{input_path.stem}_clips" if batch else output_dir
                self.events.put(f"VIDEO:{video_index}:{len(input_paths)}:{input_path.name}")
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
                self.events.put(f"PLAN:{len(plan)}")
                commands = run_split(
                    input_path=input_path,
                    output_dir=video_output_dir,
                    plan=plan,
                    reencode=reencode or mode[0] == "black",
                    dry_run=dry_run,
                    output_format=output_format,
                    progress_callback=lambda current, total, path: self.events.put(
                        f"PROGRESS:{current}:{total}:{path.name}"
                    ),
                )
                total_commands += len(commands)
                all_commands.extend(commands)
            self.events.put("\n".join(" ".join(shlex.quote(part) for part in cmd) for cmd in all_commands))
            target = "video" if len(input_paths) == 1 else "videos"
            self.events.put(f"DONE:{total_commands} clip(s) {'planned' if dry_run else 'written'} from {len(input_paths)} {target}")
        except Exception:
            self.events.put("ERROR:" + traceback.format_exc())

    def _drain_events(self) -> None:
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event.startswith("DONE:"):
                self.progress_var.set(100)
                self.progress_label.configure(text="100%")
                self.status.configure(text=event[5:])
                self.run_button.configure(state="normal")
            elif event.startswith("VIDEO:"):
                _, current, total, name = event.split(":", 3)
                self.status.configure(text=f"Video {current}/{total}: {name}")
            elif event.startswith("PLAN:"):
                total = int(event.split(":", 1)[1])
                self.progress_var.set(0)
                self.progress_label.configure(text=f"0/{total}")
                self.status.configure(text=f"Planned {total} clip(s)")
            elif event.startswith("PROGRESS:"):
                _, current, total, name = event.split(":", 3)
                current_i = int(current)
                total_i = int(total)
                percent = (current_i / total_i * 100) if total_i else 100
                self.progress_var.set(percent)
                self.progress_label.configure(text=f"{current_i}/{total_i} ({percent:.0f}%)")
                self.status.configure(text=f"Finished {name}")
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
