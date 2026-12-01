"""
YT Downloader (uso pessoal) - versão visual
Requisitos:
    python -m pip install -U yt-dlp customtkinter pillow
    ffmpeg instalado e no PATH
Uso:
    python baixador_youtube_v2.py
"""
import io
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
from tkinter import filedialog, messagebox

try:
    import customtkinter as ctk
    from PIL import Image, ImageOps
    import yt_dlp
except ImportError as e:
    print("Faltando:", e)
    print("Rode: python -m pip install -U yt-dlp customtkinter pillow")
    sys.exit(1)

# ---------- Cores ----------
BG = "#0e0e10"
CARD = "#18181b"
FIELD = "#232328"
FIELD_H = "#2e2e35"
ACCENT = "#ff2e3d"
ACCENT_H = "#d42330"
MUTED = "#8b8b95"
OK = "#3ddc84"
FONT = "Segoe UI"

FMT_VIDEO = ["MP4", "MKV", "WEBM"]
FMT_AUDIO = ["MP3", "WAV", "M4A", "FLAC", "OPUS"]
QUAL_VIDEO_PADRAO = ["Melhor disponível", "2160p", "1440p", "1080p", "720p", "480p", "360p", "240p", "144p"]
QUAL_AUDIO = ["320 kbps", "256 kbps", "192 kbps", "128 kbps", "96 kbps"]

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")


