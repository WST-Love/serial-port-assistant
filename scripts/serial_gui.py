#!/usr/bin/env python3
"""
串口助手 v15.0 — 精修版
═══════════════════════
字体系统 + 统一尺寸 + 圆角间距 + 商业质感
"""

import sys, os, csv, json, re, time, threading, struct, socket

# ═══ Windows: 隐藏控制台窗口 ═══
if sys.platform == "win32":
    try:
        import ctypes
        ctypes.windll.kernel32.FreeConsole()
    except:
        pass
from datetime import datetime
from collections import deque

try: import customtkinter as ctk
except ImportError: print("pip install customtkinter"); sys.exit(1)
try: import serial, serial.tools.list_ports
except ImportError: print("pip install pyserial"); sys.exit(1)

BAUDRATES=["300","1200","2400","4800","9600","14400","19200","38400","57600","115200","230400","460800","921600"]
P_SERIAL={"N":serial.PARITY_NONE,"E":serial.PARITY_EVEN,"O":serial.PARITY_ODD,"M":serial.PARITY_MARK,"S":serial.PARITY_SPACE}
P_MAP={"None":"N","Even":"E","Odd":"O","Mark":"M","Space":"S"}
LINE_ENDS={"\\r\\n":"\r\n","\\n":"\n","\\r":"\r","无":""}
LOG_MAX=15000

# ═══ 字体系统 (在 App.__init__ 中初始化) ═══
F = {}  # 字体注册表，App.__init__ 中填充

# ═══ 颜色 ═══
class C:
    # ═══ Light (主主题) — 工业灰白 ═══
    TERM_BG="#ffffff"; ROOT_BG="#F5F7FA"; SIDE_BG="#F5F7FA"
    CARD_BG="#ffffff"; INPUT_BG="#ffffff"; BORDER="#E5E7EB"; BORDER_LIGHT="#E5E7EB"
    TXT="#1F2328"; SUB="#4E5969"; WEAK="#6B7280"
    BLUE="#409eff"; GREEN="#00A870"; RED="#F53F3F"; ORANGE="#e6a23c"
    HOVER="#ecf5ff"
    TAG_RX="#0969da"; TAG_TX="#1a7f37"; TAG_SYS="#656d76"; TAG_ERR="#cf222e"
    DISABLED_BG="#F5F7FA"; DISABLED_TXT="#4E5969"

    @classmethod
    def set_light(cls):
        cls.TERM_BG="#ffffff"; cls.ROOT_BG="#F5F7FA"; cls.SIDE_BG="#F5F7FA"
        cls.CARD_BG="#ffffff"; cls.INPUT_BG="#ffffff"; cls.BORDER="#E5E7EB"; cls.BORDER_LIGHT="#E5E7EB"
        cls.TXT="#1F2328"; cls.SUB="#4E5969"; cls.WEAK="#6B7280"; cls.HOVER="#ecf5ff"
        cls.DISABLED_BG="#F5F7FA"; cls.DISABLED_TXT="#4E5969"

    @classmethod
    def set_dark(cls):
        # VSCode 风格 — 统一深灰, 无纯黑/无纸片卡片
        cls.TERM_BG="#1e1e1e"; cls.ROOT_BG="#252526"; cls.SIDE_BG="#252526"
        cls.CARD_BG="#2d2d30"; cls.INPUT_BG="#3c3c3c"; cls.BORDER="#3e3e42"; cls.BORDER_LIGHT="#333337"
        cls.TXT="#cccccc"; cls.SUB="#9d9d9d"; cls.WEAK="#6e6e6e"; cls.HOVER="#3e3e42"
        cls.DISABLED_BG="#2d2d30"; cls.DISABLED_TXT="#5a5a5a"

def fhex(d): return " ".join(f"{b:02X}" for b in d)
def fascii(d): return "".join(chr(b) if 32<=b<127 else "." for b in d)
def ts_short(): return datetime.now().strftime("%H:%M:%S")
def file_ts(): return datetime.now().strftime("%Y%m%d_%H%M%S")
def parse_hex(s):
    """安全解析 HEX 字符串，自动补前导零处理奇数位"""
    cleaned = s.replace(" ","").replace("\n","").replace("\t","").replace("\r","")
    if not cleaned:
        raise ValueError("HEX 数据为空")
    # 只允许 0-9 A-F a-f
    if not all(c in "0123456789ABCDEFabcdef" for c in cleaned):
        raise ValueError(f"HEX 含非法字符，仅支持 0-9 A-F a-f: {cleaned}")
    # 奇数位自动补前导零
    if len(cleaned) % 2 != 0:
        cleaned = "0" + cleaned
    return bytes.fromhex(cleaned)
def crc16(d):
    c=0xFFFF
    for b in d: c^=b; [c:=(c>>1)^0xA001 if c&1 else c>>1 for _ in range(8)]
    return struct.pack("<H",c)
def fmt_size(n):
    if n is None: return "0"
    if n>=1_000_000: return f"{n/1_000_000:.1f}M"
    if n>=1000: return f"{n/1000:.1f}K"
    return str(n)

# ═══ 控件工厂 ═══
def mk_opt(parent, variable, values, width=100, **kw):
    """统一 OptionMenu: 34px, 深文字, 白底"""
    return ctk.CTkOptionMenu(parent, variable=variable, values=values,
        width=width, height=34, corner_radius=6,
        font=F['data'], text_color=C.TXT,
        fg_color=C.INPUT_BG, button_color=C.INPUT_BG,
        button_hover_color=C.HOVER,
        dropdown_fg_color=C.CARD_BG, dropdown_text_color=C.TXT,
        dropdown_font=F['data'], **kw)

def mk_entry(parent, width=100, height=34, placeholder_text="", **kw):
    """统一 Entry: 深文字, 清晰边框"""
    return ctk.CTkEntry(parent, width=width, height=height, corner_radius=6,
        font=F['data'], text_color=C.TXT,
        fg_color=C.INPUT_BG, border_width=1,
        border_color=C.BORDER, placeholder_text=placeholder_text,
        placeholder_text_color=C.WEAK, **kw)

# ═══ 分隔条 ═══
class SplitterBar(ctk.CTkFrame):
    def __init__(self, parent, left_panel, min_left=200, max_left=400, default_left=220, **kw):
        super().__init__(parent, width=5, height=0, fg_color=C.BORDER, corner_radius=0, **kw)
        try: self.configure(cursor="sb_h_double_arrow")
        except: pass
        self._left=left_panel; self._min=min_left; self._max=max_left; self._default=default_left
        self._dragging=False; self._start_x=0; self._start_w=0
        self.bind("<Button-1>",self._press)
        self.bind("<B1-Motion>",self._drag)
        self.bind("<ButtonRelease-1>",self._release)
        self.bind("<Enter>",lambda e:self.configure(fg_color=C.BLUE))
        self.bind("<Leave>",lambda e:self.configure(fg_color=C.BORDER if not self._dragging else C.BLUE))
    def _press(self,e): self._dragging=True; self._start_x=e.x_root; self._start_w=self._left.winfo_width(); self.configure(fg_color=C.BLUE)
    def _drag(self,e):
        if not self._dragging: return
        self._left.configure(width=max(self._min,min(self._max,self._start_w+(e.x_root-self._start_x))))
    def _release(self,e): self._dragging=False; self.configure(fg_color=C.BORDER)

