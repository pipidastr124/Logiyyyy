from customtkinter import *
from socket import *
import threading
import base64
import io
import time
import hashlib
from tkinter import filedialog
from PIL import Image, ImageTk
import data as d

USER_COLORS = [
    "#E74C3C", "#E67E22", "#F1C40F", "#2ECC71",
    "#1ABC9C", "#3498DB", "#9B59B6", "#E91E63",
    "#00BCD4", "#FF5722", "#8BC34A", "#FF9800",
]

def username_color(name: str) -> str:
    idx = int(hashlib.md5(name.encode()).hexdigest(), 16) % len(USER_COLORS)
    return USER_COLORS[idx]

def avatar_initials(name: str) -> str:
    parts = name.strip().split()
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return name[:2].upper() if len(name) >= 2 else name.upper()


class ProfilePanel(CTkToplevel):
    def __init__(self, master, username: str, msg_count: int, color: str):
        super().__init__(master)
        self.title(f"Профіль — {username}")
        self.geometry("260x320")
        self.resizable(False, False)
        self.grab_set()

        CTkLabel(self, text=avatar_initials(username),
                 font=CTkFont(size=48, weight="bold"),
                 text_color=color,
                 width=90, height=90,
                 fg_color=("gray85", "gray20"),
                 corner_radius=45).pack(pady=(30, 10))

        CTkLabel(self, text=username,
                 font=CTkFont(size=20, weight="bold"),
                 text_color=color).pack()

        CTkLabel(self, text=f"Повідомлень у чаті: {msg_count}",
                 font=CTkFont(size=13),
                 text_color=("gray40", "gray60")).pack(pady=(6, 20))

        CTkButton(self, text="Закрити", command=self.destroy).pack()


