from fastapi import FastAPI, Form, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
import sqlite3
import os
import json
from datetime import datetime

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

os.makedirs("database", exist_ok=True)
os.makedirs("uploads/fiyat_listeleri", exist_ok=True)
os.makedirs("uploads/musteriler", exist_ok=True)

def get_db():
    conn = sqlite3.connect("database/sistem.db")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    # Markalar - Fiyat listeleri ve iskontolar burada
    conn.execute("""CREATE TABLE IF NOT EXISTS markalar (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ad TEXT NOT NULL,
        alis_iskonto REAL DEFAULT 0,
        kar_marji REAL DEFAULT 0,
        fiyat_listesi_dosya TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""")
    
    # Ürünler - Her markanın ürünleri
    conn.execute("""CREATE TABLE IF NOT EXISTS urunler (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        marka_id INTEGER,
        urun_kodu TEXT,
        urun_adi TEXT NOT NULL,
        birim TEXT DEFAULT 'Adet',
        liste_fiyat REAL DEFAULT 0,
        alis_fiyat REAL DEFAULT 0,
        satis_fiyat REAL DEFAULT 0,
        FOREIGN KEY (marka_id) REFERENCES markalar(id)
    )""")
    
    # Teklif Talepleri - Müşteriden gelenler
    conn.execute("""CREATE TABLE IF NOT EXISTS teklif_talepleri (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        musteri_adi TEXT NOT NULL,
        firma TEXT,
        email TEXT,
        telefon TEXT,
        adres TEXT,
        pdf_dosya TEXT,
        notlar TEXT,
        durum TEXT DEFAULT 'bekliyor',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""")
    
    # Gönderilen Teklifler - Admin'in hazırladığı teklifler
    conn.execute("""CREATE TABLE IF NOT EXISTS teklifler (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        teklif_no TEXT UNIQUE,
        talep_id INTEGER,
        musteri_adi TEXT,
        firma TEXT,
        email TEXT,
        telefon TEXT,
        urunler_json TEXT,
        fiyatsiz_urunler_json TEXT,
        ara_toplam REAL DEFAULT 0,
        kdv_oran REAL DEFAULT 20,
        kdv_tutar REAL DEFAULT 0,
        genel_toplam REAL DEFAULT 0,
        gecerlilik_gun INTEGER DEFAULT 15,
        durum TEXT DEFAULT 'hazirlandi',
        gonderildi_mi INTEGER DEFAULT 0,
        gonderim_tarihi DATETIME,
        notlar TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (talep_id) REFERENCES teklif_talepleri(id)
    )""")
    
    # Ayarlar
    conn.execute("""CREATE TABLE IF NOT EXISTS ayarlar (
        anahtar TEXT PRIMARY KEY,
        deger TEXT
    )""")
    
    # Varsayılan ayarlar
    defaults = [
        ('firma_adi', 'Şahin Yatırım'),
        ('firma_adres', 'Sancak, Trabzon Cd. No:211 D:36, 61220 Yomra/Trabzon'),
        ('firma_tel', '+90 552 214 4888'),
        ('firma_email', 'info@sahinyatirim.com'),
        ('kdv_oran', '20'),
        ('teklif_gecerlilik', '15')
    ]
    for k, v in defaults:
        conn.execute("INSERT OR IGNORE INTO ayarlar (anahtar, deger) VALUES (?, ?)", (k, v))
    
    conn.commit()
    conn.close()

init_db()

