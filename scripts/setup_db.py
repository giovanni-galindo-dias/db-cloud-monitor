"""
DB Cloud Monitor — Setup do Banco de Dados
Inicializa o schema e aplica procedures/triggers.

Uso: python scripts/setup_db.py

Autor: Giovanni Galindo Dias
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from database.connection import db

def main():
    print("🚀 Inicializando DB Cloud Monitor...")
    db.initialize_schema()
    health = db.health_check()
    print(f"✅ Banco inicializado! Status: {health['status']} | Modo: {health['db_mode']}")
    print("\nPróximo passo: python scripts/seed_data.py")

if __name__ == "__main__":
    main()
