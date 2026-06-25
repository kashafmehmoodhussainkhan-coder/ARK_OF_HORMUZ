import sys
import math
import random
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLabel, QLineEdit, QPushButton, QComboBox, QGroupBox, 
                             QListWidget, QTabWidget, QTextEdit, QTableWidget, 
                             QTableWidgetItem, QHeaderView, QMessageBox, QFileDialog)
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QPolygonF, QConicalGradient, QPainterPath
from PyQt6.QtCore import Qt, QTimer, QPointF

# --- THEME COLORS (Source: hello.txt) ---
BG_COLOR = QColor(5, 12, 18) 
GRID_COLOR = QColor(10, 80, 80, 150) 
NEON_CYAN = QColor(0, 220, 255) 
NEON_GREEN = QColor(0, 255, 150) 
DANGER_RED = QColor(255, 50, 50) 
HAZARD_YELLOW = QColor(255, 200, 0) 
OIL_COLOR = QColor(20, 20, 15, 180) 

HUD_STYLE = """
QTabWidget::pane { border: 1px solid #00e5ff; background-color: #050c12; }
QTabBar::tab { background: #0a1a2a; color: #00e5ff; padding: 10px 20px; border: 1px solid #005555; margin-right: 2px; }
QTabBar::tab:selected { background: #00e5ff; color: #000000; font-weight: bold; }
QGroupBox { border: 1px solid #00e5ff; border-radius: 4px; margin-top: 15px; font-weight: bold; padding: 10px; color: #00e5ff; background-color: rgba(5, 15, 25, 150); }
QPushButton { border: 1px solid #00e5ff; color: #00e5ff; background: transparent; padding: 5px; font-family: Consolas; }
QPushButton:hover { background-color: #00e5ff; color: #000000; }
QLineEdit, QComboBox, QListWidget, QTextEdit, QTableWidget { background-color: rgba(0, 20, 30, 200); border: 1px solid #005555; color: #00e5ff; padding: 4px; font-family: Consolas; }
QComboBox QAbstractItemView { background-color: #02080C; color: #00e5ff; border: 1px solid #00e5ff; }
QLabel { color: #00e5ff; font-family: Consolas; }
""" 

# --- INSURANCE LOGIC ---
class InsuranceRiskCalculator:
    @staticmethod
    def calculate_premium(v_data):
        base = v_data.get('threat', 5) * 100.0 
        type_extra = 2000.0 if v_data['type'] == "Tanker" else (1500.0 if v_data['type'] == "Stealth" else 0.0) 
        armed_surcharge = 3500.0 if v_data.get('is_armed') else 0.0
        return base + type_extra + armed_surcharge

# --- UI COMPONENTS ---
class MockChartWidget(QWidget):
    def __init__(self, title, color, parent_hud):
        super().__init__()
        self.setMinimumHeight(110); self.title, self.color, self.hud = title, QColor(color), parent_hud 
        self.offset = 0; self.timer = QTimer(); self.timer.timeout.connect(self.update_wave); self.timer.start(50)
    def update_wave(self):
        avg_f = sum(v['fuel'] for v in self.hud.fleet) / len(self.hud.fleet) if self.hud.fleet else 50
        self.offset += 0.05 + (1 - avg_f/100) * 0.15; self.update()
    def paintEvent(self, event):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(self.color, 2)); path = QPainterPath(); path.moveTo(0, 55)
        for x in range(self.width()):
            y = 55 + math.sin(x * 0.06 + self.offset) * 25
            path.lineTo(x, y)
        p.drawPath(path); p.setPen(NEON_CYAN); p.drawText(10, 20, self.title) 

class FuelBarGraph(QWidget):
    def __init__(self, vessels):
        super().__init__(); self.vessels = vessels
    def paintEvent(self, event):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x_start, max_h = 75, self.height() - 150
        for v in self.vessels:
            h = int((v.get('fuel', 0) / 100) * max_h)
            p.setBrush(QBrush(NEON_GREEN if v['fuel'] > 25 else DANGER_RED))
            p.drawRect(x_start, self.height() - 70, 55, -h)
            p.setPen(NEON_CYAN); p.drawText(x_start, self.height() - 40, v['id'])
            x_start += 130

