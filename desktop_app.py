from datetime import datetime
import json
import os
import sys
import threading
from tkinter import filedialog, messagebox
import customtkinter as ctk
from PIL import Image, ImageTk
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from ultralytics import YOLO
import cv2

# Set modern aesthetic theme
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


def resource_path(relative_path):
  """Get absolute path to resource, works for dev and for PyInstaller exe"""
  try:
    base_path = sys._MEIPASS
  except Exception:
    base_path = os.path.abspath(".")
  return os.path.join(base_path, relative_path)


class LoginWindow(ctk.CTk):

  def __init__(self):
    super().__init__()
    self.title("NIOT - Operator Login")
    self.geometry("400x300")
    self.resizable(False, False)

    self.title_lbl = ctk.CTkLabel(
        self,
        text="🌊 NIOT Portal Login",
        font=ctk.CTkFont(size=20, weight="bold"),
    )
    self.title_lbl.pack(pady=(30, 20))

    self.user_entry = ctk.CTkEntry(
        self, placeholder_text="Enter Username / ID", width=250, height=40
    )
    self.user_entry.pack(pady=10)

    self.login_btn = ctk.CTkButton(
        self,
        text="Login to Dashboard",
        command=self.handle_login,
        width=250,
        height=40,
        font=ctk.CTkFont(size=14, weight="bold"),
    )
    self.login_btn.pack(pady=15)

  def handle_login(self):
    username = self.user_entry.get().strip()
    if not username:
      messagebox.showerror("Error", "Please enter a valid username.")
      return
    self.destroy()
    app = NIOTSonarProDashboard(username=username)
    app.mainloop()


class HistoryWindow(ctk.CTkToplevel):

  def __init__(self, parent, history_file_path, username):
    super().__init__(parent)
    self.history_file_path = history_file_path
    self.title(f"Sonar Scan History - {username}")
    self.geometry("650x450")

    self.lbl = ctk.CTkLabel(
        self,
        text=f"📋 Saved Scan History for: {username}",
        font=ctk.CTkFont(size=16, weight="bold"),
    )
    self.lbl.pack(pady=15)

    self.textbox = ctk.CTkTextbox(self, width=580, height=330)
    self.textbox.pack(padx=20, pady=10)
    self.load_history()

  def load_history(self):
    self.textbox.configure(state="normal")
    if os.path.exists(self.history_file_path):
      with open(self.history_file_path, "r") as f:
        try:
          history_data = json.load(f)
          for entry in history_data:
            line = (
                f"Time: {entry['time']} | File: {entry['file']} | Status:"
                f" {entry['status']}\n"
            )
            self.textbox.insert("end", line + "-" * 60 + "\n")
        except Exception:
          self.textbox.insert("end", "Error reading user history file.")
    else:
      self.textbox.insert(
          "end", f"No previous scan history found for this user."
      )
    self.textbox.configure(state="disabled")


