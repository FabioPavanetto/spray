from flask import Flask, render_template_string

app = Flask(__name__)

# --- INTERFACCIA GRAFICA E LOGICA DI TRACCIAMENTO LOCALE ---
DASHBOARD_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Muro Graffiti - Solo Luce (No Smartphone)</title>
    <style>
        body { margin: 0; background: #111; color: white; overflow: hidden; font-family: sans-serif; }
        canvas { position: absolute; top: 0; left: 0; width: 100vw; height: 100vh; }
        video { display: none; }
        
        /* Interfaccia di stato sullo schermo del PC */
        #Interfaccia-UI { 
            position: absolute; 
            top: 20px; 
            left: 20px; 
            background: rgba(0,0,0,0.85); 
            padding: 15px 20px; 
            border-radius: 10px; 
            z-index: 10; 
            font-size: 16px; 
            border: 1px solid #444;
            box-shadow: 0 4px 15px rgba(0,0,0,0.5);
            display: flex;
            align-items: center;
            gap: 15px;
        }
        #anteprima-colore {
            width: 30px;
            height: 30px;
            border-radius: 50%;
            border: 2px solid white;
            box-shadow: 0 0 8px rgba(255,255,255,0.5);
            transition: background 0.3s;
        }
        .testo-info { display: flex; flex-direction: column; }
        .testo-info span { font-size: 11px; color: #888; text-transform: uppercase; letter-spacing: 1px; }
        .testo-info strong { font-size: 15px; color: #fff; }
    </style>
</head>
<body>

    <div id="Interfaccia-UI">
        <div id="anteprima-colore" style="background: #ff0000;"></div>
        <div class="testo-info">
            <span>Colore Selezionato</span>
            <strong id="nome-colore">ROSSO</strong>
        </div>
        <div style="border-left: 1px solid #333; height: 30px; margin: 0 5px;"></div>
        <div class="testo-info">
            <span>Dimensione Ugello</span>
            <strong id="tag-dimensione">Dinamico</strong>
        </div>
    </div>

    <video id="webcam" autoplay playsinline muted></video>
    <canvas id="muro"></canvas>

    <script>
        const video = document.getElementById('webcam');
        const canvas = document.getElementById('muro');
        const ctx = canvas.getContext('2d');

        // Configurazione Palette Sequenziale (Incluso il Nero!)
        const PALETTE = [
            { hex: '#ff0000', nome: 'Rosso' },
            { hex: '#00ff00', nome: 'Verde' },
            { hex: '#0000ff', nome: 'Blu' },
            { hex: '#ffff00', nome: 'Giallo' },
            { hex: '#ffffff', nome: 'Bianco' },
            { hex: '#000000', nome: 'Nero (Outline)' }
        ];
        
        let indiceColore = 0;
        let lucePrecedenteAccesa = false;
        let primoAvvio = true;

        let ultimoX = -1;
        let ultimoY = -1;

        // Funzione per aggiornare la grafica dei comandi sullo schermo
        function aggiornaUI() {
            const coloreAttuale = PALETTE[indiceColore];
            document.getElementById('anteprima-colore').style.background = coloreAttuale.hex;
            document.getElementById('nome-colore').innerText = coloreAttuale.nome.toUpperCase();
        }

        function resetCanvas() {
            canvas.width = window.innerWidth;
            canvas.height = window.innerHeight;
            ctx.fillStyle = '#141414';
            ctx.fillRect(0, 0, canvas.width, canvas.height);
        }
        window.addEventListener('resize', resetCanvas);
        resetCanvas();

        // Avvia la Webcam
        navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 } })
            .then(stream => { video.srcObject = stream; loop(); })
            .catch(err => alert("Errore fotocamera: " + err.name));

        function loop() {
            const tempCanvas = document.createElement('canvas');
            tempCanvas.width = video.videoWidth;
            tempCanvas.height = video.videoHeight;
            const tempCtx = tempCanvas.getContext('2d');
            
            if (video.videoWidth > 0) {
                // Specchia l'immagine per renderla intuitiva
                tempCtx.translate(tempCanvas.width, 0);
                tempCtx.scale(-1, 1);
                tempCtx.drawImage(video, 0, 0, tempCanvas.width, tempCanvas.height);

                const frame = tempCtx.getImageData(0, 0, tempCanvas.width, tempCanvas.height);
                const pixel = frame.data;

                let maxLuminosita = 0;
                let targetX = -1, targetY = -1;
                let contatorePixelLuce = 0;

                // Scansione pixel del fotogramma
                for (let i = 0; i < pixel.length; i += 4) {
                    const luminosita = 0.2126 * pixel[i] + 0.7152 * pixel[i+1] + 0.0722 * pixel[i+2];
                    
                    // Se il pixel supera la soglia della torcia
                    if (luminosita > 245) {
                        contatorePixelLuce++; // Più pixel ci sono, più la torcia è lontana/ampia
                        
                        if (luminosita > maxLuminosita) {
                            maxLuminosita = luminosita;
                            const indice = i / 4;
                            targetX = indice % tempCanvas.width;
                            targetY = Math.floor(indice / tempCanvas.width);
                        }
                    }
                }

                // --- LOGICA DI ACCENSIONE / SPEGNIMENTO ---
                if (targetX !== -1 && targetY !== -1) {
                    
                    if (!lucePrecedenteAccesa) {
                        // La luce è appena stata ACCESA!
                        if (!primoAvvio) {
                            // Avanza al colore successivo nella sequenza
                            indiceColore = (indiceColore + 1) % PALETTE.length;
                        }
                        primoAvvio = false;
                        aggiornaUI();
                        
                        // Resetta le vecchie posizioni per evitare righe transitorie
                        ultimoX = -1; 
                        ultimoY = -1;
                    }
                    lucePrecedenteAccesa = true;

                    // Mappatura coordinate su schermo intero
                    const mappaX = (targetX / tempCanvas.width) * canvas.width;
                    const mappaY = (targetY / tempCanvas.height) * canvas.height;

                    // --- CALCOLO DINAMICO DELLO SPRUZZO (DISTANZA) ---
                    // Se sei vicino la torcia fa un punto piccolo (es. 40 pixel di luce nel sensore) -> spruzzo stretto
                    // Se ti allontani il cerchio si allarga (es. 400 pixel di luce) -> spruzzo ampio
                    let raggioSpray = Math.min(180, Math.max(30, contatorePixelLuce * 0.4));
                    
                    // Modula l'opacità: lo spray largo è più vaporoso (trasparente), quello stretto è più concentrato
                    let opacitaSpray = Math.min(0.15, Math.max(0.03, 4 / raggioSpray));

                    // Mostra il feedback del diametro sulla UI
                    document.getElementById('tag-dimensione').innerText = Math.round(raggioSpray) + "px";

                    // Disegno fluido con interpolazione
                    if (ultimoX === -1 || ultimoY === -1) {
                        disegnaSprayRealistico(mappaX, mappaY, raggioSpray, opacitaSpray);
                    } else {
                        const distanza = Math.hypot(mappaX - ultimoX, mappaY - ultimoY);
                        
                        // Filtro di sicurezza anti-glitch se ci si muove troppo velocemente
                        if (distanza < 280) {
                            const passo = Math.max(4, raggioSpray / 4); 
                            const numeroPassi = Math.ceil(distanza / passo);

                            for (let i = 1; i <= numeroPassi; i++) {
                                const t = i / numeroPassi;
                                const interpX = ultimoX + (mappaX - ultimoX) * t;
                                const interpY = ultimoY + (mappaY - ultimoY) * t;
                                disegnaSprayRealistico(interpX, interpY, raggioSpray, opacitaSpray);
                            }
                        }
                    }

                    ultimoX = mappaX;
                    ultimoY = mappaY;
                } else {
                    // La luce è stata SPEGNTA (o è fuori portata)
                    lucePrecedenteAccesa = false;
                    ultimoX = -1;
                    ultimoY = -1;
                    document.getElementById('tag-dimensione').innerText = "Inattivo";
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

        function disegnaSprayRealistico(x, y, raggio, opacita) {
            const rgb = hexToRgb(PALETTE[indiceColore].hex);
            const gradiente = ctx.createRadialGradient(x, y, 0, x, y, raggio);
            
            gradiente.addColorStop(0, `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${opacita})`);
            gradiente.addColorStop(0.3, `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${opacita * 0.3})`);
            gradiente.addColorStop(1, `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, 0)`);

            ctx.fillStyle = gradiente;
            ctx.beginPath();
            ctx.arc(x, y, raggio, 0, Math.PI * 2);
            ctx.fill();

            // Effetto schizzo di gocce (proporzionale alla dimensione del getto)
            if (Math.random() < 0.25) { 
                ctx.fillStyle = `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${opacita * 1.3})`;
                const gocce = raggio > 100 ? 4 : 2;
                for (let i = 0; i < gocce; i++) {
                    const angolo = Math.random() * Math.PI * 2;
                    const raggioOltre = Math.random() * raggio * 1.1; 
                    ctx.beginPath();
                    const dimGoccia = Math.random() * (raggio * 0.015) + 0.3;
                    ctx.arc(x + Math.cos(angolo) * raggioOltre, y + Math.sin(angolo) * raggioOltre, dimGoccia, 0, Math.PI * 2);
                    ctx.fill();
                }
            }
        }
        
        // Inizializza la UI al primo avvio
        aggiornaUI();
    </script>
</body>
</html>
"""

@app.route('/')
def dashboard():
    return render_template_string(DASHBOARD_HTML)

if __name__ == '__main__':
    print("\n" + "="*50)
    print("🎨 SISTEMA AUTOMATICO A TORCIA ATTIVO!")
    print("Apri il browser sul PC a questo indirizzo:")
    print("👉 http://localhost:5000")
    print("="*50 + "\n")
    app.run(host='0.0.0.0', port=8000)