# -*- coding: utf-8 -*-
"""رفيق - منظم شخصي عربي بواجهة مكتبية حديثة وتخزين محلي."""
import csv
import hashlib
import hmac
import os
import secrets
import shutil
import sqlite3
import tempfile
import tkinter as tk
from datetime import date, datetime
from tkinter import filedialog, messagebox, ttk

APP = "رفيق"
DATA_DIR = os.path.join(os.getenv("APPDATA", os.path.expanduser("~")), "Rafiq")
DB_FILE = os.path.join(DATA_DIR, "rafiq.db")
PASSWORD_ITERATIONS = 310000

def make_password_hash(password, salt=None, iterations=PASSWORD_ITERATIONS):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return salt, digest, iterations


def verify_password(password, salt, expected_hash, iterations):
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected_hash)


C = {
    "nav": "#092F2B", "nav2": "#10443D", "green": "#087F68",
    "green2": "#0B6B59", "gold": "#D9B66D", "bg": "#F3F6F5",
    "card": "#FFFFFF", "text": "#183B36", "muted": "#71827D",
    "line": "#E3EBE8", "red": "#B94D4D", "blue": "#4D7795",
    "soft": "#E8F3EF", "softgold": "#F7F1E3"
}


def database(path=DB_FILE):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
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
        CREATE TABLE IF NOT EXISTS app_security(
            id INTEGER PRIMARY KEY CHECK(id=1), salt BLOB NOT NULL,
            password_hash BLOB NOT NULL, iterations INTEGER NOT NULL
        );
    """)
    db.commit()
    return db


class Rafiq(tk.Tk):
    def __init__(self):
        super().__init__()
        self.db = database()
        self.withdraw()
        if not self.authenticate():
            self.db.close()
            self.destroy()
            return
        self.deiconify()
        self.title("رفيق | مساحتك لتنظيم يومك")
        self.geometry("1180x760")
        self.minsize(850, 600)
        self.configure(bg=C["bg"])
        self.page = "home"
        self.selected_note = None
        self.notes = []
        self.task_filter = tk.StringVar(value="الكل")
        self.task_query = tk.StringVar()
        self._autosave_job = None
        self._note_dirty = False
        self.style()
        self.build_shell()
        self.show_page("home")
        self.refresh_all()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Control-n>", lambda _e: self.quick_new())
        self.bind("<Control-s>", lambda _e: self.save_note() if self.page == "notes" else None)
        self.bind("<Control-f>", lambda _e: self.focus_search())

    def authenticate(self):
        row = self.db.execute(
            "SELECT salt,password_hash,iterations FROM app_security WHERE id=1"
        ).fetchone()
        first_run = row is None
        win = tk.Toplevel(self)
        win.title("إعداد كلمة سر رفيق" if first_run else "تسجيل الدخول إلى رفيق")
        win.configure(bg=C["bg"])
        win.resizable(False, False)
        # Do not make the login dialog transient to a withdrawn root window.
        # On some Windows configurations this can hide the dialog behind the owner.
        win.grab_set()
        width, height = 420, 360 if first_run else 270
        win.update_idletasks()
        x = (win.winfo_screenwidth() - width) // 2
        y = (win.winfo_screenheight() - height) // 2
        win.geometry(f"{width}x{height}+{x}+{y}")
        try:
            win.attributes("-topmost", True)
            win.lift()
            win.focus_force()
            win.after(900, lambda: win.attributes("-topmost", False))
        except tk.TclError:
            pass
        tk.Label(win, text="رفيق", bg=C["bg"], fg=C["green"],
                 font=("Tahoma", 25, "bold")).pack(pady=(22, 3))
        tk.Label(win, text=("أنشئ كلمة سر لحماية بياناتك" if first_run
                            else "أدخل كلمة السر للمتابعة"),
                 bg=C["bg"], fg=C["muted"], font=("Tahoma", 10)).pack(pady=(0, 15))
        entries = []
        for label in (("كلمة السر الجديدة", "تأكيد كلمة السر") if first_run
                      else ("كلمة السر",)):
            tk.Label(win, text=label, bg=C["bg"], fg=C["text"],
                     font=("Tahoma", 9, "bold")).pack(anchor="e", padx=42, pady=(7, 3))
            entry = tk.Entry(win, show="•", justify="right", font=("Tahoma", 12),
                             relief="flat", bd=0, highlightthickness=1,
                             highlightbackground=C["line"], highlightcolor=C["green"])
            entry.pack(fill="x", padx=42, ipady=9)
            entries.append(entry)
        error = tk.Label(win, text="", bg=C["bg"], fg=C["red"],
                         font=("Tahoma", 9), wraplength=330)
        error.pack(pady=(8, 0))
        result = {"ok": False}

        def cancel():
            win.grab_release()
            win.destroy()

        def submit(_event=None):
            password = entries[0].get()
            if first_run:
                confirmation = entries[1].get()
                if len(password) < 8:
                    error.configure(text="كلمة السر لازم تكون 8 أحرف على الأقل.")
                    return
                if password != confirmation:
                    error.configure(text="كلمتا السر غير متطابقتين.")
                    entries[1].focus_set()
                    return
                salt, digest, iterations = make_password_hash(password)
                self.db.execute(
                    "INSERT INTO app_security(id,salt,password_hash,iterations) VALUES(1,?,?,?)",
                    (salt, digest, iterations))
                self.db.commit()
            else:
                if not verify_password(password, row["salt"],
                                       row["password_hash"], row["iterations"]):
                    error.configure(text="كلمة السر غير صحيحة. حاول مرة تانية.")
                    entries[0].delete(0, "end")
                    entries[0].focus_set()
                    return
            result["ok"] = True
            win.grab_release()
            win.destroy()

        tk.Button(win, text=("إنشاء كلمة السر والدخول" if first_run else "دخول"),
                  command=submit, bg=C["green"], fg="white",
                  activebackground=C["green2"], activeforeground="white",
                  relief="flat", bd=0, cursor="hand2",
                  font=("Tahoma", 10, "bold"), padx=20, pady=10).pack(pady=(12, 18))
        win.protocol("WM_DELETE_WINDOW", cancel)
        win.bind("<Return>", submit)
        entries[0].focus_set()
        try:
            win.lift()
            win.focus_force()
        except tk.TclError:
            pass
        self.wait_window(win)
        return result["ok"]

    def style(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("Treeview", rowheight=38, font=("Tahoma", 10),
                    background="white", fieldbackground="white",
                    foreground=C["text"], borderwidth=0)
        s.configure("Treeview.Heading", font=("Tahoma", 10, "bold"),
                    background="#EDF3F0", foreground=C["text"], relief="flat")
        s.map("Treeview", background=[("selected", "#DCEFE8")],
              foreground=[("selected", C["text"])])
        s.configure("TButton", font=("Tahoma", 9), padding=(12, 8))
        s.configure("Accent.TButton", background=C["green"], foreground="white",
                    font=("Tahoma", 9, "bold"), padding=(14, 9), borderwidth=0)
        s.map("Accent.TButton", background=[("active", C["green2"])])
        s.configure("Soft.TButton", background=C["soft"], foreground=C["green2"],
                    padding=(12, 8), borderwidth=0)
        s.configure("TCombobox", padding=7, font=("Tahoma", 9))
        s.configure("TEntry", padding=8, font=("Tahoma", 10))

    def build_shell(self):
        top = tk.Frame(self, bg=C["card"], height=76,
                       highlightbackground=C["line"], highlightthickness=1)
        top.pack(fill="x", side="top")
        top.pack_propagate(False)
        brand = tk.Frame(top, bg=C["card"])
        brand.pack(side="right", padx=24, pady=10)
        tk.Label(brand, text="رفيق", bg=C["card"], fg=C["green"],
                 font=("Tahoma", 23, "bold")).pack(anchor="e")
        tk.Label(brand, text="مساحتك لترتيب يومك", bg=C["card"], fg=C["muted"],
                 font=("Tahoma", 9)).pack(anchor="e")
        self.top_title = tk.Label(top, text="نظرة عامة", bg=C["card"], fg=C["text"],
                                  font=("Tahoma", 15, "bold"))
        self.top_title.pack(side="left", padx=28)
        shell = tk.Frame(self, bg=C["bg"])
        shell.pack(fill="both", expand=True)
        self.sidebar = tk.Frame(shell, bg=C["nav"], width=218)
        self.sidebar.pack(side="right", fill="y")
        self.sidebar.pack_propagate(False)
        tk.Label(self.sidebar, text="مساحة العمل", bg=C["nav"], fg="#9ABAB1",
                 font=("Tahoma", 9, "bold")).pack(anchor="e", padx=20, pady=(28, 12))
        self.nav_buttons = {}
        for key, label, glyph in (
            ("home", "الرئيسية", "⌂"),
            ("tasks", "المهام", "✓"),
            ("notes", "الملاحظات", "▤"),
            ("backup", "النسخ الاحتياطي", "◈"),
            ("security", "الأمان وكلمة السر", "♙"),
            ("about", "حول رفيق", "ⓘ"),
        ):
            b = tk.Button(self.sidebar, text=f"{glyph}   {label}", anchor="e",
                          command=lambda k=key: self.show_page(k),
                          bg=C["nav"], fg="#D6E5E0", activebackground=C["nav2"],
                          activeforeground="white", relief="flat", bd=0,
                          font=("Tahoma", 10), padx=18, pady=14, cursor="hand2")
            b.pack(fill="x", padx=10, pady=3)
            self.nav_buttons[key] = b
        spacer = tk.Frame(self.sidebar, bg=C["nav"])
        spacer.pack(fill="both", expand=True)
        tk.Frame(self.sidebar, bg="#28534B", height=1).pack(fill="x", padx=18, pady=8)
        tk.Label(self.sidebar, text="بياناتك محفوظة على جهازك", bg=C["nav"],
                 fg="#9ABAB1", font=("Tahoma", 8)).pack(anchor="e", padx=18, pady=(5, 2))
        tk.Label(self.sidebar, text="يعمل دون إنترنت", bg=C["nav"],
                 fg=C["gold"], font=("Tahoma", 9, "bold")).pack(anchor="e", padx=18, pady=(0, 22))
        self.content = tk.Frame(shell, bg=C["bg"])
        self.content.pack(side="right", fill="both", expand=True)
        self.status = tk.Label(self, text="جاهز • بياناتك محفوظة على هذا الجهاز",
                               bg="#EAF0ED", fg=C["muted"], anchor="e",
                               font=("Tahoma", 8), padx=16, pady=6)
        self.status.pack(side="bottom", fill="x")

    def card(self, parent, padx=0, pady=0):
        frame = tk.Frame(parent, bg=C["card"], highlightbackground=C["line"],
                         highlightthickness=1, bd=0)
        frame.pack(fill="both", expand=True, padx=padx, pady=pady)
        return frame

    def page_heading(self, parent, title, subtitle, action=None):
        row = tk.Frame(parent, bg=C["bg"])
        row.pack(fill="x", padx=26, pady=(24, 16))
        left = tk.Frame(row, bg=C["bg"])
        left.pack(side="right", fill="x", expand=True)
        tk.Label(left, text=title, bg=C["bg"], fg=C["text"],
                 font=("Tahoma", 19, "bold")).pack(anchor="e")
        tk.Label(left, text=subtitle, bg=C["bg"], fg=C["muted"],
                 font=("Tahoma", 9)).pack(anchor="e", pady=(5, 0))
        if action:
            action.pack(side="left", padx=(0, 2))
        return row

    def show_page(self, key):
        if self.page == "notes":
            self._autosave_note()
        self.page = key
        for child in self.content.winfo_children():
            child.destroy()
        titles = {"home": "نظرة عامة", "tasks": "إدارة المهام",
                  "notes": "دفتر الملاحظات", "backup": "النسخ الاحتياطي",
                  "security": "الأمان وكلمة السر", "about": "عن رفيق"}
        self.top_title.configure(text=titles.get(key, "رفيق"))
        for name, button in self.nav_buttons.items():
            button.configure(bg=C["nav2"] if name == key else C["nav"],
                             fg="white" if name == key else "#D6E5E0")
        if key == "home":
            self.build_home()
        elif key == "tasks":
            self.build_tasks()
        elif key == "notes":
            self.build_notes()
        elif key == "backup":
            self.build_backup()
        elif key == "security":
            self.build_security()
        else:
            self.build_about()

    def build_home(self):
        p = self.content
        self.page_heading(p, "أهلاً بيك 👋", "هنا تقدر تتابع يومك وتصل لكل شغلك من مكان واحد.",
                          ttk.Button(p, text="+ مهمة جديدة", style="Accent.TButton",
                                     command=self.task_dialog))
        stats = tk.Frame(p, bg=C["bg"])
        stats.pack(fill="x", padx=22, pady=3)
        self.stats = {}
        for key, title, accent in (("open", "مهام قيد التنفيذ", C["green"]),
                                   ("done", "مهام مكتملة", C["blue"]),
                                   ("notes", "ملاحظات محفوظة", "#A7833D")):
            box = tk.Frame(stats, bg=C["card"], highlightbackground=C["line"],
                           highlightthickness=1)
            box.pack(side="right", fill="both", expand=True, padx=5, ipady=12)
            tk.Label(box, text=title, bg=C["card"], fg=C["muted"],
                     font=("Tahoma", 9)).pack(anchor="e", padx=16, pady=(13, 3))
            self.stats[key] = tk.Label(box, text="0", bg=C["card"], fg=accent,
                                       font=("Tahoma", 25, "bold"))
            self.stats[key].pack(anchor="e", padx=16, pady=(0, 10))
        lower = tk.Frame(p, bg=C["bg"])
        lower.pack(fill="both", expand=True, padx=22, pady=17)
        recent = tk.Frame(lower, bg=C["card"], highlightbackground=C["line"],
                          highlightthickness=1)
        recent.pack(side="right", fill="both", expand=True, padx=(5, 8))
        header = tk.Frame(recent, bg=C["card"])
        header.pack(fill="x", padx=17, pady=14)
        tk.Label(header, text="المهام القادمة", bg=C["card"], fg=C["text"],
                 font=("Tahoma", 12, "bold")).pack(side="right")
        ttk.Button(header, text="عرض الكل", style="Soft.TButton",
                   command=lambda: self.show_page("tasks")).pack(side="left")
        self.home_tree = ttk.Treeview(recent, columns=("due", "priority", "title"),
                                      show="headings", height=8)
        for col, label, width in (("due", "الموعد", 115), ("priority", "الأولوية", 100),
                                  ("title", "المهمة", 320)):
            self.home_tree.heading(col, text=label)
            self.home_tree.column(col, width=width, anchor="center")
        home_table = tk.Frame(recent, bg=C["card"])
        home_table.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.home_tree.pack(in_=home_table, side="right", fill="both", expand=True)
        home_vscroll = ttk.Scrollbar(home_table, orient="vertical", command=self.home_tree.yview)
        home_vscroll.pack(side="left", fill="y")
        self.home_tree.configure(yscrollcommand=home_vscroll.set)
        quick = tk.Frame(lower, bg=C["card"], width=245,
                         highlightbackground=C["line"], highlightthickness=1)
        quick.pack(side="left", fill="y", padx=(8, 5))
        quick.pack_propagate(False)
        tk.Label(quick, text="اختصارات سريعة", bg=C["card"], fg=C["text"],
                 font=("Tahoma", 12, "bold")).pack(anchor="e", padx=16, pady=(17, 14))
        ttk.Button(quick, text="＋ كتابة ملاحظة", style="Soft.TButton",
                   command=lambda: (self.show_page("notes"), self.new_note())).pack(fill="x", padx=14, pady=5)
        ttk.Button(quick, text="فتح المهام", command=lambda: self.show_page("tasks")).pack(fill="x", padx=14, pady=5)
        tk.Label(quick, text="كل إنجاز صغير بقرّبك من هدفك.", bg=C["softgold"], fg="#8B6C2C",
                 wraplength=190,
                 justify="right", font=("Tahoma", 9), padx=10, pady=12).pack(fill="x", padx=13, pady=(22, 10))

    def build_tasks(self):
        p = self.content
        self.page_heading(p, "مهامك في مكان واحد", "أضف مهامك، رتّب أولوياتك، وتابع إنجازك.",
                          ttk.Button(p, text="+ إضافة مهمة", style="Accent.TButton",
                                     command=self.task_dialog))
        panel = tk.Frame(p, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        panel.pack(fill="both", expand=True, padx=24, pady=(0, 22))
        toolbar = tk.Frame(panel, bg=C["card"])
        toolbar.pack(fill="x", padx=14, pady=14)
        ttk.Button(toolbar, text="تعديل", command=self.edit_task).pack(side="right", padx=3)
        ttk.Button(toolbar, text="إنجاز / إعادة فتح", command=self.toggle_task).pack(side="right", padx=3)
        ttk.Button(toolbar, text="حذف", command=self.delete_task).pack(side="right", padx=3)
        ttk.Button(toolbar, text="تصدير Excel / CSV", command=self.export).pack(side="right", padx=3)
        self.task_query = tk.StringVar()
        search = ttk.Entry(toolbar, textvariable=self.task_query, width=22, justify="right")
        search.pack(side="left", padx=4)
        search.insert(0, "")
        search.bind("<KeyRelease>", lambda _e: self.refresh_tasks())
        self.task_filter = tk.StringVar(value="الكل")
        combo = ttk.Combobox(toolbar, textvariable=self.task_filter, state="readonly",
                             values=("الكل", "غير المكتملة", "المكتملة"), width=14)
        combo.pack(side="left", padx=4)
        combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_tasks())
        self.task_tree = ttk.Treeview(panel, columns=("state", "priority", "due", "title"),
                                      show="headings", selectmode="browse")
        for col, title, width in (("state", "الحالة", 105), ("priority", "الأولوية", 105),
                                  ("due", "الموعد", 135), ("title", "عنوان المهمة", 450)):
            self.task_tree.heading(col, text=title)
            self.task_tree.column(col, width=width, anchor="center")
        task_table = tk.Frame(panel, bg=C["card"])
        task_table.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self.task_tree.pack(in_=task_table, side="right", fill="both", expand=True)
        task_vscroll = ttk.Scrollbar(task_table, orient="vertical", command=self.task_tree.yview)
        task_vscroll.pack(side="left", fill="y")
        task_hscroll = ttk.Scrollbar(panel, orient="horizontal", command=self.task_tree.xview)
        task_hscroll.pack(fill="x", padx=14, pady=(0, 8))
        self.task_tree.configure(yscrollcommand=task_vscroll.set, xscrollcommand=task_hscroll.set)
        self.task_tree.bind("<Double-1>", lambda _e: self.edit_task())
        self.refresh_tasks()

    def build_notes(self):
        p = self.content
        self.page_heading(p, "دفتر ملاحظاتك", "أفكارك وتفاصيلك محفوظة وتقدر ترجع ليها متى ما داير.",
                          ttk.Button(p, text="+ ملاحظة جديدة", style="Accent.TButton",
                                     command=self.new_note))
        outer = tk.Frame(p, bg=C["bg"])
        outer.pack(fill="both", expand=True, padx=24, pady=(0, 22))
        listing = tk.Frame(outer, bg=C["card"], width=245,
                           highlightbackground=C["line"], highlightthickness=1)
        listing.pack(side="right", fill="y", padx=(0, 10))
        listing.pack_propagate(False)
        tk.Label(listing, text="الملاحظات المحفوظة", bg=C["card"], fg=C["text"],
                 font=("Tahoma", 10, "bold")).pack(anchor="e", padx=14, pady=14)
        self.note_list = tk.Listbox(listing, justify="right", font=("Tahoma", 10),
                                    relief="flat", bd=0, exportselection=False,
                                    activestyle="none", selectbackground=C["soft"],
                                    selectforeground=C["text"])
        self.note_list.pack(fill="both", expand=True, padx=8, pady=(0, 10))
        self.note_list.bind("<<ListboxSelect>>", self.load_note)
        editor = tk.Frame(outer, bg=C["card"], highlightbackground=C["line"],
                          highlightthickness=1)
        editor.pack(side="right", fill="both", expand=True)
        tk.Label(editor, text="عنوان الملاحظة", bg=C["card"], fg=C["muted"],
                 font=("Tahoma", 9)).pack(anchor="e", padx=17, pady=(15, 5))
        self.note_title = ttk.Entry(editor, justify="right")
        self.note_title.pack(fill="x", padx=16)
        tk.Label(editor, text="المحتوى", bg=C["card"], fg=C["muted"],
                 font=("Tahoma", 9)).pack(anchor="e", padx=17, pady=(13, 5))
        self.note_body = tk.Text(editor, wrap="word", font=("Tahoma", 11),
                                 padx=12, pady=12, relief="flat", undo=True,
                                 bg="#FCFDFC", fg=C["text"], insertbackground=C["green"])
        self.note_body.pack(fill="both", expand=True, padx=15, pady=(0, 10))
        self.note_title.bind("<KeyRelease>", self._schedule_note_autosave)
        self.note_title.bind("<FocusOut>", self._schedule_note_autosave)
        self.note_body.bind("<KeyRelease>", self._schedule_note_autosave)
        self.note_body.bind("<FocusOut>", self._schedule_note_autosave)
        buttons = tk.Frame(editor, bg=C["card"])
        buttons.pack(fill="x", padx=15, pady=(0, 13))
        ttk.Button(buttons, text="حفظ الملاحظة", style="Accent.TButton",
                   command=self.save_note).pack(side="right")
        ttk.Button(buttons, text="ملاحظة جديدة", style="Soft.TButton",
                   command=self.new_note).pack(side="right", padx=6)
        ttk.Button(buttons, text="حذف", command=self.delete_note).pack(side="left")
        self.refresh_notes()

    def build_backup(self):
        p = self.content
        self.page_heading(p, "حافظ على بياناتك", "أنشئ نسخة احتياطية أو استعد نسخة سابقة بسهولة.")
        box = tk.Frame(p, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        box.pack(fill="x", padx=26, pady=5)
        tk.Label(box, text="النسخ الاحتياطي والاستعادة", bg=C["card"], fg=C["text"],
                 font=("Tahoma", 14, "bold")).pack(anchor="e", padx=22, pady=(22, 7))
        tk.Label(box, text="قاعدة بيانات رفيق محفوظة في جهازك. احتفظ بنسخة خارجية لحماية معلوماتك.",
                 bg=C["card"], fg=C["muted"], font=("Tahoma", 9),
                 wraplength=650, justify="right").pack(anchor="e", padx=22, pady=(0, 18))
        row = tk.Frame(box, bg=C["card"])
        row.pack(anchor="e", padx=20, pady=(0, 22))
        ttk.Button(row, text="إنشاء نسخة احتياطية", style="Accent.TButton",
                   command=self.backup).pack(side="right", padx=5)
        ttk.Button(row, text="استعادة نسخة", style="Soft.TButton",
                   command=self.restore).pack(side="right", padx=5)
        tk.Label(p, text="موقع الحفظ الحالي", bg=C["bg"], fg=C["muted"],
                 font=("Tahoma", 9)).pack(anchor="e", padx=30, pady=(20, 4))
        tk.Label(p, text=DB_FILE, bg=C["bg"], fg=C["text"],
                 font=("Consolas", 9)).pack(anchor="e", padx=30)

    def build_security(self):
        p = self.content
        self.page_heading(p, "حماية رفيق", "كلمة السر مطلوبة عند كل تشغيل، ويمكنك تغييرها متى احتجت.")
        box = tk.Frame(p, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        box.pack(fill="x", padx=26, pady=5)
        tk.Label(box, text="تغيير كلمة السر", bg=C["card"], fg=C["text"],
                 font=("Tahoma", 14, "bold")).pack(anchor="e", padx=22, pady=(22, 7))
        tk.Label(box, text="أدخل كلمة السر الحالية ثم اختر كلمة سر جديدة لا تقل عن 8 أحرف.",
                 bg=C["card"], fg=C["muted"], font=("Tahoma", 9),
                 wraplength=650, justify="right").pack(anchor="e", padx=22, pady=(0, 18))
        fields = {}
        for label, key in (("كلمة السر الحالية", "current"),
                           ("كلمة السر الجديدة", "new"),
                           ("تأكيد كلمة السر الجديدة", "confirm")):
            tk.Label(box, text=label, bg=C["card"], fg=C["muted"],
                     font=("Tahoma", 9)).pack(anchor="e", padx=22, pady=(7, 4))
            entry = ttk.Entry(box, show="•", justify="right", width=34)
            entry.pack(anchor="e", padx=22, pady=(0, 5))
            fields[key] = entry
        actions = tk.Frame(box, bg=C["card"])
        actions.pack(fill="x", padx=22, pady=20)
        ttk.Button(actions, text="حفظ كلمة السر الجديدة", style="Accent.TButton",
                   command=lambda: self.change_password(fields)).pack(side="right")
        ttk.Button(actions, text="قفل رفيق الآن", style="Soft.TButton",
                   command=self.lock_app).pack(side="left")

    def lock_app(self):
        self.withdraw()
        if self.authenticate():
            self.deiconify()
        else:
            self.close()

    def change_password(self, fields):
        current = fields["current"].get()
        new = fields["new"].get()
        confirm = fields["confirm"].get()
        row = self.db.execute("SELECT salt,password_hash,iterations FROM app_security WHERE id=1").fetchone()
        if not row:
            messagebox.showerror("الأمان", "إعداد كلمة السر غير مكتمل.")
            return
        candidate = hashlib.pbkdf2_hmac("sha256", current.encode("utf-8"),
                                        row["salt"], row["iterations"])
        if not hmac.compare_digest(candidate, row["password_hash"]):
            messagebox.showerror("كلمة السر", "كلمة السر الحالية غير صحيحة.")
            fields["current"].focus_set()
            return
        if len(new) < 8:
            messagebox.showwarning("كلمة السر", "استخدم 8 أحرف على الأقل.")
            fields["new"].focus_set()
            return
        if new != confirm:
            messagebox.showwarning("التأكيد", "كلمتا السر الجديدتان غير متطابقتين.")
            fields["confirm"].focus_set()
            return
        salt, digest, iterations = make_password_hash(new)
        self.db.execute("UPDATE app_security SET salt=?,password_hash=?,iterations=? WHERE id=1",
                        (salt, digest, iterations))
        self.db.commit()
        for field in fields.values():
            field.delete(0, "end")
        messagebox.showinfo("الأمان", "تم تغيير كلمة السر بنجاح.")

    def build_about(self):
        p = self.content
        self.page_heading(p, "رفيق", "منظم شخصي عربي بسيط وعملي.")
        box = tk.Frame(p, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        box.pack(fill="x", padx=26, pady=5)
        tk.Label(box, text="مساحتك لترتيب يومك", bg=C["card"], fg=C["green"],
                 font=("Tahoma", 20, "bold")).pack(anchor="e", padx=24, pady=(25, 8))
        tk.Label(box, text="رفيق يساعدك على إدارة المهام والملاحظات في تطبيق واحد،\nمع حفظ محلي لبياناتك والعمل دون اتصال بالإنترنت.",
                 bg=C["card"], fg=C["muted"], justify="right",
                 font=("Tahoma", 10)).pack(anchor="e", padx=24, pady=(0, 25))

    def refresh_all(self):
        self.refresh_stats()
        if self.page == "tasks":
            self.refresh_tasks()
        if self.page == "notes":
            self.refresh_notes()
        if self.page == "home":
            self.refresh_home()

    def refresh_stats(self):
        if not hasattr(self, "stats"):
            return
        values = {
            "open": self.db.execute("SELECT COUNT(*) FROM tasks WHERE done=0").fetchone()[0],
            "done": self.db.execute("SELECT COUNT(*) FROM tasks WHERE done=1").fetchone()[0],
            "notes": self.db.execute("SELECT COUNT(*) FROM notes").fetchone()[0],
        }
        for key, value in values.items():
            if key in self.stats and self.stats[key].winfo_exists():
                self.stats[key].configure(text=str(value))

    def refresh_home(self):
        if not hasattr(self, "home_tree") or not self.home_tree.winfo_exists():
            return
        for item in self.home_tree.get_children():
            self.home_tree.delete(item)
        rows = self.db.execute("SELECT * FROM tasks WHERE done=0 ORDER BY CASE priority WHEN 'عاجل' THEN 0 WHEN 'مهم' THEN 1 ELSE 2 END, due, id DESC LIMIT 8")
        for r in rows:
            self.home_tree.insert("", "end", iid=str(r["id"]),
                                  values=(r["due"] or "—", r["priority"], r["title"]))

    def refresh_tasks(self):
        if not hasattr(self, "task_tree") or not self.task_tree.winfo_exists():
            return
        for item in self.task_tree.get_children():
            self.task_tree.delete(item)
        mode = self.task_filter.get()
        sql, args = "SELECT * FROM tasks WHERE 1=1", []
        if mode == "غير المكتملة":
            sql += " AND done=0"
        elif mode == "المكتملة":
            sql += " AND done=1"
        term = self.task_query.get().strip()
        if term:
            sql += " AND (title LIKE ? OR details LIKE ?)"
            args.extend((f"%{term}%", f"%{term}%"))
        sql += " ORDER BY done, CASE priority WHEN 'عاجل' THEN 0 WHEN 'مهم' THEN 1 ELSE 2 END, due, id DESC"
        for r in self.db.execute(sql, args):
            self.task_tree.insert("", "end", iid=str(r["id"]),
                                  values=("مكتملة" if r["done"] else "قيد التنفيذ",
                                          r["priority"], r["due"] or "—", r["title"]))
        self.refresh_stats()

    def task_dialog(self, record=None):
        win = tk.Toplevel(self)
        win.title("تعديل مهمة" if record else "إضافة مهمة")
        win.geometry("470x440")
        win.minsize(420, 400)
        win.configure(bg=C["bg"])
        win.transient(self)
        win.grab_set()
        tk.Label(win, text="تفاصيل المهمة", bg=C["bg"], fg=C["text"],
                 font=("Tahoma", 15, "bold")).pack(anchor="e", padx=22, pady=(20, 8))
        fields = {}
        defaults = {"title": record["title"] if record else "",
                    "details": record["details"] if record else "",
                    "due": record["due"] if record else ""}
        for label, key in (("عنوان المهمة *", "title"), ("التفاصيل", "details"),
                           ("الموعد (YYYY-MM-DD)", "due")):
            tk.Label(win, text=label, bg=C["bg"], fg=C["muted"],
                     font=("Tahoma", 9)).pack(anchor="e", padx=22, pady=(10, 4))
            entry = ttk.Entry(win, justify="right")
            entry.pack(fill="x", padx=22)
            entry.insert(0, defaults[key])
            fields[key] = entry
        tk.Label(win, text="الأولوية", bg=C["bg"], fg=C["muted"],
                 font=("Tahoma", 9)).pack(anchor="e", padx=22, pady=(10, 4))
        priority = ttk.Combobox(win, state="readonly", values=("عادي", "مهم", "عاجل"),
                                justify="right")
        priority.set(record["priority"] if record else "عادي")
        priority.pack(fill="x", padx=22)

        def save():
            title, due = fields["title"].get().strip(), fields["due"].get().strip()
            if not title:
                messagebox.showwarning("تنبيه", "اكتب عنوان المهمة.", parent=win)
                fields["title"].focus_set()
                return
            if due:
                try:
                    datetime.strptime(due, "%Y-%m-%d")
                except ValueError:
                    messagebox.showwarning("التاريخ", "استخدم الصيغة YYYY-MM-DD.", parent=win)
                    return
            vals = (title, fields["details"].get().strip(), due, priority.get())
            if record:
                self.db.execute("UPDATE tasks SET title=?,details=?,due=?,priority=? WHERE id=?",
                                (*vals, record["id"]))
            else:
                self.db.execute("INSERT INTO tasks(title,details,due,priority,created) VALUES(?,?,?,?,?)",
                                (*vals, datetime.now().isoformat(timespec="seconds")))
            self.db.commit()
            win.destroy()
            self.refresh_all()
            self.set_status("تم حفظ المهمة بنجاح")

        ttk.Button(win, text="حفظ المهمة", style="Accent.TButton", command=save).pack(pady=18)

    def selected_task(self):
        if not hasattr(self, "task_tree"):
            return None
        chosen = self.task_tree.selection()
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
            self.refresh_all()
            self.set_status("تم تحديث حالة المهمة")

    def delete_task(self):
        task_id = self.selected_task()
        if task_id and messagebox.askyesno("تأكيد الحذف", "هل تريد حذف المهمة المحددة؟"):
            self.db.execute("DELETE FROM tasks WHERE id=?", (task_id,))
            self.db.commit()
            self.refresh_all()
            self.set_status("تم حذف المهمة")

    def refresh_notes(self):
        if not hasattr(self, "note_list") or not self.note_list.winfo_exists():
            return
        self.notes = list(self.db.execute("SELECT * FROM notes ORDER BY updated DESC, id DESC"))
        self.note_list.delete(0, "end")
        for note in self.notes:
            self.note_list.insert("end", note["title"])
        self.refresh_stats()

    def load_note(self, _event=None):
        if self._note_dirty:
            self._autosave_note()
        if self._autosave_job:
            self.after_cancel(self._autosave_job)
            self._autosave_job = None
        self._note_dirty = False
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
        if not hasattr(self, "note_title") or not self.note_title.winfo_exists():
            self.show_page("notes")
        elif self._note_dirty:
            self._autosave_note()
        if self._autosave_job:
            self.after_cancel(self._autosave_job)
            self._autosave_job = None
        self._note_dirty = False
        self.selected_note = None
        self.note_list.selection_clear(0, "end")
        self.note_title.delete(0, "end")
        self.note_body.delete("1.0", "end")
        self.note_title.focus_set()

    def _schedule_note_autosave(self, _event=None):
        if not hasattr(self, "note_title") or not self.note_title.winfo_exists():
            return
        self._note_dirty = True
        if self._autosave_job:
            self.after_cancel(self._autosave_job)
        self._autosave_job = self.after(900, self._autosave_note)

    def _autosave_note(self):
        if self._autosave_job:
            try:
                self.after_cancel(self._autosave_job)
            except tk.TclError:
                pass
            self._autosave_job = None
        if not self._note_dirty:
            return
        if not hasattr(self, "note_title") or not self.note_title.winfo_exists():
            return
        title = self.note_title.get().strip()
        body = self.note_body.get("1.0", "end-1c")
        if not title and not body.strip():
            self._note_dirty = False
            return
        title = title or "ملاحظة بدون عنوان"
        now = datetime.now().isoformat(timespec="seconds")
        if self.selected_note:
            self.db.execute(
                "UPDATE notes SET title=?,body=?,updated=? WHERE id=?",
                (title, body, now, self.selected_note))
        else:
            cur = self.db.execute(
                "INSERT INTO notes(title,body,updated) VALUES(?,?,?)",
                (title, body, now))
            self.selected_note = cur.lastrowid
        self.db.commit()
        self._note_dirty = False
        self.refresh_stats()
        self.set_status("تم حفظ الملاحظة تلقائياً")

    def save_note(self):
        if not hasattr(self, "note_title") or not self.note_title.winfo_exists():
            return
        if self._autosave_job:
            self.after_cancel(self._autosave_job)
            self._autosave_job = None
        title = self.note_title.get().strip()
        body = self.note_body.get("1.0", "end-1c")
        if not title:
            messagebox.showwarning("تنبيه", "اكتب عنوان الملاحظة أولاً.")
            self.note_title.focus_set()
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
        self._note_dirty = False
        self.refresh_notes()
        for i, note in enumerate(self.notes):
            if note["id"] == self.selected_note:
                self.note_list.selection_set(i)
                self.note_list.activate(i)
                break
        self.set_status("تم حفظ الملاحظة بنجاح")

    def delete_note(self):
        if not self.selected_note:
            messagebox.showinfo("تنبيه", "حدد ملاحظة محفوظة.")
            return
        if messagebox.askyesno("تأكيد الحذف", "هل تريد حذف الملاحظة المحددة؟"):
            self.db.execute("DELETE FROM notes WHERE id=?", (self.selected_note,))
            self.db.commit()
            self.new_note()
            self.refresh_all()
            self.set_status("تم حذف الملاحظة")

    def quick_new(self):
        if self.page == "notes":
            self.new_note()
        else:
            self.task_dialog()

    def focus_search(self):
        if self.page == "tasks":
            for child in self.content.winfo_children():
                for sub in child.winfo_children():
                    for item in sub.winfo_children():
                        if isinstance(item, ttk.Entry):
                            item.focus_set()
                            return

    def backup(self):
        target = filedialog.asksaveasfilename(
            title="حفظ نسخة احتياطية", defaultextension=".db",
            initialfile=f"Rafiq-backup-{date.today().isoformat()}.db",
            filetypes=(("قاعدة بيانات SQLite", "*.db"),))
        if not target:
            return
        if os.path.normcase(os.path.abspath(target)) == os.path.normcase(os.path.abspath(DB_FILE)):
            messagebox.showwarning("النسخ الاحتياطي", "اختَر مكاناً آخر خارج ملف قاعدة البيانات الحالي.")
            return
        backup_db = None
        try:
            self.db.commit()
            backup_db = sqlite3.connect(target)
            self.db.backup(backup_db)
            check = backup_db.execute("PRAGMA integrity_check").fetchone()[0]
            if check != "ok":
                raise sqlite3.DatabaseError(f"فشل فحص النسخة الاحتياطية: {check}")
            backup_db.close()
            backup_db = None
            messagebox.showinfo("رفيق", "تم إنشاء نسخة احتياطية سليمة بنجاح.")
        except Exception as exc:
            if backup_db is not None:
                backup_db.close()
            messagebox.showerror("تعذر إنشاء النسخة", f"لم يتم إنشاء نسخة سليمة.\\n{exc}")

    def restore(self):
        source = filedialog.askopenfilename(
            title="اختيار نسخة احتياطية",
            filetypes=(("قاعدة بيانات SQLite", "*.db"),))
        if not source:
            return
        if os.path.normcase(os.path.abspath(source)) == os.path.normcase(os.path.abspath(DB_FILE)):
            messagebox.showwarning("استعادة النسخة", "الملف المختار هو قاعدة البيانات الحالية، اختَر نسخة احتياطية أخرى.")
            return
        if not messagebox.askyesno(
            "تأكيد الاستعادة",
            "سيتم استبدال بيانات رفيق الحالية بالنسخة المختارة. سننشئ نسخة أمان من البيانات الحالية أولاً. هل تريد المتابعة؟",
            parent=self
        ):
            return

        safety_path = None
        source_db = None
        safety_db = None
        try:
            source_db = sqlite3.connect(source)
            integrity = source_db.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise sqlite3.DatabaseError(f"النسخة تالفة أو غير مكتملة: {integrity}")
            tables = {
                row[0] for row in source_db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            required = {"tasks", "notes", "app_security"}
            if not required.issubset(tables):
                raise sqlite3.DatabaseError("النسخة لا تحتوي على جميع جداول رفيق المطلوبة.")
            security_row = source_db.execute(
                "SELECT salt,password_hash,iterations FROM app_security WHERE id=1"
            ).fetchone()
            if not security_row or not security_row[0] or not security_row[1] or security_row[2] < 100000:
                raise sqlite3.DatabaseError("بيانات حماية كلمة السر في النسخة غير صالحة.")

            self.db.commit()
            fd, safety_path = tempfile.mkstemp(prefix="rafiq-before-restore-", suffix=".db", dir=DATA_DIR)
            os.close(fd)
            safety_db = sqlite3.connect(safety_path)
            self.db.backup(safety_db)
            safety_db.close()
            safety_db = None

            source_db.backup(self.db)
            self.db.commit()
            self.refresh_all()
            messagebox.showinfo("رفيق", "تمت استعادة النسخة وفحص سلامة قاعدة البيانات بنجاح.")
        except Exception as exc:
            try:
                if safety_db is not None:
                    safety_db.close()
                if safety_path and os.path.exists(safety_path):
                    if self.db:
                        rollback_db = sqlite3.connect(safety_path)
                        rollback_db.backup(self.db)
                        self.db.commit()
                        rollback_db.close()
                        self.refresh_all()
            except Exception as rollback_exc:
                messagebox.showerror(
                    "تنبيه مهم",
                    "تعذرت الاستعادة وفشلت محاولة الرجوع لنسخة الأمان. لا تحذف أي ملف من مجلد بيانات رفيق.\\n"
                    + str(rollback_exc),
                    parent=self
                )
            messagebox.showerror("تعذر الاستعادة", f"لم يتم اعتماد النسخة المختارة.\\n{exc}", parent=self)
        finally:
            if source_db is not None:
                source_db.close()
            if safety_db is not None:
                safety_db.close()
            if safety_path and os.path.exists(safety_path):
                try:
                    os.remove(safety_path)
                except OSError:
                    pass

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
        messagebox.showinfo("رفيق", "تم تصدير قائمة المهام.")

    def set_status(self, text):
        self.status.configure(text=text)

    def close(self):
        try:
            if self.page == "notes":
                self._autosave_note()
            self.db.commit()
            self.db.close()
        finally:
            self.destroy()


if __name__ == "__main__":
    try:
        Rafiq().mainloop()
    except Exception as exc:
        import traceback
        error_path = os.path.join(DATA_DIR, "startup-error.txt")
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(error_path, "w", encoding="utf-8") as log:
                traceback.print_exc(file=log)
        except Exception:
            pass
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                0,
                "تعذر تشغيل رفيق. تم حفظ تفاصيل المشكلة في الملف:\\n"
                + error_path + "\\n\\n" + str(exc),
                "رفيق - خطأ في بدء التشغيل",
                0x10
            )
        except Exception:
            pass