# ═══ App ═══
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("Light"); ctk.set_default_color_theme("blue")
        C.set_light()

        # 初始化字体
        F.update({
            'title': ctk.CTkFont(family="Microsoft YaHei UI", size=14, weight="bold"),
            'label': ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            'data':  ctk.CTkFont(family="Microsoft YaHei UI", size=13),
            'small': ctk.CTkFont(family="Microsoft YaHei UI", size=11),
            'tiny':  ctk.CTkFont(family="Microsoft YaHei UI", size=10),
            'log':   ctk.CTkFont(family="Consolas", size=14),
            'btn':   ctk.CTkFont(family="Microsoft YaHei UI", size=13, weight="bold"),
            'btn_s': ctk.CTkFont(family="Microsoft YaHei UI", size=11, weight="bold"),
        })

        self.title("串口助手"); self.geometry("1050x700"); self.minsize(880,500)
        self.configure(fg_color=C.ROOT_BG)

        self.ser=None; self.running=False; self.paused=False
        self.reader_thread=self.timer_thread=None
        self.tx_total=self.rx_total=self.err_total=0
        self.csv_file=self.csv_writer=None; self.csv_enabled=False
        self.cmd_history=[]; self.cmd_idx=-1; self.cmd_buf=""
        self.timer_running=False; self.timer_interval=1000; self.timer_count=0
        self.auto_reconnect=False; self._last_port=""
        self.hotplug_running=False; self.hotplug_thread=None
        self.filter_re=None; self._port_map={}
        self._last_rx_time=None; self._conn_time=None
        self._rx_window=deque(maxlen=10)
        self._tags_on={"RX":True,"TX":True,"SYS":True,"ERR":True,"WARN":True}
        self._advanced_expanded=False; self._theme_is_dark=False

        self.quick_cmds=[
            ("AT","AT\r\n",False),("AT+V","AT+VERSION\r\n",False),
            ("读寄存器","01 03 00 00 00 01",True),("写寄存器","01 06 00 01 00 FF",True),
            ("心跳","PING\r\n",False),
        ]
        self.presets=self._load()

        self._ui(); self._refresh(); self._start_hotplug()
        self.protocol("WM_DELETE_WINDOW",self._close)

        # ── 本地遥控端口 (CLI 驱动 GUI 同步显示) ──
        self._ctrl_port = 19877
        self._ctrl_sock = None
        self._ctrl_running = True
        threading.Thread(target=self._ctrl_server, daemon=True).start()

    def _load(self):
        try:
            p=os.path.join(os.path.dirname(__file__),"..","presets.json")
            return json.load(open(p,encoding="utf-8")) if os.path.exists(p) else []
        except: return []
    def _save_p(self):
        try: json.dump(self.presets,open(os.path.join(os.path.dirname(__file__),"..","presets.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=2)
        except: pass

    # ═══ 布局 ═══
    def _ui(self):
        self.grid_columnconfigure(0,weight=0,minsize=200)
        self.grid_columnconfigure(1,weight=0,minsize=5)
        self.grid_columnconfigure(2,weight=1)
        self.grid_rowconfigure(0,weight=1)
        self.grid_rowconfigure(1,weight=0,minsize=28)
        self._left_panel()
        self._right_panel()
        self._status_bar()

    # ═══ 左侧面板 220px ═══
    def _left_panel(self):
        pnl=ctk.CTkFrame(self,fg_color=C.SIDE_BG,corner_radius=0)
        pnl.grid(row=0,column=0,sticky="ns",padx=(2,0),pady=(2,0))
        pnl.grid_propagate(False); pnl.configure(width=220)
        self._left_frame=pnl
        inner=ctk.CTkFrame(pnl,fg_color="transparent")
        inner.pack(fill="both",expand=True,padx=8,pady=6)
        self._port_section(inner)
        self._conn_section(inner)
        self._status_section(inner)
        self._advanced_section(inner)

    def _card(self, parent):
        c=ctk.CTkFrame(parent,fg_color=C.CARD_BG,corner_radius=6,
                       border_width=1,border_color=C.BORDER_LIGHT)
        c.pack(fill="x",pady=(0,6)); return c
    def _card_hdr(self, card, text):
        ctk.CTkLabel(card,text=text,font=F['title'],
                     text_color=C.TXT,anchor="w").pack(fill="x",padx=10,pady=(8,2))
        ctk.CTkFrame(card,height=1,fg_color=C.BORDER_LIGHT).pack(fill="x",padx=10)
    def _card_body(self, card):
        b=ctk.CTkFrame(card,fg_color="transparent")
        b.pack(fill="x",padx=10,pady=(6,8)); return b

    # ── 串口 ──
    def _port_section(self, parent):
        card=self._card(parent); self._card_hdr(card,"串口")
        b=self._card_body(card)
        row=ctk.CTkFrame(b,fg_color="transparent"); row.pack(fill="x")
        self.port_var=ctk.StringVar()
        self.port_cb=mk_opt(row,self.port_var,["(无)"],width=140)
        self.port_cb.pack(side="left",fill="x",expand=True)
        ctk.CTkButton(row,text="⟳",command=self._refresh,width=34,height=34,
                       fg_color="transparent",text_color=C.SUB,
                       font=ctk.CTkFont(size=14),corner_radius=6).pack(side="left",padx=(3,0))

    # ── 通信参数 ──
    def _conn_section(self, parent):
        card=self._card(parent); self._card_hdr(card,"通信参数")
        b=self._card_body(card)
        b.grid_columnconfigure(1,weight=1)

        ctk.CTkLabel(b,text="波特率",font=F['label'],text_color=C.SUB,anchor="w"
                     ).grid(row=0,column=0,sticky="w",pady=(0,4))
        self.baud_var=ctk.StringVar(value="115200")
        mk_opt(b,self.baud_var,BAUDRATES,width=90).grid(row=0,column=1,sticky="e",pady=(0,4))

        sub=ctk.CTkFrame(b,fg_color="transparent")
        sub.grid(row=1,column=0,columnspan=2,sticky="ew",pady=(2,0))
        sub.grid_columnconfigure(0,weight=1); sub.grid_columnconfigure(1,weight=1); sub.grid_columnconfigure(2,weight=1)

        ctk.CTkLabel(sub,text="数据位",font=F['label'],text_color=C.SUB).grid(row=0,column=0)
        self.bits_var=ctk.StringVar(value="8")
        mk_opt(sub,self.bits_var,["5","6","7","8"],width=70).grid(row=1,column=0,sticky="w",pady=(2,0))

        ctk.CTkLabel(sub,text="停止位",font=F['label'],text_color=C.SUB).grid(row=0,column=1)
        self.stop_var=ctk.StringVar(value="1")
        mk_opt(sub,self.stop_var,["1","1.5","2"],width=70).grid(row=1,column=1,sticky="w",pady=(2,0))

        ctk.CTkLabel(sub,text="校验位",font=F['label'],text_color=C.SUB).grid(row=0,column=2)
        self.parity_var=ctk.StringVar(value="None")
        self.parity_cb=mk_opt(sub,self.parity_var,["None","Even","Odd","Mark","Space"],width=70)
        self.parity_cb.grid(row=1,column=2,sticky="w",pady=(2,0))
        self.parity_cb.configure(command=lambda _:self._update_frame())

        self.frame_lbl=ctk.CTkLabel(b,text="",font=F['small'],text_color=C.BLUE)
        self.frame_lbl.grid(row=2,column=0,columnspan=2,sticky="w",pady=(6,0))
        self._update_frame()

    def _update_frame(self):
        p=P_MAP.get(self.parity_var.get(),"N")
        self.frame_lbl.configure(text=f"帧: {self.bits_var.get()}{p}{self.stop_var.get().replace('.0','')}")

    # ── 连接状态 ──
    def _status_section(self, parent):
        card=self._card(parent); self._card_hdr(card,"连接状态")
        b=self._card_body(card)

        sr=ctk.CTkFrame(b,fg_color="transparent"); sr.pack(fill="x")
        self.status_dot=ctk.CTkLabel(sr,text="●",font=ctk.CTkFont(size=18),text_color=C.SUB)
        self.status_dot.pack(side="left")
        self.status_text=ctk.CTkLabel(sr,text="未连接",font=F['label'],text_color=C.SUB)
        self.status_text.pack(side="left",padx=(4,0))

        self.conn_rx_lbl=ctk.CTkLabel(b,text="RX: 0 Byte",font=F['small'],text_color=C.SUB)
        self.conn_rx_lbl.pack(anchor="w",pady=(6,0))
        self.conn_tx_lbl=ctk.CTkLabel(b,text="TX: 0 Byte",font=F['small'],text_color=C.SUB)
        self.conn_tx_lbl.pack(anchor="w")

        self.connect_btn=ctk.CTkButton(b,text="打开串口",command=self._toggle,
                                        height=38,fg_color=C.BLUE,hover_color="#3588d6",
                                        font=F['btn'],corner_radius=6)
        self.connect_btn.pack(fill="x",pady=(8,0))

    def _update_conn_stats(self):
        self.conn_rx_lbl.configure(text=f"RX: {fmt_size(self.rx_total)} Byte")
        self.conn_tx_lbl.configure(text=f"TX: {fmt_size(self.tx_total)} Byte")

    # ── 高级设置 ──
    def _advanced_section(self, parent):
        card=self._card(parent); self._card_hdr(card,"高级设置")
        self._adv_toggle_btn=ctk.CTkButton(card,text="▶ 展开",command=self._toggle_advanced,
                                            height=28,fg_color="transparent",text_color=C.SUB,
                                            font=F['label'],anchor="w",corner_radius=4)
        self._adv_toggle_btn.pack(fill="x",padx=10,pady=(0,8))

        self._adv_frame=ctk.CTkFrame(card,fg_color="transparent")
        opts=ctk.CTkFrame(self._adv_frame,fg_color="transparent")
        opts.pack(fill="x",padx=10,pady=(0,6))
        opts.grid_columnconfigure(0,weight=1); opts.grid_columnconfigure(1,weight=1)
        CB={"font":F['label'],"checkbox_width":18,"checkbox_height":18}

        self.dtr_var=ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(opts,text="DTR",variable=self.dtr_var,command=self._set_dtr,**CB
                        ).grid(row=0,column=0,sticky="w",padx=2,pady=4)
        self.rts_var=ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(opts,text="RTS",variable=self.rts_var,command=self._set_rts,**CB
                        ).grid(row=0,column=1,sticky="w",padx=2,pady=4)
        self.recon_var=ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(opts,text="自动重连",variable=self.recon_var,command=self._toggle_reconnect,**CB
                        ).grid(row=1,column=0,sticky="w",padx=2,pady=4)
        self.auto_clear_var=ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(opts,text="发送清空",variable=self.auto_clear_var,**CB
                        ).grid(row=1,column=1,sticky="w",padx=2,pady=4)

        # 主题选择
        tr=ctk.CTkFrame(self._adv_frame,fg_color="transparent")
        tr.pack(fill="x",padx=10,pady=(4,8))
        ctk.CTkLabel(tr,text="主题",font=F['label'],text_color=C.SUB).pack(side="left",padx=(0,8))
        self.theme_var=ctk.StringVar(value="浅色")
        ctk.CTkOptionMenu(tr,variable=self.theme_var,values=["浅色","深色"],
                           width=80,height=34,font=F['data'],corner_radius=6,
                           text_color=C.TXT,
                           fg_color=C.INPUT_BG,button_color=C.INPUT_BG,
                           command=self._on_theme_change).pack(side="left")

    def _toggle_advanced(self):
        self._advanced_expanded=not self._advanced_expanded
        if self._advanced_expanded:
            self._adv_frame.pack(fill="x",after=self._adv_toggle_btn)
            self._adv_toggle_btn.configure(text="▼ 收起")
        else:
            self._adv_frame.pack_forget(); self._adv_toggle_btn.configure(text="▶ 展开")

    def _on_theme_change(self, choice):
        if choice=="深色" and not self._theme_is_dark:
            self._theme_is_dark=True
            ctk.set_appearance_mode("Dark"); C.set_dark(); self._refresh_colors()
        elif choice=="浅色" and self._theme_is_dark:
            self._theme_is_dark=False
            ctk.set_appearance_mode("Light"); C.set_light(); self._refresh_colors()

    # ═══ 右侧面板 ═══
    def _right_panel(self):
        rp=ctk.CTkFrame(self,fg_color="transparent")
        rp.grid(row=0,column=2,sticky="nsew",padx=(0,2),pady=(2,0))
        rp.grid_rowconfigure(0,weight=0); rp.grid_rowconfigure(1,weight=1); rp.grid_rowconfigure(2,weight=0)
        rp.grid_columnconfigure(0,weight=1)
        self._right_frame=rp
        self._log_toolbar()
        self._receive_area()
        self._send_area()
        SplitterBar(self,self._left_frame,min_left=200,max_left=400,default_left=220
                    ).grid(row=0,column=1,sticky="ns",pady=(2,0))

    # ── 日志工具栏 ──
    def _log_toolbar(self):
        bar=ctk.CTkFrame(self._right_frame,fg_color=C.CARD_BG,height=38,corner_radius=6,
                          border_width=1,border_color=C.BORDER_LIGHT)
        bar.grid(row=0,column=0,sticky="ew",padx=4,pady=(2,2)); bar.grid_propagate(False)

        # 左: 标签按钮
        left=ctk.CTkFrame(bar,fg_color="transparent"); left.pack(side="left",padx=(8,0))
        self.tag_btns={}
        for tag,clr in [("RX",C.TAG_RX),("TX",C.TAG_TX),("SYS",C.TAG_SYS),("ERR",C.TAG_ERR),("WARN",C.ORANGE)]:
            b=ctk.CTkButton(left,text=tag,width=42,height=28,fg_color=clr,hover_color=clr,
                             font=F['btn_s'],corner_radius=4,
                             command=lambda t=tag:self._toggle_tag(t))
            b.pack(side="left",padx=1,pady=5); self.tag_btns[tag]=b

        # 中: 暂停 + 滚动
        mid=ctk.CTkFrame(bar,fg_color="transparent"); mid.pack(side="left",padx=(10,0))
        self.pause_var=ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(mid,text="暂停",variable=self.pause_var,command=self._toggle_pause,
                         font=F['tiny'],checkbox_width=16,checkbox_height=16
                         ).pack(side="left",padx=3,pady=5)
        self.auto_scroll_var=ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(mid,text="滚动",variable=self.auto_scroll_var,
                         font=F['tiny'],checkbox_width=16,checkbox_height=16
                         ).pack(side="left",padx=3,pady=5)

        # 右: 过滤 + CSV + 导出 + 清空
        right=ctk.CTkFrame(bar,fg_color="transparent"); right.pack(side="right",padx=(0,8))
        ctk.CTkButton(right,text="清空",command=self._clear,width=38,height=28,
                       fg_color="transparent",border_width=1,border_color=C.BORDER,
                       text_color=C.SUB,font=F['tiny'],corner_radius=4
                       ).pack(side="right",padx=1,pady=5)
        ctk.CTkButton(right,text="导出",command=self._export_log,width=38,height=28,
                       fg_color="transparent",border_width=1,border_color=C.BORDER,
                       text_color=C.SUB,font=F['tiny'],corner_radius=4
                       ).pack(side="right",padx=1,pady=5)
        self.csv_var=ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(right,text="CSV",variable=self.csv_var,command=self._toggle_csv,
                         font=F['tiny'],checkbox_width=16,checkbox_height=16
                         ).pack(side="right",padx=3,pady=5)
        self.filter_entry=mk_entry(right,width=80,height=28,placeholder_text="过滤正则...")
        self.filter_entry.configure(font=F['tiny']); self.filter_entry.pack(side="right",padx=3,pady=5)
        self.filter_entry.bind("<Return>",lambda e:self._apply_filter())

    def _toggle_tag(self,tag):
        self._tags_on[tag]=not self._tags_on.get(tag,True)
        clrs={"TX":C.TAG_TX,"RX":C.TAG_RX,"SYS":C.TAG_SYS,"ERR":C.TAG_ERR,"WARN":C.ORANGE}
        for t,c in clrs.items():
            self.log.tag_config(t,foreground=c if self._tags_on.get(t,True) else C.TERM_BG)
        self.log.tag_config("time",foreground=C.WEAK)
        for t,b in self.tag_btns.items():
            bc={"RX":C.TAG_RX,"TX":C.TAG_TX,"SYS":C.TAG_SYS,"ERR":C.TAG_ERR,"WARN":C.ORANGE}[t]
            b.configure(fg_color=bc if self._tags_on.get(t,True) else C.SIDE_BG)

    # ── 接收区 ──
    def _receive_area(self):
        self.log=ctk.CTkTextbox(self._right_frame,font=F['log'],
                                 wrap="none",fg_color=C.TERM_BG,border_width=1,
                                 border_color=C.BORDER_LIGHT,corner_radius=6)
        self.log.grid(row=1,column=0,sticky="nsew",padx=4,pady=2)
        self.log.configure(state="disabled")
        self.log.bind("<Button-3>",self._log_menu)
        for tag,clr in [("TX",C.TAG_TX),("RX",C.TAG_RX),("SYS",C.TAG_SYS),("ERR",C.TAG_ERR),("WARN",C.ORANGE)]:
            self.log.tag_config(tag,foreground=clr)
        self.log.tag_config("time",foreground=C.WEAK)

    # ── 发送区 ──
    def _send_area(self):
        pnl=ctk.CTkFrame(self._right_frame,fg_color=C.CARD_BG,corner_radius=6,
                          border_width=1,border_color=C.BORDER_LIGHT)
        pnl.grid(row=2,column=0,sticky="ew",padx=4,pady=(4,2)); pnl.grid_columnconfigure(0,weight=1)
        self._send_panel=pnl

        # 快捷命令 — 胶囊标签风格
        self.cmd_scroll=ctk.CTkScrollableFrame(pnl,orientation="horizontal",height=36,fg_color="transparent")
        self.cmd_scroll.grid(row=0,column=0,sticky="ew",padx=8,pady=(8,2))
        self._rebuild_cmds()

        # 输入 + 发送
        srow=ctk.CTkFrame(pnl,fg_color="transparent")
        srow.grid(row=1,column=0,sticky="ew",padx=8,pady=(4,6)); srow.grid_columnconfigure(0,weight=1)

        self.send_entry=mk_entry(srow,width=300,height=38,
                                  placeholder_text="输入数据 Enter 发送  \\n \\r \\t 转义  ↑↓ 历史")
        self.send_entry.grid(row=0,column=0,sticky="ew",padx=(0,6))
        self.send_entry.bind("<Return>",self._send)
        self.send_entry.bind("<Up>",self._history_up)
        self.send_entry.bind("<Down>",self._history_down)
        self.send_entry.focus_set()

        self.send_btn=ctk.CTkButton(srow,text="发送",command=self._send,width=120,height=38,
                                     fg_color=C.BLUE,hover_color="#3588d6",
                                     font=F['btn'],corner_radius=6)
        self.send_btn.grid(row=0,column=1,padx=(0,2))
        ctk.CTkButton(srow,text="📁",command=self._load_file,width=36,height=38,
                       fg_color="transparent",text_color=C.SUB,
                       font=ctk.CTkFont(size=14),corner_radius=6).grid(row=0,column=2)

        # 选项行
        orow=ctk.CTkFrame(pnl,fg_color="transparent")
        orow.grid(row=2,column=0,sticky="ew",padx=8,pady=(0,8))
        opts=ctk.CTkFrame(orow,fg_color="transparent"); opts.pack(side="left")

        self.le_var=ctk.StringVar(value="\\r\\n")
        ctk.CTkOptionMenu(opts,variable=self.le_var,values=list(LINE_ENDS.keys()),
                           width=64,height=28,font=F['tiny'],corner_radius=5,
                           fg_color=C.INPUT_BG,button_color=C.INPUT_BG,
                           button_hover_color=C.HOVER).pack(side="left")
        self.enc_var=ctk.StringVar(value="UTF-8")
        ctk.CTkOptionMenu(opts,variable=self.enc_var,values=["UTF-8","GB2312","ASCII","Latin-1"],
                           width=64,height=28,font=F['tiny'],corner_radius=5,
                           fg_color=C.INPUT_BG,button_color=C.INPUT_BG,
                           button_hover_color=C.HOVER).pack(side="left",padx=3)

        self.hex_var=ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(opts,text="HEX",variable=self.hex_var,
                         font=F['label'],checkbox_width=18,checkbox_height=18).pack(side="left",padx=6)
        self.crc_var=ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(opts,text="CRC",variable=self.crc_var,
                         font=F['label'],checkbox_width=18,checkbox_height=18).pack(side="left",padx=6)

        self.timer_var=ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(opts,text="定时",variable=self.timer_var,command=self._toggle_timer,
                         font=F['label'],checkbox_width=18,checkbox_height=18).pack(side="left",padx=6)
        self.timer_entry=ctk.CTkEntry(opts,width=46,height=28,font=F['tiny'],corner_radius=5,
                                       fg_color=C.INPUT_BG,border_width=1,border_color=C.BORDER)
        self.timer_entry.insert(0,"1000"); self.timer_entry.pack(side="left",padx=3)
        ctk.CTkLabel(opts,text="ms",font=F['tiny'],text_color=C.SUB).pack(side="left")
        self.timer_count_lbl=ctk.CTkLabel(opts,text="",font=F['tiny'],text_color=C.GREEN)
        self.timer_count_lbl.pack(side="left",padx=4)

        self.bind_all("<Control-s>",lambda e:self._export_log())
        self.bind_all("<Control-l>",lambda e:self._clear())
        self.bind_all("<Escape>",lambda e:self._clear_input())

    def _rebuild_cmds(self):
        for w in self.cmd_scroll.winfo_children(): w.destroy()
        all_cmds=list(self.quick_cmds)+[(nm,dt,hx) for nm,dt,hx in self.presets]
        for i,(nm,dt,hx) in enumerate(all_cmds):
            prefix="🔢" if hx else ""
            clr=C.GREEN if hx else C.SUB
            btn=ctk.CTkButton(self.cmd_scroll,text=f"{prefix}{nm[:10]}",
                           command=lambda d=dt,h=hx:self._quick(d,h),
                           width=72,height=30,
                           fg_color="transparent",border_width=1,border_color=C.BORDER,
                           text_color=clr,font=F['small'],corner_radius=15)
            btn.pack(side="left",padx=2)
            # 预设项支持右键编辑/删除 (内置命令不可删除)
            idx=i-len(self.quick_cmds)
            if idx>=0:
                btn.bind("<Button-3>",lambda e,i=idx:self._preset_menu(e,i))
        # + 也是胶囊
        ctk.CTkButton(self.cmd_scroll,text="+ 预设",command=self._add_preset,
                       width=64,height=30,
                       fg_color="transparent",border_width=1,border_color=C.BLUE,
                       text_color=C.BLUE,font=F['small'],corner_radius=15).pack(side="left",padx=3)

    def _preset_menu(self,event,idx):
        """预设右键菜单: 编辑/删除"""
        m=ctk.CTkToplevel(self); m.title(""); m.geometry("130x85")
        m.overrideredirect(True); m.transient(self); m.geometry(f"+{event.x_root}+{event.y_root}")
        s={"fg_color":"transparent","text_color":C.TXT,"font":F['label'],
           "anchor":"w","corner_radius":0,"hover_color":C.HOVER}
        ctk.CTkButton(m,text="✏ 编辑",command=lambda:self._edit_preset(idx,m),**s).pack(fill="x")
        ctk.CTkButton(m,text="🗑 删除",command=lambda:self._del_preset(idx,m),
                       fg_color="transparent",text_color=C.RED,hover_color="#5c2020",**s).pack(fill="x")
        m.bind("<FocusOut>",lambda e:m.destroy()); m.focus_set()
        self.after(5000,lambda:m.destroy())

    def _edit_preset(self,idx,menu=None):
        if menu: menu.destroy()
        n,d,h=self.presets[idx]
        dlg=ctk.CTkToplevel(self); dlg.title("编辑快捷命令"); dlg.geometry("360x220"); dlg.transient(self); dlg.grab_set()
        dlg.configure(fg_color=C.CARD_BG)
        ctk.CTkLabel(dlg,text="名称",font=F['label']).pack(anchor="w",padx=16,pady=(12,0))
        ne=mk_entry(dlg,width=330,height=34); ne.insert(0,n); ne.pack(padx=16,pady=3)
        ctk.CTkLabel(dlg,text="数据",font=F['label']).pack(anchor="w",padx=16,pady=(8,0))
        de=mk_entry(dlg,width=330,height=34); de.insert(0,d); de.pack(padx=16,pady=3)
        hv=ctk.BooleanVar(value=h); ctk.CTkCheckBox(dlg,text="HEX",variable=hv,font=F['label']).pack(anchor="w",padx=16,pady=8)
        def save():
            nn,nd=ne.get().strip(),de.get().strip()
            if nn and nd: self.presets[idx]=(nn,nd,hv.get()); self._save_p(); self._rebuild_cmds(); dlg.destroy()
        ctk.CTkButton(dlg,text="保存",command=save,width=100,height=34,
                       fg_color=C.BLUE,font=F['btn'],corner_radius=6).pack(pady=6)

    def _del_preset(self,idx,menu=None):
        if menu: menu.destroy()
        del self.presets[idx]; self._save_p(); self._rebuild_cmds()

    def _quick(self,data,is_hex):
        if not (self.ser and self.ser.is_open): return
        self._do_send(data,is_hex)

    # ── 状态栏 ──
    def _status_bar(self):
        bar=ctk.CTkFrame(self,fg_color=C.CARD_BG,height=28,corner_radius=0,
                          border_width=1,border_color=C.BORDER_LIGHT)
        bar.grid(row=1,column=0,columnspan=3,sticky="ew",padx=0,pady=0)
        bar.grid_propagate(False)
        self.status_bar_text=ctk.CTkLabel(bar,text="",font=F['small'],text_color=C.SUB)
        self.status_bar_text.pack(side="left",padx=10)
        self._update_status_bar()

    def _update_status_bar(self):
        if self.ser and self.ser.is_open:
            p=self._port_map.get(self.port_var.get(),self.port_var.get())
            rate=self._rate(); dur=""
            if self._conn_time:
                s=int((datetime.now()-self._conn_time).total_seconds())
                dur=f"  ⏱{s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}"
            self.status_bar_text.configure(
                text=f"● {p[:22]} @{self.baud_var.get()}bps  │  ↓{fmt_size(self.rx_total)}  ↑{fmt_size(self.tx_total)}  │  {rate}  │  ERR:{self.err_total}{dur}")
        else:
            self.status_bar_text.configure(text="● 未连接  │  ↓0  ↑0  │  ERR:0")
        self._update_conn_stats()

    def _rate(self):
        now=datetime.now(); self._rx_window.append((now,self.rx_total))
        if len(self._rx_window)<2: return "0 B/s"
        t0,n0=self._rx_window[0]; dt=(now-t0).total_seconds()
        if dt <= 0.1: return "..."
        try:
            bps = int((self.rx_total - n0) / dt)
            return str(fmt_size(bps)) + "B/s"
        except:
            return "0 B/s"

    # ═══ 串口 ═══
    def _refresh(self):
        ports_data=list(serial.tools.list_ports.comports())
        display=[f"{p.device}  {p.description[:20]}" if p.description else p.device for p in ports_data]
        self._port_map={d:p.device for d,p in zip(display,ports_data)}
        self.port_cb.configure(values=display or ["(无)"])
        if display and (not self.port_var.get() or self.port_var.get()=="(无)"):
            self.port_var.set(display[0])

    def _toggle(self):
        (self._disconnect if self.ser and self.ser.is_open else self._connect)()

    def _connect(self):
        p=self.port_var.get()
        if not p or p=="(无)":
            self._log("ERR", "未选择串口，请先刷新端口列表", "")
            return False
        p=self._port_map.get(p,p)

        try:
            self.ser=serial.Serial(port=p,baudrate=int(self.baud_var.get()),
                bytesize=int(self.bits_var.get()),stopbits=float(self.stop_var.get()),
                parity=P_SERIAL[P_MAP[self.parity_var.get()]],timeout=0.1)
            self.ser.dtr=self.dtr_var.get(); self.ser.rts=self.rts_var.get()
            self.running=True; self._last_port=p; self._conn_time=datetime.now()
            self._rx_window.clear(); self._update_frame()
            self.reader_thread=threading.Thread(target=self._reader_loop,daemon=True); self.reader_thread.start()
            self.connect_btn.configure(text="关闭串口",fg_color=C.RED,hover_color="#d05050")
            self.status_dot.configure(text_color=C.GREEN)
            self.status_text.configure(text="已连接",text_color=C.GREEN)
            self._log("SYS",f"已连接 {p} @ {self.baud_var.get()}bps","")
            self._update_status_bar()
            return True
        except Exception as e:
            self._log("ERR",f"连接失败: {e}",""); self.err_total+=1; self._update_status_bar()
            return False

    def _disconnect(self):
        self.running=False; self._stop_timer()
        if self.reader_thread: self.reader_thread.join(timeout=1)
        if self.ser:
            try: self.ser.close()
            except: pass
            self.ser=None
        self._close_csv(); self._conn_time=None
        self.connect_btn.configure(text="打开串口",fg_color=C.BLUE,hover_color="#3588d6")
        self.status_dot.configure(text_color=C.SUB); self.status_text.configure(text="未连接",text_color=C.SUB)
        self.conn_rx_lbl.configure(text="RX: 0 Byte"); self.conn_tx_lbl.configure(text="TX: 0 Byte")
        self._log("SYS","已断开",""); self._update_status_bar()

    def _reader_loop(self):
        while self.running:
            try:
                if self.ser and self.ser.is_open:
                    if self.ser.in_waiting and not self.paused:
                        d=self.ser.read(self.ser.in_waiting); self._last_rx_time=datetime.now()
                        h,a=fhex(d),fascii(d)
                        # RX 显示: HEX模式→仅十六进制, 文本模式→仅ASCII
                        rx_hex = h if self.hex_var.get() else a
                        rx_asc = ""
                        if self.filter_re:
                            if self.filter_re.search(h) or self.filter_re.search(a):
                                self.rx_total+=len(d); self.after(0,self._log,"RX",rx_hex,rx_asc); self._csv_write("RX",h,a)
                        else:
                            self.rx_total+=len(d); self.after(0,self._log,"RX",rx_hex,rx_asc); self._csv_write("RX",h,a)
                        self.after(0,self._update_status_bar)
                else: break
            except (serial.SerialException,OSError):
                self.after(0,self._log,"ERR","连接中断",""); self.after(0,self._handle_dc); break
            except: break
            time.sleep(0.03)

    def _set_dtr(self):
        if self.ser and self.ser.is_open: self.ser.dtr=self.dtr_var.get()
    def _set_rts(self):
        if self.ser and self.ser.is_open: self.ser.rts=self.rts_var.get()

    # ═══ 发送 ═══
    def _do_send(self,text,is_hex):
        try:
            if is_hex: raw=parse_hex(text)
            else:
                text=text.replace("\\n","\n").replace("\\r","\r").replace("\\t","\t")
                le=LINE_ENDS.get(self.le_var.get(), "")
                if le and not text.endswith(le): text+=le
                enc=self.enc_var.get()
                raw=text.encode("gb2312" if enc=="GB2312" else "ascii" if enc=="ASCII" else "latin-1" if enc=="Latin-1" else "utf-8",errors="replace")
            if self.crc_var.get(): raw+=crc16(raw)
            self.ser.write(raw); self.ser.flush()
            self.tx_total+=len(raw)
            # TX 显示: HEX模式→仅十六进制, 文本模式→原文字
            if is_hex:
                self._log("TX", fhex(raw), "")
            else:
                self._log("TX", text[:60], "")
            self._csv_write("TX", fhex(raw), fascii(raw))
            self._update_status_bar()
        except Exception as e:
            self._log("ERR",f"发送失败: {e}",""); self.err_total+=1; self._update_status_bar()

    def _send(self,event=None):
        if not (self.ser and self.ser.is_open): return
        t=self.send_entry.get().strip()
        if not t: return
        self._do_send(t,self.hex_var.get())
        if not self.cmd_history or self.cmd_history[-1]!=t:
            self.cmd_history.append(t)
            if len(self.cmd_history)>200: self.cmd_history.pop(0)
        self.cmd_idx=-1
        if self.auto_clear_var.get(): self.send_entry.delete(0,"end")

    def _history_up(self,event=None):
        if not self.cmd_history: return "break"
        if self.cmd_idx==-1: self.cmd_buf=self.send_entry.get(); self.cmd_idx=len(self.cmd_history)-1
        elif self.cmd_idx>0: self.cmd_idx-=1
        self.send_entry.delete(0,"end"); self.send_entry.insert(0,self.cmd_history[self.cmd_idx]); return "break"
    def _history_down(self,event=None):
        if self.cmd_idx==-1: return "break"
        if self.cmd_idx<len(self.cmd_history)-1:
            self.cmd_idx+=1; self.send_entry.delete(0,"end"); self.send_entry.insert(0,self.cmd_history[self.cmd_idx])
        else: self.cmd_idx=-1; self.send_entry.delete(0,"end"); self.send_entry.insert(0,self.cmd_buf)
        return "break"

    def _toggle_timer(self):
        if self.timer_var.get():
            try: self.timer_interval=max(100,int(self.timer_entry.get()))
            except: self.timer_interval=1000
            self.timer_running=True; self.timer_count=0
            self.timer_thread=threading.Thread(target=self._timer_loop,daemon=True); self.timer_thread.start()
        else: self._stop_timer()
    def _stop_timer(self):
        self.timer_running=False
        if self.timer_thread: self.timer_thread.join(timeout=0.5); self.timer_thread=None
        self.timer_var.set(False); self.timer_count_lbl.configure(text="")
    def _timer_loop(self):
        while self.timer_running and self.ser and self.ser.is_open:
            t=self.send_entry.get().strip()
            if t:
                self.after(0,self._do_send,t,self.hex_var.get()); self.timer_count+=1
                self.after(0,lambda:self.timer_count_lbl.configure(text=f"已发:{self.timer_count}"))
            time.sleep(self.timer_interval/1000.0)
        self.after(0,lambda:self.timer_count_lbl.configure(text=""))

    # ═══ 日志 ═══
    def _log(self,tag,hex_str,ascii_str):
        self.log.configure(state="normal")
        self.log.insert("end",f"{ts_short()} ","time")
        self.log.insert("end","[","")
        self.log.insert("end",f"{tag:<4}",tag)
        # 智能格式: 两者都有→并排, 只有一个→单列
        if hex_str and ascii_str:
            self.log.insert("end",f"] {hex_str}  |  {ascii_str}\n","")
        elif hex_str:
            self.log.insert("end",f"] {hex_str}\n","")
        else:
            self.log.insert("end",f"] {ascii_str}\n","")
        n=int(self.log.index("end-1c").split(".")[0])
        if n>LOG_MAX: self.log.delete("1.0",f"{n-LOG_MAX}.0")
        if self.auto_scroll_var.get(): self.log.see("end")
        self.log.configure(state="disabled")
        # 推送到实时监听客户端
        self._push_monitor(tag, hex_str)
    def _clear(self):
        self.log.configure(state="normal"); self.log.delete("1.0","end"); self.log.configure(state="disabled")
    def _toggle_pause(self): self.paused=self.pause_var.get()

    # ═══ CSV ═══
    def _toggle_csv(self): (self._start_csv if self.csv_var.get() else self._close_csv)()
    def _start_csv(self):
        if not (self.ser and self.ser.is_open): self.csv_var.set(False); return
        p=ctk.filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV","*.csv")],initialfile=f"serial_{file_ts()}.csv")
        if p:
            try:
                self.csv_file=open(p,"w",newline="",encoding="utf-8-sig"); self.csv_writer=csv.writer(self.csv_file)
                self.csv_writer.writerow(["时间","方向","HEX","ASCII","端口","波特率"]); self.csv_enabled=True
            except: self.csv_var.set(False)
        else: self.csv_var.set(False)
    def _csv_write(self,d,h,a):
        if self.csv_enabled and self.csv_writer:
            try: self.csv_writer.writerow([ts_short(),d,h,a,self.port_var.get(),self.baud_var.get()]); self.csv_file.flush()
            except: pass
    def _close_csv(self):
        self.csv_enabled=False
        if self.csv_file:
            try: self.csv_file.close()
            except: pass
        self.csv_file=self.csv_writer=None; self.csv_var.set(False)

    def _export_log(self):
        p=ctk.filedialog.asksaveasfilename(defaultextension=".txt",filetypes=[("文本","*.txt"),("CSV","*.csv")],initialfile=f"serial_log_{file_ts()}.txt")
        if p:
            try:
                with open(p,"w",encoding="utf-8") as f: f.write(self.log.get("1.0","end-1c"))
                self._log("SYS",f"已导出: {os.path.basename(p)}","")
            except Exception as e: self._log("ERR",f"导出失败: {e}","")

    # ═══ 热插拔 ═══
    def _start_hotplug(self):
        self.hotplug_running=True; self._known_ports=set()
        self.hotplug_thread=threading.Thread(target=self._hotplug_loop,daemon=True); self.hotplug_thread.start()
    def _hotplug_loop(self):
        while self.hotplug_running:
            try:
                cur={p.device for p in serial.tools.list_ports.comports()}
                if cur!=self._known_ports:
                    new=cur-self._known_ports; lost=self._known_ports-cur; self._known_ports=cur
                    if new: self.after(0,self._refresh)
                    for np in new: self.after(0,self._log,"SYS",f"设备插入: {np}","")
                    if lost and self.ser and self.ser.is_open and self.ser.port in lost:
                        self.after(0,self._log,"WARN",f"设备拔出: {self.ser.port}",""); self.after(0,self._disconnect)
            except: pass
            time.sleep(2)

    def _toggle_reconnect(self): self.auto_reconnect=self.recon_var.get()
    def _handle_dc(self):
        self.running = False
        if self.ser:
            try: self.ser.close()
            except: pass
            self.ser=None; self._conn_time=None
        self._close_csv()
        self.connect_btn.configure(text="打开串口",fg_color=C.BLUE,hover_color="#3588d6")
        self.status_dot.configure(text_color=C.ORANGE); self.status_text.configure(text="已断开",text_color=C.ORANGE)
        self.conn_rx_lbl.configure(text="RX: 0 Byte"); self.conn_tx_lbl.configure(text="TX: 0 Byte")
        self._update_status_bar()
        if self.auto_reconnect and self._last_port:
            self._log("SYS",f"重连中 {self._last_port}...",""); self.after(500,self._try_reconnect)
    def _try_reconnect(self):
        if self.ser and self.ser.is_open: return
        if self._last_port not in {p.device for p in serial.tools.list_ports.comports()}:
            self.after(1000,self._try_reconnect); return
        self.port_var.set(self._last_port); self._connect()

    def _apply_filter(self):
        pat=self.filter_entry.get().strip()
        try:
            self.filter_re=re.compile(pat,re.IGNORECASE) if pat else None
            self.filter_entry.configure(text_color=C.GREEN if pat else C.TXT)
        except re.error:
            self.filter_re=None; self.filter_entry.configure(text_color=C.RED)

    def _add_preset(self):
        dlg=ctk.CTkToplevel(self); dlg.title("添加快捷命令"); dlg.geometry("360x220"); dlg.transient(self); dlg.grab_set()
        dlg.configure(fg_color=C.CARD_BG)
        ctk.CTkLabel(dlg,text="名称",font=F['label']).pack(anchor="w",padx=16,pady=(12,0))
        ne=mk_entry(dlg,width=330,height=34); ne.pack(padx=16,pady=3)
        ctk.CTkLabel(dlg,text="数据 (\\n \\r 转义)",font=F['label']).pack(anchor="w",padx=16,pady=(8,0))
        de=mk_entry(dlg,width=330,height=34); de.pack(padx=16,pady=3)
        hv=ctk.BooleanVar(); ctk.CTkCheckBox(dlg,text="HEX",variable=hv,font=F['label']).pack(anchor="w",padx=16,pady=8)
        def save():
            n,d=ne.get().strip(),de.get().strip()
            if n and d: self.presets.append((n,d,hv.get())); self._save_p(); self._rebuild_cmds(); dlg.destroy()
        ctk.CTkButton(dlg,text="保存",command=save,width=100,height=34,
                       fg_color=C.BLUE,font=F['btn'],corner_radius=6).pack(pady=6)

    def _load_file(self):
        p=ctk.filedialog.askopenfilename(filetypes=[("文本","*.txt"),("所有","*.*")])
        if p:
            try: self.send_entry.delete(0,"end"); self.send_entry.insert(0,open(p,encoding="utf-8").read().strip())
            except Exception as e: self._log("SYS",str(e),"")

    # ── 右键菜单 ──
    def _log_menu(self,event):
        m=ctk.CTkToplevel(self); m.title(""); m.geometry("155x150")
        m.overrideredirect(True); m.transient(self); m.geometry(f"+{event.x_root}+{event.y_root}")
        s={"fg_color":"transparent","text_color":C.TXT,"font":F['label'],
           "anchor":"w","corner_radius":0,"hover_color":C.HOVER}
        ctk.CTkButton(m,text="📋 复制选中",command=self._copy_sel,**s).pack(fill="x")
        ctk.CTkButton(m,text="📄 复制全部",command=self._copy_all,**s).pack(fill="x")
        ctk.CTkButton(m,text="📎 全选",command=self._select_all,**s).pack(fill="x")
        ctk.CTkButton(m,text="🗑 清空日志",command=lambda:(self._clear(),m.destroy()),**s).pack(fill="x")
        ctk.CTkButton(m,text="📤 导出TXT",command=lambda:(self._export_log(),m.destroy()),**s).pack(fill="x")
        m.bind("<FocusOut>",lambda e:m.destroy()); m.focus_set(); self.after(5000,lambda:m.destroy())
    def _copy_sel(self):
        try:
            s=self.log.get("sel.first","sel.last")
            if s: self.clipboard_clear(); self.clipboard_append(s)
        except: pass
    def _copy_all(self): self.clipboard_clear(); self.clipboard_append(self.log.get("1.0","end-1c"))
    def _select_all(self):
        self.log.configure(state="normal"); self.log.tag_add("sel","1.0","end-1c"); self.log.configure(state="disabled")
    def _clear_input(self,event=None): self.send_entry.delete(0,"end"); self.cmd_idx=-1

    # ═══ 主题 ═══
    def _toggle_theme(self):
        self._theme_is_dark=not self._theme_is_dark
        if self._theme_is_dark:
            ctk.set_appearance_mode("Dark"); C.set_dark(); self.theme_var.set("深色")
        else:
            ctk.set_appearance_mode("Light"); C.set_light(); self.theme_var.set("浅色")
        self._refresh_colors()

    def _refresh_colors(self):
        self.configure(fg_color=C.ROOT_BG)
        self._left_frame.configure(fg_color=C.SIDE_BG)
        self._send_panel.configure(fg_color=C.CARD_BG)
        self.log.configure(fg_color=C.TERM_BG)
        for w in [getattr(self,a,None) for a in ['port_cb','parity_cb','filter_entry','send_entry','timer_entry']]:
            if w:
                try: w.configure(fg_color=C.INPUT_BG, border_color=C.BORDER)
                except: pass
        try: self._send_panel.configure(border_color=C.BORDER_LIGHT)
        except: pass
        for child in self.winfo_children():
            if isinstance(child,SplitterBar): child.configure(fg_color=C.BORDER)
        for t,b in self.tag_btns.items():
            bc={"RX":C.TAG_RX,"TX":C.TAG_TX,"SYS":C.TAG_SYS,"ERR":C.TAG_ERR,"WARN":C.ORANGE}[t]
            b.configure(fg_color=bc if self._tags_on.get(t,True) else C.SIDE_BG)
        for t,c in [("TX",C.TAG_TX),("RX",C.TAG_RX),("SYS",C.TAG_SYS),("ERR",C.TAG_ERR),("WARN",C.ORANGE)]:
            self.log.tag_config(t,foreground=c if self._tags_on.get(t,True) else C.TERM_BG)
        self.log.tag_config("time",foreground=C.WEAK)
        self._update_status_bar()

    # ═══ 本地遥控端口 (CLI → GUI 同步) ═══
    def _ctrl_server(self):
        """监听本地端口, 接收 CLI 遥控指令"""
        self._monitor_clients = []  # 实时监听客户端列表
        try:
            ss = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            ss.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            ss.bind(("127.0.0.1", self._ctrl_port))
            ss.settimeout(2)
            ss.listen(5)
        except Exception as e:
            return

        while self._ctrl_running:
            try:
                c,_ = ss.accept()
                c.settimeout(5)
                buf = b""
                try:
                    while b"\n" not in buf:
                        d = c.recv(4096)
                        if not d: break
                        buf += d
                    line = buf.split(b"\n")[0].decode("utf-8", errors="replace")
                    cmd = json.loads(line)
                    self.after(0, self._ctrl_exec, cmd, c)
                except:
                    try: c.close()
                    except: pass
            except socket.timeout:
                continue
            except:
                break
        try: ss.close()
        except: pass

    def _ctrl_exec(self, cmd, client):
        """主线程: 执行遥控指令并返回结果"""
        action = cmd.get("cmd", "")
        rid = cmd.get("id", "")
        try:
            if action == "ping":
                self._ctrl_reply(client, rid, "ok", {"pong": True})

            elif action == "open":
                p = cmd.get("port", "COM6")
                b = cmd.get("baud", 115200)
                # 选择端口
                for dp in self._port_map:
                    if p in dp:
                        self.port_var.set(dp)
                        break
                self.baud_var.set(str(b))
                ok = self._connect()
                self._ctrl_reply(client, rid, "ok" if ok else "error", {
                    "port": p, "baud": b,
                    "connected": ok,
                    "error": None if ok else "连接失败，请检查串口是否被占用"
                })

            elif action == "close":
                self._disconnect()
                self._ctrl_reply(client, rid, "ok", {})

            elif action == "send":
                data = cmd.get("data", "")
                is_hex = cmd.get("hex", False)
                do_crc = cmd.get("crc", False)
                # 解析要发送的原始字节
                if is_hex:
                    raw = parse_hex(data)
                else:
                    enc = cmd.get("encoding", "utf-8")
                    text = data.replace("\\n","\n").replace("\\r","\r").replace("\\t","\t")
                    raw = text.encode(enc, errors="replace")
                if do_crc:
                    raw += crc16(raw)
                # 同步 GUI HEX 复选框
                self.hex_var.set(is_hex)
                # 写入串口
                self.ser.write(raw); self.ser.flush()
                self.tx_total += len(raw)
                # GUI 日志
                if is_hex:
                    self._log("TX", fhex(raw), "")
                else:
                    self._log("TX", data[:60], "")
                self._csv_write("TX", fhex(raw), fascii(raw))
                self._update_status_bar()
                self._ctrl_reply(client, rid, "ok", {
                    "bytes_sent": len(raw),
                    "data_hex": fhex(raw),
                    "data_ascii": fascii(raw),
                })

            elif action == "list":
                ports_data = list(serial.tools.list_ports.comports())
                result = []
                for p in ports_data:
                    result.append({
                        "device": p.device,
                        "name": p.name or "",
                        "description": p.description or "",
                        "hwid": p.hwid or "",
                        "manufacturer": p.manufacturer or "",
                        "pid": f"0x{p.pid:04X}" if p.pid else None,
                        "vid": f"0x{p.vid:04X}" if p.vid else None,
                        "serial_number": p.serial_number or "",
                        "location": p.location or "",
                    })
                self._ctrl_reply(client, rid, "ok", {"ports": result, "count": len(result)})

            elif action == "info":
                port_name = cmd.get("port", "")
                ports_data = list(serial.tools.list_ports.comports())
                info = None
                for p in ports_data:
                    if p.device.upper() == port_name.upper():
                        info = {
                            "device": p.device, "description": p.description or "",
                            "hwid": p.hwid or "", "manufacturer": p.manufacturer or "",
                            "pid": f"0x{p.pid:04X}" if p.pid else None,
                            "vid": f"0x{p.vid:04X}" if p.vid else None,
                            "serial_number": p.serial_number or "",
                        }
                        break
                if info is None:
                    self._ctrl_reply(client, rid, "error", {"msg": f"未找到串口 {port_name}"})
                else:
                    # 测试连通性
                    try:
                        s = serial.Serial(port_name, timeout=0.5)
                        info["can_open"] = True; info["is_open"] = s.is_open
                        s.close()
                    except Exception as e:
                        info["can_open"] = False; info["open_error"] = str(e)
                    self._ctrl_reply(client, rid, "ok", info)

            elif action == "status":
                connected = bool(self.ser and self.ser.is_open)
                self._ctrl_reply(client, rid, "ok", {
                    "connected": connected,
                    "port": self.ser.port if connected else None,
                    "baud": int(self.baud_var.get()) if connected else None,
                    "tx_total": self.tx_total,
                    "rx_total": self.rx_total,
                    "err_total": self.err_total,
                })

            elif action == "readlog":
                n = cmd.get("lines", 20)
                log_text = self.log.get("1.0", "end-1c")
                lines = [l.strip() for l in log_text.split("\n") if l.strip()]
                self._ctrl_reply(client, rid, "ok", {"log": lines[-n:]})

            elif action == "monitor":
                # 实时监听: 保持连接, 推送后续所有 TX/RX 事件
                self._ctrl_reply(client, rid, "ok", {"msg": "monitor started"})
                self._monitor_clients.append(client)
                return  # 不关闭连接

            else:
                self._ctrl_reply(client, rid, "error", {"msg": f"未知命令: {action}"})

        except Exception as e:
            self._ctrl_reply(client, rid, "error", {"msg": str(e)})
        try: client.close()
        except: pass

    def _ctrl_reply(self, client, rid, status, data):
        try:
            msg = json.dumps({"id": rid, "status": status, **data}, ensure_ascii=False)
            client.sendall((msg + "\n").encode("utf-8"))
        except:
            pass

    def _push_monitor(self, tag, hex_str):
        """推送日志到所有监听客户端 (非阻塞)"""
        if not getattr(self, '_monitor_clients', None):
            return
        msg = json.dumps({"type": "event", "tag": tag.strip(), "hex": hex_str, "ts": ts_short()}, ensure_ascii=False)
        msg_bytes = (msg + "\n").encode("utf-8")
        dead = []
        for c in self._monitor_clients:
            try:
                c.sendall(msg_bytes)
            except:
                dead.append(c)
        for c in dead:
            try:
                self._monitor_clients.remove(c)
            except:
                pass

    def _close(self):
        self._ctrl_running = False
        self._stop_timer(); self.hotplug_running=False
        if self.hotplug_thread: self.hotplug_thread.join(timeout=0.5)
        self.destroy()
    def run(self): self.mainloop()

def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("port", nargs="?", default=None, help="串口 (如 COM6)")
    ap.add_argument("baud", nargs="?", type=int, default=115200, help="波特率")
    args = ap.parse_args()

    app = App()
    if args.port:
        # 命令行指定端口/波特率 → 自动选择并连接
        def _auto_connect():
            app.port_var.set(
                next((dp for dp in app._port_map if args.port in dp), args.port))
            app.baud_var.set(str(args.baud))
            app.after(200, app._connect)
        app.after(600, _auto_connect)
    app.run()

if __name__=="__main__": main()