class RadarScreen(QWidget):
    def __init__(self, parent_hud):
        super().__init__(); self.hud = parent_hud; self.setMinimumSize(600, 600); self.sweep_angle = 0 
        self.weather = "CLEAR"; self.route_blocked = False
        self.timer = QTimer(); self.timer.timeout.connect(self.update_radar); self.timer.start(50)
    
    def update_radar(self):
        self.sweep_angle = (self.sweep_angle + 2) % 360
        # Logic: Block movement if weather is severe
        self.route_blocked = self.weather in ["STORM", "RAIN", "FOG", "HIGH TIDES"]
        
        for v in self.hud.fleet:
            if "FAILED" not in v['status'] and not (self.route_blocked and v.get('in_block_zone')):
                rad = math.radians(v['hdg'] - 90)
                v['x'] += v['spd'] * math.cos(rad) * 0.1
                v['y'] += v['spd'] * math.sin(rad) * 0.1
                dist = math.sqrt(v['x']**2 + v['y']**2)
                if dist > 240:
                    self.hud.log_vessel_msg(v['id'], "BOUNDARY ALERT: Turn your vessel back immediately.")
                    v['hdg'] = (v['hdg'] + 180) % 360
        self.check_collisions(); self.update()

    def check_collisions(self):
        for i in range(len(self.hud.fleet)):
            for j in range(i + 1, len(self.hud.fleet)):
                v1, v2 = self.hud.fleet[i], self.hud.fleet[j]
                if math.sqrt((v1['x']-v2['x'])**2 + (v1['y']-v2['y'])**2) < 50:
                    self.hud.log_vessel_msg(v1['id'], f"COLLISION RISK with {v2['id']}! Change course.")
                    v1['col'], v2['col'] = True, True
                else: v1['col'] = v1.get('col', False); v2['col'] = v2.get('col', False)

    def paintEvent(self, event):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        center, radius = self.rect().center(), 250
        p.setPen(QPen(GRID_COLOR, 1))
        for r in range(50, 251, 50): # KM Rings [5]
            pr = int(radius * r / 250); p.drawEllipse(center, pr, pr)
        
        if self.route_blocked:
            p.setPen(QPen(DANGER_RED, 2)); p.drawText(center.x()-45, center.y()+60, "ROUTE BLOCKED")

        for v in self.hud.fleet:
            pos = QPointF(center.x() + v['x'], center.y() + v['y'])
            if v.get('col'): p.setBrush(QBrush(DANGER_RED)); p.drawEllipse(pos, 15, 15)
            if v.get('spill'): p.setBrush(QBrush(OIL_COLOR)); p.drawEllipse(pos, 35, 25)
            p.setPen(QPen(DANGER_RED if v['type'] == "Stealth" else NEON_CYAN, 2))
            if v['type'] == "Naval": p.drawPolygon(QPolygonF([QPointF(pos.x(), pos.y()-10), QPointF(pos.x()+10, pos.y()), QPointF(pos.x(), pos.y()+10), QPointF(pos.x()-10, pos.y())]))
            else: p.drawPolygon(QPolygonF([pos, QPointF(pos.x()-10, pos.y()+15), QPointF(pos.x()+10, pos.y()+15)]))
            p.drawText(int(pos.x()) + 15, int(pos.y()), v['id'])
        
        grad = QConicalGradient(QPointF(center), -self.sweep_angle + 90)
        grad.setColorAt(0, QColor(0, 220, 255, 120)); grad.setColorAt(0.2, QColor(0, 220, 255, 0))
        p.setBrush(QBrush(grad)); p.setPen(Qt.PenStyle.NoPen); p.drawPie(center.x()-radius, center.y()-radius, radius*2, radius*2, self.sweep_angle*16, 60*16)

