import socket
from flask import Flask, render_template_string, request
from flask_socketio import SocketIO, emit

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*")

# --- PAGINA 1: DASHBOARD MULTIPLAYER (PC) ---
DASHBOARD_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Muro Graffiti - MULTIPLAYER</title>
    <script src="https://cdn.socket.io/4.7.5/socket.io.min.js"></script>
    <style>
        body { margin: 0; background: #111; color: white; overflow: hidden; font-family: sans-serif; }
        canvas { position: absolute; top: 0; left: 0; width: 100vw; height: 100vh; }
        video { display: none; }
        #info { position: absolute; top: 10px; left: 10px; background: rgba(0,0,0,0.8); padding: 10px; border-radius: 5px; z-index: 10; font-size: 14px; border: 1px solid #333;}
        .user-tag { display: inline-block; margin-right: 10px; padding: 2px 6px; border-radius: 3px; font-weight: bold; font-size: 12px; }
    </style>
</head>
<body>
    <div id="info">
        Spray : <span id="lista-utenti">Nessuno</span>
    </div>
    <video id="webcam" autoplay playsinline muted></video>
    <canvas id="muro"></canvas>

    <script>
        const socket = io();
        const video = document.getElementById('webcam');
        const canvas = document.getElementById('muro');
        const ctx = canvas.getContext('2d');

        // DATABASE DI TUTTI I TELEFONI CONNESSI
        let WRITERS = {};

        // Quando un telefono cambia stato (colore, spray, ugello), aggiorniamo il suo profilo sul PC
        socket.on('comando_bomboletta', (data) => {
            const id = data.id;
            
            if (!WRITERS[id]) {
                // Se è un nuovo telefono, inizializziamo i suoi dati di tracciamento
                WRITERS[id] = { ultimoX: -1, ultimoY: -1 };
            }
            
            WRITERS[id].colore = data.colore;
            WRITERS[id].spruzzo = data.spruzzo;
            WRITERS[id].tipoUgello = data.ugello;

            // Applica le scale di dimensioni per questo specifico utente
            if (data.ugello === 'sottile') { WRITERS[id].raggio = 75; WRITERS[id].opacita = 0.14; }
            else if (data.ugello === 'medio') { WRITERS[id].raggio = 110; WRITERS[id].opacita = 0.08; }
            else if (data.ugello === 'forte') { WRITERS[id].raggio = 150; WRITERS[id].opacita = 0.05; }

            aggiornaInterfacciaInfo();
        });

        function aggiornaInterfacciaInfo() {
            const container = document.getElementById('lista-utenti');
            container.innerHTML = '';
            Object.keys(WRITERS).forEach(id => {
                const w = WRITERS[id];
                if (w.spruzzo) {
                    // Se il colore è nero, il testo diventa bianco per contrasto
                    const coloreTesto = w.colore === '#000000' ? '#fff' : '#000';
                    container.innerHTML += `<span class="user-tag" style="background: ${w.colore}; color: ${coloreTesto}; border: 1px solid #555;">${id.substring(0,4)}... 💨</span>`;
                }
            });
            if(container.innerHTML === '') container.innerText = 'In attesa di spruzzo...';
        }

        function resetCanvas() {
            canvas.width = window.innerWidth;
            canvas.height = window.innerHeight;
            ctx.fillStyle = '#141414';
            ctx.fillRect(0, 0, canvas.width, canvas.height);
        }
        window.addEventListener('resize', resetCanvas);
        resetCanvas();

        navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 } })
            .then(stream => { video.srcObject = stream; loop(); })
            .catch(err => alert("Errore Webcam: " + err.name));

        function loop() {
            const tempCanvas = document.createElement('canvas');
            tempCanvas.width = video.videoWidth;
            tempCanvas.height = video.videoHeight;
            const tempCtx = tempCanvas.getContext('2d');
            
            if (video.videoWidth > 0) {
                tempCtx.translate(tempCanvas.width, 0);
                tempCtx.scale(-1, 1);
                tempCtx.drawImage(video, 0, 0, tempCanvas.width, tempCanvas.height);

                const frame = tempCtx.getImageData(0, 0, tempCanvas.width, tempCanvas.height);
                const pixel = frame.data;

                // --- ALGORITMO DI BLOB DETECTION MULTI-LUCE ---
                let puntiLuminosi = [];
                let saltoPixel = 3; // Ottimizzazione: saltiamo pixel per mantenere i 60 FPS fluidi

                for (let y = 0; y < tempCanvas.height; y += saltoPixel) {
                    for (let x = 0; x < tempCanvas.width; x += saltoPixel) {
                        let i = (y * tempCanvas.width + x) * 4;
                        let luminosita = 0.2126 * pixel[i] + 0.7152 * pixel[i+1] + 0.0722 * pixel[i+2];
                        
                        if (luminosita > 245) {
                            // Verifichiamo se questo pixel fa già parte di una sorgente luminosa vicina
                            let raggruppato = false;
                            for (let b of puntiLuminosi) {
                                if (Math.hypot(x - b.cx, y - b.cy) < 45) { // Raggio del cluster di luce
                                    b.xSum += x; b.ySum += y; b.count++;
                                    b.cx = b.xSum / b.count; b.cy = b.ySum / b.count; // Aggiorna centroide
                                    raggruppato = true;
                                    break;
                                }
                            }
                            if (!raggruppato && puntiLuminosi.length < 6) { // Massimo 6 luci simultanee
                                puntiLuminosi.push({ cx: x, cy: y, xSum: x, ySum: y, count: 1 });
                            }
                        }
                    }
                }

                // Mappiamo i centroidi rilevati sulle coordinate reali del Canvas gigante del PC
                let sorgentiLuce = puntiLuminosi.map(b => ({
                    x: (b.cx / tempCanvas.width) * canvas.width,
                    y: (b.cy / tempCanvas.height) * canvas.height,
                    assegnato: false
                }));

                // --- CORRELAZIONE LUCI -> SMARTPHONE ---
                // Fase 1: Chi stava già spruzzando cerca la luce più vicina alla sua ultima posizione nota
                Object.keys(WRITERS).forEach(id => {
                    let w = WRITERS[id];
                    if (!w.spruzzo) { w.ultimoX = -1; w.ultimoY = -1; return; }

                    if (w.ultimoX !== -1 && w.ultimoY !== -1) {
                        let miglioreSorgente = null;
                        let minDistanza = 180; // Massima distanza di inseguimento frame-by-frame

                        sorgentiLuce.forEach(luce => {
                            if (!luce.assegnato) {
                                let dist = Math.hypot(luce.x - w.ultimoX, luce.y - w.ultimoY);
                                if (dist < minDistanza) { minDistanza = dist; miglioreSorgente = luce; }
                            }
                        });

                        if (miglioreSorgente) {
                            miglioreSorgente.assegnato = true;
                            gestisciDisegnoWriters(w, miglioreSorgente.x, miglioreSorgente.y);
                        }
                    }
                });

                // Fase 2: Chi ha appena iniziato a spruzzare prende una qualsiasi delle luci rimaste libere
                Object.keys(WRITERS).forEach(id => {
                    let w = WRITERS[id];
                    if (!w.spruzzo || (w.ultimoX !== -1 && w.ultimoY !== -1)) return;

                    let luceLibera = sorgentiLuce.find(l => !l.assegnato);
                    if (luceLibera) {
                        luceLibera.assegnato = true;
                        gestisciDisegnoWriters(w, luceLibera.x, luceLibera.y);
                    }
                });
            }
            requestAnimationFrame(loop);
        }

        // Funzione che gestisce l'interpolazione fluida per ogni singolo Writer
        function gestisciDisegnoWriters(w, nuovaX, nuovaY) {
            if (w.ultimoX === -1 || w.ultimoY === -1) {
                disegnaSprayRealistico(nuovaX, nuovaY, w.raggio, w.opacita, w.colore, w.tipoUgello);
            } else {
                const distanza = Math.hypot(nuovaX - w.ultimoX, nuovaY - w.ultimoY);
                
                if (distanza > 280) { // Salto Anti-Glitch se esce dallo schermo
                    disegnaSprayRealistico(nuovaX, nuovaY, w.raggio, w.opacita, w.colore, w.tipoUgello);
                } else {
                    const passo = Math.max(4, w.raggio / 3.5); 
                    const numeroPassi = Math.ceil(distanza / passo);

                    for (let i = 1; i <= numeroPassi; i++) {
                        const t = i / numeroPassi;
                        const interpX = w.ultimoX + (nuovaX - w.ultimoX) * t;
                        const interpY = w.ultimoY + (nuovaY - w.ultimoY) * t;
                        disegnaSprayRealistico(interpX, interpY, w.raggio, w.opacita, w.colore, w.tipoUgello);
                    }
                }
            }
            w.ultimoX = nuovaX; w.ultimoY = nuovaY;
        }

        function hexToRgb(hex) {
            const result = /^#?([a-f\\d]{2})([a-f\\d]{2})([a-f\\d]{2})$/i.exec(hex);
            return result ? { r: parseInt(result[1], 16), g: parseInt(result[2], 16), b: parseInt(result[3], 16) } : {r: 255, g: 0, b: 0};
        }

        function disegnaSprayRealistico(x, y, raggio, opacita, coloreHex, tipoUgello) {
            const rgb = hexToRgb(coloreHex);
            const gradiente = ctx.createRadialGradient(x, y, 0, x, y, raggio);
            
            gradiente.addColorStop(0, `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${opacita})`);
            gradiente.addColorStop(0.3, `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${opacita * 0.4})`);
            gradiente.addColorStop(1, `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, 0)`);

            ctx.fillStyle = gradiente;
            ctx.beginPath(); ctx.arc(x, y, raggio, 0, Math.PI * 2); ctx.fill();

            if (Math.random() < 0.3) { 
                ctx.fillStyle = `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${opacita * 1.5})`;
                const numGocceExtra = tipoUgello === 'forte' ? 5 : (tipoUgello === 'medio' ? 3 : 1);
                for (let i = 0; i < numGocceExtra; i++) {
                    const angolo = Math.random() * Math.PI * 2;
                    const raggioOltre = Math.random() * raggio * 1.15; 
                    ctx.beginPath();
                    const dimensioneGoccia = tipoUgello === 'forte' ? (Math.random() * 2.0 + 0.5) : (Math.random() * 1.2 + 0.3);
                    ctx.arc(x + Math.cos(angolo) * raggioOltre, y + Math.sin(angolo) * raggioOltre, dimensioneGoccia, 0, Math.PI * 2);
                    ctx.fill();
                }
            }
        }
    </script>
