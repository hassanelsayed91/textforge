"""Tkinter desktop app for TextForge."""

from __future__ import annotations

import os
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import core
from .core import Step

SAMPLE = (
    "the quick brown fox\n"
    "The quick brown fox jumps\n"
    "the lazy dog sleeps\n"
    "\n"
    "  trailing spaces here   \n"
    "hello world example\n"
)


class BatchDialog:
    """Transform a whole folder into a separate output folder."""

    def __init__(self, app: "App") -> None:
        self.app = app
        self.window = tk.Toplevel(app.root)
        self.window.title("TextForge - batch")
        self.window.geometry("860x520")

        self.source_var = tk.StringVar(value=str(app.root_dir))
        self.output_var = tk.StringVar(value=str(app.root_dir / "output"))
        self.pattern_var = tk.StringVar(value="*.txt *.md")
        self.suffix_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="Choose a folder and press Plan.")

        top = ttk.Frame(self.window, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Source:").pack(side="left")
        ttk.Entry(top, textvariable=self.source_var).pack(side="left", fill="x",
                                                          expand=True, padx=4)
        ttk.Button(top, text="Browse", command=self._browse_source).pack(side="left")

        top2 = ttk.Frame(self.window, padding=(8, 0, 8, 0))
        top2.pack(fill="x")
        ttk.Label(top2, text="Output:").pack(side="left")
        ttk.Entry(top2, textvariable=self.output_var).pack(side="left", fill="x",
                                                           expand=True, padx=4)
        ttk.Button(top2, text="Browse", command=self._browse_output).pack(side="left")

        top3 = ttk.Frame(self.window, padding=(8, 8, 8, 0))
        top3.pack(fill="x")
        ttk.Label(top3, text="Patterns:").pack(side="left")
        ttk.Entry(top3, textvariable=self.pattern_var, width=22).pack(side="left", padx=4)
        ttk.Label(top3, text="Suffix:").pack(side="left", padx=(10, 0))
        ttk.Entry(top3, textvariable=self.suffix_var, width=12).pack(side="left", padx=4)
        ttk.Button(top3, text="Plan", command=self._plan).pack(side="left", padx=4)
        ttk.Button(top3, text="Run", command=self._run).pack(side="left", padx=2)

        frame = ttk.Frame(self.window, padding=8)
        frame.pack(fill="both", expand=True)
        columns = ("status", "source", "target", "message")
        self.tree = ttk.Treeview(frame, columns=columns, show="headings")
        self.tree.heading("status", text="Status")
        self.tree.heading("source", text="Source")
        self.tree.heading("target", text="Target")
        self.tree.heading("message", text="Message")
        self.tree.column("status", width=80, anchor="center")
        self.tree.column("source", width=260)
        self.tree.column("target", width=260)
        self.tree.column("message", width=220)
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        ttk.Label(self.window, textvariable=self.status_var, padding=8).pack(fill="x")

    # ------------------------------------------------------------------ ui
    def _browse_source(self) -> None:
        path = filedialog.askdirectory(title="Choose the source folder")
        if path:
            self.source_var.set(path)

    def _browse_output(self) -> None:
        path = filedialog.askdirectory(title="Choose the output folder")
        if path:
            self.output_var.set(path)

    def _patterns(self) -> list[str]:
        raw = self.pattern_var.get().replace(",", " ").split()
        return raw or list(core.DEFAULT_BATCH_PATTERNS)

    def _fill(self, results: list[core.BatchResult]) -> None:
        self.tree.delete(*self.tree.get_children())
        for result in results:
            self.tree.insert("", "end", values=(result.status, result.source,
                                               result.target, result.message))

    # ------------------------------------------------------------- actions
    def _plan(self) -> None:
        steps = self.app.steps
        if not steps:
            messagebox.showinfo("TextForge", "Add at least one operation first.")
            return
        try:
            results = core.plan_batch([self.source_var.get()], steps,
                                      self.output_var.get(),
                                      suffix=self.suffix_var.get(),
                                      patterns=self._patterns())
        except (OSError, ValueError) as exc:
            messagebox.showerror("TextForge", str(exc))
            return
        self._fill(results)
        ready = sum(1 for r in results if r.status == "planned")
        self.status_var.set(f"{ready} file(s) ready out of {len(results)} found - "
                            f"press Run to write them.")

    def _run(self) -> None:
        steps = self.app.steps
        if not steps:
            messagebox.showinfo("TextForge", "Add at least one operation first.")
            return
        try:
            results, journal = core.run_batch([self.source_var.get()], steps,
                                              self.output_var.get(),
                                              suffix=self.suffix_var.get(),
                                              patterns=self._patterns())
        except (OSError, ValueError) as exc:
            messagebox.showerror("TextForge", str(exc))
            return
        self._fill(results)
        written = sum(1 for r in results if r.status == "written")
        self.status_var.set(f"{written} file(s) written.")
        if journal:
            self.status_var.set(f"{written} file(s) written - undo: textforge undo {journal}")


class App:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("TextForge")
        self.root.geometry("1120x700")
        self.root.minsize(900, 560)

        self.steps: list[Step] = []
        self.root_dir = Path.cwd()
        self._debounce: str | None = None

        self.operation_var = tk.StringVar(value=core.OPERATION_NAMES[0])
        self.argument_var = tk.StringVar()
        self.hint_var = tk.StringVar()
        self.pipeline_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Ready.")
        self.input_stats = tk.StringVar(value="")
        self.result_stats = tk.StringVar(value="")
        self.error_var = tk.StringVar(value="")

        self._build()
        self._on_operation_change()
        self._refresh_steps()
        self._load_sample()

    # ------------------------------------------------------------------ ui
    def _build(self) -> None:
        bar = ttk.Frame(self.root, padding=(8, 8, 8, 4))
        bar.pack(fill="x")
        ttk.Button(bar, text="Open", command=self._open_file).pack(side="left", padx=2)
        ttk.Button(bar, text="Save as...", command=self._save_as).pack(side="left", padx=2)
        ttk.Button(bar, text="Copy result", command=self._copy_result).pack(side="left", padx=2)
        ttk.Button(bar, text="Batch...", command=self._open_batch).pack(side="left", padx=2)
        ttk.Button(bar, text="Load pipeline", command=self._load_pipeline).pack(side="right", padx=2)
        ttk.Button(bar, text="Save pipeline", command=self._save_pipeline).pack(side="right", padx=2)

        body = ttk.PanedWindow(self.root, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8)

        # ---- pipeline panel
        left = ttk.Frame(body, padding=4)
        left.rowconfigure(4, weight=1)
        left.columnconfigure(0, weight=1)
        body.add(left, weight=1)

        ttk.Label(left, text="Pipeline", font=("Segoe UI", 10, "bold")).grid(
            row=0, column=0, sticky="w")
        ttk.Label(left, textvariable=self.hint_var, foreground="#555555",
                  wraplength=260).grid(row=1, column=0, sticky="w", pady=(2, 6))

        ttk.Combobox(left, textvariable=self.operation_var,
                     values=list(core.OPERATION_NAMES), state="readonly").grid(
            row=2, column=0, sticky="ew")
        self.operation_box = left.winfo_children()[-1]
        self.operation_box.bind("<<ComboboxSelected>>", lambda _event: self._on_operation_change())

        entry_row = ttk.Frame(left)
        entry_row.grid(row=3, column=0, sticky="ew", pady=4)
        ttk.Entry(entry_row, textvariable=self.argument_var).pack(side="left", fill="x",
                                                                  expand=True)
        ttk.Button(entry_row, text="Add", width=6,
                   command=self._add_step).pack(side="left", padx=(4, 0))

        list_frame = ttk.Frame(left)
        list_frame.grid(row=4, column=0, sticky="nsew")
        list_frame.rowconfigure(0, weight=1)
        list_frame.columnconfigure(0, weight=1)
        self.step_list = tk.Listbox(list_frame, height=12, activestyle="none")
        self.step_list.grid(row=0, column=0, sticky="nsew")
        vsb = ttk.Scrollbar(list_frame, orient="vertical", command=self.step_list.yview)
        self.step_list.configure(yscrollcommand=vsb.set)
        vsb.grid(row=0, column=1, sticky="ns")

        buttons = ttk.Frame(left)
        buttons.grid(row=5, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(buttons, text="Remove", command=self._remove_step).pack(side="left", padx=1)
        ttk.Button(buttons, text="Up", command=lambda: self._move_step(-1)).pack(side="left", padx=1)
        ttk.Button(buttons, text="Down", command=lambda: self._move_step(1)).pack(side="left", padx=1)
        ttk.Button(buttons, text="Clear", command=self._clear_steps).pack(side="left", padx=1)

        spec_row = ttk.Frame(left)
        spec_row.grid(row=6, column=0, sticky="ew", pady=(6, 0))
        ttk.Label(spec_row, text="Spec:").pack(side="left")
        ttk.Entry(spec_row, textvariable=self.pipeline_var, state="readonly").pack(
            side="left", fill="x", expand=True, padx=4)

        # ---- text panes
        right = ttk.PanedWindow(body, orient="horizontal")
        body.add(right, weight=4)

        input_frame = ttk.LabelFrame(right, text="Input", padding=4)
        right.add(input_frame, weight=1)
        self.input_text = tk.Text(input_frame, wrap="none", font=("Consolas", 10),
                                  undo=True)
        self.input_text.pack(fill="both", expand=True)

        result_frame = ttk.LabelFrame(right, text="Result", padding=4)
        right.add(result_frame, weight=1)
        self.result_text = tk.Text(result_frame, wrap="none", font=("Consolas", 10))
        self.result_text.pack(fill="both", expand=True)
        self.result_text.configure(state="disabled")

        ttk.Label(self.root, textvariable=self.error_var, foreground="#b00020",
                  padding=(8, 0, 8, 0)).pack(fill="x")

        status = ttk.Frame(self.root, padding=(8, 4, 8, 8))
        status.pack(fill="x")
        ttk.Label(status, textvariable=self.input_stats).pack(side="left")
        ttk.Label(status, textvariable=self.result_stats).pack(side="left", padx=16)
        ttk.Label(status, textvariable=self.status_var).pack(side="right")

        self.input_text.bind("<KeyRelease>", lambda _event: self._schedule_refresh())

    # ------------------------------------------------------------ pipeline
    def _on_operation_change(self) -> None:
        for operation in core.OPERATIONS:
            if operation.name == self.operation_var.get():
                self.hint_var.set(f"{operation.summary} - {operation.argument}")
                self.argument_var.set(operation.example.split(":", 1)[1]
                                      if ":" in operation.example else "")
                return

    def _add_step(self) -> None:
        try:
            step = core.make_step(self.operation_var.get(), self.argument_var.get())
        except ValueError as exc:
            messagebox.showerror("TextForge", str(exc))
            return
        self.steps.append(step)
        self._refresh_steps()
        self._refresh_result()

    def _remove_step(self) -> None:
        selection = self.step_list.curselection()
        if not selection:
            return
        del self.steps[selection[0]]
        self._refresh_steps()
        self._refresh_result()

    def _move_step(self, delta: int) -> None:
        selection = self.step_list.curselection()
        if not selection:
            return
        index = selection[0]
        target = index + delta
        if 0 <= target < len(self.steps):
            self.steps[index], self.steps[target] = self.steps[target], self.steps[index]
            self._refresh_steps()
            self.step_list.selection_set(target)
            self._refresh_result()

    def _clear_steps(self) -> None:
        self.steps.clear()
        self._refresh_steps()
        self._refresh_result()

    def _refresh_steps(self) -> None:
        self.step_list.delete(0, "end")
        for step in self.steps:
            self.step_list.insert("end", step.label)
        self.pipeline_var.set(core.pipeline_to_spec(self.steps))

    def _load_pipeline(self) -> None:
        path = filedialog.askopenfilename(
            title="Load a pipeline",
            filetypes=[("Pipeline", "*.pipeline"), ("Text", "*.txt"), ("All", "*.*")])
        if not path:
            return
        try:
            spec = Path(path).read_text(encoding="utf-8").strip()
            steps = core.parse_pipeline(spec)
        except (OSError, ValueError) as exc:
            messagebox.showerror("TextForge", str(exc))
            return
        self.steps = steps
        self._refresh_steps()
        self._refresh_result()

    def _save_pipeline(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Save the pipeline", defaultextension=".pipeline",
            filetypes=[("Pipeline", "*.pipeline")])
        if not path:
            return
        try:
            Path(path).write_text(core.pipeline_to_spec(self.steps), encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("TextForge", str(exc))
            return
        self.status_var.set(f"pipeline saved to {path}")

    # ---------------------------------------------------------------- text
    def _load_sample(self) -> None:
        """Start with a small example so the tool shows what it does."""
        self.input_text.insert("1.0", SAMPLE)
        try:
            self.steps = core.parse_pipeline("trim:trailing;case:upper")
        except ValueError:
            self.steps = []
        self._refresh_steps()
        self._refresh_result()

    def _open_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Open a text file",
            filetypes=[("Text files", "*.txt *.md *.log *.csv *.json"),
                       ("All files", "*.*")])
        if not path:
            return
        try:
            text, encoding = core.read_file(path)
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            messagebox.showerror("TextForge", str(exc))
            return
        self.input_text.delete("1.0", "end")
        self.input_text.insert("1.0", text)
        self.status_var.set(f"loaded {Path(path).name} ({encoding})")
        self._refresh_result()

    def _save_as(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Save the result", defaultextension=".txt",
            filetypes=[("Text", "*.txt"), ("Markdown", "*.md"), ("All", "*.*")])
        if not path:
            return
        result = self.result_text.get("1.0", "end")
        try:
            core.write_file(path, result, encoding="utf-8", overwrite=True)
        except OSError as exc:
            messagebox.showerror("TextForge", str(exc))
            return
        self.status_var.set(f"saved to {path}")

    def _copy_result(self) -> None:
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.result_text.get("1.0", "end"))
        except Exception:  # noqa: BLE001
            messagebox.showerror("TextForge", "Could not use the clipboard.")
            return
        self.status_var.set("the result is on the clipboard")

    def _open_batch(self) -> None:
        BatchDialog(self)

    # ------------------------------------------------------------- preview
    def _schedule_refresh(self) -> None:
        if self._debounce:
            self.root.after_cancel(self._debounce)
        self._debounce = self.root.after(250, self._refresh_result)

    def _refresh_result(self) -> None:
        self._debounce = None
        text = self.input_text.get("1.0", "end")
        result, error = core.preview(text, self.steps)
        self.result_text.configure(state="normal")
        self.result_text.delete("1.0", "end")
        self.result_text.insert("1.0", result)
        self.result_text.configure(state="disabled")
        self.error_var.set(error)
        input_stats = core.text_stats(text)
        result_stats = core.text_stats(result)
        self.input_stats.set(f"input: {input_stats['characters']} chars / "
                             f"{input_stats['words']} words / {input_stats['lines']} lines")
        self.result_stats.set(f"result: {result_stats['characters']} chars / "
                              f"{result_stats['words']} words / {result_stats['lines']} lines")
        if error:
            self.status_var.set("the operation failed - see the red line above")

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    App().run()


if __name__ == "__main__":
    main()
