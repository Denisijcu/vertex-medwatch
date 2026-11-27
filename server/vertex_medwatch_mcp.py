from pathlib import Path
import duckdb
from fastmcp import FastMCP

mcp = FastMCP("Vertex-MedWatch")

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "vertex_medwatch.duckdb"


def _query(sql: str, params: list) -> list[dict]:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        cur = con.execute(sql, params)
        cols = [desc[0] for desc in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        con.close()


@mcp.tool()
def search_fda_recalls(query: str, category: str = "ALL", state: str = "", limit: int = 5) -> list[dict]:
    """Busca retiros (recalls) de la FDA por nombre de producto, empresa o motivo."""
    sql = """
        SELECT recall_number, category, classification, status, recalling_firm,
               state, distribution_pattern, product_description, reason_for_recall,
               code_info, report_date
        FROM fda_recalls
        WHERE (LOWER(product_description) LIKE ? OR LOWER(reason_for_recall) LIKE ? OR LOWER(recalling_firm) LIKE ?)
    """
    like_q = f"%{query.strip().lower()}%"
    params: list = [like_q, like_q, like_q]

    if category.upper() in ("DRUG", "DEVICE"):
        sql += " AND category = ?"
        params.append(category.upper())

    if state.strip():
        sql += " AND (UPPER(state) = ? OR UPPER(distribution_pattern) LIKE ?)"
        st = state.strip().upper()
        params.extend([st, f"%{st}%"])

    sql += " ORDER BY report_date DESC LIMIT ?"
    params.append(min(max(limit, 1), 20))
    return _query(sql, params)


@mcp.tool()
def get_critical_class1_alerts(limit: int = 10) -> list[dict]:
    """Devuelve las alertas críticas FDA Class I (riesgo alto / cuarentena inmediata)."""
    sql = """
        SELECT recall_number, category, classification, recalling_firm, state,
               product_description, reason_for_recall, code_info, report_date
        FROM fda_recalls
        WHERE classification = 'Class I'
        ORDER BY report_date DESC
        LIMIT ?
    """
    return _query(sql, [min(max(limit, 1), 25)])


@mcp.tool()
def audit_inventory_lot(product_name: str, lot_number: str = "") -> dict:
    """Cruza un producto y número de lote de una clínica/farmacia contra la base local de recalls."""
    sql = """
        SELECT recall_number, category, classification, recalling_firm,
               product_description, reason_for_recall, code_info, distribution_pattern
        FROM fda_recalls
        WHERE LOWER(product_description) LIKE ?
    """
    params: list = [f"%{product_name.strip().lower()}%"]

    if lot_number.strip():
        sql += " AND LOWER(code_info) LIKE ?"
        params.append(f"%{lot_number.strip().lower()}%")

    sql += " LIMIT 10"
    matches = _query(sql, params)
    return {
        "queried_product": product_name,
        "queried_lot": lot_number or "ANY",
        "matches_found": len(matches),
        "recalls": matches,
    }


if __name__ == "__main__":
    mcp.run()