# ==================== MÜŞTERI SAYFASI ====================
MUSTERI_HTML = """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Teklif Talebi - Şahin Yatırım</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Segoe UI',Arial,sans-serif;background:linear-gradient(135deg,#1e3a5f 0%,#2d5a87 100%);min-height:100vh;padding:20px}
.container{max-width:600px;margin:0 auto}
.header{text-align:center;color:white;margin-bottom:30px}
.header h1{font-size:2.5em;margin-bottom:10px}
.header p{opacity:0.9}
.card{background:white;border-radius:20px;padding:40px;box-shadow:0 20px 60px rgba(0,0,0,0.3)}
.form-group{margin-bottom:20px}
.form-group label{display:block;margin-bottom:8px;font-weight:600;color:#1e3a5f}
.form-group label span{color:#e74c3c}
.form-control{width:100%;padding:14px;border:2px solid #e0e0e0;border-radius:10px;font-size:16px;transition:border-color 0.3s}
.form-control:focus{outline:none;border-color:#f39c12}
textarea.form-control{resize:vertical;min-height:100px}
.file-upload{border:2px dashed #e0e0e0;border-radius:10px;padding:30px;text-align:center;cursor:pointer;transition:all 0.3s}
.file-upload:hover{border-color:#f39c12;background:#fff9e6}
.file-upload i{font-size:40px;color:#f39c12;margin-bottom:10px}
.file-upload p{color:#666}
.file-upload.has-file{border-color:#27ae60;background:#e8f8f0}
.btn{width:100%;padding:16px;background:linear-gradient(135deg,#f39c12,#e67e22);color:white;border:none;border-radius:10px;font-size:18px;font-weight:600;cursor:pointer;transition:transform 0.2s}
.btn:hover{transform:translateY(-2px)}
.success{display:none;text-align:center;padding:40px}
.success i{font-size:80px;color:#27ae60;margin-bottom:20px}
.success h2{color:#1e3a5f;margin-bottom:10px}
.footer{text-align:center;color:white;margin-top:30px;opacity:0.9}
.footer p{margin:5px 0}
</style>
</head>
<body>
<div class="container">
<div class="header">
<h1>🏗️ ŞAHİN YATIRIM</h1>
<p>B2B Tesisat & İnşaat Malzemeleri</p>
</div>
<div class="card">
<div id="formDiv">
<h2 style="color:#1e3a5f;margin-bottom:25px;text-align:center">Teklif Talebi Formu</h2>
<form id="talepForm">
<div class="form-group">
<label>Ad Soyad <span>*</span></label>
<input type="text" class="form-control" id="ad" required>
</div>
<div class="form-group">
<label>Firma Adı</label>
<input type="text" class="form-control" id="firma">
</div>
<div class="form-group">
<label>E-posta <span>*</span></label>
<input type="email" class="form-control" id="email" required>
</div>
<div class="form-group">
<label>Telefon <span>*</span></label>
<input type="tel" class="form-control" id="tel" required>
</div>
<div class="form-group">
<label>Adres</label>
<textarea class="form-control" id="adres" rows="2"></textarea>
</div>
<div class="form-group">
<label>Ürün Listesi (PDF/Excel)</label>
<div class="file-upload" id="fileUpload" onclick="document.getElementById('dosya').click()">
<div style="font-size:40px;margin-bottom:10px">📄</div>
<p id="fileName">Dosya seçmek için tıklayın</p>
</div>
<input type="file" id="dosya" accept=".pdf,.xlsx,.xls" style="display:none" onchange="dosyaSec(this)">
</div>
<div class="form-group">
<label>Notlar / Özel İstekler</label>
<textarea class="form-control" id="notlar" rows="3" placeholder="Varsa özel isteklerinizi yazın..."></textarea>
</div>
<button type="submit" class="btn">📤 Teklif Talebi Gönder</button>
</form>
</div>
<div class="success" id="success">
<div style="font-size:80px;margin-bottom:20px">✅</div>
<h2>Talebiniz Alındı!</h2>
<p style="color:#666;margin-top:15px">En kısa sürede size dönüş yapılacaktır.</p>
<p style="color:#666;margin-top:10px">Teklif numaranız: <strong id="teklifNo"></strong></p>
</div>
</div>
<div class="footer">
<p>📍 Sancak, Trabzon Cd. No:211 D:36, 61220 Yomra/Trabzon</p>
<p>📞 +90 552 214 4888 | ✉️ info@sahinyatirim.com</p>
</div>
</div>
<script>
function dosyaSec(input){
if(input.files[0]){
document.getElementById('fileName').textContent=input.files[0].name;
document.getElementById('fileUpload').classList.add('has-file');
}
}
document.getElementById('talepForm').onsubmit=async function(e){
e.preventDefault();
const fd=new FormData();
fd.append('ad',document.getElementById('ad').value);
fd.append('firma',document.getElementById('firma').value);
fd.append('email',document.getElementById('email').value);
fd.append('tel',document.getElementById('tel').value);
fd.append('adres',document.getElementById('adres').value);
fd.append('notlar',document.getElementById('notlar').value);
if(document.getElementById('dosya').files[0])fd.append('dosya',document.getElementById('dosya').files[0]);
try{
const r=await fetch('/api/talep',{method:'POST',body:fd});
const d=await r.json();
if(r.ok){
document.getElementById('formDiv').style.display='none';
document.getElementById('success').style.display='block';
document.getElementById('teklifNo').textContent=d.talep_no;
}else alert('Hata: '+d.detail);
}catch(err){alert('Bağlantı hatası!');}
};
</script>
</body>
</html>"""

