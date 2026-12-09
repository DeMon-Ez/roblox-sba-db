import sqlite3
import json
import os
from datetime import date
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

DB_FILE = "roblox_sba.db"


def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    is_new = not os.path.exists(DB_FILE)
    conn = get_db()
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE IF NOT EXISTS Developer (
        DevID TEXT PRIMARY KEY,
        StudioName TEXT NOT NULL,
        ContactEmail TEXT NOT NULL UNIQUE
    );

    CREATE TABLE IF NOT EXISTS Game (
        GameID TEXT PRIMARY KEY,
        DevID TEXT NOT NULL,
        GameTitle TEXT NOT NULL,
        Genre TEXT NOT NULL,
        ReleaseDate TEXT NOT NULL,
        FOREIGN KEY (DevID) REFERENCES Developer(DevID) ON UPDATE CASCADE ON DELETE RESTRICT
    );

    CREATE TABLE IF NOT EXISTS Item (
        ItemID TEXT PRIMARY KEY,
        GameID TEXT NOT NULL,
        ItemName TEXT NOT NULL,
        ItemType TEXT NOT NULL,
        Price INTEGER NOT NULL CHECK (Price >= 0),
        FOREIGN KEY (GameID) REFERENCES Game(GameID) ON UPDATE CASCADE ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS Player (
        PlayerID TEXT PRIMARY KEY,
        Username TEXT NOT NULL UNIQUE,
        JoinDate TEXT NOT NULL,
        RobuxBalance INTEGER NOT NULL DEFAULT 0 CHECK (RobuxBalance >= 0)
    );

    CREATE TABLE IF NOT EXISTS Avatar (
        AvatarID TEXT PRIMARY KEY,
        PlayerID TEXT NOT NULL,
        AvatarName TEXT NOT NULL,
        SkinColor TEXT NOT NULL,
        Scale REAL NOT NULL DEFAULT 1.00,
        FOREIGN KEY (PlayerID) REFERENCES Player(PlayerID) ON UPDATE CASCADE ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS AvatarOutfit (
        OutfitID TEXT PRIMARY KEY,
        AvatarID TEXT NOT NULL,
        ItemID TEXT NOT NULL,
        EquipSlot TEXT NOT NULL,
        FOREIGN KEY (AvatarID) REFERENCES Avatar(AvatarID) ON UPDATE CASCADE ON DELETE CASCADE,
        FOREIGN KEY (ItemID) REFERENCES Item(ItemID) ON UPDATE CASCADE ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS PromoCode (
        CodeID TEXT PRIMARY KEY,
        CodeString TEXT NOT NULL UNIQUE,
        DiscountRate REAL NOT NULL CHECK (DiscountRate > 0 AND DiscountRate <= 1.00)
    );

    CREATE TABLE IF NOT EXISTS "Transaction" (
        TransactionID TEXT PRIMARY KEY,
        PlayerID TEXT NOT NULL,
        ItemID TEXT NOT NULL,
        CodeID TEXT NULL,
        PurchaseDate TEXT NOT NULL,
        Quantity INTEGER NOT NULL DEFAULT 1 CHECK (Quantity > 0),
        FOREIGN KEY (PlayerID) REFERENCES Player(PlayerID) ON UPDATE CASCADE ON DELETE RESTRICT,
        FOREIGN KEY (ItemID) REFERENCES Item(ItemID) ON UPDATE CASCADE ON DELETE RESTRICT,
        FOREIGN KEY (CodeID) REFERENCES PromoCode(CodeID) ON UPDATE CASCADE ON DELETE SET NULL
    );
    """)

    if is_new:
        cur.executescript("""
        INSERT INTO Developer VALUES
        ('D001', 'Starlight Studios', 'contact@starlightrb.com'),
        ('D002', 'PixelForge HK', 'support@pixelforge.hk');

        INSERT INTO Game VALUES
        ('G001', 'D001', 'Blade Legends', 'Action', '2025-05-12'),
        ('G002', 'D002', 'Cyber Tycoon', 'Simulation', '2025-09-20');

        INSERT INTO Item VALUES
        ('I001', 'G001', 'Dragon Katana', 'Weapon', 250),
        ('I002', 'G001', 'Shadow Cape', 'Accessory', 120),
        ('I003', 'G002', 'VIP Auto-Collector', 'GamePass', 400),
        ('I004', 'G002', 'Neon Jetpack', 'Accessory', 300);

        INSERT INTO Player VALUES
        ('P001', 'AlexGamerHK', '2024-01-15', 1500),
        ('P002', 'ChloeBuilds', '2024-06-03', 1200);

        INSERT INTO Avatar VALUES
        ('A001', 'P001', 'Samurai Mode', '#F5CBA7', 1.05),
        ('A002', 'P001', 'Casual Outfit', '#F5CBA7', 1.00),
        ('A003', 'P002', 'Cyber Builder', '#D4A373', 0.95);

        INSERT INTO AvatarOutfit VALUES
        ('O001', 'A001', 'I001', 'Back'),
        ('O002', 'A001', 'I002', 'Shoulders');

        INSERT INTO PromoCode VALUES
        ('C001', 'WELCOME20', 0.20),
        ('C002', 'VIP10', 0.10);

        INSERT INTO "Transaction" VALUES
        ('T001', 'P001', 'I001', 'C001', '2026-01-10', 1),
        ('T002', 'P001', 'I002', NULL, '2026-01-12', 1),
        ('T003', 'P002', 'I003', 'C002', '2026-02-05', 1);
        """)
    conn.commit()
    conn.close()


def next_id(cur, table, col, prefix):
    cur.execute(f'SELECT {col} FROM "{table}" ORDER BY {col} DESC LIMIT 1')
    row = cur.fetchone()
    if not row:
        return f"{prefix}001"
    num = int(row[0][len(prefix):]) + 1
    return f"{prefix}{num:03d}"


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="zh-HK">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Roblox 數據庫管理系統 (ICT SBA)</title>
<style>
  :root {
    --bg: #0f172a; --card: #1e293b; --border: #334155;
    --primary: #3b82f6; --primary-hover: #2563eb;
    --accent: #10b981; --text: #f8fafc; --muted: #94a3b8;
  }
  * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  body { margin: 0; background: var(--bg); color: var(--text); }
  header { background: #020617; padding: 16px 28px; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }
  header h1 { margin: 0; font-size: 1.3rem; color: #60a5fa; }
  .player-bar { display: flex; align-items: center; gap: 10px; background: var(--card); padding: 8px 14px; border-radius: 8px; border: 1px solid var(--border); }
  select, input, button { padding: 8px 12px; border-radius: 6px; border: 1px solid var(--border); background: #0f172a; color: var(--text); font-size: 0.9rem; }
  button { background: var(--primary); border: none; cursor: pointer; font-weight: 600; transition: 0.15s; }
  button:hover { background: var(--primary-hover); }
  button.success { background: var(--accent); color: #022c22; }
  button.danger { background: #ef4444; }
  nav { display: flex; gap: 8px; padding: 14px 28px; background: #111827; border-bottom: 1px solid var(--border); flex-wrap: wrap; }
  nav button { background: transparent; border: 1px solid var(--border); color: var(--muted); }
  nav button.active { background: var(--primary); color: white; border-color: var(--primary); }
  main { padding: 24px 28px; max-width: 1250px; margin: auto; }
  .section { display: none; }
  .section.active { display: block; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(270px, 1fr)); gap: 18px; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 18px; }
  .card h3 { margin: 0 0 8px 0; font-size: 1.1rem; }
  .badge { display: inline-block; padding: 3px 8px; border-radius: 999px; font-size: 0.75rem; background: #334155; color: #cbd5e1; margin-right: 6px; }
  .price { font-size: 1.15rem; font-weight: bold; color: #fbbf24; margin: 10px 0; }
  table { width: 100%; border-collapse: collapse; margin-top: 12px; background: var(--card); border-radius: 8px; overflow: hidden; }
  th, td { padding: 10px 14px; text-align: left; border-bottom: 1px solid var(--border); font-size: 0.9rem; }
  th { background: #020617; color: #93c5fd; }
  .form-row { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 16px; align-items: center; }
  .toast { position: fixed; bottom: 20px; right: 20px; background: var(--accent); color: #022c22; padding: 12px 20px; border-radius: 8px; font-weight: bold; display: none; z-index: 99; }
  .avatar-preview { width: 70px; height: 90px; border-radius: 12px; margin: 10px 0; border: 2px solid #fff; display: flex; align-items: center; justify-content: center; color: #000; font-weight: bold; font-size: 0.75rem; }
</style>
</head>
<body>

<header>
  <h1>🎮 Roblox 虛擬道具與形象管理系統 (8-Entity DB)</h1>
  <div class="player-bar">
    <span>當前玩家 (Player):</span>
    <select id="currentPlayer" onchange="onPlayerChange()"></select>
    <span id="robuxDisplay" style="color:#fbbf24; font-weight:bold;"></span>
  </div>
</header>

<nav>
  <button class="active" onclick="showTab('store', this)">1. 遊戲道具商店 (Item & PromoCode)</button>
  <button onclick="showTab('avatar', this)">2. 自訂虛擬形象 (Avatar & Outfit)</button>
  <button onclick="showTab('reports', this)">3. SBA 統計報表 (SQL Queries)</button>
  <button onclick="showTab('tables', this)">4. 檢視全部 8 張資料表 & SQL 測試</button>
</nav>

<main>
  <!-- TAB 1: STORE -->
  <div id="store" class="section active">
    <div class="form-row">
      <label>篩選遊戲 (Game):</label>
      <select id="gameFilter" onchange="renderStore()"></select>
      <label>輸入優惠碼 (PromoCode，可選):</label>
      <input type="text" id="promoInput" placeholder="例如: WELCOME20 或 VIP10">
    </div>
    <div id="itemGrid" class="grid"></div>
  </div>

  <!-- TAB 2: AVATAR -->
  <div id="avatar" class="section">
    <div class="card" style="margin-bottom:20px;">
      <h3>➕ 建立新虛擬形象 (Create New Avatar)</h3>
      <div class="form-row" style="margin-top:10px;">
        <input type="text" id="newAvatarName" placeholder="形象名稱 (如: Ninja Style)">
        <label>膚色:</label>
        <input type="color" id="newAvatarColor" value="#f5cba7" style="height:36px; padding:2px;">
        <label>體型比例 (Scale):</label>
        <input type="number" id="newAvatarScale" value="1.00" step="0.05" min="0.80" max="1.30" style="width:90px;">
        <button class="success" onclick="createAvatar()">建立形象</button>
      </div>
    </div>

    <div class="card" style="margin-bottom:20px;">
      <h3>👕 為虛擬形象穿戴道具 (Equip Item to AvatarOutfit)</h3>
      <div class="form-row" style="margin-top:10px;">
        <select id="equipAvatarSelect"></select>
        <select id="equipItemSelect"></select>
        <select id="equipSlotSelect">
          <option value="Head">頭部 (Head)</option>
          <option value="Back">背部 (Back)</option>
          <option value="Shoulders">肩部 (Shoulders)</option>
          <option value="Hand">手持 (Hand)</option>
        </select>
        <button onclick="equipItem()">穿戴裝備</button>
      </div>
    </div>

    <div id="avatarGrid" class="grid"></div>
  </div>

  <!-- TAB 3: REPORTS -->
  <div id="reports" class="section">
    <div class="card" style="margin-bottom:20px;">
      <h3>📊 報表 1：開發工作室與遊戲總收益統計 (Developer & Game Revenue)</h3>
      <table id="revenueTable"></table>
    </div>
    <div class="card">
      <h3>🧾 報表 2：所有玩家交易明細與折扣計算 (Transactions + PromoCode)</h3>
      <table id="txTable"></table>
    </div>
  </div>

  <!-- TAB 4: RAW TABLES & SQL -->
  <div id="tables" class="section">
    <div class="card" style="margin-bottom:20px;">
      <h3>💻 自訂 SQL 查詢控制台 (Interactive SELECT Runner)</h3>
      <div class="form-row" style="margin-top:10px;">
        <input type="text" id="sqlInput" style="flex:1;" value="SELECT p.Username, a.AvatarName, i.ItemName, ao.EquipSlot FROM AvatarOutfit ao JOIN Avatar a ON ao.AvatarID = a.AvatarID JOIN Player p ON a.PlayerID = p.PlayerID JOIN Item i ON ao.ItemID = i.ItemID;">
        <button onclick="runCustomSQL()">執行查詢</button>
      </div>
      <div style="overflow-x:auto;"><table id="sqlResultTable"></table></div>
    </div>

    <div class="card">
      <h3>🗄️ 檢視 8 張實體資料表原始數據</h3>
      <div class="form-row" style="margin-top:10px;">
        <select id="tableSelector" onchange="loadRawTable()">
          <option value="Developer">1. Developer (開發工作室)</option>
          <option value="Game">2. Game (遊戲)</option>
          <option value="Item">3. Item (遊戲道具)</option>
          <option value="Player">4. Player (玩家)</option>
          <option value="Avatar">5. Avatar (虛擬形象)</option>
          <option value="AvatarOutfit">6. AvatarOutfit (形象穿搭)</option>
          <option value="PromoCode">7. PromoCode (優惠券)</option>
          <option value="Transaction">8. Transaction (交易紀錄)</option>
        </select>
      </div>
      <div style="overflow-x:auto;"><table id="rawTable"></table></div>
    </div>
  </div>
</main>

<div id="toast" class="toast"></div>

<script>
let state = { players: [], games: [], items: [], avatars: [], outfits: [], revenue: [], transactions: [] };

function notify(msg, isErr = false) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.style.background = isErr ? '#ef4444' : '#10b981';
  t.style.color = isErr ? '#fff' : '#022c22';
  t.style.display = 'block';
  setTimeout(() => t.style.display = 'none', 3000);
}

function showTab(id, btn) {
  document.querySelectorAll('.section').forEach(s => s.classList.remove('active'));
  document.querySelectorAll('nav button').forEach(b => b.classList.remove('active'));
  document.getElementById(id).classList.add('active');
  btn.classList.add('active');
  if (id === 'tables') loadRawTable();
}

async function fetchAll() {
  const res = await fetch('/api/init');
  state = await res.json();

  const pSel = document.getElementById('currentPlayer');
  const prevP = pSel.value;
  pSel.innerHTML = state.players.map(p => `<option value="${p.PlayerID}">${p.Username} (${p.PlayerID})</option>`).join('');
  if (prevP) pSel.value = prevP;

  const gSel = document.getElementById('gameFilter');
  const prevG = gSel.value;
  gSel.innerHTML = `<option value="ALL">全部遊戲 (All Games)</option>` +
    state.games.map(g => `<option value="${g.GameID}">${g.GameTitle} - ${g.StudioName}</option>`).join('');
  if (prevG) gSel.value = prevG;

  onPlayerChange();
  renderStore();
  renderReports();
}

function onPlayerChange() {
  const pid = document.getElementById('currentPlayer').value;
  const player = state.players.find(p => p.PlayerID === pid);
  if (player) {
    document.getElementById('robuxDisplay').textContent = `💰 ${player.RobuxBalance} Robux`;
  }
  renderAvatars();
}

function renderStore() {
  const gFilter = document.getElementById('gameFilter').value;
  const grid = document.getElementById('itemGrid');
  const filtered = gFilter === 'ALL' ? state.items : state.items.filter(i => i.GameID === gFilter);
  grid.innerHTML = filtered.map(item => `
    <div class="card">
      <div><span class="badge">${item.ItemType}</span><span class="badge">${item.GameTitle}</span></div>
      <h3 style="margin-top:10px;">${item.ItemName}</h3>
      <div style="color:var(--muted); font-size:0.85rem;">開發工作室: ${item.StudioName}</div>
      <div class="price">💰 ${item.Price} Robux</div>
      <button onclick="buyItem('${item.ItemID}')">立即購買 (Purchase)</button>
    </div>
  `).join('');
}

async function buyItem(itemId) {
  const playerId = document.getElementById('currentPlayer').value;
  const promoCode = document.getElementById('promoInput').value.trim();
  const res = await fetch('/api/buy', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ playerId, itemId, promoCode })
  });
  const data = await res.json();
  if (!res.ok) return notify(data.error, true);
  notify(data.message);
  fetchAll();
}

function renderAvatars() {
  const pid = document.getElementById('currentPlayer').value;
  const myAvatars = state.avatars.filter(a => a.PlayerID === pid);

  document.getElementById('equipAvatarSelect').innerHTML = myAvatars.map(a =>
    `<option value="${a.AvatarID}">${a.AvatarName} (${a.AvatarID})</option>`
  ).join('');

  document.getElementById('equipItemSelect').innerHTML = state.items.map(i =>
    `<option value="${i.ItemID}">${i.ItemName} (${i.ItemType})</option>`
  ).join('');

  const grid = document.getElementById('avatarGrid');
  grid.innerHTML = myAvatars.map(av => {
    const equipped = state.outfits.filter(o => o.AvatarID === av.AvatarID);
    const outfitHtml = equipped.length
      ? equipped.map(o => `<div style="display:flex; justify-content:space-between; align-items:center; margin-top:6px; background:#0f172a; padding:6px 10px; border-radius:6px;">
          <span>[${o.EquipSlot}] ${o.ItemName}</span>
          <button class="danger" style="padding:3px 8px; font-size:0.75rem;" onclick="unequip('${o.OutfitID}')">卸下</button>
        </div>`).join('')
      : `<div style="color:var(--muted); font-size:0.85rem; margin-top:6px;">尚未穿戴任何道具</div>`;

    return `
      <div class="card">
        <h3>${av.AvatarName} <span class="badge">${av.AvatarID}</span></h3>
        <div class="avatar-preview" style="background:${av.SkinColor}; transform:scale(${Math.min(av.Scale, 1.1)});">
          ${av.Scale}x
        </div>
        <div style="font-size:0.85rem; color:var(--muted);">膚色: ${av.SkinColor} | 比例: ${av.Scale}</div>
        <h4 style="margin:12px 0 4px 0; font-size:0.9rem;">已裝備道具 (AvatarOutfit):</h4>
        ${outfitHtml}
      </div>
    `;
  }).join('');
}

async function createAvatar() {
  const playerId = document.getElementById('currentPlayer').value;
  const avatarName = document.getElementById('newAvatarName').value.trim();
  const skinColor = document.getElementById('newAvatarColor').value;
  const scale = parseFloat(document.getElementById('newAvatarScale').value);
  if (!avatarName) return notify("請輸入虛擬形象名稱", true);

  const res = await fetch('/api/avatar', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ playerId, avatarName, skinColor, scale })
  });
  const data = await res.json();
  if (!res.ok) return notify(data.error, true);
  document.getElementById('newAvatarName').value = '';
  notify(data.message);
  fetchAll();
}

async function equipItem() {
  const avatarId = document.getElementById('equipAvatarSelect').value;
  const itemId = document.getElementById('equipItemSelect').value;
  const equipSlot = document.getElementById('equipSlotSelect').value;
  if (!avatarId) return notify("請先建立虛擬形象", true);

  const res = await fetch('/api/equip', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ avatarId, itemId, equipSlot })
  });
  const data = await res.json();
  if (!res.ok) return notify(data.error, true);
  notify(data.message);
  fetchAll();
}

async function unequip(outfitId) {
  const res = await fetch('/api/unequip', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ outfitId })
  });
  const data = await res.json();
  notify(data.message);
  fetchAll();
}

function renderTableFromRows(tableEl, rows) {
  if (!rows || !rows.length) {
    tableEl.innerHTML = '<tr><td>沒有數據 (No records)</td></tr>';
    return;
  }
  const cols = Object.keys(rows[0]);
  tableEl.innerHTML = `<thead><tr>${cols.map(c => `<th>${c}</th>`).join('')}</tr></thead>` +
    `<tbody>${rows.map(r => `<tr>${cols.map(c => `<td>${r[c] ?? 'NULL'}</td>`).join('')}</tr>`).join('')}</tbody>`;
}

function renderReports() {
  renderTableFromRows(document.getElementById('revenueTable'), state.revenue);
  renderTableFromRows(document.getElementById('txTable'), state.transactions);
}

async function loadRawTable() {
  const name = document.getElementById('tableSelector').value;
  const res = await fetch(`/api/table?name=${encodeURIComponent(name)}`);
  const rows = await res.json();
  renderTableFromRows(document.getElementById('rawTable'), rows);
}

async function runCustomSQL() {
  const sql = document.getElementById('sqlInput').value;
  const res = await fetch('/api/sql', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sql })
  });
  const data = await res.json();
  if (!res.ok) return notify(data.error, true);
  renderTableFromRows(document.getElementById('sqlResultTable'), data.rows);
}

fetchAll();
</script>
</body>
</html>
"""


class RequestHandler(BaseHTTPRequestHandler):
    def send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        conn = get_db()
        cur = conn.cursor()

        if parsed.path == "/api/init":
            players = [dict(r) for r in cur.execute("SELECT * FROM Player").fetchall()]
            games = [dict(r) for r in cur.execute("""
                SELECT g.*, d.StudioName FROM Game g JOIN Developer d ON g.DevID = d.DevID
            """).fetchall()]
            items = [dict(r) for r in cur.execute("""
                SELECT i.*, g.GameTitle, d.StudioName
                FROM Item i
                JOIN Game g ON i.GameID = g.GameID
                JOIN Developer d ON g.DevID = d.DevID
            """).fetchall()]
            avatars = [dict(r) for r in cur.execute("SELECT * FROM Avatar").fetchall()]
            outfits = [dict(r) for r in cur.execute("""
                SELECT ao.*, i.ItemName FROM AvatarOutfit ao JOIN Item i ON ao.ItemID = i.ItemID
            """).fetchall()]
            revenue = [dict(r) for r in cur.execute("""
                SELECT d.StudioName AS 開發工作室, g.GameTitle AS 遊戲名稱,
                       COUNT(t.TransactionID) AS 總銷售次數,
                       COALESCE(SUM(ROUND(i.Price * t.Quantity * (1 - COALESCE(pc.DiscountRate, 0)), 0)), 0) AS 總收益_Robux
                FROM Developer d
                JOIN Game g ON d.DevID = g.DevID
                LEFT JOIN Item i ON g.GameID = i.GameID
                LEFT JOIN "Transaction" t ON i.ItemID = t.ItemID
                LEFT JOIN PromoCode pc ON t.CodeID = pc.CodeID
                GROUP BY d.StudioName, g.GameTitle
            """).fetchall()]
            transactions = [dict(r) for r in cur.execute("""
                SELECT t.TransactionID AS 交易編號, p.Username AS 玩家, i.ItemName AS 道具名稱,
                       i.Price AS 原價, COALESCE(pc.CodeString, '無') AS 優惠碼,
                       ROUND(i.Price * t.Quantity * (1 - COALESCE(pc.DiscountRate, 0)), 0) AS 實付金額,
                       t.PurchaseDate AS 購買日期
                FROM "Transaction" t
                JOIN Player p ON t.PlayerID = p.PlayerID
                JOIN Item i ON t.ItemID = i.ItemID
                LEFT JOIN PromoCode pc ON t.CodeID = pc.CodeID
                ORDER BY t.TransactionID DESC
            """).fetchall()]
            conn.close()
            self.send_json({
                "players": players, "games": games, "items": items,
                "avatars": avatars, "outfits": outfits,
                "revenue": revenue, "transactions": transactions
            })
            return

        if parsed.path == "/api/table":
            qs = parse_qs(parsed.query)
            tname = qs.get("name", [""])[0]
            allowed = {"Developer", "Game", "Item", "Player", "Avatar", "AvatarOutfit", "PromoCode", "Transaction"}
            if tname not in allowed:
                conn.close()
                self.send_json({"error": "Invalid table"}, 400)
                return
            rows = [dict(r) for r in cur.execute(f'SELECT * FROM "{tname}"').fetchall()]
            conn.close()
            self.send_json(rows)
            return

        conn.close()
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        conn = get_db()
        cur = conn.cursor()

        try:
            if self.path == "/api/buy":
                pid = data["playerId"]
                iid = data["itemId"]
                code_str = data.get("promoCode", "").upper()

                player = cur.execute("SELECT * FROM Player WHERE PlayerID = ?", (pid,)).fetchone()
                item = cur.execute("SELECT * FROM Item WHERE ItemID = ?", (iid,)).fetchone()
                if not player or not item:
                    raise ValueError("找不到玩家或道具資料")

                code_id = None
                discount = 0.0
                if code_str:
                    promo = cur.execute("SELECT * FROM PromoCode WHERE UPPER(CodeString) = ?", (code_str,)).fetchone()
                    if not promo:
                        raise ValueError(f"無效的優惠碼: {code_str}")
                    code_id = promo["CodeID"]
                    discount = promo["DiscountRate"]

                final_price = int(round(item["Price"] * (1 - discount)))
                if player["RobuxBalance"] < final_price:
                    raise ValueError(f"Robux 餘額不足！需要 {final_price} Robux，目前只有 {player['RobuxBalance']} Robux。")

                tx_id = next_id(cur, "Transaction", "TransactionID", "T")
                cur.execute("UPDATE Player SET RobuxBalance = RobuxBalance - ? WHERE PlayerID = ?", (final_price, pid))
                cur.execute(
                    'INSERT INTO "Transaction" VALUES (?, ?, ?, ?, ?, ?)',
                    (tx_id, pid, iid, code_id, date.today().isoformat(), 1)
                )
                conn.commit()
                self.send_json({"message": f"購買成功！交易編號 {tx_id}（實付 {final_price} Robux）"})

            elif self.path == "/api/avatar":
                av_id = next_id(cur, "Avatar", "AvatarID", "A")
                cur.execute(
                    "INSERT INTO Avatar VALUES (?, ?, ?, ?, ?)",
                    (av_id, data["playerId"], data["avatarName"], data["skinColor"], data["scale"])
                )
                conn.commit()
                self.send_json({"message": f"已建立新虛擬形象 {data['avatarName']} ({av_id})！"})

            elif self.path == "/api/equip":
                out_id = next_id(cur, "AvatarOutfit", "OutfitID", "O")
                cur.execute(
                    "INSERT INTO AvatarOutfit VALUES (?, ?, ?, ?)",
                    (out_id, data["avatarId"], data["itemId"], data["equipSlot"])
                )
                conn.commit()
                self.send_json({"message": f"裝備穿戴成功 ({out_id})！"})

            elif self.path == "/api/unequip":
                cur.execute("DELETE FROM AvatarOutfit WHERE OutfitID = ?", (data["outfitId"],))
                conn.commit()
                self.send_json({"message": "已卸下裝備！"})

            elif self.path == "/api/sql":
                sql = data.get("sql", "").strip()
                if not sql.upper().startswith("SELECT"):
                    raise ValueError("為確保資料庫安全，此控制台只允許執行 SELECT 查詢語句。")
                rows = [dict(r) for r in cur.execute(sql).fetchall()]
                self.send_json({"rows": rows})

            else:
                self.send_response(404)
                self.end_headers()
        except Exception as e:
            conn.rollback()
            self.send_json({"error": str(e)}, 400)
        finally:
            conn.close()


if __name__ == "__main__":
    init_db()
    server = HTTPServer(("127.0.0.1", 8000), RequestHandler)
    print("Roblox SBA 網站已啟動！請在瀏覽器開啟: http://127.0.0.1:8000")
    server.serve_forever()