class NIOTSonarProDashboard(ctk.CTk):

  def __init__(self, username="Operator"):
    super().__init__()
    self.username = username

    self.user_dir = os.path.join(
        "user_profiles", self.username.replace(" ", "_")
    )
    os.makedirs(self.user_dir, exist_ok=True)
    self.history_file_path = os.path.join(self.user_dir, "scan_history.json")

    self.title(
        f"NIOT - Sonar Intelligence Suite | Logged in as: {self.username}"
    )
    self.geometry("1350x850")

    self.model = None
    threading.Thread(target=self._load_model_background, daemon=True).start()

    self.current_image_path = None
    self.loaded_folder_files = []
    self.scan_cache = {}

    self.zoom_scale = 1.0
    self.base_pil_image = None

    # --- TOP HEADER ---
    self.header_frame = ctk.CTkFrame(self, fg_color="transparent")
    self.header_frame.pack(fill="x", padx=20, pady=10)

    self.title_label = ctk.CTkLabel(
        self.header_frame,
        text="🌊 Autonomous Side-Scan Sonar Hazard Analytics",
        font=ctk.CTkFont(size=20, weight="bold"),
    )
    self.title_label.pack(side="left")

    self.history_btn = ctk.CTkButton(
        self.header_frame,
        text="🕒 History Panel",
        command=self.open_history,
        width=120,
        height=32,
        fg_color="#444444",
        hover_color="#555555",
    )
    self.history_btn.pack(side="right")

    # --- MAIN SPLIT LAYOUT ---
    self.main_layout = ctk.CTkFrame(self, fg_color="transparent")
    self.main_layout.pack(fill="both", expand=True, padx=20, pady=5)

    # Left Control Panel
    self.left_panel = ctk.CTkFrame(self.main_layout, width=340)
    self.left_panel.pack(side="left", fill="y", padx=(0, 15), pady=5)

    # Right Content Area
    self.right_panel = ctk.CTkFrame(self.main_layout, fg_color="transparent")
    self.right_panel.pack(side="right", fill="both", expand=True, pady=5)

    # --- CONTROLS (Left Panel) ---
    self.ctrl_label = ctk.CTkLabel(
        self.left_panel,
        text="Command Controls",
        font=ctk.CTkFont(size=15, weight="bold"),
    )
    self.ctrl_label.pack(pady=(15, 10))

    self.upload_btn = ctk.CTkButton(
        self.left_panel,
        text="📁 Upload Single Sonar Log",
        command=self.upload_image,
        height=36,
        font=ctk.CTkFont(size=13, weight="bold"),
    )
    self.upload_btn.pack(pady=5, padx=15, fill="x")

    self.batch_btn = ctk.CTkButton(
        self.left_panel,
        text="📂 Bulk Scan Folder (Pre-scan)",
        command=self.batch_process_folder,
        fg_color="#3b5998",
        hover_color="#2d4373",
        height=36,
        font=ctk.CTkFont(size=13, weight="bold"),
    )
    self.batch_btn.pack(pady=5, padx=15, fill="x")

    self.progress_label = ctk.CTkLabel(
        self.left_panel, text="Scan Progress:", font=ctk.CTkFont(size=11)
    )
    self.progress_label.pack(anchor="w", padx=15, pady=(8, 0))

    self.progress_bar = ctk.CTkProgressBar(self.left_panel)
    self.progress_bar.pack(padx=15, pady=5, fill="x")
    self.progress_bar.set(0)

    self.file_list_label = ctk.CTkLabel(
        self.left_panel, text="Loaded Folder Files:", font=ctk.CTkFont(size=12)
    )
    self.file_list_label.pack(anchor="w", padx=15, pady=(10, 2))

    self.file_scroll_frame = ctk.CTkScrollableFrame(
        self.left_panel, height=150
    )
    self.file_scroll_frame.pack(padx=15, pady=5, fill="x")

    self.slider_title = ctk.CTkLabel(
        self.left_panel,
        text="AI Confidence Filter: 80%",
        font=ctk.CTkFont(size=11),
    )
    self.slider_title.pack(pady=(8, 0))

    self.conf_slider = ctk.CTkSlider(
        self.left_panel,
        from_=0.1,
        to=0.95,
        number_of_steps=17,
        command=self.update_slider_display,
    )
    self.conf_slider.set(0.80)
    self.conf_slider.pack(pady=5, padx=15, fill="x")

    self.pdf_btn = ctk.CTkButton(
        self.left_panel,
        text="📄 Export Full PDF Report",
        command=self.generate_pdf_report,
        fg_color="#2b8a3e",
        hover_color="#236b31",
        height=36,
        font=ctk.CTkFont(size=13, weight="bold"),
    )
    self.pdf_btn.pack(pady=10, padx=15, fill="x")

    # --- RIGHT PANEL LAYOUT ---
    self.image_frame = ctk.CTkFrame(self.right_panel)
    self.image_frame.pack(fill="both", expand=True, padx=0, pady=(0, 10))

    self.image_display = ctk.CTkLabel(
        self.image_frame,
        text=(
            "No Sonar Stream Loaded\n(Select an image or folder from controls)"
        ),
        fg_color="#1a1a1a",
        corner_radius=8,
    )
    self.image_display.pack(fill="both", expand=True, padx=10, pady=10)

    # Bind mouse wheel for smooth zooming
    self.image_display.bind("<MouseWheel>", self.zoom_image)
    self.image_display.bind("<Button-4>", self.zoom_image)
    self.image_display.bind("<Button-5>", self.zoom_image)

    # BOTTOM AREA
    self.bottom_container = ctk.CTkFrame(
        self.right_panel, fg_color="transparent", height=150
    )
    self.bottom_container.pack(fill="x", padx=0, pady=0)
    self.bottom_container.pack_propagate(False)

    # Output Console Panel
    self.output_frame = ctk.CTkFrame(self.bottom_container)
    self.output_frame.pack(
        side="left", fill="both", expand=True, padx=(0, 8), pady=0
    )

    self.output_title = ctk.CTkLabel(
        self.output_frame,
        text="📢 Output & Diagnostics Console Feed",
        font=ctk.CTkFont(size=13, weight="bold"),
    )
    self.output_title.pack(anchor="w", padx=15, pady=(8, 2))

    self.alert_box = ctk.CTkTextbox(
        self.output_frame, height=90, font=ctk.CTkFont(size=12)
    )
    self.alert_box.pack(fill="x", padx=15, pady=(0, 10))
    self.set_status(
        "SYSTEM IDLE",
        "Upload a side-scan sonar image or folder to begin scanning.",
        color_mode="neutral",
    )

    # Legend Guide Box
    self.legend_frame = ctk.CTkFrame(self.bottom_container, width=280)
    self.legend_frame.pack(side="right", fill="both", padx=(8, 0), pady=0)
    self.legend_frame.pack_propagate(False)

    self.legend_title = ctk.CTkLabel(
        self.legend_frame,
        text="📊 AI Hazard Legend Guide",
        font=ctk.CTkFont(size=13, weight="bold"),
    )
    self.legend_title.pack(anchor="w", padx=12, pady=(8, 5))

    self.add_legend_item(self.legend_frame, "#ff4d4d", "🔴 Debris / Hazard Detected")
    self.add_legend_item(
        self.legend_frame, "#f1c40f", "🟡 Pipeline / Cable / Platform"
    )
    self.add_legend_item(self.legend_frame, "#2ecc71", "🟢 Safe Seabed Surface")

  def add_legend_item(self, parent, color_hex, text):
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", padx=10, pady=2)

    dot = ctk.CTkFrame(
        row, width=10, height=10, corner_radius=5, fg_color=color_hex
    )
    dot.pack(side="left", padx=(5, 8))
    dot.pack_propagate(False)

    lbl = ctk.CTkLabel(
        row, text=text, font=ctk.CTkFont(size=11), text_color="lightgray"
    )
    lbl.pack(side="left")

  def _load_model_background(self):
    try:
      model_path = resource_path("best.pt")
      if os.path.exists(model_path):
        self.model = YOLO(model_path)
      else:
        print(f"Model path not found at: {model_path}")
    except Exception as e:
      print(f"Model load error: {e}")

  def open_history(self):
    HistoryWindow(self, self.history_file_path, self.username)

  def update_slider_display(self, value):
    pct = int(float(value) * 100)
    self.slider_title.configure(text=f"AI Confidence Filter: {pct}%")

  def upload_image(self):
    file_path = filedialog.askopenfilename(
        filetypes=[
            (
                "Sonar Imagery",
                "*.png *.jpg *.jpeg *.tif *.tiff",
            )
        ]
    )
    if file_path:
      self.loaded_folder_files = [file_path]
      self.scan_single_image(file_path)
      self.populate_file_list()
      self.select_image(file_path)

  def scan_single_image(self, file_path):
    try:
      if self.model is None:
        return
      conf_threshold = self.conf_slider.get()
      res = self.model(file_path, conf=conf_threshold)[0]

      class_name = "Unknown Seabed"
      confidence = 0.0

      if hasattr(res, "probs") and res.probs is not None:
        top_idx = res.probs.top1
        class_name = res.names[top_idx]
        confidence = res.probs.top1conf.item() * 100

      lower_name = class_name.lower()
      original_img = cv2.imread(file_path)
      if original_img is None:
        return
      h, w, _ = original_img.shape

      # Draw prediction ranking overlay directly on image
      y_offset = 35
      if hasattr(res, "probs") and res.probs is not None:
        for i, idx in enumerate(res.probs.top5[:5]):
          c_lbl = res.names[idx]
          c_conf = float(res.probs.top5conf[i]) * 100 / 100.0
          text_str = f"{c_lbl} {c_conf:.2f}"
          cv2.putText(
              original_img,
              text_str,
              (30, y_offset),
              cv2.FONT_HERSHEY_SIMPLEX,
              0.6,
              (0, 255, 255),
              2,
              cv2.LINE_AA,
          )
          y_offset += 30

      # Categorization & color coding rules
      if "mound" in lower_name or "debris" in lower_name or "hazard" in lower_name:
        color_mode = "red"
        status_title = "WARNING - HAZARD DETECTED"
        summary = f"🚨 DEBRIS AHEAD / HAZARD DETECTED!\nTarget Category: {class_name} | Confidence: {confidence:.2f}%"
        cv2.rectangle(
            original_img,
            (int(w * 0.15), int(h * 0.15)),
            (int(w * 0.85), int(h * 0.85)),
            (0, 0, 255),
            3,
        )
      elif (
          "pipeline" in lower_name
          or "cable" in lower_name
          or "platform" in lower_name
      ):
        color_mode = "yellow"
        status_title = "CAUTION - INFRASTRUCTURE"
        summary = f"⚠️ NOTICE: Infrastructure / Cable / Platform Identified\nTarget Category: {class_name} | Confidence: {confidence:.2f}%"
      else:
        color_mode = "green"
        status_title = "SECURE - NORMAL SEABED"
        summary = f"✅ SAFE ZONE: Normal Seabed Surface / Topography\nTarget Category: {class_name} | Confidence: {confidence:.2f}%"

      plotted_rgb = cv2.cvtColor(original_img, cv2.COLOR_BGR2RGB)
      base_pil = Image.fromarray(plotted_rgb)

      self.scan_cache[file_path] = {
          "status": status_title,
          "summary": summary,
          "color": color_mode,
          "class": class_name,
          "conf": confidence,
          "base_image": base_pil,
      }
    except Exception as e:
      print(f"Error scanning {file_path}: {e}")

  def batch_process_folder(self):
    folder_path = filedialog.askdirectory(title="Select Sonar Logs Folder")
    if folder_path:
      found_files = []
      for root, dirs, files in os.walk(folder_path):
        for f in files:
          if f.lower().endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff")):
            found_files.append(os.path.join(root, f))

      if not found_files:
        messagebox.showwarning(
            "Batch Notice",
            "No valid image formats found in the selected folder.",
        )
        return

      self.loaded_folder_files = found_files
      self.scan_cache = {}

      threading.Thread(
          target=self._run_background_scan, args=(found_files,), daemon=True
      ).start()

  def _run_background_scan(self, files):
    total = len(files)
    self.progress_bar.set(0)

    for idx, fpath in enumerate(files):
      self.scan_single_image(fpath)
      progress_val = (idx + 1) / total
      self.progress_bar.set(progress_val)
      self.progress_label.configure(
          text=f"Scanning Progress: {idx+1}/{total} files"
      )

    self.progress_label.configure(text="Scan Complete!")
    # Use after() to safely update GUI from background thread
    self.after(10, self.populate_file_list)
    if self.loaded_folder_files:
      self.after(20, lambda: self.select_image(self.loaded_folder_files[0]))

    messagebox.showinfo(
        "Bulk Scan Ready",
        f"Successfully pre-scanned {total} logs with color indicators.",
    )

  def populate_file_list(self):
    for widget in self.file_scroll_frame.winfo_children():
      widget.destroy()

    for idx, fpath in enumerate(self.loaded_folder_files):
      fname = os.path.basename(fpath)
      data = self.scan_cache.get(fpath, {})
      color_mode = data.get("color", "neutral")

      if color_mode == "red":
        dot_color = "#ff4d4d"
      elif color_mode == "yellow":
        dot_color = "#f1c40f"
      elif color_mode == "green":
        dot_color = "#2ecc71"
      else:
        dot_color = "#888888"

      row_frame = ctk.CTkFrame(self.file_scroll_frame, fg_color="transparent")
      row_frame.pack(fill="x", pady=2, padx=2)

      dot_frame = ctk.CTkFrame(
          row_frame, width=12, height=12, corner_radius=6, fg_color=dot_color
      )
      dot_frame.pack(side="left", padx=(5, 8))
      dot_frame.pack_propagate(False)

      btn = ctk.CTkButton(
          row_frame,
          text=f"{idx+1}. {fname[:20]}",
          anchor="w",
          fg_color="#2b2b2b",
          hover_color="#3d3d3d",
          height=30,
          font=ctk.CTkFont(size=11, weight="bold"),
          command=lambda p=fpath: self.select_image(p),
      )
      btn.pack(side="left", fill="x", expand=True)

  def select_image(self, file_path):
    self.current_image_path = file_path
    if file_path in self.scan_cache:
      item = self.scan_cache[file_path]
      self.base_pil_image = item["base_image"]
      self.zoom_scale = 1.0
      self.render_zoomed_image()
      self.set_status(item["status"], item["summary"], color_mode=item["color"])
      self.save_scan_history(os.path.basename(file_path), item["status"])

  def zoom_image(self, event):
    if self.base_pil_image is None:
      return
    if event.delta > 0 or event.num == 4:
      self.zoom_scale *= 1.15
    elif event.delta < 0 or event.num == 5:
      self.zoom_scale /= 1.15
    self.zoom_scale = max(0.5, min(self.zoom_scale, 5.0))
    self.render_zoomed_image()

  def render_zoomed_image(self):
    if self.base_pil_image is None:
      return
    orig_w, orig_h = self.base_pil_image.size
    new_w = int(orig_w * self.zoom_scale)
    new_h = int(orig_h * self.zoom_scale)
    resized_img = self.base_pil_image.resize(
        (new_w, new_h), Image.Resampling.LANCZOS
    )
    self.photo = ImageTk.PhotoImage(resized_img)
    self.image_display.configure(image=self.photo, text="")

  def save_scan_history(self, filename, status):
    entry = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "file": filename,
        "status": status,
    }
    history = []
    if os.path.exists(self.history_file_path):
      with open(self.history_file_path, "r") as f:
        try:
          history = json.load(f)
        except Exception:
          history = []
    history.insert(0, entry)
    with open(self.history_file_path, "w") as f:
      json.dump(history, f, indent=4)

  def generate_pdf_report(self):
    if not self.scan_cache:
      messagebox.showerror(
          "Export Error",
          "No scan cache available. Please perform a bulk scan first.",
      )
      return

    try:
      report_filename = os.path.join(
          self.user_dir,
          f"NIOT_Comprehensive_Report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
      )
      c = canvas.Canvas(report_filename, pagesize=letter)

      c.setFont("Helvetica-Bold", 16)
      c.drawString(
          50, 750, "MINISTRY OF EARTH SCIENCES - NIOT SONAR REPORT"
      )
      c.setFont("Helvetica", 10)
      c.drawString(
          50,
          735,
          f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Operator:"
          f" {self.username}",
      )
      c.line(50, 725, 560, 725)

      y_pos = 690
      c.setFont("Helvetica-Bold", 12)
      c.drawString(50, y_pos, "Bulk Scan Summary Results:")
      y_pos -= 25

      c.setFont("Helvetica", 10)
      for fpath, item in self.scan_cache.items():
        if y_pos < 100:
          c.showPage()
          y_pos = 750
        line = f"• File: {os.path.basename(fpath)} | Status: {item['status']} | Category: {item['class']} | Conf: {item['conf']:.2f}%"
        c.drawString(60, y_pos, line)
        y_pos -= 20

      c.save()
      messagebox.showinfo(
          "Export Successful",
          f"Full multi-item PDF report compiled and saved locally:\n{report_filename}",
      )
    except Exception as e:
      messagebox.showerror(
          "PDF Error", f"Could not generate PDF report: {str(e)}"
      )

  def set_status(self, title, message, color_mode="neutral"):
    self.alert_box.configure(state="normal")
    self.alert_box.delete("0.0", "end")
    self.alert_box.insert("0.0", f"[{title}]\n{message}")

    if color_mode == "red":
      self.alert_box.configure(text_color="#ff4d4d")
    elif color_mode == "yellow":
      self.alert_box.configure(text_color="#f1c40f")
    elif color_mode == "green":
      self.alert_box.configure(text_color="#2ecc71")
    else:
      self.alert_box.configure(text_color="#ffffff")

    self.alert_box.configure(state="disabled")


if __name__ == "__main__":
  login_app = LoginWindow()
  login_app.mainloop()