# ==================== ADMIN SAYFASI ====================
ADMIN_HTML = """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Admin Panel - Şahin Yatırım</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Segoe UI',Arial,sans-serif;background:#f0f2f5}
.login-page{min-height:100vh;display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,#1e3a5f,#0d1b2a)}
.login-box{background:white;padding:40px;border-radius:20px;width:380px;box-shadow:0 20px 60px rgba(0,0,0,0.3)}
.login-box h2{text-align:center;color:#1e3a5f;margin-bottom:30px}
.login-box input{width:100%;padding:14px;margin-bottom:15px;border:2px solid #e0e0e0;border-radius:10px;font-size:16px}
.login-box button{width:100%;padding:14px;background:#f39c12;color:white;border:none;border-radius:10px;font-size:16px;cursor:pointer}
.admin-page{display:none}
.sidebar{position:fixed;left:0;top:0;width:250px;height:100vh;background:linear-gradient(180deg,#1e3a5f,#0d1b2a);color:white;padding:20px}
.sidebar h2{padding-bottom:20px;border-bottom:2px solid #f39c12;margin-bottom:20px}
.nav-item{display:block;padding:14px 20px;color:rgba(255,255,255,0.8);text-decoration:none;border-radius:10px;margin-bottom:5px;cursor:pointer}
.nav-item:hover,.nav-item.active{background:rgba(255,255,255,0.1);color:white}
.nav-item.active{background:#f39c12}
.main{margin-left:250px;padding:30px}
.header{display:flex;justify-content:space-between;align-items:center;margin-bottom:30px}
.header h1{color:#1e3a5f}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:20px;margin-bottom:30px}
.stat-card{padding:25px;border-radius:15px;color:white}
.stat-card h3{font-size:32px;margin-bottom:5px}
.stat-card.blue{background:linear-gradient(135deg,#3498db,#2980b9)}
.stat-card.orange{background:linear-gradient(135deg,#f39c12,#e67e22)}
.stat-card.green{background:linear-gradient(135deg,#27ae60,#1e8449)}
.stat-card.red{background:linear-gradient(135deg,#e74c3c,#c0392b)}
.card{background:white;border-radius:15px;padding:25px;box-shadow:0 5px 20px rgba(0,0,0,0.08);margin-bottom:20px}
.card h3{color:#1e3a5f;margin-bottom:20px;padding-bottom:15px;border-bottom:2px solid #f0f2f5}
table{width:100%;border-collapse:collapse}
th,td{padding:14px;text-align:left;border-bottom:1px solid #f0f2f5}
th{background:#f8f9fa;font-weight:600;color:#1e3a5f}
.badge{padding:6px 12px;border-radius:20px;font-size:12px;font-weight:600}
.badge.bekliyor{background:#fff3cd;color:#856404}
.badge.hazirlandi{background:#cce5ff;color:#004085}
.badge.gonderildi{background:#d4edda;color:#155724}
.btn{padding:10px 20px;border:none;border-radius:8px;cursor:pointer;font-size:14px;font-weight:600;transition:all 0.2s}
.btn-primary{background:#3498db;color:white}
.btn-success{background:#27ae60;color:white}
.btn-warning{background:#f39c12;color:white}
.btn-danger{background:#e74c3c;color:white}
.btn-sm{padding:6px 12px;font-size:12px}
.btn:hover{transform:translateY(-2px);box-shadow:0 5px 15px rgba(0,0,0,0.2)}
.section{display:none}
.section.active{display:block}
.modal{display:none;position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);align-items:center;justify-content:center;z-index:1000}
.modal.show{display:flex}
.modal-content{background:white;border-radius:15px;padding:30px;width:500px;max-width:90%;max-height:90vh;overflow-y:auto}
.modal-content h3{margin-bottom:20px;color:#1e3a5f}
.form-group{margin-bottom:20px}
.form-group label{display:block;margin-bottom:8px;font-weight:600;color:#333}
.form-control{width:100%;padding:12px;border:2px solid #e0e0e0;border-radius:8px;font-size:14px}
.form-control:focus{outline:none;border-color:#3498db}
.alert{padding:15px 20px;border-radius:10px;margin-bottom:20px}
.alert-warning{background:#fff3cd;color:#856404;border-left:4px solid #f39c12}
.detail-row{display:flex;padding:10px 0;border-bottom:1px solid #f0f2f5}
.detail-row label{width:150px;font-weight:600;color:#666}
.detail-row span{flex:1;color:#333}
</style>
</head>
<body>
<!-- LOGIN -->
<div class="login-page" id="loginPage">
<div class="login-box">
<h2>🔐 Admin Girişi</h2>
<input type="text" id="user" placeholder="Kullanıcı Adı" value="admin">
<input type="password" id="pass" placeholder="Şifre" value="admin123">
<button onclick="giris()">Giriş Yap</button>
</div>
</div>

<!-- ADMIN -->
<div class="admin-page" id="adminPage">
<div class="sidebar">
<h2>🏗️ ŞAHİN YATIRIM</h2>
<a class="nav-item active" onclick="sayfa('dashboard',this)">📊 Dashboard</a>
<a class="nav-item" onclick="sayfa('talepler',this)">📥 Gelen Talepler</a>
<a class="nav-item" onclick="sayfa('teklifler',this)">📋 Gönderilen Teklifler</a>
<a class="nav-item" onclick="sayfa('markalar',this)">🏷️ Markalar & İskonto</a>
<a class="nav-item" onclick="sayfa('urunler',this)">📦 Ürünler & Fiyatlar</a>
<a class="nav-item" onclick="sayfa('ayarlar',this)">⚙️ Ayarlar</a>
<a class="nav-item" onclick="cikis()" style="margin-top:auto;position:absolute;bottom:20px">🚪 Çıkış</a>
</div>

<div class="main">
<!-- DASHBOARD -->
<div class="section active" id="sec-dashboard">
<div class="header"><h1>📊 Dashboard</h1></div>
<div class="stats">
<div class="stat-card orange"><h3 id="stBekleyen">0</h3><p>Bekleyen Talep</p></div>
<div class="stat-card blue"><h3 id="stTeklif">0</h3><p>Gönderilen Teklif</p></div>
<div class="stat-card green"><h3 id="stMarka">0</h3><p>Marka</p></div>
<div class="stat-card red"><h3 id="stUrun">0</h3><p>Ürün</p></div>
</div>
<div class="card">
<h3>⏳ Son Bekleyen Talepler</h3>
<table>
<thead><tr><th>Tarih</th><th>Müşteri</th><th>Firma</th><th>Telefon</th><th>İşlem</th></tr></thead>
<tbody id="sonTalepler"></tbody>
</table>
</div>
</div>

<!-- GELEN TALEPLER -->
<div class="section" id="sec-talepler">
<div class="header"><h1>📥 Gelen Talepler</h1></div>
<div class="card">
<table>
<thead><tr><th>No</th><th>Tarih</th><th>Müşteri</th><th>Firma</th><th>E-posta</th><th>Telefon</th><th>Durum</th><th>İşlem</th></tr></thead>
<tbody id="taleplerTablo"></tbody>
</table>
</div>
</div>

<!-- GÖNDERİLEN TEKLİFLER -->
<div class="section" id="sec-teklifler">
<div class="header"><h1>📋 Gönderilen Teklifler</h1></div>
<div class="card">
<table>
<thead><tr><th>Teklif No</th><th>Tarih</th><th>Müşteri</th><th>Toplam</th><th>Durum</th><th>İşlem</th></tr></thead>
<tbody id="tekliflerTablo"></tbody>
</table>
</div>
</div>

<!-- MARKALAR -->
<div class="section" id="sec-markalar">
<div class="header">
<h1>🏷️ Markalar & İskonto Oranları</h1>
<button class="btn btn-primary" onclick="markaModal()">+ Yeni Marka Ekle</button>
</div>
<div class="alert alert-warning">
⚠️ Her marka için <strong>Alış İskontosu</strong> ve <strong>Kar Marjı</strong> belirleyin. Fiyat listesi yükleyerek ürünleri ekleyin.
</div>
<div class="card">
<table>
<thead><tr><th>Marka Adı</th><th>Alış İskontosu (%)</th><th>Kar Marjı (%)</th><th>Ürün Sayısı</th><th>Fiyat Listesi</th><th>İşlem</th></tr></thead>
<tbody id="markalarTablo"></tbody>
</table>
</div>
</div>

<!-- ÜRÜNLER -->
<div class="section" id="sec-urunler">
<div class="header">
<h1>📦 Ürünler & Fiyatlar</h1>
<button class="btn btn-primary" onclick="urunModal()">+ Manuel Ürün Ekle</button>
</div>
<div class="card">
<div style="margin-bottom:20px">
<input type="text" class="form-control" id="urunAra" placeholder="Ürün ara..." style="max-width:300px" onkeyup="urunleriYukle()">
</div>
<table>
<thead><tr><th>Ürün Kodu</th><th>Ürün Adı</th><th>Marka</th><th>Liste Fiyatı</th><th>Alış Fiyatı</th><th>Satış Fiyatı</th><th>İşlem</th></tr></thead>
<tbody id="urunlerTablo"></tbody>
</table>
</div>
</div>

<!-- AYARLAR -->
<div class="section" id="sec-ayarlar">
<div class="header"><h1>⚙️ Ayarlar</h1></div>
<div class="card">
<h3>Firma Bilgileri</h3>
<div class="form-group">
<label>Firma Adı</label>
<input type="text" class="form-control" id="ayarFirmaAdi">
</div>
<div class="form-group">
<label>Adres</label>
<textarea class="form-control" id="ayarAdres" rows="2"></textarea>
</div>
<div class="form-group">
<label>Telefon</label>
<input type="text" class="form-control" id="ayarTel">
</div>
<div class="form-group">
<label>E-posta</label>
<input type="email" class="form-control" id="ayarEmail">
</div>
<div class="form-group">
<label>KDV Oranı (%)</label>
<input type="number" class="form-control" id="ayarKdv" value="20">
</div>
<div class="form-group">
<label>Teklif Geçerlilik Süresi (Gün)</label>
<input type="number" class="form-control" id="ayarGecerlilik" value="15">
</div>
<button class="btn btn-success" onclick="ayarlariKaydet()">💾 Kaydet</button>
</div>
</div>
</div>
</div>

<!-- MODALS -->
<div class="modal" id="markaModalDiv">
<div class="modal-content">
<h3 id="markaModalBaslik">Yeni Marka Ekle</h3>
<input type="hidden" id="markaId">
<div class="form-group">
<label>Marka Adı</label>
<input type="text" class="form-control" id="markaAdi">
</div>
<div class="form-group">
<label>Alış İskontosu (%)</label>
<input type="number" class="form-control" id="markaIskonto" value="0">
<small style="color:#666">Liste fiyatı üzerinden yapılacak iskonto</small>
</div>
<div class="form-group">
<label>Kar Marjı (%)</label>
<input type="number" class="form-control" id="markaKar" value="0">
<small style="color:#666">Alış fiyatı üzerinden eklenecek kar</small>
</div>
<div class="form-group">
<label>Fiyat Listesi (Excel)</label>
<input type="file" class="form-control" id="markaFiyatListesi" accept=".xlsx,.xls,.csv">
<small style="color:#666">Ürün Kodu, Ürün Adı, Birim, Fiyat sütunları olmalı</small>
</div>
<div style="display:flex;gap:10px;margin-top:20px">
<button class="btn btn-success" onclick="markaKaydet()">💾 Kaydet</button>
<button class="btn btn-danger" onclick="modalKapat('markaModalDiv')">İptal</button>
</div>
</div>
</div>

<div class="modal" id="talepDetayModal">
<div class="modal-content" style="width:600px">
<h3>📋 Talep Detayı</h3>
<div id="talepDetayIcerik"></div>
<div style="display:flex;gap:10px;margin-top:20px">
<button class="btn btn-success" onclick="teklifHazirla()">📝 Teklif Hazırla</button>
<button class="btn btn-danger" onclick="modalKapat('talepDetayModal')">Kapat</button>
</div>
</div>
</div>

<div class="modal" id="urunModalDiv">
<div class="modal-content">
<h3>Yeni Ürün Ekle</h3>
<div class="form-group">
<label>Marka</label>
<select class="form-control" id="urunMarka"></select>
</div>
<div class="form-group">
<label>Ürün Kodu</label>
<input type="text" class="form-control" id="urunKodu">
</div>
<div class="form-group">
<label>Ürün Adı</label>
<input type="text" class="form-control" id="urunAdi">
</div>
<div class="form-group">
<label>Birim</label>
<input type="text" class="form-control" id="urunBirim" value="Adet">
</div>
<div class="form-group">
<label>Liste Fiyatı (TL)</label>
<input type="number" class="form-control" id="urunFiyat" step="0.01">
</div>
<div style="display:flex;gap:10px;margin-top:20px">
<button class="btn btn-success" onclick="urunKaydet()">💾 Kaydet</button>
<button class="btn btn-danger" onclick="modalKapat('urunModalDiv')">İptal</button>
</div>
</div>
</div>

<script>
let seciliTalep=null;

function giris(){
if(document.getElementById('user').value=='admin'&&document.getElementById('pass').value=='admin123'){
document.getElementById('loginPage').style.display='none';
document.getElementById('adminPage').style.display='block';
yukle();
}else alert('Hatalı giriş!');
}

function cikis(){
document.getElementById('adminPage').style.display='none';
document.getElementById('loginPage').style.display='flex';
}

function sayfa(id,el){
document.querySelectorAll('.section').forEach(s=>s.classList.remove('active'));
document.getElementById('sec-'+id).classList.add('active');
document.querySelectorAll('.nav-item').forEach(n=>n.classList.remove('active'));
el.classList.add('active');
yukle();
}

async function yukle(){
const [talepler,teklifler,markalar,urunler]=await Promise.all([
fetch('/api/talepler').then(r=>r.json()),
fetch('/api/teklifler').then(r=>r.json()),
fetch('/api/markalar').then(r=>r.json()),
fetch('/api/urunler').then(r=>r.json())
]);

const bekleyen=talepler.filter(t=>t.durum=='bekliyor');
document.getElementById('stBekleyen').textContent=bekleyen.length;
document.getElementById('stTeklif').textContent=teklifler.length;
document.getElementById('stMarka').textContent=markalar.length;
document.getElementById('stUrun').textContent=urunler.length;

// Son talepler
document.getElementById('sonTalepler').innerHTML=bekleyen.slice(0,5).map(t=>`
<tr>
<td>${t.created_at||'-'}</td>
<td>${t.musteri_adi}</td>
<td>${t.firma||'-'}</td>
<td>${t.telefon}</td>
<td><button class="btn btn-sm btn-primary" onclick="talepDetay(${t.id})">İncele</button></td>
</tr>`).join('')||'<tr><td colspan="5" style="text-align:center;color:#666">Bekleyen talep yok</td></tr>';

// Talepler tablosu
document.getElementById('taleplerTablo').innerHTML=talepler.map(t=>`
<tr>
<td>#${t.id}</td>
<td>${t.created_at||'-'}</td>
<td>${t.musteri_adi}</td>
<td>${t.firma||'-'}</td>
<td>${t.email}</td>
<td>${t.telefon}</td>
<td><span class="badge ${t.durum}">${t.durum=='bekliyor'?'Bekliyor':'İşlendi'}</span></td>
<td><button class="btn btn-sm btn-primary" onclick="talepDetay(${t.id})">Detay</button></td>
</tr>`).join('');

// Teklifler tablosu
document.getElementById('tekliflerTablo').innerHTML=teklifler.map(t=>`
<tr>
<td>${t.teklif_no}</td>
<td>${t.created_at||'-'}</td>
<td>${t.musteri_adi}</td>
<td>${Number(t.genel_toplam).toLocaleString('tr-TR')} TL</td>
<td><span class="badge ${t.durum}">${t.durum=='gonderildi'?'Gönderildi':'Hazırlandı'}</span></td>
<td>
<button class="btn btn-sm btn-success" onclick="teklifGonder(${t.id})">📧 Gönder</button>
</td>
</tr>`).join('')||'<tr><td colspan="6" style="text-align:center;color:#666">Henüz teklif yok</td></tr>';

// Markalar tablosu
document.getElementById('markalarTablo').innerHTML=markalar.map(m=>`
<tr>
<td><strong>${m.ad}</strong></td>
<td>%${m.alis_iskonto}</td>
<td>%${m.kar_marji}</td>
<td>${urunler.filter(u=>u.marka_id==m.id).length}</td>
<td>${m.fiyat_listesi_dosya?'<span style="color:green">✓ Yüklü</span>':'<span style="color:#999">-</span>'}</td>
<td>
<button class="btn btn-sm btn-warning" onclick="markaDuzenle(${m.id})">Düzenle</button>
<button class="btn btn-sm btn-danger" onclick="markaSil(${m.id})">Sil</button>
</td>
</tr>`).join('');

// Ürünler tablosu
urunleriYukle();

// Marka select
document.getElementById('urunMarka').innerHTML='<option value="">Marka Seçin</option>'+markalar.map(m=>`<option value="${m.id}">${m.ad}</option>`).join('');

// Ayarlar
ayarlariYukle();
}

async function urunleriYukle(){
const ara=document.getElementById('urunAra').value.toLowerCase();
const urunler=await fetch('/api/urunler').then(r=>r.json());
const markalar=await fetch('/api/markalar').then(r=>r.json());
const markaMap={};markalar.forEach(m=>markaMap[m.id]=m.ad);

const filtered=ara?urunler.filter(u=>u.urun_adi.toLowerCase().includes(ara)||u.urun_kodu?.toLowerCase().includes(ara)):urunler;

document.getElementById('urunlerTablo').innerHTML=filtered.slice(0,100).map(u=>`
<tr>
<td>${u.urun_kodu||'-'}</td>
<td>${u.urun_adi}</td>
<td>${markaMap[u.marka_id]||'-'}</td>
<td>${Number(u.liste_fiyat).toLocaleString('tr-TR')} TL</td>
<td>${Number(u.alis_fiyat).toLocaleString('tr-TR')} TL</td>
<td><strong>${Number(u.satis_fiyat).toLocaleString('tr-TR')} TL</strong></td>
<td><button class="btn btn-sm btn-danger" onclick="urunSil(${u.id})">Sil</button></td>
</tr>`).join('')||'<tr><td colspan="7" style="text-align:center;color:#666">Ürün bulunamadı</td></tr>';
}

function markaModal(){
document.getElementById('markaModalBaslik').textContent='Yeni Marka Ekle';
document.getElementById('markaId').value='';
document.getElementById('markaAdi').value='';
document.getElementById('markaIskonto').value='0';
document.getElementById('markaKar').value='0';
document.getElementById('markaModalDiv').classList.add('show');
}

async function markaDuzenle(id){
const m=await fetch('/api/marka/'+id).then(r=>r.json());
document.getElementById('markaModalBaslik').textContent='Marka Düzenle';
document.getElementById('markaId').value=m.id;
document.getElementById('markaAdi').value=m.ad;
document.getElementById('markaIskonto').value=m.alis_iskonto;
document.getElementById('markaKar').value=m.kar_marji;
document.getElementById('markaModalDiv').classList.add('show');
}

async function markaKaydet(){
const fd=new FormData();
fd.append('ad',document.getElementById('markaAdi').value);
fd.append('alis_iskonto',document.getElementById('markaIskonto').value);
fd.append('kar_marji',document.getElementById('markaKar').value);
const dosya=document.getElementById('markaFiyatListesi').files[0];
if(dosya)fd.append('fiyat_listesi',dosya);
const id=document.getElementById('markaId').value;
const url=id?'/api/marka/'+id:'/api/marka';
await fetch(url,{method:'POST',body:fd});
modalKapat('markaModalDiv');
yukle();
}

async function markaSil(id){
if(confirm('Bu markayı ve tüm ürünlerini silmek istediğinize emin misiniz?')){
await fetch('/api/marka/'+id,{method:'DELETE'});
yukle();
}
}

async function talepDetay(id){
seciliTalep=await fetch('/api/talep/'+id).then(r=>r.json());
document.getElementById('talepDetayIcerik').innerHTML=`
<div class="detail-row"><label>Müşteri:</label><span>${seciliTalep.musteri_adi}</span></div>
<div class="detail-row"><label>Firma:</label><span>${seciliTalep.firma||'-'}</span></div>
<div class="detail-row"><label>E-posta:</label><span>${seciliTalep.email}</span></div>
<div class="detail-row"><label>Telefon:</label><span>${seciliTalep.telefon}</span></div>
<div class="detail-row"><label>Adres:</label><span>${seciliTalep.adres||'-'}</span></div>
<div class="detail-row"><label>Notlar:</label><span>${seciliTalep.notlar||'-'}</span></div>
<div class="detail-row"><label>Dosya:</label><span>${seciliTalep.pdf_dosya?'<a href="/uploads/musteriler/'+seciliTalep.pdf_dosya+'" target="_blank">📎 İndir</a>':'Yok'}</span></div>
<div class="detail-row"><label>Tarih:</label><span>${seciliTalep.created_at}</span></div>
`;
document.getElementById('talepDetayModal').classList.add('show');
}

async function teklifHazirla(){
if(!seciliTalep)return;
const r=await fetch('/api/teklif-olustur',{
method:'POST',
headers:{'Content-Type':'application/json'},
body:JSON.stringify({talep_id:seciliTalep.id})
});
const d=await r.json();
alert('Teklif oluşturuldu: '+d.teklif_no);
modalKapat('talepDetayModal');
yukle();
}

async function teklifGonder(id){
if(confirm('Teklifi müşteriye e-posta ile göndermek istiyor musunuz?')){
await fetch('/api/teklif/'+id+'/gonder',{method:'POST'});
alert('Teklif gönderildi!');
yukle();
}
}

function urunModal(){
document.getElementById('urunModalDiv').classList.add('show');
}

async function urunKaydet(){
const data={
marka_id:document.getElementById('urunMarka').value,
urun_kodu:document.getElementById('urunKodu').value,
urun_adi:document.getElementById('urunAdi').value,
birim:document.getElementById('urunBirim').value,
liste_fiyat:document.getElementById('urunFiyat').value
};
await fetch('/api/urun',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
modalKapat('urunModalDiv');
yukle();
}

async function urunSil(id){
if(confirm('Bu ürünü silmek istediğinize emin misiniz?')){
await fetch('/api/urun/'+id,{method:'DELETE'});
yukle();
}
}

async function ayarlariYukle(){
const a=await fetch('/api/ayarlar').then(r=>r.json());
document.getElementById('ayarFirmaAdi').value=a.firma_adi||'';
document.getElementById('ayarAdres').value=a.firma_adres||'';
document.getElementById('ayarTel').value=a.firma_tel||'';
document.getElementById('ayarEmail').value=a.firma_email||'';
document.getElementById('ayarKdv').value=a.kdv_oran||20;
document.getElementById('ayarGecerlilik').value=a.teklif_gecerlilik||15;
}

async function ayarlariKaydet(){
await fetch('/api/ayarlar',{
method:'POST',
headers:{'Content-Type':'application/json'},
body:JSON.stringify({
firma_adi:document.getElementById('ayarFirmaAdi').value,
firma_adres:document.getElementById('ayarAdres').value,
firma_tel:document.getElementById('ayarTel').value,
firma_email:document.getElementById('ayarEmail').value,
kdv_oran:document.getElementById('ayarKdv').value,
teklif_gecerlilik:document.getElementById('ayarGecerlilik').value
})
});
alert('Ayarlar kaydedildi!');
}

function modalKapat(id){document.getElementById(id).classList.remove('show');}
</script>
</body>
</html>"""