class LogiTalk(CTk):
    def __init__(self):
        super().__init__()

        self.title("LogiTalk")
        self.geometry("620x480")
        self.minsize(500, 360)

        self.username = "Клієнт"
        self._msg_times: list = []
        self._SPAM_LIMIT  = 5
        self._SPAM_WINDOW = 5.0
        self._muted_until = 0.0

        self._collapsed: dict    = {}
        self._user_frames: dict  = {}
        self._user_msg_count: dict = {}
        self._reply_to: dict | None = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_sidebar()
        self._build_chat()
        self._build_bottom()
        self._connect()

    def _build_sidebar(self):
        self.frame = CTkFrame(self, width=190, corner_radius=0)
        self.frame.grid(row=0, column=0, rowspan=3, sticky="ns")
        self.frame.grid_propagate(False)

        CTkLabel(self.frame, text="LogiTalk",
                 font=CTkFont(size=18, weight="bold")).pack(pady=(24, 4))

        CTkLabel(self.frame, text="──────────────",
                 text_color=("gray60", "gray40")).pack()

        self.label = CTkLabel(self.frame, text=f"Привіт,\n{self.username}",
                              font=CTkFont(size=13), wraplength=160)
        self.label.pack(pady=(16, 6))

        self.entry = CTkEntry(self.frame, placeholder_text="Новий нікнейм")
        self.entry.pack(padx=14)

        CTkButton(self.frame, text="Змінити нік", height=30,
                  command=lambda: self.set_username()).pack(pady=10, padx=14)

        self.spam_label = CTkLabel(self.frame, text="", text_color="red",
                                   wraplength=170, font=CTkFont(size=11))
        self.spam_label.pack(pady=4, padx=10)

        CTkOptionMenu(self.frame, values=["Темна", "Світла"],
                      command=lambda v: self.change_theme(v)).pack(
                      side="bottom", pady=18, padx=14)

    def _build_chat(self):
        self.chat_text = CTkScrollableFrame(self)
        self.chat_text.grid(row=0, column=1, sticky="nsew")

    def _build_bottom(self):
        self.reply_bar = CTkFrame(self, height=28,
                                  fg_color=("gray88", "gray18"),
                                  corner_radius=0)
        self.reply_bar.grid(row=1, column=1, sticky="ew")
        self.reply_bar.grid_columnconfigure(0, weight=1)
        self.reply_bar.grid_remove()

        self.reply_label = CTkLabel(self.reply_bar, text="", anchor="w",
                                    font=CTkFont(size=11),
                                    text_color=("gray30", "gray70"))
        self.reply_label.grid(row=0, column=0, sticky="ew", padx=10)

        CTkButton(self.reply_bar, text="✕", width=26, height=22,
                  fg_color="transparent",
                  command=lambda: self.cancel_reply()).grid(row=0, column=1, padx=4)

        bottom = CTkFrame(self, corner_radius=0)
        bottom.grid(row=2, column=1, sticky="ew")
        bottom.grid_columnconfigure(0, weight=1)

        self.message_input = CTkEntry(bottom, placeholder_text="Повідомлення…",
                                      height=36)
        self.message_input.grid(row=0, column=0, sticky="ew",
                                padx=(8, 4), pady=7)
        self.message_input.bind("<Return>", lambda e: self.send_message())

        CTkButton(bottom, text="➤", width=38, height=36,
                  command=lambda: self.send_message()).grid(
                  row=0, column=1, padx=2, pady=7)

        CTkButton(bottom, text="🖼", width=38, height=36,
                  command=lambda: self.open_image()).grid(
                  row=0, column=2, padx=(2, 8), pady=7)

    def _connect(self):
        try:
            self.sock = socket(AF_INET, SOCK_STREAM)
            self.sock.connect((d.HOST, d.PORT))
            self.sock.sendall(
                f"TEXT@{self.username}@@[SYSTEM] {self.username} приєднався!\n".encode())
            threading.Thread(target=self.recv_message, daemon=True).start()
        except Exception as e:
            self.add_message("SYSTEM", "", f"Не вдалось підключитись: {e}")

    def set_username(self):
        new = self.entry.get().strip()
        if new:
            self.username = new
        self.label.configure(text=f"Привіт,\n{self.username}")
        self.entry.delete(0, END)

    def _check_spam(self) -> bool:
        now = time.time()
        if now < self._muted_until:
            rem = round(self._muted_until - now, 1)
            self.spam_label.configure(text=f"⛔ Зачекайте {rem}с")
            return False
        self._msg_times = [t for t in self._msg_times if now - t < self._SPAM_WINDOW]
        self._msg_times.append(now)
        if len(self._msg_times) > self._SPAM_LIMIT:
            self._muted_until = now + 10.0
            self._msg_times.clear()
            self.spam_label.configure(text="⛔ Спам! Мут 10с")
            self.after(10500, lambda: self.spam_label.configure(text=""))
            return False
        self.spam_label.configure(text="")
        return True

    def _inc_msg_count(self, sender: str):
        self._user_msg_count[sender] = self._user_msg_count.get(sender, 0) + 1

    def _make_bubble(self, sender: str, own: bool) -> CTkFrame:
        bg = ("gray78", "gray22") if own else ("gray90", "gray17")

        wrapper = CTkFrame(self.chat_text, fg_color="transparent")

        if sender not in self._user_frames:
            self._user_frames[sender] = []
        self._user_frames[sender].append(wrapper)

        if not self._collapsed.get(sender, False):
            wrapper.pack(anchor="e" if own else "w",
                         pady=4, padx=10, fill="x")

        bubble = CTkFrame(wrapper, fg_color=bg, corner_radius=12)
        bubble.pack(anchor="e" if own else "w", fill="x")
        return bubble

    def _toggle_user(self, sender: str):
        self._collapsed[sender] = not self._collapsed.get(sender, False)
        collapsed = self._collapsed[sender]
        for fr in self._user_frames.get(sender, []):
            if collapsed:
                fr.pack_forget()
            else:
                fr.pack(anchor="w", pady=4, padx=10, fill="x")

    def _open_profile(self, sender: str):
        ProfilePanel(self, sender,
                     self._user_msg_count.get(sender, 0),
                     username_color(sender))

    def _add_header(self, bubble: CTkFrame, sender: str, own: bool):
        color = username_color(sender)
        row = CTkFrame(bubble, fg_color="transparent")
        row.pack(anchor="e" if own else "w", fill="x", padx=8, pady=(6, 0))

        avatar = CTkLabel(row,
                          text=avatar_initials(sender),
                          font=CTkFont(size=10, weight="bold"),
                          text_color="white",
                          width=26, height=26,
                          fg_color=color,
                          corner_radius=13,
                          cursor="hand2")
        avatar.pack(side="right" if own else "left")
        avatar.bind("<Button-1>", lambda e, s=sender: self._open_profile(s))

        name_lbl = CTkLabel(row, text=sender,
                            text_color=color,
                            font=CTkFont(weight="bold", size=12),
                            cursor="hand2")
        name_lbl.pack(side="right" if own else "left", padx=(0 if own else 5, 5 if own else 0))
        name_lbl.bind("<Button-1>", lambda e, s=sender: self._toggle_user(s))

    def _add_reply_quote(self, bubble: CTkFrame, reply_sender: str, reply_text: str):
        color = username_color(reply_sender)
        q = CTkFrame(bubble, fg_color=("gray80", "gray25"), corner_radius=6)
        q.pack(anchor="w", fill="x", padx=8, pady=(4, 0))

        bar = CTkFrame(q, width=3, fg_color=color, corner_radius=2)
        bar.pack(side="left", fill="y", padx=(4, 0), pady=4)
        bar.pack_propagate(False)

        inner = CTkFrame(q, fg_color="transparent")
        inner.pack(side="left", fill="x", expand=True, padx=6, pady=4)

        CTkLabel(inner, text=reply_sender,
                 text_color=color,
                 font=CTkFont(size=10, weight="bold"),
                 anchor="w").pack(anchor="w")

        short = (reply_text[:60] + "…") if len(reply_text) > 60 else reply_text
        CTkLabel(inner, text=short,
                 font=CTkFont(size=10),
                 text_color=("gray40", "gray65"),
                 anchor="w", wraplength=220).pack(anchor="w")

    def add_message(self, sender: str, reply_info: str, text: str, own: bool = False):
        self._inc_msg_count(sender)
        bubble = self._make_bubble(sender, own)
        self._add_header(bubble, sender, own)

        if reply_info:
            parts = reply_info.split("|||", 1)
            if len(parts) == 2:
                self._add_reply_quote(bubble, parts[0], parts[1])

        CTkLabel(bubble, text=text, wraplength=300,
                 justify="left", anchor="w").pack(
                 anchor="w", padx=8, pady=(3, 2))

        reply_btn = CTkLabel(bubble, text="↩ відповісти",
                             font=CTkFont(size=10),
                             text_color=("gray50", "gray55"),
                             cursor="hand2")
        reply_btn.pack(anchor="w", padx=8, pady=(0, 5))
        reply_btn.bind("<Button-1>",
                       lambda e, s=sender, t=text: self.set_reply(s, t))

        self._scroll_bottom()

    def add_image_message(self, sender: str, reply_info: str,
                          img_bytes: bytes, own: bool = False):
        self._inc_msg_count(sender)
        bubble = self._make_bubble(sender, own)
        self._add_header(bubble, sender, own)

        if reply_info:
            parts = reply_info.split("|||", 1)
            if len(parts) == 2:
                self._add_reply_quote(bubble, parts[0], parts[1])

        try:
            pil_img = Image.open(io.BytesIO(img_bytes))
            MAX_W, MAX_H = 260, 200
            frames = []
            try:
                while True:
                    frames.append(pil_img.copy().convert("RGBA"))
                    pil_img.seek(pil_img.tell() + 1)
            except EOFError:
                pass

            if len(frames) > 1:
                resized = []
                for fr in frames:
                    fr.thumbnail((MAX_W, MAX_H), Image.LANCZOS)
                    resized.append(ImageTk.PhotoImage(fr))
                img_lbl = CTkLabel(bubble, text="")
                img_lbl.pack(padx=8, pady=(3, 2))
                def _anim(idx=0, lbl=img_lbl, imgs=resized):
                    lbl.configure(image=imgs[idx])
                    lbl.image = imgs[idx]
                    self.after(80, _anim, (idx + 1) % len(imgs), lbl, imgs)
                _anim()
            else:
                pil_img.thumbnail((MAX_W, MAX_H), Image.LANCZOS)
                ctk_img = CTkImage(light_image=pil_img, dark_image=pil_img,
                                   size=pil_img.size)
                CTkLabel(bubble, image=ctk_img, text="").pack(padx=8, pady=(3, 2))
        except Exception as ex:
            CTkLabel(bubble, text=f"[Помилка: {ex}]").pack(padx=8, pady=4)

        reply_btn = CTkLabel(bubble, text="↩ відповісти",
                             font=CTkFont(size=10),
                             text_color=("gray50", "gray55"),
                             cursor="hand2")
        reply_btn.pack(anchor="w", padx=8, pady=(0, 5))
        reply_btn.bind("<Button-1>",
                       lambda e, s=sender: self.set_reply(s, "[фото]"))

        self._scroll_bottom()

    def set_reply(self, sender: str, text: str):
        self._reply_to = {"sender": sender, "text": text}
        short = (text[:50] + "…") if len(text) > 50 else text
        self.reply_label.configure(
            text=f"↩  {sender}: {short}",
            text_color=username_color(sender))
        self.reply_bar.grid()
        self.message_input.focus()

    def cancel_reply(self):
        self._reply_to = None
        self.reply_bar.grid_remove()

    def _scroll_bottom(self):
        self.after(60, lambda: self.chat_text._parent_canvas.yview_moveto(1.0))

    def send_message(self):
        msg = self.message_input.get().strip()
        if not msg:
            return
        if not self._check_spam():
            return
        reply_info = ""
        if self._reply_to:
            reply_info = f"{self._reply_to['sender']}|||{self._reply_to['text']}"
            self.cancel_reply()
        self.add_message(self.username, reply_info, msg, own=True)
        try:
            self.sock.sendall(
                f"TEXT@{self.username}@{reply_info}@{msg}\n".encode())
        except Exception:
            pass
        self.message_input.delete(0, END)

    def open_image(self):
        path = filedialog.askopenfilename(
            filetypes=[("Зображення", "*.png *.jpg *.jpeg *.gif *.bmp *.webp")])
        if not path:
            return
        if not self._check_spam():
            return
        reply_info = ""
        if self._reply_to:
            reply_info = f"{self._reply_to['sender']}|||{self._reply_to['text']}"
            self.cancel_reply()
        try:
            with open(path, "rb") as fh:
                raw = fh.read()
            b64 = base64.b64encode(raw).decode()
            self.sock.sendall(
                f"IMG@{self.username}@{reply_info}@{b64}\n".encode())
            self.add_image_message(self.username, reply_info, raw, own=True)
        except Exception as e:
            self.add_message("SYSTEM", "", f"Помилка відправки: {e}")

    def recv_message(self):
        buf = ""
        while True:
            try:
                chunk = self.sock.recv(65536)
                if not chunk:
                    break
                buf += chunk.decode(errors="ignore")
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    self.after(0, self.handle_line, line)
            except Exception:
                break

    def handle_line(self, line: str):
        parts = line.split("@", 3)
        if len(parts) != 4:
            return
        kind, sender, reply_info, payload = parts
        if kind == "TEXT":
            self.add_message(sender, reply_info, payload)
        elif kind == "IMG":
            try:
                self.add_image_message(sender, reply_info, base64.b64decode(payload))
            except Exception as e:
                self.add_message(sender, reply_info, f"[Зображення — помилка: {e}]")

    def change_theme(self, value: str):
        set_appearance_mode("dark" if value == "Темна" else "light")


if __name__ == "__main__":
    LogiTalk().mainloop()