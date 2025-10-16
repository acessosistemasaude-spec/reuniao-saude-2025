from flask import Flask, request, redirect, url_for, session, render_template_string, send_file, flash
import sqlite3, os, uuid
from datetime import datetime
import os
import uuid
import sqlite3
import pandas as pd
from datetime import datetime
from flask import Flask, request, redirect, url_for, flash, render_template_string, session, send_file
from docx import Document
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

DB_NAME = "registos.db"

with sqlite3.connect(DB_NAME) as conn:
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS ficheiros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ficheiro TEXT NOT NULL,
            autor TEXT,
            data_envio TEXT,
            nome_original TEXT,
            aprovado BOOLEAN DEFAULT 0
        )
    """)
    conn.commit()

# === Configurações do Email ===
EMAIL_USER = "acessosistemasaude@gmail.com"
EMAIL_PASS = "desosakdrffozimb" 

def enviar_email_registro(destinatario, nome, codigo):
    try:
        msg = MIMEMultipart()
        msg["From"] = EMAIL_USER
        msg["To"] = destinatario
        msg["Subject"] = "Informações de Acesso ao Sistema"

        corpo = f"""
Olá {nome},

Seu registro foi concluído com sucesso no Sistema da Reunião de Coordenação do Sector Saúde.

Seu código de acesso é: {codigo}

Acesse o sistema em: http://192.168.0.200:5000