# ==================== API ENDPOINTS ====================

@app.get("/", response_class=HTMLResponse)
def anasayfa():
    return MUSTERI_HTML

@app.get("/admin", response_class=HTMLResponse)
def admin():
    return ADMIN_HTML

# TALEPLER
@app.get("/api/talepler")
def talepler_listele():
    conn = get_db()
    rows = conn.execute("SELECT * FROM teklif_talepleri ORDER BY created_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.get("/api/talep/{id}")
def talep_detay(id: int):
    conn = get_db()
    row = conn.execute("SELECT * FROM teklif_talepleri WHERE id=?", (id,)).fetchone()
    conn.close()
    return dict(row) if row else {}

@app.post("/api/talep")
async def talep_olustur(ad: str = Form(...), firma: str = Form(""), email: str = Form(...), 
                        tel: str = Form(...), adres: str = Form(""), notlar: str = Form(""),
                        dosya: UploadFile = File(None)):
    conn = get_db()
    dosya_adi = None
    if dosya and dosya.filename:
        dosya_adi = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{dosya.filename}"
        with open(f"uploads/musteriler/{dosya_adi}", "wb") as f:
            f.write(await dosya.read())
    
    cursor = conn.execute(
        "INSERT INTO teklif_talepleri (musteri_adi,firma,email,telefon,adres,notlar,pdf_dosya) VALUES (?,?,?,?,?,?,?)",
        (ad, firma, email, tel, adres, notlar, dosya_adi)
    )
    talep_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {"ok": True, "talep_no": f"TLP-{talep_id:04d}"}

# MARKALAR
@app.get("/api/markalar")
def markalar_listele():
    conn = get_db()
    rows = conn.execute("SELECT * FROM markalar ORDER BY ad").fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.get("/api/marka/{id}")
def marka_detay(id: int):
    conn = get_db()
    row = conn.execute("SELECT * FROM markalar WHERE id=?", (id,)).fetchone()
    conn.close()
    return dict(row) if row else {}

@app.post("/api/marka")
async def marka_ekle(ad: str = Form(...), alis_iskonto: float = Form(0), kar_marji: float = Form(0),
                     fiyat_listesi: UploadFile = File(None)):
    conn = get_db()
    dosya_adi = None
    
    cursor = conn.execute(
        "INSERT INTO markalar (ad,alis_iskonto,kar_marji,fiyat_listesi_dosya) VALUES (?,?,?,?)",
        (ad, alis_iskonto, kar_marji, dosya_adi)
    )
    marka_id = cursor.lastrowid
    
    # Fiyat listesi yüklendiyse ürünleri ekle
    if fiyat_listesi and fiyat_listesi.filename:
        dosya_adi = f"{marka_id}_{fiyat_listesi.filename}"
        dosya_yolu = f"uploads/fiyat_listeleri/{dosya_adi}"
        with open(dosya_yolu, "wb") as f:
            f.write(await fiyat_listesi.read())
        
        conn.execute("UPDATE markalar SET fiyat_listesi_dosya=? WHERE id=?", (dosya_adi, marka_id))
        
        # Excel dosyasını oku ve ürünleri ekle
        try:
            import openpyxl
            wb = openpyxl.load_workbook(dosya_yolu)
            ws = wb.active
            for row in ws.iter_rows(min_row=2, values_only=True):
                if row[0] or row[1]:  # Kod veya ad varsa
                    urun_kodu = str(row[0]) if row[0] else ""
                    urun_adi = str(row[1]) if row[1] else str(row[0])
                    birim = str(row[2]) if len(row) > 2 and row[2] else "Adet"
                    liste_fiyat = float(row[3]) if len(row) > 3 and row[3] else 0
                    
                    alis_fiyat = liste_fiyat * (1 - alis_iskonto / 100)
                    satis_fiyat = alis_fiyat * (1 + kar_marji / 100)
                    
                    conn.execute(
                        "INSERT INTO urunler (marka_id,urun_kodu,urun_adi,birim,liste_fiyat,alis_fiyat,satis_fiyat) VALUES (?,?,?,?,?,?,?)",
                        (marka_id, urun_kodu, urun_adi, birim, liste_fiyat, alis_fiyat, satis_fiyat)
                    )
        except Exception as e:
            print(f"Excel okuma hatası: {e}")
    
    conn.commit()
    conn.close()
    return {"ok": True, "id": marka_id}

@app.post("/api/marka/{id}")
async def marka_guncelle(id: int, ad: str = Form(...), alis_iskonto: float = Form(0), kar_marji: float = Form(0),
                         fiyat_listesi: UploadFile = File(None)):
    conn = get_db()
    conn.execute("UPDATE markalar SET ad=?,alis_iskonto=?,kar_marji=? WHERE id=?", (ad, alis_iskonto, kar_marji, id))
    
    # Ürün fiyatlarını yeniden hesapla
    urunler = conn.execute("SELECT id,liste_fiyat FROM urunler WHERE marka_id=?", (id,)).fetchall()
    for u in urunler:
        alis_fiyat = u['liste_fiyat'] * (1 - alis_iskonto / 100)
        satis_fiyat = alis_fiyat * (1 + kar_marji / 100)
        conn.execute("UPDATE urunler SET alis_fiyat=?,satis_fiyat=? WHERE id=?", (alis_fiyat, satis_fiyat, u['id']))
    
    conn.commit()
    conn.close()
    return {"ok": True}

@app.delete("/api/marka/{id}")
def marka_sil(id: int):
    conn = get_db()
    conn.execute("DELETE FROM urunler WHERE marka_id=?", (id,))
    conn.execute("DELETE FROM markalar WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return {"ok": True}

# ÜRÜNLER
@app.get("/api/urunler")
def urunler_listele():
    conn = get_db()
    rows = conn.execute("SELECT * FROM urunler ORDER BY urun_adi").fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.post("/api/urun")
def urun_ekle(data: dict):
    conn = get_db()
    marka = conn.execute("SELECT alis_iskonto,kar_marji FROM markalar WHERE id=?", (data['marka_id'],)).fetchone()
    
    liste_fiyat = float(data.get('liste_fiyat', 0))
    alis_fiyat = liste_fiyat * (1 - marka['alis_iskonto'] / 100) if marka else liste_fiyat
    satis_fiyat = alis_fiyat * (1 + marka['kar_marji'] / 100) if marka else liste_fiyat
    
    conn.execute(
        "INSERT INTO urunler (marka_id,urun_kodu,urun_adi,birim,liste_fiyat,alis_fiyat,satis_fiyat) VALUES (?,?,?,?,?,?,?)",
        (data['marka_id'], data.get('urun_kodu'), data['urun_adi'], data.get('birim', 'Adet'), liste_fiyat, alis_fiyat, satis_fiyat)
    )
    conn.commit()
    conn.close()
    return {"ok": True}

@app.delete("/api/urun/{id}")
def urun_sil(id: int):
    conn = get_db()
    conn.execute("DELETE FROM urunler WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return {"ok": True}

# TEKLİFLER
@app.get("/api/teklifler")
def teklifler_listele():
    conn = get_db()
    rows = conn.execute("SELECT * FROM teklifler ORDER BY created_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.post("/api/teklif-olustur")
def teklif_olustur(data: dict):
    conn = get_db()
    talep = conn.execute("SELECT * FROM teklif_talepleri WHERE id=?", (data['talep_id'],)).fetchone()
    if not talep:
        raise HTTPException(404, "Talep bulunamadı")
    
    # Teklif numarası oluştur
    count = conn.execute("SELECT COUNT(*) FROM teklifler").fetchone()[0] + 1
    teklif_no = f"TEK-{datetime.now().year}-{count:04d}"
    
    conn.execute(
        """INSERT INTO teklifler (teklif_no,talep_id,musteri_adi,firma,email,telefon,durum) 
           VALUES (?,?,?,?,?,?,'hazirlandi')""",
        (teklif_no, talep['id'], talep['musteri_adi'], talep['firma'], talep['email'], talep['telefon'])
    )
    
    # Talebi işlendi olarak işaretle
    conn.execute("UPDATE teklif_talepleri SET durum='islendi' WHERE id=?", (data['talep_id'],))
    
    conn.commit()
    conn.close()
    return {"ok": True, "teklif_no": teklif_no}

@app.post("/api/teklif/{id}/gonder")
def teklif_gonder(id: int):
    conn = get_db()
    conn.execute("UPDATE teklifler SET durum='gonderildi',gonderildi_mi=1,gonderim_tarihi=? WHERE id=?", 
                 (datetime.now().isoformat(), id))
    conn.commit()
    conn.close()
    return {"ok": True}

# AYARLAR
@app.get("/api/ayarlar")
def ayarlar_getir():
    conn = get_db()
    rows = conn.execute("SELECT * FROM ayarlar").fetchall()
    conn.close()
    return {r['anahtar']: r['deger'] for r in rows}

@app.post("/api/ayarlar")
def ayarlar_kaydet(data: dict):
    conn = get_db()
    for k, v in data.items():
        conn.execute("INSERT OR REPLACE INTO ayarlar (anahtar,deger) VALUES (?,?)", (k, v))
    conn.commit()
    conn.close()
    return {"ok": True}

# Statik dosyalar
@app.get("/uploads/{path:path}")
def serve_upload(path: str):
    return FileResponse(f"uploads/{path}")
