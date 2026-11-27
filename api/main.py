import json
from pathlib import Path
import duckdb
import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="Vertex-MedWatch API", version="1.0.0")

# CORS restringido a tu frontend local de Angular 19
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "vertex_medwatch.duckdb"
LM_STUDIO_URL = "http://127.0.0.1:1234/v1/chat/completions"
MODEL_ID = "vertex-medwatch-2b"  # Ajusta al identificador exacto en LM Studio

SYSTEM_INSTRUCTION = (
    "Eres Vertex-MedWatch, un agente de farmacovigilancia y cumplimiento regulatorio. "
    "Analiza el reporte de retiro (recall) de la FDA y devuelve ÚNICAMENTE un objeto JSON válido "
    "con el triage de riesgo, lotes afectados y protocolo de acción. No agregues texto fuera del JSON."
)


class TriageRequest(BaseModel):
    recall_number: str = Field(..., min_length=2, max_length=64)


def _query_db(sql: str, params: list) -> list[dict]:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        cur = con.execute(sql, params)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        con.close()


@app.get("/api/v1/recalls")
def list_recalls(
    q: str = Query(default="", max_length=120),
    category: str = Query(default="ALL"),
    fda_class: str = Query(default="ALL"),
    limit: int = Query(default=20, ge=1, le=100),
):
    sql = """
        SELECT record_hash, recall_number, category, classification, status,
               recalling_firm, state, distribution_pattern, product_description,
               reason_for_recall, code_info, report_date
        FROM fda_recalls
        WHERE 1=1
    """
    params: list = []

    if q.strip():
        like_q = f"%{q.strip().lower()}%"
        sql += " AND (LOWER(product_description) LIKE ? OR LOWER(reason_for_recall) LIKE ? OR LOWER(recalling_firm) LIKE ?)"
        params.extend([like_q, like_q, like_q])

    if category.upper() in ("DRUG", "DEVICE"):
        sql += " AND category = ?"
        params.append(category.upper())

    if fda_class in ("Class I", "Class II", "Class III"):
        sql += " AND classification = ?"
        params.append(fda_class)

    sql += " ORDER BY report_date DESC LIMIT ?"
    params.append(limit)
    return {"items": _query_db(sql, params)}


@app.post("/api/v1/triage")
async def run_triage(req: TriageRequest):
    rows = _query_db(
        "SELECT * FROM fda_recalls WHERE recall_number = ? LIMIT 1",
        [req.recall_number.strip()],
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Recall no encontrado en DuckDB")

    r = rows[0]
    prompt = (
        f"{SYSTEM_INSTRUCTION}\n\n"
        f"### REPORTE FDA\n"
        f"- ID: {r['recall_number']}\n"
        f"- Categoría: {r['category']}\n"
        f"- Clasificación FDA: {r['classification']}\n"
        f"- Estado: {r['status']}\n"
        f"- Empresa: {r['recalling_firm']} ({r['state']})\n"
        f"- Distribución: {r['distribution_pattern']}\n"
        f"- Producto: {r['product_description']}\n"
        f"- Motivo: {r['reason_for_recall']}\n"
        f"- Lotes/Códigos: {r['code_info']}\n"
    )

    payload = {
        "model": MODEL_ID,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_tokens": 512,
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(LM_STUDIO_URL, json=payload)
        if resp.status_code != 200:
            raise HTTPException(status_code=502, detail=f"Error en LM Studio: {resp.text}")

    raw_content = resp.json()["choices"][0]["message"]["content"].strip()

    # Validación estricta de JSON (OWASP LLM05: Improper Output Handling)
    try:
        parsed = json.loads(raw_content)
    except json.JSONDecodeError:
        return {"record_hash": r["record_hash"], "valid_json": False, "raw_output": raw_content}

    return {"record_hash": r["record_hash"], "valid_json": True, "triage": parsed}