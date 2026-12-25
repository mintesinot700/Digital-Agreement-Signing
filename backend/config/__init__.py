# Fallback to bundled pysqlite3 on slim runtimes that omit libsqlite3.
try:
    import sqlite3  # noqa: F401
except ImportError:
    import sys
    import pysqlite3
    import pysqlite3.dbapi2

    sys.modules['sqlite3'] = pysqlite3
    sys.modules['sqlite3.dbapi2'] = pysqlite3.dbapi2
