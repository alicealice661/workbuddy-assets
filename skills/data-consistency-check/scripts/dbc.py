#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读数据库访问层。

设计约束（安全第一，不可放宽）：
1. 只允许单条 SELECT / WITH 查询，其余一律拒绝；
2. 参数必须绑定，禁止字符串拼接；
3. 不在任何输出里暴露密码；报告只显示 host/database；
4. 连接与查询都带超时，避免把业务库拖住。

支持 MySQL(pymysql) / PostgreSQL(psycopg2) / SQLite(内置)。
"""
from __future__ import annotations

import os
import re
import sqlite3
from typing import Any, Dict, List, Optional

SELECT_PREFIX = ("select", "with")
FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|truncate|alter|create|rename|grant|revoke|"
    r"replace|merge|call|exec|execute|load_file|outfile|dumpfile|"
    r"for\s+update|lock\s+in\s+share\s+mode|pg_sleep|sleep)\b",
    re.IGNORECASE,
)
COMMENT_LINE = re.compile(r"(--[^\n]*|#[^\n]*)")
COMMENT_BLOCK = re.compile(r"/\*.*?\*/", re.DOTALL)


class SqlGuardError(ValueError):
    """SQL 不满足只读约束时抛出。"""


def _strip_comments(sql: str) -> str:
    s = COMMENT_BLOCK.sub(" ", sql)
    s = COMMENT_LINE.sub(" ", s)
    return s


def assert_select_only(sql: str) -> str:
    """校验 SQL 是否只读，返回清理后的单条语句。"""
    if not sql or not sql.strip():
        raise SqlGuardError("SQL 为空")
    cleaned = _strip_comments(sql).strip().rstrip(";").strip()
    if not cleaned:
        raise SqlGuardError("SQL 去掉注释后为空")
    if ";" in cleaned:
        raise SqlGuardError(f"只允许单条语句，检测到多条：{cleaned[:80]}")
    head = cleaned.split(None, 1)[0].lower()
    if head not in SELECT_PREFIX:
        raise SqlGuardError(f"只允许 SELECT/WITH 查询，当前是：{head.upper()}")
    hit = FORBIDDEN.search(cleaned)
    if hit:
        raise SqlGuardError(f"SQL 含被禁止的关键字：{hit.group(0)}")
    return cleaned


def resolve_secret(cfg: Dict[str, Any], key: str) -> Optional[str]:
    """优先取环境变量，其次取配置里的明文（仅本地调试）。"""
    env_key = cfg.get(f"{key}_env")
    if env_key and os.environ.get(env_key):
        return os.environ[env_key]
    return cfg.get(key)


class Db:
    """薄封装：统一 query/scalar 接口，内部按 driver 分发。"""

    def __init__(self, cfg: Dict[str, Any], timeout_s: int = 5):
        self.cfg = cfg or {}
        self.driver = (self.cfg.get("driver") or "mysql").lower()
        self.timeout_s = int(self.cfg.get("timeout_s", timeout_s))
        self._conn = None
        self._pg = self.driver in ("postgres", "postgresql", "pgsql")

    # ---- 连接 ----
    def connect(self) -> None:
        if self._conn is not None:
            return
        if self.driver == "sqlite":
            path = self.cfg.get("path") or self.cfg.get("database")
            if not path:
                raise ValueError("sqlite 需要 path")
            self._conn = sqlite3.connect(path, timeout=self.timeout_s)
            self._conn.row_factory = sqlite3.Row
            return

        if self.driver in ("mysql", "mariadb"):
            try:
                import pymysql
                from pymysql.cursors import DictCursor
            except ImportError as e:
                raise RuntimeError("缺少 pymysql，执行：python -m pip install pymysql") from e
            self._conn = pymysql.connect(
                host=self.cfg.get("host", "127.0.0.1"),
                port=int(self.cfg.get("port", 3306)),
                user=self.cfg.get("user"),
                password=resolve_secret(self.cfg, "password"),
                database=self.cfg.get("database"),
                charset=self.cfg.get("charset", "utf8mb4"),
                connect_timeout=self.timeout_s,
                read_timeout=self.timeout_s,
                cursorclass=DictCursor,
                autocommit=True,
            )
            self._set_mysql_timeout()
            return

        if self._pg:
            try:
                import psycopg2
                import psycopg2.extras
            except ImportError as e:
                raise RuntimeError("缺少 psycopg2-binary，执行：python -m pip install psycopg2-binary") from e
            self._conn = psycopg2.connect(
                host=self.cfg.get("host", "127.0.0.1"),
                port=int(self.cfg.get("port", 5432)),
                user=self.cfg.get("user"),
                password=resolve_secret(self.cfg, "password"),
                dbname=self.cfg.get("database"),
                connect_timeout=self.timeout_s,
                options=f"-c statement_timeout={self.timeout_s * 1000}",
            )
            return

        raise ValueError(f"不支持的 driver：{self.driver}")

    def _set_mysql_timeout(self) -> None:
        ms = self.timeout_s * 1000
        try:
            with self._conn.cursor() as cur:
                cur.execute("SET SESSION MAX_EXECUTION_TIME=%s", (ms,))
        except Exception:
            pass  # 老版本 MySQL 不支持，忽略

    # ---- 查询 ----
    def query(self, sql: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        clean = assert_select_only(sql)
        self.connect()
        params = params or {}
        if self.driver == "sqlite":
            sql_marks, vals = self._named_to_qmark(clean, params)
            cur = self._conn.execute(sql_marks, vals)
            return [dict(r) for r in cur.fetchall()]
        if self._pg:
            import psycopg2.extras
            sql_pg = re.sub(r":([A-Za-z_]\w*)", r"%(\1)s", clean)
            with self._conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(sql_pg, params)
                return [dict(r) for r in cur.fetchall()]
        with self._conn.cursor() as cur:
            cur.execute(clean, params)
            return [dict(r) for r in cur.fetchall()]

    def scalar(self, sql: str, params: Optional[Dict[str, Any]] = None) -> Any:
        rows = self.query(sql, params)
        if not rows:
            return None
        return list(rows[0].values())[0]

    @staticmethod
    def _named_to_qmark(sql: str, params: Dict[str, Any]):
        """sqlite 只认 ? 占位，按 SQL 中出现顺序展开成元组。"""
        order: List[str] = []
        out = []
        i = 0
        while i < len(sql):
            ch = sql[i]
            if ch == ":" and i + 1 < len(sql) and (sql[i + 1].isalpha() or sql[i + 1] == "_"):
                j = i + 1
                while j < len(sql) and (sql[j].isalnum() or sql[j] == "_"):
                    j += 1
                name = sql[i + 1:j]
                order.append(name)
                out.append("?")
                i = j
            else:
                out.append(ch)
                i += 1
        return "".join(out), tuple(params.get(n) for n in order)

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            finally:
                self._conn = None

    # ---- 报告用信息 ----
    def describe(self) -> Dict[str, str]:
        if self.driver == "sqlite":
            return {"driver": "sqlite", "target": str(self.cfg.get("path") or self.cfg.get("database")),
                    "database": ""}
        return {
            "driver": self.driver,
            "target": f"{self.cfg.get('host', '127.0.0.1')}:{self.cfg.get('port', '')}".rstrip(":"),
            "database": str(self.cfg.get("database", "")),
        }


SENSITIVE_HINTS = ("password", "passwd", "pwd", "token", "secret", "id_card", "idcard",
                   "phone", "mobile", "salt", "private_key")


def mask_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """报告里对敏感列做脱敏，只保留长度线索。"""
    out = {}
    for k, v in row.items():
        if any(h in str(k).lower() for h in SENSITIVE_HINTS) and v not in (None, ""):
            s = str(v)
            out[k] = s[:2] + "***" + s[-2:] if len(s) > 6 else "***"
        else:
            out[k] = v
    return out
