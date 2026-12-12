#!/usr/bin/env python3
"""Atualiza somente os totais públicos de IA. Não exporta logs nem credenciais.
Pré-requisitos: Python 3, GitHub CLI (gh auth login), Codex autenticado e
codex-usage-analyzer instalado; agy-tokens instalado na máquina com os logs.
Uso: python3 scripts/update-ai-usage.py [--publish]
Sem --publish, apenas mostra os números que seriam publicados.
"""
import argparse
import base64
import datetime as dt
import json
import re
import subprocess
import sys

REPO = "repos/danipaises/danipaises-store-web/contents/ai-usage.json"

def run(*args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True,
                          timeout=180, **kwargs).stdout

def valid(value):
    if type(value) is not int or not 0 <= value <= 9007199254740991:
        raise ValueError("Contagem ausente ou inválida")
    return value

def read_codex():
    data = json.loads(run("codex-usage-analyzer", "--json"))
    return valid(data["summary"]["lifetimeTokens"])

def read_antigravity():
    # A ferramenta separa tokens novos de cache. Usa entrada + saída sem
    # cache lido, exatamente como o total New Tokens do relatório local.
    report = run("agy-tokens", "--no-tui", "--all")
    coverage = re.search(r"(\d[\d,]*) with exact token logs", report)
    match = re.search(r"^\s*New Tokens\s*:\s*([\d,]+)", report, re.M)
    if not match or not coverage or int(coverage[1].replace(",", "")) == 0:
        raise ValueError("Sem registros locais de tokens confirmados")
    return valid(int(match[1].replace(",", "")))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    if args.publish:
        remote = json.loads(run("gh", "api", REPO + "?ref=main"))
        data = json.loads(base64.b64decode(remote["content"]))
        if data.get("schemaVersion") != 1:
            raise ValueError("Versão de dados não reconhecida")
    else:
        data = {"schemaVersion": 1, "codex": {"tokens": None, "updatedAt": None},
                "antigravity": {"tokens": None, "updatedAt": None}}
    changed = False
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    for key, getter in (("codex", read_codex), ("antigravity", read_antigravity)):
        try:
            count = getter()
            if data[key]["tokens"] != count:
                data[key] = {"tokens": count, "updatedAt": now}
                changed = True
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            print(key + ": coleta indisponível; dado anterior preservado.", file=sys.stderr)
    print(json.dumps(data, indent=2, ensure_ascii=False))
    if args.publish and changed:
        payload = {"message": "Atualiza totais públicos de uso de IA",
                   "branch": "main", "sha": remote["sha"],
                   "content": base64.b64encode((json.dumps(data, indent=2) + "\n").encode()).decode()}
        run("gh", "api", "--method", "PUT", REPO, "--input", "-",
            input=json.dumps(payload))
        print("Totais enviados ao GitHub.")
    elif args.publish:
        print("Nenhuma alteração publicada.")
    if not changed and all(data[key]["tokens"] is None for key in ("codex", "antigravity")):
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
