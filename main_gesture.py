from flask import Flask, render_template_string

app = Flask(__name__)

# --- INTERFACCIA CON BLOCCO DI SICUREZZA 2 SECONDI POST-CANCELLAZIONE ---
DASHBOARD_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Muro Graffiti AI - Calibrazione Naturale</title>
    <script src="https://cdn.jsdelivr.net/npm/@mediapipe/camera_utils/camera_utils.js" crossorigin="anonymous"></script>
    <script src="https://cdn.jsdelivr.net/npm/@mediapipe/hands/hands.js" crossorigin="anonymous"></script>
    
    <style>
        body { margin: 0; background: #111; color: white; overflow: hidden; font-family: sans-serif; }
        canvas { position: absolute; top: 0; left: 0; width: 100vw; height: 100vh; z-index: 1; }
        video { display: none; }
        
        /* Pannello di Controllo Interfaccia */
        #ui-controllo { 
            position: absolute; 
            top: 20px; 
            left: 20px; 
            background: rgba(0,0,0,0.85); 
            padding: 15px 25px; 
            border-radius: 12px; 
            z-index: 10; 
            font-size: 16px; 
            border: 1px solid #444;
            box-shadow: 0 4px 20px rgba(0,0,0,0.6);
            display: flex;
            align-items: center;
            gap: 20px;
            pointer-events: none;
        }
        #anteprima-colore {
            width: 35px;
            height: 35px;
            border-radius: 50%;
            border: 2px solid white;
            box-shadow: 0 0 10px rgba(255,255,255,0.3);
            transition: background 0.2s;
        }
        .blocco-info { display: flex; flex-direction: column; }
        .blocco-info span { font-size: 11px; color: #888; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 2px;}
        .blocco-info strong { font-size: 16px; color: #fff; }
        #tag-stato { color: #ffa500; font-weight: bold; }
    </style>
</head>
<body>

    <div id="ui-controllo">
        <div id="anteprima-colore" style="background: #ff0000;"></div>
        <div class="blocco-info">
            <span>Colore Vernice</span>
            <strong id="nome-colore">ROSSO</strong>
        </div>
        <div style="border-left: 1px solid #333; height: 35px;"></div>
        <div class="blocco-info">
            <span>Gesto Rilevato</span>
            <strong id="tag-stato">Inizializzazione...</strong>
        </div>
    </div>

    <video id="webcam" autoplay playsinline muted></video>
    <canvas id="muro"></canvas>

    <script>
        const video = document.getElementById('webcam');
        const canvas = document.getElementById('muro');
        const ctx = canvas.getContext('2d');

        // Palette dei colori ciclica
        const PALETTE = [
            { hex: '#ff0000', nome: 'Rosso' },
            { hex: '#00ff00', nome: 'Verde' },
            { hex: '#0000ff', nome: 'Blu' },
            { hex: '#ffff00', nome: 'Giallo' },
            { hex: '#ffffff', nome: 'Bianco' },
            { hex: '#000000', nome: 'Nero (Outline)' }
        ];
        
        let indiceColore = 0;
        let dueDitaPrecedente = false; 
        
        // Filtro di stabilizzazione Passa-Basso
        let ultimoX = -1;
        let ultimoY = -1;
        let smoothedX = -1;
        let smoothedY = -1;
        const SMOOTHING = 0.20; 

        // GESTIONE TIMER SICUREZZA CAMBIO COLORE
        let tempoInizioDueDita = 0;
        let coloreCambiatoInQuestoGesto = false;

        // GESTIONE CODA PER ANALISI VELOCITÀ DELLO SWIPE (CANCELLAZIONE)
        let cronologiaSwipe = [];
        let ultimoResetTempo = 0; // Memorizza il timestamp dell'ultima cancellazione avvenuta

        function aggiornaUI() {
            const col = PALETTE[indiceColore];
            document.getElementById('anteprima-colore').style.background = col.hex;
            document.getElementById('nome-colore').innerText = col.nome.toUpperCase();
        }

        function resetCanvas() {
            canvas.width = window.innerWidth;
            canvas.height = window.innerHeight;
            ctx.fillStyle = '#141414';
            ctx.fillRect(0, 0, canvas.width, canvas.height);
        }
        window.addEventListener('resize', resetCanvas);
        resetCanvas();

        // --- PIPELINE DI ELABORAZIONE AI (MEDIAPIPE) ---
        function onResults(results) {
            if (results.multiHandLandmarks && results.multiHandLandmarks.length > 0) {
                const landmarks = results.multiHandLandmarks[0];
                const wrist = landmarks[0]; 

                // Mirino sulla punta dell'indice (Punto 8)
                const puntaIndice = landmarks[8];
                const mappaX = (1 - puntaIndice.x) * canvas.width;
                const mappaY = puntaIndice.y * canvas.height;

                // Stabilizzatore anti-tremolio
                if (smoothedX === -1 || smoothedY === -1) {
                    smoothedX = mappaX;
                    smoothedY = mappaY;
                } else {
                    smoothedX = smoothedX * (1 - SMOOTHING) + mappaX * SMOOTHING;
                    smoothedY = smoothedY * (1 - SMOOTHING) + mappaY * SMOOTHING;
                }

                // Funzione matematica per calcolare la distanza Euclidea
                const calcolaDistanza = (p1, p2) => Math.hypot(p1.x - p2.x, p1.y - p2.y);

                // Logica di apertura dita basata sulla distanza dal polso (Invariante alle rotazioni)
                const indiceEsteso = calcolaDistanza(landmarks[8], wrist) > calcolaDistanza(landmarks[6], wrist);
                const medioEsteso  = calcolaDistanza(landmarks[12], wrist) > calcolaDistanza(landmarks[10], wrist);
                const ringEsteso   = calcolaDistanza(landmarks[16], wrist) > calcolaDistanza(landmarks[14], wrist);
                const pinkyEsteso  = calcolaDistanza(landmarks[20], wrist) > calcolaDistanza(landmarks[18], wrist);

                let ditaAperte = 0;
                if (indiceEsteso) ditaAperte++;
                if (medioEsteso) ditaAperte++;
                if (ringEsteso) ditaAperte++;
                if (pinkyEsteso) ditaAperte++;

                // --- FINESTRA DI TRACCIAMENTO COMPRESSA (Z-AXIS PER UN'ESCURSIONE DI 30 CM) ---
                const dimensioneMano = calcolaDistanza(landmarks[0], landmarks[9]);
                
                const minMano = 0.14; 
                const maxMano = 0.75; 
                
                let proporzioneDistanza = (dimensioneMano - minMano) / (maxMano - minMano);
                proporzioneDistanza = Math.max(0, Math.min(1, proporzioneDistanza)); 
                
                let raggioDinamicoLargo = 340 - (proporzioneDistanza * (340 - 90));
                let opacitaDinamicaLarga = Math.min(0.14, Math.max(0.03, 4.5 / raggioDinamicoLargo));

                // --- SISTEMA DI SICUREZZA: COOLDOWN POST-CANCELLAZIONE (2 SECONDI) ---
                const adesso = Date.now();
                if (adesso - ultimoResetTempo < 2000) {
                    const secondiMancanti = ((2000 - (adesso - ultimoResetTempo)) / 1000).toFixed(1);
                    document.getElementById('tag-stato').innerText = "🧹 ATTESA POST-PULIZIA (" + secondiMancanti + "s)";
                    document.getElementById('tag-stato').style.color = "#ff4757";
                    
                    // Resetta forzatamente tutti gli stati di disegno e tracciamento
                    ultimoX = -1; ultimoY = -1; smoothedX = -1; smoothedY = -1;
                    tempoInizioDueDita = 0; coloreCambiatoInQuestoGesto = false;
                    cronologiaSwipe = [];
                    return; // Esci anticipatamente dalla pipeline senza calcolare i gesti
                }

                // --- MACCHINA A STATI DEI GESTI ---
                
                // GESTO 1: PUGNO CHIUSO (0 dita) -> SPOSTAMENTO HOVER (Non scrive)
                if (ditaAperte === 0) {
                    dueDitaPrecedente = false;
                    tempoInizioDueDita = 0; 
                    coloreCambiatoInQuestoGesto = false;
                    cronologiaSwipe = []; 
                    
                    document.getElementById('tag-stato').innerText = "👊 SPOSTAMENTO (HOVER)";
                    document.getElementById('tag-stato').style.color = "#aaa";
                    ultimoX = -1; ultimoY = -1; smoothedX = -1; smoothedY = -1;
                } 
                
                // GESTO 2: DUE DITA ALZATE (✌️) -> Cambia Colore (Richiede 2 secondi stabili)
                else if (indiceEsteso && medioEsteso && ditaAperte === 2) {
                    cronologiaSwipe = []; 
                    if (tempoInizioDueDita === 0) {
                        tempoInizioDueDita = Date.now(); 
                    }

                    const tempoTrascorsco = Date.now() - tempoInizioDueDita;

                    if (tempoTrascorsco >= 1000) { // Corretto a 2000ms pieni
                        if (!coloreCambiatoInQuestoGesto) {
                            indiceColore = (indiceColore + 1) % PALETTE.length;
                            aggiornaUI();
                            coloreCambiatoInQuestoGesto = true; 
                        }
                        document.getElementById('tag-stato').innerText = "✌️ COLORE CAMBIATO!";
                        document.getElementById('tag-stato').style.color = "#2ed573"; 
                    } else {
                        const secondiMancanti = ((1000 - tempoTrascorsco) / 1000).toFixed(1);
                        document.getElementById('tag-stato').innerText = "✌️ TIENI PREMUTO (" + secondiMancanti + "s)";
                        document.getElementById('tag-stato').style.color = "#ffa500"; 
                    }
                    ultimoX = -1; ultimoY = -1; smoothedX = -1; smoothedY = -1;
                }
                
                // GESTO 3: SOLO UN DITO (☝️) -> Spray Fine (Fisso a 20px per contorni netti)
                else if (indiceEsteso && ditaAperte === 1) {
                    dueDitaPrecedente = false;
                    tempoInizioDueDita = 0; 
                    coloreCambiatoInQuestoGesto = false;
                    cronologiaSwipe = []; 

                    document.getElementById('tag-stato').innerText = "☝️ SPRAY FINE (20px)";
                    document.getElementById('tag-stato').style.color = "#2ed573";
                    
                    gestisciSpruzzoFluido(smoothedX, smoothedY, 20, 0.20); 
                } 
                
                // GESTO 4: MANO APERTA (🖐️) -> Spray o Calcolo Swipe per Cancellare
                else if (ditaAperte >= 3) {
                    dueDitaPrecedente = false;
                    tempoInizioDueDita = 0; 
                    coloreCambiatoInQuestoGesto = false;

                    // --- CALCOLO VETTORE DI VELOCITÀ SWIPE (Destra -> Sinistra) ---
                    const tempoAttuale = Date.now();
                    cronologiaSwipe.push({ x: mappaX, t: tempoAttuale });
                    
                    cronologiaSwipe = cronologiaSwipe.filter(p => tempoAttuale - p.t < 250);

                    let cancellazioneEseguita = false;

                    if (cronologiaSwipe.length > 2) {
                        const prima = cronologiaSwipe[0];
                        const ultima = cronologiaSwipe[cronologiaSwipe.length - 1];
                        
                        const deltaX = prima.x - ultima.x; 
                        const deltaT = ultima.t - prima.t;

                        if (deltaX > canvas.width * 0.30 && deltaT > 40) {
                            resetCanvas();
                            cronologiaSwipe = []; 
                            ultimoX = -1; ultimoY = -1; 
                            cancellazioneEseguita = true;
                            ultimoResetTempo = Date.now(); // Innesca il blocco di sicurezza di 2 secondi

                            document.getElementById('tag-stato').innerText = "🧹 MURO CANCELLATO!";
                            document.getElementById('tag-stato').style.color = "#ff4757";
                        }
                    }

                    if (!cancellazioneEseguita) {
                        document.getElementById('tag-stato').innerText = "🖐️ SPRAY DINAMICO (" + Math.round(rArrow = raggioDinamicoLargo) + "px)";
                        document.getElementById('tag-stato').style.color = "#1e90ff";
                        gestisciSpruzzoFluido(smoothedX, smoothedY, raggioDinamicoLargo, opacitaDinamicaLarga); 
                    }
                } 
                
                else {
                    dueDitaPrecedente = false;
                    tempoInizioDueDita = 0; 
                    coloreCambiatoInQuestoGesto = false;
                    cronologiaSwipe = [];
                    ultimoX = -1; ultimoY = -1;
                }
            } else {
                dueDitaPrecedente = false;
                tempoInizioDueDita = 0; 
                coloreCambiatoInQuestoGesto = false;
                cronologiaSwipe = [];
                document.getElementById('tag-stato').innerText = "❓ NESSUNA MANO";
                document.getElementById('tag-stato').style.color = "#555";
                ultimoX = -1; ultimoY = -1; smoothedX = -1; smoothedY = -1;
            }
        }

        function gestisciSpruzzoFluido(nuovaX, nuovaY, raggio, opacita) {
            if (ultimoX === -1 || ultimoY === -1) {
                disegnaSprayRealistico(nuovaX, nuovaY, raggio, opacita);
            } else {
                const distanza = Math.hypot(nuovaX - ultimoX, nuovaY - ultimoY);
                if (distanza < 300) { 
                    const passo = Math.max(1.2, raggio / 12);
                    const numeroPassi = Math.ceil(distanza / passo);

                    for (let i = 1; i <= numeroPassi; i++) {
                        const t = i / numeroPassi;
                        const interpX = ultimoX + (nuovaX - ultimoX) * t;
                        const interpY = ultimoY + (nuovaY - ultimoY) * t;
                        disegnaSprayRealistico(interpX, interpY, raggio, opacita);
                    }
                }
            }
            ultimoX = nuovaX;
            ultimoY = nuovaY;
        }

        function hexToRgb(hex) {
            const result = /^#?([a-f\\d]{2})([a-f\\d]{2})([a-f\\d]{2})$/i.exec(hex);
            return result ? { r: parseInt(result[1], 16), g: parseInt(result[2], 16), b: parseInt(result[3], 16) } : {r: 255, g: 0, b: 0};
        }

        function disegnaSprayRealistico(x, y, raggio, opacita) {
            const rgb = hexToRgb(PALETTE[indiceColore].hex);
            const gradiente = ctx.createRadialGradient(x, y, 0, x, y, raggio);
            
            gradiente.addColorStop(0, `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${opacita})`);
            gradiente.addColorStop(0.3, `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${opacita * 0.3})`);
            gradiente.addColorStop(1, `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, 0)`);

            ctx.fillStyle = gradiente;
            ctx.beginPath(); ctx.arc(x, y, raggio, 0, Math.PI * 2); ctx.fill();

            if (Math.random() < 0.18) {
                ctx.fillStyle = `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${opacita * 1.4})`;
                const qtaGocce = raggio > 50 ? 3 : 1;
                for (let i = 0; i < qtaGocce; i++) {
                    const ang = Math.random() * Math.PI * 2;
                    const dist = Math.random() * raggio * 1.08;
                    ctx.beginPath();
                    ctx.arc(x + Math.cos(ang) * dist, y + Math.sin(ang) * dist, Math.random() * 1.2 + 0.3, 0, Math.PI * 2);
                    ctx.fill();
                }
            }
        }

        // Configurazione Google MediaPipe
        const hands = new Hands({locateFile: (file) => `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${file}`});
        hands.setOptions({
            maxNumHands: 1,
            modelComplexity: 1,
            minDetectionConfidence: 0.6,
            minTrackingConfidence: 0.6
        });
        hands.onResults(onResults);

        const camera = new Camera(video, {
            onFrame: async () => { await hands.send({image: video}); },
            width: 640,
            height: 480
        });
        
        camera.start().then(() => aggiornaUI());
    </script>
</body>
</html>
"""

@app.route('/')
def dashboard():
    return render_template_string(DASHBOARD_HTML)

if __name__ == '__main__':
    print("\n" + "="*60)
    print("🤖 GRAFFITI AI - CALIBRAZIONE E COOLDOWN PAUSA ATTIVI")
    print("Apri sul PC: 👉 http://localhost:5000")
    print("="*60 + "\n")
    app.run(host='0.0.0.0', port=8000)