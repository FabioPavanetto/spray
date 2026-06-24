import socket
from flask import Flask, render_template_string
from flask_socketio import SocketIO, emit

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*")

# --- PAGINA 1: DASHBOARD (PC) ---
DASHBOARD_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Muro Graffiti - Smart Anti-Glitch</title>
    <script src="https://cdn.socket.io/4.7.5/socket.io.min.js"></script>
    <style>
        body { margin: 0; background: #111; color: white; overflow: hidden; font-family: sans-serif; }
        canvas { position: absolute; top: 0; left: 0; width: 100vw; height: 100vh; }
        video { display: none; }
        #info { position: absolute; top: 10px; left: 10px; background: rgba(0,0,0,0.8); padding: 10px; border-radius: 5px; z-index: 10; font-size: 14px; border: 1px solid #333;}
        .stato { inline-size: 12px; block-size: 12px; display: inline-block; border-radius: 50%; vertical-align: middle; margin-right: 5px;}
    </style>
</head>
<body>
    <div id="info">
        <span id="stato-led" class="stato" style="background: gray;"></span> 
        <span id="stato-testo">Pronto</span> | 
        Cap: <strong id="info-ugello" style="color: #ffa500;">Medio</strong>
    </div>
    <video id="webcam" autoplay playsinline muted></video>
    <canvas id="muro"></canvas>

    <script>
        const socket = io();
        const video = document.getElementById('webcam');
        const canvas = document.getElementById('muro');
        const ctx = canvas.getContext('2d');

        let coloreCorrente = '#ff0000';
        let staSpruzzando = false;
        
        let raggioSpray = 110;
        let opacitaSpray = 0.08;
        let tipoUgello = 'medio';

        let ultimoX = -1;
        let ultimoY = -1;

        socket.on('comando_bomboletta', (data) => {
            coloreCorrente = data.colore;
            staSpruzzando = data.spruzzo;
            tipoUgello = data.ugello;
            
            if (data.ugello === 'sottile') {
                raggioSpray = 75;      
                opacitaSpray = 0.14;   
                document.getElementById('info-ugello').innerText = "Sottile";
            } else if (data.ugello === 'medio') {
                raggioSpray = 110;     
                opacitaSpray = 0.08; 
                document.getElementById('info-ugello').innerText = "Medio";
            } else if (data.ugello === 'forte') {
                raggioSpray = 150;     
                opacitaSpray = 0.05;   
                document.getElementById('info-ugello').innerText = "Forte";
            }

            const led = document.getElementById('stato-led');
            led.style.background = staSpruzzando ? coloreCorrente : 'gray';
            document.getElementById('stato-testo').innerText = staSpruzzando ? "Spruzzo Attivo" : "Pronto";
        });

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

                let maxLuminosita = 0;
                let targetX = -1, targetY = -1;

                for (let i = 0; i < pixel.length; i += 4) {
                    const luminosita = 0.2126 * pixel[i] + 0.7152 * pixel[i+1] + 0.0722 * pixel[i+2];
                    if (luminosita > maxLuminosita && luminosita > 245) {
                        maxLuminosita = luminosita;
                        const indice = i / 4;
                        targetX = indice % tempCanvas.width;
                        targetY = Math.floor(indice / tempCanvas.width);
                    }
                }

                if (targetX !== -1 && targetY !== -1 && staSpruzzando) {
                    const mappaX = (targetX / tempCanvas.width) * canvas.width;
                    const mappaY = (targetY / tempCanvas.height) * canvas.height;

                    if (ultimoX === -1 || ultimoY === -1) {
                        disegnaSprayRealistico(mappaX, mappaY, coloreCorrente);
                    } else {
                        const distanza = Math.hypot(mappaX - ultimoX, mappaY - ultimoY);
                        
                        // SOGLIA ANTI-RIGA: Se la distanza è maggiore di 250 pixel, 
                        // significa che la luce è rientrata nell'inquadratura dopo essere sparita.
                        // Non colleghiamo i punti con una linea, disegnamo solo il punto d'arrivo.
                        if (distanza > 250) { 
                            disegnaSprayRealistico(mappaX, mappaY, coloreCorrente);
                        } else {
                            // Movimento fluido normale: uniamo i punti intermedi
                            const passo = Math.max(4, raggioSpray / 3.5); 
                            const numeroPassi = Math.ceil(distanza / passo);

                            for (let i = 1; i <= numeroPassi; i++) {
                                const t = i / numeroPassi;
                                const interpX = ultimoX + (mappaX - ultimoX) * t;
                                const interpY = ultimoY + (mappaY - ultimoY) * t;
                                disegnaSprayRealistico(interpX, interpY, coloreCorrente);
                            }
                        }
                    }

                    ultimoX = mappaX;
                    ultimoY = mappaY;
                } else {
                    ultimoX = -1;
                    ultimoY = -1;
                }
            }
            requestAnimationFrame(loop);
        }

        function hexToRgb(hex) {
            const result = /^#?([a-f\\d]{2})([a-f\\d]{2})([a-f\\d]{2})$/i.exec(hex);
            return result ? {
                r: parseInt(result[1], 16),
                g: parseInt(result[2], 16),
                b: parseInt(result[3], 16)
            } : {r: 255, g: 0, b: 0};
        }

        function disegnaSprayRealistico(x, y, coloreHex) {
            const rgb = hexToRgb(coloreHex);
            const gradiente = ctx.createRadialGradient(x, y, 0, x, y, raggioSpray);
            
            gradiente.addColorStop(0, `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${opacitaSpray})`);
            gradiente.addColorStop(0.3, `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${opacitaSpray * 0.4})`);
            gradiente.addColorStop(1, `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, 0)`);

            ctx.fillStyle = gradiente;
            ctx.beginPath();
            ctx.arc(x, y, raggioSpray, 0, Math.PI * 2);
            ctx.fill();

            if (Math.random() < 0.3) { 
                ctx.fillStyle = `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${opacitaSpray * 1.5})`;
                const numGocceExtra = tipoUgello === 'forte' ? 6 : (tipoUgello === 'medio' ? 4 : 2);
                
                for (let i = 0; i < numGocceExtra; i++) {
                    const angolo = Math.random() * Math.PI * 2;
                    const raggioOltre = Math.random() * raggioSpray * 1.15; 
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

# --- PAGINA 2: CONTROLLER (TELEFONO) ---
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
        .color-palette, .ugello-palette { display: flex; justify-content: center; gap: 15px; margin-top: 10px; }
        .color-btn { inline-size: 55px; block-size: 55px; border-radius: 50%; border: 3px solid transparent; cursor: pointer; }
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
        </div>
    </div>

    <div class="section">
        <h3>Tipo di Ugello (Cap)</h3>
        <div class="ugello-palette">
            <button class="ugello-btn" onclick="cambiaUgello('sottile', this)">Sottile</button>
            <button class="ugello-btn active" onclick="cambiaUgello('medio', this)">Medio</button>
            <button class="ugello-btn" onclick="cambiaUgello('forte', this)">Forte</button>
        </div>
    </div>

    <button id="spray-btn">SPRUZZA 💨</button>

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
    print(f"🚀 SERVER ANTI-GLITCH ATTIVO!")
    print(f"1. Sul PC apri:      http://localhost:5000")
    print(f"2. Sul TELEFONO apri: http://{ip_locale}:5000/controller")
    print("="*50 + "\n")
    
    socketio.run(app, host='0.0.0.0', port=8000)