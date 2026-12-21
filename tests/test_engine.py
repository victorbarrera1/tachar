import pytest

from tachar import Redactor, StreamRestorer, Vault, redact
from tachar import checksums as c

MSG = "Soy Ana, RUT 12.345.678-5, correo ana@empresa.cl. Repito: 12345678-5."


def test_pseudonymize_and_restore_roundtrip():
    r = Redactor()
    safe = r.redact(MSG)
    assert "12.345.678-5" not in safe and "ana@empresa.cl" not in safe
    assert safe.count("[[CL_RUT_1]]") == 2  # same person, two formats, one token
    assert "[[EMAIL_1]]" in safe
    assert r.restore(safe) == MSG.replace("12345678-5", "12.345.678-5")


def test_restore_tolerates_loose_tokens():
    r = Redactor()
    r.redact(MSG)
    assert r.restore("ok [CL_RUT_1] y <EMAIL_1>") == "ok 12.345.678-5 y ana@empresa.cl"


def test_unknown_tokens_are_left_alone():
    r = Redactor()
    r.redact(MSG)
    assert r.restore("[[CL_RUT_9]]") == "[[CL_RUT_9]]"


def test_redact_mode_is_irreversible():
    assert redact("RUT 12.345.678-5") == "RUT [CL_RUT]"


def test_mask_mode_keeps_format_and_last_digits():
    r = Redactor("mask")
    assert r.redact("RUT 12.345.678-5") == "RUT **.***.678-5"
    assert r.redact("ana@empresa.cl") == "a***@empresa.cl"


def test_fake_mode_produces_valid_lookalikes_and_restores():
    r = Redactor("fake")
    safe = r.redact("RUT 12.345.678-5 y CPF 123.456.789-09")
    rut = safe.split()[1]
    cpf = safe.split()[-1]
    assert rut != "12.345.678-5" and c.cl_rut_ok(c.compact(rut))
    assert len(rut) == len("12.345.678-5")
    assert c.br_cpf_ok(c.compact(cpf))
    assert r.restore(safe) == "RUT 12.345.678-5 y CPF 123.456.789-09"


def test_fake_mode_is_deterministic_for_a_seed():
    a = Redactor("fake", seed="x").redact("RUT 12.345.678-5")
    b = Redactor("fake", seed="x").redact("RUT 12.345.678-5")
    d = Redactor("fake", seed="y").redact("RUT 12.345.678-5")
    assert a == b != d


def test_vault_persists(tmp_path):
    r = Redactor()
    r.redact(MSG)
    path = tmp_path / "v.json"
    r.vault.save(path)
    r2 = Redactor(vault=Vault.load(path))
    assert r2.restore("[[EMAIL_1]]") == "ana@empresa.cl"
    assert r2.redact("otro correo: ana@empresa.cl") == "otro correo: [[EMAIL_1]]"


def test_redact_obj_walks_json():
    r = Redactor()
    data = {"messages": [{"role": "user", "content": "mi RUT es 12.345.678-5"}], "n": 1}
    out = r.redact_obj(data)
    assert out["messages"][0]["content"] == "mi RUT es [[CL_RUT_1]]"
    assert r.restore_obj(out) == data


def test_bad_mode():
    with pytest.raises(ValueError):
        Redactor("shred")


@pytest.mark.parametrize("cut", range(1, 30))
def test_stream_restorer_handles_any_split(cut):
    r = Redactor()
    r.redact(MSG)
    answer = "Listo [[CL_RUT_1]], te escribo a [[EMAIL_1]]."
    s = StreamRestorer(r)
    out = s.feed(answer[:cut]) + s.feed(answer[cut:]) + s.flush()
    assert out == "Listo 12.345.678-5, te escribo a ana@empresa.cl."


def test_stream_restorer_one_char_at_a_time_with_fake_mode():
    r = Redactor("fake")
    safe = r.redact("CPF 123.456.789-09")
    fake = safe.split()[-1]
    s = StreamRestorer(r)
    text = f"Seu CPF {fake} foi salvo"
    out = "".join(s.feed(ch) for ch in text) + s.flush()
    assert out == "Seu CPF 123.456.789-09 foi salvo"


def test_stream_releases_non_token_brackets():
    r = Redactor()
    r.redact(MSG)
    s = StreamRestorer(r)
    out = s.feed("[OK] listo") + s.flush()
    assert out == "[OK] listo"
