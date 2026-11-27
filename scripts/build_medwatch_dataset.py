import hashlib
import json
import re
import time
from pathlib import Path
import duckdb
import requests

# Configuración de rutas
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "vertex_medwatch.duckdb"
SFT_PATH = DATA_DIR / "vertex_medwatch_sft.jsonl"

ENDPOINTS = {
    "DRUG": "https://api.fda.gov/drug/enforcement.json",
    "DEVICE": "https://api.fda.gov/device/enforcement.json",
}

SYSTEM_INSTRUCTION = (
    "Eres Vertex-MedWatch, un agente de farmacovigilancia y cumplimiento regulatorio. "
    "Analiza el reporte de retiro (recall) de la FDA y devuelve ÚNICAMENTE un objeto JSON válido "
    "con el triage de riesgo, lotes afectados y protocolo de acción. No agregues texto fuera del JSON."
)


def sanitize_text(text: str | None, max_len: int = 800) -> str:
    """Hardening OWASP LLM01: limpia caracteres de control y posibles patrones de inyección."""
    if not text:
        return "No especificado"
    # Eliminar caracteres de control y saltos excesivos
    cleaned = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(text))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    # Neutralizar delimitadores comunes de prompt injection
    cleaned = re.sub(r"(?i)(ignore previous instructions|system:|assistant:|<\|.*?\|>)", "[REDACTED]", cleaned)
    return cleaned[:max_len]


def compute_sha256(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def fetch_openfda(category: str, url: str, total_records: int = 500, batch_size: int = 100) -> list[dict]:
    records = []
    for skip in range(0, total_records, batch_size):
        params = {"limit": batch_size, "skip": skip}
        resp = requests.get(url, params=params, timeout=30)
        if resp.status_code != 200:
            print(f"[!] Fin o error en {category} (skip={skip}): HTTP {resp.status_code}")
            break
        results = resp.json().get("results", [])
        if not results:
            break
        for item in results:
            item["_vertex_category"] = category
            records.append(item)
        time.sleep(0.3)  # Respetar rate-limit sin API key (240 req/min)
    print(f"[+] Descargados {len(records)} registros de {category}")
    return records


def build_risk_profile(fda_class: str) -> tuple[int, bool, list[str]]:
    cls = (fda_class or "").strip().lower()
    if "class i" in cls and "ii" not in cls and "iii" not in cls:
        return (
            95,
            True,
            [
                "Aislar inmediatamente el inventario afectado en cuarentena física.",
                "Suspender dispensación/uso y alertar al director clínico.",
                "Iniciar notificación urgente a pacientes y devolución al fabricante.",
            ],
        )
    elif "class ii" in cls and "iii" not in cls:
        return (
            65,
            True,
            [
                "Retirar los lotes afectados de estantería activa hacia zona de revisión.",
                "Verificar existencias en inventario y bloquear nuevos pedidos del lote.",
                "Coordinar reemplazo o crédito con el distribuidor autorizado.",
            ],
        )
    else:
        return (
            30,
            False,
            [
                "Auditar inventario contra los números de lote indicados en el reporte.",
                "Documentar el aviso en la bitácora interna de cumplimiento.",
                "Seguir instrucciones estándar de etiquetado o devolución del fabricante.",
            ],
        )


def init_duckdb(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS fda_recalls (
            record_hash VARCHAR PRIMARY KEY,
            recall_number VARCHAR,
            category VARCHAR,
            classification VARCHAR,
            status VARCHAR,
            recalling_firm VARCHAR,
            state VARCHAR,
            distribution_pattern VARCHAR,
            product_description VARCHAR,
            reason_for_recall VARCHAR,
            code_info VARCHAR,
            report_date VARCHAR
        )
    """)


def main():
    all_records = []
    for cat, url in ENDPOINTS.items():
        all_records.extend(fetch_openfda(cat, url, total_records=500, batch_size=100))

    con = duckdb.connect(str(DB_PATH))
    init_duckdb(con)

    sft_rows = []
    inserted = 0

    for item in all_records:
        recall_num = sanitize_text(item.get("recall_number"), 64)
        category = item["_vertex_category"]
        fda_class = sanitize_text(item.get("classification"), 32)
        status = sanitize_text(item.get("status"), 32)
        firm = sanitize_text(item.get("recalling_firm"), 150)
        state = sanitize_text(item.get("state"), 16)
        dist = sanitize_text(item.get("distribution_pattern"), 250)
        prod = sanitize_text(item.get("product_description"), 500)
        reason = sanitize_text(item.get("reason_for_recall"), 400)
        lots = sanitize_text(item.get("code_info"), 300)
        report_date = sanitize_text(item.get("report_date"), 16)

        rec_hash = compute_sha256({
            "recall_number": recall_num,
            "product_description": prod,
            "code_info": lots,
        })

        # Insertar en DuckDB (idempotente)
        con.execute("""
            INSERT OR IGNORE INTO fda_recalls VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [rec_hash, recall_num, category, fda_class, status, firm, state, dist, prod, reason, lots, report_date])
        inserted += 1

        # Construir par SFT (formato Gemma sin rol system separado)
        risk_score, quarantine, protocol = build_risk_profile(fda_class)

        user_prompt = (
            f"{SYSTEM_INSTRUCTION}\n\n"
            f"### REPORTE FDA\n"
            f"- ID: {recall_num}\n"
            f"- Categoría: {category}\n"
            f"- Clasificación FDA: {fda_class}\n"
            f"- Estado: {status}\n"
            f"- Empresa: {firm} ({state})\n"
            f"- Distribución: {dist}\n"
            f"- Producto: {prod}\n"
            f"- Motivo: {reason}\n"
            f"- Lotes/Códigos: {lots}\n"
        )

        target_json = {
            "recall_id": recall_num,
            "category": category,
            "fda_class": fda_class,
            "risk_score": risk_score,
            "requires_immediate_quarantine": quarantine,
            "recalling_firm": firm,
            "affected_lots": lots,
            "distribution_scope": dist,
            "clinical_summary": reason,
            "action_protocol": protocol,
        }

        sft_rows.append({
            "messages": [
                {"role": "user", "content": user_prompt},
                {"role": "assistant", "content": json.dumps(target_json, ensure_ascii=False)},
            ]
        })

    con.close()

    with open(SFT_PATH, "w", encoding="utf-8") as f:
        for row in sft_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"[OK] Base DuckDB lista en: {DB_PATH} ({inserted} registros procesados)")
    print(f"[OK] Dataset SFT listo en: {SFT_PATH} ({len(sft_rows)} filas)")


if __name__ == "__main__":
    main()