import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from PIL import Image, ImageTk
import threading
import time
import csv
import urllib.request
import io
from scipy.signal import find_peaks

# محاولة استيراد المكتبات الاختيارية
try:
    import winsound
    WINSOUND_AVAILABLE = True
except:
    WINSOUND_AVAILABLE = False

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

class ProfessionalSpectrometer:
    def __init__(self, root):
        self.root = root
        self.root.title("⚛️ Professional Spectrum Analyzer (Live Coordinates)")
        self.root.geometry("1600x950")
        
        # --- الألوان ---
        self.bg_dark = '#0a0e27'
        self.bg_panel = '#15223b'
        self.primary = '#00d9ff'
        self.secondary = '#7b2cbf'
        self.success = '#06ffa5'
        self.warning = '#ffbe0b'
        self.danger = '#ff006e'
        self.text_light = '#e0e7ff'
        
        self.root.configure(bg=self.bg_dark)
        
        # --- المتغيرات ---
        self.camera_active = False
        self.camera_url = None
        self.live_processing = False
        self.camera_paused = False
        
        self.spectrum_image = None       
        self.original_image_pil = None   
        self.wavelengths = None
        self.intensities = None
        self.calibration_points = []
        self.peaks = None
        self.live_data_history = []
        self.max_history = 50
        
        self.rect_start_x = None
        self.rect_start_y = None
        self.rect_id = None
        self.is_selecting = False
        self.crop_coords = None      
        self.display_scale = 1.0     
        self.offset_x = 0
        self.offset_y = 0

        self.setup_ui()
        self.play_sound('startup')

    def play_sound(self, sound_type):
        if not WINSOUND_AVAILABLE: return
        def play():
            try:
                if sound_type == 'startup': winsound.Beep(800, 80)
                elif sound_type == 'capture': winsound.Beep(1500, 100)
                elif sound_type == 'process': winsound.Beep(1000, 80)
                elif sound_type == 'success': winsound.Beep(1200, 100)
            except: pass
        threading.Thread(target=play, daemon=True).start()

    # ================= UI SETUP =================
    def setup_ui(self):
        header = tk.Frame(self.root, bg=self.bg_dark, height=70)
        header.pack(fill=tk.X)
        tk.Label(header, text="⚛️ PROFESSIONAL SPECTRUM ANALYZER", font=('Segoe UI', 20, 'bold'), fg=self.primary, bg=self.bg_dark).pack(side=tk.LEFT, padx=20, pady=15)

        main = tk.Frame(self.root, bg=self.bg_dark)
        main.pack(fill=tk.BOTH, expand=True, padx=15, pady=5)
        
        left = tk.Frame(main, bg=self.bg_panel, width=360)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        left.pack_propagate(False)
        self.setup_controls(left)
        
        right = tk.Frame(main, bg=self.bg_dark)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.setup_display(right)

    def setup_controls(self, parent):
        canvas = tk.Canvas(parent, bg=self.bg_panel, highlightthickness=0)
        scroll = tk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        frame = tk.Frame(canvas, bg=self.bg_panel)
        frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=frame, anchor="nw", width=340)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        # Controls
        self.add_header(frame, "📹 LIVE CAMERA")
        tk.Label(frame, text="URL:", bg=self.bg_panel, fg="white").pack(anchor="w", padx=10)
        self.url_entry = tk.Entry(frame, bg=self.bg_dark, fg="white", insertbackground="white")
        self.url_entry.insert(0, "http://192.168.1.5:4747/video")
        self.url_entry.pack(fill=tk.X, padx=10, pady=2)
        self.btn(frame, "START CAMERA", self.toggle_camera, "success").pack(fill=tk.X, padx=10, pady=5)
        
        self.live_var = tk.BooleanVar()
        tk.Checkbutton(frame, text="Live Analysis", variable=self.live_var, bg=self.bg_panel, fg="white", selectcolor=self.bg_dark, command=lambda: setattr(self, 'live_processing', self.live_var.get())).pack(anchor="w", padx=10)

        self.add_header(frame, "📂 IMAGE SOURCE")
        self.btn(frame, "LOAD IMAGE", self.load_image, "primary").pack(fill=tk.X, padx=10, pady=2)
        self.btn(frame, "SNAPSHOT", self.take_snapshot, "secondary").pack(fill=tk.X, padx=10, pady=2)

        self.add_header(frame, "✂️ CROP & PROCESS")
        tk.Label(frame, text="Draw Box -> Click Process", bg=self.bg_panel, fg="gray").pack(anchor="w", padx=10)
        self.btn(frame, "PROCESS CROP", self.process_spectrum, "warning").pack(fill=tk.X, padx=10, pady=5)

        self.add_header(frame, "⚙️ CALIBRATION")
        self.btn(frame, "CALIBRATE", self.start_calibration, "warning").pack(fill=tk.X, padx=10, pady=2)
        self.btn(frame, "LOAD CALIB FILE", self.load_calibration, "warning").pack(fill=tk.X, padx=10, pady=2)

        self.add_header(frame, "🔬 PEAKS & EXPORT")
        tk.Label(frame, text="Sensitivity:", bg=self.bg_panel, fg="white").pack(anchor="w", padx=10)
        self.sens_var = tk.DoubleVar(value=0.2)
        tk.Scale(frame, from_=0.05, to=1.0, resolution=0.05, orient=tk.HORIZONTAL, variable=self.sens_var, bg=self.bg_panel, fg=self.primary, highlightthickness=0).pack(fill=tk.X, padx=10)
        self.btn(frame, "DETECT PEAKS", self.detect_peaks, "danger").pack(fill=tk.X, padx=10, pady=5)
        self.btn(frame, "SAVE REPORT", self.save_report, "success").pack(fill=tk.X, padx=10, pady=5)

        self.add_header(frame, "ℹ️ STATUS (CURSOR)")
        self.status_lbl = tk.Label(frame, text="Ready", fg=self.success, bg=self.bg_panel, wraplength=320, font=('Consolas', 10))
        self.status_lbl.pack(fill=tk.X, padx=10, pady=5)

    def setup_display(self, parent):
        img_frame = tk.LabelFrame(parent, text=" Spectrum Image ", bg=self.bg_dark, fg=self.primary)
        img_frame.pack(fill=tk.BOTH, expand=True, pady=(0,10))
        self.canvas_img = tk.Canvas(img_frame, bg="black", cursor="cross")
        self.canvas_img.pack(fill=tk.BOTH, expand=True)
        
        # Mouse Bindings
        self.canvas_img.bind("<ButtonPress-1>", self.on_mouse_down)
        self.canvas_img.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas_img.bind("<ButtonRelease-1>", self.on_mouse_up)
        # === إضافة: حدث حركة الماوس ===
        self.canvas_img.bind("<Motion>", self.on_img_hover) 

        plot_frame = tk.LabelFrame(parent, text=" Analysis Plot ", bg=self.bg_dark, fg=self.primary)
        plot_frame.pack(fill=tk.BOTH, expand=True)
        self.fig = Figure(figsize=(5, 4), facecolor=self.bg_dark)
        self.ax = self.fig.add_subplot(111)
        self.ax.set_facecolor('#000814')
        self.ax.tick_params(colors='white')
        self.canvas_plot = FigureCanvasTkAgg(self.fig, plot_frame)
        self.canvas_plot.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        
        # === إضافة: حدث حركة الماوس على الرسم البياني ===
        self.canvas_plot.mpl_connect('motion_notify_event', self.on_plot_hover)

    # ================= MOUSE HOVER (NEW) =================
    def on_img_hover(self, event):
        """إظهار إحداثيات الصورة عند المرور بالماوس"""
        if self.spectrum_image is None: return
        try:
            cur_x = self.canvas_img.canvasx(event.x)
            # حساب الـ Pixel الحقيقي
            real_x = int((cur_x - self.offset_x) / self.display_scale)
            # التأكد إنه داخل الحدود
            real_x = max(0, min(real_x, self.spectrum_image.shape[1]-1))
            
            self.update_status(f"Image Cursor: X = {real_x} px", self.warning)
        except: pass

    def on_plot_hover(self, event):
        """إظهار إحداثيات الرسم البياني عند المرور بالماوس"""
        if event.xdata is not None and event.ydata is not None:
            unit = "nm" if len(self.calibration_points) >= 2 else "px"
            self.update_status(f"Plot Cursor: {event.xdata:.1f} {unit}", self.success)

    # ================= HELPERS =================
    def add_header(self, parent, text):
        tk.Label(parent, text=text, font=('Segoe UI', 10, 'bold'), fg="white", bg=self.bg_panel).pack(pady=(15,5), anchor="w", padx=10)
        tk.Frame(parent, height=1, bg=self.primary).pack(fill=tk.X, padx=10)

    def btn(self, parent, text, cmd, color):
        colors = {'primary': '#00d9ff', 'secondary': '#7b2cbf', 'success': '#06ffa5', 'warning': '#ffbe0b', 'danger': '#ff006e'}
        return tk.Button(parent, text=text, command=cmd, bg=self.bg_panel, fg=colors.get(color, 'white'), font=('Segoe UI', 9, 'bold'), relief=tk.RAISED)

    def update_status(self, msg, color='white'):
        self.status_lbl.config(text=msg, fg=color)

    # ================= PROCESSING & LOGIC =================
    def on_mouse_down(self, event):
        if self.spectrum_image is None: return
        self.is_selecting = True
        self.rect_start_x = self.canvas_img.canvasx(event.x)
        self.rect_start_y = self.canvas_img.canvasy(event.y)
        if self.rect_id: self.canvas_img.delete(self.rect_id)

    def on_mouse_drag(self, event):
        if not self.is_selecting: return
        cur_x = self.canvas_img.canvasx(event.x)
        cur_y = self.canvas_img.canvasy(event.y)
        if self.rect_id: self.canvas_img.delete(self.rect_id)
        self.rect_id = self.canvas_img.create_rectangle(self.rect_start_x, self.rect_start_y, cur_x, cur_y, outline="red", width=2)
        # تحديث الحالة أثناء السحب أيضاً
        self.on_img_hover(event)

    def on_mouse_up(self, event):
        if not self.is_selecting: return
        self.is_selecting = False
        cur_x = self.canvas_img.canvasx(event.x)
        cur_y = self.canvas_img.canvasy(event.y)
        
        x_s, x_e = sorted([self.rect_start_x, cur_x])
        y_s, y_e = sorted([self.rect_start_y, cur_y])
        
        try:
            x1 = int((x_s - self.offset_x) / self.display_scale)
            x2 = int((x_e - self.offset_x) / self.display_scale)
            y1 = int((y_s - self.offset_y) / self.display_scale)
            y2 = int((y_e - self.offset_y) / self.display_scale)
            
            if self.spectrum_image is not None:
                h, w = self.spectrum_image.shape[:2]
                x1 = max(0, min(x1, w)); x2 = max(0, min(x2, w))
                y1 = max(0, min(y1, h)); y2 = max(0, min(y2, h))
                
                if (x2 - x1) > 5:
                    self.crop_coords = (x1, y1, x2, y2)
                    self.update_status(f"Selected: {x2-x1}x{y2-y1} px", self.success)
                else:
                    self.crop_coords = None
        except: pass

    def process_spectrum(self):
        if self.spectrum_image is None:
            messagebox.showwarning("Err", "Load image first!")
            return
        try:
            self.process_spectrum_logic(is_live=False)
            self.play_sound('process')
        except Exception as e: messagebox.showerror("Error", str(e))

    def process_spectrum_logic(self, is_live=False):
        if self.spectrum_image is None: return
        self.peaks = None 

        roi = None
        used_crop = False
        if self.crop_coords:
            x1, y1, x2, y2 = self.crop_coords
            if x2 > x1 and y2 > y1:
                roi = self.spectrum_image[y1:y2, x1:x2]
                used_crop = True
        
        if roi is None or roi.size == 0:
            h, w = self.spectrum_image.shape[:2]
            mid = h // 2
            roi = self.spectrum_image[max(0, mid-20):min(h, mid+20), :]

        try:
            if len(roi.shape) == 3 and roi.shape[2] >= 3:
                intensity = np.dot(roi[...,:3], [0.299, 0.587, 0.114])
            else: intensity = roi
            
            self.intensities = np.mean(intensity, axis=0)
            x_pixels = np.arange(len(self.intensities))
            
            if len(self.calibration_points) >= 2:
                p_px = np.array([p[0] for p in self.calibration_points])
                p_nm = np.array([p[1] for p in self.calibration_points])
                if len(p_px) > 1:
                    coef = np.polyfit(p_px, p_nm, 1)
                    poly = np.poly1d(coef)
                    self.wavelengths = poly(x_pixels)
                else: self.wavelengths = x_pixels
            else: self.wavelengths = x_pixels

            if is_live:
                self.live_data_history.append((self.wavelengths, self.intensities))
                if len(self.live_data_history) > self.max_history: self.live_data_history.pop(0)
                self.root.after(0, self.plot_spectrum_live)
            else:
                self.plot_spectrum()
                self.update_status("Processed OK", self.success)

        except Exception as e: print(e)

    def plot_spectrum(self):
        if self.intensities is None: return
        self.ax.clear()
        x = self.wavelengths if self.wavelengths is not None else np.arange(len(self.intensities))
        xlabel = "Wavelength (nm)" if len(self.calibration_points) >= 2 else "Pixel Position"
        
        self.ax.plot(x, self.intensities, color=self.primary, linewidth=2)
        self.ax.fill_between(x, self.intensities, color=self.primary, alpha=0.3)
        
        if self.peaks is not None and len(self.peaks) > 0:
            valid = self.peaks[self.peaks < len(self.intensities)]
            if len(valid) > 0:
                p_x = x[valid]
                p_y = self.intensities[valid]
                self.ax.plot(p_x, p_y, "o", color=self.danger)
                for i in range(min(5, len(p_x))):
                    self.ax.annotate(f"{p_x[i]:.1f}", (p_x[i], p_y[i]), xytext=(0,5), textcoords="offset points", color="white", fontsize=8)

        self.ax.set_title("Spectrum Analysis", color="white")
        self.ax.set_xlabel(xlabel, color="white")
        self.ax.set_ylabel("Intensity", color="white")
        self.ax.grid(True, alpha=0.2, linestyle='--')
        self.canvas_plot.draw()

    def plot_spectrum_live(self):
        if self.intensities is None: return
        self.ax.clear()
        self.ax.plot(self.wavelengths, self.intensities, color=self.success)
        self.ax.set_facecolor('#000814')
        self.ax.grid(alpha=0.1)
        self.canvas_plot.draw()

    def detect_peaks(self):
        if self.intensities is None:
            messagebox.showwarning("Err", "Process spectrum first!")
            return
        try:
            h = np.max(self.intensities) * self.sens_var.get()
            self.peaks, _ = find_peaks(self.intensities, height=h, distance=10)
            self.plot_spectrum()
            count = len(self.peaks)
            self.update_status(f"Found {count} peaks", self.danger)
            
            txt = f"Detected {count} Peaks:\n\n"
            x = self.wavelengths
            for i, p in enumerate(self.peaks[:10]):
                txt += f"Peak {i+1}:  {x[p]:.1f} (Int: {self.intensities[p]:.1f})\n"
            messagebox.showinfo("Peaks", txt)
        except Exception as e: print(e)

    def start_calibration(self):
        if self.intensities is None: return
        win = tk.Toplevel(self.root)
        win.title("Calibrate")
        win.config(bg=self.bg_dark)
        tk.Label(win, text="Enter 2 Reference Points:", bg=self.bg_dark, fg="white").pack(pady=10)
        entries = []
        for i in range(2):
            f = tk.Frame(win, bg=self.bg_dark)
            f.pack()
            tk.Label(f, text=f"Px:", fg=self.primary, bg=self.bg_dark).pack(side=tk.LEFT)
            e1 = tk.Entry(f, width=8); e1.pack(side=tk.LEFT)
            tk.Label(f, text=f"nm:", fg=self.warning, bg=self.bg_dark).pack(side=tk.LEFT)
            e2 = tk.Entry(f, width=8); e2.pack(side=tk.LEFT)
            entries.append((e1,e2))
        def apply():
            try:
                self.calibration_points = []
                for e1,e2 in entries:
                    if e1.get() and e2.get():
                        self.calibration_points.append((float(e1.get()), float(e2.get())))
                self.process_spectrum()
                win.destroy()
            except: messagebox.showerror("Err", "Invalid Numbers")
        tk.Button(win, text="APPLY", command=apply).pack(pady=10)

    def load_calibration(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if path:
            try:
                pts = []
                with open(path, 'r') as f:
                    r = csv.reader(f)
                    next(r, None)
                    for row in r: 
                        if len(row)>=2: pts.append((float(row[0]), float(row[1])))
                self.calibration_points = pts
                self.process_spectrum()
            except: pass

    def toggle_camera(self):
        if not self.camera_active: self.start_camera()
        else: self.stop_camera()

    def start_camera(self):
        if not CV2_AVAILABLE:
            messagebox.showerror("Err", "OpenCV (cv2) not installed!")
            return
        url = self.url_entry.get()
        self.camera_url = url
        self.camera_active = True
        threading.Thread(target=self.loop, daemon=True).start()

    def stop_camera(self):
        self.camera_active = False

    def loop(self):
        while self.camera_active:
            if self.camera_paused: time.sleep(0.1); continue
            try:
                req = urllib.request.Request(self.camera_url)
                with urllib.request.urlopen(req, timeout=5) as res:
                    arr = np.asarray(bytearray(res.read()), dtype=np.uint8)
                    frame = cv2.imdecode(arr, -1)
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    self.spectrum_image = frame
                    self.original_image_pil = Image.fromarray(frame)
                    self.root.after(0, self.display_image)
                    if self.live_processing: self.process_spectrum_logic(True)
            except: time.sleep(1)

    def load_image(self):
        path = filedialog.askopenfilename()
        if path:
            try:
                img = Image.open(path)
                self.spectrum_image = np.array(img)
                self.original_image_pil = img
                self.crop_coords = None
                self.display_image()
            except Exception as e: messagebox.showerror("Err", str(e))

    def display_image(self):
        if self.original_image_pil is None: return
        cw = self.canvas_img.winfo_width()
        ch = self.canvas_img.winfo_height()
        if cw < 10: cw, ch = 600, 300
        iw, ih = self.original_image_pil.size
        scale = min(cw/iw, ch/ih) * 0.95
        self.display_scale = scale
        nw, nh = int(iw*scale), int(ih*scale)
        self.offset_x = (cw-nw)//2
        self.offset_y = (ch-nh)//2
        img = self.original_image_pil.resize((nw, nh), Image.Resampling.LANCZOS)
        tkimg = ImageTk.PhotoImage(img)
        self.canvas_img.delete("img")
        self.canvas_img.create_image(cw//2, ch//2, image=tkimg, tags="img")
        self.canvas_img.img = tkimg
        if self.crop_coords:
            x1, y1, x2, y2 = self.crop_coords
            sx1 = x1*scale + self.offset_x
            sy1 = y1*scale + self.offset_y
            sx2 = x2*scale + self.offset_x
            sy2 = y2*scale + self.offset_y
            self.canvas_img.create_rectangle(sx1, sy1, sx2, sy2, outline="red", width=2)

    def take_snapshot(self):
        self.camera_paused = True
        self.play_sound('capture')

    def save_report(self):
        if self.intensities is None: return
        f = filedialog.asksaveasfilename(defaultextension=".csv")
        if f:
            with open(f, 'w', newline='') as file:
                w = csv.writer(file)
                w.writerow(["Wavelength", "Intensity"])
                x = self.wavelengths if self.wavelengths is not None else np.arange(len(self.intensities))
                for a,b in zip(x, self.intensities): w.writerow([a,b])
            self.fig.savefig(f.replace(".csv", ".png"))
            messagebox.showinfo("Saved", "Saved CSV + PNG")

if __name__ == "__main__":
    root = tk.Tk()
    app = ProfessionalSpectrometer(root)
    root.mainloop()