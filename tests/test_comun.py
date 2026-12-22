"""Utilidades: importes, fechas y NIF (puntos 7, 10 y menores de la auditoría)."""
from datetime import date
from decimal import Decimal

import pytest

from comun import fecha, importe, nif_valido, zona
from helpers import MI_NIF, NIF_CLIENTE, cif


@pytest.mark.parametrize("texto,esperado", [
    ("1.234,56 €", "1234.56"), ("1,234.56", "1234.56"), ("1234.56", "1234.56"), ("1234,56", "1234.56"),
    ("1,100.50", "1100.50"), ("-3.2", "-3.20"), ("12,5", "12.50"), ("1.200", "1200.00"), ("1,234,567.89", "1234567.89"),
    ("1.234.567,89", "1234567.89"), ("€ 7,00", "7.00"), (12.5, "12.50"), (None, "0.00"), ("", "0.00"),
])
def test_10_importe_admite_los_formatos_habituales(texto, esperado):
    assert importe(texto) == Decimal(esperado)


@pytest.mark.parametrize("texto", ["1,234", "abc", "1.2.3", "12,34,56", "--5", "1,2345"])
def test_10_importe_ambiguo_o_no_numerico_da_error(texto):
    with pytest.raises(ValueError):
        importe(texto)


@pytest.mark.parametrize("texto,esperado", [
    ("5 de octubre de 2026", date(2026, 10, 5)), ("15 de Marzo de 2026", date(2026, 3, 15)),
    ("05/10/2026", date(2026, 10, 5)), ("2026-10-05", date(2026, 10, 5)), ("5.10.2026", date(2026, 10, 5)),
    ("1 de septiembre de 2026", date(2026, 9, 1)), ("31 de diciembre de 2026", date(2026, 12, 31)),
])
def test_07_fechas(texto, esperado):
    assert fecha(texto) == esperado


def test_fecha_imposible_no_revienta():
    assert fecha("32/13/2026") is None


def test_nif_con_prefijo_es_se_comprueba_sin_el_prefijo():
    assert nif_valido("ES" + MI_NIF) is True
    assert nif_valido("ES-" + NIF_CLIENTE) is True
    assert zona("ES" + MI_NIF) == "ES"


def test_los_cif_de_prueba_son_validos():
    assert nif_valido(cif("B", "4600001")) is True