def fmt_duracao(seg):
    if not seg:
        return ""
    seg = int(seg)
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("YT Downloader")
        self.geometry("780x900")
        self.minsize(700, 820)
        self.configure(fg_color=BG)

        self.pasta = ctk.StringVar(value=os.path.join(os.path.expanduser("~"), "Downloads"))
        self.url = ctk.StringVar()
        self.formato = ctk.StringVar(value="MP4")
        self.qualidade = ctk.StringVar(value=QUAL_VIDEO_PADRAO[0])
        self.playlist = ctk.BooleanVar(value=False)
        self.qual_video = list(QUAL_VIDEO_PADRAO)
        self.tipo = "Vídeo"
        self.baixando = False
        self.thumb_ref = None
        self._montar()

    # ---------- Interface ----------
    def _card(self):
        return ctk.CTkFrame(self, fg_color=CARD, corner_radius=16)

    def _montar(self):
        # Cabeçalho
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=24, pady=(22, 4))
        ctk.CTkLabel(head, text="YT", font=(FONT, 32, "bold"), text_color=ACCENT).pack(side="left")
        ctk.CTkLabel(head, text=" Downloader", font=(FONT, 32, "bold")).pack(side="left")
        ctk.CTkLabel(self, text="Vídeo e áudio do YouTube em poucos cliques",
                     font=(FONT, 13), text_color=MUTED).pack(anchor="w", padx=26, pady=(0, 10))

        # Card do link
        c1 = self._card()
        c1.pack(fill="x", padx=24, pady=8)
        row = ctk.CTkFrame(c1, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=16)
        self.entry = ctk.CTkEntry(row, textvariable=self.url, height=44, corner_radius=10, border_width=0,
                                  fg_color=FIELD, font=(FONT, 14),
                                  placeholder_text="Cole o link do YouTube aqui...")
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda e: self._buscar())
        ctk.CTkButton(row, text="Colar", width=70, height=44, corner_radius=10, fg_color=FIELD,
                      hover_color=FIELD_H, font=(FONT, 13, "bold"), command=self._colar).pack(side="left", padx=(8, 0))
        ctk.CTkButton(row, text="Buscar", width=80, height=44, corner_radius=10, fg_color=ACCENT,
                      hover_color=ACCENT_H, font=(FONT, 13, "bold"), command=self._buscar).pack(side="left", padx=(8, 0))

        # Pré-visualização (aparece depois de buscar)
        self.preview = ctk.CTkFrame(c1, fg_color="transparent")
        self.lbl_thumb = ctk.CTkLabel(self.preview, text="", width=176, height=99, fg_color=FIELD, corner_radius=10)
        self.lbl_thumb.pack(side="left")
        info = ctk.CTkFrame(self.preview, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True, padx=14)
        self.lbl_titulo = ctk.CTkLabel(info, text="", font=(FONT, 15, "bold"), wraplength=420,
                                       justify="left", anchor="w")
        self.lbl_titulo.pack(anchor="w", pady=(4, 2))
        self.lbl_canal = ctk.CTkLabel(info, text="", font=(FONT, 12), text_color=MUTED, anchor="w")
        self.lbl_canal.pack(anchor="w")
        self.lbl_dur = ctk.CTkLabel(info, text="", font=(FONT, 12), text_color=MUTED, anchor="w")
        self.lbl_dur.pack(anchor="w")

        # Card de opções
        c2 = self._card()
        c2.pack(fill="x", padx=24, pady=8)
        c2.grid_columnconfigure(1, weight=1)

        def rotulo(txt, r):
            ctk.CTkLabel(c2, text=txt, text_color=MUTED, font=(FONT, 11, "bold")).grid(
                row=r, column=0, sticky="w", padx=(20, 14), pady=(14 if r == 0 else 8, 8))

        seg_cfg = dict(fg_color=FIELD, selected_color=ACCENT, selected_hover_color=ACCENT_H,
                       unselected_color=FIELD, unselected_hover_color=FIELD_H, font=(FONT, 13, "bold"), height=36)

        rotulo("TIPO", 0)
        self.seg_tipo = ctk.CTkSegmentedButton(c2, values=["Vídeo", "Áudio"], command=self._set_tipo, **seg_cfg)
        self.seg_tipo.set("Vídeo")
        self.seg_tipo.grid(row=0, column=1, sticky="w", padx=(0, 20), pady=(14, 8))

        rotulo("FORMATO", 1)
        self.seg_fmt = ctk.CTkSegmentedButton(c2, values=FMT_VIDEO, command=self._set_formato, **seg_cfg)
        self.seg_fmt.set("MP4")
        self.seg_fmt.grid(row=1, column=1, sticky="w", padx=(0, 20), pady=8)

        rotulo("QUALIDADE", 2)
        self.opt_qual = ctk.CTkOptionMenu(c2, variable=self.qualidade, values=self.qual_video, width=200, height=36,
                                          fg_color=FIELD, button_color=FIELD_H, button_hover_color=ACCENT,
                                          dropdown_fg_color=FIELD, dropdown_hover_color=ACCENT,
                                          font=(FONT, 13), dropdown_font=(FONT, 13))
        self.opt_qual.grid(row=2, column=1, sticky="w", padx=(0, 20), pady=8)

        rotulo("SALVAR EM", 3)
        prow = ctk.CTkFrame(c2, fg_color="transparent")
        prow.grid(row=3, column=1, sticky="ew", padx=(0, 20), pady=8)
        ctk.CTkEntry(prow, textvariable=self.pasta, height=36, border_width=0, fg_color=FIELD,
                     font=(FONT, 12)).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(prow, text="Escolher", width=80, height=36, fg_color=FIELD, hover_color=FIELD_H,
                      font=(FONT, 12, "bold"), command=self._escolher_pasta).pack(side="left", padx=(8, 0))

        ctk.CTkSwitch(c2, text="Baixar playlist inteira (se o link for de playlist)", variable=self.playlist,
                      progress_color=ACCENT, font=(FONT, 12), text_color=MUTED).grid(
            row=4, column=0, columnspan=2, sticky="w", padx=20, pady=(8, 18))

        # Botões de ação
        acao = ctk.CTkFrame(self, fg_color="transparent")
        acao.pack(fill="x", padx=24, pady=(8, 4))
        self.btn = ctk.CTkButton(acao, text="BAIXAR", height=54, corner_radius=12, fg_color=ACCENT,
                                 hover_color=ACCENT_H, font=(FONT, 17, "bold"), command=self._iniciar)
        self.btn.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(acao, text="Abrir pasta", width=120, height=54, corner_radius=12, fg_color=CARD,
                      hover_color=FIELD_H, font=(FONT, 13, "bold"), command=self._abrir_pasta).pack(side="left", padx=(8, 0))

        self.barra = ctk.CTkProgressBar(self, height=10, corner_radius=5, fg_color=CARD, progress_color=ACCENT)
        self.barra.set(0)
        self.barra.pack(fill="x", padx=24, pady=(12, 4))
        self.lbl_status = ctk.CTkLabel(self, text="Pronto.", font=(FONT, 12), text_color=MUTED, anchor="w")
        self.lbl_status.pack(fill="x", padx=26)

        self.log = ctk.CTkTextbox(self, fg_color=CARD, corner_radius=12, height=120, text_color=MUTED,
                                  font=("Consolas", 12))
        self.log.pack(fill="both", expand=True, padx=24, pady=(8, 4))
        self.log.configure(state="disabled")

        ctk.CTkButton(self, text="Atualizar yt-dlp", width=120, height=26, fg_color="transparent",
                      hover_color=CARD, text_color=MUTED, font=(FONT, 11), command=self._atualizar).pack(
            anchor="e", padx=20, pady=(0, 10))

    # ---------- Helpers de UI ----------
    def _escrever(self, txt):
        self.log.configure(state="normal")
        self.log.insert("end", txt + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _status(self, txt, cor=MUTED):
        self.lbl_status.configure(text=txt, text_color=cor)

    def _colar(self):
        try:
            self.url.set(self.clipboard_get().strip())
            self._buscar()
        except Exception:
            pass

    def _escolher_pasta(self):
        p = filedialog.askdirectory(initialdir=self.pasta.get())
        if p:
            self.pasta.set(p)

    def _abrir_pasta(self):
        try:
            os.startfile(self.pasta.get())
        except Exception:
            pass

    def _set_tipo(self, tipo):
        self.tipo = tipo
        if tipo == "Vídeo":
            self.seg_fmt.configure(values=FMT_VIDEO)
            self.seg_fmt.set("MP4")
            self._set_formato("MP4")
        else:
            self.seg_fmt.configure(values=FMT_AUDIO)
            self.seg_fmt.set("MP3")
            self._set_formato("MP3")

    def _set_formato(self, f):
        self.formato.set(f)
        if self.tipo == "Áudio" and f in ("WAV", "FLAC"):
            self.opt_qual.configure(values=["Sem perda"], state="disabled")
            self.qualidade.set("Sem perda")
        elif self.tipo == "Áudio":
            self.opt_qual.configure(values=QUAL_AUDIO, state="normal")
            self.qualidade.set(QUAL_AUDIO[0])
        else:
            self.opt_qual.configure(values=self.qual_video, state="normal")
            self.qualidade.set(self.qual_video[0])

    # ---------- Buscar informações ----------
    def _buscar(self):
        url = self.url.get().strip()
        if not url:
            return
        self._status("Buscando informações do vídeo...")
        threading.Thread(target=self._buscar_thread, args=(url,), daemon=True).start()

    def _buscar_thread(self, url):
        try:
            with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noplaylist": True}) as ydl:
                info = ydl.extract_info(url, download=False)
            img = None
            thumb = info.get("thumbnail")
            if thumb:
                try:
                    req = urllib.request.Request(thumb, headers={"User-Agent": "Mozilla/5.0"})
                    data = urllib.request.urlopen(req, timeout=10).read()
                    img = ImageOps.fit(Image.open(io.BytesIO(data)).convert("RGB"), (176, 99))
                except Exception:
                    img = None
            alturas = sorted({f["height"] for f in info.get("formats", [])
                              if f.get("height") and f.get("vcodec") not in (None, "none")}, reverse=True)
            self.after(0, lambda: self._mostrar_info(info, img, alturas))
        except Exception as e:
            msg = str(e)
            self.after(0, lambda: (self._status("Não consegui ler esse link.", ACCENT),
                                   self._escrever("Erro: " + msg)))

    def _mostrar_info(self, info, img, alturas):
        self.lbl_titulo.configure(text=info.get("title", ""))
        self.lbl_canal.configure(text=info.get("uploader") or info.get("channel") or "")
        self.lbl_dur.configure(text=fmt_duracao(info.get("duration")))
        if img is not None:
            self.thumb_ref = ctk.CTkImage(light_image=img, dark_image=img, size=(176, 99))
            self.lbl_thumb.configure(image=self.thumb_ref)
        self.preview.pack(fill="x", padx=16, pady=(0, 16))
        if alturas:
            self.qual_video = ["Melhor disponível"] + [f"{h}p" for h in alturas]
            if self.tipo == "Vídeo":
                self.opt_qual.configure(values=self.qual_video)
                self.qualidade.set(self.qual_video[0])
        self._status("Pronto para baixar.")

    # ---------- Download ----------
    def _atualizar(self):
        def tarefa():
            self.after(0, lambda: self._status("Atualizando yt-dlp..."))
            r = subprocess.run([sys.executable, "-m", "pip", "install", "-U", "yt-dlp"],
                               capture_output=True, text=True)
            msg = "yt-dlp atualizado. Feche e abra o programa." if r.returncode == 0 \
                else "Falha ao atualizar:\n" + r.stderr[-400:]
            self.after(0, lambda: (self._status("Pronto."), messagebox.showinfo("Atualização", msg)))
        threading.Thread(target=tarefa, daemon=True).start()

    def _iniciar(self):
        if self.baixando:
            return
        url = self.url.get().strip()
        if not url:
            messagebox.showwarning("Atenção", "Cole o link do vídeo primeiro.")
            return
        if not shutil.which("ffmpeg"):
            messagebox.showerror("ffmpeg não encontrado",
                                 "Instale o ffmpeg (winget install ffmpeg), feche e abra o terminal e o programa.")
            return
        os.makedirs(self.pasta.get(), exist_ok=True)
        self.baixando = True
        self.btn.configure(state="disabled", text="BAIXANDO...")
        self.barra.set(0)
        threading.Thread(target=self._baixar, args=(url,), daemon=True).start()

    def _opcoes(self):
        fmt = self.formato.get().lower()
        qual = self.qualidade.get()
        opts = {
            "outtmpl": os.path.join(self.pasta.get(), "%(title)s.%(ext)s"),
            "noplaylist": not self.playlist.get(),
            "progress_hooks": [self._progresso],
            "quiet": True,
            "no_warnings": True,
            "windowsfilenames": True,
        }
        if self.tipo == "Áudio":
            pp = {"key": "FFmpegExtractAudio", "preferredcodec": fmt}
            if fmt in ("mp3", "m4a", "opus"):
                pp["preferredquality"] = qual.split()[0]
            opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [pp]
        else:
            m = re.match(r"(\d+)p", qual)
            filtro = f"[height<={m.group(1)}]" if m else ""
            if fmt == "mp4":
                opts["format"] = (f"bv*{filtro}[ext=mp4]+ba[ext=m4a]/b{filtro}[ext=mp4]/"
                                  f"bv*{filtro}+ba/b{filtro}")
            else:
                opts["format"] = f"bv*{filtro}+ba/b{filtro}"
            opts["merge_output_format"] = fmt
        return opts

    def _baixar(self, url):
        try:
            with yt_dlp.YoutubeDL(self._opcoes()) as ydl:
                self.after(0, lambda: self._escrever(f"Iniciando: {url}"))
                ydl.download([url])
            self.after(0, lambda: (self.barra.set(1), self._status("Concluído!", OK),
                                   self._escrever("Concluído.")))
        except Exception as e:
            erro = str(e)
            self.after(0, lambda: (self._status("Erro no download.", ACCENT),
                                   self._escrever("Erro: " + erro),
                                   self._escrever("Dica: clique em 'Atualizar yt-dlp' e tente de novo.")))
        finally:
            self.baixando = False
            self.after(0, lambda: self.btn.configure(state="normal", text="BAIXAR"))

    def _progresso(self, d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                pct = d["downloaded_bytes"] / total
                vel = (d.get("_speed_str") or "").strip()
                eta = (d.get("_eta_str") or "").strip()
                self.after(0, lambda: (self.barra.set(pct),
                                       self._status(f"{pct*100:.1f}%   {vel}   restam {eta}")))
        elif d["status"] == "finished":
            self.after(0, lambda: self._status("Processando com ffmpeg..."))


if __name__ == "__main__":
    App().mainloop()
