# -*- coding: utf-8 -*-
"""رفيق: منظم مهام وملاحظات عربي، محلي بالكامل."""
import csv
import os
import shutil
import sqlite3
import tkinter as tk
from datetime import date, datetime
from tkinter import filedialog, messagebox, ttk

APP = "رفيق"
DATA_DIR = os.path.join(os.getenv("APPDATA", os.path.expanduser("~")), "Rafiq")
DB_FILE = os.path.join(DATA_DIR, "rafiq.db")
GREEN, DARK, GOLD, BG = "#0B5B4B", "#073D35", "#D8B86C", "#F2F5F3"


def database(path=DB_FILE):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS tasks(
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, details TEXT DEFAULT '',
            due TEXT DEFAULT '', priority TEXT DEFAULT 'عادي',
            done INTEGER DEFAULT 0, created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS notes(
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT DEFAULT '',
            updated TEXT NOT NULL
        );
    """)
    db.commit()
    return db


class Rafiq(tk.Tk):
    def __init__(self):
        super().__init__()
        self.db = database()
        self.title("رفيق | مساحة يومك")
        self.geometry("1000x680")
        self.minsize(780, 540)
        self.configure(bg=BG)
        self.selected_note = None
        self.notes = []
        self.style()
        self.build()
        self.refresh()
        self.protocol("WM_DELETE_WINDOW", self.close)

    def style(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("Treeview", rowheight=31, font=("Tahoma", 10),
                    background="white", fieldbackground="white")
        s.configure("Treeview.Heading", font=("Tahoma", 10, "bold"),
                    background="#E2EBE6", foreground=DARK)
        s.configure("TButton", padding=7, font=("Tahoma", 9))
        s.configure("Accent.TButton", background=GREEN, foreground="white",
                    padding=8, font=("Tahoma", 9, "bold"))
        s.map("Accent.TButton", background=[("active", DARK)])

    def build(self):
        head = tk.Frame(self, bg=DARK, height=82)
        head.pack(fill="x")
        head.pack_propagate(False)
        tk.Label(head, text="رفيق", bg=DARK, fg=GOLD,
                 font=("Tahoma", 25, "bold")).pack(anchor="e", padx=24, pady=(8, 0))
        tk.Label(head, text="رتّب يومك بهدوء — بياناتك محفوظة على جهازك",
                 bg=DARK, fg="white", font=("Tahoma", 10)).pack(anchor="e", padx=27)
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=16, pady=14)
        self.home = tk.Frame(self.tabs, bg=BG)
        self.tasks = tk.Frame(self.tabs, bg=BG)
        self.notes_tab = tk.Frame(self.tabs, bg=BG)
        self.tabs.add(self.home, text="الرئيسية")
        self.tabs.add(self.tasks, text="المهام")
        self.tabs.add(self.notes_tab, text="الملاحظات")
        self.build_home()
        self.build_tasks()
        self.build_notes()
        foot = tk.Frame(self, bg=BG)
        foot.pack(fill="x", padx=18, pady=(0, 8))
        tk.Label(foot, text="يعمل دون إنترنت • لا يحتاج إلى حساب",
                 bg=BG, fg="#718078", font=("Tahoma", 9)).pack(side="right")
        ttk.Button(foot, text="نسخة احتياطية", command=self.backup).pack(side="left")
        ttk.Button(foot, text="تصدير المهام", command=self.export).pack(side="left", padx=6)

    def build_home(self):
        tk.Label(self.home, text="أهلاً بيك 👋", bg=BG, fg=DARK,
                 font=("Tahoma", 21, "bold")).pack(anchor="e", padx=24, pady=(28, 5))
        tk.Label(self.home, text="خلّي مهامك وأفكارك في مكان واحد.",
                 bg=BG, fg="#65756D", font=("Tahoma", 11)).pack(anchor="e", padx=26)
        cards = tk.Frame(self.home, bg=BG)
        cards.pack(fill="x", padx=18, pady=25)
        self.stats = {}
        for key, label in (("open", "مهام متبقية"), ("done", "مهام مكتملة"),
                           ("notes", "ملاحظات محفوظة")):
            card = tk.Frame(cards, bg="white", highlightthickness=1,
                            highlightbackground="#DCE6E0")
            card.pack(side="right", expand=True, fill="both", padx=6, ipady=12)
            tk.Label(card, text=label, bg="white", fg="#66766F",
                     font=("Tahoma", 10)).pack(pady=(12, 3))
            self.stats[key] = tk.Label(card, text="0", bg="white", fg=GREEN,
                                       font=("Tahoma", 25, "bold"))
            self.stats[key].pack(pady=(0, 10))
        row = tk.Frame(self.home, bg=BG)
        row.pack(fill="x", padx=24, pady=10)
        ttk.Button(row, text="＋ مهمة جديدة", style="Accent.TButton",
                   command=self.task_dialog).pack(side="right", padx=5)
        ttk.Button(row, text="＋ ملاحظة جديدة",
                   command=lambda: (self.tabs.select(self.notes_tab), self.new_note())).pack(side="right")
        tk.Label(self.home, text="خطوة واحدة واضحة أحسن من قائمة طويلة.",
                 bg=BG, fg="#718078", font=("Tahoma", 10)).pack(anchor="e", padx=26, pady=22)

    def build_tasks(self):
        bar = tk.Frame(self.tasks, bg=BG)
        bar.pack(fill="x", padx=10, pady=12)
        ttk.Button(bar, text="＋ إضافة", style="Accent.TButton",
                   command=self.task_dialog).pack(side="right")
        ttk.Button(bar, text="تعديل", command=self.edit_task).pack(side="right", padx=4)
        ttk.Button(bar, text="إنجاز / إعادة فتح", command=self.toggle_task).pack(side="right", padx=4)
        ttk.Button(bar, text="حذف", command=self.delete_task).pack(side="right", padx=4)
        self.query = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.query, width=20, justify="right")
        e.pack(side="left", padx=4)
        e.bind("<KeyRelease>", lambda _e: self.refresh_tasks())
        self.filter = tk.StringVar(value="غير المكتملة")
        f = ttk.Combobox(bar, textvariable=self.filter, state="readonly",
                         values=("غير المكتملة", "المكتملة", "الكل"), width=14)
        f.pack(side="left", padx=4)
        f.bind("<<ComboboxSelected>>", lambda _e: self.refresh_tasks())
        self.tree = ttk.Treeview(self.tasks, columns=("state", "priority", "due", "title"),
                                 show="headings", selectmode="browse")
        for col, title, width in (("state", "الحالة", 100), ("priority", "الأولوية", 100),
                                  ("due", "الموعد", 130), ("title", "المهمة", 550)):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor="center")
        self.tree.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.tree.bind("<Double-1>", lambda _e: self.edit_task())

    def build_notes(self):
        outer = tk.Frame(self.notes_tab, bg=BG)
        outer.pack(fill="both", expand=True, padx=12, pady=12)
        left = tk.Frame(outer, bg=BG, width=240)
        left.pack(side="left", fill="y", padx=(0, 12))
        left.pack_propagate(False)
        tk.Label(left, text="قائمة الملاحظات", bg=BG, fg=DARK,
                 font=("Tahoma", 11, "bold")).pack(anchor="e", pady=6)
        self.note_list = tk.Listbox(left, justify="right", font=("Tahoma", 10),
                                    relief="flat", exportselection=False)
        self.note_list.pack(fill="both", expand=True)
        self.note_list.bind("<<ListboxSelect>>", self.load_note)
        right = tk.Frame(outer, bg=BG)
        right.pack(side="right", fill="both", expand=True)
        tk.Label(right, text="العنوان", bg=BG, fg=DARK).pack(anchor="e", pady=(4, 3))
        self.note_title = ttk.Entry(right, justify="right")
        self.note_title.pack(fill="x")
        tk.Label(right, text="المحتوى", bg=BG, fg=DARK).pack(anchor="e", pady=(10, 3))
        self.note_body = tk.Text(right, wrap="word", font=("Tahoma", 11),
                                 padx=9, pady=9, relief="flat", undo=True)
        self.note_body.pack(fill="both", expand=True)
        buttons = tk.Frame(right, bg=BG)
        buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="جديدة", command=self.new_note).pack(side="right")
        ttk.Button(buttons, text="حفظ", style="Accent.TButton",
                   command=self.save_note).pack(side="right", padx=5)
        ttk.Button(buttons, text="حذف", command=self.delete_note).pack(side="left")

    def refresh(self):
        self.refresh_tasks()
        self.refresh_notes()
        self.update_stats()

    def update_stats(self):
        for key, sql in (("open", "SELECT COUNT(*) FROM tasks WHERE done=0"),
                         ("done", "SELECT COUNT(*) FROM tasks WHERE done=1"),
                         ("notes", "SELECT COUNT(*) FROM notes")):
            self.stats[key].configure(text=str(self.db.execute(sql).fetchone()[0]))

    def refresh_tasks(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        mode = self.filter.get()
        sql, args = "SELECT * FROM tasks WHERE 1=1", []
        if mode == "غير المكتملة":
            sql += " AND done=0"
        elif mode == "المكتملة":
            sql += " AND done=1"
        term = self.query.get().strip()
        if term:
            sql += " AND (title LIKE ? OR details LIKE ?)"
            args.extend((f"%{term}%", f"%{term}%"))
        sql += " ORDER BY done, CASE priority WHEN 'عاجل' THEN 0 WHEN 'مهم' THEN 1 ELSE 2 END, due, id DESC"
        for r in self.db.execute(sql, args):
            self.tree.insert("", "end", iid=str(r["id"]),
                             values=("مكتملة" if r["done"] else "قيد التنفيذ",
                                     r["priority"], r["due"], r["title"]))
        self.update_stats()

    def task_dialog(self, record=None):
        win = tk.Toplevel(self)
        win.title("تعديل مهمة" if record else "مهمة جديدة")
        win.geometry("440x390")
        win.resizable(False, False)
        win.configure(bg=BG)
        win.transient(self)
        win.grab_set()
        fields = {}
        defaults = {"title": record["title"] if record else "",
                    "details": record["details"] if record else "",
                    "due": record["due"] if record else ""}
        for label, key in (("عنوان المهمة *", "title"), ("التفاصيل", "details"),
                           ("الموعد (YYYY-MM-DD)", "due")):
            tk.Label(win, text=label, bg=BG, fg=DARK).pack(anchor="e", padx=20, pady=(12, 3))
            entry = ttk.Entry(win, justify="right")
            entry.pack(fill="x", padx=20)
            entry.insert(0, defaults[key])
            fields[key] = entry
        tk.Label(win, text="الأولوية", bg=BG, fg=DARK).pack(anchor="e", padx=20, pady=(12, 3))
        priority = ttk.Combobox(win, state="readonly", values=("عادي", "مهم", "عاجل"))
        priority.set(record["priority"] if record else "عادي")
        priority.pack(fill="x", padx=20)

        def save():
            title, due = fields["title"].get().strip(), fields["due"].get().strip()
            if not title:
                messagebox.showwarning("تنبيه", "اكتب عنوان المهمة.", parent=win)
                return
            if due:
                try:
                    datetime.strptime(due, "%Y-%m-%d")
                except ValueError:
                    messagebox.showwarning("التاريخ", "استخدم الصيغة YYYY-MM-DD.", parent=win)
                    return
            values = (title, fields["details"].get().strip(), due, priority.get())
            if record:
                self.db.execute("UPDATE tasks SET title=?,details=?,due=?,priority=? WHERE id=?",
                                (*values, record["id"]))
            else:
                self.db.execute("INSERT INTO tasks(title,details,due,priority,created) VALUES(?,?,?,?,?)",
                                (*values, datetime.now().isoformat(timespec="seconds")))
            self.db.commit()
            win.destroy()
            self.refresh()

        ttk.Button(win, text="حفظ", style="Accent.TButton", command=save).pack(pady=20)

    def selected_task(self):
        chosen = self.tree.selection()
        if not chosen:
            messagebox.showinfo("اختيار مطلوب", "حدد مهمة أولاً.")
            return None
        return int(chosen[0])

    def edit_task(self):
        task_id = self.selected_task()
        if task_id:
            row = self.db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
            if row:
                self.task_dialog(row)

    def toggle_task(self):
        task_id = self.selected_task()
        if task_id:
            self.db.execute("UPDATE tasks SET done=1-done WHERE id=?", (task_id,))
            self.db.commit()
            self.refresh()

    def delete_task(self):
        task_id = self.selected_task()
        if task_id and messagebox.askyesno("تأكيد", "متأكد داير تحذف المهمة؟"):
            self.db.execute("DELETE FROM tasks WHERE id=?", (task_id,))
            self.db.commit()
            self.refresh()

    def refresh_notes(self):
        self.notes = list(self.db.execute("SELECT * FROM notes ORDER BY updated DESC, id DESC"))
        self.note_list.delete(0, "end")
        for note in self.notes:
            self.note_list.insert("end", note["title"])

    def load_note(self, _event=None):
        selected = self.note_list.curselection()
        if not selected:
            return
        note = self.notes[selected[0]]
        self.selected_note = note["id"]
        self.note_title.delete(0, "end")
        self.note_title.insert(0, note["title"])
        self.note_body.delete("1.0", "end")
        self.note_body.insert("1.0", note["body"])

    def new_note(self):
        self.selected_note = None
        self.note_list.selection_clear(0, "end")
        self.note_title.delete(0, "end")
        self.note_body.delete("1.0", "end")
        self.note_title.focus_set()

    def save_note(self):
        title = self.note_title.get().strip()
        body = self.note_body.get("1.0", "end-1c")
        if not title:
            messagebox.showwarning("تنبيه", "اكتب عنوان الملاحظة أولاً.")
            return
        now = datetime.now().isoformat(timespec="seconds")
        if self.selected_note:
            self.db.execute("UPDATE notes SET title=?,body=?,updated=? WHERE id=?",
                            (title, body, now, self.selected_note))
        else:
            cur = self.db.execute("INSERT INTO notes(title,body,updated) VALUES(?,?,?)",
                                  (title, body, now))
            self.selected_note = cur.lastrowid
        self.db.commit()
        self.refresh_notes()
        messagebox.showinfo("رفيق", "اتحفظت الملاحظة.")

    def delete_note(self):
        if not self.selected_note:
            messagebox.showinfo("تنبيه", "حدد ملاحظة محفوظة.")
            return
        if messagebox.askyesno("تأكيد", "متأكد داير تحذف الملاحظة؟"):
            self.db.execute("DELETE FROM notes WHERE id=?", (self.selected_note,))
            self.db.commit()
            self.new_note()
            self.refresh()

    def backup(self):
        target = filedialog.asksaveasfilename(
            title="حفظ نسخة احتياطية", defaultextension=".db",
            initialfile=f"Rafiq-backup-{date.today().isoformat()}.db",
            filetypes=(("قاعدة بيانات", "*.db"),))
        if target:
            self.db.commit()
            shutil.copy2(DB_FILE, target)
            messagebox.showinfo("رفيق", "تم حفظ النسخة الاحتياطية.")

    def export(self):
        target = filedialog.asksaveasfilename(
            title="تصدير المهام", defaultextension=".csv",
            initialfile="Rafiq-tasks.csv", filetypes=(("CSV", "*.csv"),))
        if not target:
            return
        rows = self.db.execute("SELECT title,details,due,priority,done,created FROM tasks ORDER BY id")
        with open(target, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(("المهمة", "التفاصيل", "الموعد", "الأولوية", "مكتملة", "تاريخ الإنشاء"))
            for r in rows:
                writer.writerow((r["title"], r["details"], r["due"], r["priority"],
                                 "نعم" if r["done"] else "لا", r["created"]))
        messagebox.showinfo("رفيق", "تم تصدير المهام.")

    def close(self):
        self.db.close()
        self.destroy()


if __name__ == "__main__":
    Rafiq().mainloop()
