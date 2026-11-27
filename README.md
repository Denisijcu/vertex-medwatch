
### 3. README del Proyecto (`E:\vertex-medwatch\README.md`)

```markdown
# Vertex-MedWatch

Sistema local de farmacovigilancia, auditoría de lotes y triage regulatorio **100% offline**, desarrollado por **Vertex Coders LLC**.

Combina datos públicos oficiales de **OpenFDA / Data.gov** almacenados en **DuckDB** (con trazabilidad criptográfica SHA-256), un modelo de lenguaje especializado **`vertex-medwatch-2b`** (fine-tuned sobre `google/gemma-2-2b-it` con QLoRA en Unsloth), un servidor **FastMCP**, API en **FastAPI** y consola web en **Angular 22 (Zoneless + Signals + Material 3)**.

---

## Arquitectura

| Capa | Tecnología | Responsabilidad |
| :--- | :--- | :--- |
| **Ingesta y Ledger** | Python + OpenFDA API + DuckDB | Descarga de *Drug & Device Recalls*, sanitización anti-inyección y hash **SHA-256** por registro. |
| **Motor IA Local** | `vertex-medwatch-2b` (GGUF `Q4_K_M`) | Triage determinista en JSON estricto vía **LM Studio** (`127.0.0.1:1234`). |
| **Agente MCP** | FastMCP (`stdio`) | Expone herramientas de búsqueda, alertas Clase I y auditoría de lotes para clientes MCP. |
| **Backend API** | FastAPI + Uvicorn + HTTPX | Consulta parametrizada a DuckDB y puente validado contra LM Studio (`127.0.0.1:8000`). |
| **Consola Web** | Angular 22 + Signals + Material 3 | Filtrado en tiempo real, semáforo de riesgo, protocolos de cuarentena y ledger SHA-256. |

---

## Seguridad y Hardening (OWASP LLM Top 10)

- **OWASP LLM01 (Prompt Injection):** Sanitización estricta de caracteres de control y neutralización de delimitadores de inyección en campos de texto libre de OpenFDA antes de la ingesta y el entrenamiento.
- **OWASP LLM05 (Improper Output Handling):** Validación estricta con `json.loads` en FastAPI y renderizado seguro en Angular sin uso de `innerHTML`.
- **SQL Injection Prevention:** Todas las consultas a DuckDB (tanto en FastAPI como en FastMCP) utilizan parámetros vinculados (`?`).
- **Trazabilidad Forense:** Cada registro se indexa mediante un hash `SHA-256` determinista (`record_hash`) visible en la consola de triage.
- **Superficie Local Restringida:** FastAPI escucha únicamente en `127.0.0.1` con CORS limitado a `http://localhost:4200`.

---

## Estructura del Repositorio

```text
vertex-medwatch/
├── api/
│   └── main.py                    # Backend FastAPI (recalls + triage contra LM Studio)
├── data/                          # Generado localmente (ignorado en git)
│   ├── vertex_medwatch.duckdb     # Bóveda analítica con ledger SHA-256
│   └── vertex_medwatch_sft.jsonl  # Dataset SFT sanitizado (1,000 registros)
├── frontend/                      # Consola Angular 22 Zoneless + Material 3
├── scripts/
│   └── build_medwatch_dataset.py  # Ingesta OpenFDA -> DuckDB -> JSONL
├── server/
│   └── vertex_medwatch_mcp.py     # Servidor FastMCP (stdio)
├── start-medwatch.ps1             # Orquestador de arranque local (Windows)
├── .gitignore
└── README.md

```

---

## Instalación y Arranque Rápido

### 1. Preparar entorno Python e ingestar datos de OpenFDA

```powershell
python -m venv .env
.\.env\Scripts\Activate.ps1
pip install duckdb requests fastmcp fastapi uvicorn httpx pydantic

# Descargar 1,000 recalls reales (500 DRUG + 500 DEVICE) y construir DuckDB
python .\scripts\build_medwatch_dataset.py

```

### 2. Cargar el modelo local en LM Studio

1. Descarga el modelo **`vertex-medwatch-2b` (`Q4_K_M` GGUF)** desde Hugging Face: [`Denisijcu/vertex-medwatch-2b-gguf`](https://www.google.com/search?q=https://huggingface.co/Denisijcu/vertex-medwatch-2b-gguf).
2. Cárgalo en **LM Studio** y levanta el servidor local en `http://127.0.0.1:1234`.
3. Configuración recomendada de inferencia:
* **Temperature:** `0.1`
* **Repeat Penalty:** `1.15`
* **System Prompt:** vacío (las instrucciones se inyectan dentro del turno `user`).



### 3. Instalar dependencias del Frontend (solo la primera vez)

```powershell
cd frontend
npm install
cd ..

```

### 4. Lanzar todo el stack

```powershell
.\start-medwatch.ps1

```

* **Consola Web:** `http://localhost:4200`
* **Swagger / OpenAPI:** `http://127.0.0.1:8000/docs`

---

## Integración MCP (`mcp.json`)

Para conectar las herramientas de auditoría de DuckDB (`search_fda_recalls`, `get_critical_class1_alerts`, `audit_inventory_lot`) en LM Studio u otro cliente compatible con MCP usando un modelo con *tool-calling* nativo (ej. `gemma-4-12b-qat`):

```json
{
  "mcpServers": {
    "vertex-medwatch": {
      "command": "E:\\vertex-medwatch\\.env\\Scripts\\python.exe",
      "args": [
        "E:\\vertex-medwatch\\server\\vertex_medwatch_mcp.py"
      ]
    }
  }
}

```

---

## Aviso Regulatorio

Los datos provienen del dominio público federal (**OpenFDA / Data.gov**). Esta herramienta ofrece apoyo operativo y triage informativo; no sustituye el criterio médico profesional ni los procedimientos legales oficiales ante autoridades sanitarias.

---

Desarrollado por **Denis Sánchez Leyva** — **Vertex Coders LLC**

[vertexcoders.com](https://vertexcoders.com) | `contact@vertexcoders.com`

```

---

Prueba correr `.\start-medwatch.ps1` desde `E:\vertex-medwatch` para verificar que levante ambas consolas al vuelo. Cuando quieras seguir con la siguiente vertical de Data.gov (**`Vertex-GovSec`** o **`Vertex-GovBid`**), solo avisa y arrancamos la ingesta.

```