Atenciosamente,  
Equipe de Coordenação de Saúde
"""

        msg.attach(MIMEText(corpo, "plain"))

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(EMAIL_USER, EMAIL_PASS)
            server.send_message(msg)

        print(f"✅ Email enviado para {destinatario}")

    except Exception as e:
        print(f"❌ Falha ao enviar email para {destinatario}: {e}")


app = Flask(__name__)
app.secret_key = "senha_super_segura"

DB_NAME = "registos.db"
UPLOAD_FOLDER = "uploads"
MURAL_FOLDER = os.path.join("static", "mural_uploads")

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(MURAL_FOLDER, exist_ok=True)

# ========================== MIGRAÇÃO AUTOMÁTICA ==========================
def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()

        # Participantes
        c.execute("""
        CREATE TABLE IF NOT EXISTS participantes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            instituicao TEXT NOT NULL,
            telefone TEXT NOT NULL,
            email TEXT NOT NULL,
            codigo TEXT,
            administrador INTEGER DEFAULT 0
        )
        """)

        # Uploads
        c.execute("""
        CREATE TABLE IF NOT EXISTS uploads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            usuario_id INTEGER NOT NULL,
            dia TEXT,
            aprovado INTEGER DEFAULT 0,
            FOREIGN KEY(usuario_id) REFERENCES participantes(id)
        )
        """)

        # Mural
        c.execute("""
        CREATE TABLE IF NOT EXISTS mural (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            uploaded_at TEXT NOT NULL
        )
        """)
                # Verifica se a coluna 'dia' já existe no mural; se não, adiciona
        colunas = [x[1] for x in c.execute("PRAGMA table_info(mural)")]
        if "dia" not in colunas:
            c.execute("ALTER TABLE mural ADD COLUMN dia TEXT DEFAULT '14/10/2025'")
            conn.commit()
            print("🛠️ Coluna 'dia' adicionada na tabela mural.")

    print("📦 Base de dados pronta!")

init_db()

# ========================== FUNÇÕES AUXILIARES ==========================
def formatar_telefone(numero):
    numero = numero.strip().replace(" ", "")
    if not numero.startswith("+258"):
        numero = "+258" + numero
    return numero

# ========================== ROTAS ==========================

@app.route("/")
def inicio():
    return render_template_string(INICIO_HTML)

@app.route("/entrar")
def home():
    return render_template_string(HOME_HTML)

@app.route("/registrar", methods=["POST"])
def registrar():
    nome = request.form["nome"]
    instituicao = request.form["instituicao"]
    telefone = formatar_telefone(request.form["telefone"])
    email = request.form["email"].strip().lower()
    codigo = str(uuid.uuid4())[:8]

    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        c.execute("SELECT id FROM participantes WHERE email=? OR telefone=?", (email, telefone))
        if c.fetchone():
            flash("❌ Já existe um participante com este email ou número de telefone!", "erro")
            return redirect(url_for("home"))

        c.execute("INSERT INTO participantes (nome, instituicao, telefone, email, codigo, administrador) VALUES (?, ?, ?, ?, ?, 0)",
                  (nome, instituicao, telefone, email, codigo))
        conn.commit()

    flash("✅ Registro concluído! O código de acesso foi enviado para seu email.", "sucesso")
    enviar_email_registro(email, nome, codigo)
    return redirect(url_for("home"))

@app.route("/login", methods=["POST"])
def login():
    codigo = request.form["codigo"]

    if codigo == "Fredhacker22":
        session["usuario_id"] = "admin"
        session["is_admin"] = True
        return redirect(url_for("index"))

    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        c.execute("SELECT id FROM participantes WHERE codigo=?", (codigo,))
        user = c.fetchone()

    if not user:
        flash("❌ Código inválido!", "erro")
        return redirect(url_for("home"))

    session["usuario_id"] = user[0]
    session["is_admin"] = False
    return redirect(url_for("index"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/index")
def index():
    if not session.get("usuario_id"):
        return redirect(url_for("home"))

    is_admin = session.get("is_admin", False)
    usuario_id = session["usuario_id"]

    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        dias = ["14/10/2025", "15/10/2025", "16/10/2025", "17/10/2025"]
        uploads = {}

        for dia in dias:
            if is_admin:
                c.execute("SELECT id, filename, aprovado FROM uploads WHERE dia=?", (dia,))
            else:
                c.execute("SELECT id, filename, aprovado FROM uploads WHERE dia=? AND (aprovado=1 OR usuario_id=?)",
                          (dia, usuario_id))
            uploads[dia] = c.fetchall()

        if is_admin:
            c.execute("SELECT id, nome, instituicao, telefone, email, codigo, administrador FROM participantes ORDER BY nome")
            usuarios = c.fetchall()
        else:
            c.execute("SELECT nome, instituicao, telefone, email, codigo FROM participantes WHERE id=?", (usuario_id,))
            usuarios = c.fetchall()

    return render_template_string(INDEX_HTML, uploads=uploads, usuarios=usuarios, is_admin=is_admin)

@app.route("/upload", methods=["POST"]) 
def upload():
    ficheiro = request.files["file"]
    usuario_id = session.get("usuario_id")
    dia = request.form.get("dia")
    data_envio = datetime.now().strftime("%d/%m/%Y %H:%M")

    if ficheiro and usuario_id and dia:
        nome_guardado = f"{uuid.uuid4()}_{ficheiro.filename}"
        ficheiro.save(os.path.join(UPLOAD_FOLDER, nome_guardado))

        with sqlite3.connect(DB_NAME) as conn:
            c = conn.cursor()
            c.execute("""
                INSERT INTO uploads (filename, usuario_id, dia, aprovado)
                VALUES (?, ?, ?, 0)
            """, (nome_guardado, usuario_id, dia))
            conn.commit()

        flash("Ficheiro enviado com sucesso!", "success")

    return redirect(url_for("index"))

@app.route("/aprovar/<int:file_id>")
def aprovar(file_id):
    if not session.get("is_admin"):
        return redirect(url_for("index"))
    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        c.execute("UPDATE uploads SET aprovado=1 WHERE id=?", (file_id,))
        conn.commit()
    flash("✅ Ficheiro aprovado!", "sucesso")
    return redirect(url_for("index"))

@app.route("/apagar/<int:file_id>")
def apagar(file_id):
    if not session.get("is_admin"):
        return redirect(url_for("index"))
    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        c.execute("SELECT filename FROM uploads WHERE id=?", (file_id,))
        row = c.fetchone()
        if row:
            filepath = os.path.join(UPLOAD_FOLDER, row[0])
            if os.path.exists(filepath):
                os.remove(filepath)
        c.execute("DELETE FROM uploads WHERE id=?", (file_id,))
        conn.commit()
    flash("🗑️ Ficheiro apagado!", "sucesso")
    return redirect(url_for("index"))

@app.route("/download/<filename>")
def download(filename):
    if not session.get("usuario_id"):
        # Permitir download público
        pass
    nome_original = filename.split("_", 1)[1] if "_" in filename else filename
    return send_file(os.path.join(UPLOAD_FOLDER, filename), as_attachment=True, download_name=nome_original)

# ========================== ABA VISITANTES ==========================
@app.route("/visitantes")
def visitantes():
    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        dias = ["14/10/2025", "15/10/2025", "16/10/2025", "17/10/2025"]
        uploads = {}
        for dia in dias:
            c.execute("SELECT id, filename, aprovado FROM uploads WHERE dia=? AND aprovado=1", (dia,))
            uploads[dia] = c.fetchall()
    return render_template_string(VISITANTES_HTML, uploads=uploads)

# ========================== MURAL VISITANTES ==========================
@app.route("/mural_visitantes")
def mural_visitantes():
    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        c.execute("SELECT filename, uploaded_at, dia FROM mural ORDER BY id DESC")
        fotos = c.fetchall()
    return render_template_string(MURAL_VISITANTES_HTML, fotos=fotos)
# ========================== EXPORTAÇÕES ==========================
@app.route("/exportar_excel")
def exportar_excel():
    with sqlite3.connect(DB_NAME) as conn:
        df = pd.read_sql_query("SELECT nome, instituicao, telefone, email, codigo FROM participantes", conn)
    path = "participantes.xlsx"
    df.to_excel(path, index=False)
    return send_file(path, as_attachment=True)

@app.route("/exportar_word")
def exportar_word():
    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        c.execute("SELECT nome, instituicao, telefone, email, codigo FROM participantes")
        rows = c.fetchall()
    doc = Document()
    doc.add_heading("Lista de Participantes", 0)
    for r in rows:
        doc.add_paragraph(f"Nome: {r[0]}\nInstituição: {r[1]}\nTelefone: {r[2]}\nEmail: {r[3]}\nCódigo: {r[4]}")
        doc.add_paragraph("—" * 30)
    path = "participantes.docx"
    doc.save(path)
    return send_file(path, as_attachment=True)


# ========================== GERENCIAMENTO DE USUÁRIOS ==========================
@app.route("/editar_usuario/<int:usuario_id>", methods=["GET", "POST"])
def editar_usuario(usuario_id):
    if not session.get("is_admin"):
        return redirect(url_for("index"))
    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        if request.method == "POST":
            nome = request.form["nome"]
            instituicao = request.form["instituicao"]
            telefone = request.form["telefone"]
            email = request.form["email"]
            codigo = request.form["codigo"]
            administrador = 1 if "administrador" in request.form else 0
            c.execute("""UPDATE participantes SET nome=?, instituicao=?, telefone=?, email=?, codigo=?, administrador=? WHERE id=?""",
                      (nome, instituicao, telefone, email, codigo, administrador, usuario_id))
            conn.commit()
            flash("✅ Dados atualizados com sucesso!", "sucesso")
            return redirect(url_for("index"))
        c.execute("SELECT * FROM participantes WHERE id=?", (usuario_id,))
        usuario = c.fetchone()
    return render_template_string(EDIT_USER_HTML, usuario=usuario)

@app.route("/apagar_usuario/<int:usuario_id>")
def apagar_usuario(usuario_id):
    if not session.get("is_admin"):
        return redirect(url_for("index"))
    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        # Apagar uploads do usuário
        c.execute("SELECT filename FROM uploads WHERE usuario_id=?", (usuario_id,))
        for row in c.fetchall():
            path = os.path.join(UPLOAD_FOLDER, row[0])
            if os.path.exists(path): os.remove(path)
        c.execute("DELETE FROM uploads WHERE usuario_id=?", (usuario_id,))
        c.execute("DELETE FROM participantes WHERE id=?", (usuario_id,))
        conn.commit()
    flash("🗑️ Usuário e seus ficheiros foram apagados!", "sucesso")
    return redirect(url_for("index"))


# ========================== MURAL DE FOTOGRAFIAS ==========================
@app.route("/mural")
def mural():
    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        c.execute("SELECT filename, uploaded_at, dia FROM mural ORDER BY id DESC")
        fotos = c.fetchall()
    return render_template_string(MURAL_HTML, fotos=fotos)

@app.route("/mural_upload", methods=["POST"])
def mural_upload():
    if not session.get("is_admin"):
        flash("❌ Apenas o administrador pode adicionar imagens ao mural!", "erro")
        return redirect(url_for("mural"))

    file = request.files.get("foto")
    dia = request.form.get("dia")
    if not file or file.filename == "" or not dia:
        flash("Selecione uma imagem e um dia!", "erro")
        return redirect(url_for("mural"))

    filename = f"{uuid.uuid4().hex}_{file.filename}"
    file.save(os.path.join(MURAL_FOLDER, filename))

    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        c.execute("ALTER TABLE mural ADD COLUMN dia TEXT") if "dia" not in [x[1] for x in c.execute("PRAGMA table_info(mural)")] else None
        c.execute("INSERT INTO mural (filename, uploaded_at, dia) VALUES (?, ?, ?)",
                  (filename, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), dia))
        conn.commit()

    flash("✅ Imagem adicionada com sucesso!", "sucesso")
    return redirect(url_for("mural"))


@app.route("/mural_apagar_varios", methods=["POST"])
def mural_apagar_varios():
    if not session.get("is_admin"):
        return redirect(url_for("mural"))
    selecionadas = request.form.getlist("selecionadas")
    with sqlite3.connect(DB_NAME) as conn:
        c = conn.cursor()
        for foto in selecionadas:
            caminho = os.path.join(MURAL_FOLDER, foto)
            if os.path.exists(caminho):
                os.remove(caminho)
            c.execute("DELETE FROM mural WHERE filename=?", (foto,))
        conn.commit()
    flash("🗑️ Fotos selecionadas foram apagadas!", "sucesso")
    return redirect(url_for("mural"))


# ========================== HTML VISITANTES ==========================
VISITANTES_HTML = """<!DOCTYPE html>
<html lang="pt">
<head>
<meta charset="UTF-8">
<title>Área de Visitantes - RCSS 2025</title>
<link rel="icon" href="/static/emblema_mz.png" type="image/png">
<style>
body {
    font-family: Arial, sans-serif;
    margin: 0; padding: 0;
    background: #f4f6f8;
}
header {
    position: relative;
    background: white;
    text-align: center;
    padding: 30px 15px 20px 15px;
    border-bottom: 5px solid #007bff;
    border-radius: 0 0 10px 10px;
    box-shadow: 0 0 10px rgba(0,0,0,0.1);
}
header img {
    height: 80px;
}
header .left {
    position: absolute; left: 20px; top: 20px;
    height: 80px;
}
header .right {
    position: absolute; right: 20px; top: 20px;
    height: 80px;
}
h1 { margin: 0; color: black; font-size: 22px; }
h2 { margin: 5px 0; color: #007bff; font-size: 18px; }
p { font-style: italic; color: #333; margin-top: 10px; }
.container {
    max-width: 1000px;
    margin: 30px auto;
    background: white;
    padding: 25px;
    border-radius: 10px;
    box-shadow: 0 0 10px rgba(0,0,0,0.1);
}
h2 {
    text-align: center;
    color: #007bff;
}
h3 {
    color: #333;
    border-left: 4px solid #007bff;
    padding-left: 8px;
    margin-top: 30px;
}
.file-block {
    margin: 10px 0;
    padding: 10px;
    background: #f9fafc;
    border-left: 4px solid #007bff;
    border-radius: 6px;
    box-shadow: 0 0 4px rgba(0,0,0,0.1);
}
.separator {
    height: 1px;
    background: #ddd;
    margin: 10px 0;
}
.btn-download {
    background: #28a745;
    color: white;
    padding: 8px 15px;
    text-decoration: none;
    border-radius: 6px;
    display: inline-block;
    transition: background 0.3s;
}
.btn-download:hover {
    background: #218838;
}
footer {
    text-align: center;
    margin: 30px;
    color: #666;
}
.link-mural {
    display: inline-block;
    margin-top: 25px;
    background: #007bff;
    color: white;
    padding: 10px 20px;
    border-radius: 8px;
    text-decoration: none;
    transition: background 0.3s;
}
.link-mural:hover {
    background: #0056b3;
}
</style>
</head>
<body>

<header>
    <img src="/static/emblema_mz.png" class="left">
    <img src="/static/50_anos.jpg" class="right">
    <h1>Província de Maputo</h1>
    <h2>Sector de Saúde</h2>
    <h3>V Reunião de Coordenação do Sector de Saúde 2025</h3>
    <p>"Por um Serviço Nacional de Saúde de Qualidade e Humanizado para Todos"</p>
</header>

<div class="container">
    <h2>📂 Ficheiros Aprovados</h2>

    {% for dia, lista in uploads.items() %}
    <h3>
        {% if dia == "14/10/2025" %}1º dia (14/10/2025)
        {% elif dia == "15/10/2025" %}2º dia (15/10/2025)
        {% elif dia == "16/10/2025" %}3º dia (16/10/2025)
        {% elif dia == "17/10/2025" %}Reunião com Parceiros de Cooperação (17/10/2025)
        {% else %}{{ dia }}
{% endif %}
    </h3>
    {% if lista %}
        {% for f in lista %}
        <div class="file-block">
            ⬇️ <a class="btn-download" href="{{ url_for('download', filename=f[1]) }}">
            Baixar {{ f[1].split('_',1)[1] }}
            </a>
        </div>
        {% if not loop.last %}<div class="separator"></div>{% endif %}
        {% endfor %}
    {% else %}
        <p><i>Nenhum ficheiro disponível.</i></p>
    {% endif %}
    {% endfor %}

   <div style="text-align:center;">
    <a class="link-mural" href="/mural_visitantes">📸 Ver Mural de Fotografias</a>
    <br><br>
    <a class="link-mural" style="background:#28a745;" href="/assistir">👀 Assistir Apresentação ao Vivo</a>
</div>

<footer>
    <a href="/">⬅️ Voltar ao Início</a><br>
    © 2025 Sector de Saúde — Todos os direitos reservados
</footer>

</body>
</html>"""


INICIO_HTML = """<!DOCTYPE html>
<html lang="pt">
<head>
<meta charset="UTF-8">
<title>V Reunião de Coordenação do Sector de Saúde 2025</title>
<link rel="icon" href="/static/emblema_mz.png" type="image/png">
<style>
body {
    font-family: Arial, sans-serif;
    margin: 0; padding: 0;
    background: #f5f6fa;
    display: flex; flex-direction: column;
    align-items: center; justify-content: center;
    height: 100vh;
    text-align: center;
}
header {
    position: relative;
    background: white;
    width: 100%;
    max-width: 800px;
    border-bottom: 5px solid #007bff;
    padding: 30px 15px 20px 15px;
    border-radius: 10px;
    box-shadow: 0 0 10px rgba(0,0,0,0.1);
}
header img {
    height: 80px;
}
header .left {
    position: absolute; left: 20px; top: 20px;
    height: 80px;
}
header .right {
    position: absolute; right: 20px; top: 20px;
    height: 80px;
}
h1 { margin: 0; color: black; font-size: 22px; }
h2 { margin: 5px 0; color: black; font-size: 18px; }
h3 { margin: 5px 0; color: black; font-size: 16px; }
p  { font-style: italic; color: #333; margin-top: 10px; }
button {
    margin-top: 40px;
    background: #007bff;
    color: white;
    border: none;
    padding: 15px 25px;
    border-radius: 8px;
    cursor: pointer;
    font-size: 16px;
    transition: all 0.3s;
}
button:hover { background: #0056b3; }
footer {
    margin-top: 40px;
    font-size: 13px;
    color: #666;
}
</style>
</head>
<body>

<header>
    <img src="/static/emblema_mz.png" class="left">
    <img src="/static/50_anos.jpg" class="right">
    <h1>Província de Maputo</h1>
    <h2>Sector de Saúde</h2>
    <h3>V Reunião de Coordenação do Sector de Saúde 2025</h3>
    <p>"Por um Serviço Nacional de Saúde de Qualidade e Humanizado para Todos"</p>
</header>

<button onclick="window.location.href='/entrar'">🔐 Entrar no Sistema</button>

<footer>
    © 2025 Sector de Saúde — Todos os direitos reservados
</footer>

</body>
</html>"""

# ========================== HTML Login/Registo ==========================
HOME_HTML = """<!DOCTYPE html>
<html lang="pt">
<head>
<meta charset="UTF-8">
<title>Login / Registro</title>
<style>
    body {
        font-family: Arial;
        background: #f0f2f5;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        height: 100vh;
        margin: 0;
    }
    form {
        background: white;
        padding: 20px;
        border-radius: 10px;
        box-shadow: 0 0 10px rgba(0,0,0,0.1);
        margin: 10px;
        width: 320px;
    }
    input {
        width: 98%;
        padding: 10px;
        margin: 8px 0;
        border-radius: 5px;
        border: 1px solid #ccc;
        box-sizing: border-box;
    }
    button {
        width: 100%;
        padding: 10px;
        margin: 8px 0;
        border-radius: 5px;
        border: none;
        background: #007bff;
        color: white;
        cursor: pointer;
        transition: background 0.3s;
    }
    button:hover {
        background: #0056b3;
    }
    .flash { color: green; text-align: center; }
    .erro { color: red; text-align: center; }
    .visitante-btn {
        margin-top: 20px;
        text-align: center;
    }
    .visitante-btn a {
        display: inline-block;
        background: #28a745;
        color: white;
        padding: 10px 20px;
        border-radius: 8px;
        text-decoration: none;
        transition: background 0.3s;
    }
    .visitante-btn a:hover {
        background: #218838;
    }
</style>
</head>
<body>

<h2>🔐 Entrar</h2>
<form action="/login" method="post">
    <input type="text" name="codigo" placeholder="Código de acesso" required>
    <button type="submit">Entrar</button>
</form>

<h2>📝 Registrar</h2>
<form action="/registrar" method="post">
    <input type="text" name="nome" placeholder="Nome completo" required>
    <input type="text" name="instituicao" placeholder="Instituição" required>
    <input type="text" name="telefone" placeholder="Contacto com WhatsApp" required>
    <input type="email" name="email" placeholder="Email" required>
    <button type="submit">Registrar</button>
</form>

<div class="visitante-btn">
    <a href="/visitantes">👁️ Acesso Visitantes</a>
</div>

{% with messages = get_flashed_messages(with_categories=true) %}
  {% for categoria, msg in messages %}
    <div class="{{categoria}}">{{msg}}</div>
  {% endfor %}
{% endwith %}

</body>
</html>
"""


INDEX_HTML = """<!DOCTYPE html>
<html lang="pt">
<head>
<meta charset="UTF-8">
<title>V Reunião de Coordenação do Sector de Saúde 2025</title>
<link rel="icon" href="/static/emblema_mz.png" type="image/png">

<style>
	body { 
		font-family: Arial, sans-serif; 
		margin: 0; padding: 0; 
		background: #f5f6fa; 
	}
	header { 
		text-align: center; 
		background: white; 
		padding: 15px 10px; 
		position: relative; 
		border-bottom: 5px solid #007bff; 
	}
	header img { height: 70px; vertical-align: middle; }
	header h1 { margin: 5px 0 5px; font-size: 22px; color: black; }
	header h2 { margin: 0; font-size: 18px; color: #007bff; }
	header h3 { margin: 0; font-size: 16px; color: #007bff; }
	header p { margin: 5px 0 0; font-style: italic; }
	.container { padding: 20px; max-width: 1100px; margin: auto; }
	table { width: 100%; border-collapse: collapse; margin-bottom: 25px; }
	th, td { border: 1px solid #ddd; padding: 12px; text-align: left; }
	th { background: #007bff; color: white; text-transform: uppercase; }
	tr:nth-child(even) { background: #f9f9f9; }
	tr:hover { background: #e3f2fd; }
	button, a.btn { padding: 6px 12px; border: none; border-radius: 5px; cursor: pointer; text-decoration: none; color: white; font-size: 14px; transition: all 0.2s ease; }
	.btn-download { background: #28a745; }
	.btn-download:hover { background: #218838; }
	.btn-delete { background: #dc3545; }
	.btn-delete:hover { background: #c82333; }
	.btn-approve { background: #ffc107; color: black; }
	.btn-approve:hover { background: #e0a800; }
	.btn-logout { background: #6c757d; }
	.btn-logout:hover { background: #5a6268; }
	.btn-mural { background: #007bff; }
	.btn-mural:hover { background: #0056b3; }
	.flash { color: green; text-align: center; margin-bottom: 10px; }
	.erro { color: red; text-align: center; margin-bottom: 10px; }
	form select, form input { margin: 5px 0; padding: 8px; border-radius: 5px; border: 1px solid #ccc; width: 100%; }
	.file-block { margin-bottom: 10px; padding: 8px; border-left: 4px solid #007bff; background: #f1f3f5; display: flex; align-items: center; gap: 8px; }
	.file-block a { display: inline-block; }
	#search { padding: 8px; width: 300px; margin-bottom: 10px; border-radius: 5px; border: 1px solid #ccc; }
	.menu { text-align: center; margin-top: 30px; }
</style>
<script>
function filterUsers() {
    const input = document.getElementById('search');
    const filter = input.value.toLowerCase();
    const table = document.getElementById('usuarios-table');
    const tr = table.getElementsByTagName('tr');
    for (let i = 1; i < tr.length; i++) {
        const tdNome = tr[i].getElementsByTagName('td')[0];
        const tdEmail = tr[i].getElementsByTagName('td')[3];
        if (tdNome && tdEmail) {
            const nomeText = tdNome.textContent || tdNome.innerText;
            const emailText = tdEmail.textContent || tdEmail.innerText;
            if (nomeText.toLowerCase().indexOf(filter) > -1 || emailText.toLowerCase().indexOf(filter) > -1) {
                tr[i].style.display = "";
            } else {
                tr[i].style.display = "none";
            }
        }
    }
}
</script>
</head>
<body>

<header>
<img src="/static/emblema_mz.png" style="position:absolute;left:20px;top:10px;height:90px;">
<img src="/static/50_anos.jpg" style="position:absolute;right:20px;top:10px;height:90px;">
<h1>Província de Maputo</h1>
<h2>Sector de Saúde</h2>
<h3>V Reunião de Coordenação do Sector de Saúde 2025</h3>
<p>"Por um Serviço Nacional de Saúde de Qualidade e Humanizado para Todos"</p>
</header>

<div class="container">

{% with messages = get_flashed_messages(with_categories=true) %}
  {% for categoria, msg in messages %}
    <div class="{{categoria}}">{{msg}}</div>
  {% endfor %}
{% endwith %}

<h2>🏥 Ficheiros Disponíveis para Download</h2>
<table>
<tr><th>Dia</th><th>Ficheiros</th></tr>
{% for dia, lista in uploads.items() %}
<tr>
<td>
{% if dia == "14/10/2025" %}1º dia (14/10/2025)
{% elif dia == "15/10/2025" %}2º dia (15/10/2025)
{% elif dia == "16/10/2025" %}3º dia (16/10/2025)
{% elif dia == "17/10/2025" %}Reunião com Parceiros de Cooperação (17/10/2025)
{% else %}{{ dia }}
{% endif %}
</td>
<td>
{% for f in lista %}
<div class="file-block">
  <!-- Aqui exibimos o nome original do arquivo -->
  <a class="btn btn-download" href="{{ url_for('download', filename=f[1]) }}">
    ⬇️ {{ f[1].split("_", 1)[1] }}
</a>
  {% if is_admin %}
      {% if not f[2] %}
          <a class="btn btn-approve" href="{{ url_for('aprovar', file_id=f[0]) }}">✔️ Aprovar</a>
      {% endif %}
      <a class="btn btn-delete" href="{{ url_for('apagar', file_id=f[0]) }}">🗑️ Apagar</a>
  {% endif %}
</div>
{% endfor %}
</td>
</tr>
{% endfor %}
</table>

<h2>📩 Enviar Ficheiro</h2>
<form action="/upload" method="post" enctype="multipart/form-data">
<select name="dia" required>
<option value="">Selecione o dia</option>
<option value="14/10/2025">1º dia (14/10/2025)</option>
<option value="15/10/2025">2º dia (15/10/2025)</option>
<option value="16/10/2025">3º dia (16/10/2025)</option>
<option value="17/10/2025">Reunião com Parceiros de Cooperação (17/10/2025)</option>
</select>
<input type="file" name="file" required>
<button type="submit" class="btn btn-download">Enviar</button>
</form>

{% if is_admin %}
<h2>👥 Lista de Utilizadores</h2>
<a class="btn btn-download" href="{{ url_for('exportar_excel') }}">📊 Exportar Excel</a>
<a class="btn btn-download" href="{{ url_for('exportar_word') }}">📄 Exportar Word</a>
<input type="text" id="search" onkeyup="filterUsers()" placeholder="🔍 Buscar por nome ou email">
<table id="usuarios-table">
<tr><th>Nome</th><th>Instituição</th><th>Telefone</th><th>Email</th><th>Código</th><th>Ações</th></tr>
{% for u in usuarios %}
<tr>
<td>{{u[1]}}</td>
<td>{{u[2]}}</td>
<td>{{u[3]}}</td>
<td>{{u[4]}}</td>
<td>{{u[5]}}</td>
<td>
    <a class="btn btn-approve" href="{{ url_for('editar_usuario', usuario_id=u[0]) }}">✏️ Editar</a>
    <a class="btn btn-delete" href="{{ url_for('apagar_usuario', usuario_id=u[0]) }}"
       onclick="return confirm('Tem certeza que deseja apagar este usuário e todos os seus arquivos?');">
       🗑️ Apagar
    </a>
</td>
</tr>
{% endfor %}
</table>
{% else %}
<h2>👤 Meu Registo</h2>
{% for u in usuarios %}
<p><b>Nome:</b> {{u[0]}}<br>
<b>Instituição:</b> {{u[1]}}<br>
<b>Telefone:</b> {{u[2]}}<br>
<b>Email:</b> {{u[3]}}<br>
<b>Código:</b> {{u[4]}}</p>
{% endfor %}
{% endif %}

<div class="menu">
    {% if is_admin %}
        <a href="{{ url_for('mural') }}" class="btn btn-mural">🖼️ Gerir Mural</a>
        <a href="{{ url_for('espelhar') }}" class="btn btn-approve">🎥 Apresentação ao Vivo</a>
    {% else %}
        <a href="{{ url_for('mural') }}" class="btn btn-mural">📸 Ver Mural</a>
        <a href="{{ url_for('assistir') }}" class="btn btn-approve">👀 Assistir Apresentação</a>
    {% endif %}
    <a href="{{ url_for('logout') }}" class="btn btn-logout">🚪 Sair</a>
</div>

</div>
</body>
</html>
"""

# ========================== MURAL ADMINISTRADOR ==========================
MURAL_HTML = """
<!doctype html>
<html lang="pt">
<head>
<meta charset="utf-8">
<title>Mural de Fotografias (Administrador)</title>
<style>
body { font-family: Arial; margin: 40px; background: #f2f2f2; }
h1 { text-align: center; color: #007bff; margin-bottom: 10px; }
h2 {
    color: #007bff;
    border-left: 5px solid #007bff;
    padding-left: 8px;
    margin-top: 40px;
}
header {
    text-align: center;
    background: white;
    padding: 20px;
    border-bottom: 5px solid #007bff;
    border-radius: 10px;
    box-shadow: 0 0 10px rgba(0,0,0,0.1);
}
.galeria { 
    display: grid; 
    grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); 
    gap: 20px; 
}
.foto { 
    background: white; 
    border-radius: 10px; 
    box-shadow: 0 0 10px rgba(0,0,0,0.2); 
    overflow: hidden; 
    text-align: center; 
    position: relative; 
    transition: transform 0.3s;
}
.foto img { 
    width: 100%; 
    transition: transform 0.3s; 
    cursor: pointer; 
}
.foto:hover img { transform: scale(1.03); }
.foto:hover .checkbox { opacity: 1; }
.data { padding: 10px; color: #555; font-size: 0.9em; }

.checkbox {
    position: absolute;
    top: 10px;
    left: 10px;
    transform: scale(1.3);
    z-index: 10;
    opacity: 1; /* sempre visível */
    background: rgba(255, 255, 255, 0.8);
    border-radius: 4px;
    padding: 2px;
}

form { text-align: center; margin-bottom: 20px; }
button, select, input[type=file] { margin: 5px; padding: 8px; border-radius: 5px; border: 1px solid #ccc; }
button { background: #007bff; color: white; cursor: pointer; }
button:hover { background: #0056b3; }
.delete-btn { background: #dc3545; color: white; }
.delete-btn:hover { background: #c82333; }
.voltar { text-align: center; margin-top: 30px; }
.voltar a {
    background: #6c757d; color: white;
    padding: 10px 20px;
    border-radius: 8px;
    text-decoration: none;
}
.voltar a:hover { background: #5a6268; }
/* Modal */
.modal { display: none; position: fixed; z-index: 1000; padding-top: 50px; left: 0; top: 0; width: 100%; height: 100%; background-color: rgba(0,0,0,0.9); }
.modal-content { margin: auto; display: block; max-width: 90%; max-height: 80vh; }
.close { position: absolute; top: 20px; right: 35px; color: white; font-size: 35px; cursor: pointer; }
</style>
</head>
<body>
<header>
    <h1>📸 Mural de Fotografias (Administrador)</h1>
    <form action="{{ url_for('mural_upload') }}" method="post" enctype="multipart/form-data">
        <select name="dia" required>
            <option value="">Selecione o dia</option>
            <option value="14/10/2025">1º dia (14/10/2025)</option>
            <option value="15/10/2025">2º dia (15/10/2025)</option>
            <option value="16/10/2025">3º dia (16/10/2025)</option>
        </select>
        <input type="file" name="foto" accept="image/*" required>
        <button type="submit">📤 Adicionar Foto</button>
    </form>
</header>

{% set dias = {'14/10/2025': [], '15/10/2025': [], '16/10/2025': [], '17/10/2025': []} %}
{% for foto, data, dia in fotos %}
    {% if dia in dias %}
        {% set _ = dias[dia].append((foto, data, dia)) %}
    {% endif %}
{% endfor %}

{% for dia, lista in dias.items() %}
{% if lista %}
<h2>
{% if dia == '14/10/2025' %}📅 1º Dia (14/10/2025)
{% elif dia == '15/10/2025' %}📅 2º Dia (15/10/2025)
{% elif dia == "16/10/2025" %}3º dia (16/10/2025)
{% elif dia == "17/10/2025" %}Reunião com Parceiros de Cooperação (17/10/2025)
{% else %}{{ dia }}
{% endif %}
</h2>

<form action="{{ url_for('mural_apagar_varios') }}" method="post" onsubmit="return confirm('Tem certeza que deseja apagar as fotos selecionadas?');">
<div class="galeria">
{% for foto, data, dia in lista %}
<div class="foto">
    <input type="checkbox" class="checkbox" name="selecionadas" value="{{ foto }}">
    <img src="{{ url_for('static', filename='mural_uploads/' + foto) }}" onclick="abrirModal('{{ url_for('static', filename='mural_uploads/' + foto) }}')">
    <div class="data">{{ data }}</div>
</div>
{% endfor %}
</div>
<div style="text-align:center; margin-top:15px;">
    <button type="submit" class="delete-btn">🗑️ Apagar Selecionadas</button>
</div>
</form>
{% endif %}
{% endfor %}

<div class="voltar"><a href="{{ url_for('index') }}">⬅️ Voltar</a></div>

<div id="imgModal" class="modal">
<span class="close" onclick="fecharModal()">&times;</span>
<img class="modal-content" id="modalImg">
</div>

<script>
function abrirModal(src){document.getElementById("imgModal").style.display="block";document.getElementById("modalImg").src=src;}
function fecharModal(){document.getElementById("imgModal").style.display="none";}
window.onclick=function(e){if(e.target==document.getElementById("imgModal"))fecharModal();}
</script>
</body>
</html>
"""


# ========================== MURAL VISITANTES E USUÁRIOS ==========================
MURAL_VISITANTES_HTML = """
<!doctype html>
<html lang="pt">
<head>
<meta charset="utf-8">
<title>Mural de Fotografias</title>
<style>
body { font-family: Arial; margin: 40px; background: #f2f2f2; }
header {
    position: relative;
    background: white;
    text-align: center;
    padding: 30px 15px 20px 15px;
    border-bottom: 5px solid #007bff;
    border-radius: 0 0 10px 10px;
    box-shadow: 0 0 10px rgba(0,0,0,0.1);
}
header img {
    height: 80px;
}
header .left {
    position: absolute; left: 20px; top: 20px;
    height: 80px;
}
header .right {
    position: absolute; right: 20px; top: 20px;
    height: 80px;
}
h1 { color: #007bff; margin-bottom: 10px; text-align:center; }
h2 {
    color: #007bff;
    border-left: 5px solid #007bff;
    padding-left: 8px;
    margin-top: 40px;
}
.galeria { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 20px; }
.foto { background: white; border-radius: 10px; box-shadow: 0 0 10px rgba(0,0,0,0.2); overflow: hidden; text-align: center; }
.foto img { width: 100%; transition: transform 0.3s; cursor: pointer; }
.foto img:hover { transform: scale(1.05); }
.data { padding: 10px; color: #555; font-size: 0.9em; }
.voltar { text-align: center; margin-top: 40px; }
.voltar a {
    background: #007bff; color: white;
    padding: 10px 20px;
    border-radius: 8px;
    text-decoration: none;
}
.voltar a:hover { background: #0056b3; }
.modal { display: none; position: fixed; z-index: 1000; padding-top: 50px; left: 0; top: 0; width: 100%; height: 100%; background-color: rgba(0,0,0,0.9); }
.modal-content { margin: auto; display: block; max-width: 90%; max-height: 80vh; }
.close { position: absolute; top: 20px; right: 35px; color: white; font-size: 35px; cursor: pointer; }
</style>
</head>
<body>

<header>
    <img src="/static/emblema_mz.png" class="left">
    <img src="/static/50_anos.jpg" class="right">
    <h1>Província de Maputo</h1>
    <h2>Sector de Saúde</h2>
    <h3>V Reunião de Coordenação do Sector de Saúde 2025</h3>
    <p>"Por um Serviço Nacional de Saúde de Qualidade e Humanizado para Todos"</p>
</header>

<h1>📸 Mural de Fotografias</h1>

{% set dias = {'14/10/2025': [], '15/10/2025': [], '16/10/2025': [], '17/10/2025': []} %}
{% for foto, data, dia in fotos %}
    {% if dia in dias %}
        {% set _ = dias[dia].append((foto, data, dia)) %}
    {% endif %}
{% endfor %}

{% for dia, lista in dias.items() %}
{% if lista %}
<h2>
{% if dia == '14/10/2025' %}📅 1º Dia (14/10/2025)
{% elif dia == '15/10/2025' %}📅 2º Dia (15/10/2025)
{% elif dia == "16/10/2025" %}3º dia (16/10/2025)
{% elif dia == "17/10/2025" %}Reunião com Parceiros de Cooperação (17/10/2025)
{% else %}{{ dia }}
{% endif %}
</h2>
<div class="galeria">
{% for foto, data, dia in lista %}
<div class="foto">
<img src="{{ url_for('static', filename='mural_uploads/' + foto) }}" onclick="abrirModal('{{ url_for('static', filename='mural_uploads/' + foto) }}')">
<div class="data">{{ data }}</div>
</div>
{% endfor %}
</div>
{% endif %}
{% endfor %}

<div class="voltar"><a href="/visitantes">⬅️ Voltar à Área de Visitantes</a></div>

<div id="imgModal" class="modal">
<span class="close" onclick="fecharModal()">&times;</span>
<img class="modal-content" id="modalImg">
</div>

<script>
function abrirModal(src){document.getElementById("imgModal").style.display="block";document.getElementById("modalImg").src=src;}
function fecharModal(){document.getElementById("imgModal").style.display="none";}
window.onclick=function(e){if(e.target==document.getElementById("imgModal"))fecharModal();}
</script>

</body>
</html>
"""


EDIT_USER_HTML = """<!DOCTYPE html>
<html lang="pt">
<head>
<meta charset="UTF-8">
<title>Editar Usuário</title>
<style>
body{font-family:Arial;margin:50px;}
form{max-width:400px;margin:auto;}
input,label{width:100%;padding:8px;margin:5px 0;display:block;}
button{padding:10px;width:100%;background:#007bff;color:white;border:none;border-radius:5px;cursor:pointer;}
button:hover{background:#0056b3;}
</style>
</head>
<body>
<h2>✏️ Editar Usuário</h2>
<form method="post">
    <label>Nome</label>
    <input type="text" name="nome" value="{{usuario[1]}}" required>
    <label>Instituição</label>
    <input type="text" name="instituicao" value="{{usuario[2]}}" required>
    <label>Telefone</label>
    <input type="text" name="telefone" value="{{usuario[3]}}" required>
    <label>Email</label>
    <input type="email" name="email" value="{{usuario[4]}}" required>
    <label>Código</label>
    <input type="text" name="codigo" value="{{usuario[5]}}" required>
    <label><input type="checkbox" name="administrador" {% if usuario[6] %}checked{% endif %}> Administrador</label>
    <button type="submit">Salvar Alterações</button>
</form>
</body>
</html>
""" 
# ----------------- INÍCIO: MÓDULO DE ESPELHAMENTO WebRTC (SIGNALING via SocketIO) -----------------

# Dependências adicionais
from flask_socketio import SocketIO, emit, join_room, leave_room
from flask import request as flask_request

# Inicializa SocketIO (permite CORS para rede local)
socketio = SocketIO(app, cors_allowed_origins="*")

# Sala única / nome do canal (podes trocar se quiseres)
ROOM = "presentation_room"

# Rota para o administrador iniciar espelhamento (apenas admin pode abrir)
@app.route("/espelhar")
def espelhar():
    # Apenas admin deve aceder a esta página
    if not session.get("is_admin"):
        flash("❌ Apenas o administrador pode iniciar o espelhamento.", "erro")
        return redirect(url_for("index"))
    return render_template_string(ESPELHAR_HTML)

# Rota para espectadores (qualquer utilizador/visitante)
@app.route("/assistir")
def assistir():
    return render_template_string(ASSISTIR_HTML)

# HTML do admin (iniciar espelhamento)
ESPELHAR_HTML = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Espelhar Apresentação (Admin)</title>
  <script src="//cdnjs.cloudflare.com/ajax/libs/socket.io/4.6.1/socket.io.min.js"></script>
  <style>body{font-family:Arial;margin:20px;}button{padding:10px 16px;margin:6px}</style>
</head>
<body>
  <h2>🎥 Espelhar Tela (Administrador)</h2>
  <p>Clique em "Iniciar Espelhamento" e depois partilhe a janela/monitor com a apresentação.</p>
  <button id="startBtn">🎬 Iniciar Espelhamento</button>
  <button id="stopBtn" disabled>⏹️ Parar Espelhamento</button>
  <p id="status"></p>

<script>
const socket = io();

let localStream = null;
const pcs = {}; // pcs[viewerId] = RTCPeerConnection

document.getElementById('startBtn').onclick = async () => {
  try {
    // pede ao navegador para compartilhar a tela (áudio opcional)
    localStream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true });
  } catch(e) {
    alert("Falha ao capturar a tela: " + e);
    return;
  }

  document.getElementById('startBtn').disabled = true;
  document.getElementById('stopBtn').disabled = false;
  document.getElementById('status').innerText = "Espelhamento ativo — aguardando espectadores...";

  // diz ao servidor que és o broadcaster
  socket.emit('broadcaster');
};

// parar espelhamento
document.getElementById('stopBtn').onclick = () => {
  if (localStream) {
    localStream.getTracks().forEach(t => t.stop());
    localStream = null;
  }
  // fecha todas as conns
  for (const id in pcs) {
    pcs[id].close();
    delete pcs[id];
  }
  socket.emit('stop_broadcast');
  document.getElementById('startBtn').disabled = false;
  document.getElementById('stopBtn').disabled = true;
  document.getElementById('status').innerText = "Espelhamento parado.";
};

// Quando um espectador entra, o servidor encaminha 'viewer_joined' para o broadcaster (aqui)
socket.on('viewer_joined', async (viewerId) => {
  console.log("Viewer joined:", viewerId);
  if (!localStream) {
    // sem stream — não criar pc
    socket.emit('no_stream', viewerId);
    return;
  }

  // cria RTCPeerConnection para este viewer
  const pc = new RTCPeerConnection({
    iceServers: [{ urls: ["stun:stun.l.google.com:19302"] }]
  });

  // enviar ice candidates para viewer via servidor
  pc.onicecandidate = (event) => {
    if (event.candidate) {
      socket.emit('ice_candidate_from_broadcaster', { to: viewerId, candidate: event.candidate });
    }
  };

  // adiciona tracks da tela para a pc
  localStream.getTracks().forEach(track => pc.addTrack(track, localStream));

  // cria offer
  const offer = await pc.createOffer();
  await pc.setLocalDescription(offer);

  // guarda pc
  pcs[viewerId] = pc;

  // envia offer ao viewer (via servidor)
  socket.emit('offer', { to: viewerId, sdp: pc.localDescription });
});

// recebe answer dos viewers
socket.on('answer', async (data) => {
  const viewerId = data.from;
  const sdp = data.sdp;
  const pc = pcs[viewerId];
  if (!pc) {
    console.warn("PC não encontrado para viewer", viewerId);
    return;
  }
  await pc.setRemoteDescription(new RTCSessionDescription(sdp));
  console.log("Answer aplicado para", viewerId);
});

// recebe ice candidates do viewer
socket.on('ice_candidate_from_viewer', async (data) => {
  const viewerId = data.from;
  const candidate = data.candidate;
  const pc = pcs[viewerId];
  if (pc) {
    try { await pc.addIceCandidate(candidate); } catch(e) { console.warn(e); }
  }
});

// quando viewer desconecta, servidor notifica para limpar pc
socket.on('viewer_left', (viewerId) => {
  if (pcs[viewerId]) {
    pcs[viewerId].close();
    delete pcs[viewerId];
  }
  console.log("Viewer left:", viewerId);
});

</script>
</body>
</html>
"""

# HTML do espectador (assistir)
ASSISTIR_HTML = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Assistir Apresentação</title>
  <script src="//cdnjs.cloudflare.com/ajax/libs/socket.io/4.6.1/socket.io.min.js"></script>
  <style>
    body{font-family:Arial;margin:20px;text-align:center;}
    video{width:90vw;height:70vh;border:3px solid #007bff;border-radius:6px;margin-top:15px;}
    #status {
        font-size: 20px;
        font-weight: bold;
        margin-bottom: 10px;
    }
  </style>
</head>
<body>
  <h2>👀 Assistir Apresentação</h2>
  <div id="status">⚪ Aguardando apresentador...</div>
  <video id="remoteVideo" autoplay playsinline controls></video>
  <p id="info"></p>

<script>
const socket = io();
let pc = null;
const remoteVideo = document.getElementById('remoteVideo');
const statusDiv = document.getElementById('status');

socket.on('connect', () => {
  socket.emit('watcher');
  statusDiv.textContent = "⚪ Aguardando apresentador...";
});

socket.on('broadcast_status', (data) => {
  if (data.active) {
    statusDiv.textContent = "🔴 Transmissão Ativa";
    statusDiv.style.color = "red";
  } else {
    statusDiv.textContent = "⚪ Aguardando apresentador...";
    statusDiv.style.color = "gray";
  }
});

socket.on('offer', async (data) => {
  const from = data.from;
  const sdp = data.sdp;

  pc = new RTCPeerConnection({ iceServers: [{ urls: ["stun:stun.l.google.com:19302"] }] });

  pc.ontrack = (event) => {
    remoteVideo.srcObject = event.streams[0];
  };

  pc.onicecandidate = (event) => {
    if (event.candidate) {
      socket.emit('ice_candidate_from_viewer', { to: from, candidate: event.candidate });
    }
  };

  await pc.setRemoteDescription(new RTCSessionDescription(sdp));
  const answer = await pc.createAnswer();
  await pc.setLocalDescription(answer);
  socket.emit('answer', { to: from, sdp: pc.localDescription });
  statusDiv.textContent = "🔴 Transmissão Ativa";
  statusDiv.style.color = "red";
});

socket.on('ice_candidate_from_broadcaster', async (data) => {
  const candidate = data.candidate;
  if (pc) {
    try { await pc.addIceCandidate(candidate); } catch(e) { console.warn(e); }
  }
});

socket.on('no_stream', () => {
  statusDiv.textContent = "⚪ Aguardando apresentador...";
  statusDiv.style.color = "gray";
  remoteVideo.srcObject = null;
});

window.addEventListener('beforeunload', () => {
  socket.close();
  if (pc) pc.close();
});
</script>
</body>
</html>
"""

# ----------------- SOCKET.IO EVENTS (sinalização) -----------------

# quando um cliente declara-se broadcaster (admin)
@socketio.on('broadcaster')
def handle_broadcaster():
    join_room(ROOM)
    emit('broadcaster_ready', {'broadcaster_id': request.sid}, room=request.sid)
    emit('broadcast_status', {'active': True}, broadcast=True)
    print("📡 Broadcaster ativo:", request.sid)


# viewer indica que quer ver (entra na sala)
@socketio.on('watcher')
def handle_watcher():
    watcher_sid = request.sid
    join_room(ROOM)
    print("👀 Viewer conectado:", watcher_sid)
    # informa o broadcaster que um viewer entrou — encaminha o watcher id
    # envia apenas para todos na sala exceto o watcher (broadcaster receberá)
    emit('viewer_joined', watcher_sid, room=ROOM, include_self=False)

# broadcaster envia offer para viewer (servidor apenas retransmite)
@socketio.on('offer')
def handle_offer(data):
    # data: { to: viewerId, sdp: ... }
    target = data.get('to')
    sdp = data.get('sdp')
    if target:
        emit('offer', {'from': request.sid, 'sdp': sdp}, room=target)
        print("🔁 Offer reenviado do broadcaster para viewer", target)

# viewer envia answer para broadcaster (retransmite)
@socketio.on('answer')
def handle_answer(data):
    target = data.get('to')
    sdp = data.get('sdp')
    if target:
        emit('answer', {'from': request.sid, 'sdp': sdp}, room=target)
        print("🔁 Answer reenviado do viewer para broadcaster", target)

# ICE candidates: viewer -> broadcaster
@socketio.on('ice_candidate_from_viewer')
def handle_ice_from_viewer(data):
    target = data.get('to')
    candidate = data.get('candidate')
    if target:
        emit('ice_candidate_from_viewer', {'from': request.sid, 'candidate': candidate}, room=target)

# ICE candidates: broadcaster -> viewer
@socketio.on('ice_candidate_from_broadcaster')
def handle_ice_from_broadcaster(data):
    target = data.get('to')
    candidate = data.get('candidate')
    if target:
        emit('ice_candidate_from_broadcaster', {'from': request.sid, 'candidate': candidate}, room=target)

# broadcaster parou
@socketio.on('stop_broadcast')
def handle_stop():
    # informa todos os viewers que a transmissão terminou
    emit('no_stream', room=ROOM)
    # envia sinal global para todos os clientes (admin, usuários, visitantes)
    emit('broadcast_status', {'active': False}, broadcast=True)
    print("📴 Broadcaster parou:", request.sid)

# quando um cliente desconecta — informa broadcaster/others
@socketio.on('disconnect')
def handle_disconnect():
    sid = request.sid
    print("⛔ Desconectado:", sid)
    # informa broadcaster/clients que este saiu
    emit('viewer_left', sid, room=ROOM)
    # limpa a room
    try:
        leave_room(ROOM)
    except:
        pass

# ----------------- FIM: MÓDULO WebRTC -----------------

# -------------------- EXECUTAR --------------------
if __name__ == "__main__":
    # usa eventlet (instalado via pip install eventlet)
    socketio.run(app, host="0.0.0.0", port=5000, debug=True)
