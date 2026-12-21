"""Genera tema + guion viral con Claude, evitando repetir temas ya publicados."""
import json
from datetime import date

from . import config

SYSTEM = f"""Eres el guionista de "{config.CHANNEL_NAME}", un canal faceless de shorts verticales en {config.LANGUAGE}.
Nicho: {config.NICHE}.

Reglas de retención (obligatorias):
- Gancho en la PRIMERA frase (máx. 12 palabras): una pregunta o afirmación que genere curiosidad inmediata. Nada de "Hola" ni presentaciones.
- 110 a 140 palabras en total, NUNCA más de 140 (cuenta todas las escenas juntas). Frases cortas. Un dato concreto (fecha, lugar, cifra) cada 2-3 frases.
- Tensión creciente; la revelación o giro va al final, nunca al principio.
- Cierre con una pregunta abierta que invite a comentar, o un loop que conecte con la primera frase.
- Solo hechos documentados. Si algo es teoría o leyenda, dilo ("según la leyenda", "una teoría dice"). Nunca inventes datos.
- Sin contenido gráfico, sin acusar a personas vivas, apto para todo público.

Entrega el guion llamando a la herramienta guardar_guion.
Usa 6 a 9 escenas. hashtags: 5-8, mezcla amplios y de nicho, en español."""


def _history():
    if config.HISTORY_FILE.exists():
        return json.loads(config.HISTORY_FILE.read_text(encoding="utf-8"))
    return []


def save_to_history(script: dict, video_path: str, results: dict):
    h = _history()
    h.append({"date": date.today().isoformat(), "topic": script["topic"], "title": script["title"],
              "file": video_path, "published": results})
    config.HISTORY_FILE.write_text(json.dumps(h, ensure_ascii=False, indent=2), encoding="utf-8")


QUEUE_FILE = config.ROOT / "guiones" / "cola.json"


def next_queued() -> dict | None:
    """Siguiente guion escrito a mano en guiones/cola.json que aún no esté en history.json."""
    if not QUEUE_FILE.exists():
        return None
    queue = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    used = {x["topic"] for x in _history()}
    for item in queue:
        if item["topic"] not in used:
            _validate(item)
            print(f"  · guion de la cola ({len([q for q in queue if q['topic'] not in used])} pendientes)")
            return dict(item)
    return None


def generate_script(topic_hint: str | None = None) -> dict:
    import anthropic

    if not config.ANTHROPIC_API_KEY:
        raise RuntimeError("Falta ANTHROPIC_API_KEY en .env")
    used = [x["topic"] for x in _history()][-150:]
    user = "Escribe el guion del próximo short."
    if topic_hint:
        user += f" Tema: {topic_hint}."
    else:
        user += " Elige un tema con alto potencial viral que sea poco conocido para el público hispano."
    if used:
        user += "\nNO repitas ninguno de estos temas ya publicados: " + "; ".join(used)

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    last_err = None
    prompt = user
    for _ in range(4):
        msg = client.messages.create(model=config.CLAUDE_MODEL, max_tokens=6000, system=SYSTEM,
                                     tools=[TOOL], tool_choice={"type": "auto"},
                                     messages=[{"role": "user", "content": prompt}])
        data = next((b.input for b in msg.content if b.type == "tool_use"), None) or {}
        if not data:  # sin herramienta: buscar JSON en el texto
            txt = "".join(getattr(b, "text", "") for b in msg.content)
            i, j = txt.find("{"), txt.rfind("}")
            if i >= 0 and j > i:
                try:
                    data = json.loads(txt[i:j + 1])
                except ValueError:
                    data = {}
        for k in ("scenes", "hashtags"):  # a veces llegan como texto JSON
            if isinstance(data.get(k), str):
                try:
                    data[k] = json.loads(data[k])
                except ValueError:
                    pass
        print(f"  · respuesta: stop={msg.stop_reason}, campos={sorted(data)}")
        data.setdefault("description", data.get("title", ""))
        data.setdefault("hashtags", ["#misterio", "#curiosidades", "#historia", "#datoscuriosos", "#shorts"])
        try:
            _validate(data)
            return data
        except ValueError as e:
            last_err = e
            print(f"  ! guion inválido, reintentando: {e}")
            prompt = (user + f"\n\nIMPORTANTE: tu intento anterior fue rechazado ({e}). La narración completa "
                      f"(suma de todas las escenas) debe tener ENTRE 110 Y {MAX_WORDS - 15} PALABRAS. Cuenta las palabras "
                      "antes de llamar a guardar_guion e incluye todos los campos.")
    raise RuntimeError(f"No se obtuvo un guion válido: {last_err}")