class StratcomHUD(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("STRATCOM HUD: TACTICAL INTERFACE") 
        self.setGeometry(50, 50, 1500, 950); self.setStyleSheet(HUD_STYLE)
        self.fleet = [
            {'id': 'ST-319', 'type': 'Stealth', 'fuel': 80.0, 'status': 'ACTIVE', 'x': -100, 'y': -80, 'spd': 2, 'hdg': 45},
            {'id': 'PNS-922', 'type': 'Naval', 'fuel': 95.0, 'status': 'ACTIVE', 'x': 120, 'y': 100, 'spd': 1.5, 'hdg': 200, 'is_armed': True},
            {'id': 'TK-404', 'type': 'Tanker', 'fuel': 70.0, 'status': 'ACTIVE', 'x': -140, 'y': 60, 'spd': 1, 'hdg': 10}
        ]
        self.tabs = QTabWidget(); self.setCentralWidget(self.tabs)
        self.init_hud_tab(); self.init_comm_tab(); self.init_fuel_tab(); self.init_report_tab(); self.init_log_tab()
        self.refresh_ui(); self.sim_timer = QTimer(); self.sim_timer.timeout.connect(lambda: self.refresh_ui()); self.sim_timer.start(2000)

    def init_hud_tab(self):
        tab = QWidget(); self.tabs.addTab(tab, "🛰️ TACTICAL HUD"); layout = QVBoxLayout(tab); body = QHBoxLayout()
        left = QVBoxLayout(); inc = QGroupBox("INCIDENT COMMAND"); il = QVBoxLayout(); self.target_cb = QComboBox()
        il.addWidget(QLabel("SELECT TARGET:")); il.addWidget(self.target_cb)
        for b in ["INITIATE DRONE STRIKE", "FORCE ENGINE FAILURE", "SIMULATE OIL SPILL"]:
            btn = QPushButton(b); btn.clicked.connect(lambda ch, a=b: self.handle_cmd(a)); il.addWidget(btn)
        inc.setLayout(il); left.addWidget(inc)
        wth = QGroupBox("WEATHER CONDITIONS"); wl = QVBoxLayout(); self.w_cb = QComboBox(); self.w_cb.addItems(["CLEAR", "STORM", "RAIN", "FOG", "HIGH TIDES"])
        self.w_cb.currentTextChanged.connect(self.update_weather); wl.addWidget(self.w_cb); wth.setLayout(wl); left.addWidget(wth)
        reg = QGroupBox("VESSEL REGISTRATION"); rl = QVBoxLayout(); self.rid = QLineEdit(); self.rtype = QComboBox(); self.rtype.addItems(["Naval", "Stealth", "Tanker"])
        self.rhdg, self.rspd = QLineEdit("45"), QLineEdit("2")
        for l, w in [("ID:", self.rid), ("TYPE:", self.rtype), ("HDG:", self.rhdg), ("SPD:", self.rspd)]:
            rl.addWidget(QLabel(l)); rl.addWidget(w)
        btn_reg = QPushButton("DEPLOY TO GRID"); btn_reg.clicked.connect(self.deploy); rl.addWidget(btn_reg); reg.setLayout(rl); left.addWidget(reg)
        body.addLayout(left, 1); self.radar = RadarScreen(self); body.addWidget(self.radar, 2)
        right = QVBoxLayout(); right.addWidget(MockChartWidget("VESSEL READINESS", "#00e5ff", self)); right.addWidget(MockChartWidget("RISK PROFILES", "#00ff96", self))
        self.tech = QTextEdit(); tg = QGroupBox("TECHNICAL STATUS"); tl = QVBoxLayout(); tl.addWidget(self.tech); tg.setLayout(tl); right.addWidget(tg)
        self.disp = QTextEdit(); self.disp.setText(">> SYSTEM STABLE."); dg = QGroupBox("DISPLAY PANEL"); dl = QVBoxLayout(); dl.addWidget(self.disp); dg.setLayout(dl); right.addWidget(dg)
        body.addLayout(right, 1); layout.addLayout(body)

    def init_comm_tab(self): self.ctab = QWidget(); self.tabs.addTab(self.ctab, "📡 COMMUNICATIONS"); self.clay = QVBoxLayout(self.ctab); self.comm_list = QListWidget(); self.clay.addWidget(self.comm_list)
    def init_fuel_tab(self): self.ftab = QWidget(); self.tabs.addTab(self.ftab, "⛽ FUEL ANALYTICS"); self.flay = QVBoxLayout(self.ftab)
    def init_report_tab(self): self.rtab = QWidget(); self.tabs.addTab(self.rtab, "📄 FLEET REPORT"); l = QVBoxLayout(self.rtab); self.table = QTableWidget(); l.addWidget(self.table); btn_exp = QPushButton("EXPORT REPORT (TXT)"); btn_exp.clicked.connect(self.export_data); l.addWidget(btn_exp)
    def init_log_tab(self): self.ltab = QWidget(); self.tabs.addTab(self.ltab, "📜 INSURANCE LOGS"); self.llay = QVBoxLayout(self.ltab); self.log_list = QListWidget(); self.llay.addWidget(self.log_list)

    def log_warning(self, msg): self.disp.append(f"!! WARNING: {msg}")
    def log_vessel_msg(self, v_id, msg): self.comm_list.insertItem(0, f">> VESSEL {v_id}: {msg}")

    def update_weather(self, s): 
        self.radar.weather = s
        self.log_warning(f"Weather changed to {s}. All vessels advised.")

    def deploy(self):
        v_type = self.rtype.currentText(); armed = False; overload = False
        if v_type == "Naval": armed = (QMessageBox.question(self, 'Armed', "Armed?", QMessageBox.StandardButton.Yes) == QMessageBox.StandardButton.Yes)
        elif v_type == "Tanker": overload = (QMessageBox.question(self, 'Overload', "Overloaded?", QMessageBox.StandardButton.Yes) == QMessageBox.StandardButton.Yes)
        v = {'id': self.rid.text(), 'type': v_type, 'fuel': 100.0, 'status': 'ACTIVE', 'x': random.randint(-80, 80), 'y': random.randint(-80, 80), 'spd': float(self.rspd.text()), 'hdg': float(self.rhdg.text()), 'is_armed': armed, 'overload': overload}
        self.fleet.append(v); prem = InsuranceRiskCalculator.calculate_premium(v); self.log_list.addItem(f"New Log: {v['id']} | Premium: ${prem:,.2f}"); self.refresh_ui()

    def handle_cmd(self, action):
        v = next((x for x in self.fleet if x['id'] == self.target_cb.currentText()), None)
        if v:
            if action == "INITIATE DRONE STRIKE": v['status'] = "UNDER ATTACK"; self.log_warning(f"Drone strike initiated on {v['id']}.")
            elif action == "SIMULATE OIL SPILL":
                if v['type'] == "Tanker": v['spill'] = True; self.log_warning(f"Oil spill detected from {v['id']}.")
                else: QMessageBox.warning(self, "Error", "Only Tankers can spill.")
            elif action == "FORCE ENGINE FAILURE": v['status'] = "ENGINE FAILED"; v['spd'] = 0; self.log_warning(f"Engine failure reported for {v['id']}.")
        self.refresh_ui()

    def refresh_ui(self):
        curr = self.target_cb.currentText(); self.target_cb.clear(); self.target_cb.addItems([v['id'] for v in self.fleet]); self.target_cb.setCurrentText(curr)
        self.table.setRowCount(len(self.fleet)); self.table.setColumnCount(4); self.table.setHorizontalHeaderLabels(["ID", "Status", "Fuel", "SPD"])
        txt = ""
        for i, v in enumerate(self.fleet):
            txt += f"ID: {v['id']} | STATUS: {v['status']}\n"
            data = [v['id'], v['status'], f"{v['fuel']:.1f}%", str(v['spd'])]
            for j, val in enumerate(data): self.table.setItem(i, j, QTableWidgetItem(val))
        self.tech.setText(txt); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for i in reversed(range(self.flay.count())): 
            if self.flay.itemAt(i).widget(): self.flay.itemAt(i).widget().setParent(None)
        self.flay.addWidget(FuelBarGraph(self.fleet))

    def export_data(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export", "", "Text Files (*.txt)")
        if path:
            with open(path, 'w') as f:
                f.write("STRATCOM FLEET STATUS\n" + "="*30 + "\n")
                for v in self.fleet: f.write(f"ID: {v['id']} | Status: {v['status']} | Fuel: {v['fuel']:.1f}%\n")

if __name__ == "__main__":
    app = QApplication(sys.argv); window = StratcomHUD(); window.show(); sys.exit(app.exec())
