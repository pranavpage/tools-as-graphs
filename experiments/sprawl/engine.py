"""Tool execution engine for MCP sprawl bench.

A tool spec is a dict:
  {"name", "service", "description", "params": [{"name","type","description","required","enum"?,"items"?}],
   "op": {...}}
Generic ops (no per-tool code):
  get     {"op": "get", "table", "key": [[param, col], ...]}
  search  {"op": "search", "table", "filters": [[param, col, "eq"|"like"], ...], "limit", "order"?}
  create  {"op": "create", "table", "id": [col, prefix] | null, "fields": [[param, col], ...],
           "const": {col: value}, "now": [col, ...]}
  update  {"op": "update", "table", "key": [[param, col]], "fields": [[param, col], ...], "const": {...}}
  custom  {"op": "custom", "fn": name}          -> CUSTOM[name](engine, args)
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Callable

NOW = "2026-12-01T10:00:00"


class ToolError(Exception):
    pass


def openai_schema(spec: dict) -> dict:
    props, req = {}, []
    for p in spec["params"]:
        d = {"type": p["type"], "description": p.get("description", "")}
        if p.get("enum"):
            d["enum"] = p["enum"]
        if p["type"] == "array":
            d["items"] = p.get("items") or {"type": "string"}
        props[p["name"]] = d
        if p.get("required", True):
            req.append(p["name"])
    return {"type": "function", "function": {
        "name": spec["name"], "description": spec["description"],
        "parameters": {"type": "object", "properties": props, "required": req}}}


class Engine:
    def __init__(self, conn: sqlite3.Connection, specs: list[dict]):
        self.conn = conn
        self.conn.row_factory = sqlite3.Row
        self.specs = {s["name"]: s for s in specs}

    # ------------------------------------------------------------------ utils
    def q(self, sql: str, args=()) -> list[dict]:
        return [dict(r) for r in self.conn.execute(sql, args)]

    def one(self, sql: str, args=()) -> dict | None:
        r = self.q(sql, args)
        return r[0] if r else None

    def new_id(self, table: str, col: str, prefix: str) -> str:
        n = self.conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] + 1
        while self.one(f"SELECT 1 AS x FROM {table} WHERE {col} = ?", (f"{prefix}{n:04d}",)):
            n += 1
        return f"{prefix}{n:04d}"

    def insert(self, table: str, row: dict) -> dict:
        cols = list(row)
        self.conn.execute(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                          tuple(row[c] for c in cols))
        return row

    # --------------------------------------------------------------- dispatch
    def call(self, name: str, args: dict) -> tuple[str, bool]:
        """-> (json result, is_error). Never raises for tool-level errors."""
        spec = self.specs.get(name)
        if spec is None:
            return json.dumps({"error": f"Unknown tool {name}"}), True
        try:
            for p in spec["params"]:
                if p.get("required", True) and args.get(p["name"]) in (None, ""):
                    raise ToolError(f"Missing required parameter '{p['name']}'")
            op = spec["op"]
            fn = getattr(self, f"_op_{op['op']}") if op["op"] != "custom" else None
            out = CUSTOM[op["fn"]](self, args) if fn is None else fn(op, args)
            self.conn.commit()
            return json.dumps(out, default=str), False
        except ToolError as e:
            self.conn.rollback()
            return json.dumps({"error": str(e)}), True
        except Exception as e:  # malformed args etc.
            self.conn.rollback()
            return json.dumps({"error": f"{type(e).__name__}: {e}"}), True

    # ---------------------------------------------------------- generic ops
    def _where(self, pairs, args, match="eq"):
        clauses, vals = [], []
        for item in pairs:
            param, col = item[0], item[1]
            m = item[2] if len(item) > 2 else match
            if args.get(param) in (None, ""):
                continue
            v = args[param]
            if m == "like":
                clauses.append(f"lower({col}) LIKE ?")
                vals.append(f"%{str(v).lower()}%")
            else:
                clauses.append(f"{col} = ?")
                vals.append(v)
        return clauses, vals

    def _op_get(self, op, args):
        clauses, vals = self._where(op["key"], args)
        if len(clauses) < len(op["key"]):
            raise ToolError("Missing key")
        row = self.one(f"SELECT * FROM {op['table']} WHERE {' AND '.join(clauses)}", vals)
        if row is None:
            raise ToolError(f"Not found: {', '.join(str(args.get(k[0])) for k in op['key'])}")
        return row

    def _op_search(self, op, args):
        clauses, vals = self._where(op.get("filters", []), args)
        sql = f"SELECT * FROM {op['table']}"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        if op.get("order"):
            sql += f" ORDER BY {op['order']}"
        lim = int(args.get("limit") or op.get("limit", 20))
        rows = self.q(sql + f" LIMIT {min(lim, 50)}", vals)
        return {"count": len(rows), "results": rows}

    def _op_create(self, op, args):
        row = {}
        if op.get("id"):
            col, prefix = op["id"]
            row[col] = self.new_id(op["table"], col, prefix)
        for param, col in op.get("fields", []):
            v = args.get(param)
            row[col] = ",".join(map(str, v)) if isinstance(v, list) else v
        row.update(op.get("const", {}))
        for col in op.get("now", []):
            row[col] = NOW
        return self.insert(op["table"], row)

    def _op_update(self, op, args):
        row = self._op_get({"table": op["table"], "key": op["key"]}, args)
        sets = {}
        for param, col in op.get("fields", []):
            if args.get(param) not in (None, ""):
                v = args[param]
                sets[col] = ",".join(map(str, v)) if isinstance(v, list) else v
        sets.update(op.get("const", {}))
        if not sets:
            raise ToolError("Nothing to update")
        clauses, vals = self._where(op["key"], args)
        self.conn.execute(f"UPDATE {op['table']} SET {', '.join(f'{c} = ?' for c in sets)} "
                          f"WHERE {' AND '.join(clauses)}", tuple(sets.values()) + tuple(vals))
        row.update(sets)
        return row


CUSTOM: dict[str, Callable[[Engine, dict], Any]] = {}


def custom(fn):
    CUSTOM[fn.__name__] = fn
    return fn