TOOL = {
    "name": "guardar_guion",
    "description": "Guarda el guion del short.",
    "input_schema": {
        "type": "object",
        "properties": {
            "topic": {"type": "string", "description": "tema en 3-6 palabras"},
            "title": {"type": "string", "description": "título para YouTube, máx 70 caracteres, con intriga"},
            "hook_text": {"type": "string", "description": "texto en pantalla del primer segundo, máx 5 palabras, MAYÚSCULAS"},
            "scenes": {"type": "array", "minItems": 6, "maxItems": 9, "items": {
                "type": "object",
                "properties": {
                    "narration": {"type": "string", "description": "1-2 frases de narración"},
                    "search_en": {"type": "string", "description": "2-4 keywords en inglés para buscar video de stock, visual y concreto"},
                },
                "required": ["narration", "search_en"]}},
            "description": {"type": "string", "description": "descripción de 1-2 frases"},
            "hashtags": {"type": "array", "items": {"type": "string"}, "description": "5-8 hashtags en español con #"},
        },
        "required": ["topic", "title", "hook_text", "scenes", "description", "hashtags"],
    },
}


MAX_WORDS = 155  # ~55 s con la voz a +12 %


def _validate(d: dict):
    for k in ("topic", "title", "hook_text", "scenes", "description", "hashtags"):
        if k not in d:
            raise ValueError(f"Guion sin campo '{k}'")
    if not 3 <= len(d["scenes"]) <= 12:
        raise ValueError("Número de escenas fuera de rango")
    words = sum(len(s["narration"].split()) for s in d["scenes"])
    if words > MAX_WORDS:
        raise ValueError(f"Guion demasiado largo ({words} palabras)")


SAMPLE_SCRIPT = {
    "topic": "El faro de las islas Flannan",
    "title": "Tres fareros desaparecieron sin dejar rastro… ¿qué pasó?",
    "hook_text": "NADIE VOLVIÓ",
    "scenes": [
        {"narration": "En 1900, tres hombres desaparecieron de una isla de la que no había forma de salir.", "search_en": "lighthouse storm night"},
        {"narration": "Eran los fareros de las islas Flannan, en Escocia.", "search_en": "scotland island cliffs"},
        {"narration": "Un barco notó que el faro llevaba días apagado.", "search_en": "ship rough sea"},
        {"narration": "Al llegar, la puerta estaba cerrada y la mesa servida, intacta.", "search_en": "old wooden door"},
        {"narration": "Faltaban dos abrigos impermeables. El tercero seguía colgado.", "search_en": "raincoat hanging"},
        {"narration": "El último registro del diario decía: tormenta terminada, mar en calma. Dios está sobre todo.", "search_en": "old diary handwriting"},
        {"narration": "Pero ese día no hubo calma. ¿Una ola gigante, o algo que nunca sabremos? Te leo en los comentarios.", "search_en": "giant wave crashing"},
    ],
    "description": "El misterio sin resolver del faro de Flannan, 1900.",
    "hashtags": ["#misterio", "#historia", "#curiosidades", "#escocia", "#sinresolver", "#shorts"],
}
