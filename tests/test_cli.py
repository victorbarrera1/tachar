import json

from tachar.cli import main

TEXT = "Cliente: Ana, RUT 12.345.678-5, ana@empresa.cl\nPedido 99812\n"


def test_scan_reports_and_fails(tmp_path, capsys):
    f = tmp_path / "ticket.txt"
    f.write_text(TEXT, "utf-8")
    assert main(["scan", str(f)]) == 1
    out = capsys.readouterr().out
    assert f"{f}:1:19: CL_RUT" in out
    assert "12.345.678-5" not in out  # masked by default


def test_scan_clean_file_passes(tmp_path):
    f = tmp_path / "ok.txt"
    f.write_text("Pedido 99812 entregado", "utf-8")
    assert main(["scan", str(f)]) == 0


def test_scan_json_and_sarif(tmp_path, capsys):
    f = tmp_path / "t.txt"
    f.write_text(TEXT, "utf-8")
    main(["scan", str(f), "--format", "json", "--show-values", "--exit-zero"])
    rows = json.loads(capsys.readouterr().out)
    assert {r["kind"] for r in rows} == {"CL_RUT", "EMAIL"}
    assert rows[0]["text"] == "12.345.678-5"
    main(["scan", str(f), "--format", "sarif", "--exit-zero"])
    sarif = json.loads(capsys.readouterr().out)
    assert sarif["runs"][0]["results"][0]["ruleId"] == "CL_RUT"


def test_redact_then_restore_with_vault(tmp_path):
    src = tmp_path / "in.txt"
    src.write_text(TEXT, "utf-8")
    red = tmp_path / "red.txt"
    vault = tmp_path / "v.json"
    assert main(["redact", str(src), "-o", str(red), "--vault", str(vault)]) == 0
    assert "[[CL_RUT_1]]" in red.read_text("utf-8")
    back = tmp_path / "back.txt"
    assert main(["restore", str(red), "--vault", str(vault), "-o", str(back)]) == 0
    assert back.read_text("utf-8") == TEXT


def test_redact_json(tmp_path, capsys):
    src = tmp_path / "in.json"
    src.write_text(json.dumps({"rows": [{"rut": "12.345.678-5", "n": 3}]}), "utf-8")
    main(["redact", str(src), "--json", "--mode", "redact"])
    assert json.loads(capsys.readouterr().out) == {"rows": [{"rut": "[CL_RUT]", "n": 3}]}


def test_restore_needs_vault(tmp_path):
    f = tmp_path / "x.txt"
    f.write_text("[[CL_RUT_1]]", "utf-8")
    assert main(["restore", str(f), "--vault", str(tmp_path / "missing.json")]) == 2


def test_kinds(capsys):
    main(["kinds"])
    out = capsys.readouterr().out
    assert "CL_RUT" in out and "MX_CURP" in out
