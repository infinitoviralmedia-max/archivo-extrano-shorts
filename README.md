# Archivo Extraño — shorts automáticos

Genera y publica shorts verticales (30–60 s) de curiosidades y misterios en YouTube, Instagram, Facebook y TikTok.

**Flujo:** Claude escribe el guion (gancho + datos + pregunta final, sin repetir temas) → voz neural en español (edge-tts, gratis) → clips verticales de Pexels (gratis) → video 1080×1920 con subtítulos palabra por palabra, gancho en pantalla y música → publicación.

## 1. Instalar (Windows/Mac/Linux)

```bash
# requiere Python 3.10+ y ffmpeg (Windows: winget install ffmpeg)
pip install -r requirements.txt
cp .env.example .env        # y rellena las claves
python main.py --offline-test   # prueba de render sin claves
python main.py                  # 1 short real, sin publicar → revisa output/
```

Pon 3–5 pistas de música libre (YouTube Audio Library, Pixabay Music) en `assets/music/`.

## 2. Claves

| Servicio | Dónde | Costo |
|---|---|---|
| Claude | console.anthropic.com → API Keys | ~US$0.01–0.03 por guion |
| Pixabay | pixabay.com/api/docs (inicia sesión, la key aparece en la página) | Gratis |

## 3. Conectar cada red (una sola vez)

**YouTube**
1. console.cloud.google.com → nuevo proyecto → habilita *YouTube Data API v3*.
2. Pantalla de consentimiento OAuth (Externo) → agrégate como usuario de prueba → **publica la app** (si queda en "Testing" el token caduca a los 7 días).
3. Credenciales → ID de cliente OAuth tipo *Aplicación de escritorio* → descarga el JSON a `secrets/youtube_client_secret.json`.
4. `python -m pipeline.publish.youtube_auth` → autoriza el canal.
5. Cuota por defecto: 10 000 unidades/día ≈ 6 subidas diarias.
> Proyectos de API no verificados pueden quedar con videos en privado hasta pasar la auditoría de YouTube (formulario de "API audit"). Si te pasa, solicítala.

**Instagram + Facebook (Meta)**
1. Instagram en modo **Profesional (Creador o Empresa)** y vinculado a una **Página de Facebook**.
2. developers.facebook.com → crea app tipo *Business* → producto *Instagram* (con Facebook Login).
3. Permisos: `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `publish_video`.
4. En Graph API Explorer genera token de usuario → cámbialo a larga duración → `GET /me/accounts` te da el **token de Página** (no caduca) y `META_PAGE_ID`.
5. `GET /{page-id}?fields=instagram_business_account` → `IG_USER_ID`.
> Como eres admin de la app, funciona en modo desarrollo para tus propias cuentas sin App Review. Límite IG: 50 publicaciones/24 h.

**TikTok**
1. developers.tiktok.com → crea app → producto *Content Posting API* → scopes `video.upload` (y `video.publish` si quieres directo).
2. Autoriza tu cuenta con OAuth (Login Kit) y guarda `refresh_token`, `client_key`, `client_secret` en `.env`.
3. Modo por defecto `inbox`: el video llega como **borrador** a la app de TikTok y tú tocas Publicar (10 s). Para publicación 100 % automática y pública, TikTok exige **auditar la app**; hasta entonces `direct` solo publica en privado.

## 4. Automatizar

**Opción A — GitHub Actions (gratis, no necesita tu PC encendida)**
1. Sube esta carpeta a un repo **privado** de GitHub.
2. Settings → Secrets → Actions: añade `ANTHROPIC_API_KEY`, `PEXELS_API_KEY`, `META_PAGE_ID`, `META_PAGE_TOKEN`, `IG_USER_ID`, `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_REFRESH_TOKEN` y `YT_CLIENT_ID`, `YT_CLIENT_SECRET` y `YT_REFRESH_TOKEN`.
3. Corre 2 veces al día (12:17 pm y 7:43 pm hora Aruba). Cambia horarios en `.github/workflows/shorts.yml`. También lo lanzas a mano desde la pestaña *Actions* con un tema.

**Opción B — tu PC**
- Windows: Programador de tareas → `python main.py --publish yt,ig,fb,tt`.
- Mac/Linux: `crontab -e` → `17 12,19 * * * cd /ruta && python3 main.py --publish yt,ig,fb,tt`.

## Uso

```bash
python main.py --publish yt,ig,fb,tt                  # genera 1 y publica en todo
python main.py --topic "el incidente del paso Diatlov"   # tema específico
python main.py --count 3                               # 3 en lote para revisar antes
```
Cada video deja su `.json` (título, descripción, hashtags) en `output/`. `history.json` evita repetir temas.

## Recomendaciones para que crezca

- **Revisa las primeras 10–15 publicaciones** antes de dejarlo 100 % solo: valida datos, voz y clips.
- 1–2 shorts/día constantes rinde más que ráfagas; las 4 redes penalizan contenido idéntico repetitivo y "sin valor añadido". Varía voces (`TTS_VOICE`), fuentes y música.
- Mide retención en YouTube Studio: si cae antes del segundo 3, ajusta el prompt del gancho en `pipeline/script_gen.py`.
- Monetización de YouTube exige contenido original; la narración con guion propio y montaje cuenta, pero clips de stock con voz IA sin aporte puede marcarse como "contenido reutilizado/repetitivo". El guion es tu valor: que sea bueno y verificado.
- Si usas voz o imágenes sintéticas realistas que puedan confundir sobre hechos reales, marca la casilla de contenido alterado/sintético en YouTube y la etiqueta IA en TikTok.

## Cola de guiones propios

`guiones/cola.json` tiene guiones escritos a mano (mismo formato que genera Claude). Cada ejecución sin `--topic` usa el primero de la cola que no esté en `history.json`; cuando la cola se acaba, vuelve a generar guiones automáticamente. Para añadir más, agrega objetos al final de la lista.