</body>
</html>
"""

# --- PAGINA 2: CONTROLLER SMARTPHONE (IDENTICA) ---
CONTROLLER_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Bomboletta Spray - Telecomando</title>
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
    <script src="https://cdn.socket.io/4.7.5/socket.io.min.js"></script>
    <style>
        body { margin: 0; background: #222; color: white; font-family: sans-serif; display: flex; flex-direction: column; align-items: center; justify-content: space-around; block-size: 100vh; user-select: none; }
        .section { text-align: center; width: 100%; }
        .color-palette, .ugello-palette { 
            display: flex; 
            justify-content: center; 
            gap: 10px;          /* Ridotto il divario da 15px a 10px per recuperare spazio */
            margin-top: 10px; 
            flex-wrap: wrap;    /* Se lo schermo è minuscolo, manda i bottoni a capo invece di romperli */
        }
        .color-btn { 
            inline-size: 46px;  /* Ridotto il diametro da 55px a 46px così i 6 colori stanno tutti in riga su ogni telefono */
            block-size: 46px;   
            border-radius: 50%; 
            border: 3px solid transparent; 
            cursor: pointer; 
            flex-shrink: 0;     /* BLOCCO ANTI-OVALE: impedisce tassativamente a Flexbox di schiacciare i cerchi */
        }
        .color-btn.active { border-color: white; transform: scale(1.1); }
        .ugello-btn { background: #444; color: #ccc; border: 2px solid #555; padding: 12px 20px; border-radius: 8px; font-weight: bold; font-size: 0.9rem; cursor: pointer; min-inline-size: 80px;}
        .ugello-btn.active { background: #ffa500; color: black; border-color: white; transform: scale(1.05); }
        #spray-btn { inline-size: 85%; block-size: 35%; background: #ff4757; border: none; border-radius: 20px; color: white; font-size: 2rem; font-weight: bold; text-transform: uppercase; box-shadow: 0 10px #ff2137; cursor: pointer; transition: 0.1s; -webkit-user-select: none; }
        #spray-btn:active { box-shadow: 0 2px #ff2137; transform: translateY(8px); background: #ff2137; }
        h3 { margin: 0; font-size: 1.1rem; color: #aaa; text-transform: uppercase; letter-spacing: 1px;}
    </style>
</head>
<body>
    <div class="section">
        <h3>Colore Vernice</h3>
        <div class="color-palette">
            <div class="color-btn active" style="background: #ff0000;" onclick="cambiaColore('#ff0000', this)"></div>
            <div class="color-btn" style="background: #00ff00;" onclick="cambiaColore('#00ff00', this)"></div>
            <div class="color-btn" style="background: #0000ff;" onclick="cambiaColore('#0000ff', this)"></div>
            <div class="color-btn" style="background: #ffff00;" onclick="cambiaColore('#ffff00', this)"></div>
            <div class="color-btn" style="background: #ffffff;" onclick="cambiaColore('#ffffff', this)"></div>
            <div class="color-btn" style="background: #000000; border: 1px solid #444;" onclick="cambiaColore('#000000', this)"></div>
        </div>
    </div>

    <div class="section">
        <h3>Tipo di Ugello</h3>
        <div class="ugello-palette">
            <button class="ugello-btn" onclick="cambiaUgello('sottile', this)">Sottile</button>
            <button class="ugello-btn active" onclick="cambiaUgello('medio', this)">Medio</button>
            <button class="ugello-btn" onclick="cambiaUgello('forte', this)">Forte</button>
        </div>
    </div>

    <button id="spray-btn">SPRAY</button>

    <script>
        const socket = io();
        let coloreSelezionato = '#ff0000';
        let ugelloSelezionato = 'medio';
        let staSpruzzando = false;

        const btn = document.getElementById('spray-btn');

        function cambiaColore(hex, elemento) {
            coloreSelezionato = hex;
            document.querySelectorAll('.color-btn').forEach(b => b.classList.remove('active'));
            elemento.classList.add('active');
            inviaStato();
        }

        function cambiaUgello(tipo, elemento) {
            ugelloSelezionato = tipo;
            document.querySelectorAll('.ugello-btn').forEach(b => b.classList.remove('active'));
            elemento.classList.add('active');
            inviaStato();
        }

        function inviaStato() {
            socket.emit('stato_bomboletta', {
                colore: coloreSelezionato,
                ugello: ugelloSelezionato,
                spruzzo: staSpruzzando
            });
        }

        const attivaSpruzzo = (e) => { e.preventDefault(); staSpruzzando = true; inviaStato(); };
        const disattivaSpruzzo = (e) => { e.preventDefault(); staSpruzzando = false; inviaStato(); };

        btn.addEventListener('mousedown', attivaSpruzzo);
        btn.addEventListener('mouseup', disattivaSpruzzo);
        btn.addEventListener('touchstart', attivaSpruzzo);
        btn.addEventListener('touchend', disattivaSpruzzo);
    </script>
</body>
</html>
"""

@app.route('/')
def pc_dashboard():
    return render_template_string(DASHBOARD_HTML)

@app.route('/controller')
def mobile_controller():
    return render_template_string(CONTROLLER_HTML)

@socketio.on('stato_bomboletta')
def handle_bomboletta(data):
    # INIETTIAMO L'ID UNICO DEL TELEFONO EMITTENTE (Preso dalla sessione socket)
    data['id'] = request.sid
    emit('comando_bomboletta', data, broadcast=True)

if __name__ == '__main__':
    import socket as s_lib
    s = s_lib.socket(s_lib.AF_INET, s_lib.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))
        ip_locale = s.getsockname()[0]
    except Exception:
        ip_locale = '127.0.0.1'
    finally:
        s.close()
    
    print("\n" + "="*50)
    print(f"🚀 SERVER GRAFFITI MULTIPLAYER ATTIVO!")
    print(f"1. Sul PC apri:      http://localhost:5000")
    print(f"2. Connetti i telefoni su: http://{ip_locale}:5000/controller")
    print("="*50 + "\n")
    
    socketio.run(app, host='0.0.0.0', port=8000)