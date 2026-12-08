import os
import subprocess
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIXTURES = os.path.join(RAIZ, "tests", "checks", "fixtures", "importacoes")
CONFIGURACAO = os.path.join(RAIZ, "pyproject.toml")

CAMADAS = "Camadas: adaptadores dependem do domínio, e o domínio das portas"
SDK = "Domínio e portas não importam SDK de nuvem nem de warehouse"


def lint_imports(caso: str) -> subprocess.CompletedProcess[str]:
    """Roda o lint-imports com os contratos reais sobre o pacote mínimo da fixture."""
    # O PYTHONPATH substitui o do ambiente para o zelo_pipeline da fixture vencer o instalado em modo editável.
    ambiente = {**os.environ, "PYTHONPATH": os.path.join(FIXTURES, caso)}
    return subprocess.run(
        ["lint-imports", "--config", CONFIGURACAO, "--no-cache"],
        cwd=os.path.join(FIXTURES, caso),
        env=ambiente,
        capture_output=True,
        text=True,
        check=False,
    )


class PacoteLimpoTest(unittest.TestCase):
    def test_pacote_na_direcao_certa_passa_nos_dois_contratos(self) -> None:
        resultado = lint_imports("limpo")
        self.assertEqual(resultado.returncode, 0, resultado.stdout)
        self.assertIn("2 kept, 0 broken", resultado.stdout)


class ViolacaoDeCamadaTest(unittest.TestCase):
    def test_dominio_que_importa_adaptador_quebra_o_contrato_de_camadas(self) -> None:
        resultado = lint_imports("dominio_importa_adaptador")
        self.assertEqual(resultado.returncode, 1, resultado.stdout)
        self.assertIn(f"{CAMADAS} BROKEN", resultado.stdout)
        self.assertIn("zelo_pipeline.domain.regra -> zelo_pipeline.adapters.gravador", resultado.stdout)

    def test_porta_que_importa_dominio_quebra_o_contrato_de_camadas(self) -> None:
        resultado = lint_imports("porta_importa_dominio")
        self.assertEqual(resultado.returncode, 1, resultado.stdout)
        self.assertIn(f"{CAMADAS} BROKEN", resultado.stdout)
        self.assertIn("zelo_pipeline.ports.leitor -> zelo_pipeline.domain.regra", resultado.stdout)


class ViolacaoDeSdkTest(unittest.TestCase):
    def test_dominio_que_importa_sdk_quebra_o_contrato_de_sdk(self) -> None:
        resultado = lint_imports("dominio_importa_sdk")
        self.assertEqual(resultado.returncode, 1, resultado.stdout)
        self.assertIn(f"{SDK} BROKEN", resultado.stdout)
        self.assertIn("zelo_pipeline.domain.regra -> boto3", resultado.stdout)

    def test_porta_que_importa_sdk_quebra_o_contrato_de_sdk(self) -> None:
        resultado = lint_imports("porta_importa_sdk")
        self.assertEqual(resultado.returncode, 1, resultado.stdout)
        self.assertIn(f"{SDK} BROKEN", resultado.stdout)
        self.assertIn("zelo_pipeline.ports.leitor -> dlt", resultado.stdout)

    def test_dominio_que_importa_os_demais_sdks_proibidos_quebra_uma_aresta_por_sdk(self) -> None:
        resultado = lint_imports("dominio_importa_demais_sdks")
        self.assertEqual(resultado.returncode, 1, resultado.stdout)
        self.assertIn(f"{SDK} BROKEN", resultado.stdout)
        for sdk in ("botocore", "dbt", "snowflake", "soda_core"):
            self.assertIn(f"zelo_pipeline.domain.regra -> {sdk}", resultado.stdout)
